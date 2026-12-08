from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

import pytest

from scansible.utils.entrypoints import find_entrypoints, is_entrypoint
from tests._utils import write_project

if TYPE_CHECKING:
    from pathlib import Path

    from tests._utils import MakeProject, ProjectSpec

PLAYBOOK = "- hosts: all\n  tasks: []\n"
TASKS = "- debug:\n"


class MakeRole(Protocol):
    """Type of the `make_role` fixture."""

    def __call__(self, rel_path: str, suffix: str = "yml") -> Path:
        """Write a role with a tasks/main file and return its directory."""
        ...


class MakeFile(Protocol):
    """Type of the `make_file` fixture."""

    def __call__(self, rel_path: str, source: str) -> Path:
        """Write source to a file and return its path."""
        ...


# pytest's tmp_path names contain "test", which find_entrypoints skips, so the
# project lives in a differently named subdirectory.
@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    root.mkdir()
    return root


@pytest.fixture
def make_project(root: Path) -> MakeProject:
    """Like the global `make_project`, but writes the project to `root`."""

    def make(spec: ProjectSpec, *, default_path: str = "main.yml") -> Path:
        return write_project(root, spec, default_path=default_path)

    return make


@pytest.fixture
def make_role(make_project: MakeProject) -> MakeRole:
    def make(rel_path: str, suffix: str = "yml") -> Path:
        return make_project({f"{rel_path}/tasks/main.{suffix}": TASKS}) / rel_path

    return make


@pytest.fixture
def make_file(make_project: MakeProject) -> MakeFile:
    def make(rel_path: str, source: str) -> Path:
        return make_project({rel_path: source}) / rel_path

    return make


def describe_is_entrypoint():
    def describe_directories():
        @pytest.mark.parametrize("suffix", ["yml", "yaml"])
        def should_accept_roles_with_tasks_main(make_role: MakeRole, suffix: str):
            assert is_entrypoint(make_role("role", suffix))

        @pytest.mark.parametrize(
            "name", [".role", "test", "MyTests", "molecule", "Molecule"]
        )
        def should_reject_hidden_test_and_molecule_roles(
            make_role: MakeRole, name: str
        ):
            assert not is_entrypoint(make_role(name))

        def should_reject_directories_without_tasks_main(make_project: MakeProject):
            root = make_project({"plain/tasks/other.yml": TASKS})
            assert not is_entrypoint(root / "plain")

    def describe_files():
        @pytest.mark.parametrize(
            ("path", "source"),
            [
                ("play.yml", PLAYBOOK),
                ("play.yaml", PLAYBOOK),
                ("play.YML", PLAYBOOK),
                pytest.param(
                    "play.yml", "- import_playbook: other.yml\n", id="playbook import"
                ),
            ],
        )
        def should_accept_playbooks(make_file: MakeFile, path: str, source: str):
            assert is_entrypoint(make_file(path, source))

        @pytest.mark.parametrize(
            ("path", "source"),
            [
                pytest.param(".play.yml", PLAYBOOK, id="hidden"),
                pytest.param("test_play.yml", PLAYBOOK, id="test file"),
                pytest.param("play.txt", PLAYBOOK, id="wrong suffix"),
                pytest.param("play.yml", "foo: bar\n", id="no hosts or import"),
                pytest.param("play.yml", "hosts: [unclosed\n", id="unparseable"),
                pytest.param("play.yml", "hosts: all\n", id="top-level mapping"),
                pytest.param("play.yml", "- hosts\n- all\n", id="non-mapping items"),
                pytest.param(
                    "play.yml",
                    "- hosts: all\n- name: not a play\n",
                    id="item without hosts or import",
                ),
            ],
        )
        def should_reject_non_playbooks(make_file: MakeFile, path: str, source: str):
            assert not is_entrypoint(make_file(path, source))


def describe_find_entrypoints():
    def should_find_nothing_in_empty_directory(root: Path):
        assert find_entrypoints(root) == []

    def should_find_nested_roles(root: Path, make_role: MakeRole):
        role = make_role("a/b/role")
        assert find_entrypoints(root) == [(role.resolve(), "role")]

    def should_find_nested_playbooks(root: Path, make_file: MakeFile):
        playbook = make_file("a/play.yml", PLAYBOOK)
        assert find_entrypoints(root) == [(playbook.resolve(), "playbook")]

    def should_find_root_itself_if_it_is_an_entrypoint(root: Path, make_role: MakeRole):
        _ = make_role(".")
        assert find_entrypoints(root) == [(root.resolve(), "role")]

    def should_find_roles_and_playbooks_together(
        root: Path, make_role: MakeRole, make_file: MakeFile
    ):
        role = make_role("role")
        playbook = make_file("site.yml", PLAYBOOK)
        _ = make_file("vars.yml", "foo: bar\n")
        assert sorted(find_entrypoints(root)) == [
            (role.resolve(), "role"),
            (playbook.resolve(), "playbook"),
        ]

    @pytest.mark.parametrize("name", [".hidden", "tests", "molecule"])
    def should_not_descend_into_skipped_directories(
        root: Path, make_role: MakeRole, make_file: MakeFile, name: str
    ):
        _ = make_file(f"{name}/play.yml", PLAYBOOK)
        _ = make_role(f"{name}/role")
        assert find_entrypoints(root) == []

    def should_resolve_symlinked_root(root: Path, make_role: MakeRole, tmp_path: Path):
        _ = make_role("role")
        link = tmp_path / "link"
        link.symlink_to(root, target_is_directory=True)
        assert find_entrypoints(link) == [(root.resolve() / "role", "role")]

    def should_skip_symlinked_children(root: Path, tmp_path: Path):
        target = write_project(tmp_path / "elsewhere", {"tasks/main.yml": TASKS})
        root.joinpath("link").symlink_to(target, target_is_directory=True)
        assert find_entrypoints(root) == []
