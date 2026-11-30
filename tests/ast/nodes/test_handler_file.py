# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

import pytest
from pydantic import ValidationError

from scansible.ast import ExtractionContext, Handler, HandlerBlock, HandlerFile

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
        - block:
            - name: test
              file:
                path: test.txt
              apt:
                name: test.txt
        """,
    ],
    ids=["handler", "nested_in_block"],
)


def describe_extracting_handler_files():
    def extracts_standard_handler_files(load_file: LoadFile):
        source = """
            - name: restart service
              service:
                name: test
                state: restarted
            - name: restart other
              service:
                name: other
                state: restarted
              listen: a topic
        """

        result = load_file(HandlerFile, source)

        assert result.path == Path("main.yml")
        assert len(result.handlers) == 2
        h1, h2 = result.handlers
        assert isinstance(h1, Handler)
        assert isinstance(h2, Handler)
        assert h1.name == "restart service"
        assert h2.listen == ("a topic",)

    def allows_handler_files_to_be_empty(load_file: LoadFile):
        result = load_file(HandlerFile, "# just a comment")

        assert result.path == Path("main.yml")
        assert not result.handlers

    def extracts_handler_files_with_blocks(load_file: LoadFile):
        source = """
            - block:
                - name: restart service
                  service:
                    name: test
                    state: restarted
                  listen: block handler
                - name: restart other
                  service:
                    name: other
                    state: restarted
                  listen: block handler
        """

        result = load_file(HandlerFile, source)

        assert result.path == Path("main.yml")
        assert len(result.handlers) == 1
        (b,) = result.handlers
        assert isinstance(b, HandlerBlock)
        assert len(b.block) == 2
        h1, _ = b.block
        assert isinstance(h1, Handler)
        assert h1.listen == ("block handler",)

    @pytest.mark.parametrize(
        "source", ["hello: world", "hello world"], ids=["dict", "string"]
    )
    def rejects_invalid_files(load_file: LoadFile, source: str):
        with pytest.raises(ValueError, match="Expected a sequence"):
            _ = load_file(HandlerFile, source)

    @MALFORMED_ENTRIES
    def ignores_malformed_entries_in_lenient_mode(load_file: LoadFile, source: str):
        ctx = ExtractionContext(lenient=True)

        result = load_file(HandlerFile, source, ctx=ctx)

        assert result.path == Path("main.yml")
        assert len(result.handlers) == 0
        assert len(ctx.broken_tasks) == 1

    @MALFORMED_ENTRIES
    def rejects_malformed_entries_in_strict_mode(load_file: LoadFile, source: str):
        with pytest.raises(ValidationError):
            _ = load_file(HandlerFile, source)
