# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

import pytest
from pydantic import ValidationError

from scansible.ast import ExtractionContext, MetaFile
from scansible.ast.nodes.expression import BoolLiteral, Condition

if TYPE_CHECKING:
    from .._utils import LoadFile


def dependency_source(entry: str) -> str:
    """Metadata source with a single dependency entry, written on one line."""
    return f"dependencies:\n  - {entry}\n"


MALFORMED_PLATFORMS = pytest.mark.parametrize(
    "source",
    [
        """
        galaxy_info:
            platforms: yes
        """,
        """
        galaxy_info:
            platforms:
            - [hello]
        """,
        """
        galaxy_info:
            platforms:
                - CentOS6
        """,
    ],
    ids=["scalar_platforms", "list_entry", "string_entry"],
)

MALFORMED_DEPENDENCIES = pytest.mark.parametrize(
    "entry",
    [
        "[a, b]",
        "{when: x is True}",
        "{name: [not, a, string]}",
        "{test: nope}",
        "a,b,c,d",
    ],
    ids=["list", "missing_role", "non_string_name", "unknown_key", "too_many_parts"],
)


def describe_extracting_metadata_file():
    @pytest.mark.parametrize(
        "source",
        ["", "- hello\n- world", "hello world"],
        ids=["empty", "list", "string"],
    )
    def rejects_invalid_files(load_file: LoadFile, source: str):
        with pytest.raises(
            ValidationError, match="valid dictionary or instance of MetaBlock"
        ):
            _ = load_file(MetaFile, source)

    def describe_platforms():
        def extracts_standard_platforms_without_dependencies(load_file: LoadFile):
            source = """
                dependencies: []

                galaxy_info:
                    role_name: test
                    author: test
                    platforms:
                        - name: Debian
                          versions:
                            - any
                        - name: Fedora
                          versions:
                            - 7
                            - 8
                """

            result = load_file(MetaFile, source)

            assert result.path == Path("main.yml")
            assert len(result.metablock.platforms) == 3
            assert result.metablock.platforms[0].name == "Debian"
            assert result.metablock.platforms[0].version == "any"
            assert result.metablock.platforms[1].name == "Fedora"
            assert result.metablock.platforms[1].version == "7"
            assert result.metablock.platforms[2].name == "Fedora"
            assert result.metablock.platforms[2].version == "8"
            assert not result.metablock.platforms[0].location.is_synthetic
            assert result.metablock.platforms[0].location.start.line == 8
            assert not result.metablock.dependencies

        @pytest.mark.parametrize(
            "source",
            [
                """
                galaxy_info:
                  name: test
                  author: test
                dependencies: []
                """,
                "dependencies: []",
            ],
            ids=["missing_platforms", "missing_galaxy_info"],
        )
        def normalizes_missing_platforms(load_file: LoadFile, source: str):
            result = load_file(MetaFile, source)

            assert not result.metablock.platforms

        def rejects_invalid_galaxy_info(load_file: LoadFile):
            source = """
                galaxy_info:
                    - test
                    - test2
            """

            with pytest.raises(
                ValidationError, match="Expected `galaxy_info` to be a dict"
            ):
                _ = load_file(MetaFile, source)

        @MALFORMED_PLATFORMS
        def rejects_malformed_platforms_in_strict_mode(
            load_file: LoadFile, source: str
        ):
            with pytest.raises(ValidationError):
                _ = load_file(MetaFile, source)

        @MALFORMED_PLATFORMS
        def ignores_malformed_platforms_in_lenient_mode(
            load_file: LoadFile, source: str
        ):
            ctx = ExtractionContext(lenient=True)

            result = load_file(MetaFile, source, ctx=ctx)

            assert result.metablock.platforms == ()
            assert len(ctx.broken_tasks) == 1

    def describe_dependencies():
        @pytest.mark.parametrize(
            ("entry", "expected_role"),
            [
                pytest.param("testrole", "testrole", id="string"),
                pytest.param("123", "123", id="int"),
                pytest.param("{role: testrole}", "testrole", id="role_key"),
                pytest.param("src,v1.0", "src", id="src,version"),
                pytest.param("src,v1.0,custom", "custom", id="src,version,name"),
                pytest.param(
                    "{src: 'https://github.com/bennojoy/nginx', version: main}",
                    "nginx",
                    id="new_style",
                ),
                pytest.param(
                    "git+https://github.com/bennojoy/nginx,main,testrole",
                    "testrole",
                    id="new_style_string",
                ),
            ],
        )
        def extracts_role_name(load_file: LoadFile, entry: str, expected_role: str):
            result = load_file(MetaFile, dependency_source(entry))

            [dep] = result.metablock.dependencies
            assert dep.role == expected_role

        def extracts_simple_dict_dependencies_with_name_key(load_file: LoadFile):
            source = """
                dependencies:
                    - name: testrole
            """

            result = load_file(MetaFile, source)

            assert len(result.metablock.dependencies) == 1
            assert result.metablock.dependencies[0].name == "testrole"
            assert result.metablock.dependencies[0].role == "testrole"

        def extracts_dependencies_with_condition(load_file: LoadFile):
            source = """
                dependencies:
                    - role: testrole
                      when: "ansible_os_family == 'Debian'"
            """

            result = load_file(MetaFile, source)

            assert len(result.metablock.dependencies) == 1
            assert result.metablock.dependencies[0].role == "testrole"
            assert len(result.metablock.dependencies[0].when) == 1
            c = result.metablock.dependencies[0].when[0]
            assert isinstance(c, Condition)
            assert c.raw == "ansible_os_family == 'Debian'"

        def extracts_dependencies_with_multiple_conditions(load_file: LoadFile):
            source = """
                dependencies:
                    - role: testrole
                      when:
                        - "ansible_os_family == 'Debian'"
                        - "1 + 1 == 2"
            """

            result = load_file(MetaFile, source)

            assert len(result.metablock.dependencies) == 1
            assert result.metablock.dependencies[0].role == "testrole"
            assert len(result.metablock.dependencies[0].when) == 2
            c0, c1 = result.metablock.dependencies[0].when
            assert isinstance(c0, Condition)
            assert c0.raw == "ansible_os_family == 'Debian'"
            assert isinstance(c1, Condition)
            assert c1.raw == "1 + 1 == 2"

        def normalizes_missing_dependencies_property(load_file: LoadFile):
            source = """
                galaxy_info:
                  name: test
                  author: test
                  platforms: []
            """

            result = load_file(MetaFile, source)

            assert not result.metablock.dependencies

        def rejects_non_sequence_dependencies(load_file: LoadFile):
            source = """
                dependencies:
                    test: x
            """

            with pytest.raises(ValidationError, match="Expected a sequence"):
                _ = load_file(MetaFile, source)

        @MALFORMED_DEPENDENCIES
        def rejects_malformed_dependencies_in_strict_mode(
            load_file: LoadFile, entry: str
        ):
            with pytest.raises(ValidationError):
                _ = load_file(MetaFile, dependency_source(entry))

        @MALFORMED_DEPENDENCIES
        def ignores_malformed_dependencies_in_lenient_mode(
            load_file: LoadFile, entry: str
        ):
            ctx = ExtractionContext(lenient=True)

            result = load_file(MetaFile, dependency_source(entry), ctx=ctx)

            assert result.metablock.dependencies == ()
            assert len(ctx.broken_tasks) == 1

        def considers_extra_non_directive_dependency_properties_to_be_parameters(
            load_file: LoadFile,
        ):
            source = """
                dependencies:
                    - role: test
                      become: yes
                      param_x: 123
            """

            result = load_file(MetaFile, source)

            assert len(result.metablock.dependencies) == 1
            assert result.metablock.dependencies[0].role == "test"
            assert result.metablock.dependencies[0].become == BoolLiteral(True)  # noqa: FBT003
            assert result.metablock.dependencies[0].params == {"param_x": 123}

        def handles_location_argument(load_file: LoadFile):
            """`location` as an argument may conflict with our model's attributes."""
            source = """
                dependencies:
                    - role: test
                      become: yes
                      param_x: 123
                      location: "start"
            """

            result = load_file(MetaFile, source)

            assert len(result.metablock.dependencies) == 1
            assert result.metablock.dependencies[0].role == "test"
            assert result.metablock.dependencies[0].become == BoolLiteral(True)  # noqa: FBT003
            assert result.metablock.dependencies[0].params == {
                "param_x": 123,
                "location": "start",
            }
