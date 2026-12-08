from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.utils.collections import (
    FrozenDict,
    ensure_sequence,
    first,
    first_where,
    join_sequences,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence


def describe_first():
    @pytest.mark.parametrize(
        ("items", "expected"),
        [
            pytest.param([], None, id="empty"),
            pytest.param([1, 2, 3], 1, id="list"),
            pytest.param((x for x in range(3)), 0, id="generator"),
        ],
    )
    def should_return_first_element(items: Iterable[int], expected: int | None):
        assert first(items) == expected


def describe_first_where():
    @pytest.mark.parametrize(
        ("items", "threshold", "expected"),
        [
            pytest.param([1, 2, 3], 5, None, id="no match"),
            pytest.param([1, 2, 3], 1, 2, id="later match"),
            pytest.param([], 0, None, id="empty"),
            pytest.param([1, 2, 3], 0, 1, id="first item matches"),
        ],
    )
    def should_return_first_item_above_threshold(
        items: list[int], threshold: int, expected: int | None
    ):
        assert first_where(items, lambda x: x > threshold) == expected


def describe_frozen_dict():
    def should_allow_reads():
        assert FrozenDict({"a": 1})["a"] == 1

    def should_reject_writes():
        d = FrozenDict({"a": 1})
        with pytest.raises(RuntimeError):
            d["a"] = 2
        assert d["a"] == 1

    def should_hash_equal_contents_equally():
        assert hash(FrozenDict({"a": 1, "b": 2})) == hash(FrozenDict({"b": 2, "a": 1}))

    def should_hash_different_contents_differently():
        assert hash(FrozenDict({"a": 1})) != hash(FrozenDict({"a": 2}))

    def should_be_usable_as_set_member():
        assert len({FrozenDict({"a": 1}), FrozenDict({"a": 1})}) == 1


def describe_join_sequences():
    @pytest.mark.parametrize(
        ("lhs", "rhs", "expected"),
        [
            pytest.param([1, 2], [3, 4], (1, 2, 3, 4), id="both non-empty"),
            pytest.param([], [], (), id="both empty"),
            pytest.param([], [1], (1,), id="empty lhs"),
            pytest.param([1], [], (1,), id="empty rhs"),
            pytest.param([1, 2], [2, 1], (1, 2, 2, 1), id="duplicates"),
        ],
    )
    def should_concatenate(lhs: list[int], rhs: list[int], expected: tuple[int, ...]):
        assert join_sequences(lhs, rhs) == expected


def describe_ensure_sequence():
    @pytest.mark.parametrize(
        ("obj", "expected"),
        [
            pytest.param(None, [], id="none"),
            pytest.param("abc", "abc", id="string"),
            pytest.param(5, [5], id="scalar"),
        ],
    )
    def should_convert_to_sequence(obj: object, expected: Sequence[object]):
        assert ensure_sequence(obj) == expected

    def should_return_sequences_unchanged():
        seq = [1, 2]
        assert ensure_sequence(seq) is seq
