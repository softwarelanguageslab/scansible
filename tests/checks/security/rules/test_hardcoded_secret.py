# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.hardcoded_secret import HardcodedSecretRule

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - name: test
        #     ^ SEC003
              user:
                name: me
                password: sekrit
        #                 ^ hint
        """,
        """
        - hosts: localhost
          vars:
            a_var: sekrit
        #          ^ hint
          tasks:
            - name: test
        #     ^ SEC003
              user:
                name: me
                password: '{{ a_var }}'
        """,
        """
        - hosts: localhost
          vars:
            a_var: sekrit
        #          ^ hint
            another_var: '{{ a_var }}'
          tasks:
            - name: test
        #     ^ SEC003
              user:
                name: me
                password: '{{ another_var }}'
        """,
        """
        - hosts: localhost
          vars:
            secret_password: sekrit
        #   ^ SEC003
        #                    ^ hint
          tasks:
            - debug: msg={{ secret_password }}
        """,
        """
        - hosts: localhost
          vars:
            a_var: sekrit
        #          ^ hint
            secret_password: '{{ a_var }}'
        #   ^ SEC003
          tasks:
            - debug: msg={{ secret_password }}
        """,
        """
        - hosts: localhost
          tasks:
            - user:
                name: me
                update_password: yes
        """,
        """
        - hosts: localhost
          vars:
            should_update_password: no
          tasks:
            - user:
                name: me
                update_password: '{{ should_update_password }}'
        """,
        """
        - hosts: localhost
          tasks:
            - user:
                name: me
                password: !vault test
        """,
        """
        - hosts: localhost
          tasks:
            - user:
                name: me
                password: '{{ some_password_likely_in_inventory }}'
        """,
        """
        - hosts: localhost
          tasks:
            - user:
                name: me
                password: '{{ some_password_likely_in_inventory }}'
                update_password: 'on_create'
        """,
        pytest.param(
            """
            - hosts: localhost
              tasks:
                - name: login, get SID
            #     ^ SEC003
                  uri:
                    url: "https://{{ hostvars[inventory_hostname|regex_replace('ansible-1', 'checkpoint_mgmt')]['private_ip'] }}/web_api/login"
                    method: POST
                    body:
                      user: test
                      password: '123'
            #                     ^ hint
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
        "variable",
        "2_chain_variable",
        "variable_name_with_literal",
        "indirect_variable_name",
        "update_password_flag_as_literal",
        "update_password_flag_as_expression",
        "vault_value",
        "variable_from_inventory",
        "task_key_in_whitelist",
        "glitch",
    ],
)


def describe_hardcoded_secret():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(HardcodedSecretRule(), source)
