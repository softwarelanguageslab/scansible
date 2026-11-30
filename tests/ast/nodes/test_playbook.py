# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

import pytest
from pydantic import ValidationError

from scansible.ast import (
    Block,
    ExtractionContext,
    Handler,
    HandlerBlock,
    Play,
    Playbook,
    Task,
)
from scansible.ast.nodes.expression import Condition
from scansible.ast.nodes.playbook import ImportPlaybook, PlayRoleRequirement

if TYPE_CHECKING:
    from .._utils import ExtractNode, LoadFile

#: A play without the required `hosts` directive.
MALFORMED_PLAYBOOK = """
    ---
    - name: config servers
      tasks: []
"""


def describe_extracting_plays():
    def extracts_simple_play(extract_node: ExtractNode):
        source = """
            name: test play
            hosts: servers
            tasks:
              - import_tasks: test
        """

        result = extract_node(Play, source)

        assert result.hosts == ("servers",)
        assert result.name == "test play"
        assert len(result.tasks) == 1
        assert isinstance(result.tasks[0], Task)

    def extracts_play_with_block(extract_node: ExtractNode):
        source = """
            name: test play
            hosts: servers
            tasks:
              - block:
                - import_tasks: test
        """

        result = extract_node(Play, source)

        assert result.hosts == ("servers",)
        assert result.name == "test play"
        assert len(result.tasks) == 1
        assert isinstance(result.tasks[0], Block)

    def extracts_play_with_vars(extract_node: ExtractNode):
        source = """
            name: test play
            hosts: servers
            tasks:
              - import_tasks: test
            vars:
              testvar: 123
        """

        result = extract_node(Play, source)

        assert result.hosts == ("servers",)
        assert result.name == "test play"
        assert len(result.tasks) == 1
        assert isinstance(result.tasks[0], Task)
        assert result.vars == {"testvar": 123}

    @pytest.mark.parametrize(
        ("entry", "expected_role"),
        [
            pytest.param("testrole", "testrole", id="string"),
            pytest.param("123", "123", id="int"),
            pytest.param("{role: testrole}", "testrole", id="role_key"),
            pytest.param("{name: testrole}", "testrole", id="name_key"),
        ],
    )
    def extracts_role_name(extract_node: ExtractNode, entry: str, expected_role: str):
        result = extract_node(Play, f"hosts: servers\nroles:\n  - {entry}\n")

        [role] = result.roles
        assert isinstance(role, PlayRoleRequirement)
        assert role.role == expected_role

    def extracts_play_with_role_vars(extract_node: ExtractNode):
        source = """
            name: test play
            hosts: servers
            roles:
              - role: testrole
                vars:
                  testvar: 123
            tasks:
              - import_tasks: test
        """

        result = extract_node(Play, source)

        assert len(result.roles) == 1
        assert result.roles[0].role == "testrole"
        assert result.roles[0].vars == {"testvar": 123}

    @pytest.mark.parametrize(
        "source",
        [
            """
            name: test play
            hosts: servers
            vars_prompt:
              - name: my_var
                prompt: Enter a value
                default: hello
            """,
            """
            name: test play
            hosts: servers
            vars_prompt:
                name: my_var
                prompt: Enter a value
                default: hello
            """,
        ],
        ids=["list", "single"],
    )
    def extracts_play_with_vars_prompt(extract_node: ExtractNode, source: str):
        result = extract_node(Play, source)

        [prompt] = result.vars_prompt
        assert prompt.name == "my_var"
        assert prompt.prompt == "Enter a value"
        assert prompt.default == "hello"

    @pytest.mark.parametrize(
        ("vars_files", "expected"),
        [
            pytest.param("a.yml", (("a.yml",),), id="bare string"),
            pytest.param("[a.yml, b.yml]", (("a.yml",), ("b.yml",)), id="flat list"),
            pytest.param("[[a.yml, b.yml]]", (("a.yml", "b.yml"),), id="nested list"),
        ],
    )
    def normalizes_vars_files(
        extract_node: ExtractNode,
        vars_files: str,
        expected: tuple[tuple[str, ...], ...],
    ):
        result = extract_node(Play, f"hosts: servers\nvars_files: {vars_files}\n")

        assert result.vars_files == expected

    def extracts_play_with_pre_and_post_tasks(extract_node: ExtractNode):
        source = """
            name: test play
            hosts: servers
            pre_tasks:
              - import_tasks: pre
            tasks:
              - import_tasks: test
            post_tasks:
              - import_tasks: post
            handlers:
              - name: restart x
                service:
                    name: test
        """

        result = extract_node(Play, source)

        assert len(result.pre_tasks) == 1
        assert len(result.post_tasks) == 1
        assert len(result.handlers) == 1

    def extracts_play_with_handler_block(extract_node: ExtractNode):
        source = """
            name: test play
            hosts: servers
            handlers:
              - block:
                  - name: restart x
                    service:
                        name: test
                    listen: a topic
        """

        result = extract_node(Play, source)

        assert len(result.handlers) == 1
        b = result.handlers[0]
        assert isinstance(b, HandlerBlock)
        assert len(b.block) == 1
        h = b.block[0]
        assert isinstance(h, Handler)
        assert h.listen == ("a topic",)

    def normalizes_none_task_lists(extract_node: ExtractNode):
        source = """
            name: test play
            hosts: servers
            pre_tasks:
            tasks:
            post_tasks:
            handlers:
            roles:
        """

        result = extract_node(Play, source)

        assert len(result.pre_tasks) == 0
        assert len(result.tasks) == 0
        assert len(result.post_tasks) == 0
        assert len(result.handlers) == 0
        assert len(result.roles) == 0

    def ignores_removed_accelerate_directive(extract_node: ExtractNode):
        result = extract_node(Play, "hosts: servers\naccelerate: yes\n")

        assert result.hosts == ("servers",)

    def normalizes_deprecated_user(extract_node: ExtractNode):
        result = extract_node(Play, "hosts: servers\nuser: testuser\n")

        assert result.remote_user == "testuser"

    def normalizes_single_gather_subset(extract_node: ExtractNode):
        result = extract_node(Play, "hosts: servers\ngather_subset: network\n")

        assert result.gather_subset == ("network",)

    def normalizes_single_serial_value(extract_node: ExtractNode):
        result = extract_node(Play, "hosts: servers\nserial: 1\n")

        assert result.serial == (1,)

    @pytest.mark.parametrize(
        ("source", "match"),
        [
            pytest.param(
                "name: test play", "hosts\n  Field required", id="missing_hosts"
            ),
            pytest.param("hosts: []", "`hosts` cannot be empty", id="empty_hosts"),
            pytest.param(
                "hosts: servers\nuser: testuser\nremote_user: testuser",
                "mutually exclusive",
                id="user_and_remote_user",
            ),
        ],
    )
    def rejects_invalid_plays(extract_node: ExtractNode, source: str, match: str):
        with pytest.raises(ValidationError, match=match):
            _ = extract_node(Play, source)


def describe_extracting_import_playbook():
    def extracts_simple_import(extract_node: ExtractNode):
        result = extract_node(ImportPlaybook, "import_playbook: other.yml")

        assert result.import_playbook == "other.yml"

    def extracts_import_with_directives(extract_node: ExtractNode):
        source = """
            import_playbook: other.yml
            vars:
                x: 123
            when: condition is True
        """

        result = extract_node(ImportPlaybook, source)

        assert result.import_playbook == "other.yml"
        assert result.vars == {"x": 123}
        assert len(result.when) == 1
        assert isinstance(result.when[0], Condition)

    @pytest.mark.parametrize("collection", ["ansible.legacy", "ansible.builtin"])
    def normalizes_fully_qualified_names(extract_node: ExtractNode, collection: str):
        source = f"{collection}.import_playbook: other.yml"

        result = extract_node(ImportPlaybook, source)

        assert result.import_playbook == "other.yml"

    @pytest.mark.parametrize("collection", ["ansible.legacy", "ansible.builtin"])
    def rejects_fqn_conflicting_with_plain_import_playbook(
        extract_node: ExtractNode, collection: str
    ):
        source = f"""
            import_playbook: other.yml
            {collection}.import_playbook: another.yml
        """

        with pytest.raises(ValidationError, match="Conflicting `import_playbook`"):
            _ = extract_node(ImportPlaybook, source)

    def rejects_missing_action(extract_node: ExtractNode):
        source = """
            vars:
                x: 123
            when: condition is True
        """

        with pytest.raises(ValidationError, match="import_playbook\n  Field required"):
            _ = extract_node(ImportPlaybook, source)


def describe_extracting_playbook():
    def extracts_correct_playbook(load_file: LoadFile):
        source = """
            ---
            - hosts: servers
              name: config servers
              tasks:
                - file:
                    path: test.txt
                    state: present
              vars:
                x: 111
        """

        result = load_file(Playbook, source)

        assert result.path == Path("main.yml")
        assert len(result.plays) == 1
        assert isinstance(result.plays[0], Play)

    def extracts_playbooks_with_multiple_plays(load_file: LoadFile):
        source = """
            ---
            - hosts: servers
              name: config servers
              tasks:
                - file:
                    path: test.txt
                    state: present
              vars:
                x: 111
            - hosts: databases
              name: config databases
              tasks: []
        """

        result = load_file(Playbook, source)

        assert result.path == Path("main.yml")
        assert len(result.plays) == 2
        assert isinstance(result.plays[0], Play)
        assert isinstance(result.plays[1], Play)

    def extracts_playbooks_with_import(load_file: LoadFile):
        source = """
            ---
            - hosts: servers
              name: config servers
              tasks:
                - file:
                    path: test.txt
                    state: present
            - import_playbook: other.yml
        """

        result = load_file(Playbook, source)

        assert result.path == Path("main.yml")
        assert len(result.plays) == 2
        assert isinstance(result.plays[0], Play)
        assert isinstance(result.plays[1], ImportPlaybook)

    def rejects_malformed_plays_in_strict_mode(load_file: LoadFile):
        with pytest.raises(ValidationError, match="hosts"):
            _ = load_file(Playbook, MALFORMED_PLAYBOOK)

    def ignores_malformed_plays_in_lenient_mode(load_file: LoadFile):
        ctx = ExtractionContext(lenient=True)

        result = load_file(Playbook, MALFORMED_PLAYBOOK, ctx=ctx)

        assert len(result.plays) == 0
        assert len(ctx.broken_tasks) == 1
