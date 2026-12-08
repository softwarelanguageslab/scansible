"""AST test helpers.

Use the fixtures in `tests/ast/conftest.py`: `extract_node` validates a YAML snippet as a
node, `load_file` and `load_role` load a project written with `make_project`. Extraction
is strict unless a lenient `ExtractionContext` is given.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from textwrap import dedent

from scansible.cst import YamlMap, YamlValue
from scansible.cst.constructor import CustomYAML

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scansible.ast import ExtractionContext, Role
    from scansible.ast.nodes.base import ASTFile, ASTNode
    from tests._utils import ProjectSpec


def parse_yaml_dict(source: str) -> dict[str, YamlValue]:
    """Parse a given YAML string to a dictionary."""
    loader = CustomYAML("test.yaml")
    result = loader.load(dedent(source))  # pyright: ignore[reportUnknownMemberType, reportAny]
    assert isinstance(result, YamlMap)
    return result  # pyright: ignore[reportUnknownVariableType]


class ExtractNode(Protocol):
    """Type of the `extract_node` fixture."""

    def __call__[N: ASTNode](
        self, cls: type[N], source: str, *, ctx: ExtractionContext | None = None
    ) -> N:
        """Parse source and validate it as cls.

        Extraction is strict unless ctx is given.
        """
        ...


class LoadFile(Protocol):
    """Type of the `load_file` fixture."""

    def __call__[F: ASTFile](
        self,
        cls: type[F],
        spec: ProjectSpec,
        *,
        path: str = "main.yml",
        ctx: ExtractionContext | None = None,
    ) -> F:
        """Write spec to a project and load the file at path as cls.

        A string spec is written to path. Extraction is strict unless ctx is given.
        """
        ...


class LoadRole(Protocol):
    """Type of the `load_role` fixture."""

    def __call__(
        self,
        spec: Mapping[str, str],
        *,
        ctx: ExtractionContext | None = None,
        extract_all: bool = False,
    ) -> Role:
        """Write spec to a project and load the project root as a role.

        Extraction is strict unless ctx is given.
        """
        ...
