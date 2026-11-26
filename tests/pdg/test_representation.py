# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

from dataclasses import dataclass
from itertools import product

import pytest
from pydantic import ValidationError
from pytest_describe import behaves_like

from scansible.pdg import representation as rep
from scansible.utils import LineColumn

if TYPE_CHECKING:
    from collections.abc import Iterable

    from _pytest.fixtures import FixtureRequest

FAKE_LOC = rep.NodeLocation(
    path="test.yml", start=LineColumn(1, 1), end=LineColumn(1, 1)
)
OTHER_FAKE_LOC = rep.NodeLocation(
    path="test.yml", start=LineColumn(5, 1), end=LineColumn(5, 1)
)


class NodeFactory(Protocol):
    def __call__(self, loc: rep.NodeLocation) -> rep.Node: ...


# Shared behaviour for nodes
def a_node() -> None:
    def should_be_constructible(factory: NodeFactory) -> None:
        node = factory(FAKE_LOC)

        assert node is not None

    def should_not_be_hashable_before_node_id_is_set(factory: NodeFactory) -> None:
        node = factory(FAKE_LOC)

        with pytest.raises(ValueError, match="partially initialised"):
            _ = hash(node)

    def should_be_hashable_after_node_id_is_set(factory: NodeFactory) -> None:
        node = factory(FAKE_LOC)
        node.node_id = 0

        assert hash(node) is not None

    def should_support_equality(factory: NodeFactory) -> None:
        node1 = factory(FAKE_LOC)
        node2 = factory(FAKE_LOC)

        assert node1 == node2

    def should_be_unique_if_different_location(factory: NodeFactory) -> None:
        node1 = factory(FAKE_LOC)
        node2 = factory(OTHER_FAKE_LOC)

        assert node1 != node2

    def should_be_same_if_same_location(factory: NodeFactory) -> None:
        node1 = factory(FAKE_LOC)
        node2 = factory(FAKE_LOC)

        assert node1 == node2

    def should_have_id(factory: NodeFactory) -> None:
        node = factory(FAKE_LOC)

        assert isinstance(node.node_id, int)


@behaves_like(a_node)
def describe_task() -> None:
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.Task(
            action="file", name="Ensure file exists", location=loc
        )

    @pytest.mark.parametrize("action", ["file", "debug", "homebrew"])
    def should_have_action(action: str) -> None:
        task = rep.Task(action=action, name="test")

        assert task.action == action

    @pytest.mark.parametrize("action", [None, 1, ["action"], ""])
    def should_reject_invalid_actions(action: object) -> None:
        with pytest.raises(ValidationError):
            _ = rep.Task(action=action, name="test")  # pyright: ignore[reportArgumentType]

    @pytest.mark.parametrize("name", ["test", "ensure something", None])
    def should_have_name(name: str | None) -> None:
        task = rep.Task(action="file", name=name)

        assert task.name == name


@behaves_like(a_node)
def describe_variable() -> None:
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.Variable(
            name="a_var", version=1, value_version=1, scope_level=1, location=loc
        )

    @pytest.mark.parametrize("name", ["test", "my_name", "a_var"])
    def should_have_name(name: str) -> None:
        var = rep.Variable(name=name, version=1, value_version=1, scope_level=1)

        assert var.name == name

    @pytest.mark.parametrize("name", [None, 1, ["name"], ""])
    def should_reject_invalid_names(name: object) -> None:
        with pytest.raises(ValidationError):
            _ = rep.Variable(name=name, version=1, value_version=1, scope_level=1)  # pyright: ignore[reportArgumentType]


@behaves_like(a_node)
def describe_literal() -> None:
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.ScalarLiteral(type="bool", value=True, location=loc)

    @pytest.mark.parametrize("type_", ["bool", "str", "seq"])
    def should_have_type(type_: rep.ValidTypeStr) -> None:
        lit = rep.ScalarLiteral(type=type_, value=None)

        assert lit.type == type_

    def should_reject_invalid_types() -> None:
        with pytest.raises(ValidationError):
            _ = rep.ScalarLiteral(type="not_a_type", value=None)  # pyright: ignore[reportArgumentType]

    @pytest.mark.parametrize("value", [None, 1, "value", 1.0, False])
    def scalar_should_have_value(value: str | float | bool | None) -> None:
        _ = rep.ScalarLiteral(type="str", value=value)

    @pytest.mark.parametrize("value", [["value1", "value2"], {"value1": "value2"}])
    def scalar_should_reject_composite_values(
        value: list[str] | dict[str, str],
    ) -> None:
        with pytest.raises(ValidationError):
            _ = rep.ScalarLiteral(type="str", value=value)  # pyright: ignore[reportArgumentType]


@behaves_like(a_node)
def describe_expression() -> None:
    @pytest.fixture
    def factory() -> NodeFactory:
        return lambda loc: rep.Expression(expr="{{ template_expr }}", location=loc)

    @pytest.mark.parametrize("expr", ["something", "{{ something }}"])
    def should_have_expr(expr: str) -> None:
        expr_node = rep.Expression(expr=expr)

        assert expr_node.expr == expr

    @pytest.mark.parametrize("expr", [[], "", 1])
    def should_reject_invalid_expr(expr: object) -> None:
        with pytest.raises(ValidationError):
            _ = rep.Expression(expr=expr)  # pyright: ignore[reportArgumentType]


def describe_construction() -> None:
    def should_construct() -> None:
        g = rep.Graph()

        assert g is not None


@pytest.fixture
def g() -> rep.Graph:
    g = rep.Graph()
    assert g.num_nodes == 0
    return g


def describe_add_node() -> None:
    def should_add_a_node(g: rep.Graph) -> None:
        n = rep.Task(action="file")
        g.add_node(n)

        assert g.num_nodes == 1
        assert g.nodes == [n]
        assert g.has_node(n)

    def should_add_multiple_nodes(g: rep.Graph) -> None:
        n1, n2 = rep.Task(action="file"), rep.Task(action="command")
        g.add_node(n1)
        g.add_node(n2)

        assert g.num_nodes == 2
        assert sorted(g.nodes, key=lambda t: t.node_id) == sorted(
            [n1, n2], key=lambda t: t.node_id
        )
        assert g.has_node(n1)
        assert g.has_node(n2)

    def should_not_add_the_same_node_twice(g: rep.Graph) -> None:
        n = rep.Task(action="file")
        g.add_node(n)
        g.add_node(n)

        assert g.num_nodes == 1
        assert g.has_node(n)

    def should_add_two_equivalent_nodes_with_different_locations(g: rep.Graph) -> None:
        n1, n2 = (
            rep.Task(action="file", location=FAKE_LOC),
            rep.Task(action="file", location=OTHER_FAKE_LOC),
        )
        g.add_node(n1)
        g.add_node(n2)

        assert g.num_nodes == 2
        assert sorted(g.nodes, key=lambda t: t.node_id) == sorted(
            [n1, n2], key=lambda t: t.node_id
        )
        assert g.has_node(n1)
        assert g.has_node(n2)


def describe_add_nodes() -> None:
    def should_add_a_node(g: rep.Graph) -> None:
        n = rep.Task(action="file")
        g.add_nodes([n])

        assert g.num_nodes == 1
        assert g.nodes == [n]
        assert g.has_node(n)

    def should_add_multiple_nodes(g: rep.Graph) -> None:
        n1, n2 = rep.Task(action="file"), rep.Task(action="command")
        g.add_nodes([n1, n2])

        assert g.num_nodes == 2
        assert sorted(g.nodes, key=lambda t: t.node_id) == sorted(
            [n1, n2], key=lambda t: t.node_id
        )
        assert g.has_node(n1)
        assert g.has_node(n2)

    def should_not_add_the_same_node_twice(g: rep.Graph) -> None:
        n = rep.Task(action="file")
        g.add_nodes([n, n])

        assert g.num_nodes == 1
        assert g.has_node(n)

    def should_add_two_equivalent_nodes_with_different_location(g: rep.Graph) -> None:
        n1, n2 = (
            rep.Task(action="file", location=FAKE_LOC),
            rep.Task(action="file", location=OTHER_FAKE_LOC),
        )
        g.add_nodes([n1, n2])

        assert g.num_nodes == 2
        assert sorted(g.nodes, key=lambda t: t.node_id) == sorted(
            [n1, n2], key=lambda t: t.node_id
        )
        assert g.has_node(n1)
        assert g.has_node(n2)

    def should_not_add_nodes_from_empty_list(g: rep.Graph) -> None:
        g.add_nodes([])

        assert g.num_nodes == 0


def describe_add_edge() -> None:
    def should_add_edge(g: rep.Graph) -> None:
        t1 = rep.Task(action="file")
        t2 = rep.Task(action="command")
        g.add_nodes([t1, t2])

        g.add_edge(t1, t2, rep.ORDER)

        assert g.num_edges == 1
        assert g.has_edge(t1, t2, rep.ORDER)

    def should_add_directed_edge(g: rep.Graph) -> None:
        t1 = rep.Task(action="file")
        t2 = rep.Task(action="command")
        g.add_nodes([t1, t2])

        g.add_edge(t1, t2, rep.ORDER)

        assert g.num_edges == 1
        assert g.has_edge(t1, t2, rep.ORDER)
        assert not g.has_edge(t2, t1, rep.ORDER)

    def should_not_add_multiple_edges_of_same_type(g: rep.Graph) -> None:
        t1 = rep.Task(action="file")
        t2 = rep.Task(action="command")
        g.add_nodes([t1, t2])

        g.add_edge(t1, t2, rep.ORDER)
        g.add_edge(t1, t2, rep.ORDER)

        assert g.num_edges == 1

    def should_allow_multiple_edges_of_different_types(g: rep.Graph) -> None:
        e = rep.Expression(expr="{{ test }}")
        t = rep.Task(action="command")
        g.add_nodes([e, t])

        g.add_edge(e, t, rep.Keyword(keyword="args.first"))
        g.add_edge(e, t, rep.Keyword(keyword="args.second"))

        assert g.num_edges == 2


def validated_edge() -> None:
    def should_accept_valid_edge(
        g: rep.Graph,
        valid_source_and_target: tuple[rep.Node, rep.Node],
        edge_type: rep.Edge,
    ) -> None:
        source, target = valid_source_and_target
        g.add_nodes([source, target])

        g.add_edge(source, target, edge_type)

        assert g.has_edge(source, target, edge_type)

    def should_reject_invalid_edge(
        g: rep.Graph,
        invalid_source_and_target: tuple[rep.Node, rep.Node],
        edge_type: rep.Edge,
    ) -> None:
        source, target = invalid_source_and_target
        g.add_nodes([source, target])

        with pytest.raises(TypeError):
            g.add_edge(source, target, edge_type)


@behaves_like(validated_edge)
def describe_order_edge() -> None:
    @pytest.fixture
    def edge_type() -> rep.Edge:
        return rep.ORDER

    tsk1 = rep.Task(action="file")
    tsk2 = rep.Task(action="command")
    var = rep.Variable(name="test", version=1, value_version=1, scope_level=1)
    exp = rep.Expression(expr="{{ test }}")
    lit = rep.ScalarLiteral(type="str", value="test")

    @pytest.fixture(params=[(tsk1, tsk2)])
    def valid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param

    invalid_combos = list(product([tsk1, exp, var, lit], repeat=2))
    invalid_combos.remove((tsk1, tsk1))

    @pytest.fixture(params=invalid_combos)
    def invalid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param


@behaves_like(validated_edge)
def describe_use_edge() -> None:
    @pytest.fixture
    def edge_type() -> rep.Edge:
        return rep.USE

    tsk = rep.Task(action="file")
    var = rep.Variable(name="test", version=1, value_version=1, scope_level=1)
    exp = rep.Expression(expr="{{ test }}")
    lit = rep.ScalarLiteral(type="str", value="test")

    @pytest.fixture(params=[(var, exp)])
    def valid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param

    invalid_combos = list(product([tsk, var, exp, lit], repeat=2))
    invalid_combos.remove((var, exp))

    @pytest.fixture(params=invalid_combos)
    def invalid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param


@behaves_like(validated_edge)
def describe_def_edge() -> None:
    @pytest.fixture
    def edge_type() -> rep.Edge:
        return rep.DEF

    tsk = rep.Task(action="file")
    var = rep.Variable(name="test", version=1, value_version=1, scope_level=1)
    exp = rep.Expression(expr="{{ test }}")
    lit = rep.ScalarLiteral(type="str", value="test")

    valid = list(product([exp, lit, tsk, var], [var, exp]))

    @pytest.fixture(params=valid)
    def valid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param

    invalid_combos = list(product([tsk, var, exp, lit], repeat=2))
    for valid_combo in valid:
        invalid_combos.remove(valid_combo)

    @pytest.fixture(params=invalid_combos)
    def invalid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param


@behaves_like(validated_edge)
def describe_kw_edge() -> None:
    @pytest.fixture
    def edge_type() -> rep.Edge:
        return rep.Keyword(keyword="args.param")

    tsk = rep.Task(action="file")
    var = rep.Variable(name="test", version=1, value_version=1, scope_level=1)
    exp = rep.Expression(expr="{{ test }}")
    lit = rep.ScalarLiteral(type="str", value="test")

    valid = list(product([exp, lit, var], [tsk]))

    @pytest.fixture(params=valid)
    def valid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param

    invalid_combos = list(product([tsk, var, exp, lit], repeat=2))
    for valid_combo in valid:
        invalid_combos.remove(valid_combo)

    @pytest.fixture(params=invalid_combos)
    def invalid_source_and_target(request: FixtureRequest) -> tuple[rep.Node, rep.Node]:
        param = cast(tuple[rep.Node, rep.Node], request.param)
        for n in param:
            n.node_id = -1
        return param


@dataclass
class SmallGraph:
    g: rep.Graph
    t1: rep.Task
    t2: rep.Task
    handler: rep.Task
    var: rep.Variable
    expr: rep.Expression
    iv: rep.IntermediateValue
    kw: rep.Keyword


def _ids(nodes: Iterable[rep.Node]) -> set[int]:
    return {n.node_id for n in nodes}


@pytest.fixture
def sg(g: rep.Graph) -> SmallGraph:
    """var -USE-> expr -DEF-> iv -Keyword-> t1 -ORDER-> t2, t1 -NOTIFIES-> handler."""
    t1 = rep.Task(action="file")
    t2 = rep.Task(action="command")
    handler = rep.Task(action="service")
    var = rep.Variable(name="v", version=0, value_version=0, scope_level=1)
    expr = rep.Expression(expr="{{ v }}")
    iv = rep.IntermediateValue(identifier=1)
    kw = rep.Keyword(keyword="args.path")
    g.add_nodes([t1, t2, handler, var, expr, iv])
    g.add_edge(t1, t2, rep.ORDER)
    g.add_edge(t1, handler, rep.NOTIFIES)
    g.add_edge(var, expr, rep.USE)
    g.add_edge(expr, iv, rep.DEF)
    g.add_edge(iv, t1, kw)
    return SmallGraph(g, t1, t2, handler, var, expr, iv, kw)


def describe_edge_matcher() -> None:
    _edge_matcher = rep._edge_matcher  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]

    def should_reject_both_edge_and_edge_type() -> None:
        with pytest.raises(TypeError, match="mutually exclusive"):
            _ = _edge_matcher(rep.ORDER, rep.Order)

    def should_reject_neither_edge_nor_edge_type() -> None:
        with pytest.raises(TypeError, match="must be provided"):
            _ = _edge_matcher(None, None)

    def should_match_by_equality() -> None:
        matcher = _edge_matcher(rep.ORDER, None)

        assert matcher(rep.Order())
        assert not matcher(rep.ORDER_TRANS)

    def should_match_by_type() -> None:
        matcher = _edge_matcher(None, rep.Order)

        assert matcher(rep.ORDER)
        assert matcher(rep.ORDER_TRANS)
        assert not matcher(rep.NOTIFIES)

    def should_reject_both_through_public_api(sg: SmallGraph) -> None:
        with pytest.raises(TypeError, match="mutually exclusive"):
            _ = sg.g.has_successor(sg.t1, edge=rep.ORDER, edge_type=rep.Order)


def describe_has_successor() -> None:
    def should_find_any_successor(sg: SmallGraph) -> None:
        assert sg.g.has_successor(sg.t1)
        assert not sg.g.has_successor(sg.t2)

    def should_filter_by_edge(sg: SmallGraph) -> None:
        assert sg.g.has_successor(sg.t1, edge=rep.ORDER)
        assert not sg.g.has_successor(sg.t1, edge=rep.ORDER_TRANS)

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.has_successor(sg.t1, edge_type=rep.Notifies)
        assert not sg.g.has_successor(sg.t1, edge_type=rep.Use)


def describe_has_predecessor() -> None:
    def should_find_any_predecessor(sg: SmallGraph) -> None:
        assert sg.g.has_predecessor(sg.t2)
        assert not sg.g.has_predecessor(sg.var)

    def should_filter_by_edge(sg: SmallGraph) -> None:
        assert sg.g.has_predecessor(sg.t1, edge=sg.kw)
        assert not sg.g.has_predecessor(sg.t1, edge=rep.Keyword(keyword="other"))

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.has_predecessor(sg.expr, edge_type=rep.Use)
        assert not sg.g.has_predecessor(sg.expr, edge_type=rep.Def)


def describe_get_successors() -> None:
    def should_return_all_successors(sg: SmallGraph) -> None:
        assert _ids(sg.g.get_successors(sg.t1)) == _ids([sg.t2, sg.handler])

    def should_filter_by_edge(sg: SmallGraph) -> None:
        assert sg.g.get_successors(sg.t1, edge=rep.ORDER) == [sg.t2]

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.get_successors(sg.t1, edge_type=rep.Notifies) == [sg.handler]
        assert sg.g.get_successors(sg.t1, edge_type=rep.Use) == []

    def should_filter_by_node_type(sg: SmallGraph) -> None:
        assert sg.g.get_successors(sg.var, node_type=rep.Expression) == [sg.expr]
        assert sg.g.get_successors(sg.var, node_type=rep.Task) == []


def describe_get_predecessors() -> None:
    def should_return_all_predecessors(sg: SmallGraph) -> None:
        assert sg.g.get_predecessors(sg.t1) == [sg.iv]

    def should_filter_by_edge(sg: SmallGraph) -> None:
        assert sg.g.get_predecessors(sg.t2, edge=rep.ORDER) == [sg.t1]
        assert sg.g.get_predecessors(sg.t2, edge=rep.ORDER_BACK) == []

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.get_predecessors(sg.expr, edge_type=rep.Use) == [sg.var]
        assert sg.g.get_predecessors(sg.expr, edge_type=rep.Def) == []

    def should_filter_by_node_type(sg: SmallGraph) -> None:
        assert sg.g.get_predecessors(sg.expr, node_type=rep.Variable) == [sg.var]
        assert sg.g.get_predecessors(sg.expr, node_type=rep.Task) == []

    def should_filter_by_node_type_and_edge_type(sg: SmallGraph) -> None:
        cond_iv = rep.IntermediateValue(identifier=2)
        cond_lit = rep.ScalarLiteral(type="bool", value=True)
        sg.g.add_nodes([cond_iv, cond_lit])
        sg.g.add_edge(cond_iv, sg.t1, rep.WHEN)
        sg.g.add_edge(cond_lit, sg.t1, rep.WHEN)

        by_node_type = sg.g.get_predecessors(sg.t1, node_type=rep.IntermediateValue)
        by_edge_type = sg.g.get_predecessors(sg.t1, edge_type=rep.When)
        assert _ids(by_node_type) == _ids([sg.iv, cond_iv])
        assert _ids(by_edge_type) == _ids([cond_iv, cond_lit])
        assert sg.g.get_predecessors(
            sg.t1, node_type=rep.IntermediateValue, edge_type=rep.When
        ) == [cond_iv]


def describe_get_neighbors() -> None:
    def should_return_successors_and_predecessors(sg: SmallGraph) -> None:
        assert _ids(sg.g.get_neighbors(sg.t1)) == _ids([sg.iv, sg.t2, sg.handler])

    def should_filter_by_edge(sg: SmallGraph) -> None:
        assert sg.g.get_neighbors(sg.t1, edge=rep.ORDER) == [sg.t2]

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.get_neighbors(sg.t1, edge_type=rep.Keyword) == [sg.iv]

    def should_filter_by_node_type(sg: SmallGraph) -> None:
        assert sg.g.get_neighbors(sg.t1, node_type=rep.IntermediateValue) == [sg.iv]


def describe_get_in_edges() -> None:
    def should_return_all_in_edges(sg: SmallGraph) -> None:
        assert sg.g.get_in_edges(sg.t1) == [(sg.kw, sg.iv)]

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.get_in_edges(sg.t1, edge_type=rep.Keyword) == [(sg.kw, sg.iv)]
        assert sg.g.get_in_edges(sg.t1, edge_type=rep.Order) == []


def describe_get_out_edges() -> None:
    def should_return_all_out_edges(sg: SmallGraph) -> None:
        out_edges = sg.g.get_out_edges(sg.t1)

        assert len(out_edges) == 2
        assert set(out_edges) == {(rep.ORDER, sg.t2), (rep.NOTIFIES, sg.handler)}

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.get_out_edges(sg.t1, edge_type=rep.Order) == [(rep.ORDER, sg.t2)]
        assert sg.g.get_out_edges(sg.t1, edge_type=rep.Use) == []

    def should_return_nothing_for_sink(sg: SmallGraph) -> None:
        assert sg.g.get_out_edges(sg.t2) == []


def describe_get_edges_between() -> None:
    def should_return_all_edges(sg: SmallGraph) -> None:
        sg.g.add_edge(sg.t1, sg.t2, rep.ORDER_TRANS)

        assert set(sg.g.get_edges_between(sg.t1, sg.t2)) == {
            rep.ORDER,
            rep.ORDER_TRANS,
        }

    def should_filter_by_edge_type(sg: SmallGraph) -> None:
        assert sg.g.get_edges_between(sg.t1, sg.t2, edge_type=rep.Order) == [rep.ORDER]
        assert sg.g.get_edges_between(sg.t1, sg.t2, edge_type=rep.Notifies) == []

    def should_return_empty_if_no_edge(sg: SmallGraph) -> None:
        assert sg.g.get_edges_between(sg.t2, sg.t1) == []
        assert sg.g.get_edges_between(sg.t2, sg.handler, edge_type=rep.Order) == []


def describe_remove_edge() -> None:
    def should_remove_existing_edge(sg: SmallGraph) -> None:
        sg.g.reset_dirty()

        sg.g.remove_edge(sg.t1, sg.t2, rep.ORDER)

        assert not sg.g.has_edge(sg.t1, sg.t2, rep.ORDER)
        assert sg.g.num_edges == 4
        assert sg.g.is_dirty

    def should_only_remove_matching_edge(sg: SmallGraph) -> None:
        sg.g.add_edge(sg.t1, sg.t2, rep.ORDER_TRANS)

        sg.g.remove_edge(sg.t1, sg.t2, rep.ORDER)

        assert sg.g.get_edges_between(sg.t1, sg.t2) == [rep.ORDER_TRANS]

    def should_ignore_missing_edge(sg: SmallGraph) -> None:
        sg.g.reset_dirty()

        sg.g.remove_edge(sg.t1, sg.t2, rep.ORDER_BACK)
        sg.g.remove_edge(sg.t2, sg.t1, rep.ORDER)

        assert sg.g.num_edges == 5
        assert not sg.g.is_dirty


def describe_remove_node() -> None:
    def should_remove_node_and_its_edges(sg: SmallGraph) -> None:
        sg.g.reset_dirty()

        sg.g.remove_node(sg.t1)

        assert sg.g.num_nodes == 5
        assert not sg.g.has_node(sg.t1)
        assert sg.g.num_edges == 2
        assert sg.g.is_dirty


def describe_replace_edge() -> None:
    def should_replace_existing_edge(sg: SmallGraph) -> None:
        sg.g.replace_edge(sg.t1, sg.t2, rep.ORDER, rep.ORDER_TRANS)

        assert sg.g.get_edges_between(sg.t1, sg.t2) == [rep.ORDER_TRANS]
        assert sg.g.num_edges == 5

    def should_reject_missing_edge(sg: SmallGraph) -> None:
        with pytest.raises(AssertionError, match="does not exist"):
            sg.g.replace_edge(sg.t1, sg.t2, rep.ORDER_BACK, rep.ORDER_TRANS)

    def should_reject_disallowed_new_edge(sg: SmallGraph) -> None:
        with pytest.raises(TypeError):
            sg.g.replace_edge(sg.t1, sg.t2, rep.ORDER, rep.USE)


def describe_replace_node() -> None:
    def should_move_edges_to_new_node(sg: SmallGraph) -> None:
        new = rep.Task(action="copy")

        sg.g.replace_node(sg.t1, new)

        assert sg.g.has_node(new)
        assert sg.g.num_nodes == 6
        assert not sg.g.has_node(sg.t1)
        assert sg.g.get_in_edges(new) == [(sg.kw, sg.iv)]
        assert set(sg.g.get_out_edges(new)) == {
            (rep.ORDER, sg.t2),
            (rep.NOTIFIES, sg.handler),
        }

    def should_reject_node_already_in_graph(sg: SmallGraph) -> None:
        with pytest.raises(ValueError, match="already exists"):
            sg.g.replace_node(sg.t1, sg.t2)


def describe_dirty_flag() -> None:
    def should_start_clean(g: rep.Graph) -> None:
        assert not g.is_dirty

    def should_be_dirty_after_adding_node(g: rep.Graph) -> None:
        g.add_node(rep.Task(action="file"))

        assert g.is_dirty

    def should_be_dirty_after_adding_edge(sg: SmallGraph) -> None:
        sg.g.reset_dirty()

        sg.g.add_edge(sg.t1, sg.t2, rep.ORDER_TRANS)

        assert sg.g.is_dirty

    def should_not_be_dirty_after_dropping_duplicate_edge(sg: SmallGraph) -> None:
        sg.g.reset_dirty()

        sg.g.add_edge(sg.t1, sg.t2, rep.ORDER)

        assert not sg.g.is_dirty

    def should_reset_and_set(g: rep.Graph) -> None:
        g.set_dirty()
        assert g.is_dirty

        g.reset_dirty()
        assert not g.is_dirty
