from __future__ import annotations

from typing import TYPE_CHECKING

from textwrap import dedent

import pytest

from scansible.pdg import build_pdg
from scansible.pdg import representation as rep
from tests import graph_pattern as gp

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from tests._utils import MakeProject

type _GraphEdge = tuple[rep.Node, rep.Edge, rep.Node]


def _graph(
    edges: Iterable[_GraphEdge] = (), *, nodes: Iterable[rep.Node] = ()
) -> rep.Graph:
    graph = rep.Graph()
    graph.add_nodes(nodes)
    for source, edge, target in edges:
        graph.add_nodes([source, target])
        graph.add_edge(source, target, edge)
    return graph


def _var(name: str = "x", *, version: int = 0, value_version: int = 0) -> rep.Variable:
    return rep.Variable(
        name=name, version=version, value_version=value_version, scope_level=1
    )


def _expr(expr: str = "{{ x }}") -> rep.Expression:
    return rep.Expression(expr=expr)


def _lit(value: rep.ScalarValue, type_: rep.ValidTypeStr) -> rep.ScalarLiteral:
    return rep.ScalarLiteral(value=value, type=type_)


def _defined_var() -> rep.Graph:
    """Graph of `x` defined by literal 1 and used by `{{ x }}`."""
    x = _var()
    return _graph([(_lit(1, "int"), rep.DEF, x), (x, rep.Input(), _expr())])


def describe_pattern():
    def chains_return_their_tail():
        p = gp.Pattern()
        x = p.Var("x")

        tail = x.INPUT.Expr("{{ x }}")

        assert p.nodes == [x, tail]
        assert p.edges == [(x, rep.Input(), tail)]

    def to_connects_existing_nodes():
        p = gp.Pattern()
        task = p.Task("debug")

        first = p.IV().KEYWORD("a").to(task)
        second = p.IV().KEYWORD("b").to(task)

        assert first is second is task
        assert len(p.nodes) == 3

    def to_rejects_node_of_other_pattern():
        with pytest.raises(ValueError, match="different patterns"):
            _ = gp.Var("x").INPUT.to(gp.Expr("{{ x }}"))

    def shorthands_start_new_patterns():
        x = gp.Var("x")

        expr = x.INPUT.Expr("{{ x }}")

        assert gp.Var("x").pattern is not x.pattern
        assert x.pattern.nodes == [x, expr]

    @pytest.mark.parametrize(
        ("node", "rendered"),
        [
            (gp.Var(), "Var()"),
            (gp.Var("x", version=1), "Var('x', version=1)"),
            (gp.Lit(1), "Lit(1)"),
            (gp.Lit(type="VaultValue"), "Lit(type='VaultValue')"),
            (gp.Lit("x", type="VaultValue"), "Lit('x', type='VaultValue')"),
            (
                gp.Expr("{{ now() }}", impure_components=["now"]),
                "Expr('{{ now() }}', impure_components=('now',))",
            ),
            (gp.Seq(), "Seq()"),
            (gp.Map(), "Map()"),
            (gp.IV(), "IV()"),
            (gp.Task("debug", name=None), "Task('debug', name=None)"),
        ],
    )
    def renders_as_constructor_call(node: gp.NodePattern[rep.Node], rendered: str):
        assert repr(node) == rendered


def describe_node_matching():
    @pytest.mark.parametrize(
        ("node", "pattern", "matches"),
        [
            (_var(version=3), gp.Var("x"), True),
            (_var(version=3), gp.Var("x", version=0), False),
            (_var(), gp.Var("y"), False),
            (_var(), gp.Var(), True),
            (_var(), gp.Var(prior_version=None), True),
            (_expr(), gp.Var(), False),
            (_lit(None, "NoneType"), gp.Lit(None), True),
            (_lit(None, "NoneType"), gp.Lit(), True),
            (_lit("None", "str"), gp.Lit(None), False),
            (_lit(1, "int"), gp.Lit(True), False),  # noqa: FBT003
            (_lit(True, "bool"), gp.Lit(1), False),  # noqa: FBT003
            (_lit("s", "VaultValue"), gp.Lit("s"), False),
            (_lit("s", "VaultValue"), gp.Lit(type="VaultValue"), True),
            (rep.CompositeLiteral(type="seq"), gp.Lit(), False),
            (rep.CompositeLiteral(type="seq"), gp.Seq(), True),
            (rep.CompositeLiteral(type="seq"), gp.Map(), False),
            (
                rep.Expression(expr="{{ now() }}", impure_components=["now"]),
                gp.Expr(impure_components=["now"]),
                True,
            ),
            (rep.Task(action="debug", name="hi"), gp.Task("debug"), True),
            (rep.Task(action="debug", name="hi"), gp.Task(name=None), False),
        ],
        ids=[
            "unspecified-field-is-wildcard",
            "specified-field-must-equal",
            "different-name",
            "no-args-matches-kind",
            "explicit-none",
            "different-kind",
            "lit-none",
            "lit-no-args",
            "lit-none-is-not-string",
            "lit-bool-is-not-int",
            "lit-int-is-not-bool",
            "lit-inferred-type",
            "lit-explicit-type",
            "lit-is-scalar-only",
            "seq",
            "seq-is-not-map",
            "expr-impure-components",
            "task-action",
            "task-name",
        ],
    )
    def matches_kind_and_given_fields(
        node: rep.Node, pattern: gp.NodePattern[rep.Node], matches: bool
    ):
        assert pattern.matches(node) is matches


def _wildcard(p: gp.Pattern, node: rep.Node) -> gp.NodePattern[rep.Node]:
    match node:
        case rep.Variable():
            return p.Var()
        case rep.Expression():
            return p.Expr()
        case rep.ScalarLiteral():
            return p.Lit()
        case rep.CompositeLiteral():
            return p.Seq()
        case rep.Task():
            return p.Task()
        case _:
            return p.IV()


def _graph_as_pattern(graph: rep.Graph) -> str:
    with pytest.raises(AssertionError) as exc_info:
        gp.assert_graph(graph, gp.Pattern(), match_order=True)
    return str(exc_info.value).partition("Graph as pattern:\n")[2]


type _Step = Callable[[gp.NodePattern[rep.Node]], gp.EdgeStep]

EDGE_CASES: list[tuple[rep.Node, rep.Edge, rep.Node, _Step, str]] = [
    (_lit(1, "int"), rep.DEF, _var(), lambda n: n.DEF, "DEF"),
    (
        _expr(),
        rep.DefLoopItem(loop_with="items"),
        _var(),
        lambda n: n.DEF_LOOP_ITEM(loop_with="items"),
        "DEF_LOOP_ITEM(loop_with='items')",
    ),
    (_var(), rep.USE, _expr(), lambda n: n.USE, "USE"),
    (_var(), rep.Input(), _expr(), lambda n: n.INPUT, "INPUT"),
    (
        rep.IntermediateValue(identifier=0),
        rep.Keyword(keyword="args.msg"),
        rep.Task(action="debug"),
        lambda n: n.KEYWORD("args.msg"),
        "KEYWORD('args.msg')",
    ),
    (
        _lit(1, "int"),
        rep.Composition(index="0"),
        rep.CompositeLiteral(type="seq"),
        lambda n: n.COMPOSITION("0"),
        "COMPOSITION('0')",
    ),
    (
        rep.IntermediateValue(identifier=0),
        rep.WHEN,
        rep.Task(action="debug"),
        lambda n: n.WHEN,
        "WHEN",
    ),
    (
        rep.IntermediateValue(identifier=0),
        rep.LOOP,
        rep.Task(action="debug"),
        lambda n: n.LOOP,
        "LOOP",
    ),
    (
        rep.Task(action="a"),
        rep.NOTIFIES,
        rep.Task(action="b"),
        lambda n: n.NOTIFIES,
        "NOTIFIES",
    ),
    (
        rep.Task(action="a"),
        rep.ORDER,
        rep.Task(action="b"),
        lambda n: n.ORDER(),
        "ORDER()",
    ),
    (
        rep.Task(action="a"),
        rep.ORDER_TRANS,
        rep.Task(action="b"),
        lambda n: n.ORDER(transitive=True),
        "ORDER(transitive=True)",
    ),
]


def describe_edge_steps():
    @pytest.mark.parametrize(
        ("source", "edge", "target", "step", "rendered"),
        EDGE_CASES,
        ids=[case[-1] for case in EDGE_CASES],
    )
    def match_and_render_their_edge(
        source: rep.Node,
        edge: rep.Edge,
        target: rep.Node,
        step: _Step,
        rendered: str,
    ):
        graph = _graph([(source, edge, target)])
        p = gp.Pattern()

        _ = step(_wildcard(p, source)).to(_wildcard(p, target))

        gp.assert_graph(graph, p, match_order=True)
        assert _graph_as_pattern(graph).endswith(f"n0.{rendered}.to(n1)")

    def records_repeated_edge_once():
        p = gp.Pattern()
        x, expr = p.Var(), p.Expr()

        _ = x.INPUT.to(expr)
        _ = x.INPUT.to(expr)

        assert len(p.edges) == 1


def describe_graph_rendering():
    @pytest.mark.parametrize(
        ("node", "rendered"),
        [
            (
                rep.Variable(
                    name="x", version=1, value_version=0, scope_level=1, prior_version=0
                ),
                "Var('x', version=1, value_version=0, scope_level=1, prior_version=0)",
            ),
            (
                rep.Expression(expr="{{ now() }}", impure_components=["now"]),
                "Expr('{{ now() }}', impure_components=('now',))",
            ),
            (_lit("s", "VaultValue"), "Lit('s', type='VaultValue')"),
            (rep.CompositeLiteral(type="seq"), "Seq()"),
            (rep.CompositeLiteral(type="map"), "Map()"),
            (rep.IntermediateValue(identifier=0), "IV()"),
            (rep.Task(action="debug"), "Task('debug')"),
            (rep.Task(action="debug", name="hi"), "Task('debug', name='hi')"),
        ],
    )
    def renders_node_fields(node: rep.Node, rendered: str):
        graph = _graph(nodes=[node])

        assert (
            _graph_as_pattern(graph) == f"    p = gp.Pattern()\n    n0 = p.{rendered}"
        )


def describe_assert_graph():
    def accepts_matching_pattern():
        p = gp.Pattern()
        _ = p.Lit(1).DEF.Var("x").INPUT.Expr("{{ x }}")

        gp.assert_graph(_defined_var(), p)

    def accepts_node_for_its_pattern():
        gp.assert_graph(_defined_var(), gp.Lit(1).DEF.Var("x").INPUT.Expr("{{ x }}"))

    @pytest.mark.parametrize(
        "pattern",
        [
            gp.Lit(1).DEF.Var("x"),
            gp.Lit(1).DEF.Var("x").INPUT.Expr("{{ x }}").DEF.IV(),
            gp.Lit(1).DEF.Var("x").USE.Expr("{{ x }}"),
            gp.Lit(2).DEF.Var("x").INPUT.Expr("{{ x }}"),
        ],
        ids=["missing-node", "extra-node", "different-edge", "different-node"],
    )
    def rejects_mismatch(pattern: gp.NodePattern[rep.Node]):
        with pytest.raises(AssertionError, match="Graph does not match pattern"):
            gp.assert_graph(_defined_var(), pattern)

    def maps_isomorphic_branches_to_distinct_nodes():
        p = gp.Pattern()
        x = p.Lit(1).DEF.Var("x")
        _ = x.INPUT.Expr("{{ x }}")
        _ = x.INPUT.Expr("{{ x }}")
        x_node = _var()
        two_uses = _graph(
            [
                (_lit(1, "int"), rep.DEF, x_node),
                (x_node, rep.Input(), _expr()),
                (x_node, rep.Input(), _expr()),
            ]
        )

        gp.assert_graph(two_uses, p)
        with pytest.raises(AssertionError):
            gp.assert_graph(_defined_var(), p)

    def matches_fan_in():
        seq, hello, world = (
            rep.CompositeLiteral(type="seq"),
            _lit("hello", "str"),
            _lit("world", "str"),
        )
        graph = _graph(
            [
                (hello, rep.Composition(index="0"), seq),
                (world, rep.Composition(index="1"), seq),
            ]
        )
        p = gp.Pattern()
        seq_pattern = p.Seq()
        _ = p.Lit("hello").COMPOSITION("0").to(seq_pattern)
        _ = p.Lit("world").COMPOSITION("1").to(seq_pattern)

        gp.assert_graph(graph, p)

    def matches_parallel_edges_exactly():
        iv, task = rep.IntermediateValue(identifier=0), rep.Task(action="copy")
        graph = _graph(
            [
                (iv, rep.Keyword(keyword="args.src"), task),
                (iv, rep.Keyword(keyword="args.dest"), task),
            ]
        )
        both = gp.Pattern()
        both_iv, both_task = both.IV(), both.Task("copy")
        _ = both_iv.KEYWORD("args.src").to(both_task)
        _ = both_iv.KEYWORD("args.dest").to(both_task)

        gp.assert_graph(graph, both)
        with pytest.raises(AssertionError):
            gp.assert_graph(graph, gp.IV().KEYWORD("args.src").Task("copy"))

    def ignores_order_edges_by_default():
        first, second = rep.Task(action="a"), rep.Task(action="b")
        graph = _graph([(first, rep.ORDER, second)])
        p = gp.Pattern()
        _ = p.Task("a")
        _ = p.Task("b")

        gp.assert_graph(graph, p)
        with pytest.raises(AssertionError):
            gp.assert_graph(graph, p, match_order=True)

    def matches_order_edges_when_asked():
        first, second = rep.Task(action="a"), rep.Task(action="b")
        graph = _graph([(first, rep.ORDER, second), (second, rep.ORDER_BACK, first)])
        p = gp.Pattern()
        a = p.Task("a")
        b = a.ORDER().Task("b")
        _ = b.ORDER(back=True).to(a)

        gp.assert_graph(graph, p, match_order=True)

    def rejects_order_edges_in_pattern_by_default():
        with pytest.raises(ValueError, match="match_order=True"):
            gp.assert_graph(rep.Graph(), gp.Task("a").ORDER().Task("b"))

    def explains_mismatch_with_graph_as_pattern():
        with pytest.raises(AssertionError) as exc_info:
            gp.assert_graph(_defined_var(), gp.Lit(2).DEF.Var("x"))

        assert str(exc_info.value) == dedent(
            """\
            Graph does not match pattern (graph: 3 nodes, 2 edges; pattern: 2 nodes, 1 edges)
            Pattern nodes matching no graph node:
                Lit(2)
            Graph as pattern:
                p = gp.Pattern()
                n0 = p.Lit(1)
                n1 = p.Var('x', version=0, value_version=0, scope_level=1)
                n2 = p.Expr('{{ x }}')
                n0.DEF.to(n1)
                n1.INPUT.to(n2)"""
        )


def describe_find_nodes():
    def returns_matches_in_node_order(make_project: MakeProject):
        source = """
            - hosts: localhost
              vars:
                x: 1
              tasks:
                - debug: msg={{ x }}
                - debug: msg={{ x }}
        """
        graph = build_pdg(make_project(source) / "main.yml", []).graph

        found = gp.find_nodes(graph, gp.Var("x"))

        assert [v.value_version for v in found] == [0, 1]

    def ignores_edges_outside_pattern():
        graph = _defined_var()

        [found] = gp.find_nodes(graph, gp.Var("x"))

        assert found.name == "x"

    def deduplicates_images_of_selected_node():
        x = _var()
        graph = _graph([(x, rep.Input(), _expr()), (x, rep.Input(), _expr())])
        p = gp.Pattern()
        x_pattern = p.Var("x")
        _ = x_pattern.INPUT.Expr()

        assert gp.find_nodes(graph, x_pattern) == [x]

    def returns_nothing_without_match():
        assert gp.find_nodes(_defined_var(), gp.Var("y")) == []


def describe_find_node():
    def selects_node_by_its_neighbourhood(make_project: MakeProject):
        source = """
            - hosts: localhost
              vars:
                x: 1
              tasks:
                - debug: msg={{ x }}
                  when: x > 0
        """
        graph = build_pdg(make_project(source) / "main.yml", []).graph
        p = gp.Pattern()
        condition = p.IV()
        _ = condition.WHEN.Task("debug")

        found = gp.find_node(graph, condition)

        assert graph.get_predecessors(found, edge=rep.DEF) == [
            gp.find_node(graph, gp.Expr("x > 0"))
        ]

    def rejects_ambiguous_match():
        x = _var()
        graph = _graph([(x, rep.Input(), _expr()), (x, rep.Input(), _expr())])

        with pytest.raises(
            AssertionError,
            match=r"Expected exactly one match for Expr\('\{\{ x \}\}'\), found 2",
        ):
            _ = gp.find_node(graph, gp.Expr("{{ x }}"))

    def rejects_missing_match():
        with pytest.raises(AssertionError, match="found 0"):
            _ = gp.find_node(_defined_var(), gp.Var("y"))
