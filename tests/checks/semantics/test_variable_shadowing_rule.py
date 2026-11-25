from __future__ import annotations

from typing import TYPE_CHECKING

from semantics_helpers import (  # pyright: ignore[reportImplicitRelativeImport]
    build_graph,
    run_all_checks,
    write_yaml,
)

if TYPE_CHECKING:
    from pathlib import Path

    from semantics_helpers import (  # pyright: ignore[reportImplicitRelativeImport]
        StringifiedResult,
    )


def _shadowing(results: list[StringifiedResult]) -> list[StringifiedResult]:
    # run_all_checks runs every semantic rule, and these playbooks routinely trigger
    # others too (e.g. SEM002 for set_fact), so isolate the rule under test.
    return [r for r in results if r[0] == "SEM004"]


def test_unconditional(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: 123
              tasks:
                - debug: msg={{ abc }}
                - debug:
                    msg: '{{ abc }}'
                  vars:
                    abc: 456
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    results = run_all_checks(ctx)

    assert results == [
        (
            "SEM004",
            "Variable `abc@1` unconditionally shadows a previous definition",
            "pb.yml:10:21",
            "pb.yml:4:17",
        )
    ]


def test_shadowing_undefined(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    # The first use of `abc` is undefined; it shares version 0 with the first definition,
    # so the redefinition pairs with a bucket that contains the undefined value.
    write_yaml(
        """
            - hosts: localhost
              tasks:
                - debug: msg={{ abc }}
                - set_fact:
                    abc: 123
                - debug: msg={{ abc }}
                - set_fact:
                    abc: 456
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert _shadowing(run_all_checks(ctx)) == []


def test_initialiser_references_shadowed(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: 123
              tasks:
                - debug: msg={{ abc }}
                - set_fact:
                    abc: '{{ abc + 1 }}'
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert _shadowing(run_all_checks(ctx)) == []


def test_register_unrelated(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: 123
              tasks:
                - debug: msg={{ abc }}
                - command: echo hello
                  register: abc
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    results = run_all_checks(ctx)

    assert _shadowing(results) == [
        (
            "SEM004",
            "Variable `abc@1` unconditionally shadows a previous definition",
            "pb.yml:8:29",
            "pb.yml:4:17",
        )
    ]


def test_register_references_shadowed(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: 123
              tasks:
                - debug: msg={{ abc }}
                - command: echo {{ abc }}
                  register: abc
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert _shadowing(run_all_checks(ctx)) == []


def test_register_loop_references_shadowed(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: [1, 2]
              tasks:
                - debug: msg={{ abc }}
                - command: echo {{ item }}
                  loop: '{{ abc }}'
                  register: abc
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert _shadowing(run_all_checks(ctx)) == []


def test_register_condition_references_shadowed(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: 123
              tasks:
                - debug: msg={{ abc }}
                - command: echo hello
                  when: abc == 123
                  register: abc
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert _shadowing(run_all_checks(ctx)) == []


def test_register_unrelated_loop_and_condition(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: 123
                items_list: [1, 2]
                flag: true
              tasks:
                - debug: msg={{ abc }}
                - command: echo {{ item }}
                  loop: '{{ items_list }}'
                  when: flag
                  register: abc
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert [r[1] for r in _shadowing(run_all_checks(ctx))] == [
        "Variable `abc@1` unconditionally shadows a previous definition"
    ]


def test_condition_references_shadowed(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                abc: 123
              tasks:
                - debug: msg={{ abc }}
                - set_fact:
                    abc: 456
                  when: abc == 123
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert _shadowing(run_all_checks(ctx)) == []


def test_shared_condition_variable(tmp_path: Path) -> None:
    pb_path = tmp_path / "pb.yml"
    write_yaml(
        """
            - hosts: localhost
              vars:
                flag: true
              tasks:
                - set_fact:
                    abc: 123
                  when: flag
                - debug: msg={{ abc }}
                - set_fact:
                    abc: 456
                  when: flag
                - debug: msg={{ abc }}
        """,
        pb_path,
    )
    ctx = build_graph(pb_path)

    assert _shadowing(run_all_checks(ctx)) == []
