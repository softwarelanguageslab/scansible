# pyright: reportUnusedFunction = false
from __future__ import annotations

from typing import TYPE_CHECKING

from semantics_helpers import (  # pyright: ignore[reportImplicitRelativeImport]
    build_graph,
    write_yaml,
)

from scansible.checks.semantics import utils
from scansible.checks.semantics.utils import (
    get_all_used_definitions,
    get_condition_used_definitions,
    get_def_conditions,
    get_def_expression,
    get_definition_id,
    get_register_used_definitions,
    get_used_variables,
    get_var_origin,
    is_pure_expr,
    walk_data_dependencies,
)
from scansible.pdg.representation import (
    Def,
    Expression,
    IntermediateValue,
    Literal,
    Task,
    Variable,
)

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    import pytest

    from scansible.pdg.representation import Graph


def _graph(tmp_path: Path, content: str) -> Graph:
    pb_path = tmp_path / "pb.yml"
    write_yaml(content, pb_path)
    return build_graph(pb_path).graph


def _vars(graph: Graph, name: str) -> list[Variable]:
    return sorted(
        (n for n in graph.nodes if isinstance(n, Variable) and n.name == name),
        key=lambda v: (v.version, v.value_version),
    )


def _var(graph: Graph, name: str) -> Variable:
    return _vars(graph, name)[0]


def _expr(graph: Graph, text: str) -> Expression:
    [expr] = [n for n in graph.nodes if isinstance(n, Expression) and n.expr == text]
    return expr


def _ids(variables: Iterable[Variable]) -> list[tuple[str, int]]:
    return sorted(get_definition_id(v) for v in variables)


def _register_uses(tmp_path: Path, content: str) -> list[tuple[str, int]]:
    graph = _graph(tmp_path, content)
    return sorted(get_register_used_definitions(graph, _var(graph, "res")))


def describe_get_register_used_definitions() -> None:
    def no_references(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - command: echo hello
                      register: res
            """,
        )

        assert uses == []

    def single_argument_multiple_references(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    abc: 1
                    other: 2
                  tasks:
                    - command: echo {{ abc }} {{ other }}
                      register: res
            """,
        )

        assert uses == [("abc", 0), ("other", 0)]

    def multiple_arguments(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    a: 1
                    b: 2
                  tasks:
                    - copy:
                        content: '{{ a }}'
                        dest: '/tmp/{{ b }}'
                      register: res
            """,
        )

        assert uses == [("a", 0), ("b", 0)]

    def includes_transitive_references(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    a: 1
                    b: '{{ a }}'
                  tasks:
                    - command: echo {{ b }}
                      register: res
            """,
        )

        assert uses == [("a", 0), ("b", 0)]

    def includes_loop_variable_in_arguments(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    prefix: x
                  tasks:
                    - command: echo {{ prefix }} {{ item }}
                      loop: [1, 2]
                      register: res
            """,
        )

        assert uses == [("item", 0), ("prefix", 0)]

    def includes_loop_expression(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    items_list: [1, 2]
                  tasks:
                    - command: echo hello
                      loop: '{{ items_list }}'
                      register: res
            """,
        )

        assert uses == [("items_list", 0)]

    def includes_when_expression(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    flag: true
                  tasks:
                    - command: echo hello
                      when: flag
                      register: res
            """,
        )

        assert uses == [("flag", 0)]

    def includes_all_when_expressions(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    a: true
                    b: true
                  tasks:
                    - command: echo hello
                      when:
                        - a
                        - b
                      register: res
            """,
        )

        assert uses == [("a", 0), ("b", 0)]

    def ignores_literal_when(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - command: echo hello
                      when: true
                      register: res
            """,
        )

        assert uses == []

    def combines_arguments_loop_and_when(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    arg: x
                    items_list: [1, 2]
                    flag: true
                  tasks:
                    - command: echo {{ arg }}
                      loop: '{{ items_list }}'
                      when: flag
                      register: res
            """,
        )

        assert uses == [("arg", 0), ("flag", 0), ("items_list", 0)]

    def picks_up_redefined_version(tmp_path: Path) -> None:
        uses = _register_uses(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    abc: 1
                  tasks:
                    - set_fact:
                        abc: 2
                    - command: echo {{ abc }}
                      register: res
            """,
        )

        assert uses == [("abc", 1)]


def describe_get_def_expression() -> None:
    def variable_defined_by_template(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    a: '{{ x }}'
                  tasks:
                    - debug: msg={{ a }}
            """,
        )

        assert get_def_expression(graph, _var(graph, "a")) == _expr(graph, "{{ x }}")

    def intermediate_value(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    a: '{{ x }}'
                  tasks:
                    - debug: msg={{ a }}
            """,
        )
        [iv] = graph.get_predecessors(
            _var(graph, "a"), node_type=IntermediateValue, edge_type=Def
        )

        assert get_def_expression(graph, iv) == _expr(graph, "{{ x }}")

    def variable_defined_by_literal(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                  tasks:
                    - debug: msg={{ x }}
            """,
        )

        assert get_def_expression(graph, _var(graph, "x")) is None

    def registered_variable(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - command: echo {{ 1 }}
                      register: res
            """,
        )

        assert get_def_expression(graph, _var(graph, "res")) is None


def describe_get_var_origin() -> None:
    def registered_variable_is_task(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - command: echo hello
                      register: res
            """,
        )

        origin = get_var_origin(graph, _var(graph, "res"))

        assert isinstance(origin, Task)
        assert origin.action == "command"

    def literal(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                  tasks:
                    - debug: msg={{ x }}
            """,
        )

        assert isinstance(get_var_origin(graph, _var(graph, "x")), Literal)

    def template(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - set_fact:
                        a: '{{ 1 + 1 }}'
                    - debug: msg={{ a }}
            """,
        )

        assert get_var_origin(graph, _var(graph, "a")) == _expr(graph, "{{ 1 + 1 }}")

    def undefined(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - debug: msg={{ missing }}
            """,
        )

        assert get_var_origin(graph, _var(graph, "missing")) is None


def describe_get_def_conditions() -> None:
    def unconditional(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - set_fact:
                        a: 1
                    - debug: msg={{ a }}
            """,
        )

        assert get_def_conditions(graph, _var(graph, "a")) == []

    def single_condition(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    flag: true
                  tasks:
                    - set_fact:
                        a: 1
                      when: flag
                    - debug: msg={{ a }}
            """,
        )

        conds = get_def_conditions(graph, _var(graph, "a"))

        assert [c.expr for c in conds] == ["flag"]

    def multiple_conditions(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    flag: true
                    x: 1
                  tasks:
                    - set_fact:
                        a: 1
                      when: [flag, x == 1]
                    - debug: msg={{ a }}
            """,
        )

        conds = get_def_conditions(graph, _var(graph, "a"))

        assert sorted(c.expr for c in conds) == ["flag", "x == 1"]

    def skips_literal_condition(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - set_fact:
                        a: 1
                      when: true
                    - debug: msg={{ a }}
            """,
        )

        assert get_def_conditions(graph, _var(graph, "a")) == []


def describe_get_definition_id() -> None:
    def ignores_value_version(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                  tasks:
                    - debug: msg={{ x }}
                    - debug: msg={{ x }}
            """,
        )
        first, second = _vars(graph, "x")

        assert first.value_version != second.value_version
        assert get_definition_id(first) == get_definition_id(second) == ("x", 0)

    def distinguishes_versions(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - set_fact:
                        a: 1
                    - debug: msg={{ a }}
                    - set_fact:
                        a: 2
                    - debug: msg={{ a }}
            """,
        )

        assert _ids(_vars(graph, "a")) == [("a", 0), ("a", 1)]


def describe_get_condition_used_definitions() -> None:
    def unconditional(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - set_fact:
                        a: 1
                    - debug: msg={{ a }}
            """,
        )

        assert get_condition_used_definitions(graph, _var(graph, "a")) == set()

    def includes_transitive_uses(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    flag: '{{ x == 1 }}'
                    other: true
                  tasks:
                    - set_fact:
                        a: 1
                      when: [flag, other]
                    - debug: msg={{ a }}
            """,
        )

        assert get_condition_used_definitions(graph, _var(graph, "a")) == {
            ("flag", 0),
            ("other", 0),
            ("x", 0),
        }


def describe_get_used_variables() -> None:
    def no_variables(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - debug: msg={{ 1 + 1 }}
            """,
        )

        assert get_used_variables(graph, _expr(graph, "{{ 1 + 1 }}")) == []

    def only_direct_uses(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    a: '{{ x }}'
                    b: 2
                  tasks:
                    - debug: msg='{{ a }} {{ b }}'
            """,
        )

        uses = get_used_variables(graph, _expr(graph, "{{ a }} {{ b }}"))

        assert _ids(uses) == [("a", 0), ("b", 0)]


def describe_get_all_used_definitions() -> None:
    def no_variables(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - debug: msg={{ 1 + 1 }}
            """,
        )

        assert get_all_used_definitions(graph, _expr(graph, "{{ 1 + 1 }}")) == set()

    def includes_transitive_uses(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    a: '{{ x }}'
                    b: '{{ a }}'
                  tasks:
                    - debug: msg={{ b }}
            """,
        )

        uses = get_all_used_definitions(graph, _expr(graph, "{{ b }}"))

        assert uses == {("a", 0), ("b", 0), ("x", 0)}

    def merges_value_versions_of_shared_dependency(tmp_path: Path) -> None:
        # `a` and `b` are lazily evaluated, so each reaches `x` through a different
        # value version node of the same definition.
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    a: '{{ x }}'
                    b: '{{ x + 1 }}'
                  tasks:
                    - debug: msg='{{ a }} {{ b }}'
            """,
        )

        uses = get_all_used_definitions(graph, _expr(graph, "{{ a }} {{ b }}"))

        assert len(_vars(graph, "x")) > 1
        assert uses == {("a", 0), ("b", 0), ("x", 0)}

    def stops_at_registered_variable(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                  tasks:
                    - command: echo {{ x }}
                      register: res
                    - debug: msg={{ res }}
            """,
        )

        uses = get_all_used_definitions(graph, _expr(graph, "{{ res }}"))

        assert uses == {("res", 0)}


def describe_is_pure_expr() -> None:
    def impure_expression(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - debug: msg={{ now() }}
            """,
        )

        assert not is_pure_expr(graph, _expr(graph, "{{ now() }}"))

    def pure_without_dependencies(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                  tasks:
                    - debug: msg={{ x }}
            """,
        )

        assert is_pure_expr(graph, _expr(graph, "{{ x }}"))

    def pure_dependency_chain(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    a: '{{ x + 1 }}'
                    b: '{{ a }}'
                  tasks:
                    - debug: msg={{ b }}
            """,
        )

        assert is_pure_expr(graph, _expr(graph, "{{ b }}"))

    def impure_transitive_dependency(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    t: '{{ now() }}'
                    a: '{{ t }}'
                  tasks:
                    - debug: msg={{ a }}
            """,
        )

        assert not is_pure_expr(graph, _expr(graph, "{{ a }}"))

    def ignores_set_fact_dependency(tmp_path: Path) -> None:
        # set_fact evaluates `now()` once, so the fact's value itself is fixed.
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - set_fact:
                        t: '{{ now() }}'
                    - debug: msg={{ t }}
            """,
        )

        assert is_pure_expr(graph, _expr(graph, "{{ t }}"))


def describe_walk_data_dependencies() -> None:
    def impure_root_without_dependencies(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  tasks:
                    - debug: msg={{ now() }}
            """,
        )

        walk = walk_data_dependencies(graph, _expr(graph, "{{ now() }}"))

        assert not walk.root_is_pure
        assert walk.used_definitions == {}
        assert walk.definition_is_pure == {}

    def records_transitive_definitions_and_purity(tmp_path: Path) -> None:
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                    t: '{{ now() }}'
                    a: '{{ t }} {{ x }}'
                  tasks:
                    - debug: msg={{ a }}
            """,
        )

        walk = walk_data_dependencies(graph, _expr(graph, "{{ a }}"))

        assert walk.root_is_pure
        assert {
            name: get_definition_id(v) for name, v in walk.used_definitions.items()
        } == {"a": ("a", 0), "t": ("t", 0), "x": ("x", 0)}
        assert walk.definition_is_pure == {"a": True, "t": False, "x": True}

    def visits_shared_dependency_once(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Eager set_fact definitions share one expression node between all uses,
        # unlike lazy play vars, which are re-evaluated per use.
        graph = _graph(
            tmp_path,
            """
                - hosts: localhost
                  vars:
                    x: 1
                  tasks:
                    - set_fact:
                        y: '{{ x + 1 }}'
                    - set_fact:
                        a: '{{ y }}'
                        b: '{{ y }} {{ y }}'
                    - debug: msg='{{ a }} {{ b }}'
            """,
        )
        visited: list[str] = []

        def spy(graph: Graph, expr: Expression) -> list[Variable]:
            visited.append(expr.expr)
            return get_used_variables(graph, expr)

        monkeypatch.setattr(utils, "get_used_variables", spy)

        walk = walk_data_dependencies(graph, _expr(graph, "{{ a }} {{ b }}"))

        assert visited.count("{{ x + 1 }}") == 1
        assert set(walk.used_definitions) == {"a", "b", "x", "y"}
        assert walk.definition_is_pure == {"a": True, "b": True, "x": True, "y": True}
