from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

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
from scansible.pdg.representation import Literal, Task
from tests import graph_pattern as gp

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scansible.pdg.representation import Expression, Graph, Variable
    from tests._utils import BuildGraph

type DefinitionId = tuple[str, int]


def _ids(variables: Iterable[Variable]) -> list[DefinitionId]:
    return sorted(get_definition_id(v) for v in variables)


REGISTER_CASES = pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            """
            - hosts: localhost
              tasks:
                - command: echo hello
                  register: res
            """,
            [],
        ),
        (
            """
            - hosts: localhost
              vars:
                abc: 1
                other: 2
              tasks:
                - command: echo {{ abc }} {{ other }}
                  register: res
            """,
            [("abc", 0), ("other", 0)],
        ),
        (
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
            [("a", 0), ("b", 0)],
        ),
        (
            """
            - hosts: localhost
              vars:
                a: 1
                b: '{{ a }}'
              tasks:
                - command: echo {{ b }}
                  register: res
            """,
            [("a", 0), ("b", 0)],
        ),
        (
            """
            - hosts: localhost
              vars:
                prefix: x
              tasks:
                - command: echo {{ prefix }} {{ item }}
                  loop: [1, 2]
                  register: res
            """,
            [("item", 0), ("prefix", 0)],
        ),
        (
            """
            - hosts: localhost
              vars:
                items_list: [1, 2]
              tasks:
                - command: echo hello
                  loop: '{{ items_list }}'
                  register: res
            """,
            [("items_list", 0)],
        ),
        (
            """
            - hosts: localhost
              vars:
                flag: true
              tasks:
                - command: echo hello
                  when: flag
                  register: res
            """,
            [("flag", 0)],
        ),
        (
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
            [("a", 0), ("b", 0)],
        ),
        (
            """
            - hosts: localhost
              tasks:
                - command: echo hello
                  when: true
                  register: res
            """,
            [],
        ),
        (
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
            [("arg", 0), ("flag", 0), ("items_list", 0)],
        ),
        (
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
            [("abc", 1)],
        ),
    ],
    ids=[
        "no_references",
        "single_argument_multiple_references",
        "multiple_arguments",
        "transitive_references",
        "loop_variable_in_arguments",
        "loop_expression",
        "when_expression",
        "all_when_expressions",
        "literal_when",
        "arguments_loop_and_when",
        "redefined_version",
    ],
)


def describe_get_register_used_definitions():
    @REGISTER_CASES
    def collects_used_definitions(
        build_graph: BuildGraph, source: str, expected: list[DefinitionId]
    ):
        graph = build_graph(source)

        uses = get_register_used_definitions(graph, gp.find_node(graph, gp.Var("res")))

        assert sorted(uses) == expected


def describe_get_def_expression():
    def variable_defined_by_template(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              vars:
                x: 1
                a: '{{ x }}'
              tasks:
                - debug: msg={{ a }}
        """
        graph = build_graph(source)
        a = gp.find_node(graph, gp.Var("a"))
        template = gp.find_node(graph, gp.Expr("{{ x }}"))

        assert get_def_expression(graph, a) == template

    def intermediate_value(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              vars:
                x: 1
                a: '{{ x }}'
              tasks:
                - debug: msg={{ a }}
        """
        graph = build_graph(source)
        value = gp.IV()
        _ = value.DEF.Var("a")
        template = gp.find_node(graph, gp.Expr("{{ x }}"))

        assert get_def_expression(graph, gp.find_node(graph, value)) == template

    def variable_defined_by_literal(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              vars:
                x: 1
              tasks:
                - debug: msg={{ x }}
        """
        graph = build_graph(source)

        assert get_def_expression(graph, gp.find_node(graph, gp.Var("x"))) is None

    def registered_variable(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              tasks:
                - command: echo {{ 1 }}
                  register: res
        """
        graph = build_graph(source)

        assert get_def_expression(graph, gp.find_node(graph, gp.Var("res"))) is None


def describe_get_var_origin():
    def registered_variable_is_task(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              tasks:
                - command: echo hello
                  register: res
        """
        graph = build_graph(source)

        origin = get_var_origin(graph, gp.find_node(graph, gp.Var("res")))
        assert isinstance(origin, Task)
        assert origin.action == "command"

    def literal(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              vars:
                x: 1
              tasks:
                - debug: msg={{ x }}
        """
        graph = build_graph(source)
        x = gp.find_node(graph, gp.Var("x"))

        assert isinstance(get_var_origin(graph, x), Literal)

    def template(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              tasks:
                - set_fact:
                    a: '{{ 1 + 1 }}'
                - debug: msg={{ a }}
        """
        graph = build_graph(source)
        a = gp.find_node(graph, gp.Var("a"))
        template = gp.find_node(graph, gp.Expr("{{ 1 + 1 }}"))

        assert get_var_origin(graph, a) == template

    def undefined(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              tasks:
                - debug: msg={{ missing }}
        """
        graph = build_graph(source)

        assert get_var_origin(graph, gp.find_node(graph, gp.Var("missing"))) is None


DEF_CONDITION_CASES = pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            """
            - hosts: localhost
              tasks:
                - set_fact:
                    a: 1
                - debug: msg={{ a }}
            """,
            [],
        ),
        (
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
            ["flag"],
        ),
        (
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
            ["flag", "x == 1"],
        ),
        (
            """
            - hosts: localhost
              tasks:
                - set_fact:
                    a: 1
                  when: true
                - debug: msg={{ a }}
            """,
            [],
        ),
    ],
    ids=[
        "unconditional",
        "single_condition",
        "multiple_conditions",
        "literal_condition",
    ],
)


def describe_get_def_conditions():
    @DEF_CONDITION_CASES
    def collects_condition_expressions(
        build_graph: BuildGraph, source: str, expected: list[str]
    ):
        graph = build_graph(source)

        conditions = get_def_conditions(graph, gp.find_node(graph, gp.Var("a")))

        assert sorted(c.expr for c in conditions) == expected


def describe_get_definition_id():
    def ignores_value_version(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              vars:
                x: 1
              tasks:
                - debug: msg={{ x }}
                - debug: msg={{ x }}
        """
        graph = build_graph(source)

        first, second = gp.find_nodes(graph, gp.Var("x"))
        assert first.value_version != second.value_version
        assert get_definition_id(first) == get_definition_id(second) == ("x", 0)

    def distinguishes_versions(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              tasks:
                - set_fact:
                    a: 1
                - debug: msg={{ a }}
                - set_fact:
                    a: 2
                - debug: msg={{ a }}
        """
        graph = build_graph(source)

        assert _ids(gp.find_nodes(graph, gp.Var("a"))) == [("a", 0), ("a", 1)]


CONDITION_USE_CASES = pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            """
            - hosts: localhost
              tasks:
                - set_fact:
                    a: 1
                - debug: msg={{ a }}
            """,
            set[DefinitionId](),
        ),
        (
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
            {("flag", 0), ("other", 0), ("x", 0)},
        ),
    ],
    ids=["unconditional", "transitive_uses"],
)


def describe_get_condition_used_definitions():
    @CONDITION_USE_CASES
    def collects_used_definitions(
        build_graph: BuildGraph, source: str, expected: set[DefinitionId]
    ):
        graph = build_graph(source)

        uses = get_condition_used_definitions(graph, gp.find_node(graph, gp.Var("a")))

        assert uses == expected


USED_VARIABLE_CASES = pytest.mark.parametrize(
    ("source", "expr", "expected"),
    [
        (
            """
            - hosts: localhost
              tasks:
                - debug: msg={{ 1 + 1 }}
            """,
            "{{ 1 + 1 }}",
            [],
        ),
        (
            """
            - hosts: localhost
              vars:
                x: 1
                a: '{{ x }}'
                b: 2
              tasks:
                - debug: msg='{{ a }} {{ b }}'
            """,
            "{{ a }} {{ b }}",
            [("a", 0), ("b", 0)],
        ),
    ],
    ids=["no_variables", "only_direct_uses"],
)


def describe_get_used_variables():
    @USED_VARIABLE_CASES
    def collects_direct_uses(
        build_graph: BuildGraph, source: str, expr: str, expected: list[DefinitionId]
    ):
        graph = build_graph(source)

        uses = get_used_variables(graph, gp.find_node(graph, gp.Expr(expr)))

        assert _ids(uses) == expected


ALL_USE_CASES = pytest.mark.parametrize(
    ("source", "expr", "expected"),
    [
        (
            """
            - hosts: localhost
              tasks:
                - debug: msg={{ 1 + 1 }}
            """,
            "{{ 1 + 1 }}",
            set[DefinitionId](),
        ),
        (
            """
            - hosts: localhost
              vars:
                x: 1
                a: '{{ x }}'
                b: '{{ a }}'
              tasks:
                - debug: msg={{ b }}
            """,
            "{{ b }}",
            {("a", 0), ("b", 0), ("x", 0)},
        ),
        (
            """
            - hosts: localhost
              vars:
                x: 1
              tasks:
                - command: echo {{ x }}
                  register: res
                - debug: msg={{ res }}
            """,
            "{{ res }}",
            {("res", 0)},
        ),
    ],
    ids=["no_variables", "transitive_uses", "stops_at_registered_variable"],
)


def describe_get_all_used_definitions():
    @ALL_USE_CASES
    def collects_transitive_uses(
        build_graph: BuildGraph, source: str, expr: str, expected: set[DefinitionId]
    ):
        graph = build_graph(source)

        uses = get_all_used_definitions(graph, gp.find_node(graph, gp.Expr(expr)))

        assert uses == expected

    def merges_value_versions_of_shared_dependency(build_graph: BuildGraph):
        # `a` and `b` are lazily evaluated, so each reaches `x` through a different
        # value version node of the same definition.
        source = """
            - hosts: localhost
              vars:
                x: 1
                a: '{{ x }}'
                b: '{{ x + 1 }}'
              tasks:
                - debug: msg='{{ a }} {{ b }}'
        """
        graph = build_graph(source)

        uses = get_all_used_definitions(
            graph, gp.find_node(graph, gp.Expr("{{ a }} {{ b }}"))
        )

        assert len(gp.find_nodes(graph, gp.Var("x"))) > 1
        assert uses == {("a", 0), ("b", 0), ("x", 0)}


PURITY_CASES = pytest.mark.parametrize(
    ("source", "expr", "expected"),
    [
        (
            """
            - hosts: localhost
              tasks:
                - debug: msg={{ now() }}
            """,
            "{{ now() }}",
            False,
        ),
        (
            """
            - hosts: localhost
              vars:
                x: 1
              tasks:
                - debug: msg={{ x }}
            """,
            "{{ x }}",
            True,
        ),
        (
            """
            - hosts: localhost
              vars:
                x: 1
                a: '{{ x + 1 }}'
                b: '{{ a }}'
              tasks:
                - debug: msg={{ b }}
            """,
            "{{ b }}",
            True,
        ),
        (
            """
            - hosts: localhost
              vars:
                t: '{{ now() }}'
                a: '{{ t }}'
              tasks:
                - debug: msg={{ a }}
            """,
            "{{ a }}",
            False,
        ),
        # set_fact evaluates `now()` once, so the fact's value itself is fixed.
        (
            """
            - hosts: localhost
              tasks:
                - set_fact:
                    t: '{{ now() }}'
                - debug: msg={{ t }}
            """,
            "{{ t }}",
            True,
        ),
    ],
    ids=[
        "impure_expression",
        "pure_without_dependencies",
        "pure_dependency_chain",
        "impure_transitive_dependency",
        "ignores_set_fact_dependency",
    ],
)


def describe_is_pure_expr():
    @PURITY_CASES
    def follows_data_dependencies(
        build_graph: BuildGraph, source: str, expr: str, expected: bool
    ):
        graph = build_graph(source)

        assert is_pure_expr(graph, gp.find_node(graph, gp.Expr(expr))) is expected


def describe_walk_data_dependencies():
    def impure_root_without_dependencies(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              tasks:
                - debug: msg={{ now() }}
        """
        graph = build_graph(source)

        walk = walk_data_dependencies(
            graph, gp.find_node(graph, gp.Expr("{{ now() }}"))
        )

        assert not walk.root_is_pure
        assert walk.used_definitions == {}
        assert walk.definition_is_pure == {}

    def records_transitive_definitions_and_purity(build_graph: BuildGraph):
        source = """
            - hosts: localhost
              vars:
                x: 1
                t: '{{ now() }}'
                a: '{{ t }} {{ x }}'
              tasks:
                - debug: msg={{ a }}
        """
        graph = build_graph(source)

        walk = walk_data_dependencies(graph, gp.find_node(graph, gp.Expr("{{ a }}")))

        assert walk.root_is_pure
        assert {
            name: get_definition_id(v) for name, v in walk.used_definitions.items()
        } == {"a": ("a", 0), "t": ("t", 0), "x": ("x", 0)}
        assert walk.definition_is_pure == {"a": True, "t": False, "x": True}

    def visits_shared_dependency_once(
        build_graph: BuildGraph, monkeypatch: pytest.MonkeyPatch
    ):
        # Eager set_fact definitions share one expression node between all uses,
        # unlike lazy play vars, which are re-evaluated per use.
        source = """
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
        """
        graph = build_graph(source)
        visited: list[str] = []

        def spy(graph: Graph, expr: Expression) -> list[Variable]:
            visited.append(expr.expr)
            return get_used_variables(graph, expr)

        monkeypatch.setattr(utils, "get_used_variables", spy)

        walk = walk_data_dependencies(
            graph, gp.find_node(graph, gp.Expr("{{ a }} {{ b }}"))
        )

        assert visited.count("{{ x + 1 }}") == 1
        assert set(walk.used_definitions) == {"a", "b", "x", "y"}
        assert walk.definition_is_pure == {"a": True, "b": True, "x": True, "y": True}
