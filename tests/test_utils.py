from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

import pytest

from scansible.ast import TaskFile
from scansible.utils import ProjectPath, SourceFileMap, find_all_files, find_file

if TYPE_CHECKING:
    from tests._utils import MakeProject


def describe_source_file_map():
    f1 = object()
    f2 = object()

    def describe_empty_file_map():
        files = SourceFileMap[TaskFile]([])

        def should_be_empty():
            assert len(files) == 0

        def should_be_falsy():
            assert not files

        def should_not_contain_key():
            assert "test" not in files

        def should_raise_keyerror():
            with pytest.raises(KeyError):
                files["test"]

    def describe_populated_file_map():
        files = SourceFileMap[object]([("main.yml", f1), ("other.yaml", f2)])

        def should_have_length():
            assert len(files) == 2

        def should_be_truthy():
            assert files

        def should_contain_both_keys():
            assert "main" in files
            assert "other" in files

        def should_not_contain_other_key():
            assert "yet-another" not in files

        def should_return_files():
            assert files["main"] is f1
            assert files["other"] is f2

    def describe_file_map_with_conflicting_extensions():
        files = SourceFileMap[object]([("main.yml", f1), ("main.yaml", f2)])

        def should_have_length():
            assert len(files) == 2

        def should_be_truthy():
            assert files

        def should_contain_key():
            assert "main" in files

        def should_prefer_yml():
            assert files["main"] is f1

        def should_enable_indexing_with_extension():
            assert files["main.yml"] is f1
            assert files["main.yaml"] is f2

    def describe_file_map_with_subdirectory():
        files = SourceFileMap[object](
            [("tasks/main.yml", f1), ("tasks/other.yaml", f2)]
        )

        def should_contain_both_keys():
            assert "tasks/main" in files
            assert "tasks/other" in files

        def should_return_files():
            assert files["tasks/main"] is f1
            assert files["tasks/other"] is f2

    def describe_file_map_with_subdirectory_and_prefix():
        files = SourceFileMap[object](
            [("tasks/main.yml", f1), ("tasks/other.yaml", f2)], prefix="tasks/"
        )

        def should_contain_both_keys():
            assert "main" in files
            assert "other" in files

        def should_contain_prefixed_keys():
            assert "tasks/main" in files
            assert "tasks/other" in files

        def should_return_files():
            assert files["main"] is f1
            assert files["other"] is f2

        def should_return_prefixed_files():
            assert files["tasks/main"] is f1
            assert files["tasks/other"] is f2


def describe_project_path():
    @pytest.fixture
    def root(tmp_path: Path) -> Path:
        root = tmp_path / "root"
        root.mkdir()
        return root

    def describe_ctor():
        @pytest.mark.parametrize(
            "child_path",
            ["meta/main.yml", Path("meta/main.yml"), Path("meta/main.yml").absolute()],
        )
        def should_support_various_types_of_child_paths(child_path: str | Path):
            pp = ProjectPath(Path().absolute(), child_path)

            assert pp.root == Path().absolute()
            assert pp.relative == Path("meta/main.yml")
            assert pp.absolute == Path("meta/main.yml").absolute()

        def should_reject_relative_root_paths():
            with pytest.raises(ValueError, match="absolute path"):
                _ = ProjectPath(Path(), "test.yml")

        def should_reject_absolute_child_outside_root(root: Path, tmp_path: Path):
            outside = tmp_path / "outside" / "secret.yml"

            with pytest.raises(ValueError, match="escapes project root"):
                _ = ProjectPath(root, outside)

        @pytest.mark.parametrize(
            "child_path",
            [
                pytest.param("../outside/secret.yml", id="parent"),
                pytest.param("a/b/../../../outside/secret.yml", id="nested"),
            ],
        )
        def should_reject_relative_child_escaping_root(root: Path, child_path: str):
            with pytest.raises(ValueError, match="escapes project root"):
                _ = ProjectPath(root, child_path)

        @pytest.mark.parametrize(
            ("child_path", "expected"),
            [
                pytest.param("subdir/../main.yml", "main.yml", id="file"),
                pytest.param("subdir/..", ".", id="root itself"),
            ],
        )
        def should_accept_relative_child_that_stays_within_root(
            root: Path, child_path: str, expected: str
        ):
            pp = ProjectPath(root, child_path)

            assert pp.absolute == root / expected

    def describe_from_root():
        def should_construct_correct_path():
            pp = ProjectPath.from_root(Path().absolute())

            assert pp.root == Path().absolute()
            assert pp.absolute == Path().absolute()
            assert pp.relative == Path()

    def describe_join():
        @pytest.mark.parametrize(
            "child_path", ["main.yml", Path("main.yml"), Path("main.yml").absolute()]
        )
        def should_support_various_types_of_child_paths(child_path: str | Path):
            rpp = ProjectPath.from_root(Path().absolute())
            pp = rpp.join(child_path)

            assert pp.root == rpp.root
            assert pp.relative == Path("main.yml")
            assert pp.absolute == Path("main.yml").absolute()

        def should_remember_root_path():
            rpp = ProjectPath.from_root(Path().absolute())
            pp1 = rpp.join("meta")
            pp2 = pp1.join("main.yml")

            assert pp2.root == rpp.root
            assert pp2.relative == Path("meta/main.yml")

        def should_reject_child_escaping_root(root: Path, tmp_path: Path):
            outside = tmp_path / "outside" / "main.yml"

            rpp = ProjectPath.from_root(root)
            with pytest.raises(ValueError, match="escapes project root"):
                _ = rpp.join(outside)

        def should_reject_relative_escape_from_nested_path(root: Path):
            rpp = ProjectPath.from_root(root).join("tasks")
            with pytest.raises(ValueError, match="escapes project root"):
                _ = rpp.join("../../outside/main.yml")

        def should_accept_relative_escape_that_stays_within_root(root: Path):
            rpp = ProjectPath.from_root(root).join("tasks")
            pp = rpp.join("../vars/main.yml")

            assert pp.absolute == root / "vars" / "main.yml"


def describe_find_file():
    @pytest.mark.parametrize("ext", ["yml", "yaml", "json"])
    def should_find_valid_files(make_project: MakeProject, ext: str):
        root = make_project({f"test.{ext}": ""})

        result = find_file(ProjectPath.from_root(root), "test")

        assert result is not None
        assert result.relative == Path(f"test.{ext}")

    def should_not_find_files_that_dont_exist(make_project: MakeProject):
        result = find_file(ProjectPath.from_root(make_project({})), "test")

        assert result is None


def describe_find_all_files():
    def should_find_all_files(make_project: MakeProject):
        rp = ProjectPath.from_root(make_project({"test.yml": "", "main.yml": ""}))

        result = find_all_files(rp)

        assert {child.absolute for child in result} == {
            rp.absolute / "test.yml",
            rp.absolute / "main.yml",
        }

    def should_find_files_in_nested_dirs(make_project: MakeProject):
        rp = ProjectPath.from_root(make_project({"test.yml": "", "tasks/main.yml": ""}))

        result = find_all_files(rp)

        assert {child.absolute for child in result} == {
            rp.absolute / "test.yml",
            rp.absolute / "tasks" / "main.yml",
        }

    def should_ignore_files_with_unknown_extensions(make_project: MakeProject):
        rp = ProjectPath.from_root(make_project({"test.txt": ""}))

        result = find_all_files(rp)

        assert not list(result)
