# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from scansible.ast import VariableFile
from scansible.ast.nodes.expression import (
    BoolLiteral,
    DateLiteral,
    DatetimeLiteral,
    FloatLiteral,
    IntLiteral,
    MapLiteral,
    SeqLiteral,
    StrLiteral,
)

if TYPE_CHECKING:
    from .._utils import LoadFile


def describe_extracting_variables():
    def extracts_simple_variables(load_file: LoadFile):
        source = """
            test: hello world
            test2: 123
            test3:
                - hello
                - world
            test4:
                this: is
                a: dict
        """

        result = load_file(VariableFile, source)

        assert result.path == Path("main.yml")
        assert result.variables == {
            "test": "hello world",
            "test2": 123,
            "test3": ("hello", "world"),
            "test4": {"this": "is", "a": "dict"},
        }

    def extracts_vault_variables(load_file: LoadFile):
        # ioannis1/pg_config/defaults/main.yml
        source = """
            postgres_passwd:     !vault |
                $ANSIBLE_VAULT;1.1;AES256
                62396263313762316136336334303463366465303638626438616530343935623766626534366436
        """

        result = load_file(VariableFile, source)

        assert result.path == Path("main.yml")
        (pwd,) = result.variables.values()
        assert isinstance(pwd, StrLiteral)
        assert (
            pwd
            == "$ANSIBLE_VAULT;1.1;AES256\n62396263313762316136336334303463366465303638626438616530343935623766626534366436\n"
        )
        assert pwd.is_vaulted

    def allows_variable_values_to_be_none(load_file: LoadFile):
        source = """
            test:
        """

        result = load_file(VariableFile, source)

        assert result.path == Path("main.yml")
        assert result.variables == {"test": None}

    def allows_variable_files_to_be_empty(load_file: LoadFile):
        result = load_file(VariableFile, "# just a comment")

        assert result.path == Path("main.yml")
        assert result.variables == {}

    def extracts_correct_types(load_file: LoadFile):
        source = """
            a: hello
            b: 123
            c: 4.00
            d: yes
            e: 2026-01-01
            f: 2026-01-02T03:04:05Z
            g:
              - 123
              - abc
            h:
              x: 4.56
              y: true
            i: !unsafe "{{ unsafe }}"
            j: !vault |
                $ANSIBLE_VAULT;1.1;AES256
                62396263313762316136336334303463366465303638626438616530343935623766626534366436
        """

        result = load_file(VariableFile, source)

        a, b, c, d, e, f, g, h, i, j = result.variables.values()
        assert isinstance(a, StrLiteral)
        assert a == "hello"
        assert isinstance(b, IntLiteral)
        assert b == 123
        assert isinstance(c, FloatLiteral)
        assert c == 4.0
        assert isinstance(d, BoolLiteral)
        assert d == True  # noqa: E712
        assert isinstance(e, DateLiteral)
        assert e == date(2026, 1, 1)
        assert isinstance(f, DatetimeLiteral)
        assert f == datetime(2026, 1, 2, 3, 4, 5, tzinfo=f.tzinfo)
        assert isinstance(g, SeqLiteral)
        assert g == (123, "abc")
        assert isinstance(g[0], IntLiteral)
        assert isinstance(g[1], StrLiteral)
        assert isinstance(h, MapLiteral)
        assert h == {"x": 4.56, "y": True}
        assert isinstance(i, StrLiteral)
        assert i == "{{ unsafe }}"
        assert isinstance(j, StrLiteral)
        assert j.is_vaulted

    @pytest.mark.parametrize(
        "source", ["- hello\n- world", "test123"], ids=["list", "string"]
    )
    def rejects_invalid_files(load_file: LoadFile, source: str):
        with pytest.raises(ValidationError, match="Cannot coerce value to mapping"):
            _ = load_file(VariableFile, source)
