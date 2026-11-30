# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from scansible.ast import Block, Task
from scansible.ast.nodes.expression import BoolLiteral, Condition

if TYPE_CHECKING:
    from .._utils import ExtractNode


def describe_extracting_blocks():
    def extracts_standard_blocks(extract_node: ExtractNode):
        source = """
            block:
              - name: test
                file: {}
              - name: test2
                file: {}
        """

        result = extract_node(Block, source)

        assert len(result.block) == 2
        assert isinstance(result.block[0], Task)
        assert isinstance(result.block[1], Task)
        assert result.block[0].name == "test"
        assert result.block[1].name == "test2"

    def extracts_blocks_with_rescue_and_always(extract_node: ExtractNode):
        source = """
            block:
              - name: test
                file: {}
            rescue:
              - name: test2
                file: {}
            always:
              - name: test3
                file: {}
        """

        result = extract_node(Block, source)

        assert len(result.block) == 1
        assert len(result.rescue) == 1
        assert len(result.always) == 1
        assert isinstance(result.block[0], Task)
        assert isinstance(result.rescue[0], Task)
        assert isinstance(result.always[0], Task)
        assert result.block[0].name == "test"
        assert result.rescue[0].name == "test2"
        assert result.always[0].name == "test3"

    def extracts_nested_blocks(extract_node: ExtractNode):
        source = """
            block:
              - name: test
                file: {}
              - block:
                  - name: test
                    file: {}
        """

        result = extract_node(Block, source)

        assert len(result.block) == 2
        c1 = result.block[0]
        c2 = result.block[1]
        assert isinstance(c1, Task)
        assert isinstance(c2, Block)
        assert c1.name == "test"
        assert len(c2.block) == 1
        assert isinstance(c2.block[0], Task)
        assert c2.block[0].name == "test"

    def extracts_block_directives(extract_node: ExtractNode):
        source = """
            block:
              - name: test
                file: {}
            when: some_condition
            notify: a handler
            delegate_to: otherhost
            delegate_facts: yes
        """

        result = extract_node(Block, source)

        assert len(result.when) == 1
        c = result.when[0]
        assert isinstance(c, Condition)
        assert c.raw == "some_condition"
        assert result.notify == ("a handler",)
        assert result.delegate_to == "otherhost"
        assert result.delegate_facts == BoolLiteral(True)  # noqa: FBT003

    def does_not_eagerly_load_import_tasks(extract_node: ExtractNode):
        source = """
            block:
              - import_tasks: test
        """

        result = extract_node(Block, source)

        assert len(result.block) == 1
        c = result.block[0]
        assert isinstance(c, Task)
        assert c.action == "import_tasks"

    @pytest.mark.parametrize(
        ("source", "match"),
        [
            pytest.param("import_tasks: test", "Field required", id="non_block"),
            pytest.param(
                """
                rescue:
                    - file: {}
                """,
                "Field required",
                id="missing_block",
            ),
            pytest.param(
                """
                block: []
                rescue:
                    - file: {}
                """,
                "cannot be used in empty blocks",
                id="rescue_with_empty_block",
            ),
        ],
    )
    def rejects_invalid_blocks(extract_node: ExtractNode, source: str, match: str):
        with pytest.raises(ValidationError, match=match):
            _ = extract_node(Block, source)
