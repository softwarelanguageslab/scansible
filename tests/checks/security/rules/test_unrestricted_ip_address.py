# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.security.rules.unrestricted_ip_address import (
    UnrestrictedIPAddressRule,
)

if TYPE_CHECKING:
    from ..._utils import AssertFindings

CASES = pytest.mark.parametrize(
    "source",
    [
        """
        - hosts: localhost
          tasks:
            - test:
        #     ^ SEC006
                bind: 0.0.0.0
        #             ^ hint
        """,
        """
        - hosts: localhost
          vars:
            bind_address: 0.0.0.0
        #                 ^ hint
          tasks:
            - test:
        #     ^ SEC006
                bind: '{{ bind_address }}'
        """,
        """
        - hosts: localhost
          vars:
            bind_address: 10.0.0.0
          tasks:
            - test:
                bind: '{{ bind_address }}'
        """,
        """
        - hosts: localhost
          tasks:
            - set_fact:
                bind_address: 0.0.0.0
        #       ^ SEC006
        #                     ^ hint
        """,
        pytest.param(
            """
            - hosts: localhost
              tasks:
                - name: enable live-migraiton in nova
            #     ^ SEC006
                  ini_file: dest={{ nova_conf }} section=DEFAULT option={{ item.key }} value={{ item.value }} create=yes
                  notify: restart nova-compute
                  with_dict:
                    live_migration_flag: "VIR_MIGRATE_UNDEFINE_SOURCE,VIR_MIGRATE_PEER2PEER,VIR_MIGRATE_LIVE"
                    vncserver_listen: "0.0.0.0"
            #                           ^ hint
            """,
            marks=pytest.mark.xfail(
                reason="unsupported literal type", raises=AssertionError
            ),
        ),
    ],
    ids=[
        "literal",
        "indirect_literal",
        "restricted_address",
        "unused_variable",
        "glitch",
    ],
)


def describe_unrestricted_ip_address():
    @CASES
    def reports_marked_findings(assert_findings: AssertFindings, source: str):
        assert_findings(UnrestrictedIPAddressRule(), source)
