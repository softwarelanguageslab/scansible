# pyright: reportUnusedFunction = false

from __future__ import annotations

import pytest
from pydantic import ValidationError

from scansible.ast import ExtractionContext, Handler, Task
from scansible.ast.nodes.expression import (
    BoolLiteral,
    Condition,
    Expression,
    StrLiteral,
)
from scansible.utils import LineColumn, Location

from .._utils import parse_yaml_dict


def describe_extracting_tasks():
    def extracts_standard_task():
        yaml = """
            name: Ensure file exists
            file:
                path: test.txt
                state: present
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "file"
        assert result.args == {"path": "test.txt", "state": "present"}
        assert result.name == "Ensure file exists"
        assert not result.location.is_synthetic
        assert result.location.start.line == 2
        assert result.location.start.column == 1

    def retains_location():
        yaml = """
            name: Ensure file exists
            file:
                path: test.txt
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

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

    def extracts_standard_task_with_action_shorthand():
        yaml = """
            name: Ensure file exists
            file: path=test.txt state=present
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "file"
        assert result.args == {"path": "test.txt", "state": "present"}
        assert result.name == "Ensure file exists"

    def extracts_task_with_vars():
        yaml = """
            name: Ensure file exists
            file:
                path: '{{ file_path }}'
            vars:
                file_path: test.txt
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "file"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "path"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ file_path }}"
        assert result.name == "Ensure file exists"
        assert result.vars == {"file_path": "test.txt"}

    def extracts_task_with_loop():
        yaml = """
            name: test
            debug: msg={{ item }}
            loop: [hello, world]
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ item }}"
        assert result.name == "test"
        assert result.loop == ("hello", "world")

    def extracts_task_with_expr_loop():
        yaml = """
            name: test
            debug: msg={{ item }}
            loop: '{{ somelist }}'
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ item }}"
        assert result.name == "test"
        assert isinstance(result.loop, Expression)
        assert result.loop.raw == "{{ somelist }}"

    def extracts_task_with_loop_control():
        yaml = """
            name: test
            debug: msg={{ myvar }}
            loop: [hello, world]
            loop_control:
                loop_var: myvar
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ myvar }}"
        assert result.name == "test"
        assert result.loop == ("hello", "world")
        assert result.loop_control is not None
        assert result.loop_control.loop_var == "myvar"

    def extracts_task_with_full_loop_control():
        yaml = """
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
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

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

    def rejects_task_with_string_literal_poll():
        yaml = """
            name: test
            debug: msg={{ item }}
            poll: not_an_int
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValidationError):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def extracts_task_with_literal_boolean_when():
        yaml = """
            name: test
            debug: msg={{ myvar }}
            when: yes
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "debug"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "msg"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ myvar }}"
        assert result.name == "test"
        assert result.when == (True,)

    def does_not_eagerly_evaluate_imports():
        yaml = """
            import_tasks: tasks.yml
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "import_tasks"
        assert result.args == {"_raw_params": "tasks.yml"}

    def rejects_expression_for_register():
        # register is a "static" field: Ansible does not template it, so it must
        # be a plain identifier, not a Jinja2 expression.
        yaml = """
            name: test
            debug:
                msg: hello
            register: '{{ expr }}'
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="Expected a valid identifier"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def does_not_eagerly_resolve_actions():
        yaml = """
            name: test
            action_that_doesnt_exist:
                msg: hello
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "action_that_doesnt_exist"
        assert result.args == {"msg": "hello"}
        assert result.name == "test"

    def extracts_include_role_task():
        yaml = """
            include_role:
                name: testrole
                public: true
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "include_role"
        assert result.args == {"name": "testrole", "public": True}

    def rejects_tasks_with_invalid_attribute_values():
        yaml = """
            name: test
            file:
                path: test.txt
            vars: 0
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValidationError):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_tasks_with_invalid_postvalidated_attribute_values():
        yaml = """
            name: test
            file:
                path: test.txt
            loop_control: 0
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValidationError):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_tasks_with_no_action():
        yaml = """
            name: test
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValidationError):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_tasks_with_multiple_actions():
        yaml = """
            name: test
            file:
                path: test.txt
            apt:
                name: test.txt
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValidationError):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)


def describe_extracting_handlers():
    def extracts_handler_with_listen():
        yaml = """
            name: Ensure file exists
            file:
                path: '{{ file_path }}'
            listen: a topic
        """
        ctx = ExtractionContext(lenient=False)

        result = Handler.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result is not None
        assert result.action == "file"
        assert result.name == "Ensure file exists"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "path"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ file_path }}"
        assert result.listen == ("a topic",)

    def extracts_handler_with_list_of_listens():
        yaml = """
            name: Ensure file exists
            file:
                path: '{{ file_path }}'
            listen:
                - a topic
                - another topic
        """
        ctx = ExtractionContext(lenient=False)

        result = Handler.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result is not None
        assert result.action == "file"
        assert result.name == "Ensure file exists"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "path"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ file_path }}"
        assert result.listen == ("a topic", "another topic")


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
    def rejects_malformed_action_string():
        yaml = """
            action: 'debug msg="unbalanced'
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="Malformed action string"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_malformed_free_form_args():
        yaml = """
            debug: 'msg="unbalanced'
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="Malformed action args string"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)


def describe_normalization():
    def normalizes_none_when():
        # devops-cmp/ansible-nodejs/tasks/main.yml @ ce6141fb61f1573b705db7006683af59ea792978
        yaml = """
            get_url:
                url: ...
                dest: ...
            when:
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.when == ()

    def extracts_task_with_always_run():
        # devops-cmp/ansible-nodejs/tasks/main.yml @ ce6141fb61f1573b705db7006683af59ea792978
        yaml = """
            get_url:
                url: ...
                dest: ...
            always_run: yes
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.check_mode == BoolLiteral(False)  # noqa: FBT003

    @pytest.mark.parametrize("method", ["su", "sudo"])
    def transforms_old_become(method: str):
        yaml = f"""
            file:
            {method}: yes
            {method}_user: me
            {method}_exe: test
            {method}_flags: --flag
            {method}_pass: sekrit
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "file"
        assert result.become == BoolLiteral(True)  # noqa: FBT003
        assert result.become_user == "me"
        assert result.become_exe == "test"
        assert result.become_flags == "--flag"
        assert result.vars == {"ansible_become_password": "sekrit"}

    @pytest.mark.parametrize("method", ["su", "sudo"])
    def transforms_old_become_with_multiple_vars(method: str):
        yaml = f"""
            file:
            {method}: yes
            {method}_user: me
            {method}_exe: test
            {method}_flags: --flag
            {method}_pass: sekrit
            vars:
                other: hello
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "file"
        assert result.become == BoolLiteral(True)  # noqa: FBT003
        assert result.become_user == "me"
        assert result.become_exe == "test"
        assert result.become_flags == "--flag"
        assert result.vars == {"other": "hello", "ansible_become_password": "sekrit"}

    @pytest.mark.parametrize(
        "combo", [("su", "sudo"), ("sudo", "become"), ("su", "become")]
    )
    def rejects_duplicate_become_method(combo: tuple[str, str]):
        yaml = f"""
            file:
            {combo[0]}: yes
            {combo[1]}: yes
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="Invalid mix of directives"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def transforms_deprecated_with_keyword():
        yaml = """
            name: test
            file:
                path: '{{ item }}'
            with_items:
                - hello
                - world
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "file"
        [(arg_name, arg)] = result.args.items()
        assert arg_name == "path"
        assert isinstance(arg, Expression)
        assert arg.raw == "{{ item }}"
        assert result.name == "test"
        assert result.loop == ("hello", "world")
        assert result.loop_with == "items"

    def transforms_include_task():
        yaml = """
            include: test.yml
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "include_tasks"
        assert result.args == {"_raw_params": "test.yml"}

    def transforms_include_static_task():
        yaml = """
            include: test.yml
            static: yes
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "import_tasks"
        assert result.args == {"_raw_params": "test.yml"}

    def transforms_include_nonstatic_task():
        yaml = """
            include: test.yml
            static: no
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.action == "include_tasks"
        assert result.args == {"_raw_params": "test.yml"}


def describe_validation():
    def rejects_import_playbook_action():
        yaml = """
            import_playbook: site.yml
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValidationError):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_include_tasks_marked_static():
        yaml = """
            include_tasks: test.yml
            static: yes
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="include_tasks with static: yes"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_import_tasks_marked_nonstatic():
        yaml = """
            import_tasks: test.yml
            static: no
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="import_tasks with static: no"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_duplicate_loop_statements():
        yaml = """
            file:
            loop: [hello, world]
            with_items: [hello, world]
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="duplicate loop statements"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

    def rejects_unsupported_directive_on_include_tasks():
        yaml = """
            include_tasks: test.yml
            become: yes
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValueError, match="Unsupported directives"):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)


def describe_common_directives():
    def normalizes_single_tag():
        yaml = """
            file: {}
            tags: web
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.tags == ("web",)

    def normalizes_none_tag():
        yaml = """
            file: {}
            tags:
                - web
                -
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.tags == ("web", "None")

    def normalizes_single_collection():
        yaml = """
            file: {}
            collections: community.general
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.collections == ("community.general",)

    def normalizes_single_module_defaults_entry():
        yaml = """
            file: {}
            module_defaults:
                file:
                    mode: "0644"
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.module_defaults == ({"file": {"mode": "0644"}},)

    def normalizes_single_environment_entry():
        yaml = """
            file: {}
            environment:
                PATH: /custom/bin
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

        assert result.environment == ({"PATH": "/custom/bin"},)

    def allows_environment_value_types():
        # ARTbio/GalaxyKickStart/roles/copy_additional_files/tasks/main.yml
        yaml = """
            shell: echo $PYTHONPATH $VIRTUAL_ENV
            environment:
                PYTHONPATH: null
                VIRTUAL_ENV: "{{ test }}"
        """
        ctx = ExtractionContext(lenient=False)

        result = Task.model_validate(parse_yaml_dict(yaml), context=ctx)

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
    def rejects_invalid_identifiers(identifier: str):
        yaml = f"""
            file: {{}}
            vars:
                {identifier}: 123
        """
        ctx = ExtractionContext(lenient=False)

        with pytest.raises(ValidationError):
            _ = Task.model_validate(parse_yaml_dict(yaml), context=ctx)
