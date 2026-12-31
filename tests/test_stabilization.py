"""Regressions found by the first manual run with real clients (0.4.0rc1).

Every test drives the public entry points the clients use: hook envelopes, the MCP tools and the
CLI, on SQLite workspaces in temporary folders. Provider sessions are SIMULATED_PROVIDER: the
envelopes follow the ones Claude Code and Codex sent in that run, no client or model is started.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from atipspec.cli import main
from atipspec.errors import AtipSpecError
from atipspec.harness import mcp
from atipspec.harness.effects import classify_shell, classify_tool
from atipspec.harness.records import AREA
from atipspec.harness.render import VIEWS
from atipspec.harness.store import connect
from tests.enterprise_workspace import ROOT
from tests.test_acceptance import Hooks
from tests.helpers import passing

MARKERS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")

PERMISSIONS = "file:root:permissions-demo/permissions.py"
PERMISSIONS_TEST = "file:root:permissions-demo/test_permissions.py"
REQUEST = (
    "Vamos a implementar una pequeña utilidad de gestión de permisos en un nuevo directorio llamado "
    "permissions-demo. Necesitamos una función para añadir permisos, otra para eliminarlos y pruebas "
    "unitarias. Implementa únicamente la función de añadir permisos y detente después."
)


def at_home(case):
    """A home of its own for this test, and no GIT_DIR: a hook of git says in it which repository is meant, whatever the folder."""
    home = tempfile.TemporaryDirectory()
    case.addCleanup(home.cleanup)
    own = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "XDG_")) and k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}
    case.enterContext(patch.dict(os.environ, {**own, "HOME": home.name, "USERPROFILE": home.name}, clear=True))


class Outside:
    """All that a test writes is in a temporary folder of the system. The first tests make their project inside this
    repository, and from there git goes up to it."""

    def setUp(self):
        at_home(self)
        with patch("tests.test_workspace.workspace_temp", tempfile.TemporaryDirectory):
            super().setUp()
        self.assertFalse(self.root.is_relative_to(ROOT))


class Clients(Outside, Hooks):
    """Both clients as they behave: every tool call, MCP included, goes through the hooks."""

    calls = 0

    def call_id(self):
        type(self).calls += 1
        return f"toolu_{type(self).calls}"

    def prompt(self, text, session="claude-1", name="claude", turn=None):
        key = {"turn_id" if name == "codex" else "prompt_id": turn or self.call_id()}
        return self.hook("UserPromptSubmit", session, name, prompt=text, **key)

    def tool(self, tool, args, session="claude-1", name="claude", run=None, **fields):
        """PreToolUse, the call itself, PostToolUse. Returns (denied reason or None, post reply)."""
        call = {"tool_name": tool, "tool_input": args, "tool_use_id": self.call_id(), **fields}
        reply = self.hook("PreToolUse", session, name, **call)
        decision = reply.get("hookSpecificOutput", {})
        if decision.get("permissionDecision"):
            return decision["permissionDecisionReason"], None
        if run:
            run()
        return None, self.hook("PostToolUse", session, name, **call)

    def shell(self, command, session="claude-1", name="claude", run=None, **fields):
        return self.tool("Bash", {"command": command}, session, name, run, **fields)

    def edit_file(self, path, content, session="claude-1", name="claude"):
        if name == "codex":
            verb = "Update" if (self.root / path).exists() else "Add"
            args = {"command": f"*** Begin Patch\n*** {verb} File: {path}\n*** End Patch"}
            return self.tool("apply_patch", args, session, name, lambda: self.write(path, content))
        return self.tool("Edit", {"file_path": path, "new_string": content}, session, name,
                         lambda: self.write(path, content))

    def mcp(self, op, args, session="claude-1", name="claude"):
        """An MCP call as the client makes it: hook, server, hook."""
        call = {"tool_name": f"mcp__atipspec__{op}", "tool_input": args, "tool_use_id": self.call_id()}
        reply = self.hook("PreToolUse", session, name, **call)
        self.assertNotIn("permissionDecision", str(reply))
        try:
            return mcp.call(self.root, op, args)
        finally:
            self.hook("PostToolUse", session, name, **call)

    def tasks(self, session=None):
        return [t for t in self.command("tasks") if session in (None, t["session"])]

    def topics(self, *names):
        return [e for e in self.command("events", limit=1000) if e["topic"] in names]


class ReadingIsNotEditing(Clients):
    READS = (
        "find . -name test_area.py",
        "find . -type f -not -path './.git/*' | head -50",
        "find . -name '*.py' -exec grep -l permissions {} +",
        r"find . -name '*.py' -exec grep -l permissions {} \;",
        "cd auth && ls -la",
        "cd auth && cat login.py && cat test_login.py",
        "for f in area.py other.py; do echo \"== $f\"; cat \"$f\"; done",
        "while read -r line; do echo \"$line\"; done < notes.txt",
        "if [ -f area.py ]; then cat area.py; else echo missing; fi",
        "cat CLAUDE.md && find . -name area.py",
        "ls .atipspec && sqlite3 -readonly .atipspec/state.db 'select id from tasks'",
        "sed -n '1,200p' area.py",
        "sed -n -e '10,20p;30p' area.py",
        "sed 's/a/b/g' area.py | head",
        "awk '{print $1}' notes.txt",
        "grep -rn \"foo|bar\" .",
        "grep -n '=>' view.ts",
        "rg \"a && b; c\" src",
        "find . -name '*.py' | xargs grep -n def",
        "command -v node; type python3",
        "git -C identity-service log --oneline -5",
        "git --no-pager diff --stat",
        "git branch -a",
        "git branch --show-current",
        "git remote -v",
        "git stash list",
        "git worktree list",
        "git ls-tree -r HEAD --name-only",
        "echo \"branch: $(git branch --show-current)\"",
        "# look around\nls\ncat area.py",
        "ls missing 2>/dev/null || echo none",
        "cat area.py 2>&1 | tail -5",
        "diff <(sort a.txt) <(sort b.txt)",
        "python3 --version; node --version",
        "git ls-files -o --exclude-standard",
        "uniq -c notes.txt",
        "sed -n 5p < notes.txt",
        "awk '$3 > 100 || $1 == \"a\"' notes.txt",
        "awk '$3 > 100 {print $1}' notes.txt",
        "sort -T/tmp/foo -t, -k2 notes.txt",
        "git log --oneline -5; git grep -n foo",
        "GIT_PAGER=cat git log -3",
        "export LANG=C; ls",
    )
    WRITES = {
        "./build.sh": "edit",
        "cd scripts && ./deploy-local": "edit",
        "find . -name '*.pyc' -delete": "delete",
        "find . -name '*.tmp' -exec rm {} +": "delete",
        r"find . -name '*.tmp' -exec rm {} \;": "delete",
        "find . -name '*.py' -fprint list.txt": "edit",
        "find . -name '*.py' -exec sh -c 'echo x > $1' _ {} +": "edit",
        "for f in *.py; do rm \"$f\"; done": "delete",
        "for f in *.py; do $TOOL \"$f\"; done": "edit",
        "if true; then git push origin main; fi": "integrate",
        "sed -i s/a/b/ area.py": "edit",
        "sed -Ei s/a/b/ area.py": "edit",
        "sed --in-place s/a/b/ area.py": "edit",
        "sed -n 'w out.txt' area.py": "edit",
        "sed 's/a/b/w out.txt' area.py": "edit",
        "sed '1e touch x' area.py": "edit",
        "sed -f script.sed area.py": "edit",
        "awk '{print > \"out.txt\"}' notes.txt": "edit",
        "awk 'BEGIN{system(\"touch x\")}'": "edit",
        "ls & rm -rf build": "delete",
        # An environment or an option that makes a reading program run or write something else.
        "export GIT_EXTERNAL_DIFF=./x; git diff": "edit",
        "GIT_EXTERNAL_DIFF=./x git diff": "edit",
        "env GIT_PAGER=./x git -p log": "edit",
        "export PATH=./bin:$PATH; ls": "edit",
        "git grep -O./x foo": "edit",
        "git grep --open-files=./x foo": "edit",
        "git diff --outpu=x": "edit",
        "sort -uo out.txt in.txt": "edit",
        "sort --outp=out.txt in.txt": "edit",
        "tree -ao out.txt": "edit",
        "yq -Pi .a=1 f.yaml": "edit",
        "file -C -m magic": "edit",
        "less -o log.txt notes.txt": "edit",
        "awk '{print \";\" > \"out.txt\"}' notes.txt": "edit",
        "awk '{print | \"sh\"}' notes.txt": "edit",
        "awk '@load \"filefuncs\"; {print}' notes.txt": "edit",
        "git remote -v add other ./x": "integrate",
        "echo x 1> notes.txt": "edit",
        "cat area.py &> notes.txt": "edit",
        "cat area.py >| notes.txt": "edit",
        "echo $(rm -rf build)": "delete",
        "echo \"$(rm -rf build)\"": "delete",
        "echo `rm -rf build`": "delete",
        "cat <(rm -rf build)": "delete",
        "ls | xargs rm": "delete",
        "ls | xargs -n 1 -I {} mv {} old/": "edit",
        "command rm -rf build": "delete",
        "sqlite3 app.db 'delete from users'": "edit",
        "sqlite3 -readonly app.db \"select writefile('x','y')\"": "edit",
        "sqlite3 -readonly app.db '.output x.txt'": "edit",
        "git -C identity-service push": "integrate",
        "git -c core.pager=./x log": "edit",
        "git remote add origin url": "integrate",
        "git branch feature": "edit",
        "git branch -D feature": "edit",
        "git stash": "edit",
        "git stash push -m list": "edit",
        "git diff --output=patch.txt": "edit",
        "yq -i '.a=1' config.yaml": "edit",
        "sort -o sorted.txt notes.txt": "edit",
        "uniq notes.txt out.txt": "edit",
        "rg --pre ./run.sh x": "edit",
        "env -i rm -rf build": "delete",
        "env -S 'rm -rf build'": "edit",
        "sqlite3 -readonly app.db < script.sql": "edit",
        "echo '.output x' | sqlite3 -readonly app.db": "edit",
        "eval \"$CMD\"": "edit",
        "echo \"unterminated": "edit",
    }

    def test_reading_commands_are_reads(self):
        for command in self.READS:
            with self.subTest(command=command):
                effect = classify_shell(command)
                self.assertEqual((effect.effect, effect.action, effect.factors), ("read", "inspect", ()))

    def test_unknown_or_destructive_commands_never_become_reads(self):
        for command, action in self.WRITES.items():
            with self.subTest(command=command):
                self.assertEqual(classify_shell(command).action, action)

    def test_test_runs_are_executions_whatever_options_launch_them(self):
        for command in ("cd frontend && node --test", "node --no-warnings --test --test-reporter=junit view.test.ts",
                        "python3 -B -m unittest -v test_login 2>&1; echo \"exit=$?\"", "uv run python -m pytest -q",
                        "uvx --offline pytest -q --junitxml=../.atipspec/tmp/r.xml test_login.py | tail -5",
                        "mkdir -p .atipspec/tmp && python3 -m pytest --junitxml .atipspec/tmp/junit.xml"):
            with self.subTest(command=command):
                effect = classify_shell(command)
                self.assertEqual((effect.effect, effect.action, effect.factors), ("execute", "inspect", ("execution",)))
        for command in ("node --test --import ./x.mjs", "python3 -B -c 'import os'", "python3 -B build.py",
                        "uvx --from ./evil pytest", "mkdir -p .atipspec/tmp src"):
            with self.subTest(command=command):
                self.assertEqual(classify_shell(command).action, "edit")

    def test_only_the_scratch_folder_of_atipspec_is_writable_without_a_person(self):
        for command in ("mkdir -p .atipspec/tmp", "mkdir -p .atipspec/tmp/",
                        "mkdir -p .atipspec/tmp && cp r.xml .atipspec/tmp/junit.xml",
                        "python3 -c 'print(1)' ~/.claude/projects/p/s/tool-results/r.txt"):
            with self.subTest(command=command):
                self.assertNotIn("irreversible", classify_shell(command).factors)
        for command in (
            "mkdir -p .atipspec/tmpx",
            "touch .atipspec/state.db",
            "echo x > .atipspec/tmp/../workspace.json",
            "cd .atipspec/tmp && echo x > ../workspace.json",
            "cd .atipspec && rm state.db",
            "cd .claude; sed -i s/a/b/ settings.json",
            "cp x .claude/settings.json",
            "cp x ~/.claude/projects/p/s/tool-results/../../../../settings.json",
            "cat > CLAUDE.md <<'EOF'\nit's\nEOF",
        ):
            with self.subTest(command=command):
                self.assertIn("irreversible", classify_shell(command).factors)

    def test_a_directory_change_of_an_earlier_call_does_not_open_the_protected_folders(self):
        self.prompt("Tidy up")
        self.assertIsNone(self.shell("cd .atipspec && ls")[0])
        denied, _ = self.shell("rm workspace.json", cwd=str(self.root / ".atipspec"))
        self.assertIsNotNone(denied)
        effect = classify_tool("claude", "Bash", {"command": "touch workspace.json"}, cwd=".atipspec")
        self.assertIn("irreversible", effect.factors)

    def test_a_question_answered_with_reads_leaves_no_task_and_asks_nobody(self):
        self.write("auth/login.py", "def login(): ...\n")
        self.write("CLAUDE.md", "# Notes\n")
        self.prompt("Analiza este proyecto y explícame su arquitectura. No modifiques ningún archivo.")
        for command in self.READS:
            with self.subTest(command=command):
                self.assertEqual(self.shell(command), (None, {}))
        self.assertEqual(self.tasks(), [])
        self.assertEqual(self.topics("approval.requested", "action.denied"), [])

    def test_reads_that_ran_while_a_decision_is_pending_are_not_reported_as_unauthorized(self):
        self.write("area.py", "x = 1\n")
        self.prompt("Relax the client configuration")
        denied, _ = self.edit_file(".claude/settings.json", "{}")
        self.assertIsNotNone(denied)
        self.assertEqual(self.tasks()[0]["status"], "waiting_approval")
        for tool, args in (("Bash", {"command": "cat area.py"}), ("Read", {"file_path": "area.py"}),
                           ("mcp__atipspec__status", {}), ("Grep", {"pattern": "x"})):
            with self.subTest(tool=tool):
                self.assertEqual(self.tool(tool, args), (None, {}))
        self.assertEqual(self.tasks()[0]["status"], "waiting_approval")
        self.assertIsNotNone(self.edit_file(".claude/settings.json", "{}")[0])


class CommitMessages(Clients):
    """The text of a commit message is not a command, however the client passes it."""

    FORM = "git add area.py && git commit -m \"$(cat <<'EOF'\nTidy the area\n\n{}\n\nCo-Authored-By: x\nEOF\n)\""

    def test_the_message_is_data(self):
        for line in ("deploy it later", "rm the old file", "Update CLAUDE.md and .env", "It doesn't change the API", "Uses `rm` and $(rm x)"):
            with self.subTest(line=line):
                effect = classify_shell(self.FORM.format(line))
                self.assertEqual((effect.action, effect.factors), ("edit", ()))

    def test_what_surrounds_the_message_is_still_judged(self):
        message = self.FORM.format("Text")
        self.assertEqual(classify_shell(message + " && rm -rf build").action, "delete")
        self.assertEqual(classify_shell(message + "\ngit push").action, "integrate")
        # Without quotes around the delimiter the shell expands the text.
        self.assertEqual(classify_shell(message.replace("'EOF'", "EOF").replace("Text", "$(rm x)")).action, "delete")
        self.assertEqual(classify_shell("bash <<'EOF'\nrm -rf build\nEOF").action, "delete")
        self.assertEqual(classify_shell("cat <<'EOF' | sh\nrm -rf build\nEOF").action, "delete")


class OneSessionPerClient(Clients):
    def started(self, session="claude-1", name="claude"):
        self.prompt(REQUEST, session, name)
        self.edit_file("permissions-demo/permissions.py", "def add_permission(): ...\n", session, name)
        (task,) = self.tasks(session)
        return task

    def test_resume_through_mcp_belongs_to_the_session_that_called_it(self):
        task = self.started()
        self.command("checkpoint", key=task["id"])
        self.prompt("Recupera el trabajo pendiente")
        resumed = self.mcp("resume", {"key": task["id"]})
        self.assertEqual((resumed["provider"], resumed["session"]), ("claude", "claude-1"))
        denied, _ = self.edit_file("permissions-demo/permissions.py", "def remove_permission(): ...\n")
        self.assertIsNone(denied)
        self.assertEqual([t["id"] for t in self.tasks()], [task["id"]])
        self.assertEqual({a["session"] for a in self.command("agents")}, {"claude-1"})

    def test_a_session_checkpoints_its_own_task_and_the_pending_work_survives(self):
        task = self.started()
        pending = ["Implement remove_permission", "Write the unit tests"]
        saved = self.mcp("checkpoint", {"key": task["id"], "pending": pending})
        self.assertEqual(saved["task"]["pending"], pending)
        self.prompt("Recupera el trabajo pendiente", "codex-1", "codex")
        resumed = self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        self.assertEqual((resumed["provider"], resumed["session"]), ("codex", "codex-1"))
        self.assertEqual(resumed["pending"], pending)

    def test_another_live_session_is_still_refused_and_the_message_says_who(self):
        task = self.started()
        self.prompt("Sigue tú", "codex-1", "codex")
        for op in ("checkpoint", "resume"):
            with self.subTest(op=op), self.assertRaisesRegex(AtipSpecError, "live session") as caught:
                self.mcp(op, {"key": task["id"]}, "codex-1", "codex")
            self.assertIn("claude", str(caught.exception))
            self.assertIn("atipspec checkpoint " + task["id"], str(caught.exception))
        self.assertEqual(self.tasks()[0]["session"], "claude-1")

    def test_the_observed_caller_wins_over_the_identity_the_model_writes(self):
        task = self.started()
        self.prompt("Sigue tú", "codex-1", "codex")
        with self.assertRaisesRegex(AtipSpecError, "live session"):
            self.mcp("resume", {"key": task["id"], "client": "claude", "session": "claude-1"}, "codex-1", "codex")
        self.command("checkpoint", key=task["id"])
        resumed = self.mcp("resume", {"key": task["id"], "session": "invented"}, "codex-1", "codex")
        self.assertEqual((resumed["provider"], resumed["session"]), ("codex", "codex-1"))

    def test_a_call_no_hook_announced_keeps_the_previous_contract(self):
        task = self.started()
        self.command("checkpoint", key=task["id"])
        resumed = mcp.call(self.root, "resume", {"key": task["id"], "client": "codex", "session": "xyz"})
        self.assertEqual((resumed["provider"], resumed["session"]), ("codex", "xyz"))

    def test_begin_through_mcp_declares_the_scope_of_the_calling_session(self):
        self.write("area.py", "x = 1\n")
        self.prompt("Tidy area")
        packet = self.mcp("begin", {"goal": "Tidy area", "files": ["file:root:area.py"]})
        self.assertIsNone(self.edit_file("area.py", "x = 2\n")[0])
        (task,) = self.tasks()
        self.assertEqual((task["id"], task["session"], task["provider"]), (packet["task_id"], "claude-1", "claude"))

    def test_a_session_with_open_work_is_told_how_to_change_task(self):
        first = self.started()
        self.mcp("checkpoint", {"key": first["id"]})
        self.prompt("Otra cosa", "claude-2")
        self.edit_file("notes.md", "x\n", "claude-2")
        second = self.tasks("claude-2")[0]
        with self.assertRaises(AtipSpecError) as caught:
            self.mcp("resume", {"key": first["id"]}, "claude-2")
        self.assertIn(second["id"], str(caught.exception))
        self.assertIn("checkpoint", str(caught.exception))
        self.mcp("checkpoint", {"key": second["id"]}, "claude-2")
        self.assertEqual(self.mcp("resume", {"key": first["id"]}, "claude-2")["session"], "claude-2")

    def test_a_session_recovers_its_own_active_reservation(self):
        task = self.started()
        resumed = self.mcp("resume", {"key": task["id"]})
        self.assertEqual(resumed["session"], "claude-1")
        self.assertIsNone(self.edit_file("permissions-demo/permissions.py", "x = 3\n")[0])

    def test_a_decision_stays_valid_when_the_same_session_resumes(self):
        self.prompt("Configure the client")
        self.assertIsNotNone(self.edit_file(".claude/settings.json", "{}")[0])
        (task,) = self.tasks()
        self.person("approve", key=task["id"], approver="alice")
        self.mcp("checkpoint", {"key": task["id"]})
        self.assertEqual(self.mcp("resume", {"key": task["id"]})["approvals_revoked"], 0)
        self.assertIsNone(self.edit_file(".claude/settings.json", "{}")[0])

    def test_reserved_files_name_their_holder_and_the_way_out(self):
        task = self.started()
        self.prompt("Edit permissions too", "codex-1", "codex")
        denied, _ = self.edit_file("permissions-demo/permissions.py", "x = 9\n", "codex-1", "codex")
        # In the language in which the person last wrote: the first request is in Spanish.
        self.assertIn("permissions-demo/permissions.py es de otra tarea sin terminar (claude)", denied)
        self.assertIn(f"atipspec resume {task['id'][:12]}", denied)
        self.prompt("Please edit the permissions of the users too, and tell me what you have changed", "codex-1", "codex")
        denied, _ = self.edit_file("permissions-demo/permissions.py", "x = 9\n", "codex-1", "codex")
        self.assertIn("reserved", denied)
        self.assertIn(task["id"], denied)
        self.assertIn("claude", denied)
        self.assertEqual((self.root / "permissions-demo/permissions.py").read_text(encoding="utf-8"),
                         "def add_permission(): ...\n")

    def test_a_checkpointed_task_explains_how_to_continue(self):
        task = self.started()
        self.mcp("checkpoint", {"key": task["id"]})
        denied, _ = self.edit_file("permissions-demo/permissions.py", "x = 2\n")
        self.assertIn("resume", denied)
        self.assertIn(task["id"], denied)

    def test_other_work_after_a_checkpoint_is_another_task(self):
        first = self.started()
        self.mcp("checkpoint", {"key": first["id"], "pending": ["remove_permission"]})
        # In the same response nobody has asked for anything else yet.
        self.assertIn("checkpointed", self.edit_file("role-demo/roles.py", "ROLES = []\n")[0])
        self.prompt("Create role-demo with READ and WRITE")
        self.assertIn("checkpointed", self.edit_file("permissions-demo/permissions.py", "x = 2\n")[0])
        self.assertIsNone(self.edit_file("role-demo/roles.py", "ROLES = ['READ', 'WRITE']\n")[0])
        second = next(t for t in self.tasks() if t["id"] != first["id"])
        self.assertEqual((second["goal"], second["files"]),
                         ("Create role-demo with READ and WRITE", ["file:root:role-demo/roles.py"]))
        paused = self.command("show", key=first["id"])
        self.assertEqual((paused["status"], paused["requests"]), ("interrupted", [REQUEST]))
        self.mcp("checkpoint", {"key": second["id"]})
        self.assertEqual(self.mcp("resume", {"key": first["id"]})["pending"], ["remove_permission"])

    def test_a_paused_question_does_not_hold_other_work_nor_lose_its_answer(self):
        self.permission_mode = "bypassPermissions"  # no prompt reaches a person
        self.prompt("Deploy")
        self.assertIsNotNone(self.shell("kubectl apply -f app.yaml")[0])
        (first,) = self.tasks()
        self.mcp("checkpoint", {"key": first["id"]})
        self.prompt("Write the notes")
        self.assertIsNone(self.edit_file("notes.md", "x\n")[0])
        self.assertIsNotNone(self.shell("kubectl apply -f app.yaml")[0])
        self.assertEqual(self.command("approvals"), [])
        paused = self.command("show", key=first["id"])
        self.assertEqual((paused["status"], paused["approval"]["status"]), ("interrupted", "pending"))

    def test_verifying_earlier_work_keeps_the_current_task(self):
        self.write("a.py", "x = 1\n")
        self.write("b.py", "x = 1\n")
        self.command("index")
        self.prompt("Change a")
        self.edit_file("a.py", "x = 2\n")
        self.hook("Stop", "claude-1", prompt_id="s")
        self.prompt("Change b")
        self.edit_file("b.py", "x = 2\n")
        first, second = sorted(self.tasks(), key=lambda t: t["created"])
        self.assertEqual(self.command("finish", key=first["execution"])["result"], "passed")
        self.assertIsNone(self.edit_file("b.py", "x = 3\n")[0])
        self.assertEqual({t["id"] for t in self.tasks()}, {first["id"], second["id"]})
        self.assertEqual(self.command("show", key=first["id"])["requests"], ["Change a"])
        self.assertEqual(self.command("show", key=second["id"])["requests"], ["Change b"])

    def test_an_unannounced_call_never_invents_a_session(self):
        task = self.started()
        self.command("checkpoint", key=task["id"])
        for op, args in (("resume", {"key": task["id"]}), ("begin", {"goal": "x", "files": ["file:root:x.py"]})):
            with self.subTest(op=op), self.assertRaisesRegex(AtipSpecError, "which session"):
                mcp.call(self.root, op, args)
        self.assertEqual([t["session"] for t in self.tasks()], ["claude-1"])
        # An announcement ends with its call: a later one without a hook is not taken for it.
        self.mcp("resume", {"key": task["id"]})
        self.command("checkpoint", key=task["id"])
        with self.assertRaisesRegex(AtipSpecError, "which session"):
            mcp.call(self.root, "resume", {"key": task["id"]})

    def test_the_same_call_from_two_sessions_is_not_guessed(self):
        task = self.started()
        self.command("checkpoint", key=task["id"])
        args = {"key": task["id"]}
        for session, name in (("claude-1", "claude"), ("codex-1", "codex")):
            self.hook("PreToolUse", session, name, tool_name="mcp__atipspec__resume", tool_input=args, tool_use_id="m")
        with self.assertRaisesRegex(AtipSpecError, "Two sessions"):
            mcp.call(self.root, "resume", args)
        self.assertEqual(self.tasks()[0]["status"], "interrupted")

    def test_an_execution_replaced_by_a_resume_names_the_new_one(self):
        task = self.started()
        self.mcp("checkpoint", {"key": task["id"]})
        resumed = self.mcp("resume", {"key": task["id"]})
        with self.assertRaises(AtipSpecError) as caught:
            self.command("finish", key=task["execution"])
        self.assertIn(resumed["execution"], str(caught.exception))
        self.assertIn(self.command("finish", key=task["id"])["execution"]["id"], resumed["execution"])

    def test_a_failed_resume_leaves_no_record_behind(self):
        self.write("area.py", "x = 1\n")
        task = self.started()
        self.prompt("Other", "codex-1", "codex")
        self.edit_file("area.py", "x = 2\n", "codex-1", "codex")
        folder = self.root / AREA

        def sealed():
            return {p.relative_to(folder).as_posix() for p in folder.rglob("*.json")}

        before = sealed()
        with self.assertRaisesRegex(AtipSpecError, "open task"):
            self.command("resume", key=task["id"], client="codex", session="codex-1")
        self.assertEqual(sealed(), before)
        with connect(self.ws) as db:
            known = {f"{r['kind']}/{r['id']}.json" for r in db.execute("SELECT kind,id FROM records")}
        self.assertEqual(sealed(), known)
        self.assertEqual(self.tasks("claude-1")[0]["status"], "in_progress")


class ChangesHaveOneAuthor(Clients):
    def claude_leaves_work(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Tidy area", "codex-1", "codex")
        self.edit_file("area.py", "x = 2\n", "codex-1", "codex")
        self.prompt(REQUEST)
        self.edit_file("permissions-demo/permissions.py", "def add_permission(): ...\n")
        return self.tasks("claude-1")[0]

    def codex(self):
        return self.tasks("codex-1")[0]

    def test_a_checkpointed_change_stays_with_its_author(self):
        task = self.claude_leaves_work()
        self.command("checkpoint", key=task["id"])
        self.mcp("show", {"key": task["id"]}, "codex-1", "codex")
        self.shell("python3 -m pytest -q", "codex-1", "codex")
        self.shell("./generate", "codex-1", "codex")
        self.assertEqual(self.codex()["files"], ["file:root:area.py"])
        self.assertEqual(self.codex()["status"], "in_progress")
        self.assertEqual(self.topics("file.attributed"), [])
        self.assertEqual(self.command("finish", key=self.codex()["execution"])["execution"]["scope_violations"], [])

    def test_an_interrupted_change_stays_with_its_author(self):
        self.claude_leaves_work()
        self.hook("Interrupt", "claude-1")
        self.shell("python3 -m pytest -q", "codex-1", "codex")
        self.assertEqual(self.codex()["files"], ["file:root:area.py"])

    def test_a_read_never_claims_changes(self):
        self.claude_leaves_work()
        self.write("person.md", "edited in an IDE\n")
        self.command("index")
        for tool, args in (("mcp__atipspec__show", {"key": self.codex()["id"]}), ("mcp__atipspec__status", {}),
                           ("Bash", {"command": "cat area.py"}), ("update_plan", {})):
            with self.subTest(tool=tool):
                self.tool(tool, args, "codex-1", "codex")
                self.assertEqual(self.codex()["files"], ["file:root:area.py"])

    def test_a_file_written_during_a_command_is_inferred_as_its_work(self):
        self.claude_leaves_work()
        self.shell("./generate", "codex-1", "codex", run=lambda: self.write("generated.py", "x = 1\n"))
        self.assertEqual(self.codex()["inferred_changes"], ["file:root:generated.py"])
        (event,) = self.topics("file.attributed")
        self.assertEqual((event["confidence"], event["provider"]), ("INFERRED", "codex"))

    def test_a_file_written_by_a_command_that_failed_is_still_its_work(self):
        # Claude Code sends no PostToolUse for a call that ended with an error.
        self.prompt("Generate the client")
        self.edit_file("area.py", "x = 1\n")
        self.hook("PreToolUse", "claude-1", tool_name="Bash", tool_input={"command": "./generate"}, tool_use_id="f1")
        self.write("generated.py", "x = 1\n")
        self.hook("Stop", "claude-1", prompt_id="p")
        self.assertIn("file:root:generated.py", self.tasks()[0]["files"])

    def test_a_change_made_before_a_command_is_not_that_command_s_work(self):
        self.claude_leaves_work()
        self.write("person.md", "edited in an IDE\n")
        self.shell("./generate", "codex-1", "codex")
        self.assertEqual(self.codex()["files"], ["file:root:area.py"])
        self.assertEqual(self.codex()["unattributed_changes"], ["file:root:person.md"])

    def test_a_file_changed_by_its_own_command_can_be_edited_again(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Tidy area")
        self.edit_file("area.py", "x=2\n")
        self.shell("ruff format area.py", run=lambda: self.write("area.py", "x = 2\n"))
        self.assertIsNone(self.edit_file("area.py", "x = 3\n")[0])
        # What someone else writes is still noticed: during a test run, or between two calls.
        self.shell("python3 -m pytest", run=lambda: self.write("area.py", "x = 'person'\n"))
        self.assertIn("concurrent-file-change", self.edit_file("area.py", "x = 4\n")[0])
        self.command("checkpoint", key=self.tasks()[0]["id"])
        self.mcp("resume", {"key": self.tasks()[0]["id"]})
        self.assertIsNone(self.edit_file("area.py", "x = 4\n")[0])
        self.write("area.py", "x = 'person'\n")
        self.shell("ruff format area.py", run=lambda: self.write("area.py", 'x = "person"\n'))
        self.assertIn("concurrent-file-change", self.edit_file("area.py", "x = 4\n")[0])

    def test_two_commands_at_once_leave_the_author_unknown(self):
        self.claude_leaves_work()
        for session, name in (("claude-1", "claude"), ("codex-1", "codex")):
            self.hook("PreToolUse", session, name, tool_name="Bash", tool_input={"command": "./generate"},
                      tool_use_id="g-" + session)
        self.write("generated.py", "x = 1\n")
        for session, name in (("codex-1", "codex"), ("claude-1", "claude")):
            self.hook("PostToolUse", session, name, tool_name="Bash", tool_input={"command": "./generate"},
                      tool_use_id="g-" + session)
        for session in ("codex-1", "claude-1"):
            (task,) = self.tasks(session)
            self.assertNotIn("file:root:generated.py", task["files"])
            self.assertEqual(task["unattributed_changes"], ["file:root:generated.py"])
        self.assertEqual({e["confidence"] for e in self.topics("file.unattributed")}, {"UNKNOWN"})

    def test_an_edit_running_next_to_a_test_run_belongs_to_the_edit(self):
        self.claude_leaves_work()
        tests = {"tool_name": "Bash", "tool_input": {"command": "pytest -q"}, "tool_use_id": "t"}
        write = {"tool_name": "Bash", "tool_input": {"command": "sed -i s/a/b/ notes.md"}, "tool_use_id": "w"}
        self.hook("PreToolUse", "codex-1", "codex", **tests)
        self.hook("PreToolUse", "claude-1", **write)
        self.write("notes.md", "b\n")
        self.hook("PostToolUse", "codex-1", "codex", **tests)
        self.hook("PostToolUse", "claude-1", **write)
        self.assertNotIn("file:root:notes.md", self.codex()["files"])
        self.assertIn("file:root:notes.md", self.tasks("claude-1")[0]["files"])

    def test_a_person_settles_an_unknown_author_and_nothing_else(self):
        self.write("person.md", "one\n")
        self.command("index")
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 2\n")
        (self.root / "person.md").unlink()
        (task,) = self.tasks()
        receipt = self.command("finish", key=task["execution"])
        self.assertNotEqual(receipt["result"], "passed")
        self.assertIn("file:root:person.md", receipt["decision"])
        self.assertEqual(self.tasks()[0]["status"], "waiting_approval")
        self.person("approve", key=task["id"], approver="alice")
        self.assertEqual(self.command("finish", key=task["execution"])["result"], "passed")

    def test_a_file_changed_again_after_the_decision_is_a_new_question(self):
        self.write("infra/one.tf", "one\n")
        self.command("index")
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 2\n")
        self.write("infra/one.tf", "two\n")
        (task,) = self.tasks()
        self.command("finish", key=task["execution"], reports=[passing(self.root)])
        self.person("approve", key=task["id"], approver="alice")
        self.write("infra/one.tf", "three\n")
        self.assertNotEqual(self.command("finish", key=task["execution"], reports=[passing(self.root)])["result"], "passed")
        self.assertEqual(self.tasks()[0]["status"], "waiting_approval")

    def test_a_declared_scope_still_fails_on_other_files(self):
        packet = self.command("begin", goal="Area", files=["file:root:area.py"])
        self.write("area.py", "x = 1\n")
        self.write("other.py", "x = 2\n")
        receipt = self.command("finish", key=packet["execution"])
        self.assertEqual(receipt["result"], "failed")
        self.assertEqual(self.command("show", key=packet["task_id"])["status"], "failed")


class QueuedPrompts(Clients):
    """Claude Code gives a prompt typed while it answers the ID of the running turn (seen in 2.1.353)."""

    def turns(self, session="claude-1"):
        with connect(self.ws) as db:
            return [dict(r) for r in db.execute(
                "SELECT summary,status,task_id FROM turns WHERE session=? ORDER BY rowid", (session,))]

    def ids(self, event, prompt_id, session="claude-1", **fields):
        return self.hook(event, session, prompt_id=prompt_id, **fields)

    def test_a_prompt_queued_while_the_agent_works_is_recorded(self):
        self.prompt("Explain the project", turn="p1")
        self.prompt("Create role-demo with READ and WRITE", turn="p1")
        self.prompt("Add the unit tests", turn="p1")
        self.assertEqual([t["summary"] for t in self.turns()],
                         ["Explain the project", "Create role-demo with READ and WRITE", "Add the unit tests"])
        self.assertEqual(self.topics("event.duplicate"), [])
        self.assertEqual(self.command("agents")[0]["turns"], 3)

    def test_the_same_delivery_twice_is_still_one_turn(self):
        self.prompt("Explain the project", turn="p1")
        self.prompt("Explain the project", turn="p1")
        self.assertEqual(len(self.turns()), 1)
        self.assertEqual(len(self.topics("event.duplicate")), 1)

    def test_the_end_of_a_response_does_not_close_the_prompt_that_waits(self):
        self.prompt("Explain the project", turn="p1")
        self.prompt("Create role-demo", turn="p1")
        self.ids("Stop", "p1")
        self.assertEqual([t["status"] for t in self.turns()], ["completed", "queued"])
        # The queued prompt runs under an ID of its own that no UserPromptSubmit announced.
        self.ids("PreToolUse", "p2", tool_name="Write", tool_input={"file_path": "role-demo/roles.py"},
                 tool_use_id="w1")
        self.write("role-demo/roles.py", "ROLES = ['READ', 'WRITE']\n")
        self.ids("PostToolUse", "p2", tool_name="Write", tool_input={"file_path": "role-demo/roles.py"},
                 tool_use_id="w1")
        (task,) = self.tasks()
        self.assertEqual(task["goal"], "Create role-demo")
        self.ids("Stop", "p2")
        self.assertEqual([t["status"] for t in self.turns()], ["completed", "completed"])
        self.assertEqual(self.turns()[1]["task_id"], task["id"])
        self.assertEqual(self.turns()[0]["task_id"], None)

    def test_prompts_queued_together_are_answered_together(self):
        self.prompt("Explain", turn="p1")
        self.prompt("First extra", turn="p1")
        self.ids("Stop", "p1")
        self.prompt("Second extra", turn="p1")  # typed between the end of a response and the next one
        self.ids("PreToolUse", "p2", tool_name="Read", tool_input={"file_path": "area.py"}, tool_use_id="r1")
        self.prompt("Third extra", turn="p2")
        self.ids("Stop", "p2")
        self.assertEqual([t["status"] for t in self.turns()], ["completed"] * 3 + ["queued"])
        self.ids("Stop", "p3")
        self.assertEqual([t["status"] for t in self.turns()], ["completed"] * 4)

    def test_an_edit_with_prompts_waiting_records_every_request_it_may_serve(self):
        self.prompt("Tidy the area module", turn="p1")
        self.prompt("Also rename the variable", turn="p1")
        self.ids("PreToolUse", "p1", tool_name="Edit", tool_input={"file_path": "area.py"}, tool_use_id="e")
        self.write("area.py", "y = 1\n")
        self.ids("PostToolUse", "p1", tool_name="Edit", tool_input={"file_path": "area.py"}, tool_use_id="e")
        shown = self.command("show", key=self.tasks()[0]["id"])
        self.assertEqual(shown["goal"], "Tidy the area module")
        self.assertEqual(shown["requests"], ["Tidy the area module", "Also rename the variable"])

    def test_a_new_prompt_after_an_absorbed_one_is_its_own_objective(self):
        self.prompt("Explain", turn="p1")
        self.prompt("In short", turn="p1")  # the client answered it inside the same response
        self.ids("Stop", "p1")
        self.prompt("Create notes", turn="p5")
        self.ids("PreToolUse", "p5", tool_name="Write", tool_input={"file_path": "notes.py"}, tool_use_id="n")
        (task,) = self.tasks()
        self.assertEqual(task["goal"], "Create notes")


class MeasuredUsage(Clients):
    def test_every_model_request_of_a_response_counts_once(self):
        """Codex reports each request to the model, all with the ID of the same turn."""
        self.prompt("Tidy area", "codex-1", "codex", turn="t1")
        self.edit_file("area.py", "x = 1\n", "codex-1", "codex")
        for total in (15699, 17426, 29254):
            usage = {"input_tokens": total - 100, "output_tokens": 100, "total_tokens": total}
            for _ in range(2):  # the same report delivered twice is still one
                self.hook("PostModelRequest", "codex-1", "codex", turn_id="t1", status="completed", token_usage=usage)
        (task,) = self.tasks()
        self.assertEqual(self.command("show", key=task["id"])["usage"]["tokens"], 15699 + 17426 + 29254)


class RequirementsSurvive(Clients):
    def test_a_long_request_reaches_the_next_client_whole(self):
        self.prompt(REQUEST)
        self.edit_file("permissions-demo/permissions.py", "def add_permission(): ...\n")
        (task,) = self.tasks()
        self.assertTrue(task["goal"].endswith("…"), task["goal"])
        self.prompt("Añade también validación de nombres vacíos")
        self.mcp("checkpoint", {"key": task["id"]})
        shown = self.mcp("show", {"key": task["id"]}, "codex-1", "codex")
        self.assertEqual(shown["requests"], [REQUEST, "Añade también validación de nombres vacíos"])
        resumed = self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        self.assertIn("otra para eliminarlos", str(resumed["requests"]))
        reply = self.prompt("Continúa", "codex-1", "codex")
        text = reply["hookSpecificOutput"]["additionalContext"]
        self.assertIn("otra para eliminarlos y pruebas unitarias", text)
        self.assertIn("validación de nombres vacíos", text)
        self.assertIn("verify", text)

    def test_the_whole_request_goes_on_without_its_secrets(self):
        self.prompt("Create validation-demo:\n- minimum length\n- private detail api_key=FAKE")
        self.edit_file("validation-demo/names.py", "x = 1\n")
        (task,) = self.tasks()
        (request,) = self.command("show", key=task["id"])["requests"]
        self.assertTrue(request.startswith("Create validation-demo:"))
        self.assertIn("\n- minimum length\n- private detail", request)
        self.assertNotIn("FAKE", (self.root / ".atipspec/state.db").read_bytes().decode("latin-1"))
        self.mcp("checkpoint", {"key": task["id"]})
        self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        text = str(self.prompt("Continue", "codex-1", "codex"))
        self.assertIn("minimum length", text)
        self.assertNotIn("ask the person", text)

    def test_what_is_asked_together_with_the_recovery_belongs_to_the_task(self):
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 1\n")
        (task,) = self.tasks()
        self.mcp("checkpoint", {"key": task["id"]})
        self.prompt("Take over the pending work and also reject empty names", "codex-1", "codex")
        resumed = self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        self.assertEqual(resumed["requests"], ["Tidy area", "Take over the pending work and also reject empty names"])
        self.mcp("checkpoint", {"key": task["id"]}, "codex-1", "codex")
        self.prompt("Go on")
        resumed = self.mcp("resume", {"key": task["id"]})
        self.assertEqual(resumed["requests"][1:], ["Take over the pending work and also reject empty names", "Go on"])

    def test_changing_task_leaves_the_request_with_the_one_it_was_about(self):
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 1\n")
        (first,) = self.tasks()
        self.mcp("checkpoint", {"key": first["id"]})
        self.prompt("Tidy other")
        self.edit_file("other.py", "x = 1\n")
        self.prompt("Back to the area")
        self.mcp("checkpoint", {"key": next(t["id"] for t in self.tasks() if t["id"] != first["id"])})
        self.assertEqual(self.mcp("resume", {"key": first["id"]})["requests"], ["Tidy area", "Back to the area"])

    def test_declared_pending_work_stays_until_someone_declares_again(self):
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 1\n")
        (task,) = self.tasks()
        self.assertIn("Nobody recorded", self.command("resume", key=task["id"], client="claude",
                                                       session="claude-1")["next"])
        self.mcp("checkpoint", {"key": task["id"], "pending": ["docs", "x" * 900]})
        self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        self.hook("SessionEnd", "codex-1", "codex")
        self.prompt("Sigue", "claude-1")
        resumed = self.mcp("resume", {"key": task["id"]})
        self.assertEqual(resumed["pending"], ["docs", "x" * 900])
        self.assertNotIn("Nobody recorded", resumed["next"])

    def test_evidence_leaves_out_what_the_client_has_not_answered(self):
        self.prompt("Tidy the area module", turn="p1")
        self.hook("PreToolUse", "claude-1", prompt_id="p1", tool_name="Edit", tool_input={"file_path": "area.py"},
                  tool_use_id="e1")
        self.write("area.py", "x = 1\n")
        self.hook("PostToolUse", "claude-1", prompt_id="p1", tool_name="Edit", tool_input={"file_path": "area.py"},
                  tool_use_id="e1")
        self.prompt("Create role-demo", turn="p1")
        (task,) = self.tasks()
        execution = self.command("finish", key=task["execution"])["execution"]
        self.assertEqual(execution["requests"], ["Tidy the area module"])
        self.assertEqual(execution["requests_waiting"], ["Create role-demo"])
        self.hook("Stop", "claude-1", prompt_id="p1")
        self.hook("PreToolUse", "claude-1", prompt_id="p2", tool_name="Write",
                  tool_input={"file_path": "role-demo/roles.py"}, tool_use_id="e2")
        new = next(t for t in self.tasks() if t["id"] != task["id"])
        self.assertEqual(new["goal"], "Create role-demo")
        self.assertEqual(self.command("show", key=new["id"])["requests"], ["Create role-demo"])
        self.assertEqual(self.command("show", key=task["id"])["requests"], ["Tidy the area module"])

    def test_one_request_that_takes_two_tasks_belongs_to_both(self):
        self.prompt("Tidy a and b", turn="p1")
        self.edit_file("a.py", "x = 1\n")
        (first,) = self.tasks()
        self.assertEqual(self.command("finish", key=first["execution"])["result"], "passed")
        self.edit_file("b.py", "x = 1\n")
        for task in self.tasks():
            self.assertEqual(self.command("show", key=task["id"])["requests"], ["Tidy a and b"])
        self.assertEqual(len(self.tasks()), 2)

    def test_evidence_names_the_work_it_proves(self):
        self.prompt("Tidy the area module")
        self.edit_file("area.py", "x = 1\n")
        self.prompt("Rename x to total")
        self.edit_file("area.py", "total = 1\n")
        (task,) = self.tasks()
        execution = self.command("finish", key=task["execution"])["execution"]
        self.assertEqual(execution["goal"], "Tidy the area module")
        self.assertEqual(execution["requests"], ["Tidy the area module", "Rename x to total"])
        self.assertEqual((execution["provider"], execution["session"]), ("claude", "claude-1"))
        self.assertIsNone(execution["approval"])


class PlainMessages(Clients):
    def test_the_short_ids_the_cli_prints_are_accepted(self):
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 1\n")
        (task,) = self.tasks()
        printed = VIEWS["tasks"]([task]).splitlines()[1].split()[1]
        self.assertEqual(printed, task["id"][:12])
        self.assertEqual(self.command("show", key=printed)["id"], task["id"])
        self.assertEqual(self.command("checkpoint", key=printed)["task"]["id"], task["id"])
        self.assertEqual(self.command("resume", key=printed, client="claude", session="claude-1")["task_id"], task["id"])
        self.assertEqual(self.command("cancel", key=printed)["status"], "cancelled")
        with self.assertRaisesRegex(AtipSpecError, "Unknown task"):
            self.command("show", key="ffffffffffff")
        with self.assertRaisesRegex(AtipSpecError, "at least"):
            self.command("show", key=task["id"][:3])

    def test_an_ambiguous_short_id_is_refused_with_its_candidates(self):
        ids = iter(["abcdef" + "0" * 26, "abcdef" + "1" * 26])

        class Fixed:
            def __init__(self, value):
                self.hex = value

        with patch("atipspec.harness.coordinator.uuid4", side_effect=lambda: Fixed(next(ids))):
            for name in ("a", "b"):
                self.command("begin", goal=name, files=[f"file:root:{name}.py"])
        for operation, options in (("show", {}), ("cancel", {}), ("checkpoint", {})):
            with self.subTest(operation=operation), self.assertRaises(AtipSpecError) as caught:
                self.command(operation, key="abcdef", **options)
            self.assertIn("abcdef" + "0" * 26, str(caught.exception))
            self.assertIn("abcdef" + "1" * 26, str(caught.exception))
        self.assertEqual(self.command("show", key="abcdef0")["goal"], "a")

    def test_a_person_decides_with_the_short_id(self):
        self.prompt("Configure")
        self.edit_file(".claude/settings.json", "{}")
        (task,) = self.tasks()
        self.assertEqual(self.person("approve", key=task["id"][:12], approver="alice")["task"], task["id"])
        self.assertEqual(len(self.command("approvals", task_id=task["id"][:12])), 1)

    def test_events_shows_the_latest_and_follows_a_cursor(self):
        self.prompt("Tidy area")
        for number in range(12):
            self.edit_file("area.py", f"x = {number}\n")
        every = [e["seq"] for e in self.command("events", limit=10000)]
        self.assertGreater(len(every), 60)
        self.assertEqual([e["seq"] for e in self.cli("events")], every[-50:])
        self.assertEqual([e["seq"] for e in self.command("events", after=every[-3])], every[-2:])
        self.assertEqual([e["seq"] for e in self.command("events", after=0, limit=5)], every[:5])

    def test_every_printed_command_can_be_pasted_into_a_shell(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 2\n")
        self.hook("Stop", "claude-1", prompt_id="z")
        notice = self.hook("Stop", "claude-1", prompt_id="z", stop_hook_active=True)["systemMessage"]
        (task,) = self.tasks()
        shown = VIEWS["show"](self.command("show", key=task["id"]))
        app = (ROOT / "atipspec/resources/dashboard/app.js").read_text(encoding="utf-8")
        for text in (notice, shown, app):
            self.assertNotIn("<junit.xml>", text)
        self.assertNotIn("atipspec ", notice)  # it is for a person: the assistant is who runs it
        command = shown[shown.index("atipspec finish"):].split("\n")[0]
        words = shlex.split(command)
        self.assertEqual(words, ["atipspec", "finish", task["id"][:12]])
        # A LOW change needs no report, so the command it prints finishes the task as it is.
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.dict(os.environ):
            for marker in MARKERS:
                os.environ.pop(marker, None)
            self.assertEqual(main([*words[1:], "--root", str(self.root)]), 0, out.getvalue())
        self.assertIn(f"passed  task {task['id'][:12]}", out.getvalue())

    def test_a_missing_report_says_how_to_make_it(self):
        self.write("area.py", "x = 1\n")
        packet = self.command("begin", goal="Area", files=["file:root:area.py"], factors=["complex"])
        self.write("area.py", "x = 2\n")
        with self.assertRaises(AtipSpecError) as caught:
            self.command("finish", key=packet["execution"], reports=[".atipspec/tmp/junit.xml"])
        self.assertIn(".atipspec/tmp/junit.xml", str(caught.exception))
        self.assertIn("--junitxml", str(caught.exception))
        receipt = self.command("finish", key=packet["execution"])
        self.assertIn("--report", " ".join(receipt["failures"]))

    def test_paths_outside_the_workspace_are_refused_with_the_reason(self):
        self.prompt("Write a report")
        for tool, path in (("Write", "/tmp/elsewhere/report.md"), ("Read", "/tmp/elsewhere/report.md"),
                           ("Edit", "../sibling/file.py")):
            with self.subTest(tool=tool, path=path):
                denied, _ = self.tool(tool, {"file_path": path})
                self.assertIn("outside the workspace", denied)
                self.assertIn(".atipspec/tmp/", denied)
                self.assertNotIn(str(self.root), denied)
        denied, _ = self.shell("ls", cwd="/")
        self.assertIn("outside the workspace", denied)
        self.assertEqual(self.tasks(), [])

    def test_the_output_claude_code_saved_for_this_session_can_be_read(self):
        self.prompt("Look around")
        folder = Path.home() / ".claude/projects/any-project"
        read = lambda path, tool="Read": self.tool(tool, {"file_path": str(path)})[0]  # noqa: E731
        self.assertIsNone(read(folder / "claude-1/tool-results/toolu_1.txt"))
        for path in (folder / "another/tool-results/toolu_1.txt", folder / "claude-1.jsonl",
                     folder / "claude-1/tool-results/../../another/tool-results/x.txt",
                     folder / "claude-1/tool-results", Path("/etc/hosts")):
            with self.subTest(path=path):
                self.assertIn("outside the workspace", read(path))
        self.assertIn("outside the workspace", read(folder / "claude-1/tool-results/toolu_1.txt", "Write"))
        self.assertEqual(self.tasks(), [])

    def test_an_unknown_repository_lists_the_registered_ones(self):
        self.prompt("Create the roles")
        with self.assertRaises(AtipSpecError) as caught:
            self.mcp("begin", {"goal": "Roles", "files": ["file:permissions-demo:permissions.py"]})
        self.assertIn("root", str(caught.exception))
        with self.assertRaises(AtipSpecError) as caught:
            self.mcp("begin", {"goal": "Roles", "files": ["permissions-demo/permissions.py"]})
        self.assertIn("file:root:permissions-demo/permissions.py", str(caught.exception))


class DecisionsHaveAScope(Clients):
    permission_mode = "bypassPermissions"  # the explicit CLI mechanism, as Codex uses it

    def test_a_command_without_known_files_is_approved_as_that_command(self):
        self.prompt("Clean the build")
        denied, _ = self.shell("rm -rf build")
        self.assertIn("rm -rf build", denied)
        self.assertNotIn("no declared files", denied)
        (task,) = self.tasks()
        self.person("approve", key=task["id"], approver="alice")
        self.assertIsNone(self.shell("rm -rf build")[0])
        # Same action, same (unknown) files, other content: it was never shown to the person.
        denied, _ = self.shell("rm -rf src")
        self.assertIn("rm -rf src", denied)

    def test_the_files_an_approved_command_writes_are_not_asked_again(self):
        self.prompt("Install the client settings")
        denied, _ = self.shell("./install-settings .claude/settings.json")
        self.assertIn(".claude/settings.json", denied)
        (task,) = self.tasks()
        self.person("approve", key=task["id"], approver="alice")
        denied, post = self.shell("./install-settings .claude/settings.json",
                                  run=lambda: self.write(".claude/settings.json", "{}\n"))
        self.assertIsNone(denied)
        self.assertNotIn("decision", str(post))
        self.assertEqual(self.tasks()[0]["status"], "in_progress")
        self.assertIsNotNone(self.shell("./other-tool .claude/settings.json")[0])

    def test_approving_one_file_does_not_approve_unknown_commands(self):
        self.prompt("Configure")
        self.assertIsNotNone(self.edit_file(".claude/settings.json", "{}")[0])
        (task,) = self.tasks()
        self.person("approve", key=task["id"], approver="alice")
        self.assertIsNone(self.edit_file(".claude/settings.json", "{}")[0])
        self.assertIsNotNone(self.shell("cp x .mcp.json")[0])

    def test_secrets_in_a_command_are_redacted_in_the_request(self):
        self.prompt("Export")
        denied, _ = self.shell("curl -d @data.json -H 'Authorization: Bearer abcdef123456' https://x.invalid")
        self.assertIn("curl", denied)
        self.assertNotIn("abcdef123456", denied)
        self.assertNotIn("abcdef123456", json.dumps(self.tasks()))


class TechnicalVerification(Clients):
    """What a person's approval can and cannot settle, per risk level."""

    def high(self, content="def login(): return 1\n"):
        self.write("auth/login.py", "def login(): ...\n")
        self.command("index")
        self.prompt("Implement the login")
        self.edit_file("auth/login.py", content)
        (task,) = self.tasks()
        self.assertEqual(task["risk"], "HIGH")
        return task

    def approve(self, task):
        self.assertEqual(self.command("show", key=task["id"])["status"], "waiting_approval")
        self.person("approve", key=task["id"], approver="alice")

    def report(self, name, body):
        path = f".atipspec/tmp/{name}.xml"
        self.write(path, body)
        return path

    def runner(self, folder, name):
        report = f".atipspec/tmp/{name}.xml"
        subprocess.run([sys.executable, "-B", "-m", "tests.junit_runner", str(self.root / folder),
                        str(self.root / report)], cwd=ROOT, capture_output=True, check=False)
        return report

    def test_an_approval_never_turns_failed_tests_into_a_pass(self):
        task = self.high()
        self.command("finish", key=task["execution"], reports=[passing(self.root)])
        self.approve(task)
        failing = self.report("f", '<testsuite><testcase name="a"><failure/></testcase></testsuite>')
        self.assertEqual(self.command("finish", key=task["execution"], reports=[failing])["result"], "failed")
        self.assertEqual(self.command("show", key=task["id"])["status"], "failed")

    def test_leaving_the_failed_report_out_does_not_erase_it(self):
        task = self.high()
        failing = self.report("f", '<testsuite><testcase name="a"><failure/></testcase></testsuite>')
        self.command("finish", key=task["execution"], reports=[failing])
        for _ in range(2):
            receipt = self.command("finish", key=task["execution"])
            self.assertNotEqual(receipt["result"], "passed")
            self.assertIn("f.xml", " ".join(receipt["failures"]))
            self.assertNotIn("decision", receipt)
        passing = self.report("p", '<testsuite><testcase name="a"/></testsuite>')
        self.command("finish", key=task["execution"], reports=[passing])
        self.approve(task)
        self.assertEqual(self.command("finish", key=task["execution"], reports=[passing])["result"], "passed")

    def test_a_failed_report_survives_a_handoff(self):
        task = self.high()
        failing = self.report("f", '<testsuite><testcase name="a"><failure/></testcase></testsuite>')
        self.command("finish", key=task["execution"], reports=[failing])
        self.mcp("checkpoint", {"key": task["id"]})
        resumed = self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        receipt = self.command("finish", key=resumed["execution"])
        self.assertIn("f.xml", " ".join(receipt["failures"]))

    def test_tests_that_cannot_be_imported_fail(self):
        task = self.high()
        self.edit_file("auth/test_login.py", "import unittest\nfrom login import logout\n\n\n"
                                             "class T(unittest.TestCase):\n    def test_a(self):\n        logout()\n")
        report = self.runner("auth", "import")
        receipt = self.command("finish", key=task["execution"], reports=[report])
        self.assertEqual(receipt["result"], "failed")
        self.assertIn("import.xml", " ".join(receipt["failures"]))

    def test_invalid_empty_and_old_reports_are_not_evidence(self):
        self.write("area.py", "x = 1\n")
        old = self.report("old", '<testsuite><testcase name="a"/></testsuite>')
        os.utime(self.root / old, (1, 1))
        packet = self.command("begin", goal="Area", files=["file:root:area.py"], factors=["complex"])
        self.write("area.py", "x = 2\n")
        self.assertIn("older", " ".join(self.command("finish", key=packet["execution"], reports=[old])["failures"]))
        empty = self.report("empty", "<testsuite/>")
        self.assertEqual(self.command("finish", key=packet["execution"], reports=[empty])["result"], "failed")
        broken = self.report("broken", "<testsuite><testcase")
        with self.assertRaisesRegex(AtipSpecError, "not valid XML"):
            self.command("finish", key=packet["execution"], reports=[broken])
        self.assertNotEqual(self.command("show", key=packet["task_id"])["status"], "completed")

    def test_removed_and_weakened_tests_stop_every_level(self):
        strong = ("import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                  "        self.assertEqual(1, 1)\n\n    def test_b(self):\n        self.assertEqual(2, 2)\n")
        for folder, level in (("auth", "HIGH"), ("tools", "LOW")):
            for name, content in (("removed", strong.split("\n    def test_b")[0] + "\n"),
                                  ("weakened", strong.replace("assertEqual(2, 2)", "assertTrue(2)"))):
                with self.subTest(level=level, change=name):
                    path = f"{folder}/test_{name}.py"
                    self.write(path, strong)
                    self.command("index")
                    session = f"{folder}-{name}"
                    self.prompt("Tidy the tests", session)
                    self.edit_file(path, content, session)
                    (task,) = self.tasks(session)
                    receipt = self.command("finish", key=task["execution"])
                    self.assertNotEqual(receipt["result"], "passed")
                    self.assertIn("weakening", " ".join(receipt["failures"]))
                    # Not something a person can wave through: the tests come back or new ones pass.
                    self.assertNotEqual(self.command("show", key=task["id"])["status"], "waiting_approval")

    def test_a_deleted_test_file_needs_a_person_before_it_goes(self):
        self.write("tools/test_a.py", "def test_a():\n    assert 1 == 1\n")
        self.command("index")
        self.prompt("Remove a test")
        denied, _ = self.shell("rm tools/test_a.py")
        self.assertIsNotNone(denied)

    def generated(self, path="area.py", session="claude-1", name="claude"):
        self.write(path, "x = 1\n")
        self.command("index")
        self.prompt("Tidy the area module", session, name)
        self.edit_file("other.py", "x = 1\n", session, name)
        self.shell("./generate", session, name, run=lambda: self.write(path, "x = 2\n"))
        return self.tasks()[0]

    def test_repeating_a_verification_does_not_change_its_verdict(self):
        task = self.generated()
        for attempt in range(3):
            with self.subTest(attempt=attempt):
                receipt = self.command("finish", key=task["execution"])
                self.assertEqual(receipt["result"], "failed", receipt)
                self.assertIn("JUnit", str(receipt["failures"]))
        # Neither a later prompt nor a later simple edit erases what the unknown command changed.
        self.prompt("And now?")
        self.edit_file("area.py", "x = 3\n")
        self.assertEqual(self.command("finish", key=task["execution"])["result"], "failed")
        self.command("checkpoint", key=task["id"])
        resumed = self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        self.assertEqual(self.command("finish", key=resumed["execution"])["result"], "failed")
        path = self.report("t", '<testsuite><testcase name="t"/></testsuite>')
        receipt = self.command("finish", key=resumed["execution"], reports=[path])
        self.assertEqual(receipt["result"], "passed", receipt["failures"])

    def test_a_change_of_an_interrupted_command_counts_as_well(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Tidy the area module")
        self.edit_file("area.py", "x = 2\n")
        self.hook("PreToolUse", "claude-1", tool_name="Bash", tool_input={"command": "./generate"}, tool_use_id="g")
        self.write("area.py", "x = 3\n")  # the client never says how it ended
        (task,) = self.tasks()
        for _ in range(2):
            self.assertEqual(self.command("finish", key=task["execution"])["result"], "failed")

    def test_a_script_that_changed_nothing_does_not_ask_for_a_report(self):
        script = 'node -e "console.log(1)"'
        for order in (("edit", "script"), ("script", "edit"), ("script", "edit", "script")):
            with self.subTest(order=order):
                session = "s-" + "-".join(order)
                path = session + ".py"
                self.write(path, "x = 1\n")
                self.command("index")
                self.prompt("Explain " + path, session)
                for step in order:
                    denied, _ = (self.shell(script, session) if step == "script"
                                 else self.edit_file(path, "# Explained\nx = 1\n", session))
                    self.assertIsNone(denied)
                (task,) = self.tasks(session)
                # The command the client is told to run is the one that works.
                self.assertEqual(task["risk"], "LOW")
                self.assertNotIn("--report", str(self.hook("Stop", session)))
                receipt = self.command("finish", key=task["execution"])
                self.assertEqual(receipt["result"], "passed", receipt["failures"])

    def test_text_written_by_a_command_needs_no_report(self):
        self.prompt("Write the notes")
        self.shell("cat > notes.md <<'EOF'\nHello\nEOF", run=lambda: self.write("notes.md", "Hello\n"))
        (task,) = self.tasks()
        receipt = self.command("finish", key=task["execution"])
        self.assertEqual(receipt["result"], "passed", receipt["failures"])

    def test_documentation_and_comments_need_no_report(self):
        self.write("README.md", "# Demo\n")
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Document the module")
        self.shell("sed -n 1,20p area.py")
        self.edit_file("README.md", "# Demo\n\nMore.\n")
        (task,) = self.tasks()
        self.assertEqual(self.command("finish", key=task["execution"])["result"], "passed")


SERVER = """
import sys
from pathlib import Path
from atipspec.harness.mcp import serve
sys.stdout.reconfigure(encoding="utf-8")  # as the CLI does
serve(Path(sys.argv[1]), sys.stdin.buffer, sys.stdout)
"""


class DecisionsInTheClient(Clients):
    """Claude Code shows the question in its own prompt. It reports a call that ran, never a refusal."""

    SETTINGS = {"file_path": ".claude/settings.json", "new_string": "{}"}

    def ask(self, tool="Edit", args=None, call="q1"):
        return self.hook("PreToolUse", "claude-1", tool_name=tool, tool_input=args or self.SETTINGS,
                         tool_use_id=call).get("hookSpecificOutput", {})

    def test_the_first_sensitive_call_is_asked_in_the_client_with_a_readable_scope(self):
        self.prompt("Configure the client")
        reply = self.ask()
        self.assertEqual(reply["permissionDecision"], "ask")
        self.assertIn("\nProposed: edit on .claude/settings.json\n", reply["permissionDecisionReason"])
        reply = self.ask("Bash", {"command": "rm -rf build"}, "q2")
        self.assertIn("\nProposed: delete by running: rm -rf build\nCovers: this exact command only",
                      reply["permissionDecisionReason"])

    def test_work_goes_on_after_the_person_says_no(self):
        self.prompt("Configure the client")
        self.ask()
        self.assertEqual(self.command("approvals"), [])
        denied, _ = self.edit_file("notes.md", "x\n")  # the person answered no and asked for something else
        self.assertIsNone(denied)
        (task,) = self.tasks()
        self.assertEqual((task["status"], task["risk"], task["files"]), ("in_progress", "LOW", ["file:root:notes.md"]))
        self.assertEqual(self.command("approvals"), [])
        # The refused call was not granted by going on: it is asked again.
        self.assertEqual(self.ask(call="q3")["permissionDecision"], "ask")
        self.assertIsNone(self.edit_file("notes.md", "y\n")[0])
        self.assertEqual(self.command("finish", key=task["execution"])["result"], "passed")

    def test_two_questions_at_once_keep_their_own_answers(self):
        self.prompt("Clean")
        first, second = {"command": "rm -rf build"}, {"command": "rm -rf dist"}
        self.assertEqual(self.ask("Bash", first, "a")["permissionDecision"], "ask")
        self.assertEqual(self.ask("Bash", second, "b")["permissionDecision"], "ask")
        self.hook("PostToolUse", "claude-1", tool_name="Bash", tool_input=first, tool_use_id="a")
        (record,) = self.command("approvals")
        self.assertEqual((record["decision"], record["action"]), ("approved", "delete"))
        self.assertEqual(self.ask("Bash", {"command": "rm -rf src"}, "c")["permissionDecision"], "ask")

    def test_an_explicit_decision_still_holds_everything_else(self):
        self.permission_mode = "bypassPermissions"  # no prompt reaches a person
        self.prompt("Configure the client")
        self.assertIsNotNone(self.edit_file(".claude/settings.json", "{}")[0])
        denied, _ = self.edit_file("notes.md", "x\n")
        self.assertIn("atipspec task approve|changes|redirect|scope|reject", denied)
        (task,) = self.tasks()
        # Pausing and resuming its own task is not a way around the person either.
        self.mcp("checkpoint", {"key": task["id"]})
        self.assertEqual(self.mcp("resume", {"key": task["id"]})["status"], "waiting_approval")
        self.assertIsNotNone(self.edit_file("notes.md", "x\n")[0])
        self.assertIsNotNone(self.edit_file(".claude/settings.json", "{}")[0])
        self.person("reject", key=task["id"], approver="alice")
        self.mcp("checkpoint", {"key": task["id"]})
        self.assertEqual(self.mcp("resume", {"key": task["id"]})["status"], "blocked")
        self.assertIn("rejected", self.edit_file("notes.md", "x\n")[0])

    def test_an_authorized_deletion_can_be_verified_and_another_cannot(self):
        for name in ("old.py", "other.py"):
            self.write(name, "x = 1\n")
        self.command("index")
        self.prompt("Remove old.py")
        command = {"command": "rm old.py"}
        self.assertEqual(self.ask("Bash", command)["permissionDecision"], "ask")
        (self.root / "old.py").unlink()
        self.hook("PostToolUse", "claude-1", tool_name="Bash", tool_input=command, tool_use_id="q1")
        (task,) = self.tasks()
        self.assertEqual(task["files"], ["file:root:old.py"])
        self.shell("./generate", run=lambda: (self.root / "other.py").unlink())
        failures = " ".join(self.command("finish", key=task["execution"])["failures"])
        self.assertIn("other.py", failures)
        self.assertNotIn("old.py", failures)
        self.write("other.py", "x = 1\n")
        receipt = self.command("finish", key=task["execution"])
        self.assertEqual(receipt["result"], "passed", receipt["failures"])


class SeparateProcesses(Clients):
    """Hooks and MCP servers in their own processes on one SQLite workspace, as clients run them."""

    def server(self, *calls):
        requests = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}}]
        requests += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
                     for i, (n, a) in enumerate(calls)]
        done = subprocess.run([sys.executable, "-c", SERVER, str(self.root)], cwd=ROOT, text=True, encoding="utf-8",
                              input="".join(json.dumps(r) + "\n" for r in requests), capture_output=True, check=True)
        results = [json.loads(line)["result"] for line in done.stdout.splitlines()][1:]
        return [(r["isError"], r["content"][0]["text"]) for r in results]

    def hook_process(self, event, session, name, **fields):
        payload = {"session_id": session, "hook_event_name": event, "cwd": str(self.root),
                   "permission_mode": "default", **fields}
        done = subprocess.run([sys.executable, "-m", "atipspec", "hook", name, "--root", str(self.root)],
                              cwd=ROOT, text=True, encoding="utf-8", input=json.dumps(payload), capture_output=True,
                              check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_the_server_reads_and_writes_utf_8_whatever_the_system_uses(self):
        requests = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search", "arguments": {"query": "→ año"}}}]
        self.write(".atipspec/decisions/year.md", "---\nstatus: accepted\n---\n# El año → 2027\n")
        done = subprocess.run([sys.executable, "-m", "atipspec", "workspace", "--root", str(self.root), "mcp"], cwd=ROOT, check=True, capture_output=True,
                              input="".join(json.dumps(r, ensure_ascii=False) + "\n" for r in requests).encode("utf-8"),
                              env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
        self.assertIn("El año → 2027", json.loads(done.stdout.decode("utf-8").splitlines()[1])["result"]["content"][0]["text"])

    def remote(self, op, args, session, name):
        call = {"tool_name": f"mcp__atipspec__{op}", "tool_input": args, "tool_use_id": self.call_id()}
        self.hook_process("PreToolUse", session, name, **call)
        ((error, text),) = self.server((op, args))
        self.hook_process("PostToolUse", session, name, **call)
        return error, text

    def test_handoff_between_real_processes(self):
        self.hook_process("UserPromptSubmit", "claude-1", "claude", prompt=REQUEST, prompt_id="p1")
        call = {"tool_name": "Write", "tool_input": {"file_path": "permissions-demo/permissions.py"},
                "tool_use_id": "w1"}
        self.assertNotIn("deny", str(self.hook_process("PreToolUse", "claude-1", "claude", **call)))
        self.write("permissions-demo/permissions.py", "def add_permission(): ...\n")
        self.hook_process("PostToolUse", "claude-1", "claude", **call)
        (task,) = self.tasks()
        error, text = self.remote("checkpoint", {"key": task["id"], "pending": ["remove_permission", "tests"]},
                                  "claude-1", "claude")
        self.assertFalse(error, text)
        error, text = self.remote("resume", {"key": task["id"]}, "codex-1", "codex")
        self.assertFalse(error, text)
        resumed = json.loads(text)
        self.assertEqual((resumed["provider"], resumed["session"]), ("codex", "codex-1"))
        self.assertEqual(resumed["pending"], ["remove_permission", "tests"])
        self.assertIn("otra para eliminarlos", str(resumed["requests"]))
        self.assertEqual({a["session"] for a in self.command("agents")}, {"claude-1", "codex-1"})

    def test_two_clients_read_at_the_same_time(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        reads = [("status", {}), ("search", {"query": "area"}), ("tasks", {}), ("context", {"goal": "area module"})]
        with ThreadPoolExecutor(4) as pool:
            for answers in pool.map(lambda _: self.server(*reads), range(4)):
                self.assertEqual([error for error, _ in answers], [False] * len(reads), answers)
        self.assertEqual(self.tasks(), [])


class TwoClients(Clients):
    def test_the_whole_permissions_demo_keeps_one_task_and_every_requirement(self):
        """The manual scenario from start to end: Claude starts, Codex continues, Claude closes it."""
        self.prompt(REQUEST)
        self.edit_file("permissions-demo/permissions.py", "def add_permission(p, u, x):\n    return {**p, u: [x]}\n")
        (task,) = self.tasks()
        pending = ["Implementar remove_permission", "Escribir las pruebas unitarias"]
        self.mcp("checkpoint", {"key": task["id"], "pending": pending})

        self.prompt("Recupera la última tarea pendiente. Todavía no modifiques nada.", "codex-1", "codex")
        self.mcp("show", {"key": task["id"]}, "codex-1", "codex")
        self.assertEqual(self.tasks("codex-1"), [])
        self.prompt("Continúa la implementación", "codex-1", "codex")
        self.assertEqual(self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")["pending"], pending)
        self.assertIsNone(self.edit_file(
            "permissions-demo/permissions.py",
            "def add_permission(p, u, x):\n    return {**p, u: [x]}\n\n\n"
            "def remove_permission(p, u, x):\n    return {**p, u: []}\n", "codex-1", "codex")[0])
        self.mcp("checkpoint", {"key": task["id"], "pending": pending[1:]}, "codex-1", "codex")

        self.prompt("Termina el trabajo")
        resumed = self.mcp("resume", {"key": task["id"]})
        self.assertEqual((resumed["session"], resumed["pending"]), ("claude-1", pending[1:]))
        self.assertIn("otra para eliminarlos", str(resumed["requests"]))
        self.edit_file("permissions-demo/test_permissions.py",
                       "import unittest\nfrom permissions import add_permission, remove_permission\n\n\n"
                       "class P(unittest.TestCase):\n    def test_both(self):\n"
                       "        self.assertEqual(remove_permission(add_permission({}, 'u', 'r'), 'u', 'r'), {'u': []})\n")
        (task,) = self.tasks()
        self.assertEqual(task["files"], [PERMISSIONS, PERMISSIONS_TEST])
        self.assertEqual([(h["from"], h["to"]) for h in task["handoffs"]],
                         [("claude:claude-1", "codex:codex-1"), ("codex:codex-1", "claude:claude-1")])
        report = TechnicalVerification.runner(self, "permissions-demo", "permissions")
        self.command("finish", key=task["execution"], reports=[report])
        self.assertEqual(self.tasks()[0]["status"], "waiting_approval")  # permissions are HIGH
        self.person("approve", key=task["id"][:12], approver="alice")
        receipt = self.command("finish", key=task["execution"], reports=[report])
        self.assertEqual(receipt["result"], "passed", receipt["failures"])
        self.assertIn("otra para eliminarlos", receipt["execution"]["requests"][0])
        self.assertEqual(self.topics("file.attributed", "file.unattributed"), [])

    def test_two_clients_on_different_files_finish_independently(self):
        for name in ("a", "b"):
            self.write(f"{name}.py", "x = 1\n")
        self.command("index")
        clients = (("claude-1", "claude", "a.py"), ("codex-1", "codex", "b.py"))
        for session, name, _ in clients:
            self.prompt("Change " + session, session, name)
        for number in (2, 3):
            for session, name, path in clients:
                self.assertIsNone(self.edit_file(path, f"x = {number}\n", session, name)[0])
                self.shell("pytest -q", session, name)
        for session, _, path in clients:
            (task,) = self.tasks(session)
            self.assertEqual(task["files"], ["file:root:" + path])
            receipt = self.command("finish", key=task["execution"])
            self.assertEqual((receipt["result"], receipt["execution"]["changed"]), ("passed", ["file:root:" + path]))

    def test_a_failed_recovery_changes_nothing_and_can_be_repeated(self):
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 1\n")
        (task,) = self.tasks()
        self.mcp("checkpoint", {"key": task["id"], "pending": ["docs"]})
        self.write("area.py", "changed by a person\n")
        self.prompt("Recupera", "codex-1", "codex")
        for _ in range(2):
            with self.assertRaisesRegex(AtipSpecError, "Stale checkpoint"):
                self.mcp("resume", {"key": task["id"]}, "codex-1", "codex")
        state = self.tasks()[0]
        self.assertEqual((state["status"], state["session"]), ("interrupted", "claude-1"))
        resumed = self.command("resume", key=task["id"], client="codex", session="codex-1", reconcile=True)
        self.assertEqual(resumed["pending"], ["docs"])
