# pyright: reportUnusedFunction = false

from __future__ import annotations

import pytest
from _utils import parse_yaml_dict  # pyright: ignore[reportImplicitRelativeImport]
from pydantic import Field, ValidationError

from scansible.ast.nodes.base import ASTNode
from scansible.cst import YamlMap
from scansible.utils import Location


class _Node(ASTNode, frozen=True):
    name: str
    count: int = 0
    become_user: str | None = Field(default=None, alias="become-user")


def describe_ast_node():
    def describe_location():
        def defaults_to_synthetic_location():
            node = _Node.model_validate({"name": "x"})

            assert node.location == Location.synthetic()
            assert node.__location__ == Location.synthetic()

        def injects_location_from_yaml_map():
            data = parse_yaml_dict("""
                name: x
                count: 1
            """)
            assert isinstance(data, YamlMap)
            expected = data.__location__

            node = _Node.model_validate(data)

            assert not node.location.is_synthetic
            assert node.location == expected
            assert node.__location__ == expected

    def describe_model_directives():
        def contains_aliases_or_names_without_location():
            assert _Node.model_directives == {"name", "count", "become-user"}

    def describe_model_directives_set():
        def contains_only_explicitly_set_directives():
            node = _Node.model_validate({"name": "x"})

            assert node.model_directives_set == {"name"}

        def contains_all_directives_when_all_set():
            node = _Node.model_validate(
                {"name": "x", "count": 1, "become-user": "root"}
            )

            assert node.model_directives_set == {"name", "count", "become-user"}

        def excludes_location_when_set():
            node = _Node.model_validate(
                {"name": "x", "__location__": Location.synthetic()}
            )

            assert node.model_directives_set == {"name"}

    def is_immutable():
        node = _Node.model_validate({"name": "x"})

        with pytest.raises(ValidationError, match="frozen"):
            node.name = "y"  # pyright: ignore[reportAttributeAccessIssue]
