# pyright: reportUnusedFunction = false

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from jinja2 import nodes as j2_nodes
from pydantic import TypeAdapter, ValidationError

from scansible.ast import ExtractionContext, Task
from scansible.ast.nodes.expression import (
    BoolLiteral,
    Condition,
    DateLiteral,
    DatetimeLiteral,
    Expression,
    FloatLiteral,
    Identifier,
    IntLiteral,
    LenientSeqLiteral,
    MapLiteral,
    PercentLiteral,
    SeqLiteral,
    StrLiteral,
)
from scansible.utils import LineColumn, Location

from .._utils import parse_yaml_dict


def describe_expression():
    def describe_valid():
        def parses_a_simple_expression():
            result = Expression.model_validate("{{ myvar }}")

            assert result.raw == "{{ myvar }}"
            [output] = result.template.body
            assert isinstance(output, j2_nodes.Output)

        def parses_an_expression_with_a_filter():
            result = Expression.model_validate("{{ myvar | default('x') }}")

            assert result.raw == "{{ myvar | default('x') }}"
            [output] = result.template.body
            assert isinstance(output, j2_nodes.Output)
            [node] = output.nodes
            assert isinstance(node, j2_nodes.Filter)

        def accepts_a_comment_only_expression():
            # A pure comment produces no output nodes at all, so it's correctly
            # not mistaken for non-templated literal text.
            result = Expression.model_validate("{# just a comment #}")

            assert result.raw == "{# just a comment #}"
            assert result.template.body == []

        def accepts_a_comment_followed_by_literal_text():
            # After stripping the comment, the remaining literal text ("Literal")
            # does not match `raw` verbatim, so this is also correctly not
            # mistaken for non-templated literal text.
            result = Expression.model_validate("{# comment #}Literal")

            assert result.raw == "{# comment #}Literal"
            [output] = result.template.body
            assert isinstance(output, j2_nodes.Output)
            [node] = output.nodes
            assert isinstance(node, j2_nodes.TemplateData)
            assert node.data == "Literal"

        def derives_location_from_a_yaml_node():
            value = parse_yaml_dict("x: '{{ myvar }}'")["x"]

            result = Expression.model_validate(value)

            assert not result.location.is_synthetic
            assert result.location == Location(
                path="test.yaml", start=LineColumn(1, 4), end=LineColumn(1, 17)
            )

        def uses_a_synthetic_location_for_plain_strings():
            result = Expression.model_validate("{{ myvar }}")

            assert result.location.is_synthetic

    def describe_invalid():
        def rejects_non_string_input():
            with pytest.raises(ValueError, match="expressions must be strings"):
                _ = Expression.model_validate(123)

        def rejects_unsafe_strings():
            unsafe = parse_yaml_dict("x: !unsafe '{{ myvar }}'")["x"]

            with pytest.raises(ValueError, match="refusing to treat an unsafe string"):
                _ = Expression.model_validate(unsafe)

        def rejects_strings_without_jinja_delimiters():
            with pytest.raises(ValueError, match="must contain Jinja2 delimiters"):
                _ = Expression.model_validate("This is not an expression")

        def rejects_malformed_syntax():
            with pytest.raises(ValueError, match="Template Syntax Error"):
                _ = Expression.model_validate("{{ x +")


def describe_condition():
    def describe_valid():
        def parses_a_bare_comparison():
            result = Condition.model_validate("x == 1")

            assert result.raw == "x == 1"
            assert isinstance(result, Expression)

        def parses_a_bare_test():
            result = Condition.model_validate("x is defined")

            assert result.raw == "x is defined"

        def accepts_conditions_only_parsable_when_wrapped():
            # A bare `{%` is a syntax error on its own, but is fine inside a string literal once wrapped.
            result = Condition.model_validate("x == '{%'")

            assert result.raw == "x == '{%'"

        def wraps_the_condition_when_parsing():
            # The parsed template is the wrapped `{% if %}` tag's test expression,
            # not a plain "raw string as literal text" template.
            result = Condition.model_validate("x == 1")

            assert isinstance(result.template.body[0], j2_nodes.Compare)

    def describe_invalid():
        def rejects_non_string_input():
            with pytest.raises(ValueError, match="expressions must be strings"):
                _ = Condition.model_validate(123)

        def rejects_unsafe_strings():
            unsafe = parse_yaml_dict("x: !unsafe 'x == 1'")["x"]

            with pytest.raises(ValueError, match="refusing to treat an unsafe string"):
                _ = Condition.model_validate(unsafe)

        def rejects_brace_wrapped_conditions():
            with pytest.raises(ValueError, match="must not contain any Jinja2 brace"):
                _ = Condition.model_validate("{{ x == 1 }}")

        def rejects_malformed_syntax():
            with pytest.raises(ValueError, match="Template Syntax Error"):
                _ = Condition.model_validate("x ==")


def describe_identifier():
    @pytest.mark.parametrize("value", ["myvar", "_private", "camelCase"])
    def accepts_valid_identifiers(value: str):
        result = TypeAdapter(Identifier).validate_python(value)

        assert result == value

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param("un¡code™", id="non-ascii"),
            pytest.param("foo-bar", id="not-an-identifier"),
            pytest.param("class", id="reserved-keyword"),
        ],
    )
    def rejects_invalid_identifiers(value: str):
        with pytest.raises(ValidationError):
            _ = TypeAdapter(Identifier).validate_python(value)


def describe_literals():
    def describe_str_literal():
        def coerces_plain_strings():
            result = TypeAdapter(StrLiteral).validate_python("hello")

            assert result == "hello"
            assert not result.is_vaulted

        def decodes_bytes():
            result = TypeAdapter(StrLiteral).validate_python(b"hello")

            assert result == "hello"

        def stringifies_non_strings():
            result = TypeAdapter(StrLiteral).validate_python(123)

            assert result == "123"

        def marks_vault_values_as_vaulted():
            vault_value = parse_yaml_dict("x: !vault secret")["x"]

            result = TypeAdapter(StrLiteral).validate_python(vault_value)

            assert result == "secret"
            assert result.is_vaulted

    def describe_int_literal():
        def accepts_ints():
            assert TypeAdapter(IntLiteral).validate_python(42) == 42

        def coerces_numeric_strings():
            assert TypeAdapter(IntLiteral).validate_python("42") == 42

        def rejects_truncating_floats():
            with pytest.raises(ValueError, match="would be truncated"):
                _ = TypeAdapter(IntLiteral).validate_python("1.5")

        def rejects_non_numeric_strings():
            with pytest.raises(ValidationError):
                _ = TypeAdapter(IntLiteral).validate_python("abc")

    def describe_float_literal():
        def coerces_ints():
            assert TypeAdapter(FloatLiteral).validate_python(3) == 3.0

        def rejects_uncoercible_values():
            with pytest.raises(ValidationError):
                _ = TypeAdapter(FloatLiteral).validate_python(None)

    def describe_percent_literal():
        def strips_the_percent_sign():
            assert TypeAdapter(PercentLiteral).validate_python("50%") == 50.0

        def coerces_plain_numbers():
            assert TypeAdapter(PercentLiteral).validate_python(50) == 50.0

    def describe_percent_literal_invalid():
        @pytest.mark.parametrize("value", ["abc", None, [50]])
        def rejects_non_numeric_values(value: object):
            with pytest.raises(ValidationError):
                _ = TypeAdapter(PercentLiteral).validate_python(value)

    def describe_bool_literal():
        @pytest.mark.parametrize(
            ("value", "expected"),
            [
                pytest.param("yes", True, id="yes"),
                pytest.param("on", True, id="on"),
                pytest.param("1", True, id="1"),
                pytest.param(True, True, id="bool-true"),
                pytest.param("no", False, id="no"),
                pytest.param("off", False, id="off"),
                pytest.param("0", False, id="0"),
                pytest.param(False, False, id="bool-false"),
            ],
        )
        def coerces_truthy_and_falsy_values(value: object, expected: bool):
            result = TypeAdapter(BoolLiteral).validate_python(value)

            assert result == expected

        def is_not_a_bool_subclass():
            result = TypeAdapter(BoolLiteral).validate_python(True)  # noqa: FBT003

            assert not isinstance(result, bool)
            assert bool(result) is True
            assert str(result) == "True"
            assert hash(result) == hash(True)  # noqa: FBT003

        def rejects_uncoercible_values():
            with pytest.raises(ValidationError):
                _ = TypeAdapter(BoolLiteral).validate_python("maybe")

    def describe_date_literal():
        def accepts_dates():
            value = date(2026, 1, 1)

            assert TypeAdapter(DateLiteral).validate_python(value) == value

        def rejects_non_dates():
            with pytest.raises(ValidationError):
                _ = TypeAdapter(DateLiteral).validate_python("2026-01-01")

    def describe_datetime_literal():
        def accepts_datetimes():
            value = datetime(2026, 1, 1, 1, 2, 3, tzinfo=UTC)

            assert TypeAdapter(DatetimeLiteral).validate_python(value) == value

        def rejects_non_datetimes():
            with pytest.raises(ValidationError):
                _ = TypeAdapter(DatetimeLiteral).validate_python("2026-01-01T01:02:03")

    def describe_seq_literal():
        def coerces_none_to_an_empty_tuple():
            assert TypeAdapter(SeqLiteral[int]).validate_python(None) == ()

        def wraps_a_scalar_in_a_one_tuple():
            assert TypeAdapter(SeqLiteral[int]).validate_python(5) == (5,)

        def passes_through_a_real_sequence():
            assert TypeAdapter(SeqLiteral[int]).validate_python([1, 2, 3]) == (1, 2, 3)

    def describe_lenient_seq_literal():
        def coerces_none_to_an_empty_tuple():
            assert TypeAdapter(LenientSeqLiteral[int]).validate_python(None) == ()

        def rejects_a_bare_scalar():
            with pytest.raises(ValidationError):
                _ = TypeAdapter(LenientSeqLiteral[int]).validate_python(5)

        def passes_through_a_real_sequence():
            result = TypeAdapter(LenientSeqLiteral[int]).validate_python([1, 2, 3])

            assert result == (1, 2, 3)

        def raises_on_invalid_items_when_strict():
            ctx = ExtractionContext(lenient=False)

            with pytest.raises(ValidationError):
                _ = TypeAdapter(LenientSeqLiteral[int]).validate_python(
                    [1, "nope", 3],
                    context=ctx,  # pyright: ignore[reportArgumentType]
                )

        def drops_invalid_items_when_lenient():
            ctx = ExtractionContext(lenient=True)

            result = TypeAdapter(LenientSeqLiteral[int]).validate_python(
                [1, "nope", 3],
                context=ctx,  # pyright: ignore[reportArgumentType]
            )

            assert result == (1, 3)
            assert len(ctx.broken_tasks) == 1
            assert ctx.broken_tasks[0].raw == "nope"

        def validates_real_ast_node_items():
            yaml = """
                name: hello world
                file:
                    path: test.txt
            """
            valid_task = parse_yaml_dict(yaml)

            result = TypeAdapter(LenientSeqLiteral[Task]).validate_python([valid_task])

            assert len(result) == 1
            assert isinstance(result[0], Task)
            assert result[0].action == "file"

        def drops_invalid_ast_node_items_when_lenient():
            yaml = """
                name: hello world
                file:
                    path: test.txt
            """
            valid_task = parse_yaml_dict(yaml)
            ctx = ExtractionContext(lenient=True)

            result = TypeAdapter(LenientSeqLiteral[Task]).validate_python(
                [valid_task, "not a task"],
                context=ctx,  # pyright: ignore[reportArgumentType]
            )

            assert len(result) == 1
            assert isinstance(result[0], Task)
            assert len(ctx.broken_tasks) == 1
            assert ctx.broken_tasks[0].raw == "not a task"

    def describe_map_literal():
        def coerces_none_to_an_empty_dict():
            assert TypeAdapter(MapLiteral[str, int]).validate_python(None) == {}

        def rejects_non_mappings():
            with pytest.raises(ValidationError):
                _ = TypeAdapter(MapLiteral[str, int]).validate_python([1, 2])

        def passes_through_a_real_mapping():
            result = TypeAdapter(MapLiteral[str, int]).validate_python({"a": 1})

            assert result == {"a": 1}

    def describe_location_tracking():
        def tracks_locations_for_scalar_literals():
            yaml = """
                a: hello
                b: 123
                c: 4.00
                d: yes
                e: 2026-01-01
                f: 2026-01-02T03:04:05Z
            """
            values = parse_yaml_dict(yaml)

            a = TypeAdapter(StrLiteral).validate_python(values["a"])
            assert a == "hello"
            assert a.__location__ == Location(
                path="test.yaml", start=LineColumn(2, 4), end=LineColumn(2, 9)
            )

            b = TypeAdapter(IntLiteral).validate_python(values["b"])
            assert b == 123
            assert b.__location__ == Location(
                path="test.yaml", start=LineColumn(3, 4), end=LineColumn(3, 7)
            )

            c = TypeAdapter(FloatLiteral).validate_python(values["c"])
            assert c == 4.0
            assert c.__location__ == Location(
                path="test.yaml", start=LineColumn(4, 4), end=LineColumn(4, 8)
            )

            d = TypeAdapter(BoolLiteral).validate_python(values["d"])
            assert d == True  # noqa: E712
            assert d.__location__ == Location(
                path="test.yaml", start=LineColumn(5, 4), end=LineColumn(5, 7)
            )

            e = TypeAdapter(DateLiteral).validate_python(values["e"])
            assert e == date(2026, 1, 1)
            assert e.__location__ == Location(
                path="test.yaml", start=LineColumn(6, 4), end=LineColumn(6, 14)
            )

            f = TypeAdapter(DatetimeLiteral).validate_python(values["f"])
            assert f == datetime(2026, 1, 2, 3, 4, 5, tzinfo=f.tzinfo)
            assert f.__location__ == Location(
                path="test.yaml", start=LineColumn(7, 4), end=LineColumn(7, 24)
            )

        def tracks_locations_for_composite_literals():
            yaml = """
                g:
                    - 123
                    - 456
                h:
                    x: 1
                    y: 2
            """
            values = parse_yaml_dict(yaml)

            g = TypeAdapter(SeqLiteral[IntLiteral]).validate_python(values["g"])
            assert g == (123, 456)
            assert g.__location__ == Location(
                path="test.yaml", start=LineColumn(3, 5), end=LineColumn(5, 1)
            )

            h = TypeAdapter(MapLiteral[StrLiteral, IntLiteral]).validate_python(
                values["h"]
            )
            assert h == {"x": 1, "y": 2}
            assert h.__location__ == Location(
                path="test.yaml", start=LineColumn(6, 5), end=LineColumn(8, 1)
            )

        def has_a_synthetic_location_by_default():
            # Directly constructed (non-validated) nodes must still satisfy `HasLocation`.
            assert Identifier("item").__location__.is_synthetic
            assert StrLiteral("hello").__location__.is_synthetic
            assert IntLiteral(123).__location__.is_synthetic
            assert FloatLiteral(4.0).__location__.is_synthetic
            assert PercentLiteral(4.0).__location__.is_synthetic
            assert BoolLiteral(True).__location__.is_synthetic  # noqa: FBT003
            assert DateLiteral(date(2026, 1, 1)).__location__.is_synthetic
            assert DatetimeLiteral(
                datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
            ).__location__.is_synthetic
            assert SeqLiteral[IntLiteral]((IntLiteral(1),)).__location__.is_synthetic
            assert MapLiteral[StrLiteral, IntLiteral](
                {StrLiteral("a"): IntLiteral(1)}
            ).__location__.is_synthetic
