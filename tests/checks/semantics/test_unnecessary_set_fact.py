# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.semantics.unnecessary_set_fact import UnnecessarySetFactRule

if TYPE_CHECKING:
    from .._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - set_fact:
                abc: 123
        #       ^ SEM002
            - debug: msg={{abc}}
        """,
        """
        - hosts: localhost
          tasks:
            - set_fact:
                abc: '{{ 9999 | random }}'
            - debug: msg={{abc}}
        """,
        """
        - hosts: localhost
          tasks:
            - set_fact:
                abc: 123
              when: 9999 | random > 1000
        """,
        """
        - hosts: localhost
          tasks:
            - command: echo hello
              register: abc
            - debug: msg={{abc}}
        """,
    ],
    ids=["pure", "impure", "impure_condition", "register"],
)


def describe_unnecessary_set_fact():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(UnnecessarySetFactRule(), source)
