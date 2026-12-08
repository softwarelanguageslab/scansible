from __future__ import annotations

#: Playbook with one semantic (SEM002) and one security (SEC003) finding.
# The set_fact (SEM002) precedes the hardcoded secret (SEC003), while security rules run
# before semantic ones, so run_all_checks only matches source order if it sorts.
FINDINGS_PLAYBOOK = """
- hosts: localhost
  tasks:
    - set_fact:
        abc: 123
    - debug: msg={{abc}}
    - name: test
      user:
        name: me
        password: sekrit
"""
