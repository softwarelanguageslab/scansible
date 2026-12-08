"""Shared test project helpers.

Tests write projects to disk with the `make_project` fixture and build PDGs with
`build_graph` (both in `tests/conftest.py`) rather than hand-written `tmp_path` writes. A
spec is one file's content (written to `main.yml` by default) or a dict of relative path
to content. Contents are dedented:

    root = make_project({"main.yml": playbook, "roles/r/tasks/main.yml": tasks})
    graph = build_graph(source)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from textwrap import dedent

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from scansible.pdg import Graph

#: Source for a test project: a single file's content, or relative path -> content.
type ProjectSpec = str | Mapping[str, str]


class MakeProject(Protocol):
    """Type of the `make_project` fixture."""

    def __call__(self, spec: ProjectSpec, *, default_path: str = "main.yml") -> Path:
        """Write spec to the project root and return the root.

        A string spec is written to default_path. Contents are dedented.
        """
        ...


class BuildGraph(Protocol):
    """Type of the `build_graph` fixture."""

    def __call__(self, spec: ProjectSpec, *, path: str = "main.yml") -> Graph:
        """Write spec as a project and build the PDG of the file at path."""
        ...


def spec_files(spec: ProjectSpec, *, default_path: str = "main.yml") -> dict[str, str]:
    """Normalize a project spec to relative path -> dedented content."""
    files = {default_path: spec} if isinstance(spec, str) else spec
    return {rel_path: dedent(content) for rel_path, content in files.items()}


def write_project(
    root: Path, spec: ProjectSpec, *, default_path: str = "main.yml"
) -> Path:
    """Write a project spec under root and return root."""
    for rel_path, content in spec_files(spec, default_path=default_path).items():
        path = root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(content)
    return root
