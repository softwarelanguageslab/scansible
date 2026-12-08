"""Typed graph patterns to assert on and query PDGs.

Build a `Pattern` by chaining node and edge steps, then match it with `assert_graph`,
`find_node` or `find_nodes`. Every node pattern object stands for one distinct graph node,
and arguments left out match anything:

    p = gp.Pattern()
    x, debug = p.Var("x", version=0), p.Task("debug")
    p.Lit(1).DEF.to(x)
    x.INPUT.Expr("{{ x }}").DEF.IV().KEYWORD("args.msg").to(debug)

Edge steps map to `representation` edges: `DEF` (`Def`), `DEF_LOOP_ITEM` (`DefLoopItem`),
`USE` (`Use`), `INPUT` (`Input`), `KEYWORD` (`Keyword`), `COMPOSITION` (`Composition`),
`WHEN` (`When`), `LOOP` (`Loop`), `NOTIFIES` (`Notifies`) and `ORDER` (`Order`). A step
is completed by a node constructor or by `.to(existing)`. Every chain returns its tail node.

Node constructors take at most one positional argument (name, expression, value, action).
`Lit()` is any scalar literal, `Lit(None)` the `None` literal. Locations are never
matched. `gp.Var(...)` etc. are shorthands for `gp.Pattern().Var(...)`, for lookups.

The whole pattern is matched at once, so two isomorphic branches need two distinct graph
branches. Reuse a node object to mean the same node. `assert_graph` is an exact match and
prints the actual graph as pattern code on failure. `find_nodes`/`find_node` match the
node's pattern as a subgraph.

Write patterns as one chain where the data flow is linear, giving a node a variable only
when it has a second edge. Discard unused chain results with `_ = ...`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, final, override

import abc
import builtins
from collections import defaultdict
from datetime import date, datetime

import rustworkx as rx

from scansible.pdg import representation as rep

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping


@final
class _Any:
    @override
    def __repr__(self) -> str:
        return "<any>"


_ANY = _Any()

type _Fields = dict[str, object]


def _given(**fields: object) -> _Fields:
    return {key: value for key, value in fields.items() if value is not _ANY}


_LITERAL_TYPES: dict[type, rep.ValidTypeStr] = {
    type(None): "NoneType",
    bool: "bool",
    int: "int",
    float: "float",
    str: "str",
    datetime: "datetime",
    date: "date",
}


class _NodeFactory(abc.ABC):
    """Node pattern constructors, shared by patterns and edge steps."""

    @abc.abstractmethod
    def _add[T: rep.Node](self, kind: type[T], fields: _Fields) -> NodePattern[T]: ...

    def Var(
        self,
        name: str | _Any = _ANY,
        *,
        version: int | _Any = _ANY,
        value_version: int | _Any = _ANY,
        scope_level: int | _Any = _ANY,
        prior_version: int | _Any | None = _ANY,
    ) -> NodePattern[rep.Variable]:
        return self._add(
            rep.Variable,
            _given(
                name=name,
                version=version,
                value_version=value_version,
                scope_level=scope_level,
                prior_version=prior_version,
            ),
        )

    def Expr(
        self,
        expr: str | _Any = _ANY,
        *,
        impure_components: Iterable[str] | _Any = _ANY,
    ) -> NodePattern[rep.Expression]:
        fields = _given(expr=expr)
        if not isinstance(impure_components, _Any):
            fields["impure_components"] = tuple(impure_components)
        return self._add(rep.Expression, fields)

    def Lit(
        self,
        value: rep.ScalarValue | _Any = _ANY,
        *,
        type: rep.ValidTypeStr | _Any = _ANY,  # noqa: A002 -- mirrors the node field
    ) -> NodePattern[rep.ScalarLiteral]:
        if isinstance(type, _Any) and not isinstance(value, _Any):
            return self._add(
                rep.ScalarLiteral,
                {"value": value, "type": _LITERAL_TYPES[builtins.type(value)]},
            )
        return self._add(rep.ScalarLiteral, _given(value=value, type=type))

    def Seq(self) -> NodePattern[rep.CompositeLiteral]:
        return self._add(rep.CompositeLiteral, {"type": "seq"})

    def Map(self) -> NodePattern[rep.CompositeLiteral]:
        return self._add(rep.CompositeLiteral, {"type": "map"})

    def IV(self) -> NodePattern[rep.IntermediateValue]:
        return self._add(rep.IntermediateValue, {})

    def Task(
        self, action: str | _Any = _ANY, *, name: str | _Any | None = _ANY
    ) -> NodePattern[rep.Task]:
        return self._add(rep.Task, _given(action=action, name=name))


@final
class Pattern(_NodeFactory):
    """A graph of node patterns, matched as a whole."""

    def __init__(self) -> None:
        self.nodes: list[NodePattern[rep.Node]] = []
        self.edges: list[
            tuple[NodePattern[rep.Node], rep.Edge, NodePattern[rep.Node]]
        ] = []

    def add_node[T: rep.Node](self, kind: type[T], fields: _Fields) -> NodePattern[T]:
        node = NodePattern(self, kind, fields)
        self.nodes.append(node)
        return node

    def add_edge(
        self,
        source: NodePattern[rep.Node],
        edge: rep.Edge,
        target: NodePattern[rep.Node],
    ) -> None:
        if source.pattern is not self or target.pattern is not self:
            raise ValueError("Cannot connect nodes of different patterns")
        if (source, edge, target) not in self.edges:
            self.edges.append((source, edge, target))

    @override
    def _add[T: rep.Node](self, kind: type[T], fields: _Fields) -> NodePattern[T]:
        return self.add_node(kind, fields)


@final
class NodePattern[T: rep.Node]:
    """A node of a `Pattern`, matching graph nodes of one kind with the given fields."""

    def __init__(self, pattern: Pattern, kind: type[T], fields: _Fields) -> None:
        self._pattern = pattern
        self._kind = kind
        self._fields = fields

    @property
    def pattern(self) -> Pattern:
        return self._pattern

    @property
    def kind(self) -> type[T]:
        return self._kind

    def matches(self, node: rep.Node) -> bool:
        return type(node) is self._kind and all(
            getattr(node, key) == value for key, value in self._fields.items()
        )

    @property
    def DEF(self) -> EdgeStep:
        return EdgeStep(self, rep.DEF)

    def DEF_LOOP_ITEM(self, *, loop_with: str | None = None) -> EdgeStep:
        return EdgeStep(self, rep.DefLoopItem(loop_with=loop_with))

    @property
    def USE(self) -> EdgeStep:
        return EdgeStep(self, rep.USE)

    @property
    def INPUT(self) -> EdgeStep:
        return EdgeStep(self, rep.Input())

    def KEYWORD(self, keyword: str) -> EdgeStep:
        return EdgeStep(self, rep.Keyword(keyword=keyword))

    def COMPOSITION(self, index: str) -> EdgeStep:
        return EdgeStep(self, rep.Composition(index=index))

    @property
    def WHEN(self) -> EdgeStep:
        return EdgeStep(self, rep.WHEN)

    @property
    def LOOP(self) -> EdgeStep:
        return EdgeStep(self, rep.LOOP)

    @property
    def NOTIFIES(self) -> EdgeStep:
        return EdgeStep(self, rep.NOTIFIES)

    def ORDER(self, *, back: bool = False, transitive: bool = False) -> EdgeStep:
        return EdgeStep(self, rep.Order(back=back, transitive=transitive))

    @override
    def __repr__(self) -> str:
        return _render_node(self._kind, self._fields)


@final
class EdgeStep(_NodeFactory):
    """An edge leaving a node pattern, completed by a target node."""

    def __init__(self, source: NodePattern[rep.Node], edge: rep.Edge) -> None:
        self._source = source
        self._edge = edge

    def to[T: rep.Node](self, target: NodePattern[T]) -> NodePattern[T]:
        self._source.pattern.add_edge(self._source, self._edge, target)
        return target

    @override
    def _add[T: rep.Node](self, kind: type[T], fields: _Fields) -> NodePattern[T]:
        return self.to(self._source.pattern.add_node(kind, fields))


@final
class _FreshPattern(_NodeFactory):
    @override
    def _add[T: rep.Node](self, kind: type[T], fields: _Fields) -> NodePattern[T]:
        return Pattern().add_node(kind, fields)


# One-node shorthands, each starting a new pattern.
_fresh = _FreshPattern()
Var = _fresh.Var
Expr = _fresh.Expr
Lit = _fresh.Lit
Seq = _fresh.Seq
Map = _fresh.Map
IV = _fresh.IV
Task = _fresh.Task


def assert_graph(
    graph: rep.Graph,
    pattern: Pattern | NodePattern[rep.Node],
    *,
    match_order: bool = False,
) -> None:
    """Assert that graph is exactly the pattern, ignoring `ORDER` edges unless asked."""
    __tracebackhide__ = True
    if isinstance(pattern, NodePattern):
        pattern = pattern.pattern
    if not match_order and any(isinstance(e, rep.Order) for _, e, _ in pattern.edges):
        raise ValueError("Pattern has ORDER edges, pass match_order=True")

    matcher = _Matcher(graph, pattern, match_order=match_order)
    if next(matcher.mappings(exact=True), None) is None:
        raise AssertionError(matcher.explain_mismatch())


def find_nodes[T: rep.Node](graph: rep.Graph, node: NodePattern[T]) -> list[T]:
    """Find the graph nodes node can map to when its pattern matches part of graph."""
    matcher = _Matcher(graph, node.pattern, match_order=True)
    target = node.pattern.nodes.index(node)
    images = {
        found.node_id: found
        for mapping in matcher.mappings(exact=False)
        if isinstance(found := matcher.graph_nodes[mapping[target]], node.kind)
    }
    return [images[node_id] for node_id in sorted(images)]


def find_node[T: rep.Node](graph: rep.Graph, node: NodePattern[T]) -> T:
    """Find the single graph node node can map to, see `find_nodes`."""
    __tracebackhide__ = True
    found = find_nodes(graph, node)
    if len(found) != 1:
        candidates = "".join(f"\n    {_render_graph_node(n)}" for n in found)
        raise AssertionError(
            f"Expected exactly one match for {node!r}, found {len(found)}{candidates}"
        )
    return found[0]


type _EdgeSets = Mapping[tuple[int, int], frozenset[rep.Edge]]


def _collapse(
    edges: Iterable[tuple[int, rep.Edge, int]], *, match_order: bool
) -> _EdgeSets:
    # The PDG is a multigraph, VF2 needs at most one edge per node pair.
    sets: defaultdict[tuple[int, int], set[rep.Edge]] = defaultdict(set)
    for source, edge, target in edges:
        if match_order or not isinstance(edge, rep.Order):
            sets[source, target].add(edge)
    return {pair: frozenset(edges) for pair, edges in sets.items()}


def _digraph(
    num_nodes: int, edges: _EdgeSets
) -> rx.PyDiGraph[int, frozenset[rep.Edge]]:
    graph = rx.PyDiGraph[int, frozenset[rep.Edge]](multigraph=False)
    _ = graph.add_nodes_from(range(num_nodes))
    for (source, target), edge_set in edges.items():
        _ = graph.add_edge(source, target, edge_set)
    return graph


@final
class _Matcher:
    def __init__(
        self, graph: rep.Graph, pattern: Pattern, *, match_order: bool
    ) -> None:
        self.graph_nodes = sorted(graph.nodes, key=lambda n: n.node_id)
        graph_index = {n.node_id: i for i, n in enumerate(self.graph_nodes)}
        self.graph_edges = _collapse(
            (
                (graph_index[source.node_id], edge, graph_index[target.node_id])
                for source, target, edge in graph.edges
            ),
            match_order=match_order,
        )

        self.pattern_nodes = pattern.nodes
        pattern_index = {id(n): i for i, n in enumerate(pattern.nodes)}
        self.pattern_edges = _collapse(
            (
                (pattern_index[id(source)], edge, pattern_index[id(target)])
                for source, edge, target in pattern.edges
            ),
            match_order=match_order,
        )

    def mappings(self, *, exact: bool) -> Iterator[dict[int, int]]:
        """Yield mappings from pattern node indices to graph node indices."""

        def match_edges(
            graph_edges: frozenset[rep.Edge], pattern_edges: frozenset[rep.Edge]
        ) -> bool:
            return (
                graph_edges == pattern_edges if exact else pattern_edges <= graph_edges
            )

        for mapping in rx.vf2_mapping(
            _digraph(len(self.graph_nodes), self.graph_edges),
            _digraph(len(self.pattern_nodes), self.pattern_edges),
            node_matcher=lambda g, p: self.pattern_nodes[p].matches(
                self.graph_nodes[g]
            ),
            edge_matcher=match_edges,
            id_order=False,
            subgraph=not exact,
            induced=False,
        ):
            yield {p: g for g, p in mapping.items()}

    def explain_mismatch(self) -> str:
        num_graph_edges = sum(len(edges) for edges in self.graph_edges.values())
        num_pattern_edges = sum(len(edges) for edges in self.pattern_edges.values())
        lines = [
            "Graph does not match pattern "
            + f"(graph: {len(self.graph_nodes)} nodes, {num_graph_edges} edges; "
            + f"pattern: {len(self.pattern_nodes)} nodes, {num_pattern_edges} edges)"
        ]

        unmatched = [
            p for p in self.pattern_nodes if not any(map(p.matches, self.graph_nodes))
        ]
        if unmatched:
            lines.append("Pattern nodes matching no graph node:")
            lines.extend(f"    {p!r}" for p in unmatched)

        lines.append("Graph as pattern:")
        lines.append("    p = gp.Pattern()")
        lines.extend(
            f"    n{i} = p.{_render_graph_node(node)}"
            for i, node in enumerate(self.graph_nodes)
        )
        lines.extend(
            f"    n{source}.{_render_edge(edge)}.to(n{target})"
            for (source, target), edges in sorted(self.graph_edges.items())
            for edge in sorted(edges, key=_render_edge)
        )
        return "\n".join(lines)


def _fields_of(node: rep.Node) -> _Fields:
    match node:
        case rep.Variable():
            fields: _Fields = {
                "name": node.name,
                "version": node.version,
                "value_version": node.value_version,
                "scope_level": node.scope_level,
            }
            if node.prior_version is not None:
                fields["prior_version"] = node.prior_version
            return fields
        case rep.Expression():
            fields = {"expr": node.expr}
            if node.impure_components:
                fields["impure_components"] = tuple(node.impure_components)
            return fields
        case rep.ScalarLiteral():
            return {"value": node.value, "type": node.type}
        case rep.CompositeLiteral():
            return {"type": node.type}
        case rep.Task():
            return _given(action=node.action, name=node.name or _ANY)
        case _:
            return {}


def _render_graph_node(node: rep.Node) -> str:
    return _render_node(type(node), _fields_of(node))


_CONSTRUCTORS: dict[type[rep.Node], tuple[str, str | None]] = {
    rep.Variable: ("Var", "name"),
    rep.Expression: ("Expr", "expr"),
    rep.ScalarLiteral: ("Lit", "value"),
    rep.IntermediateValue: ("IV", None),
    rep.Task: ("Task", "action"),
}


def _render_node(kind: type[rep.Node], fields: _Fields) -> str:
    fields = dict(fields)
    if kind is rep.CompositeLiteral:
        return "Seq()" if fields.get("type") == "seq" else "Map()"

    name, positional = _CONSTRUCTORS[kind]
    if kind is rep.ScalarLiteral and fields.get("type") == _LITERAL_TYPES.get(
        type(fields.get("value"))
    ):
        del fields["type"]

    args = [repr(fields.pop(positional))] if positional in fields else []
    args.extend(f"{key}={value!r}" for key, value in fields.items())
    return f"{name}({', '.join(args)})"


_PLAIN_EDGES: dict[type[rep.Edge], str] = {
    rep.Def: "DEF",
    rep.Use: "USE",
    rep.Input: "INPUT",
    rep.When: "WHEN",
    rep.Loop: "LOOP",
    rep.Notifies: "NOTIFIES",
}


def _render_edge(edge: rep.Edge) -> str:
    if (plain := _PLAIN_EDGES.get(type(edge))) is not None:
        return plain
    match edge:
        case rep.DefLoopItem(loop_with=loop_with):
            return f"DEF_LOOP_ITEM(loop_with={loop_with!r})"
        case rep.Keyword(keyword=keyword):
            return f"KEYWORD({keyword!r})"
        case rep.Composition(index=index):
            return f"COMPOSITION({index!r})"
        case rep.Order(back=back, transitive=transitive):
            args = [
                f"{key}=True"
                for key, value in (("back", back), ("transitive", transitive))
                if value
            ]
            return f"ORDER({', '.join(args)})"
        case _:
            raise TypeError(f"Unknown edge {edge!r}")
