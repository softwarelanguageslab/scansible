from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

import pytest

from scansible import ast
from scansible.pdg import Graph
from scansible.pdg.builder.context import BuildContext
from scansible.pdg.builder.semantics import EnvironmentType as Env
from tests import graph_pattern as gp

if TYPE_CHECKING:
    from pytest_mock import MockerFixture

    from scansible.pdg.representation import ScalarValue


@pytest.fixture
def context(mocker: MockerFixture, tmp_path: Path) -> BuildContext:
    model = mocker.Mock()
    model.configure_mock(
        **{"path": tmp_path, "root.main_tasks_file.path": Path("tasks/main.yml")}
    )
    return BuildContext(Graph(), model, [], lenient=True)


expr = ast.Expression.model_validate

SCALAR_LITERALS = pytest.mark.parametrize(
    ("literal", "value"),
    [
        (ast.StrLiteral("hello"), "hello"),
        (ast.IntLiteral(1), 1),
        (ast.BoolLiteral(True), True),  # noqa: FBT003
        (ast.StrLiteral("yes"), "yes"),
    ],
    ids=["str", "int", "bool", "yes_str"],
)

STANDALONE_EXPRESSIONS = pytest.mark.parametrize(
    "expression",
    [
        "{{ 1 + 1 }}",
        '{{ "/etc/tzinfo" | basename }}',
        '{{ lookup("indexed_items", [1,2,3]) }}',
        "{{ [1,2,3] | first }}",
        "The time is {{ now() }}",
        '{{ "/etc/tzinfo" is file }}',
        '{{ lookup("pipe", "echo Hello World") }}',
        "{{ [1,2,3] | random }}",
    ],
)


def _seq_literal() -> ast.SeqLiteral[ast.AnyExpression]:
    return ast.SeqLiteral([ast.StrLiteral("hello"), ast.StrLiteral("world")])


def _map_literal() -> ast.MapLiteral[ast.ScalarLiteral, ast.AnyExpression]:
    return ast.MapLiteral[ast.ScalarLiteral, ast.AnyExpression](
        [
            (ast.StrLiteral("hello"), ast.StrLiteral("world")),
            (ast.StrLiteral("key"), ast.StrLiteral("value")),
        ]
    )


def describe_evaluating_expressions():
    @SCALAR_LITERALS
    def should_build_scalar_literal(
        literal: ast.ScalarLiteral, value: ScalarValue, context: BuildContext
    ):
        _ = context.expr.build_expression(literal)

        gp.assert_graph(context.graph, gp.Lit(value))

    def should_build_seq_literal(context: BuildContext):
        _ = context.expr.build_expression(_seq_literal())

        p = gp.Pattern()
        seq = p.Seq()
        _ = p.Lit("hello").COMPOSITION("0").to(seq)
        _ = p.Lit("world").COMPOSITION("1").to(seq)
        gp.assert_graph(context.graph, p)

    def should_build_map_literal(context: BuildContext):
        _ = context.expr.build_expression(_map_literal())

        p = gp.Pattern()
        map_ = p.Map()
        _ = p.Lit("world").COMPOSITION("hello").to(map_)
        _ = p.Lit("value").COMPOSITION("key").to(map_)
        gp.assert_graph(context.graph, p)

    @STANDALONE_EXPRESSIONS
    def should_build_standalone_expression(expression: str, context: BuildContext):
        _ = context.expr.build_expression(expr(expression))

        gp.assert_graph(context.graph, gp.Expr(expression).DEF.IV())

    def should_build_expression_with_dependencies(context: BuildContext):
        context.vars.define_lazy_variable(
            ast.Identifier("test"), Env.CLI_VALUES, ast.StrLiteral("hello world")
        )

        _ = context.expr.build_expression(expr("Value is {{ test }}"))

        gp.assert_graph(
            context.graph,
            gp.Lit("hello world")
            .DEF.Var(
                "test", version=0, value_version=0, scope_level=Env.CLI_VALUES.value
            )
            .INPUT.Expr("Value is {{ test }}")
            .DEF.IV(),
        )

    def should_build_expression_with_complex_dependencies(context: BuildContext):
        context.vars.define_lazy_variable(
            ast.Identifier("test"), Env.CLI_VALUES, expr("{{ 1 + other }}")
        )
        context.vars.define_lazy_variable(
            ast.Identifier("other"), Env.CLI_VALUES, ast.IntLiteral(2)
        )

        _ = context.expr.build_expression(expr("Value is {{ test }}"))

        gp.assert_graph(
            context.graph,
            gp.Lit(2)
            .DEF.Var(
                "other", version=0, value_version=0, scope_level=Env.CLI_VALUES.value
            )
            .INPUT.Expr("{{ 1 + other }}")
            .DEF.IV()
            .DEF.Var(
                "test", version=0, value_version=0, scope_level=Env.CLI_VALUES.value
            )
            .INPUT.Expr("Value is {{ test }}")
            .DEF.IV(),
        )

    def should_build_seq_literal_with_expression(context: BuildContext):
        seq_literal = ast.SeqLiteral([ast.StrLiteral("hello"), expr("{{ 1 + 1 }}")])

        _ = context.expr.build_expression(seq_literal)

        p = gp.Pattern()
        seq = p.Seq()
        _ = p.Lit("hello").COMPOSITION("0").to(seq)
        _ = p.Expr("{{ 1 + 1 }}").DEF.IV().COMPOSITION("1").to(seq)
        gp.assert_graph(context.graph, p)

    @pytest.mark.parametrize(
        ("name", "scope"),
        [
            ("ansible_version", Env.MAGIC_VARS),
            ("ansible_os_family", Env.HOST_FACTS),
            ("target", Env.UNDEFINED),
        ],
        ids=["magic", "host_fact", "undefined"],
    )
    def should_build_expression_reading_unset_variable(
        name: str, scope: Env, context: BuildContext
    ):
        source = f"hello {{{{ {name} }}}}"

        _ = context.expr.build_expression(expr(source))

        gp.assert_graph(
            context.graph,
            gp.Var(name, version=0, value_version=0, scope_level=scope.value)
            .INPUT.Expr(source)
            .DEF.IV(),
        )


def describe_reevaluating_expressions():
    @SCALAR_LITERALS
    def should_rebuild_scalar_literal(
        literal: ast.ScalarLiteral, value: ScalarValue, context: BuildContext
    ):
        _ = context.expr.build_expression(literal)
        _ = context.expr.build_expression(literal)

        p = gp.Pattern()
        for _ in range(2):
            _ = p.Lit(value)
        gp.assert_graph(context.graph, p)

    def should_rebuild_seq_literal(context: BuildContext):
        seq_literal = _seq_literal()

        _ = context.expr.build_expression(seq_literal)
        _ = context.expr.build_expression(seq_literal)

        p = gp.Pattern()
        for _ in range(2):
            seq = p.Seq()
            _ = p.Lit("hello").COMPOSITION("0").to(seq)
            _ = p.Lit("world").COMPOSITION("1").to(seq)
        gp.assert_graph(context.graph, p)

    def should_rebuild_map_literal(context: BuildContext):
        map_literal = _map_literal()

        _ = context.expr.build_expression(map_literal)
        _ = context.expr.build_expression(map_literal)

        p = gp.Pattern()
        for _ in range(2):
            map_ = p.Map()
            _ = p.Lit("world").COMPOSITION("hello").to(map_)
            _ = p.Lit("value").COMPOSITION("key").to(map_)
        gp.assert_graph(context.graph, p)

    @STANDALONE_EXPRESSIONS
    def should_rebuild_standalone_expression(expression: str, context: BuildContext):
        _ = context.expr.build_expression(expr(expression))
        _ = context.expr.build_expression(expr(expression))

        p = gp.Pattern()
        for _ in range(2):
            _ = p.Expr(expression).DEF.IV()
        gp.assert_graph(context.graph, p)

    def should_rebuild_expression_with_dependencies(context: BuildContext):
        context.vars.define_lazy_variable(
            ast.Identifier("test"), Env.CLI_VALUES, ast.StrLiteral("hello world")
        )
        e = expr("Value is {{ test }}")

        _ = context.expr.build_expression(e)
        _ = context.expr.build_expression(e)

        p = gp.Pattern()
        for value_version in (0, 1):
            _ = (
                p.Lit("hello world")
                .DEF.Var(
                    "test",
                    version=0,
                    value_version=value_version,
                    scope_level=Env.CLI_VALUES.value,
                )
                .INPUT.Expr("Value is {{ test }}")
                .DEF.IV()
            )
        gp.assert_graph(context.graph, p)

    def should_rebuild_expression_with_complex_dependencies(context: BuildContext):
        context.vars.define_lazy_variable(
            ast.Identifier("test"), Env.CLI_VALUES, expr("{{ 1 + other }}")
        )
        context.vars.define_lazy_variable(
            ast.Identifier("other"), Env.CLI_VALUES, ast.IntLiteral(2)
        )
        e = expr("Value is {{ test }}")

        _ = context.expr.build_expression(e)
        _ = context.expr.build_expression(e)

        p = gp.Pattern()
        for value_version in (0, 1):
            _ = (
                p.Lit(2)
                .DEF.Var(
                    "other",
                    version=0,
                    value_version=value_version,
                    scope_level=Env.CLI_VALUES.value,
                )
                .INPUT.Expr("{{ 1 + other }}")
                .DEF.IV()
                .DEF.Var(
                    "test",
                    version=0,
                    value_version=value_version,
                    scope_level=Env.CLI_VALUES.value,
                )
                .INPUT.Expr("Value is {{ test }}")
                .DEF.IV()
            )
        gp.assert_graph(context.graph, p)

    def should_rebuild_seq_literal_with_expression(context: BuildContext):
        seq_literal = ast.SeqLiteral([ast.StrLiteral("hello"), expr("{{ 1 + 1 }}")])

        _ = context.expr.build_expression(seq_literal)
        _ = context.expr.build_expression(seq_literal)

        p = gp.Pattern()
        for _ in range(2):
            seq = p.Seq()
            _ = p.Lit("hello").COMPOSITION("0").to(seq)
            _ = p.Expr("{{ 1 + 1 }}").DEF.IV().COMPOSITION("1").to(seq)
        gp.assert_graph(context.graph, p)

    def should_not_rebuild_expression_with_eager_dependencies(context: BuildContext):
        _ = context.vars.define_eager_variable(
            ast.Identifier("test"), Env.SET_FACTS_REGISTERED
        )
        e = expr("Value is {{ test }}")

        _ = context.expr.build_expression(e)
        _ = context.expr.build_expression(e)

        p = gp.Pattern()
        test = p.Var(
            "test",
            version=0,
            value_version=0,
            scope_level=Env.SET_FACTS_REGISTERED.value,
        )
        for _ in range(2):
            _ = test.INPUT.Expr("Value is {{ test }}").DEF.IV()
        gp.assert_graph(context.graph, p)

    def should_rebuild_expression_when_variable_changed(context: BuildContext):
        context.vars.define_lazy_variable(
            ast.Identifier("a"), Env.PB_GROUP_VARS, ast.StrLiteral("hello")
        )
        _ = context.expr.build_expression(expr("{{ a }} world"))
        with context.vars.enter_scope(Env.TASK_VARS):
            context.vars.define_lazy_variable(
                ast.Identifier("a"), Env.TASK_VARS, ast.StrLiteral("hi")
            )
            _ = context.expr.build_expression(expr("{{ a }} world"))

        p = gp.Pattern()
        _ = (
            p.Lit("hello")
            .DEF.Var(
                "a", version=0, value_version=0, scope_level=Env.PB_GROUP_VARS.value
            )
            .INPUT.Expr("{{ a }} world")
            .DEF.IV()
        )
        _ = (
            p.Lit("hi")
            .DEF.Var(
                "a",
                version=1,
                value_version=0,
                scope_level=Env.TASK_VARS.value,
                prior_version=0,
            )
            .INPUT.Expr("{{ a }} world")
            .DEF.IV()
        )
        gp.assert_graph(context.graph, p)

    def should_evaluate_var_into_template_scope(context: BuildContext):
        context.vars.define_lazy_variable(
            ast.Identifier("a"), Env.PB_GROUP_VARS, expr("{{ b }}")
        )
        with context.vars.enter_scope(Env.TASK_VARS):
            context.vars.define_lazy_variable(
                ast.Identifier("b"), Env.TASK_VARS, ast.StrLiteral("1")
            )
            _ = context.expr.build_expression(expr("{{ a }}"))
        context.vars.define_lazy_variable(
            ast.Identifier("b"), Env.PB_GROUP_VARS, ast.StrLiteral("2")
        )
        _ = context.expr.build_expression(expr("{{ a }}"))

        p = gp.Pattern()
        # Inside the task scope, a's template reads the task-level b.
        _ = (
            p.Lit("1")
            .DEF.Var("b", version=0, value_version=0, scope_level=Env.TASK_VARS.value)
            .INPUT.Expr("{{ b }}")
            .DEF.IV()
            .DEF.Var(
                "a", version=0, value_version=0, scope_level=Env.PB_GROUP_VARS.value
            )
            .INPUT.Expr("{{ a }}")
            .DEF.IV()
        )
        # Outside it, a is re-evaluated against the redefined play-level b.
        _ = (
            p.Lit("2")
            .DEF.Var(
                "b", version=1, value_version=0, scope_level=Env.PB_GROUP_VARS.value
            )
            .INPUT.Expr("{{ b }}")
            .DEF.IV()
            .DEF.Var(
                "a", version=0, value_version=1, scope_level=Env.PB_GROUP_VARS.value
            )
            .INPUT.Expr("{{ a }}")
            .DEF.IV()
        )
        gp.assert_graph(context.graph, p)
