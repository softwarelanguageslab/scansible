# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

import pytest

from scansible.checks.base import Finding
from scansible.checks.reporter import TerminalReporter
from scansible.console import make_console
from scansible.pdg.representation import NodeLocation
from scansible.utils.location import LineColumn

if TYPE_CHECKING:
    from tests._utils import MakeProject

SOURCE = "- name: first\n  file:\n    path: /tmp/x\n"


def loc(
    line: int,
    col: int,
    end: tuple[int, int] | None = None,
    *,
    path: str = "main.yml",
    includer: NodeLocation | None = None,
) -> NodeLocation:
    end_pos = LineColumn(*end) if end else LineColumn(line, col + 1)
    return NodeLocation(path, LineColumn(line, col), end_pos, includer)


def finding(
    location: NodeLocation, code: str = "SEC001", **kwargs: str | NodeLocation
) -> Finding:
    return Finding(code=code, summary="something is wrong", location=location, **kwargs)  # pyright: ignore[reportArgumentType]


class ReportFindings(Protocol):
    """Type of the `report_findings` fixture."""

    def __call__(self, *findings: Finding) -> str:
        """Report findings on a project containing `SOURCE` and return the output."""
        ...


@pytest.fixture
def report_findings(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> ReportFindings:
    console = make_console(record=True, width=120)
    monkeypatch.setattr("scansible.checks.reporter.console", console)
    reporter = TerminalReporter(make_project(SOURCE))

    def report(*findings: Finding) -> str:
        reporter.report_results(list(findings))
        return console.export_text()

    return report


def describe_summary():
    def should_report_no_findings(report_findings: ReportFindings):
        assert "All checks passed" in report_findings()

    def should_report_single_finding(report_findings: ReportFindings):
        assert "Found 1 error." in report_findings(finding(loc(1, 3)))

    def should_report_multiple_findings(report_findings: ReportFindings):
        text = report_findings(finding(loc(1, 3)), finding(loc(2, 3)))
        assert "Found 2 errors." in text

    def should_deduplicate_findings(report_findings: ReportFindings):
        text = report_findings(finding(loc(1, 3)), finding(loc(1, 3)))
        assert "Found 1 error." in text
        assert text.count("SEC001") == 1

    def should_sort_by_location(report_findings: ReportFindings):
        text = report_findings(
            finding(loc(3, 5), code="SECOND"),
            finding(loc(1, 3), code="FIRST"),
        )
        assert text.index("FIRST") < text.index("SECOND")


def describe_code_frame():
    def should_show_only_span_line_on_first_line(report_findings: ReportFindings):
        text = report_findings(finding(loc(1, 3)))
        assert "--> main.yml:1:3" in text
        assert "1 | - name: first" in text
        assert "2 |" not in text

    def should_show_previous_line(report_findings: ReportFindings):
        text = report_findings(finding(loc(3, 5)))
        assert "2 |   file:" in text
        assert "3 |     path: /tmp/x" in text

    def should_underline_single_line_span(report_findings: ReportFindings):
        text = report_findings(finding(loc(1, 3, (1, 7))))
        assert "  |   ^^^^\n" in text

    def should_underline_to_end_of_line_for_multiline_span(
        report_findings: ReportFindings,
    ):
        text = report_findings(finding(loc(1, 3, (3, 1))))
        assert "  |   ^^^^^^^^^^^\n" in text


def describe_degradation():
    def should_omit_frame_for_missing_file(report_findings: ReportFindings):
        text = report_findings(finding(loc(1, 3, path="missing.yml")))
        assert "--> missing.yml:1:3" in text
        assert "|" not in text

    def should_omit_frame_for_line_past_eof(report_findings: ReportFindings):
        text = report_findings(finding(loc(10, 1)))
        assert "--> main.yml:10:1" in text
        assert "|" not in text

    def should_omit_synthetic_location(report_findings: ReportFindings):
        text = report_findings(finding(NodeLocation.synthetic()))
        assert "SEC001" in text
        assert "-->" not in text


def describe_notes():
    def should_show_hint(report_findings: ReportFindings):
        f = finding(loc(1, 3), hint_location=loc(3, 5), hint_text="defined here")
        text = report_findings(f)
        assert "note: defined here" in text
        assert "--> main.yml:3:5" in text

    def should_show_explanation(report_findings: ReportFindings):
        text = report_findings(finding(loc(1, 3), explanation="because reasons"))
        assert "note: because reasons" in text

    def should_show_includer_chain(report_findings: ReportFindings):
        outer = loc(4, 3, path="site.yml")
        inner = loc(2, 5, path="tasks/a.yml", includer=outer)
        text = report_findings(finding(loc(1, 3, includer=inner)))
        assert "note: included via tasks/a.yml:2:5" in text
        assert "note: included via site.yml:4:3" in text
        assert text.index("tasks/a.yml") < text.index("site.yml")
