# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.disabled_integrity_check import (
    DisabledIntegrityCheckRule,
)

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - apt:
        #     ^ SEC008
                name: test
                gpgcheck: no
        #                 ^ hint
        """,
        """
        - hosts: localhost
          tasks:
            - yum:
        #     ^ SEC008
                name: test
                disable_gpg_check: yes
        #                          ^ hint
        """,
        """
        - hosts: localhost
          vars:
            do_gpg: no
        #           ^ hint
          tasks:
            - apt:
        #     ^ SEC008
                name: test
                gpgcheck: '{{ do_gpg }}'
        """,
        """
        - hosts: localhost
          tasks:
            - apt:
                name: test
                gpgcheck: yes
        """,
        """
        - hosts: localhost
          tasks:
            - apt:
                name: test
                disablegpgcheck: no
        """,
    ],
    ids=[
        "disabled",
        "inverted_disabled",
        "disabled_indirectly",
        "enabled",
        "inverted_enabled",
    ],
)


def describe_disabled_integrity_check():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(DisabledIntegrityCheckRule(), source)
