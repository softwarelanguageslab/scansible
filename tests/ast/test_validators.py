# pyright: reportUnusedFunction = false

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from scansible.ast._validators import AbsolutePath, RelativePath


def describe_relative_path():
    adapter: TypeAdapter[Path] = TypeAdapter(RelativePath)

    def accepts_relative_path():
        assert adapter.validate_python(Path("tasks/main.yml")) == Path("tasks/main.yml")

    def rejects_absolute_path():
        with pytest.raises(ValidationError, match="Expected relative path"):
            _ = adapter.validate_python(Path("/etc/main.yml"))


def describe_absolute_path():
    adapter: TypeAdapter[Path] = TypeAdapter(AbsolutePath)

    def accepts_absolute_path():
        assert adapter.validate_python(Path("/etc/main.yml")) == Path("/etc/main.yml")

    def rejects_relative_path():
        with pytest.raises(ValidationError, match="Expected absolute path"):
            _ = adapter.validate_python(Path("tasks/main.yml"))
