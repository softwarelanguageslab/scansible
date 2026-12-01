# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.empty_password import EmptyPasswordRule

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - name: test
        #     ^ SEC002
              user:
                name: me
                password: ''
        #                 ^ hint
        """,
        """
        - hosts: localhost
          tasks:
            - name: test
        #     ^ SEC002
              user:
                name: me
                password: omit
        #                 ^ hint
        """,
        """
        - hosts: localhost
          tasks:
            - name: test
        #     ^ SEC002
              user:
                name: me
                password:
        """,
        """
        - hosts: localhost
          vars:
            a_var: ''
        #          ^ hint
          tasks:
            - name: test
        #     ^ SEC002
              user:
                name: me
                password: '{{ a_var }}'
        """,
        """
        - hosts: localhost
          vars:
            a_var: ''
        #          ^ hint
            another_var: '{{ a_var }}'
          tasks:
            - name: test
        #     ^ SEC002
              user:
                name: me
                password: '{{ another_var }}'
        """,
        """
        - hosts: localhost
          vars:
            secret_password: ''
        #   ^ SEC002
        #                    ^ hint
          tasks:
            - debug: msg={{ secret_password }}
        """,
        """
        - hosts: localhost
          vars:
            a_var: ''
        #          ^ hint
            secret_password: '{{ a_var }}'
        #   ^ SEC002
          tasks:
            - debug: msg={{ secret_password }}
        """,
        pytest.param(
            """
            - hosts: localhost
              tasks:
                - name: login, get SID
            #     ^ SEC002
                  uri:
                    url: "https://{{ hostvars[inventory_hostname|regex_replace('ansible-1', 'checkpoint_mgmt')]['private_ip'] }}/web_api/login"
                    method: POST
                    body:
                      user: "{{ admin }}"
                      password:
                    body_format: json
                    validate_certs: false
                  register: login_data
                  until: (login_data.status == 200) and (login_data.json is defined)
                  retries: 30
                  delay: 10
            """,
            marks=pytest.mark.xfail(
                reason="nested key in dict literal", raises=AssertionError
            ),
        ),
    ],
    ids=[
        "literal",
        "omit_literal",
        "null_literal",
        "variable",
        "2_chain_variable",
        "variable_name_with_literal",
        "indirect_variable_name",
        "glitch",
    ],
)


def describe_empty_password():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(EmptyPasswordRule(), source)
