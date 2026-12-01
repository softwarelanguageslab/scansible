from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.base import CheckContext
from scansible.checks.security.db import GraphDatabase
from scansible.checks.security.rules.base import GraphDBRule
from scansible.pdg import build_pdg
from tests._utils import spec_files

from ._utils import parse_markers, simplify

if TYPE_CHECKING:
    from scansible.checks.base import RuleBase
    from tests._utils import MakeProject, ProjectSpec

    from ._utils import AssertFindings


@pytest.fixture
def assert_findings(make_project: MakeProject) -> AssertFindings:
    def check(rule: RuleBase, spec: ProjectSpec, *, path: str = "main.yml") -> None:
        root = make_project(spec, default_path=path)
        graph = build_pdg(root / path, []).graph
        if isinstance(rule, GraphDBRule):
            with GraphDatabase(graph) as db:
                findings = rule.check(CheckContext(graph, db))
        else:
            findings = rule.check(CheckContext(graph))

        actual = simplify(findings)
        marked = parse_markers(spec_files(spec, default_path=path))
        assert [finding for finding, _ in actual] == [m.finding for m in marked]
        for (_, summary), m in zip(actual, marked, strict=True):
            if m.summary is not None:
                assert m.summary in summary

    return check
