# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.http_without_ssl_tls import HTTPWithoutSSLTLSRule

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - get_url:
        #     ^ SEC004
                url: http://example.com
        #            ^ hint
        """,
        """
        - hosts: localhost
          vars:
            file_url: http://example.com/
        #             ^ hint
          tasks:
            - get_url:
        #     ^ SEC004
                url: '{{ file_url }}'
        """,
        """
        - hosts: localhost
          vars:
            server: example.com
          tasks:
            - get_url:
        #     ^ SEC004
                url: 'http://{{ server }}/test'
        #            ^ hint
        """,
        """
        - hosts: localhost
          vars:
            server: example.com
            url: 'http://{{ server }}/test'
        #        ^ hint
          tasks:
            - get_url:
        #     ^ SEC004
                url: '{{ url }}'
        """,
        """
        - hosts: localhost
          tasks:
            - get_url:
                url: http://localhost/test
        """,
        """
        - hosts: localhost
          tasks:
            - get_url:
                url: http://127.0.0.1/test
        """,
        """
        - hosts: localhost
          tasks:
            - get_url:
                url: 'http://127.0.0.1/{{ path }}'
        """,
        """
        - hosts: localhost
          vars:
            server: 'localhost'
            url: 'http://{{ server }}/test'
          tasks:
            - get_url:
                url: '{{ url }}'
        """,
        """
        - hosts: localhost
          tasks:
            - get_url:
                url: 'https://example.com/'
        """,
        """
        - hosts: localhost
          vars:
            url: 'http://{{ server }}/test'
        #        ^ hint
          tasks:
            - get_url:
                url: '{{ url }}'
              vars:
                server: localhost
            - get_url:
        #     ^ SEC004
                url: '{{ url }}'
              vars:
                server: google.com
        """,
        """
        - hosts: localhost
          tasks:
            - name: login, get SID
        #     ^ SEC004
              uri:
                url: "http://{{ hostvars[inventory_hostname|regex_replace('ansible-1', 'checkpoint_mgmt')]['private_ip'] }}/web_api/login"
        #            ^ hint
                method: POST
                body:
                  user: "{{ user }}"
                  password: "{{ password }}"
                body_format: json
                validate_certs: false
              register: login_data
              until: (login_data.status == 200) and (login_data.json is defined)
              retries: 30
              delay: 10
        """,
    ],
    ids=[
        "literal",
        "variable",
        "expression_creating_url",
        "transitive_expression_creating_url",
        "localhost",
        "localhost_ip",
        "localhost_in_expression",
        "localhost_with_indirection",
        "https",
        "only_the_insecure_one",
        "glitch",
    ],
)


def describe_http_without_ssl_tls():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(HTTPWithoutSSLTLSRule(), source)
