from __future__ import annotations

from typing import TYPE_CHECKING

import importlib
from textwrap import dedent

import pytest
from click.testing import CliRunner

from scansible import cli
from scansible.console import configure_logging
from tests._constants import FINDINGS_PLAYBOOK

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path
    from types import ModuleType

    from tests._utils import MakeProject

COMMANDS = [
    "build-pdg",
    "check",
    "check-all",
    "sca",
    "extract-dependencies",
    "bulk-build",
]


def sca_module() -> ModuleType:
    # `scansible.sca` as an attribute is shadowed by the click command of the same name.
    return importlib.import_module("scansible.sca")


def recorder(calls: list[tuple[object, ...]]) -> Callable[..., None]:
    def record(*args: object) -> None:
        calls.append(args)

    return record


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    yield
    # The cli reconfigures the global logger (bulk-build removes all handlers).
    configure_logging("DEBUG")


@pytest.fixture
def playbook(make_project: MakeProject) -> Path:
    return make_project(FINDINGS_PLAYBOOK) / "main.yml"


def describe_cli_group():
    def should_list_all_commands(runner: CliRunner):
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        for command in COMMANDS:
            assert command in result.output

    def should_reject_verbose_together_with_quiet(runner: CliRunner):
        result = runner.invoke(cli, ["-v", "-q", "build-pdg", "--help"])

        assert result.exit_code != 0
        assert "mutually exclusive" in result.output

    @pytest.mark.parametrize("flags", [[], ["-v"], ["-vv"], ["-q"]])
    def should_accept_verbosity_flags(runner: CliRunner, flags: list[str]):
        result = runner.invoke(cli, [*flags, "build-pdg", "--help"])

        assert result.exit_code == 0

    @pytest.mark.parametrize("command", COMMANDS)
    def should_show_help_for_each_command(runner: CliRunner, command: str):
        result = runner.invoke(cli, [command, "--help"])

        assert result.exit_code == 0
        assert "Usage:" in result.output


def describe_build_pdg():
    def should_write_neo4j_output_to_stdout(runner: CliRunner, playbook: Path):
        result = runner.invoke(cli, ["build-pdg", str(playbook)])

        assert result.exit_code == 0, result.output
        assert "CREATE" in result.output

    def should_write_graphviz_output_to_file(
        runner: CliRunner, playbook: Path, tmp_path: Path
    ):
        out = tmp_path / "out.dot"

        result = runner.invoke(
            cli,
            [
                "build-pdg",
                "-f",
                "graphviz",
                "-t",
                "playbook",
                "-o",
                str(out),
                str(playbook),
            ],
        )

        assert result.exit_code == 0, result.output
        assert out.read_text().lstrip().startswith("digraph")

    def should_write_build_errors_file(
        runner: CliRunner, playbook: Path, tmp_path: Path
    ):
        errors = tmp_path / "errors.txt"

        result = runner.invoke(
            cli, ["build-pdg", "--errors", str(errors), str(playbook)]
        )

        assert result.exit_code == 0, result.output
        assert errors.exists()

    def should_fail_for_missing_project(runner: CliRunner, tmp_path: Path):
        result = runner.invoke(cli, ["build-pdg", str(tmp_path / "missing")])

        assert result.exit_code == 2


def describe_check():
    def should_report_findings(runner: CliRunner, playbook: Path):
        result = runner.invoke(cli, ["check", str(playbook)])

        assert result.exit_code == 0, result.output
        assert "SEM002" in result.output
        assert "SEC003" in result.output

    def should_skip_semantic_rules(runner: CliRunner, playbook: Path):
        result = runner.invoke(cli, ["check", "--skip-semantics", str(playbook)])

        assert result.exit_code == 0, result.output
        assert "SEM002" not in result.output
        assert "SEC003" in result.output

    def should_skip_security_rules(runner: CliRunner, playbook: Path):
        result = runner.invoke(cli, ["check", "--skip-security", str(playbook)])

        assert result.exit_code == 0, result.output
        assert "SEM002" in result.output
        assert "SEC003" not in result.output


def describe_check_all():
    def should_report_findings_for_given_file(
        runner: CliRunner, make_project: MakeProject
    ):
        root = make_project(FINDINGS_PLAYBOOK)

        result = runner.invoke(cli, ["check-all", str(root), str(root / "main.yml")])

        assert result.exit_code == 0, result.output
        assert "SEM002" in result.output
        assert "SEC003" in result.output

    def should_ignore_findings_in_other_files(
        runner: CliRunner, make_project: MakeProject
    ):
        other = """
            - hosts: localhost
              tasks:
                - debug: msg=hi
        """
        root = make_project({"main.yml": FINDINGS_PLAYBOOK, "other.yml": other})

        result = runner.invoke(cli, ["check-all", str(root), str(root / "other.yml")])

        assert result.exit_code == 0, result.output
        assert "SEM002" not in result.output


def describe_sca():
    def should_pass_arguments_to_scan_project(
        runner: CliRunner,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ):
        # FIXME: patched because the real SCA needs the Scala jar; run the real SCA here later.
        calls: list[tuple[object, ...]] = []
        monkeypatch.setattr(sca_module(), "scan_project", recorder(calls))
        project = tmp_path / "proj"
        project.mkdir()
        out = tmp_path / "out"

        result = runner.invoke(
            cli, ["sca", "--role-search-path", str(tmp_path), str(project), str(out)]
        )

        assert result.exit_code == 0, result.output
        assert calls == [(project.resolve(), out.resolve(), [tmp_path])]


def describe_extract_dependencies():
    def should_pass_arguments_to_extract_dependencies(
        runner: CliRunner,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ):
        # FIXME: patched because the real SCA needs the Scala jar; run the real SCA here later.
        calls: list[tuple[object, ...]] = []
        monkeypatch.setattr(sca_module(), "extract_dependencies", recorder(calls))
        project = tmp_path / "proj"
        project.mkdir()
        out = tmp_path / "deps.json"

        result = runner.invoke(cli, ["extract-dependencies", str(project), str(out)])

        assert result.exit_code == 0, result.output
        assert calls == [(project.resolve(), out.resolve())]


def describe_bulk_build():
    @pytest.fixture
    def repos(make_project: MakeProject) -> Path:
        return make_project({"repos/owner/repo/main.yml": FINDINGS_PLAYBOOK}) / "repos"

    def should_build_each_entrypoint(runner: CliRunner, repos: Path, tmp_path: Path):
        inp = tmp_path / "input.csv"
        _ = inp.write_text(
            dedent("""\
                repo,relative_path,type
                owner/repo,main.yml,playbook
            """)
        )
        out = tmp_path / "out"

        result = runner.invoke(cli, ["bulk-build", str(inp), str(repos), str(out)])

        assert result.exit_code == 0, result.output
        assert (out / "owner" / "repo-main.yml.txt").read_text()
        failed = (out / "failed.csv").read_text().splitlines()
        assert failed == ["repo,relative_path,type"]

    def should_record_failed_entrypoints(
        runner: CliRunner, repos: Path, tmp_path: Path
    ):
        inp = tmp_path / "input.csv"
        _ = inp.write_text(
            dedent("""\
                repo,relative_path,type
                owner/repo,missing.yml,playbook
            """)
        )
        out = tmp_path / "out"

        result = runner.invoke(cli, ["bulk-build", str(inp), str(repos), str(out)])

        assert result.exit_code == 0, result.output
        failed = (out / "failed.csv").read_text().splitlines()
        assert failed == ["repo,relative_path,type", "owner/repo,missing.yml,playbook"]
