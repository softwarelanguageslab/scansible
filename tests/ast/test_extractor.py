# pyright: reportUnusedFunction = false

from __future__ import annotations

from typing import TYPE_CHECKING

from pathlib import Path

import pytest
from pydantic import ValidationError

from scansible.ast import Play, Playbook, Role, extract_playbook, extract_role

from ._constants import FULL_ROLE

if TYPE_CHECKING:
    from tests._utils import MakeProject

#: A play without the required `hosts` directive.
MALFORMED_PLAY = """
    ---
    - name: config servers
      tasks: []
"""


def describe_extracting_playbook():
    def extracts_correct_playbook(make_project: MakeProject):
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
        pb_path = make_project(source) / "main.yml"

        result = extract_playbook(pb_path, lenient=False)

        assert result.is_playbook
        assert not result.is_role
        assert result.path == pb_path
        assert isinstance(result.root, Playbook)
        assert result.root.path == Path("main.yml")
        assert len(result.root.plays) == 1
        assert isinstance(result.root.plays[0], Play)
        assert not result.broken_files
        assert not result.broken_tasks

    def rejects_malformed_plays_in_strict_mode(make_project: MakeProject):
        pb_path = make_project(MALFORMED_PLAY) / "main.yml"

        with pytest.raises(ValidationError, match="hosts"):
            _ = extract_playbook(pb_path, lenient=False)

    def ignores_malformed_plays_in_lenient_mode(make_project: MakeProject):
        pb_path = make_project(MALFORMED_PLAY) / "main.yml"

        result = extract_playbook(pb_path, lenient=True)

        assert isinstance(result.root, Playbook)
        assert len(result.root.plays) == 0
        assert len(result.broken_tasks) == 1


def describe_extracting_roles():
    def extracts_correct_roles(make_project: MakeProject):
        root = make_project(FULL_ROLE)

        result = extract_role(root)

        assert result.is_role
        assert not result.is_playbook
        assert isinstance(result.root, Role)
        assert result.path == root
        assert result.root.path == Path()
        assert not result.broken_files
        assert not result.broken_tasks
