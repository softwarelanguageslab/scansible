# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.missing_integrity_check import (
    MissingIntegrityCheckRule,
)

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - get_url:
        #     ^ SEC005
                url: https://example.com/source.tar.gz
        #            ^ hint
        """,
        """
        - hosts: localhost
          vars:
            file_url: https://example.com/source.tar.gz
        #             ^ hint
          tasks:
            - get_url:
        #     ^ SEC005
                url: '{{ file_url }}'
        """,
        """
        - hosts: localhost
          vars:
            server: example.com
          tasks:
            - get_url:
        #     ^ SEC005
                url: 'https://{{ server }}/source.tar.gz'
        #            ^ hint
        """,
        """
        - hosts: localhost
          tasks:
            - get_url:
                url: https://example.com/source.tar.gz
                checksum: test
        """,
        """
        - hosts: localhost
          tasks:
            - get_url:
                url: 'http://127.0.0.1/test'
        """,
        # GLITCH reports this, but it is a false positive.
        """
        - hosts: localhost
          tasks:
            - name: Check for credentials file for registry auth
              stat:
                path: "{{ oreg_auth_credentials_path }}"
                get_checksum: false
                get_attributes: false
                get_mime: false
              when: oreg_auth_user is defined
              register: node_oreg_auth_credentials_stat
        """,
    ],
    ids=[
        "literal_url",
        "variable",
        "expression_creating_url",
        "url_with_checksum",
        "non_source_url",
        "glitch_false_positive",
    ],
)


def describe_missing_integrity_check():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(MissingIntegrityCheckRule(), source)
