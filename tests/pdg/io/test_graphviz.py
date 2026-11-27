# pyright: reportUnusedFunction = false, reportUnknownMemberType = false

from __future__ import annotations

import graphviz as gv  # pyright: ignore[reportMissingTypeStubs]
import pytest

from scansible.pdg.io.graphviz import (
    dump_edge,
    dump_graph,
    dump_node,
    get_node_attributes,
    get_node_label,
)
from scansible.pdg.representation import (
    DEF,
    ORDER,
    ORDER_BACK,
    ORDER_TRANS,
    USE,
    CompositeLiteral,
    Composition,
    ControlNode,
    DefLoopItem,
    Edge,
    Expression,
    Graph,
    Input,
    IntermediateValue,
    Keyword,
    Node,
    ScalarLiteral,
    Task,
    Variable,
)


@pytest.fixture
def dot() -> gv.Digraph:
    return gv.Digraph()


def _with_id[N: Node](n: N, node_id: int) -> N:
    n.node_id = node_id
    return n


def describe_get_node_attributes():
    @pytest.mark.parametrize(
        ("node", "expected"),
        [
            (
                Task(action="file"),
                {
                    "style": "filled",
                    "shape": "ellipse",
                    "fillcolor": "lightgrey",
                    "fontsize": "30",
                },
            ),
            (
                ScalarLiteral(type="str", value="x"),
                {"style": "dotted, filled", "fillcolor": "lightgrey"},
            ),
            (
                CompositeLiteral(type="seq"),
                {"style": "dotted, filled", "fillcolor": "lightgrey"},
            ),
            (IntermediateValue(identifier=1), {"shape": "circle", "fontsize": "8"}),
            (Expression(expr="{{ x }}"), {"style": "dashed"}),
            (
                Variable(name="x", version=0, value_version=0, scope_level=1),
                {"style": "dotted"},
            ),
            (Node(), {}),
        ],
        ids=[
            "control node",
            "scalar literal",
            "composite literal",
            "intermediate value",
            "expression",
            "variable",
            "fallback",
        ],
    )
    def should_return_attributes_per_node_type(node: Node, expected: dict[str, str]):
        assert get_node_attributes(node) == expected


def describe_get_node_label():
    @pytest.mark.parametrize(
        ("node", "expected"),
        [
            (Expression(expr="{{ x }}"), "{{ x }}"),
            (ScalarLiteral(type="int", value=10), "int:10"),
            (CompositeLiteral(type="map"), "map"),
            (IntermediateValue(identifier=3), "$3"),
            (Variable(name="x", version=1, value_version=2, scope_level=1), "x@1,2"),
            (Task(action="file", name="task name"), "<<B>file</B>>"),
            (ControlNode(), "ControlNode"),
        ],
        ids=[
            "expression",
            "scalar literal",
            "composite literal",
            "intermediate value",
            "variable",
            "task",
            "fallback",
        ],
    )
    def should_return_label_per_node_type(node: Node, expected: str):
        assert get_node_label(node) == expected


def describe_dump_node():
    def should_add_node_with_default_shape(dot: gv.Digraph):
        dump_node(
            _with_id(Variable(name="x", version=0, value_version=0, scope_level=1), 0),
            dot,
        )

        assert dot.body == ['\t0 [label="x@0,0" shape=box style=dotted]\n']

    def should_let_type_attributes_override_default_shape(dot: gv.Digraph):
        dump_node(_with_id(IntermediateValue(identifier=1), 0), dot)

        assert dot.body == ['\t0 [label="$1" fontsize=8 shape=circle]\n']


def describe_dump_edge():
    @pytest.fixture
    def n1() -> Node:
        return _with_id(Node(), 1)

    @pytest.fixture
    def n2() -> Node:
        return _with_id(Node(), 2)

    def should_skip_transitive_order_edge_by_default(
        n1: Node, n2: Node, dot: gv.Digraph
    ):
        dump_edge(ORDER_TRANS, n1, n2, dot)

        assert dot.body == []

    def should_dump_transitive_order_edge_when_requested(
        n1: Node, n2: Node, dot: gv.Digraph
    ):
        dump_edge(ORDER_TRANS, n1, n2, dot, include_transitive=True)

        assert dot.body == [
            "\t1 -> 2 [label=ORDER color=grey penwidth=2.5 style=dotted]\n"
        ]

    @pytest.mark.parametrize(
        ("edge", "expected"),
        [
            (ORDER, "\t1 -> 2 [label=ORDER penwidth=2.5 weight=100]\n"),
            (ORDER_BACK, "\t1 -> 2 [label=ORDER penwidth=2.5 weight=100]\n"),
            (DEF, "\t1 -> 2 [label=DEF]\n"),
            (USE, "\t1 -> 2 [label=USE]\n"),
            (Input(), "\t1 -> 2 [label=USE]\n"),
            (Keyword(keyword="args.path"), '\t1 -> 2 [label="args.path"]\n'),
            (Composition(index="0"), "\t1 -> 2 [label=0]\n"),
            (DefLoopItem(loop_with=None), "\t1 -> 2 [label=DEFLOOPITEM]\n"),
            (
                DefLoopItem(loop_with="items"),
                '\t1 -> 2 [label="DEFLOOPITEM: items"]\n',
            ),
        ],
        ids=[
            "order",
            "back order",
            "def",
            "use",
            "input",
            "keyword",
            "composition",
            "def loop item",
            "def loop item with loop_with",
        ],
    )
    def should_dump_edge(
        n1: Node, n2: Node, dot: gv.Digraph, edge: Edge, expected: str
    ):
        dump_edge(edge, n1, n2, dot)

        assert dot.body == [expected]


def describe_dump_graph():
    def should_dump_empty_graph():
        result = dump_graph(Graph())

        assert result.source == "digraph {\n\tnode [fontname=Courier]\n}\n"

    def should_include_transitive_edges_when_requested():
        g = Graph()
        t1 = Task(action="file")
        t2 = Task(action="copy")
        g.add_node(t1)
        g.add_node(t2)
        g.add_edge(t1, t2, ORDER_TRANS)

        result = dump_graph(g, include_transitive=True)

        assert (
            f"\t{t1.node_id} -> {t2.node_id} [label=ORDER color=grey penwidth=2.5 style=dotted]\n"
            in result.body
        )

    def should_dump_nodes_and_edges():
        g = Graph()
        t1 = Task(action="file")
        t2 = Task(action="copy")
        v = Variable(name="x", version=0, value_version=0, scope_level=1)
        g.add_node(t1)
        g.add_node(t2)
        g.add_node(v)
        g.add_edge(t1, t2, ORDER)
        g.add_edge(t1, t2, ORDER_TRANS)
        g.add_edge(v, t2, Keyword(keyword="args.path"))

        result = dump_graph(g)

        assert result.source == (
            "digraph {\n"
            "\tnode [fontname=Courier]\n"
            f"\t{t1.node_id} [label=<<B>file</B>> fillcolor=lightgrey fontsize=30 shape=ellipse style=filled]\n"
            f"\t{t2.node_id} [label=<<B>copy</B>> fillcolor=lightgrey fontsize=30 shape=ellipse style=filled]\n"
            f'\t{v.node_id} [label="x@0,0" shape=box style=dotted]\n'
            f"\t{t1.node_id} -> {t2.node_id} [label=ORDER penwidth=2.5 weight=100]\n"
            f'\t{v.node_id} -> {t2.node_id} [label="args.path"]\n'
            "}\n"
        )
