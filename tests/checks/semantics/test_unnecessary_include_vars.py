# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.semantics.unnecessary_include_vars import (
    UnnecessaryIncludeVarsRule,
)

if TYPE_CHECKING:
    from tests._utils import ProjectSpec

    from .._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "spec",
    [
        {
            "main.yml": """
                - hosts: localhost
                  tasks:
                    - include_vars: vars.yml
                    - debug:
                        msg: '{{ a }}'
            """,
            "vars.yml": """\
                a: 123
                #< SEM003
            """,
        },
        {
            "main.yml": """
                - hosts: localhost
                  tasks:
                    - include_vars: vars.yml
                      when: some_flag | bool
                    - debug:
                        msg: '{{ a }}'
            """,
            "vars.yml": "a: 123",
        },
    ],
    ids=["unconditional", "conditional"],
)


def describe_unnecessary_include_vars():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, spec: ProjectSpec):
        assert_findings(UnnecessaryIncludeVarsRule(), spec)
