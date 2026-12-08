from __future__ import annotations

from typing import Literal as LiteralT

import pytest

from scansible.pdg import (
    DEF,
    ORDER,
    USE,
    Edge,
    Expression,
    Graph,
    Keyword,
    Node,
    NodeLocation,
    ScalarLiteral,
    Task,
    Variable,
)
from scansible.pdg.io.neo4j import dump_edge, dump_graph, dump_node
from scansible.utils import LineColumn
from tests import nodes


def describe_dump_node():
    @pytest.mark.parametrize(
        ("node", "expected"),
        [
            (
                Expression(expr="{{ test }}"),
                '(n0:Expression { expr: "{{ test }}", impure_components: "[]", location: null, node_id: 0 })',
            ),
            (
                Variable(name="test", version=0, value_version=0, scope_level=1),
                '(n0:Variable { location: null, name: "test", node_id: 0, prior_version: null, scope_level: 1, value_version: 0, version: 0 })',
            ),
            (
                Task(action="file", name="task name"),
                '(n0:Task { action: "file", location: null, name: "task name", node_id: 0 })',
            ),
            (
                Task(
                    action="file",
                    name="task name",
                    location=NodeLocation(
                        path="test.yml", start=LineColumn(1, 10), end=LineColumn(1, 10)
                    ),
                ),
                '(n0:Task { action: "file", location: "{\\"path\\": \\"test.yml\\", \\"start\\": [1, 10], \\"end\\": [1, 10], \\"includer_location\\": null}", name: "task name", node_id: 0 })',
            ),
            (
                ScalarLiteral(type="str", value="literal value"),
                '(n0:ScalarLiteral { location: null, node_id: 0, type: "str", value: "literal value" })',
            ),
        ],
        ids=["expression", "variable", "task", "task with location", "string literal"],
    )
    def should_dump_node(node: Node, expected: str):
        node.node_id = 0

        assert dump_node(node) == expected

    @pytest.mark.parametrize(
        ("type_", "value"),
        [
            ("int", 0),
            ("int", 10),
            ("int", -10),
            ("float", 0.0),
            ("float", 0.10),
            ("float", -0.10),
            ("bool", True),
            ("bool", False),
        ],
    )
    def should_dump_literal_non_string(
        type_: LiteralT["int", "float", "bool"], value: float | bool
    ):
        lit = ScalarLiteral(type=type_, value=value)
        lit.node_id = 0

        result = dump_node(lit)

        assert (
            result
            == f'(n0:ScalarLiteral {{ location: null, node_id: 0, type: "{type_}", value: {str(value).lower()} }})'
        )


def describe_dump_edge():
    @pytest.mark.parametrize(
        ("edge", "expected"),
        [
            (ORDER, "(n1)-[:ORDER { back: false, transitive: false }]->(n2)"),
            (DEF, "(n1)-[:DEF]->(n2)"),
            (USE, "(n1)-[:USE]->(n2)"),
            (
                Keyword(keyword="the.keyword"),
                '(n1)-[:KEYWORD { keyword: "the.keyword" }]->(n2)',
            ),
        ],
        ids=["order", "def", "use", "keyword"],
    )
    def should_dump_edge(edge: Edge, expected: str):
        n1, n2 = nodes.with_id(Node(), 1), nodes.with_id(Node(), 2)

        assert dump_edge(edge, n1, n2) == expected


def describe_dump_graph():
    def should_return_empty_query_for_empty_graph():
        graph = Graph()
        result = dump_graph(graph)

        assert not result

    def should_return_query_for_graph_with_single_node():
        graph = Graph()
        t = Task(action="file", name="task name")
        graph.add_node(t)

        result = dump_graph(graph)

        assert result == "CREATE " + dump_node(t)

    def should_return_query_for_graph_with_multiple_nodes_without_edges():
        graph = Graph()
        t = Task(action="file", name="task name")
        v = nodes.var("avar")
        graph.add_node(t)
        graph.add_node(v)

        result = dump_graph(graph)

        assert result == "CREATE " + ", \n".join([dump_node(t), dump_node(v)])

    def should_return_query_for_graph_with_multiple_nodes_with_edges():
        graph = Graph()
        t = Task(action="file", name="task name")
        v = nodes.var("avar")
        e = Keyword(keyword="args.path")
        graph.add_node(t)
        graph.add_node(v)
        graph.add_edge(v, t, e)

        result = dump_graph(graph)

        assert result == "CREATE " + ", \n".join(
            [dump_node(t), dump_node(v), dump_edge(e, v, t)]
        )
