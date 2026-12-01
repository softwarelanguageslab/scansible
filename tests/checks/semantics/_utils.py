from __future__ import annotations

from typing import TYPE_CHECKING

from scansible.pdg import build_pdg

if TYPE_CHECKING:
    from pathlib import Path

    from scansible.pdg.builder.context import BuildContext


def build_graph(path: Path) -> BuildContext:
    return build_pdg(path, [])


def write_yaml(source: str, path: Path) -> None:
    _ = path.write_text(source)
