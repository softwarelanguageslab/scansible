from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from dataclasses import dataclass
from itertools import product

import pytest
from pydantic import ValidationError
from pytest_describe import behaves_like

from scansible.pdg import representation as rep
from tests import nodes

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


class NodeFactory(Protocol):
    def __call__(self, loc: rep.NodeLocation) -> rep.Node: ...


# Shared behaviour for nodes
def a_node():
    def should_be_constructible(factory: NodeFactory):
        node = factory(nodes.loc(1))

        assert node is not None

    def should_not_be_hashable_before_node_id_is_set(factory: NodeFactory):
        node = factory(nodes.loc(1))

        with pytest.raises(ValueError, match="partially initialised"):
            _ = hash(node)

    def should_be_hashable_after_node_id_is_set(factory: NodeFactory):
        node = factory(nodes.loc(1))
        node.node_id = 0

        assert hash(node) is not None

    def should_support_equality(factory: NodeFactory):
        node1 = factory(nodes.loc(1))
        node2 = factory(nodes.loc(1))

        assert node1 == node2

    def should_be_unique_if_different_location(factory: NodeFactory):
        node1 = factory(nodes.loc(1))
        node2 = factory(nodes.loc(5))

        assert node1 != node2

    def should_be_same_if_same_location(factory: NodeFactory):
        node1 = factory(nodes.loc(1))
        node2 = factory(nodes.loc(1))

        assert node1 == node2

    def should_have_id(factory: NodeFactory):
        node = factory(nodes.loc(1))

        assert isinstance(node.node_id, int)


@behaves_like(a_node)
def describe_task():
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.Task(
            action="file", name="Ensure file exists", location=loc
        )

    @pytest.mark.parametrize("action", ["file", "debug", "homebrew"])
    def should_have_action(action: str):
        task = rep.Task(action=action, name="test")

        assert task.action == action

    @pytest.mark.parametrize("action", [None, 1, ["action"], ""])
    def should_reject_invalid_actions(action: object):
        with pytest.raises(ValidationError):
            _ = rep.Task(action=action, name="test")  # pyright: ignore[reportArgumentType]

    @pytest.mark.parametrize("name", ["test", "ensure something", None])
    def should_have_name(name: str | None):
        task = rep.Task(action="file", name=name)

        assert task.name == name


@behaves_like(a_node)
def describe_variable():
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.Variable(
            name="a_var", version=1, value_version=1, scope_level=1, location=loc
        )

    @pytest.mark.parametrize("name", ["test", "my_name", "a_var"])
    def should_have_name(name: str):
        var = rep.Variable(name=name, version=1, value_version=1, scope_level=1)

        assert var.name == name

    @pytest.mark.parametrize("name", [None, 1, ["name"], ""])
    def should_reject_invalid_names(name: object):
        with pytest.raises(ValidationError):
            _ = rep.Variable(name=name, version=1, value_version=1, scope_level=1)  # pyright: ignore[reportArgumentType]


@behaves_like(a_node)
def describe_literal():
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.ScalarLiteral(type="bool", value=True, location=loc)

    @pytest.mark.parametrize("type_", ["bool", "str", "seq"])
    def should_have_type(type_: rep.ValidTypeStr):
        lit = rep.ScalarLiteral(type=type_, value=None)

        assert lit.type == type_

    def should_reject_invalid_types():
        with pytest.raises(ValidationError):
            _ = rep.ScalarLiteral(type="not_a_type", value=None)  # pyright: ignore[reportArgumentType]

    @pytest.mark.parametrize("value", [None, 1, "value", 1.0, False])
    def scalar_should_have_value(value: str | float | bool | None):
        _ = rep.ScalarLiteral(type="str", value=value)

    @pytest.mark.parametrize("value", [["value1", "value2"], {"value1": "value2"}])
    def scalar_should_reject_composite_values(
        value: list[str] | dict[str, str],
    ):
        with pytest.raises(ValidationError):
            _ = rep.ScalarLiteral(type="str", value=value)  # pyright: ignore[reportArgumentType]


@behaves_like(a_node)
def describe_expression():
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.Expression(expr="{{ template_expr }}", location=loc)

    @pytest.mark.parametrize("expr", ["something", "{{ something }}"])
    def should_have_expr(expr: str):
        expr_node = rep.Expression(expr=expr)

        assert expr_node.expr == expr

    @pytest.mark.parametrize("expr", [[], "", 1])
    def should_reject_invalid_expr(expr: object):
        with pytest.raises(ValidationError):
            _ = rep.Expression(expr=expr)  # pyright: ignore[reportArgumentType]


def describe_construction():
    def should_construct():
        graph = rep.Graph()

        assert graph is not None


def _ids(graph_nodes: Iterable[rep.Node]) -> set[int]:
    return {n.node_id for n in graph_nodes}


def _add_one_by_one(graph: rep.Graph, new_nodes: list[rep.Node]) -> None:
    for node in new_nodes:
        graph.add_node(node)


def _add_all(graph: rep.Graph, new_nodes: list[rep.Node]) -> None:
    graph.add_nodes(new_nodes)


ADD_METHODS = pytest.mark.parametrize(
    "add", [_add_one_by_one, _add_all], ids=["add_node", "add_nodes"]
)


def describe_adding_nodes():
    # Factories rather than nodes: adding a node sets its node_id.
    @ADD_METHODS
    @pytest.mark.parametrize(
        "make_nodes",
        [
            lambda: [rep.Task(action="file")],
            lambda: [rep.Task(action="file"), rep.Task(action="command")],
            lambda: [
                rep.Task(action="file", location=nodes.loc(1)),
                rep.Task(action="file", location=nodes.loc(5)),
            ],
        ],
        ids=["one", "two", "equivalent with different locations"],
    )
    def should_add_nodes(
        add: Callable[[rep.Graph, list[rep.Node]], None],
        make_nodes: Callable[[], list[rep.Node]],
    ):
        graph = rep.Graph()
        new_nodes = make_nodes()

        add(graph, new_nodes)

        assert graph.num_nodes == len(new_nodes)
        assert _ids(graph.nodes) == _ids(new_nodes)
        assert all(graph.has_node(node) for node in new_nodes)

    @ADD_METHODS
    def should_not_add_the_same_node_twice(
        add: Callable[[rep.Graph, list[rep.Node]], None],
    ):
        graph = rep.Graph()
        node = rep.Task(action="file")

        add(graph, [node, node])

        assert graph.num_nodes == 1
        assert graph.has_node(node)

    def should_not_add_nodes_from_empty_list():
        graph = rep.Graph()

        graph.add_nodes([])

        assert graph.num_nodes == 0


def describe_add_edge():
    def should_add_edge():
        graph = rep.Graph()
        t1 = rep.Task(action="file")
        t2 = rep.Task(action="command")
        graph.add_nodes([t1, t2])

        graph.add_edge(t1, t2, rep.ORDER)

        assert graph.num_edges == 1
        assert graph.has_edge(t1, t2, rep.ORDER)

    def should_add_directed_edge():
        graph = rep.Graph()
        t1 = rep.Task(action="file")
        t2 = rep.Task(action="command")
        graph.add_nodes([t1, t2])

        graph.add_edge(t1, t2, rep.ORDER)

        assert graph.num_edges == 1
        assert graph.has_edge(t1, t2, rep.ORDER)
        assert not graph.has_edge(t2, t1, rep.ORDER)

    def should_not_add_multiple_edges_of_same_type():
        graph = rep.Graph()
        t1 = rep.Task(action="file")
        t2 = rep.Task(action="command")
        graph.add_nodes([t1, t2])

        graph.add_edge(t1, t2, rep.ORDER)
        graph.add_edge(t1, t2, rep.ORDER)

        assert graph.num_edges == 1

    def should_allow_multiple_edges_of_different_types():
        graph = rep.Graph()
        e = rep.Expression(expr="{{ test }}")
        t = rep.Task(action="command")
        graph.add_nodes([e, t])

        graph.add_edge(e, t, rep.Keyword(keyword="args.first"))
        graph.add_edge(e, t, rep.Keyword(keyword="args.second"))

        assert graph.num_edges == 2


def _node(kind: str, name: str) -> rep.Node:
    match kind:
        case "task":
            return rep.Task(action=name)
        case "var":
            return nodes.var(name)
        case "expr":
            return rep.Expression(expr=f"{{{{ {name} }}}}")
        case _:
            return rep.ScalarLiteral(type="str", value=name)


_EDGES: dict[str, rep.Edge] = {
    "order": rep.ORDER,
    "use": rep.USE,
    "def": rep.DEF,
    "keyword": rep.Keyword(keyword="args.param"),
}

_NODE_KINDS = ["task", "var", "expr", "lit"]

_VALID_EDGES = [
    ("order", "task", "task"),
    ("use", "var", "expr"),
    ("def", "task", "var"),
    ("def", "task", "expr"),
    ("def", "var", "var"),
    ("def", "var", "expr"),
    ("def", "expr", "var"),
    ("def", "expr", "expr"),
    ("def", "lit", "var"),
    ("def", "lit", "expr"),
    ("keyword", "var", "task"),
    ("keyword", "expr", "task"),
    ("keyword", "lit", "task"),
]

_INVALID_EDGES = [
    case
    for case in product(_EDGES, _NODE_KINDS, _NODE_KINDS)
    if case not in _VALID_EDGES
]


def describe_edge_validation():
    @pytest.mark.parametrize(("edge", "source_kind", "target_kind"), _VALID_EDGES)
    def should_accept_valid_edge(edge: str, source_kind: str, target_kind: str):
        source, target = _node(source_kind, "source"), _node(target_kind, "target")
        graph = rep.Graph()
        graph.add_nodes([source, target])

        graph.add_edge(source, target, _EDGES[edge])

        assert graph.has_edge(source, target, _EDGES[edge])

    @pytest.mark.parametrize(("edge", "source_kind", "target_kind"), _INVALID_EDGES)
    def should_reject_invalid_edge(edge: str, source_kind: str, target_kind: str):
        source, target = _node(source_kind, "source"), _node(target_kind, "target")
        graph = rep.Graph()
        graph.add_nodes([source, target])

        with pytest.raises(TypeError):
            graph.add_edge(source, target, _EDGES[edge])


@dataclass
class SmallGraph:
    graph: rep.Graph
    t1: rep.Task
    t2: rep.Task
    handler: rep.Task
    var: rep.Variable
    expr: rep.Expression
    iv: rep.IntermediateValue
    kw: rep.Keyword


@pytest.fixture
def sg() -> SmallGraph:
    """var -USE-> expr -DEF-> iv -Keyword-> t1 -ORDER-> t2, t1 -NOTIFIES-> handler."""
    t1 = rep.Task(action="file")
    t2 = rep.Task(action="command")
    handler = rep.Task(action="service")
    var = nodes.var("v")
    expr = rep.Expression(expr="{{ v }}")
    iv = rep.IntermediateValue(identifier=1)
    kw = rep.Keyword(keyword="args.path")
    graph = rep.Graph()
    graph.add_nodes([t1, t2, handler, var, expr, iv])
    graph.add_edge(t1, t2, rep.ORDER)
    graph.add_edge(t1, handler, rep.NOTIFIES)
    graph.add_edge(var, expr, rep.USE)
    graph.add_edge(expr, iv, rep.DEF)
    graph.add_edge(iv, t1, kw)
    return SmallGraph(graph, t1, t2, handler, var, expr, iv, kw)


def describe_edge_matcher():
    _edge_matcher = rep._edge_matcher  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]

    def should_reject_both_edge_and_edge_type():
        with pytest.raises(TypeError, match="mutually exclusive"):
            _ = _edge_matcher(rep.ORDER, rep.Order)

    def should_reject_neither_edge_nor_edge_type():
        with pytest.raises(TypeError, match="must be provided"):
            _ = _edge_matcher(None, None)

    def should_match_by_equality():
        matcher = _edge_matcher(rep.ORDER, None)

        assert matcher(rep.Order())
        assert not matcher(rep.ORDER_TRANS)

    def should_match_by_type():
        matcher = _edge_matcher(None, rep.Order)

        assert matcher(rep.ORDER)
        assert matcher(rep.ORDER_TRANS)
        assert not matcher(rep.NOTIFIES)

    def should_reject_both_through_public_api(sg: SmallGraph):
        with pytest.raises(TypeError, match="mutually exclusive"):
            _ = sg.graph.has_successor(sg.t1, edge=rep.ORDER, edge_type=rep.Order)


def describe_has_successor():
    def should_find_any_successor(sg: SmallGraph):
        assert sg.graph.has_successor(sg.t1)
        assert not sg.graph.has_successor(sg.t2)

    def should_filter_by_edge(sg: SmallGraph):
        assert sg.graph.has_successor(sg.t1, edge=rep.ORDER)
        assert not sg.graph.has_successor(sg.t1, edge=rep.ORDER_TRANS)

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.has_successor(sg.t1, edge_type=rep.Notifies)
        assert not sg.graph.has_successor(sg.t1, edge_type=rep.Use)


def describe_has_predecessor():
    def should_find_any_predecessor(sg: SmallGraph):
        assert sg.graph.has_predecessor(sg.t2)
        assert not sg.graph.has_predecessor(sg.var)

    def should_filter_by_edge(sg: SmallGraph):
        assert sg.graph.has_predecessor(sg.t1, edge=sg.kw)
        assert not sg.graph.has_predecessor(sg.t1, edge=rep.Keyword(keyword="other"))

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.has_predecessor(sg.expr, edge_type=rep.Use)
        assert not sg.graph.has_predecessor(sg.expr, edge_type=rep.Def)


def describe_get_successors():
    def should_return_all_successors(sg: SmallGraph):
        assert _ids(sg.graph.get_successors(sg.t1)) == _ids([sg.t2, sg.handler])

    def should_filter_by_edge(sg: SmallGraph):
        assert sg.graph.get_successors(sg.t1, edge=rep.ORDER) == [sg.t2]

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.get_successors(sg.t1, edge_type=rep.Notifies) == [sg.handler]
        assert sg.graph.get_successors(sg.t1, edge_type=rep.Use) == []

    def should_filter_by_node_type(sg: SmallGraph):
        assert sg.graph.get_successors(sg.var, node_type=rep.Expression) == [sg.expr]
        assert sg.graph.get_successors(sg.var, node_type=rep.Task) == []


def describe_get_predecessors():
    def should_return_all_predecessors(sg: SmallGraph):
        assert sg.graph.get_predecessors(sg.t1) == [sg.iv]

    def should_filter_by_edge(sg: SmallGraph):
        assert sg.graph.get_predecessors(sg.t2, edge=rep.ORDER) == [sg.t1]
        assert sg.graph.get_predecessors(sg.t2, edge=rep.ORDER_BACK) == []

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.get_predecessors(sg.expr, edge_type=rep.Use) == [sg.var]
        assert sg.graph.get_predecessors(sg.expr, edge_type=rep.Def) == []

    def should_filter_by_node_type(sg: SmallGraph):
        assert sg.graph.get_predecessors(sg.expr, node_type=rep.Variable) == [sg.var]
        assert sg.graph.get_predecessors(sg.expr, node_type=rep.Task) == []

    def should_filter_by_node_type_and_edge_type(sg: SmallGraph):
        cond_iv = rep.IntermediateValue(identifier=2)
        cond_lit = rep.ScalarLiteral(type="bool", value=True)
        sg.graph.add_nodes([cond_iv, cond_lit])
        sg.graph.add_edge(cond_iv, sg.t1, rep.WHEN)
        sg.graph.add_edge(cond_lit, sg.t1, rep.WHEN)

        by_node_type = sg.graph.get_predecessors(sg.t1, node_type=rep.IntermediateValue)
        by_edge_type = sg.graph.get_predecessors(sg.t1, edge_type=rep.When)
        assert _ids(by_node_type) == _ids([sg.iv, cond_iv])
        assert _ids(by_edge_type) == _ids([cond_iv, cond_lit])
        assert sg.graph.get_predecessors(
            sg.t1, node_type=rep.IntermediateValue, edge_type=rep.When
        ) == [cond_iv]


def describe_get_neighbors():
    def should_return_successors_and_predecessors(sg: SmallGraph):
        assert _ids(sg.graph.get_neighbors(sg.t1)) == _ids([sg.iv, sg.t2, sg.handler])

    def should_filter_by_edge(sg: SmallGraph):
        assert sg.graph.get_neighbors(sg.t1, edge=rep.ORDER) == [sg.t2]

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.get_neighbors(sg.t1, edge_type=rep.Keyword) == [sg.iv]

    def should_filter_by_node_type(sg: SmallGraph):
        assert sg.graph.get_neighbors(sg.t1, node_type=rep.IntermediateValue) == [sg.iv]


def describe_get_in_edges():
    def should_return_all_in_edges(sg: SmallGraph):
        assert sg.graph.get_in_edges(sg.t1) == [(sg.kw, sg.iv)]

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.get_in_edges(sg.t1, edge_type=rep.Keyword) == [(sg.kw, sg.iv)]
        assert sg.graph.get_in_edges(sg.t1, edge_type=rep.Order) == []


def describe_get_out_edges():
    def should_return_all_out_edges(sg: SmallGraph):
        out_edges = sg.graph.get_out_edges(sg.t1)

        assert len(out_edges) == 2
        assert set(out_edges) == {
            (rep.ORDER, sg.t2),
            (rep.NOTIFIES, sg.handler),
        }

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.get_out_edges(sg.t1, edge_type=rep.Order) == [
            (rep.ORDER, sg.t2)
        ]
        assert sg.graph.get_out_edges(sg.t1, edge_type=rep.Use) == []

    def should_return_nothing_for_sink(sg: SmallGraph):
        assert sg.graph.get_out_edges(sg.t2) == []


def describe_get_edges_between():
    def should_return_all_edges(sg: SmallGraph):
        sg.graph.add_edge(sg.t1, sg.t2, rep.ORDER_TRANS)

        assert set(sg.graph.get_edges_between(sg.t1, sg.t2)) == {
            rep.ORDER,
            rep.ORDER_TRANS,
        }

    def should_filter_by_edge_type(sg: SmallGraph):
        assert sg.graph.get_edges_between(sg.t1, sg.t2, edge_type=rep.Order) == [
            rep.ORDER
        ]
        assert sg.graph.get_edges_between(sg.t1, sg.t2, edge_type=rep.Notifies) == []

    def should_return_empty_if_no_edge(sg: SmallGraph):
        assert sg.graph.get_edges_between(sg.t2, sg.t1) == []
        assert sg.graph.get_edges_between(sg.t2, sg.handler, edge_type=rep.Order) == []


def describe_remove_edge():
    def should_remove_existing_edge(sg: SmallGraph):
        sg.graph.reset_dirty()

        sg.graph.remove_edge(sg.t1, sg.t2, rep.ORDER)

        assert not sg.graph.has_edge(sg.t1, sg.t2, rep.ORDER)
        assert sg.graph.num_edges == 4
        assert sg.graph.is_dirty

    def should_only_remove_matching_edge(sg: SmallGraph):
        sg.graph.add_edge(sg.t1, sg.t2, rep.ORDER_TRANS)

        sg.graph.remove_edge(sg.t1, sg.t2, rep.ORDER)

        assert sg.graph.get_edges_between(sg.t1, sg.t2) == [rep.ORDER_TRANS]

    def should_ignore_missing_edge(sg: SmallGraph):
        sg.graph.reset_dirty()

        sg.graph.remove_edge(sg.t1, sg.t2, rep.ORDER_BACK)
        sg.graph.remove_edge(sg.t2, sg.t1, rep.ORDER)

        assert sg.graph.num_edges == 5
        assert not sg.graph.is_dirty


def describe_remove_node():
    def should_remove_node_and_its_edges(sg: SmallGraph):
        sg.graph.reset_dirty()

        sg.graph.remove_node(sg.t1)

        assert sg.graph.num_nodes == 5
        assert not sg.graph.has_node(sg.t1)
        assert sg.graph.num_edges == 2
        assert sg.graph.is_dirty


def describe_replace_edge():
    def should_replace_existing_edge(sg: SmallGraph):
        sg.graph.replace_edge(sg.t1, sg.t2, rep.ORDER, rep.ORDER_TRANS)

        assert sg.graph.get_edges_between(sg.t1, sg.t2) == [rep.ORDER_TRANS]
        assert sg.graph.num_edges == 5

    def should_reject_missing_edge(sg: SmallGraph):
        with pytest.raises(AssertionError, match="does not exist"):
            sg.graph.replace_edge(sg.t1, sg.t2, rep.ORDER_BACK, rep.ORDER_TRANS)

    def should_reject_disallowed_new_edge(sg: SmallGraph):
        with pytest.raises(TypeError):
            sg.graph.replace_edge(sg.t1, sg.t2, rep.ORDER, rep.USE)


def describe_replace_node():
    def should_move_edges_to_new_node(sg: SmallGraph):
        new = rep.Task(action="copy")

        sg.graph.replace_node(sg.t1, new)

        assert sg.graph.has_node(new)
        assert sg.graph.num_nodes == 6
        assert not sg.graph.has_node(sg.t1)
        assert sg.graph.get_in_edges(new) == [(sg.kw, sg.iv)]
        assert set(sg.graph.get_out_edges(new)) == {
            (rep.ORDER, sg.t2),
            (rep.NOTIFIES, sg.handler),
        }

    def should_reject_node_already_in_graph(sg: SmallGraph):
        with pytest.raises(ValueError, match="already exists"):
            sg.graph.replace_node(sg.t1, sg.t2)


def describe_dirty_flag():
    def should_start_clean():
        graph = rep.Graph()
        assert not graph.is_dirty

    def should_be_dirty_after_adding_node():
        graph = rep.Graph()
        graph.add_node(rep.Task(action="file"))

        assert graph.is_dirty

    def should_be_dirty_after_adding_edge(sg: SmallGraph):
        sg.graph.reset_dirty()

        sg.graph.add_edge(sg.t1, sg.t2, rep.ORDER_TRANS)

        assert sg.graph.is_dirty

    def should_not_be_dirty_after_dropping_duplicate_edge(sg: SmallGraph):
        sg.graph.reset_dirty()

        sg.graph.add_edge(sg.t1, sg.t2, rep.ORDER)

        assert not sg.graph.is_dirty

    def should_reset_and_set():
        graph = rep.Graph()
        graph.set_dirty()
        assert graph.is_dirty

        graph.reset_dirty()
        assert not graph.is_dirty
