# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.weak_crypto import WeakCryptoAlgorithmRule

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - get_url:
        #     ^ SEC007
                url: https://example.com/source.tar.gz
                checksum: 'md5:123456'
        #                 ^ hint
        """,
        """
        - hosts: localhost
          vars:
            file_checksum: 'md5:123456'
        #                  ^ hint
          tasks:
            - get_url:
        #     ^ SEC007
                url: https://example.com/source.tar.gz
                checksum: '{{ file_checksum }}'
        """,
        """
        - hosts: localhost
          tasks:
            - user:
        #     ^ SEC007
                name: me
                password: '{{ some_pass | password_hash("md5") }}'
        #                 ^ hint
        """,
        """
        - hosts: localhost
          tasks:
            - get_url:
                url: https://example.com/source.tar.gz
                checksum: 'sha256:abcdef'
        """,
        """
        - hosts: localhost
          tasks:
            - set_fact:
                unused: 'md5:123456'
        #       ^ SEC007
        #               ^ hint
        """,
        # Finding b is due to the whole shell command containing "md5" as a substring.
        """
        - hosts: localhost
          tasks:
            - name: Generate the {{ db_username }} MD5 password
              set_fact:
                db_password_md5: "md5{{ (db_password~db_username) | hash('md5') }}"
        #                        ^ hint a

            - name: Create the {{ db_username }} database user ({{ database }})
        #     ^ SEC007 a
        #     ^ SEC007 b
              shell: su - postgres -c "psql -c \"CREATE ROLE {{ db_username }} ENCRYPTED PASSWORD '{{ db_password_md5 }}' NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT LOGIN;\""
        #            ^ hint b
              args:
                warn: false
              register: createuser_results
              ignore_errors: true
        """,
    ],
    ids=[
        "literal",
        "indirect_literal",
        "usage_in_expression",
        "strong_algorithm",
        "unused_variable",
        "glitch",
    ],
)


def describe_weak_crypto():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(WeakCryptoAlgorithmRule(), source)
