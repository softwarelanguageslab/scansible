# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.semantics.variable_shadowing_rule import VariableShadowingRule

if TYPE_CHECKING:
    from tests._utils import ProjectSpec

    from .._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "spec",
    [
        """
        - hosts: localhost
          vars:
            abc: 123
        #   ^ hint
          tasks:
            - debug: msg={{ abc }}
            - debug:
                msg: '{{ abc }}'
              vars:
                abc: 456
        #       ^ SEM004
        """,
        # Role params beat set_fact, so the earlier definition shadows the later one.
        {
            "main.yml": """
                - hosts: localhost
                  roles:
                    - role: r
                      abc: 1
                #     ^ SEM004
            """,
            "roles/r/tasks/main.yml": """
                - debug: msg={{ abc }}
                - set_fact:
                    abc: 2
                #   ^ hint
                - debug: msg={{ abc }}
            """,
        },
        # `abc@0` is never dereferenced, so it has no node to report a shadowing
        # against. This should be reported, see the FIXME in `_find_shadowing_pairs`.
        """
        - hosts: localhost
          vars:
            abc: 1
          tasks:
            - set_fact:
                abc: 2
            - debug: msg={{ abc }}
        """,
        # The first use of `abc` is undefined; it shares version 0 with the first
        # definition, so the redefinition pairs with a bucket that contains the
        # undefined value.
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
        """
        - hosts: localhost
          vars:
            abc: 123
        #   ^ hint
          tasks:
            - debug: msg={{ abc }}
            - command: echo hello
              register: abc
        #               ^ SEM004
            - debug: msg={{ abc }}
        """,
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
        """
        - hosts: localhost
          vars:
            abc: 123
            msg: 'value {{ abc }}'
          tasks:
            - debug: msg={{ abc }}
            - command: echo {{ msg }}
              register: abc
            - debug: msg={{ abc }}
        """,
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
        """
        - hosts: localhost
          vars:
            abc: 123
        #   ^ hint
            items_list: [1, 2]
            flag: true
          tasks:
            - debug: msg={{ abc }}
            - command: echo {{ item }}
              loop: '{{ items_list }}'
              when: flag
              register: abc
        #               ^ SEM004
            - debug: msg={{ abc }}
        """,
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
    ],
    ids=[
        "unconditional",
        "earlier_definition_takes_precedence",
        "unused_shadowed_definition",
        "shadowing_undefined",
        "initialiser_references_shadowed",
        "register_unrelated",
        "register_references_shadowed",
        "register_transitively_references_shadowed",
        "register_loop_references_shadowed",
        "register_condition_references_shadowed",
        "register_unrelated_loop_and_condition",
        "condition_references_shadowed",
        "shared_condition_variable",
    ],
)


def describe_variable_shadowing():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, spec: ProjectSpec):
        assert_findings(VariableShadowingRule(), spec)
