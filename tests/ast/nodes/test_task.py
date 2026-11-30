# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from scansible.ast import Handler, Task
from scansible.ast.nodes.expression import (
    BoolLiteral,
    Condition,
    Expression,
    StrLiteral,
)
from scansible.utils import LineColumn, Location

if TYPE_CHECKING:
    from .._utils import ExtractNode


def describe_extracting_tasks():
    def extracts_standard_task(extract_node: ExtractNode):
        source = """
            name: Ensure file exists
            file:
                path: test.txt
                state: present
        """

        result = extract_node(Task, source)

        assert result.action == "file"
        assert result.args == {"path": "test.txt", "state": "present"}
        assert result.name == "Ensure file exists"
        assert not result.location.is_synthetic
        assert result.location.start.line == 2
        assert result.location.start.column == 1

    def retains_location(extract_node: ExtractNode):
        source = """
            name: Ensure file exists
            file:
                path: test.txt
        """

        result = extract_node(Task, source)

        assert result.action.__location__ == Location(
            path="test.yaml", start=LineColumn(3, 1), end=LineColumn(3, 5)
        )
        [(arg_name, arg_value)] = result.args.items()
        assert isinstance(arg_name, StrLiteral)
        assert arg_name.__location__ == Location(
            path="test.yaml", start=LineColumn(4, 5), end=LineColumn(4, 9)
        )
        assert isinstance(arg_value, StrLiteral)
        assert arg_value.__location__ == Location(
            path="test.yaml", start=LineColumn(4, 11), end=LineColumn(4, 19)
        )

    def extracts_standard_task_with_action_shorthand(extract_node: ExtractNode):
        source = """
            name: Ensure file exists
            file: path=test.txt state=present
        """

        result = extract_node(Task, source)

        assert result.action == "file"
        assert result.args == {"path": "test.txt", "state": "present"}
        assert result.name == "Ensure file exists"

    def extracts_task_with_vars(extract_node: ExtractNode):
        source = """
            name: Ensure file exists
            file:
                path: '{{ file_path }}'
            vars:
                file_path: test.txt
        """

        result = extract_node(Task, source)

        assert result.action == "file"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "path"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ file_path }}"
        assert result.name == "Ensure file exists"
        assert result.vars == {"file_path": "test.txt"}

    def extracts_task_with_loop(extract_node: ExtractNode):
        source = """
            name: test
            debug: msg={{ item }}
            loop: [hello, world]
        """

        result = extract_node(Task, source)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ item }}"
        assert result.name == "test"
        assert result.loop == ("hello", "world")

    def extracts_task_with_expr_loop(extract_node: ExtractNode):
        source = """
            name: test
            debug: msg={{ item }}
            loop: '{{ somelist }}'
        """

        result = extract_node(Task, source)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ item }}"
        assert result.name == "test"
        assert isinstance(result.loop, Expression)
        assert result.loop.raw == "{{ somelist }}"

    def extracts_task_with_loop_control(extract_node: ExtractNode):
        source = """
            name: test
            debug: msg={{ myvar }}
            loop: [hello, world]
            loop_control:
                loop_var: myvar
        """

        result = extract_node(Task, source)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ myvar }}"
        assert result.name == "test"
        assert result.loop == ("hello", "world")
        assert result.loop_control is not None
        assert result.loop_control.loop_var == "myvar"

    def extracts_task_with_full_loop_control(extract_node: ExtractNode):
        source = """
            name: test
            debug: msg={{ myvar }}
            loop: [hello, world]
            loop_control:
                loop_var: myvar
                index_var: myidx
                label: "{{ myvar }}"
                pause: 2
                extended: yes
                extended_allitems: no
                break_when: "myvar == 'world'"
        """

        result = extract_node(Task, source)

        assert result.loop_control is not None
        assert result.loop_control.loop_var == "myvar"
        assert result.loop_control.index_var == "myidx"
        assert result.loop_control.label == "{{ myvar }}"
        assert result.loop_control.pause == 2
        assert result.loop_control.extended == BoolLiteral(True)  # noqa: FBT003
        assert result.loop_control.extended_allitems == BoolLiteral(False)  # noqa: FBT003
        assert len(result.loop_control.break_when) == 1
        c = result.loop_control.break_when[0]
        assert isinstance(c, Condition)
        assert c.raw == "myvar == 'world'"

    def extracts_task_with_literal_boolean_when(extract_node: ExtractNode):
        source = """
            name: test
            debug: msg={{ myvar }}
            when: yes
        """

        result = extract_node(Task, source)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ myvar }}"
        assert result.name == "test"
        assert result.when == (True,)

    def does_not_eagerly_evaluate_imports(extract_node: ExtractNode):
        source = """
            import_tasks: tasks.yml
        """

        result = extract_node(Task, source)

        assert result.action == "import_tasks"
        assert result.args == {"_raw_params": "tasks.yml"}

    def does_not_eagerly_resolve_actions(extract_node: ExtractNode):
        source = """
            name: test
            action_that_doesnt_exist:
                msg: hello
        """

        result = extract_node(Task, source)

        assert result.action == "action_that_doesnt_exist"
        assert result.args == {"msg": "hello"}
        assert result.name == "test"

    def extracts_include_role_task(extract_node: ExtractNode):
        source = """
            include_role:
                name: testrole
                public: true
        """

        result = extract_node(Task, source)

        assert result.action == "include_role"
        assert result.args == {"name": "testrole", "public": True}

    @pytest.mark.parametrize(
        ("source", "match"),
        [
            pytest.param("name: test", "No action found", id="no_action"),
            pytest.param(
                """
                file:
                    path: test.txt
                apt:
                    name: test.txt
                """,
                "Conflicting action statements",
                id="multiple_actions",
            ),
            pytest.param(
                "debug: msg=hi\npoll: not_an_int", "Invalid int", id="string_poll"
            ),
            pytest.param(
                "file: {}\nvars: 0", "Cannot coerce value to mapping", id="non_map_vars"
            ),
            pytest.param(
                "file: {}\nloop_control: 0",
                "valid dictionary or instance of LoopControl",
                id="non_map_loop_control",
            ),
            # register is a "static" field: Ansible does not template it, so it
            # must be a plain identifier, not a Jinja2 expression.
            pytest.param(
                "debug: msg=hi\nregister: '{{ expr }}'",
                "Expected a valid identifier",
                id="expression_register",
            ),
        ],
    )
    def rejects_invalid_tasks(extract_node: ExtractNode, source: str, match: str):
        with pytest.raises(ValidationError, match=match):
            _ = extract_node(Task, source)


def describe_extracting_handlers():
    @pytest.mark.parametrize(
        ("listen", "expected"),
        [
            pytest.param("a topic", ("a topic",), id="single"),
            pytest.param(
                "[a topic, another topic]", ("a topic", "another topic"), id="list"
            ),
        ],
    )
    def extracts_handler_with_listen(
        extract_node: ExtractNode, listen: str, expected: tuple[str, ...]
    ):
        source = f"""
            name: Ensure file exists
            file:
                path: '{{{{ file_path }}}}'
            listen: {listen}
        """

        result = extract_node(Handler, source)

        assert result.action == "file"
        assert result.name == "Ensure file exists"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "path"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ file_path }}"
        assert result.listen == expected


def describe_parsing_action():

    # Yes, all of these are legal :exploding_head:
    @pytest.mark.parametrize(
        ("task", "expected_action", "expected_args"),
        [
            pytest.param(
                {"debug": {"msg": "hi"}},
                "debug",
                {"msg": "hi"},
                id="module name with args dict",
            ),
            pytest.param(
                {"debug": {"msg": "hi"}, "name": "", "when": ["x"], "vars": {}},
                "debug",
                {"msg": "hi"},
                id="module name with args dict and additional task directives",
            ),
            pytest.param(
                {"debug": "msg=hi"},
                "debug",
                {"msg": "hi"},
                id="module name with k=v args",
            ),
            pytest.param(
                {"shell": "echo hi"},
                "shell",
                {"_raw_params": "echo hi"},
                id="module name with freeform args",
            ),
            pytest.param(
                {"shell": "echo hi", "args": {"chdir": "/tmp"}},
                "shell",
                {"_raw_params": "echo hi", "chdir": "/tmp"},
                id="module name with freeform and structured args",
            ),
            pytest.param(
                {"ping": None},
                "ping",
                {},
                id="module name without args",
            ),
            pytest.param(
                {"action": "debug msg=hi"},
                "debug",
                {"msg": "hi"},
                id="legacy action form with k=v args",
            ),
            pytest.param(
                {"action": "shell echo hi"},
                "shell",
                {"_raw_params": "echo hi"},
                id="legacy action form with freeform args",
            ),
            pytest.param(
                {"action": "ping"},
                "ping",
                {},
                id="legacy action form without args",
            ),
            pytest.param(
                {"action": "debug", "args": {"msg": "hi"}},
                "debug",
                {"msg": "hi"},
                id="legacy action form with top-level structured args",
            ),
            pytest.param(
                {"action": {"module": "debug", "args": {"msg": "hi"}}},
                "debug",
                {"msg": "hi"},
                id="legacy action form with nested dict",
            ),
            pytest.param(
                {"action": {"module": "debug", "msg": "hi"}},
                "debug",
                {"msg": "hi"},
                id="legacy action form with nested dict and flat args",
            ),
        ],
    )
    def extracts_correct_action(
        task: dict[str, object], expected_action: str, expected_args: dict[str, object]
    ):
        result = Task.model_validate(task)

        assert result.action == expected_action
        assert result.args == expected_args
        assert result.delegate_to is None

    @pytest.mark.parametrize(
        ("task", "expected_action", "expected_args"),
        [
            pytest.param(
                {"local_action": "shell echo hi"},
                "shell",
                {"_raw_params": "echo hi"},
                id="legacy local_action form with freeform args",
            ),
            pytest.param(
                {"local_action": "debug msg=hi"},
                "debug",
                {"msg": "hi"},
                id="legacy local_action form with k=v args",
            ),
        ],
    )
    def extracts_local_action(
        task: dict[str, object], expected_action: str, expected_args: dict[str, object]
    ):
        result = Task.model_validate(task)

        assert result.action == expected_action
        assert result.args == expected_args
        assert result.delegate_to == "localhost"

    @pytest.mark.parametrize(
        "task",
        [
            pytest.param(
                {"debug": {"msg": "hi"}, "file": {"path": "..."}},
                id="mixing multiple module names",
            ),
            pytest.param(
                {"debug": {"msg": "hi"}, "action": "shell echo hi"},
                id="mixing action and module names",
            ),
            pytest.param(
                {"debug": {"msg": "hi"}, "local_action": "shell echo hi"},
                id="mixing local_action and module names",
            ),
            pytest.param(
                {"action": "shell echo hi", "local_action": "shell echo hi"},
                id="mixing local_action and action",
            ),
            pytest.param(
                {"name": "", "when": ["x"], "vars": {}},
                id="no action",
            ),
            pytest.param(
                {"action": ["debug msg=hi", "file path=..."]},
                id="malformed action",
            ),
            pytest.param(
                {"local_action": ["debug msg=hi", "file path=..."]},
                id="malformed local_action",
            ),
        ],
    )
    def rejects_invalid_actions(task: dict[str, object]):
        with pytest.raises(ValidationError):
            _ = Task.model_validate(task)


def describe_malformed_action_strings():
    @pytest.mark.parametrize(
        ("source", "match"),
        [
            pytest.param(
                """action: 'debug msg="unbalanced'""",
                "Malformed action string",
                id="action",
            ),
            pytest.param(
                """debug: 'msg="unbalanced'""",
                "Malformed action args string",
                id="free_form_args",
            ),
        ],
    )
    def rejects_malformed_strings(extract_node: ExtractNode, source: str, match: str):
        with pytest.raises(ValidationError, match=match):
            _ = extract_node(Task, source)


def describe_normalization():
    def normalizes_none_when(extract_node: ExtractNode):
        # devops-cmp/ansible-nodejs/tasks/main.yml @ ce6141fb61f1573b705db7006683af59ea792978
        source = """
            get_url:
                url: ...
                dest: ...
            when:
        """

        result = extract_node(Task, source)

        assert result.when == ()

    def extracts_task_with_always_run(extract_node: ExtractNode):
        # devops-cmp/ansible-nodejs/tasks/main.yml @ ce6141fb61f1573b705db7006683af59ea792978
        source = """
            get_url:
                url: ...
                dest: ...
            always_run: yes
        """

        result = extract_node(Task, source)

        assert result.check_mode == BoolLiteral(False)  # noqa: FBT003

    @pytest.mark.parametrize("method", ["su", "sudo"])
    def transforms_old_become(extract_node: ExtractNode, method: str):
        source = f"""
            file:
            {method}: yes
            {method}_user: me
            {method}_exe: test
            {method}_flags: --flag
            {method}_pass: sekrit
        """

        result = extract_node(Task, source)

        assert result.action == "file"
        assert result.become == BoolLiteral(True)  # noqa: FBT003
        assert result.become_user == "me"
        assert result.become_exe == "test"
        assert result.become_flags == "--flag"
        assert result.vars == {"ansible_become_password": "sekrit"}

    @pytest.mark.parametrize("method", ["su", "sudo"])
    def transforms_old_become_with_multiple_vars(
        extract_node: ExtractNode, method: str
    ):
        source = f"""
            file:
            {method}: yes
            {method}_user: me
            {method}_exe: test
            {method}_flags: --flag
            {method}_pass: sekrit
            vars:
                other: hello
        """

        result = extract_node(Task, source)

        assert result.action == "file"
        assert result.become == BoolLiteral(True)  # noqa: FBT003
        assert result.become_user == "me"
        assert result.become_exe == "test"
        assert result.become_flags == "--flag"
        assert result.vars == {"other": "hello", "ansible_become_password": "sekrit"}

    @pytest.mark.parametrize(
        "combo", [("su", "sudo"), ("sudo", "become"), ("su", "become")]
    )
    def rejects_duplicate_become_method(
        extract_node: ExtractNode, combo: tuple[str, str]
    ):
        source = f"""
            file:
            {combo[0]}: yes
            {combo[1]}: yes
        """

        with pytest.raises(ValueError, match="Invalid mix of directives"):
            _ = extract_node(Task, source)

    def transforms_deprecated_with_keyword(extract_node: ExtractNode):
        source = """
            name: test
            file:
                path: '{{ item }}'
            with_items:
                - hello
                - world
        """

        result = extract_node(Task, source)

        assert result.action == "file"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "path"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ item }}"
        assert result.name == "test"
        assert result.loop == ("hello", "world")
        assert result.loop_with == "items"

    @pytest.mark.parametrize(
        ("source", "expected_action"),
        [
            pytest.param("include: test.yml", "include_tasks", id="plain"),
            pytest.param("include: test.yml\nstatic: yes", "import_tasks", id="static"),
            pytest.param(
                "include: test.yml\nstatic: no", "include_tasks", id="nonstatic"
            ),
        ],
    )
    def transforms_include_task(
        extract_node: ExtractNode, source: str, expected_action: str
    ):
        result = extract_node(Task, source)

        assert result.action == expected_action
        assert result.args == {"_raw_params": "test.yml"}


def describe_validation():
    @pytest.mark.parametrize(
        ("source", "match"),
        [
            pytest.param(
                "import_playbook: site.yml",
                "only allowed as a top-level playbook task",
                id="import_playbook",
            ),
            pytest.param(
                "include_tasks: test.yml\nstatic: yes",
                "include_tasks with static: yes",
                id="static_include_tasks",
            ),
            pytest.param(
                "import_tasks: test.yml\nstatic: no",
                "import_tasks with static: no",
                id="nonstatic_import_tasks",
            ),
            pytest.param(
                "file:\nloop: [hello, world]\nwith_items: [hello, world]",
                "duplicate loop statements",
                id="duplicate_loops",
            ),
            pytest.param(
                "include_tasks: test.yml\nbecome: yes",
                "Unsupported directives",
                id="unsupported_include_tasks_directive",
            ),
        ],
    )
    def rejects_invalid_directive_combinations(
        extract_node: ExtractNode, source: str, match: str
    ):
        with pytest.raises(ValidationError, match=match):
            _ = extract_node(Task, source)


def describe_common_directives():
    def normalizes_single_tag(extract_node: ExtractNode):
        source = """
            file: {}
            tags: web
        """

        result = extract_node(Task, source)

        assert result.tags == ("web",)

    def normalizes_none_tag(extract_node: ExtractNode):
        source = """
            file: {}
            tags:
                - web
                -
        """

        result = extract_node(Task, source)

        assert result.tags == ("web", "None")

    def normalizes_single_collection(extract_node: ExtractNode):
        source = """
            file: {}
            collections: community.general
        """

        result = extract_node(Task, source)

        assert result.collections == ("community.general",)

    def normalizes_single_module_defaults_entry(extract_node: ExtractNode):
        source = """
            file: {}
            module_defaults:
                file:
                    mode: "0644"
        """

        result = extract_node(Task, source)

        assert result.module_defaults == ({"file": {"mode": "0644"}},)

    def normalizes_single_environment_entry(extract_node: ExtractNode):
        source = """
            file: {}
            environment:
                PATH: /custom/bin
        """

        result = extract_node(Task, source)

        assert result.environment == ({"PATH": "/custom/bin"},)

    def allows_environment_value_types(extract_node: ExtractNode):
        # ARTbio/GalaxyKickStart/roles/copy_additional_files/tasks/main.yml
        source = """
            shell: echo $PYTHONPATH $VIRTUAL_ENV
            environment:
                PYTHONPATH: null
                VIRTUAL_ENV: "{{ test }}"
        """

        result = extract_node(Task, source)

        assert len(result.environment) == 1
        env = result.environment[0]
        assert isinstance(env, dict)
        [(python_path_name, python_path), (virtual_env_name, virtual_env)] = env.items()
        assert python_path_name == "PYTHONPATH"
        assert python_path is None
        assert virtual_env_name == "VIRTUAL_ENV"
        assert isinstance(virtual_env, Expression)
        assert virtual_env.raw == "{{ test }}"


def describe_vars():
    @pytest.mark.parametrize("identifier", ["123test", "un¡code™", "def", "for"])
    def rejects_invalid_identifiers(extract_node: ExtractNode, identifier: str):
        source = f"""
            file: {{}}
            vars:
                {identifier}: 123
        """

        with pytest.raises(ValidationError):
            _ = extract_node(Task, source)
