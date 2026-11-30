# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

from scansible.ast import ExtractionContext

from .._constants import BROKEN_TASKS, FULL_ROLE, MINIMAL_ROLE

if TYPE_CHECKING:
    from .._utils import LoadRole


def describe_extracting_roles():
    def extracts_correct_roles(load_role: LoadRole):
        result = load_role(FULL_ROLE)

        assert result.path == Path()
        tf = result.main_tasks_file
        assert tf is not None
        assert len(result.task_files) == 1
        assert tf == result.task_files["main"]
        assert tf.path == Path("tasks/main.yml")
        assert len(tf.tasks) == 2
        mf = result.meta_file
        assert mf is not None
        assert mf.path == Path("meta/main.yml")
        assert len(mf.metablock.platforms) == 1
        assert not mf.metablock.dependencies
        vf = result.main_vars_file
        assert vf is not None
        assert len(result.role_var_files) == 1
        assert vf == result.role_var_files["main"]
        assert vf.path == Path("vars/main.yml")
        assert vf.variables == {"b": 456}
        df = result.main_defaults_file
        assert df is not None
        assert len(result.default_var_files) == 1
        assert df == result.default_var_files["main"]
        assert df.path == Path("defaults/main.yml")
        assert df.variables == {"a": 123}
        hf = result.main_handlers_file
        assert hf is not None
        assert len(result.handler_files) == 1
        assert hf == result.handler_files["main"]
        assert hf.path == Path("handlers/main.yml")
        assert len(hf.handlers) == 1

    def extracts_roles_with_files_missing(load_role: LoadRole):
        result = load_role(MINIMAL_ROLE)

        assert result.path == Path()
        assert len(result.task_files) == 1
        assert len(result.default_var_files) == 1
        assert len(result.role_var_files) == 0
        assert len(result.handler_files) == 0
        assert result.meta_file is None
        assert result.main_tasks_file is not None
        assert result.main_defaults_file is not None
        assert result.main_vars_file is None
        assert result.main_handlers_file is None

    def extracts_roles_with_broken_files(load_role: LoadRole):
        spec = {**MINIMAL_ROLE, "tasks/main.yml": BROKEN_TASKS}
        ctx = ExtractionContext(lenient=False)

        result = load_role(spec, ctx=ctx)

        assert result.path == Path()
        assert len(result.task_files) == 0
        assert len(result.default_var_files) == 1
        assert len(result.role_var_files) == 0
        assert len(result.handler_files) == 0
        assert result.meta_file is None
        assert result.main_tasks_file is None
        assert result.main_defaults_file is not None
        assert result.main_vars_file is None
        assert result.main_handlers_file is None
        assert len(ctx.broken_files) == 1
        assert ctx.broken_files[0].path == Path("tasks/main.yml")

    def extracts_roles_with_broken_meta_file(load_role: LoadRole):
        broken_meta = """
            galaxy_info:
                - test
                - test2
        """
        spec = {**MINIMAL_ROLE, "meta/main.yml": broken_meta}
        ctx = ExtractionContext(lenient=False)

        result = load_role(spec, ctx=ctx)

        assert result.path == Path()
        assert result.meta_file is None
        assert len(result.task_files) == 1
        assert len(result.default_var_files) == 1
        assert len(ctx.broken_files) == 1
        assert ctx.broken_files[0].path == Path("meta/main.yml")

    def extracts_roles_with_non_main_files(load_role: LoadRole):
        main_tasks = """
            - file:
                path: hello
            - import_tasks: other.yml
        """
        other_tasks = """
            - apt:
                name: test
        """
        spec = {
            **MINIMAL_ROLE,
            "tasks/main.yml": main_tasks,
            "tasks/other.yml": other_tasks,
        }

        result = load_role(spec, extract_all=True)

        assert result.path == Path()
        assert len(result.task_files) == 2
        assert len(result.default_var_files) == 1
        assert len(result.role_var_files) == 0
        assert len(result.handler_files) == 0
        assert result.meta_file is None
        assert result.main_tasks_file == result.task_files["main"]
        assert result.main_defaults_file is not None
        assert result.main_vars_file is None
        assert result.main_handlers_file is None
        assert "other" in result.task_files
        other = result.task_files["other"]
        assert other.path == Path("tasks/other.yml")
        assert len(other.tasks) == 1
