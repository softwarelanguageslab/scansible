from __future__ import annotations

import pytest

from scansible.pdg import Graph, Task
from scansible.pdg.io import dump_graph
from scansible.pdg.io.graphviz import dump_graph as dot_dump
from scansible.pdg.io.neo4j import dump_graph as neo4j_dump


@pytest.fixture
def one_task_graph() -> Graph:
    graph = Graph()
    graph.add_node(Task(action="file"))
    return graph


def describe_dump_graph():
    def should_dump_graphviz(one_task_graph: Graph):
        assert dump_graph("graphviz", one_task_graph) == dot_dump(one_task_graph).source

    def should_dump_neo4j(one_task_graph: Graph):
        assert dump_graph("neo4j", one_task_graph) == neo4j_dump(one_task_graph)

    def should_reject_graphml(one_task_graph: Graph):
        with pytest.raises(ValueError, match="GraphML output has been"):
            _ = dump_graph("graphml", one_task_graph)

    def should_reject_unknown_format(one_task_graph: Graph):
        with pytest.raises(ValueError, match="Unknown output format: pdf"):
            _ = dump_graph("pdf", one_task_graph)
