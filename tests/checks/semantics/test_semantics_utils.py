# pyright: reportUnusedFunction = false
from __future__ import annotations

from typing import TYPE_CHECKING

from semantics_helpers import (  # pyright: ignore[reportImplicitRelativeImport]
    build_graph,
    write_yaml,
)

from scansible.checks.semantics.utils import get_register_all_used_variables
from scansible.pdg.representation import Variable

if TYPE_CHECKING:
    from pathlib import Path


def _register_uses(tmp_path: Path, content: str) -> list[tuple[str, int]]:
    pb_path = tmp_path / "pb.yml"
    write_yaml(content, pb_path)
    graph = build_graph(pb_path).graph
    [registered] = [
        n for n in graph.nodes if isinstance(n, Variable) and n.name == "res"
    ]

    return sorted(
        (v.name, v.version) for v in get_register_all_used_variables(graph, registered)
    )


def describe_get_register_all_used_variables() -> None:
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

    def only_direct_references(tmp_path: Path) -> None:
        # `a` is only reachable through `b`'s initialiser, which isn't followed.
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

        assert uses == [("b", 0)]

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
