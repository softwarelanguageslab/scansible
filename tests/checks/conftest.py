from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.checks.base import CheckContext
from scansible.checks.security.db import GraphDatabase
from scansible.checks.security.rules.base import GraphDBRule
from tests._utils import spec_files

from ._utils import parse_markers, simplify

if TYPE_CHECKING:
    from scansible.checks.base import RuleBase
    from tests._utils import BuildGraph, ProjectSpec

    from ._utils import AssertFindings


@pytest.fixture
def assert_findings(build_graph: BuildGraph) -> AssertFindings:
    def check(rule: RuleBase, spec: ProjectSpec, *, path: str = "main.yml") -> None:
        graph = build_graph(spec, path=path)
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
