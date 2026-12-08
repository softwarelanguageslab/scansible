from __future__ import annotations

from typing import TYPE_CHECKING, final, override

import pytest
from loguru import logger

from scansible.checks.security.db import GraphDatabase
from scansible.checks.security.rules.base import GraphDBRule, RuleQuery
from scansible.pdg import (
    DEF,
    Expression,
    Graph,
    IntermediateValue,
    Node,
    NodeLocation,
    ScalarLiteral,
)
from tests import nodes

if TYPE_CHECKING:
    from collections.abc import Iterator


@final
class _StubRule(GraphDBRule):
    code = "TEST"
    description = "stub"

    @property
    @override
    def query(self) -> RuleQuery:
        return "", {}

    @override
    def describe(self, label: str) -> str:
        return label


def _literal(value: str) -> ScalarLiteral:
    return ScalarLiteral(type="str", value=value)


def _get_location(graph: Graph, node: Node) -> NodeLocation:
    with GraphDatabase(graph) as db:
        return _StubRule()._get_location(db, node.node_id)  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]


@pytest.fixture
def logged_errors() -> Iterator[list[str]]:
    messages: list[str] = []
    handler_id = logger.add(lambda m: messages.append(str(m)), level="ERROR")
    yield messages
    logger.remove(handler_id)


def describe_get_location():
    def returns_real_location_unchanged():
        graph = Graph()
        var = nodes.var("a", location=nodes.loc(3))
        graph.add_node(var)

        assert _get_location(graph, var) == nodes.loc(3)

    def follows_single_assignment_from_synthetic_node():
        graph = Graph()
        lit, var = _literal("x"), nodes.var("a", location=nodes.loc(5))
        graph.add_nodes([lit, var])
        graph.add_edge(lit, var, DEF)

        assert _get_location(graph, lit) == nodes.loc(5)

    def follows_chain_of_synthetic_nodes():
        graph = Graph()
        expr = Expression(expr="{{ b }}")
        iv = IntermediateValue(identifier=0)
        var = nodes.var("a", location=nodes.loc(7))
        graph.add_nodes([expr, iv, var])
        graph.add_edge(expr, iv, DEF)
        graph.add_edge(iv, var, DEF)

        assert _get_location(graph, expr) == nodes.loc(7)

    def unassigned_synthetic_node_stays_synthetic_and_logs(
        logged_errors: list[str],
    ):
        graph = Graph()
        lit = _literal("x")
        graph.add_node(lit)

        assert _get_location(graph, lit).is_synthetic
        assert any("is not assigned" in m for m in logged_errors)

    def multiply_assigned_synthetic_node_stays_synthetic_and_logs(
        logged_errors: list[str],
    ):
        graph = Graph()
        lit = _literal("x")
        var1 = nodes.var("a", location=nodes.loc(5))
        var2 = nodes.var("b", location=nodes.loc(6))
        graph.add_nodes([lit, var1, var2])
        graph.add_edge(lit, var1, DEF)
        graph.add_edge(lit, var2, DEF)

        assert _get_location(graph, lit).is_synthetic
        assert any("assigned multiple times" in m for m in logged_errors)
