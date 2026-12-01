# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.admin_by_default import AdminByDefaultRule

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - debug: msg=test
        #     ^ SEC001
              become_user: admin
        #                  ^ hint
        """,
        """
        - hosts: localhost
          vars:
            user_name: admin
        #              ^ hint
          tasks:
            - debug: msg=test
        #     ^ SEC001
              become_user: '{{ user_name }}'
        """,
        """
        - hosts: localhost
          tasks:
            - debug: msg=test
              become_user: joe
        """,
        """
        - hosts: localhost
          tasks:
            - debug:
                msg: admin
        """,
        """
        - hosts: localhost
          tasks:
            - name: Install serverspec
        #     ^ SEC001
              become_user: root
        #                  ^ hint
              command: gem install serverspec
        """,
    ],
    ids=[
        "literal",
        "variable",
        "non_admin_user",
        "admin_in_non_user_keyword",
        "glitch",
    ],
)


def describe_admin_by_default():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(AdminByDefaultRule(), source)
