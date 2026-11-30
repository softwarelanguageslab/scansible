from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scansible.console import configure_logging
from tests._utils import write_project
from tests.graph_matchers import create_graph

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scansible.pdg import Graph
    from tests._utils import MakeProject, ProjectSpec

configure_logging("DEBUG")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--slow", action="store_true", default=False, help="run slow tests"
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: Sequence[pytest.Item]
) -> None:
    if config.getoption("--slow"):
        # --slow given in cli: do not skip slow tests
        return
    skip_slow = pytest.mark.skip(reason="need --slow option to run")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)


@pytest.fixture
def g() -> Graph:
    g = create_graph({}, [])
    assert g.num_nodes == 0
    return g


@pytest.fixture
def make_project(tmp_path: Path) -> MakeProject:
    def make(spec: ProjectSpec, *, default_path: str = "main.yml") -> Path:
        return write_project(tmp_path, spec, default_path=default_path)

    return make
