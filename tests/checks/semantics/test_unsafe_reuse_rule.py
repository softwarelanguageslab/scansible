# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.semantics.unsafe_reuse_rule import UnsafeReuseRule

if TYPE_CHECKING:
    from .._utils import AssertFindings

# FIXME: Findings point at the reused variable's definition, they should point at
# the usage that reuses it instead.
CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          vars:
            abc: 'test-{{ 9999 | random }}'
        #   ^ SEM001: impure expression
        #        ^ hint
          tasks:
            - debug:
                msg: '{{ abc }}'
            - debug:
                msg: '{{ abc }} 2'
        """,
        """
        - hosts: localhost
          vars:
            abc: 123
            x: '{{ abc + 5 }}'
        #   ^ SEM001: redefined dependency
          tasks:
            - debug:
                msg: '{{ x }}'
            - set_fact:
                abc: '{{ 9999 | random }}'
        #       ^ hint
              when: abc == 123
            - debug:
                msg: '{{ x }}'
        """,
        # x is reused with no redefinition of its dependencies and nothing impure
        # involved, so the value-version bump alone must not be flagged.
        """
        - hosts: localhost
          vars:
            abc: 123
            x: '{{ abc + 5 }}'
          tasks:
            - debug:
                msg: '{{ x }}'
            - debug:
                msg: '{{ x }} again'
        """,
        # abc is set_fact'ed (eager) so its value-version stays constant across
        # reuses even though it's impure; y's own reuse must not be flagged.
        """
        - hosts: localhost
          vars:
            y: '{{ abc }}'
          tasks:
            - set_fact:
                abc: '{{ 9999 | random }}'
            - debug:
                msg: '{{ y }}'
            - debug:
                msg: '{{ y }} again'
        """,
        # y's initialiser is pure, but it lazily re-evaluates the impure x; the hint
        # points at x's defining expression.
        """
        - hosts: localhost
          vars:
            x: '{{ 9999 | random }}'
        #   ^ SEM001 x: impure expression
        #      ^ hint x
        #      ^ hint y
            y: '{{ x }}'
        #   ^ SEM001 y: impure expression
          tasks:
            - debug:
                msg: '{{ y }}'
            - debug:
                msg: '{{ y }} again'
        """,
        """
        - hosts: localhost
          tasks:
            - debug: msg={{ abc }}
            - debug: msg={{ abc }}
        """,
    ],
    ids=[
        "impure_expression",
        "redefined_dependency",
        "no_change",
        "eager_impure_dependency_reused",
        "lazy_impure_dependency_reused",
        "undefined_variable",
    ],
)


def describe_unsafe_reuse():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(UnsafeReuseRule(), source)
