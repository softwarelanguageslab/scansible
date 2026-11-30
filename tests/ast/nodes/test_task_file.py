# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

import pytest
from pydantic import ValidationError

from scansible.ast import Block, ExtractionContext, Task, TaskFile

if TYPE_CHECKING:
    from .._utils import LoadFile


MALFORMED_ENTRIES = pytest.mark.parametrize(
    "source",
    [
        """
        - name: test
          file:
            path: test.txt
          apt:
            name: test.txt
        """,
        """
        - rescue:
            - file: {}
        """,
    ],
    ids=["task", "block"],
)


def describe_extracting_tasks_file():
    def extracts_standard_task_files(load_file: LoadFile):
        source = """
            - name: hello world
              file:
                path: hello
            - block:
                - name: test
                  test: {}
        """

        result = load_file(TaskFile, source)

        assert result.path == Path("main.yml")
        assert len(result.tasks) == 2
        assert isinstance(result.tasks[0], Task)
        assert isinstance(result.tasks[1], Block)

    def allows_task_files_to_be_empty(load_file: LoadFile):
        result = load_file(TaskFile, "# just a comment")

        assert result.path == Path("main.yml")
        assert not result.tasks

    @pytest.mark.parametrize(
        "source", ["hello: world", "hello world"], ids=["dict", "string"]
    )
    def rejects_invalid_files(load_file: LoadFile, source: str):
        with pytest.raises(ValueError, match="Expected a sequence"):
            _ = load_file(TaskFile, source)

    @MALFORMED_ENTRIES
    def ignores_malformed_entries_in_lenient_mode(load_file: LoadFile, source: str):
        ctx = ExtractionContext(lenient=True)

        result = load_file(TaskFile, source, ctx=ctx)

        assert result.path == Path("main.yml")
        assert len(result.tasks) == 0
        assert len(ctx.broken_tasks) == 1

    @MALFORMED_ENTRIES
    def rejects_malformed_entries_in_strict_mode(load_file: LoadFile, source: str):
        with pytest.raises(ValidationError):
            _ = load_file(TaskFile, source)
