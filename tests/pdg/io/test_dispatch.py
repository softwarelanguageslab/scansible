# pyright: reportUnusedFunction = false

from __future__ import annotations

import pytest

from scansible.pdg import Graph, Task
from scansible.pdg.io import dump_graph
from scansible.pdg.io.graphviz import dump_graph as dot_dump
from scansible.pdg.io.neo4j import dump_graph as neo4j_dump


@pytest.fixture
def g() -> Graph:
    g = Graph()
    g.add_node(Task(action="file"))
    return g


def describe_dump_graph():
    def should_dump_graphviz(g: Graph):
        assert dump_graph("graphviz", g) == dot_dump(g).source

    def should_dump_neo4j(g: Graph):
        assert dump_graph("neo4j", g) == neo4j_dump(g)

    def should_reject_graphml(g: Graph):
        with pytest.raises(ValueError, match="GraphML output has been"):
            _ = dump_graph("graphml", g)

    def should_reject_unknown_format(g: Graph):
        with pytest.raises(ValueError, match="Unknown output format: pdf"):
            _ = dump_graph("pdf", g)
