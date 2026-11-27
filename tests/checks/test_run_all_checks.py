# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks import run_all_checks
from scansible.pdg import build_pdg

if TYPE_CHECKING:
    from pathlib import Path

    from scansible.pdg.builder.context import BuildContext

# The set_fact (SEM002) precedes the hardcoded secret (SEC), while security rules run
# before semantic ones, so the output order only matches source order if it's sorted.
PLAYBOOK = """
- hosts: localhost
  tasks:
    - set_fact:
        abc: 123
    - debug: msg={{abc}}
    - name: test
      user:
        name: me
        password: sekrit
"""


@pytest.fixture
def build_context(tmp_path: Path) -> BuildContext:
    pb_path = tmp_path / "pb.yml"
    _ = pb_path.write_text(PLAYBOOK)
    return build_pdg(pb_path, [])


def codes(build_context: BuildContext, **kwargs: bool) -> list[str]:
    return [f.code for f in run_all_checks(build_context, **kwargs)]


def describe_run_all_checks():
    def should_run_security_and_semantic_rules_sorted_by_location(
        build_context: BuildContext,
    ):
        results = run_all_checks(build_context)

        assert [(f.code, str(f.location)) for f in results] == [
            ("SEM002", "pb.yml:5:9"),
            ("SEC003", "pb.yml:7:7"),
        ]

    def should_only_run_security_rules(build_context: BuildContext):
        assert codes(build_context, enable_semantics=False) == ["SEC003"]

    def should_only_run_semantic_rules_without_graph_db(
        build_context: BuildContext, monkeypatch: pytest.MonkeyPatch
    ):
        def fail(*_args: object) -> None:
            pytest.fail("GraphDatabase should not be opened")

        monkeypatch.setattr("scansible.checks.GraphDatabase", fail)

        assert codes(build_context, enable_security=False) == ["SEM002"]

    def should_run_no_rules(build_context: BuildContext):
        assert not codes(build_context, enable_security=False, enable_semantics=False)
