"""Inline finding markers for rule tests.

Rule tests mark expected findings in their YAML source and compare them with
`assert_findings(rule, spec)` (`tests/checks/conftest.py`), which runs only that rule. A
marker is a whole-line comment that targets the nearest preceding non-marker line:

    - hosts: localhost
      vars:
        secret_password: sekrit
    #   ^ SEC003

`#   ^ CODE` marks the caret's column, `#< CODE` column 1. `^ hint` marks the hint
location, and labels (`^ SEC001 a`, `^ hint a`) pair findings and hints. `^ CODE: text`
also requires the summary to contain the text. Only code, innermost location and hint
are compared. A source without markers expects no findings. A marker can't sit inside a
multi-line plain scalar, so join such scalars onto one line.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple, Protocol

import re

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scansible.checks.base import Finding, RuleBase
    from scansible.utils.location import Location
    from tests._utils import ProjectSpec

#: A `Finding` reduced to its code, location and hint location, each location as an
#: innermost `path:line:column` string (without the `via` includer chain).
type ExpectedFinding = tuple[str, str, str | None]

#: `#  ^ CODE [label][: summary]` points at the caret's column of the nearest
#: preceding non-marker line, `#< ...` at its first column. CODE `hint` marks the
#: hint location of the finding with the same label.
_MARKER = re.compile(
    r"""
    \s*\#(?:\s*(?P<caret>\^)|<)
    \s*(?P<code>[^\s:]+)
    (?:\s+(?P<label>[^\s:]+))?
    (?::\s*(?P<summary>.*?))?
    \s*
    """,
    re.VERBOSE,
)
_ROLE_PREFIX = re.compile(r"roles/[^/]+/")


def _sort_key(finding: ExpectedFinding) -> tuple[str, str, str]:
    return (finding[0], finding[1], finding[2] or "")


def _format_location(location: Location) -> str:
    """Format as `path:line:column`, without the includer chain."""
    return f"{location.path}:{location.start.line}:{location.start.column}"


def _simplify_finding(finding: Finding) -> ExpectedFinding:
    hint = finding.hint_location
    return (
        finding.code,
        _format_location(finding.location),
        _format_location(hint) if hint is not None else None,
    )


def simplify(findings: list[Finding]) -> list[tuple[ExpectedFinding, str]]:
    """Simplify findings, paired with their summary, in `parse_markers` order."""
    simplified = [(_simplify_finding(f), f.summary) for f in findings]
    return sorted(simplified, key=lambda pair: _sort_key(pair[0]))


class MarkedFinding(NamedTuple):
    """A finding marked in a test source."""

    finding: ExpectedFinding
    #: Text the finding's summary must contain, if given.
    summary: str | None


def parse_markers(files: Mapping[str, str]) -> list[MarkedFinding]:
    """Collect the findings marked in the given dedented files."""
    findings: dict[str | None, tuple[str, str, str | None]] = {}
    hints: dict[str | None, str] = {}
    for path, content in files.items():
        # FIXME: Findings in roles report role-relative paths, they should report
        # full project paths instead.
        reported_path = _ROLE_PREFIX.sub("", path, count=1)
        target: int | None = None
        for lineno, line in enumerate(content.splitlines(), start=1):
            marker = _MARKER.fullmatch(line)
            if marker is None:
                target = lineno
                continue
            if target is None:
                raise ValueError(f"marker before any source line in {path}: {line}")
            column = line.index("^") + 1 if marker["caret"] else 1
            location = f"{reported_path}:{target}:{column}"
            code, label, summary = marker["code"], marker["label"], marker["summary"]
            if code == "hint":
                if summary is not None:
                    raise ValueError(f"hint marker with a summary: {line}")
                if label in hints:
                    raise ValueError(f"duplicate hint marker {label=}")
                hints[label] = location
            else:
                if label in findings:
                    raise ValueError(f"duplicate finding marker {label=}")
                findings[label] = (code, location, summary)

    if unpaired := hints.keys() - findings.keys():
        raise ValueError(
            f"hint markers without a finding: {sorted(map(str, unpaired))}"
        )
    marked = [
        MarkedFinding((code, location, hints.get(label)), summary)
        for label, (code, location, summary) in findings.items()
    ]
    return sorted(marked, key=lambda m: _sort_key(m.finding))


class AssertFindings(Protocol):
    """Type of the `assert_findings` fixture."""

    def __call__(
        self, rule: RuleBase, spec: ProjectSpec, *, path: str = "main.yml"
    ) -> None:
        """Run rule on spec's entrypoint at path and compare with the spec's markers."""
        ...
