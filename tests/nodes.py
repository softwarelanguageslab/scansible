"""PDG node constructors for tests that don't care about most node fields."""

from __future__ import annotations

from scansible.pdg import representation as rep
from scansible.utils import LineColumn


def loc(line: int = 1, column: int = 1) -> rep.NodeLocation:
    return rep.NodeLocation(
        path="main.yml", start=LineColumn(line, column), end=LineColumn(line, column)
    )


def var(
    name: str = "x",
    *,
    version: int = 0,
    value_version: int = 0,
    scope_level: int = 1,
    location: rep.NodeLocation | None = None,
) -> rep.Variable:
    return rep.Variable(
        name=name,
        version=version,
        value_version=value_version,
        scope_level=scope_level,
        location=location or rep.NodeLocation.synthetic(),
    )


def with_id[N: rep.Node](node: N, node_id: int) -> N:
    """Give a node outside any graph an ID, as dumpers and hashing need one."""
    node.node_id = node_id
    return node
