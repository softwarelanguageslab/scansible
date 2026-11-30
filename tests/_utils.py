from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from textwrap import dedent

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

#: Source for a test project: a single file's content, or relative path -> content.
type ProjectSpec = str | Mapping[str, str]


class MakeProject(Protocol):
    """Type of the `make_project` fixture."""

    def __call__(self, spec: ProjectSpec, *, default_path: str = "main.yml") -> Path:
        """Write spec to the project root and return the root.

        A string spec is written to default_path. Contents are dedented.
        """
        ...


def write_project(
    root: Path, spec: ProjectSpec, *, default_path: str = "main.yml"
) -> Path:
    """Write a project spec under root and return root."""
    files = {default_path: spec} if isinstance(spec, str) else spec
    for rel_path, content in files.items():
        path = root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(dedent(content))
    return root
