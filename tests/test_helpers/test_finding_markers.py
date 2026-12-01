# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from textwrap import dedent

import pytest

from tests.checks._utils import MarkedFinding, parse_markers

if TYPE_CHECKING:
    from tests.checks._utils import ExpectedFinding


def _parse(source: str) -> list[ExpectedFinding]:
    return [m.finding for m in parse_markers({"main.yml": dedent(source)})]


def describe_parse_markers():
    def finds_no_findings_without_markers():
        source = """
            - hosts: localhost
              tasks:
                - debug: msg=test
        """

        assert _parse(source) == []

    def ignores_ordinary_comments():
        source = """
            # just a comment
            - hosts: localhost  # trailing
              tasks: []
        """

        assert _parse(source) == []

    def marks_caret_column_of_previous_line():
        source = """
            - hosts: localhost
              tasks:
                - debug: msg=test
            #     ^ SEC001
        """

        assert _parse(source) == [("SEC001", "main.yml:4:7", None)]

    def marks_first_column_with_angle():
        source = """
            a: 123
            #< SEM003
        """

        assert _parse(source) == [("SEM003", "main.yml:2:1", None)]

    def pairs_unlabeled_finding_and_hint():
        source = """
            - debug: msg=test
            # ^ SEC001
              become_user: admin
            #              ^ hint
        """

        assert _parse(source) == [("SEC001", "main.yml:2:3", "main.yml:4:16")]

    def targets_same_line_with_stacked_markers():
        source = """
            - debug: msg=test
            # ^ SEC001
            #        ^ hint
        """

        assert _parse(source) == [("SEC001", "main.yml:2:3", "main.yml:2:10")]

    def pairs_labeled_findings_and_hints():
        source = """
            - debug: msg=a
            # ^ SEC001 a
            #        ^ hint b
            - debug: msg=b
            # ^ SEC002 b
            #        ^ hint a
        """

        assert _parse(source) == [
            ("SEC001", "main.yml:2:3", "main.yml:5:10"),
            ("SEC002", "main.yml:5:3", "main.yml:2:10"),
        ]

    def reads_markers_across_files():
        files = {
            "main.yml": dedent("""
                - hosts: localhost
                  roles:
                    - role: r
                #           ^ SEC001
            """),
            "roles/r/tasks/main.yml": dedent("""
                - debug: msg=test
                #        ^ hint
            """),
        }

        assert [m.finding for m in parse_markers(files)] == [
            ("SEC001", "main.yml:4:13", "tasks/main.yml:2:10")
        ]

    def reads_optional_summary_fragments():
        source = """
            - debug: msg=a
            # ^ SEM001 a: redefined dependency
            - debug: msg=b
            #< SEM001 b
            #        ^ hint b
        """

        assert parse_markers({"main.yml": dedent(source)}) == [
            MarkedFinding(("SEM001", "main.yml:2:3", None), "redefined dependency"),
            MarkedFinding(("SEM001", "main.yml:4:1", "main.yml:4:10"), None),
        ]

    @pytest.mark.parametrize(
        ("source", "match"),
        [
            (
                """
                - debug: msg=test
                # ^ hint
                """,
                "without a finding",
            ),
            (
                """
                - debug: msg=test
                # ^ SEC001
                # ^ SEC002
                """,
                "duplicate finding marker",
            ),
            (
                """
                - debug: msg=test
                # ^ SEC001
                # ^ hint
                # ^ hint
                """,
                "duplicate hint marker",
            ),
            ("# ^ SEC001\n", "marker before any source line"),
            (
                """
                - debug: msg=test
                # ^ SEC001
                # ^ hint: text
                """,
                "hint marker with a summary",
            ),
        ],
        ids=[
            "unpaired_hint",
            "duplicate_finding",
            "duplicate_hint",
            "no_target",
            "hint_summary",
        ],
    )
    def rejects_malformed_markers(source: str, match: str):
        with pytest.raises(ValueError, match=match):
            _ = _parse(source)
