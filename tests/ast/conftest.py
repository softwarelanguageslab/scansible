from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.ast import ExtractionContext, Role
from scansible.utils import ProjectPath

from ._utils import parse_yaml_dict

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scansible.ast.nodes.base import ASTFile, ASTNode
    from tests._utils import MakeProject, ProjectSpec

    from ._utils import ExtractNode, LoadFile, LoadRole


@pytest.fixture
def load_file(make_project: MakeProject) -> LoadFile:
    def load[F: ASTFile](
        cls: type[F],
        spec: ProjectSpec,
        *,
        path: str = "main.yml",
        ctx: ExtractionContext | None = None,
    ) -> F:
        root = make_project(spec, default_path=path)
        return cls.load(
            ProjectPath(root, path), ctx or ExtractionContext(lenient=False)
        )

    return load


@pytest.fixture
def load_role(make_project: MakeProject) -> LoadRole:
    def load(
        spec: Mapping[str, str],
        *,
        ctx: ExtractionContext | None = None,
        extract_all: bool = False,
    ) -> Role:
        root = make_project(spec)
        return Role.load(
            ProjectPath.from_root(root),
            ctx or ExtractionContext(lenient=False),
            extract_all=extract_all,
        )

    return load


@pytest.fixture
def extract_node() -> ExtractNode:
    def extract[N: ASTNode](
        cls: type[N], source: str, *, ctx: ExtractionContext | None = None
    ) -> N:
        return cls.model_validate(
            parse_yaml_dict(source), context=ctx or ExtractionContext(lenient=False)
        )

    return extract
