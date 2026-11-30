# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from scansible.ast import Handler, HandlerBlock
from scansible.ast.nodes.expression import BoolLiteral, Condition

if TYPE_CHECKING:
    from .._utils import ExtractNode


def describe_extracting_handler_blocks():
    def extracts_standard_handler_blocks(extract_node: ExtractNode):
        source = """
            block:
              - name: test
                debug: msg=hi
                listen: a topic
              - name: test2
                debug: msg=hi
                listen: a topic
        """

        result = extract_node(HandlerBlock, source)

        assert len(result.block) == 2
        h0, h1 = result.block
        assert isinstance(h0, Handler)
        assert isinstance(h1, Handler)
        assert h0.name == "test"
        assert h1.name == "test2"
        assert h0.listen == ("a topic",)

    def extracts_handler_blocks_with_rescue_and_always(extract_node: ExtractNode):
        # Syntactically valid, even though real Ansible never executes
        # rescue/always for handler blocks -- that's a PDG-layer concern.
        source = """
            block:
              - name: test
                debug: msg=hi
            rescue:
              - name: test2
                debug: msg=hi
            always:
              - name: test3
                debug: msg=hi
        """

        result = extract_node(HandlerBlock, source)

        assert len(result.block) == 1
        assert len(result.rescue) == 1
        assert len(result.always) == 1
        assert isinstance(result.block[0], Handler)
        assert isinstance(result.rescue[0], Handler)
        assert isinstance(result.always[0], Handler)
        assert result.block[0].name == "test"
        assert result.rescue[0].name == "test2"
        assert result.always[0].name == "test3"

    def extracts_nested_handler_blocks(extract_node: ExtractNode):
        source = """
            block:
              - name: test
                debug: msg=hi
              - block:
                  - name: test
                    debug: msg=hi
                    listen: a topic
        """

        result = extract_node(HandlerBlock, source)

        assert len(result.block) == 2
        c1 = result.block[0]
        c2 = result.block[1]
        assert isinstance(c1, Handler)
        assert isinstance(c2, HandlerBlock)
        assert c1.name == "test"
        assert len(c2.block) == 1
        h = c2.block[0]
        assert isinstance(h, Handler)
        assert h.name == "test"
        assert h.listen == ("a topic",)

    def extracts_handler_block_directives(extract_node: ExtractNode):
        source = """
            block:
              - name: test
                debug: msg=hi
            when: some_condition
            notify: a handler
            delegate_to: otherhost
            delegate_facts: yes
        """

        result = extract_node(HandlerBlock, source)

        assert len(result.when) == 1
        c = result.when[0]
        assert isinstance(c, Condition)
        assert c.raw == "some_condition"
        assert result.notify == ("a handler",)
        assert result.delegate_to == "otherhost"
        assert result.delegate_facts == BoolLiteral(True)  # noqa: FBT003

    @pytest.mark.parametrize(
        ("source", "match"),
        [
            pytest.param("import_tasks: test", "Field required", id="non_block"),
            pytest.param(
                """
                rescue:
                    - debug: msg=hi
                """,
                "Field required",
                id="missing_block",
            ),
            pytest.param(
                """
                block: []
                rescue:
                    - debug: msg=hi
                """,
                "cannot be used in empty blocks",
                id="rescue_with_empty_block",
            ),
        ],
    )
    def rejects_invalid_handler_blocks(
        extract_node: ExtractNode, source: str, match: str
    ):
        with pytest.raises(ValidationError, match=match):
            _ = extract_node(HandlerBlock, source)
