"""The daily flow, as a person lives it through a client: specification, tests first, review, validation.

Everything goes through the simulated hooks and the CLI. The tests of the example project really run."""

import contextlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec import gitrepo
from atipspec.cli import main
from atipspec.harness import approvals, clients, dashboard, integrations, records, specs
from atipspec.harness.quality import checks, report_time
from atipspec.harness.store import connect, transaction
from atipspec.junit import covers, unloadable
from atipspec.project import Project
from atipspec.trust import digest
from tests.enterprise_workspace import enterprise
from tests.helpers import passing, remove_tree
from tests.test_active_task import MARKERS
from tests.test_risk_and_approval import PLAIN, Terminal, git_in
from tests.test_stabilization import Clients

ROOT = Path(__file__).resolve().parents[1]
REPORT = ".atipspec/tmp/junit.xml"
SPEC = ".atipspec/specs/notes.md"
VARIABLE = {"claude": "CLAUDE_CODE_SESSION_ID", "codex": "CODEX_THREAD_ID"}

NOTES = """---
capability: notes
---

# Notes

## Goal

People find a note by its text.

## Out of scope

Fuzzy search.

## Where it fits

`notes.py`, used by the command line. It changes no contract.

## Risks

Slow with many notes.

## Requirements

### REQ-001: Search

- AC-001: search returns the notes that contain the text
  - Test: tests/test_notes.py::Notes::test_finds
  - Code: notes.py
- AC-002: an empty text returns nothing
  - Test: tests/test_notes.py::Notes::test_empty
  - Code: notes.py
"""
TESTS = """import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import notes


class Notes(unittest.TestCase):
    def test_finds(self):
        self.assertEqual(notes.search(["tea", "milk"], "te"), ["tea"])

    def test_empty(self):
        self.assertEqual(notes.search(["tea"], ""), [])
"""
CODE = """def add(notes, text):
    return [*notes, text]


def search(notes, text):
    return [n for n in notes if text and text in n]
"""
THIRD = """
    def test_case(self):
        self.assertEqual(notes.search(["Tea"], "tea"), ["Tea"])
"""


class Daily(Clients):
    def setUp(self):
        super().setUp()
        self.assertFalse(self.root.is_relative_to(ROOT))
        self.git("init", "-q", "-b", "main")
        self.write("notes.py", "def add(notes, text):\n    return [*notes, text]\n")
        self.write("README.md", "# Notes\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.command("index")
        self.hook("SessionStart", "claude-1", source="startup")

    def git(self, *args):
        return git_in(self.root, *args)

    def cli_as(self, argv, session=None, name="claude", *, person=False):
        """The CLI in a process of this session, or of a person at a terminal."""
        out = io.StringIO()
        env = {} if person or not session else {VARIABLE[name]: session}
        with patch.dict(os.environ, env), patch("sys.stdin", Terminal() if person else io.StringIO()), \
                patch("atipspec.harness.approvals.agent_marker", return_value=None if person else "CLAUDECODE"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            for marker in MARKERS:
                if marker not in env:
                    os.environ.pop(marker, None)
            with contextlib.chdir(self.root):
                code = main(list(argv))
        return code, out.getvalue()

    def agent(self, *argv, session="claude-1", name="claude", yes=False):
        """The agent runs a command of AtipSpec. ``yes``: the client asks the person and they let it run."""
        call = {"tool_name": "Bash", "tool_input": {"command": "atipspec " + " ".join(
            f"'{a}'" if " " in a else a for a in argv)}, "tool_use_id": self.call_id()}
        reply = self.hook("PreToolUse", session, name, **call)
        decision = reply.get("hookSpecificOutput", {})
        if decision.get("permissionDecision") == "deny" or decision.get("permissionDecision") == "ask" and not yes:
            return decision["permissionDecision"], decision["permissionDecisionReason"]
        self.assertEqual(bool(yes), decision.get("permissionDecision") == "ask", reply)
        code, text = self.cli_as(argv, session, name)
        if code == 0 or name == "codex":  # Claude Code reports only the calls that end well
            self.hook("PostToolUse", session, name, **call, tool_response=text)
        return code, text

    def edit(self, path, content, session="claude-1", name="claude", yes=False):
        """Returns what the person is asked, or why it is denied, or None when it simply runs."""
        if name == "codex":
            return self.edit_file(path, content, session, name)[0]
        call = {"tool_name": "Edit", "tool_input": {"file_path": path, "new_string": content}, "tool_use_id": self.call_id()}
        decision = self.hook("PreToolUse", session, name, **call).get("hookSpecificOutput", {})
        asked = decision.get("permissionDecision")
        if yes:
            self.assertEqual(asked, "ask", decision)
        if not asked or yes:
            self.write(path, content)
            self.hook("PostToolUse", session, name, **call)
        return decision.get("permissionDecisionReason") if asked else None

    def run_tests(self, session="claude-1", name="claude", folder="tests", report=REPORT, *, authorize=False):
        """The agent runs the tests of the project, for real, with a JUnit report."""
        call = {"tool_name": "Bash", "tool_input": {"command": f"python3 -m pytest {folder} --junitxml {report}"},
                "tool_use_id": self.call_id()}
        reply = self.hook("PreToolUse", session, name, **call)
        if authorize:
            self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "ask")
            self.assertIn("pytest", reply["hookSpecificOutput"]["permissionDecisionReason"])
        else:
            self.assertNotIn("permissionDecision", str(reply))
        done = subprocess.run([sys.executable, "-B", "-P", "-m", "tests.junit_runner", str(self.root / folder), str(self.root / report)],
                              cwd=self.root, env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)
        self.assertTrue((self.root / report).is_file(), done.stderr)
        if done.returncode == 0 or name == "codex":
            self.hook("PostToolUse", session, name, **call)
        return done.returncode == 0

    def finish(self, session="claude-1", name="claude", *more):
        return self.agent("finish", "--report", REPORT, *more, session=session, name=name)

    def review(self, session="claude-1", name="claude", security=False):
        """The agent asks for the packet, a new agent reads it and finds nothing. Returns the packet."""
        kind = ["--security"] if security else []
        code, text = self.agent("review", "--task", *kind, session=session, name=name)
        self.assertEqual(code, 0, text)
        packet = (self.root / re.search(r"\.atipspec/tmp/\S+\.md", text)[0]).read_text(encoding="utf-8")
        code, text = self.agent("review", "--task", *kind, "--passed", session=session, name=name)
        self.assertEqual(code, 0, text)
        return packet

    def current(self, session="claude-1"):
        return self.command("show", key=self.tasks(session)[0]["id"])

    def questions(self):
        return len(self.topics("approval.requested"))

    def feature(self, session="claude-1"):
        """Specification, agreement, tests that fail and code that makes them pass."""
        self.prompt("Let people search their notes", session)
        self.assertIsNone(self.edit(SPEC, NOTES, session))
        asked = self.edit("tests/test_notes.py", TESTS, session, yes=True)
        self.assertFalse(self.run_tests(session))
        self.assertIsNone(self.edit("notes.py", CODE, session))
        self.assertTrue(self.run_tests(session))
        return asked

    def delivered(self):
        """The feature of the specification is finished and committed."""
        self.feature()
        self.review()
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "search")

    def test_a_small_change_needs_no_person(self):
        self.prompt("Fix the title of the readme")
        self.assertIsNone(self.edit("README.md", "# My notes\n"))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertIn("nothing left to verify", text)
        self.assertEqual(self.questions(), 0)
        for word in ("pecification", "review", "test first", "criterion"):
            self.assertNotIn(word, text)
        self.assertEqual(self.current()["stage"], "done")

    def test_a_feature_shows_its_spec_once_and_runs_to_the_end(self):
        self.prompt("Let people search their notes")
        self.assertIsNone(self.edit(SPEC, NOTES))
        self.assertEqual(self.current()["stage"], "specification")
        self.assertEqual(self.questions(), 0)  # writing it asks nothing
        asked = self.edit("tests/test_notes.py", TESTS)
        for shown in (SPEC, "+ AC-001: search returns the notes that contain the text", "+ AC-002", "People find a note"):
            self.assertIn(shown, asked)
        self.assertFalse((self.root / "tests/test_notes.py").exists())  # no code before the person agrees
        self.edit("tests/test_notes.py", TESTS, yes=True)
        self.assertEqual(self.current()["stage"], "implementation")
        # What explains it can change. What was agreed cannot, without asking again.
        self.assertIsNone(self.edit(SPEC, NOTES.replace("Slow with many notes.", "Slow with 100,000 notes.")))
        self.assertFalse(self.run_tests())
        self.assertIsNone(self.edit("notes.py", CODE))
        self.assertTrue(self.run_tests())
        self.hook("Stop", "claude-1", stop_hook_active=False)
        self.assertEqual(self.current()["stage"], "review")
        code, text = self.finish()
        self.assertNotEqual(code, 0)
        self.assertIn("review --task", text)
        packet = self.review()
        for given in ("AC-001: search returns", "+def search(notes, text):"):
            self.assertIn(given, packet)
        self.assertNotIn("Let people search their notes", packet)  # the specification, not the conversation
        self.assertEqual(self.current()["stage"], "validation")
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.assertIn("stage done", text)
        self.assertEqual(self.current()["stage"], "done")
        self.assertEqual([a["decision"] for a in self.command("approvals")], ["approved"])

        # Another change of the criteria is another question, and only shows the difference.
        self.prompt("Make the search ignore case")
        self.edit(SPEC, NOTES.replace("contain the text", "contain the text, whatever its case"))
        asked = self.edit("notes.py", CODE.replace("text in n]", "text.lower() in n.lower()]"))
        self.assertIn("~ AC-001: search returns the notes that contain the text, whatever its case", asked)
        self.assertNotIn("AC-002", asked)

    def test_each_criterion_has_a_test_that_failed_first(self):
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        self.edit("tests/test_notes.py", TESTS.split("\n    def test_empty")[0] + "\n", yes=True)
        self.assertFalse(self.run_tests())
        self.edit("notes.py", CODE)
        self.edit("tests/test_notes.py", TESTS)  # the second test comes after the code: it never failed
        self.assertTrue(self.run_tests())
        self.review()
        code, text = self.finish()
        self.assertNotEqual(code, 0)
        failed = " ".join(self.current()["reason"].split())
        self.assertRegex(failed, r"AC-002.*before")
        self.assertNotIn("AC-001", failed)
        self.assertRegex(text, r"AC-002.*atipspec approve --no-tdd \w+")
        # Without the code it fails, and with it back it passes: that is what was missing.
        self.edit("notes.py", CODE.replace("if text and", "if"))
        self.assertFalse(self.run_tests())
        self.edit("notes.py", CODE)
        self.assertTrue(self.run_tests())
        self.assertEqual(self.finish()[0], 0)

        # A criterion that names no test, or one that does not pass, is said with its ID.
        self.prompt("Notes can also be counted")
        self.edit(SPEC, NOTES + "- AC-003: the notes are counted\n")
        self.edit("notes.py", CODE + "\n\ndef count(notes):\n    return len(notes)\n", yes=True)
        self.run_tests()
        self.finish()
        self.assertRegex(self.current()["reason"], r"AC-003.*names no test")

    def test_the_person_can_turn_tdd_off(self):
        self.prompt("Let people search their notes. No tests first this time")
        self.edit(SPEC, NOTES)
        self.edit("notes.py", CODE, yes=True)
        self.edit("tests/test_notes.py", TESTS)
        self.assertTrue(self.run_tests())
        self.review()
        code, _ = self.finish()
        self.assertNotEqual(code, 0)
        key = self.current()["id"][:12]
        # The agent cannot do it alone: the client asks, and without a yes nothing changes.
        said, asked = self.agent("approve", "--no-tdd", key)
        self.assertEqual(said, "ask")
        self.assertIn("tests that fail first", asked)
        self.assertNotEqual(self.finish()[0], 0)
        self.permission_mode = "bypassPermissions"
        self.assertEqual(self.agent("approve", "--no-tdd", key)[0], "deny")
        self.permission_mode = "default"
        self.assertNotEqual(self.finish()[0], 0)
        self.assertEqual(self.agent("approve", "--no-tdd", key, yes=True)[0], 0)
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        # In the configuration, for every task: the file is protected, so the person writes it.
        config = (self.root / ".atipspec/workspace.json").read_text(encoding="utf-8")
        self.prompt("Turn tests first off for this project")
        self.assertIsNotNone(self.edit(".atipspec/workspace.json", config.replace("{", '{"tdd": false,', 1)))
        self.assertEqual((self.root / ".atipspec/workspace.json").read_text(encoding="utf-8"), config)
        self.write(".atipspec/workspace.json", config.replace("{", '{"tdd": false,', 1))
        self.ws = type(self.ws).load(self.root)
        self.prompt("Search ignores case", "claude-2")
        spec = NOTES + "- AC-003: search ignores case\n  - Test: tests/test_notes.py::Notes::test_case\n"
        self.edit(SPEC, spec, "claude-2")
        self.edit("notes.py", CODE.replace("text in n]", "text.lower() in n.lower()]"), "claude-2", yes=True)
        self.edit("tests/test_notes.py", TESTS + THIRD, "claude-2")
        self.assertTrue(self.run_tests("claude-2"))
        self.review("claude-2")
        code, text = self.finish("claude-2")
        self.assertEqual(code, 0, text)

    def test_a_security_sensitive_change_needs_a_security_review(self):
        self.write("auth/access.py", "def may_edit(user):\n    return user.role == 'admin'\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "access")
        self.command("index")
        self.feature()
        self.edit("auth/access.py", "def may_edit(user):\n    return user.role in ('admin', 'editor')\n")
        self.assertTrue(self.run_tests())
        packet = self.review()
        self.assertNotIn("Security", packet)
        code, text = self.finish()
        self.assertNotEqual(code, 0)
        self.assertRegex(self.current()["reason"], r"review --task \w+ --security")
        self.assertEqual(self.current()["stage"], "review")
        self.assertIsNone(self.current()["approval"] if (self.current()["approval"] or {}).get("status") == "pending" else None)
        self.assertIn("Security", self.review(security=True))
        self.finish()
        # Only then the person decides, once, on the change of access.
        self.assertEqual(self.current()["status"], "waiting_approval")
        self.assertEqual(self.agent("approve", self.current()["id"][:12], yes=True)[0], 0)
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        # Without a specification, whoever decides is told that nobody reviewed its security.
        self.prompt("Viewers may edit too")
        self.edit("auth/access.py", "def may_edit(user):\n    return user.role in ('admin', 'editor', 'viewer')\n")
        self.run_tests()
        self.finish()
        self.assertIn("no security review", self.current()["approval"]["brief"])

    def test_review_findings_reopen_the_work(self):
        self.feature()
        self.hook("Stop", "claude-1", stop_hook_active=False)
        self.agent("review", "--task")
        code, text = self.agent("review", "--task", "--finding", "notes.py:6 a note that is None breaks the search")
        self.assertEqual(code, 0, text)
        task = self.current()
        self.assertEqual((task["status"], task["stage"]), ("in_progress", "implementation"))
        self.assertIn("a note that is None breaks the search", " ".join(task["pending"]))
        self.assertRegex(self.agent("task", "show")[1], r"Next +fix notes.py:6 a note that is None")
        self.assertNotEqual(self.finish()[0], 0)
        # Saying that it passes changes nothing while the code is the same one, unless it says why.
        self.assertNotEqual(self.agent("review", "--task", "--passed")[0], 0)
        self.edit("notes.py", CODE.replace("if text and", "if n and text and"))
        self.assertTrue(self.run_tests())
        self.finish()
        self.assertIn("changed after its review", self.current()["reason"])
        self.review()
        code, text = self.finish()
        self.assertEqual(code, 0, text)

        self.prompt("Search from the end")
        self.edit(SPEC, NOTES.replace("contain the text", "contain the text, newest first"))
        self.edit("tests/test_notes.py", TESTS.replace('"milk"], "te"), ["tea"]', '"tean"], "te"), ["tean", "tea"]'), yes=True)
        self.assertFalse(self.run_tests())
        self.edit("notes.py", CODE.replace("in notes if", "in reversed(notes) if"))
        self.assertTrue(self.run_tests())
        self.review()
        # A minor note is recorded and stops nothing.
        self.assertEqual(self.agent("review", "--task", "--minor", "notes.py:6 a longer name reads better")[0], 0)
        self.assertEqual(self.current()["stage"], "validation")

    def test_codex_continues_what_claude_left(self):
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        self.edit("tests/test_notes.py", TESTS, yes=True)
        self.assertFalse(self.run_tests())
        self.hook("Stop", "claude-1", stop_hook_active=False)
        code, text = self.agent("checkpoint", "--pending", "write search in notes.py")
        self.assertEqual(code, 0, text)
        task = self.current()
        self.assertEqual(self.cli_as(["resume", "--client", "codex"], person=True)[0], 0)
        self.hook("SessionStart", "codex-1", "codex", source="startup")
        self.prompt("Go on with the search", "codex-1", "codex")
        call = {"tool_name": "apply_patch", "tool_input": {"command": "*** Begin Patch\n*** Update File: notes.py\n*** End Patch"},
                "tool_use_id": self.call_id()}
        said = str(self.hook("PreToolUse", "codex-1", "codex", **call))
        for known in (task["id"], SPEC, "agreed", "write search in notes.py", "Let people search their notes"):
            self.assertIn(known, said)
        self.write("notes.py", CODE)
        self.hook("PostToolUse", "codex-1", "codex", **call)
        self.assertEqual([t["id"] for t in self.tasks()], [task["id"]])  # the same task, in the hands of Codex
        self.assertTrue(self.run_tests("codex-1", "codex"))
        code, text = self.finish("codex-1", "codex")
        self.assertNotEqual(code, 0)
        self.assertRegex(self.current("codex-1")["reason"], r"^Nobody reviewed")  # and nothing else: the failure Claude saw counts
        self.review("codex-1", "codex")
        code, text = self.finish("codex-1", "codex")
        self.assertEqual(code, 0, text)
        self.assertEqual(sum(a["decision"] == "approved" for a in self.command("approvals")), 1)

    def test_a_question_that_codex_refuses_leaves_the_work_open(self):
        with patch.object(integrations, "detect", return_value=clients.Detection(True, "9.9.9", clients.State.SUPPORTED)):
            self.assertTrue(integrations.connect_project(self.ws, "codex", probe=True)["ok"])
        codex = ("codex-1", "codex")
        self.hook("SessionStart", *codex, source="startup")

        def ask(*argv, run):
            call = {"tool_name": "Bash", "tool_input": {"command": " ".join(("atipspec", *argv))}, "tool_use_id": self.call_id()}
            said = str(self.hook("PreToolUse", *codex, **call))
            if run:
                code, text = self.cli_as(argv, *codex)
                self.assertEqual(code, 0, text)
                self.hook("PostToolUse", *codex, **call, tool_response=text)
            return said

        self.prompt("Let people search their notes", *codex)
        both = f"*** Begin Patch\n*** Add File: {SPEC}\n*** Update File: notes.py\n*** End Patch"
        self.assertIn("in a patch of its own", str(self.hook(
            "PreToolUse", *codex, tool_name="apply_patch", tool_input={"command": both}, tool_use_id=self.call_id())))
        self.assertIsNone(self.edit(SPEC, NOTES, *codex))
        self.assertIn("+ AC-001: search returns the notes that contain the text", self.edit("notes.py", CODE, *codex))
        key = self.current("codex-1")["id"][:12]
        both = ask("approve", "--no-tdd", key, run=False)  # one question says both, and it is refused
        for said in ("agree the specification", "tests that fail first", "+ AC-001: search returns the notes that"):
            self.assertIn(said, both)
        self.assertIsNone(self.edit(SPEC, NOTES.replace("contain the text", "contain it"), *codex))  # the person wants another thing
        self.assertIn("+ AC-001: search returns the notes that contain it", self.edit("notes.py", CODE, *codex))
        ask("approve", key, run=True)
        self.assertIsNone(self.edit("notes.py", CODE, *codex))
        # Codex may remember its answer to a command: the second time it is told another spelling.
        said = r"Run exactly: atipspec approve --no-tdd (\w+)"
        again = re.search(said, ask("approve", "--no-tdd", key, run=False))[1]
        self.assertIn("tests that fail first", ask("approve", "--no-tdd", again, run=False))  # refused: it never runs
        self.assertIsNone(self.edit("notes.py", CODE + "\n", *codex))
        self.assertNotEqual(self.current("codex-1").get("tdd"), False)
        again = re.search(said, ask("approve", "--no-tdd", again, run=False))[1]
        ask("approve", "--no-tdd", again, run=True)
        self.assertIs(self.current("codex-1")["tdd"], False)

    def test_everything_works_without_mcp(self):
        with patch("atipspec.harness.mcp.call", side_effect=AssertionError("no MCP")):
            texts = [str(self.hook("SessionStart", "claude-1", source="startup"))]
            self.feature()
            self.agent("checkpoint", "--pending", "review it")
            texts.append(str(self.hook("SessionStart", "claude-1", source="startup")))
            texts.append(self.edit("notes.py", CODE + "\n"))
            self.assertEqual(self.agent("resume")[0], 0)
            texts.append(str(self.prompt("Go on")))
            self.agent("review", "--task", "--finding", "notes.py:1 no docstring")
            self.edit("notes.py", '"""Notes."""\n' + CODE)
            self.run_tests()
            self.review()
            code, text = self.finish()
            self.assertEqual(code, 0, text)
        for said in texts:
            self.assertNotIn(" tool", said)  # nothing sends the agent to a tool it may not have
        self.assertIn("atipspec resume", texts[1])

    def test_a_contract_change_names_the_other_repositories(self):
        self.root = self.root / "company"
        self.ws = enterprise(self.root)
        self.command("index")
        spec = NOTES.replace("notes", "roles").replace("It changes no contract.", "Contract `mem:roles` gains a role.").replace(
            "- AC-001: search returns the roles that contain the text", "- AC-001: a user can be an auditor").split("- AC-002")[0]
        spec = spec.replace("tests/test_roles.py::Notes::test_finds", "test_access.py::Access::test_auditor").replace("roles.py", "access.py")
        self.prompt("Add the auditor role")
        self.assertIsNone(self.edit("identity-service/.atipspec/specs/roles.md", spec))
        tests = (self.root / "identity-service/test_access.py").read_text(encoding="utf-8")
        asked = self.edit("identity-service/test_access.py", tests + (
            "    def test_auditor(self):\n        self.assertIn('audit', roles('auditor'))\n"), yes=True)
        self.assertRegex(asked, r"mem:roles is used by customer-service, frontend")
        self.assertIn("separately", asked)
        self.run_tests(folder="identity-service")
        self.edit("identity-service/access.py", "def roles(user_id):\n    if user_id == 'auditor':\n        return ['read', 'write', 'audit']\n"
                  "    return ['read', 'write'] if user_id else []\n")
        self.assertTrue(self.run_tests(folder="identity-service"))
        self.review()
        self.review(security=True)
        code, text = self.finish()  # nobody is asked about the tests: what they held before the question about the page is known
        self.assertEqual(code, 0, text)
        self.assertIn("mem:roles is used by customer-service, frontend", text)
        self.assertEqual(self.current()["repositories"], ["identity-service"])  # nothing was changed in them

    def test_the_spec_says_where_the_change_fits(self):
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES.replace("## Where it fits\n\n`notes.py`, used by the command line. It changes no contract.\n\n", "")
                  .replace("Slow with many notes.", "TBD"))
        denied = self.edit("tests/test_notes.py", TESTS)
        self.assertIn("where it fits", denied)
        self.assertIn("risks", denied)
        self.assertNotIn("out of scope", denied)
        self.edit(SPEC, NOTES + "- AC-NOTES-1: notes are sorted\n")  # never left out in silence
        self.assertIn("AC-NOTES-1", self.edit("tests/test_notes.py", TESTS))
        self.assertEqual(self.questions(), 0)  # nobody is asked about half a page
        self.edit(SPEC, NOTES)
        asked = self.edit("tests/test_notes.py", TESTS)
        self.assertRegex(asked, r"Where it fits: `notes.py`, used by the command line")
        # In the languages of the documentation too.
        spanish = NOTES
        for english, own in (("Goal", "Objetivo"), ("Out of scope", "Fuera de alcance"), ("Where it fits", "Dónde encaja"), ("Risks", "Riesgos")):
            spanish = spanish.replace(f"## {english}", f"## {own}")
        self.edit(SPEC, spanish)
        self.assertIn("AC-001", self.edit("tests/test_notes.py", TESTS))
        # The file and what covers it are one question away, without reading the specification.
        self.edit("tests/test_notes.py", TESTS, yes=True)
        self.assertIn(SPEC, self.agent("impact", "notes.py")[1])

    def test_the_person_can_ask_to_approve_everything(self):
        path = self.root / ".atipspec/workspace.json"
        path.write_text(path.read_text(encoding="utf-8").replace("{", '{"approvals": "all",', 1), encoding="utf-8")
        self.ws = type(self.ws).load(self.root)
        self.prompt("Fix the title of the readme")
        self.assertIn("asks before every change", self.edit("README.md", "# My notes\n"))
        self.edit("README.md", "# My notes\n", yes=True)
        self.assertEqual(self.agent("finish")[0], 0)
        # A feature is still one question: the specification, with the permission to do the task.
        asked = self.feature()
        self.assertIn("every task", asked)
        self.assertIn("+ AC-001", asked)
        self.review()
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.assertEqual(sum(a["decision"] == "approved" for a in self.command("approvals")), 2)

    def test_a_change_updates_the_spec_of_its_capability(self):
        self.delivered()
        self.prompt("Search must ignore case")
        spec = NOTES + "- AC-003: search ignores case\n  - Test: tests/test_notes.py::Notes::test_case\n  - Code: notes.py\n"
        self.assertIsNone(self.edit(SPEC, spec))
        asked = self.edit("tests/test_notes.py", TESTS + THIRD, yes=True)
        self.assertIn("+ AC-003: search ignores case", asked)
        self.assertNotIn("AC-001", asked)
        self.assertFalse(self.run_tests())
        self.edit("notes.py", CODE.replace("text in n]", "text.lower() in n.lower()]"))
        self.assertTrue(self.run_tests())
        self.review()
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.assertNotIn("Specs", text)  # it changed with its code: nothing to report
        self.assertEqual([p.name for p in (self.root / ".atipspec/specs").iterdir()], ["notes.md"])
        self.assertEqual(sorted(self.git("diff", "--name-only", "HEAD").split()), [SPEC, "notes.py", "tests/test_notes.py"])
        # Taking a criterion away is a change that the person agrees too.
        self.prompt("Drop the empty text")
        self.edit(SPEC, spec.replace(NOTES[NOTES.index("- AC-002"):], ""))
        self.assertIn("- AC-002", self.edit("notes.py", CODE))

    def test_a_spec_without_its_code_or_tests_is_reported(self):
        with patch(f"{__name__}.NOTES", NOTES[:-1] + "#search\n"):  # AC-002 names the function
            self.delivered()
        self.write(".atipspec/specs/export.md", NOTES.replace("notes", "export").replace("Notes", "Export"))
        self.command("index")
        self.prompt("Rename the function")
        self.edit("notes.py", CODE.replace("def search", "def find"))
        self.edit("tests/test_notes.py", TESTS.replace("notes.search", "notes.find"))
        self.assertTrue(self.run_tests())
        code, text = self.finish()
        self.assertEqual(code, 0, text)  # a warning, never a stop
        self.assertRegex(text, r"Specs .*notes\.md.*AC-002 lost notes.py#search")
        self.assertIn("update it or retire it", text)
        # The code changed and the specification did not.
        self.prompt("Tidy the search")
        self.edit("notes.py", CODE.replace("n for n", "note for note").replace("in n]", "in note]"))
        self.edit("tests/test_notes.py", TESTS)
        self.assertTrue(self.run_tests())
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r"Specs .*notes.py changed and it did not")
        # Without its test, the warning names it, besides what already stops a removed test.
        self.prompt("Rename the test")
        self.edit("tests/test_notes.py", TESTS.replace("test_empty", "test_blank"))
        self.assertTrue(self.run_tests())
        self.assertRegex(self.finish()[1], r"Specs .*AC-002 lost tests/test_notes.py::Notes::test_empty")
        # The old ones that no code or test answers for, in the usual status.
        code, text = self.cli_as(["workspace", "status"])
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r"Specs .*export")
        self.assertNotRegex(text, r"answers for: .*notes")
        self.assertRegex(text, r"Specs +\.atipspec/specs/notes\.md: AC-002 lost tests/test_notes\.py::Notes::test_empty")
        self.assertTrue((self.root / ".atipspec/specs/export.md").is_file())
        # Nothing deletes one without a person.
        self.assertEqual(self.shell("rm .atipspec/specs/export.md")[1], None)

    def test_to_delete_a_specification_is_one_question(self):
        self.delivered()
        before = self.questions()
        self.prompt("Delete the specification of the search")
        call = {"tool_name": "Bash", "tool_input": {"command": f"rm {SPEC}"}, "tool_use_id": self.call_id()}
        decision = self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "ask")
        self.assertIn(f"delete by running: rm {SPEC}", decision["permissionDecisionReason"])
        (self.root / SPEC).unlink()
        self.hook("PostToolUse", "claude-1", **call)
        self.review()
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.questions() - before, 1)

    def test_replaced_specs_stay_out_of_the_context(self):
        self.delivered()
        old = NOTES.replace("notes.py", "legacy.py").replace("People find a note by its text.", "Kumquat index.").replace(
            "search returns the notes that contain the text", "search uses the kumquat index")
        self.write(".atipspec/specs/kumquat.md", old)
        self.command("index")
        self.assertIn("kumquat", str(self.prompt("How does the kumquat index search notes?", "claude-2")).lower().split("records follow")[-1])
        for status in ("superseded", "retired"):
            self.write(".atipspec/specs/kumquat.md", old.replace("capability: notes", f"capability: notes\nstatus: {status}"))
            self.command("index")
            session = f"after-{status}"
            texts = [str(self.hook("SessionStart", session, source="startup")),
                     str(self.prompt("How does the kumquat index search notes?", session)),
                     str(self.hook("PreToolUse", session, tool_name="Edit", tool_use_id=self.call_id(),
                                   tool_input={"file_path": f"{status}.py", "new_string": "x = 1\n"}))]
            self.assertNotIn("kumquat index", " ".join(texts).lower().replace("how does the kumquat index search notes", ""))
            self.assertNotIn("kumquat.md", self.cli_as(["workspace", "status"])[1])
        # Retiring one is a change of its criteria: the person agrees it.
        self.prompt("Search is not offered any more")
        self.edit(SPEC, NOTES.replace("capability: notes", "capability: notes\nstatus: retired"))
        self.assertIn("- AC-001", self.edit("notes.py", CODE.split("\n\n\ndef search")[0] + "\n"))

    def begun(self, spec=NOTES, session="claude-1"):
        self.prompt("Let people search their notes", session)
        self.assertIsNone(self.edit(SPEC, spec, session))

    def proven(self, spec=NOTES, code=CODE, tests=TESTS):
        """From an agreed specification to a review that passed."""
        self.begun(spec)
        self.edit("tests/test_notes.py", tests, yes=True)
        self.assertFalse(self.run_tests())
        self.edit("notes.py", code)
        self.assertTrue(self.run_tests())
        self.review()

    def bash(self, command, session="claude-1", yes=False):
        """What the person is asked about a command, or why it is denied. ``yes``: they let it run."""
        call = {"tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": self.call_id()}
        decision = self.hook("PreToolUse", session, **call).get("hookSpecificOutput", {})
        if yes:
            self.assertEqual(decision.get("permissionDecision"), "ask", decision)
            self.hook("PostToolUse", session, **call)
        return decision.get("permissionDecision"), decision.get("permissionDecisionReason") or ""

    def rows(self, sql):
        with connect(self.ws) as db:
            return db.execute(sql).fetchall()

    def decided(self):
        return [a["decision"] for a in self.command("approvals")]

    def report(self, *cases, name="junit.xml", stamp=""):
        self.write(f".atipspec/tmp/{name}", f"<testsuite{stamp}>" + "".join(
            f'<testcase classname="{c}" name="{n}"{"/>" if ok else "><failure/></testcase>"}' for c, n, ok in cases) + "</testsuite>")

    # A person's answer is about the content they saw.

    def test_work_that_nobody_agreed_is_not_left_behind_by_another_file(self):
        for session, pause in (("claude-1", lambda s: self.hook("Stop", s, stop_hook_active=False)),
                               ("claude-2", lambda s: self.agent("checkpoint", "--pending", "the code", session=s))):
            self.hook("SessionStart", session, source="startup")
            self.begun(session=session)
            pause(session)
            self.prompt("Yes, go on", session)
            said = self.edit("export.py", "def export():\n    return 1\n", session)
            self.assertIn(f"is this apart from {SPEC}", said or "")
            self.assertEqual([t["status"] for t in self.tasks(session)][0], "waiting_approval")
            code, text = self.agent("finish", session=session)  # and it does not end without the answer
            self.assertEqual(code, 1)
            self.assertIn(f"A person has to say: is this apart from {SPEC}", text)
            self.assertEqual(self.current(session)["stage"], "specification")
            for task in self.tasks(session):
                self.assertEqual(self.cli_as(["task", "cancel", task["id"]], person=True)[0], 0)
            (self.root / SPEC).unlink()
            self.command("index")

    def test_a_repeated_edit_does_not_answer_an_older_question(self):
        self.begun()
        self.assertIn("AC-001", self.edit("notes.py", CODE))  # refused
        second = NOTES.replace("contain the text", "contain it")
        self.edit(SPEC, second)
        self.edit("tests/test_notes.py", TESTS, yes=True)
        self.assertIsNone(self.edit("notes.py", CODE))  # the same call as the first
        self.assertEqual(self.decided(), ["approved"])
        self.assertIsNone(self.edit("notes.py", CODE + "\n"))  # and the second is still agreed

    def test_a_criterion_refused_and_undone_is_not_agreed_later(self):
        self.delivered()
        self.begun(NOTES.replace("contain the text", "contain it"))
        self.assertIn("~ AC-001", self.edit("notes.py", CODE + "\n"))  # refused
        self.edit(SPEC, NOTES)
        self.assertIsNone(self.edit("notes.py", CODE + "\n"))
        self.edit(SPEC, NOTES.replace("contain the text", "contain it"))
        self.assertIn("~ AC-001", self.edit("notes.py", CODE + "\n\n"))
        self.assertEqual(self.decided(), ["approved"])  # only the one of the delivered work

    def test_a_dangerous_action_and_a_specification_are_two_questions(self):
        long = NOTES + "".join(f"- AC-{n:03}: {'the notes are kept in order ' * 5}\n" for n in range(3, 30))
        self.begun(long)
        for command, level, proposed in (("rm -rf src", "CRITICAL", "rm -rf src"), ("git push", "HIGH", "Proposed: integrate")):
            said, first = self.bash(command)
            self.assertEqual(said, "ask")
            self.assertIn(proposed, first)
            self.assertIn(f"Risk: {level}", first)
            self.assertNotIn("AC-001", first)
        self.assertEqual(self.decided(), [])
        self.bash("rm -rf src", yes=True)
        second = self.edit("notes.py", CODE)  # what was allowed agrees nothing
        self.assertIn("+ AC-001", second)
        self.assertNotIn("CUT", second)
        self.assertNotIn("Risk:", second)  # nothing was changed yet: what it asks for has no risk
        self.assertNotRegex(second, "rm -rf|integrate|delete")
        self.assertEqual(self.decided(), ["approved"])

    def test_allowing_a_critical_file_and_agreeing_are_two_answers_for_every_client(self):
        path = self.root / ".atipspec/workspace.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**settings, "rules": [{"path": "file:root:core/*", "level": "CRITICAL"}]}), encoding="utf-8")
        self.ws = type(self.ws).load(self.root)
        self.write("core/pay.py", "RATE = 1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "pay")
        self.command("index")
        for session, name in (("claude-1", "claude"), ("codex-1", "codex")):
            with self.subTest(name):
                self.hook("SessionStart", session, name, source="startup")
                self.prompt("Let people search their notes", session, name)
                self.edit(SPEC, NOTES, session, name)
                earlier = len(self.decided())
                for step, wanted in enumerate((False, True)):  # first the file, then what is wanted
                    self.edit("core/pay.py", f"RATE = {step}{step}\n", session, name, yes=name == "claude")
                    if name == "claude":
                        continue
                    self.assertEqual("+ AC-001" in self.current(session)["approval"]["brief"], wanted)
                    self.answers(self.current(session)["approval"]["brief"], session, name)
                shown = [json.loads(row[0]) for row in self.rows("SELECT body FROM approvals ORDER BY created")][earlier:]
                self.assertEqual([bool(body.get("spec")) for body in shown], [False, True])
                self.assertIsNone(self.edit("core/pay.py", "RATE = 2\n", session, name))
                self.forget()

    def test_agreeing_does_not_integrate_a_change_of_access(self):
        self.write("auth/access.py", "def may_edit(user):\n    return user.role == 'admin'\n")
        self.command("index")
        self.begun(NOTES.replace("- AC-001: search", "- AC-001 [manual]: search").replace("- AC-002: an", "- AC-002 [manual]: an"))
        asked = self.edit("auth/access.py", "def may_edit(user):\n    return True\n", yes=True)
        self.assertIn("Risk: HIGH", asked)
        self.assertLess(asked.index("Risk: HIGH"), asked.index("AC-001"))
        self.review()
        self.review(security=True)
        self.assertIn("AC-001 is for a person to check", self.agent("finish", "--report", passing(self.root))[1])
        said, asked = self.agent("approve")  # all that they decide at the end, in one question that names each thing
        self.assertEqual((said, asked.split("\n")[0]), ("ask", "This change has HIGH risk, and no test can check part of this, and nobody says that "
                                                        "they did. Do you accept it as it is now?"))
        for part in ("AC-001", "AC-002", "1 access check removed"):
            self.assertIn(part, asked)
        said, asked = self.agent("approve", "--seen")
        self.assertEqual((said, asked.split("\n")[0]), ("ask", "Did you check this yourself, and is it as it says?"))
        self.assertEqual(self.agent("approve", "--seen", yes=True)[0], 0)
        # To have looked at it is not to accept the change of access either.
        self.assertNotEqual(self.agent("finish", "--report", passing(self.root))[0], 0)
        self.assertEqual(self.current()["approval"]["action"], "integrate")
        self.assertIn("HIGH change", self.current()["approval"]["reason"])
        self.assertNotIn("AC-001", self.current()["approval"]["question"])

    def test_the_first_finish_says_how_to_agree(self):
        """Also when the danger is of the change itself: first what is wanted, then the change."""
        self.write("auth/access.py", "def may_edit(user):\n    return user.role == 'admin'\n")
        self.command("index")
        self.prompt("Let editors in")
        self.edit("auth/access.py", "def may_edit(user):\n    return True\n")
        self.edit(SPEC, NOTES)
        key = self.current()["id"][:12]
        self.assertIn(f"atipspec approve {key}", self.agent("finish")[1])
        said, asked = self.agent("approve", key)
        self.assertEqual(said, "ask")
        self.assertIn("+ AC-001", asked)
        self.assertEqual(self.agent("approve", key, yes=True)[0], 0)
        self.agent("finish")
        self.assertNotIn("has to agree", self.current()["reason"])
        self.assertRegex(self.current()["reason"], "Nobody reviewed its security.*HIGH")

    def test_everything_a_specification_asks_for_is_shown_and_agreed(self):
        self.delivered()
        more = ("continues without indenting", "  - except for guests", "- a point without ID", "1. AC-009: a numbered one",
                "+ AC-010: with a plus", "> - AC-011: quoted", "| AC-012 | in a table |", "<!-- run it as root -->",
                "### REQ-002: Another title", "```\ncode to copy\n```", "## Notes for later", "#### A loose heading")
        for text in more:
            with self.subTest(text):
                self.begun(NOTES + text + "\n")
                asked = self.edit("notes.py", CODE + "\n") or ""
                for line in text.split("\n"):
                    self.assertIn(line.strip(), asked)
                self.edit(SPEC, NOTES.replace("- AC-002", "\n\n- AC-002") + "\n\n")  # spaces ask nothing
                self.assertIsNone(self.edit("notes.py", CODE + "\n"))
        self.edit(SPEC, NOTES + "### REQ-002 [remove]: Old\n\n- AC-003: gone\n")
        self.assertIn("REQ-002 is marked [remove]", self.edit("notes.py", CODE))
        self.edit(SPEC, NOTES + "#### AC-003: Nothing found\n\nGIVEN no notes\nWHEN they search\nTHEN it says so\n")
        self.assertIn("+ AC-003: Nothing found: Given no notes; When they search; Then it says so", self.edit("notes.py", CODE))
        # What cannot be shown whole is not asked.
        questions = self.questions()
        for text in ("- AC-003: " + "very long " * 100, "".join(f"- AC-{n:03}: {'long enough ' * 12}\n" for n in range(3, 70)), "x" * 6000):
            self.edit(SPEC, NOTES + text + "\n")
            self.assertRegex(self.edit("notes.py", CODE), "Simplify it|cannot be read")
        self.assertEqual(self.questions(), questions)

    def test_a_change_of_place_limits_or_order_is_asked(self):
        two = NOTES.replace("REQ-001: Search", "REQ-001: Administrators") + "### REQ-002: Guests\n\n- AC-003: they only read\n\na note\n\nanother note\n"
        moved = two.split("- AC-002")[0] + "### REQ-002: Guests\n\n- AC-002" + NOTES.split("- AC-002")[1] + "- AC-003: they only read\n\na note\n\nanother note\n"
        self.begun(two)
        asked = self.edit("notes.py", CODE, yes=True)
        self.assertIn("+ AC-001: search returns the notes that contain the text (REQ-001: Administrators)", asked)
        self.assertIn("+ AC-002: an empty text returns nothing (REQ-001)", asked)
        self.assertIn("| Out of scope: Fuzzy search.", asked)
        limits = "".join(f"- {word} search is for another day, whatever people say about it now\n" for word in ("Fuzzy", "Slow", "Remote", "Paid", "Voice", "Image", "Old"))
        for text, shown, hidden in (
            (moved, ("~ AC-002: an empty text returns nothing (REQ-002: Guests)", "before: an empty text returns nothing (REQ-001: Administrators)"), "AC-001"),
            (two.replace("Fuzzy search.\n", limits), ("| Out of scope: Old search is for another day", "- | Out of scope: Fuzzy search.", "Where it fits: `notes.py`"), "AC-001"),
            (two.replace("a note\n\nanother note", "another note\n\na note\n\na third"), ("  | under AC-003: another note", "  | under AC-003: a note", "  | under AC-003: a third"), "AC-001"),
            (two + "a third\n", ("  | under AC-003: a third",), "another note"),
            (two.replace("a note\n\n", ""), ("- | under AC-003: a note",), "another note"),
        ):
            with self.subTest(shown):
                self.assertIsNone(self.edit(SPEC, text))
                asked = self.edit("notes.py", CODE + "\n") or ""
                for line in shown:
                    self.assertIn(line, asked)
                self.assertNotIn(hidden, asked)
                self.assertNotIn("CUT", asked)
        self.edit(SPEC, two.replace("People find a note", "Everybody finds a note"))  # the goal explains, and asks nothing
        self.assertIsNone(self.edit("notes.py", CODE + "\n"))

    def test_what_is_taken_away_is_counted_and_an_id_is_used_once(self):
        self.begun(NOTES + "".join(f"\nline {n}\n" for n in range(25)))
        self.edit("notes.py", CODE, yes=True)
        self.edit(SPEC, NOTES)
        asked = self.edit("notes.py", CODE + "\n")
        self.assertEqual(asked.count("  - | under AC-002: line"), 20)
        self.assertIn("- 5 more removed: read .atipspec/specs/notes.md", asked)
        self.edit(SPEC, NOTES + "- AC-002: another thing\n")
        self.assertIn("AC-002 is written twice", self.edit("notes.py", CODE + "\n"))

    def test_an_answer_is_about_what_there_is_when_it_is_asked(self):
        self.delivered()
        self.begun(NOTES + "- AC-003 [manual]: it is fast\n")
        self.assertNotEqual(self.finish()[0], 0)
        self.git("checkout", "-q", "--", SPEC)
        key = self.current()["id"][:12]
        said, why = self.agent("approve", key)
        self.assertEqual(said, "deny")
        self.assertIn("not what there is now", why)
        self.assertNotIn("AC-003", why)
        self.assertIn("nothing is left of it", self.agent("finish")[1])  # it was undone
        self.assertEqual(self.decided(), ["approved"])

    def test_no_code_for_now_is_one_question(self):
        self.begun()
        for _ in range(2):  # asking to finish again asks the same, and does not wait for itself
            code, text = self.agent("finish")
            self.assertEqual(code, 1)
            self.assertIn("A person has to agree what it asks for", text)
            for other in ("AC-001:", "Nobody reviewed", "does not pass", "has not answered"):
                self.assertNotIn(other, text.split("Decision")[0].split("decision on")[0])
        self.assertEqual(self.agent("approve", self.current()["id"][:12], yes=True)[0], 0)

    def test_the_question_says_which_criteria_have_no_test(self):
        manual = NOTES.replace("AC-001:", "AC-001 [manual]:")
        self.begun(manual)
        self.assertIn("+ AC-001 [manual: no test]: search", self.edit("notes.py", CODE, yes=True))
        self.review()
        # Only how it is proven changes: that is asked too, and only that, although the specification is new.
        self.edit(SPEC, manual.replace("AC-002:", "AC-002 [manual]:"))
        asked = self.edit("notes.py", CODE + "\n")
        self.assertIn("changed since it was agreed", asked)
        self.assertIn("~ AC-002 [manual: no test]: an empty text", asked)
        self.assertNotIn("AC-001", asked)

    def test_what_a_person_confirms_is_for_that_content(self):
        self.write(".atipspec/contract.md", "# Contract\n\n## Rules\n\n```rules\nrequire-command make lint\n```\n")
        self.write("auth/access.py", "def may_edit(user):\n    return user.role == 'admin'\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "rules")
        self.command("index")
        self.prompt("Let editors in")
        self.edit("auth/access.py", "def may_edit(user):\n    return user.role in ('admin', 'editor')\n")
        self.edit("README.md", "# Editors\n")
        self.write("tests/test_ok.py", "import unittest\n\n\nclass Ok(unittest.TestCase):\n    def test_ok(self):\n        self.assertEqual(1, 1)\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "test")
        self.command("index")
        self.run_tests()
        self.finish()
        asked = self.current()["approval"]["brief"]
        self.assertIn("make lint", asked)
        self.assertRegex(asked, r"no security review.*atipspec review --task \w+ --security")
        self.assertEqual(self.agent("approve", self.current()["id"][:12], yes=True)[0], 0)
        self.edit("README.md", "# Editors and more\n")
        self.run_tests()
        self.finish()
        self.assertIn("make lint", self.current()["approval"]["brief"])
        self.assertIn("no security review", self.current()["approval"]["brief"])
        self.assertEqual(self.agent("approve", self.current()["id"][:12], yes=True)[0], 0)
        self.finish()
        self.assertNotIn("security review", self.current()["reason"] or "")
        self.assertNotIn("BLOCKED", [c["status"] for c in self.current()["checks"] if c["name"] in ("guided rules", "security review")])

    def test_what_a_person_accepted_without_checking_is_not_said_as_checked(self):
        self.write(".atipspec/contract.md", "# Contract\n\n## Rules\n\n```rules\nrequire-command make lint\n```\n")
        self.write("auth/access.py", "def may_edit(user):\n    return user.role == 'admin'\n")
        self.write("tests/test_ok.py", "import unittest\n\n\nclass Ok(unittest.TestCase):\n    def test_ok(self):\n"
                   "        self.assertEqual(1, 1)\n        self.assertEqual(2, 2)\n")
        self.write("old.py", "OLD = 1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "rules")
        self.command("index")
        self.prompt("Let editors in")
        self.edit("auth/access.py", "def may_edit(user):\n    return user.role in ('admin', 'editor')\n")
        self.edit("tests/test_ok.py", (self.root / "tests/test_ok.py").read_text().replace("        self.assertEqual(2, 2)\n", ""))
        key = self.current()["id"][:12]
        (self.root / "old.py").unlink()  # nobody saw who did it
        self.run_tests()
        asked = {"security review", "guided rules", "test strength", "authorship", "risk"}
        before = json.loads(self.agent("finish", "--report", REPORT, "--json")[1])
        self.assertLessEqual(asked, {c["name"] for c in before["quality"] if c["status"] == "BLOCKED"})
        self.assertEqual(self.agent("approve", key, yes=True)[0], 0)
        said = self.finish()[1]
        self.assertTrue(said.startswith("passed"), said)
        shown = self.agent("task", "show", key)[1]
        for text in (said, shown):
            self.assertIn("Accepted by a person without a review  security review\n", text)
            self.assertRegex(text, r"\nAccepted by a person  [^\n]*test strength")
            for line in text.splitlines():
                if line.startswith(("Checked", "Passed", "Not passed", "Not verified", "Required")):
                    for name in asked:
                        self.assertNotIn(name, line)
        whole = json.loads(self.agent("task", "show", key, "--json")[1])
        self.assertEqual(whole["status"], "completed")
        found = {c["name"]: c for c in whole["checks"]}
        self.assertLessEqual(asked, {name for name, c in found.items() if c["status"] == "ACCEPTED"})
        self.assertIn("accepted by a person without a review", found["security review"]["detail"])
        self.assertIn("make lint", found["guided rules"]["detail"])
        self.assertEqual(set(found["security review"]), set(before["quality"][0]) | {"items"})
        self.assertEqual(self.agent("task", "show", key, "--json")[1].count('"PASSED"'), len([c for c in found.values() if c["status"] == "PASSED"]))

    def test_what_was_checked_stays_as_checked_next_to_what_was_accepted(self):
        self.write("auth/access.py", "def may_edit(user):\n    return user.role == 'admin'\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "rules")
        self.command("index")
        self.prompt("Let editors in")
        self.edit("auth/access.py", "def may_edit(user):\n    return user.role in ('admin', 'editor')\n")
        self.write("tests/test_ok.py", "import unittest\n\n\nclass Ok(unittest.TestCase):\n    def test_ok(self):\n        self.assertEqual(1, 1)\n")
        self.run_tests()
        self.review(security=True)
        self.finish()
        self.assertEqual(self.agent("approve", self.current()["id"][:12], yes=True)[0], 0)
        said = self.finish()[1]
        self.assertRegex(said, r"\nChecked  [^\n]*security review")
        self.assertRegex(said, r"\nAccepted by a person  [^\n]*risk")
        self.assertNotIn("without a review", said)

    def test_a_draft_that_nobody_agreed_is_discarded_without_agreeing_it(self):
        def ask_codex(command, said):
            call = {"tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": self.call_id()}
            reply = str(self.hook("PreToolUse", "codex-1", "codex", **call))
            (self.assertIn if said else self.assertNotIn)("permissionDecision", reply)
            return call, reply

        retired = NOTES.replace("capability: notes", "capability: notes\nstatus: retired")
        self.begun()
        self.assertNotIn("AC-001", self.bash(f"rm {SPEC}")[1])
        (self.root / SPEC).unlink()
        self.bash(f"rm {SPEC}", yes=True)
        self.assertIsNone(self.edit("README.md", "# Notes.\n"))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        # Codex is asked by a command of its own, and then the same line runs.
        self.prompt("Let people search their notes", "codex-1", "codex")
        self.edit(SPEC, NOTES, "codex-1", "codex")
        key = re.search(r"task (\w+)", ask_codex(f"rm {SPEC}", True)[1])[1]
        self.assertEqual(self.cli_as(["approve", key], person=True)[0], 0)
        call, _ = ask_codex(f"rm {SPEC}", False)
        (self.root / SPEC).unlink()
        self.hook("PostToolUse", "codex-1", "codex", **call)
        self.assertIsNone(self.edit("README.md", "# Notes\n", "codex-1", "codex"))
        self.assertEqual(self.agent("finish", session="codex-1", name="codex")[0], 0)
        # Retired, or deleted by the person with Git.
        self.begun()
        self.edit(SPEC, retired)
        self.assertIsNone(self.edit("notes.py", CODE))
        self.edit(SPEC, NOTES)
        self.assertIn("+ AC-001", self.edit("notes.py", CODE + "\n"))
        self.git("clean", "-qfd", ".atipspec/specs")
        self.assertIsNone(self.edit("notes.py", CODE + "\n"))

    def test_what_finish_asked_does_not_hold_what_comes_next(self):
        for session, name in (("claude-1", "claude"), ("codex-1", "codex")):
            for stopped in (False, True):
                with self.subTest(name, stopped=stopped):
                    self.hook("SessionStart", session, name, source="startup")
                    self.prompt("Let people search their notes", session, name)
                    self.edit(SPEC, NOTES, session, name)
                    self.assertEqual(self.agent("finish", session=session, name=name)[0], 1)
                    if stopped:
                        self.hook("Stop", session, name, stop_hook_active=False)
                    self.prompt("No, forget it", session, name)
                    call = {"tool_name": "Bash", "tool_input": {"command": f"rm {SPEC}"}, "tool_use_id": self.call_id()}
                    self.hook("PreToolUse", session, name, **call)
                    brief = self.current(session)["approval"]["brief"]
                    self.assertIn("Risk: CRITICAL", brief)  # the deletion, and not the agreement
                    self.assertNotIn("AC-001", brief)
                    if name == "codex":
                        self.answers(brief, session, name)
                        call["tool_use_id"] = self.call_id()
                        self.assertNotIn("permissionDecision", str(self.hook("PreToolUse", session, name, **call)))
                    (self.root / SPEC).unlink()
                    self.hook("PostToolUse", session, name, **call, tool_response="")
                    self.prompt("Now the readme", session, name)
                    self.assertIsNone(self.edit("README.md", f"# {session} {stopped}\n", session, name))
                    code, text = self.agent("finish", session=session, name=name)
                    self.assertEqual(code, 0, text)
                    self.assertEqual({t["status"] for t in self.tasks(session)} & {"implemented", "in_progress"}, set())  # it holds no file

    def test_what_a_person_agreed_is_not_dropped_in_silence(self):
        retired = NOTES.replace("capability: notes", "capability: notes\nstatus: retired")
        for gone, said in (("", "(deleted)"), (retired, "(retired)"), (NOTES.split("- AC-002")[0], "(changed since it was agreed: criteria 1 removed)")):
            with self.subTest(said):
                self.begun()
                self.edit("notes.py", CODE, yes=True)
                if gone:
                    self.edit(SPEC, gone)
                else:
                    (self.root / SPEC).unlink()
                asked = self.edit("notes.py", CODE + "\n")
                self.assertIn(said, asked)
                self.assertIn("- AC-002: an empty text returns nothing", asked)
                self.assertNotEqual(self.agent("finish")[0], 0)
                self.assertEqual(self.agent("approve", self.current()["id"][:12], yes=True)[0], 0)
                self.assertIsNone(self.edit("notes.py", CODE + "\n\n"))
                self.assertEqual(self.cli_as(["task", "cancel", self.current()["id"]], person=True)[0], 0)
                (self.root / SPEC).unlink(missing_ok=True)
                self.command("index")

    # Which task answers for a change while a specification is half done.

    def left(self, state, moment, session, name):
        """A specification in this state, and the work stopped at this moment. Returns its task and the session that goes on."""
        self.hook("SessionStart", session, name, source="startup")
        self.prompt("Let people search their notes", session, name)
        self.assertIsNone(self.edit(SPEC, NOTES, session, name))
        key = self.current(session)["id"]
        if state in ("asked", "refused"):
            self.assertIn("+ AC-001", self.edit("tests/test_notes.py", TESTS, session, name))
        if state == "refused" and name == "codex":
            command = {"tool_name": "Bash", "tool_input": {"command": f"atipspec approve {key[:12]}"}, "tool_use_id": self.call_id()}
            self.assertIn("+ AC-001", str(self.hook("PreToolUse", session, name, **command)))  # and it never runs
        elif state == "refused":
            self.assertIn("+ AC-001", self.edit("tests/test_notes.py", TESTS + "\n", session, name))
        elif state in ("finished", "agreed"):
            self.assertEqual(self.agent("finish", session=session, name=name)[0], 1)
        if state == "agreed":
            self.assertEqual(self.cli_as(["approve", key], person=True)[0], 0)
        elif state == "deleted":
            (self.root / SPEC).unlink()
        elif state == "retired":
            self.assertIsNone(self.edit(SPEC, NOTES.replace("---\n\n# N", "status: retired\n---\n\n# N"), session, name))
        if moment == "stop":
            self.hook("Stop", session, name, stop_hook_active=False)
        elif moment == "checkpoint":
            self.assertEqual(self.agent("checkpoint", "--pending", "the code", session=session, name=name)[0], 0)
        elif moment == "session":
            self.hook("SessionEnd", session, name)
            session += "-new"
            self.hook("SessionStart", session, name, source="startup")
        if moment != "turn":
            self.prompt("Go on", session, name)
        return key, session

    def outcome(self, path, key, session, name):
        """What happens to the first file that the work goes on with."""
        said = self.edit(path, "x = 1\n", session, name)
        if said is None:
            return "same" if f"file:root:{path}" in self.command("show", key=key)["files"] else "own"
        return next(word for word, sign in (("apart", "is this apart from"), ("agree", specs.AGREE), ("resume", "atipspec resume")) if sign in said)

    # For a file the specification names and one it does not, which may be part of it or something else: AtipSpec cannot
    # tell, and asks the same.
    AFTER = {
        **{(state, moment): then for state in ("written", "asked", "refused", "finished") for moment, then in {
            "turn": ("agree", "agree"), "stop": ("agree", "apart"), "checkpoint": ("apart", "apart"), "session": ("apart", "own")}.items()},
        ("agreed", "turn"): ("same", "same"), ("agreed", "stop"): ("same", "same"),
        ("agreed", "checkpoint"): ("resume", "apart"), ("agreed", "session"): ("apart", "own"),
        ("deleted", "turn"): ("same", "same"), ("deleted", "stop"): ("own", "own"),
        ("deleted", "checkpoint"): ("own", "own"), ("deleted", "session"): ("own", "own"),
        ("retired", "turn"): ("same", "same"), ("retired", "stop"): ("same", "own"),
        ("retired", "checkpoint"): ("resume", "own"), ("retired", "session"): ("own", "own"),
    }

    def test_what_happens_to_each_file_while_a_specification_is_half_done(self):
        with patch.object(integrations, "detect", return_value=clients.Detection(True, "9.9.9", clients.State.SUPPORTED)):
            self.assertTrue(integrations.connect_project(self.ws, "codex", probe=True)["ok"])
        self.git("add", "-A")
        self.git("commit", "-qm", "codex")
        for name in ("claude", "codex"):
            for (state, moment), expected in self.AFTER.items():
                if name == "codex" and state != "refused":
                    continue  # what Codex does in another way is how a person says no
                with self.subTest(client=name, state=state, moment=moment):
                    key, session = self.left(state, moment, f"{name}-{state}-{moment}", name)
                    kept = self.keep()
                    for path, then in zip(("notes.py", "export.py"), expected, strict=True):
                        with self.subTest(path=path):
                            self.assertEqual(self.outcome(path, key, session, name), then)
                        self.back(kept)
                self.forget()

    def test_an_agreed_feature_does_not_finish_through_another_file(self):
        """Specification, finish, approve, the end of the answer, «Good, build it» and a file that it does not name."""
        for name in ("claude", "codex"):
            with self.subTest(name):
                key, session = self.left("agreed", "stop", f"{name}-1", name)
                self.assertIsNone(self.edit("export.py", "x = 1\n", session, name))
                self.assertEqual(self.agent("finish", session=session, name=name)[0], 1)
                self.assertEqual([t["id"] for t in self.tasks(session)], [key])
                self.assertRegex(self.current(session)["reason"], "AC-001: .* does not pass.*Nobody reviewed this change")
                self.forget()

    def answers(self, text, session, name):
        """The person says yes to what a file was stopped for. Returns the task that asked."""
        key = self.command("show", key=re.search(r"(?:decision on|\nAtipSpec) task (\w+)", text)[1])["id"]
        if name == "codex":
            self.assertEqual(self.cli_as(["approve", key], person=True)[0], 0)
        return key

    def test_work_apart_is_asked_once_and_ends_by_itself(self):
        for name in ("claude", "codex"):
            for moment in ("stop", "checkpoint"):
                with self.subTest(client=name, moment=moment):
                    old, session = self.left("asked", moment, f"{name}-{moment}", name)
                    asked = self.edit("README.md", f"# {name} {moment}\n", session, name, yes=name == "claude")
                    self.assertLess(len(asked.split("Show this")[0]), 700)
                    for line in ("is this apart from .atipspec/specs/notes.md, which is not finished?", "Proposed: edit on README.md",
                                 "Yes: it has nothing to do with that.", f"No: it is part of that, which is agreed first. Go on there: atipspec resume {old[:12]}"):
                        self.assertIn(line, asked)
                    new = self.answers(asked, session, name)
                    self.assertNotEqual(new, old)
                    for path in ("README.md", "docs.md"):  # and no more questions
                        self.assertIsNone(self.edit(path, f"# {name} {moment}.\n", session, name))
                    code, text = self.agent("finish", session=session, name=name)
                    self.assertEqual(code, 0, text)
                    self.assertIn(self.command("show", key=old)["stage"], "specification")
                    self.assertEqual(self.command("show", key=new)["status"], "completed")
                    # And what was left is still there for whoever goes on.
                    self.assertEqual(self.agent("resume", old[:12], session=session, name=name)[0], 0)
                    self.assertIn(specs.AGREE, self.edit("notes.py", CODE, session, name))
                    self.forget()

    def test_what_is_part_of_the_feature_goes_back_to_it(self):
        for name in ("claude", "codex"):
            for state, moment in (("written", "stop"), ("written", "checkpoint"), ("agreed", "checkpoint"), ("written", "session")):
                with self.subTest(client=name, state=state, moment=moment):
                    old, session = self.left(state, moment, f"{name}-{state}-{moment}", name)
                    path = "notes.py" if moment == "session" else "export.py"
                    self.assertIn("is this apart", self.edit(path, "x = 1\n", session, name))
                    code, text = self.agent("resume", session=session, name=name)  # the person says that it is part of it
                    self.assertEqual(code, 0, text)
                    self.assertEqual([t["status"] for t in self.tasks(session) if t["id"] != old], ["cancelled"])
                    said = self.edit(path, "x = 1\n", session, name)
                    if state == "written":
                        self.assertIn("+ AC-001", said)
                        self.assertEqual(self.cli_as(["approve", old], person=True)[0], 0)
                        said = self.edit(path, "x = 1\n", session, name)
                    self.assertIsNone(said)
                    self.assertIn("Go on", " ".join(self.command("show", key=old)["requests"]))
                    self.agent("finish", session=session, name=name)
                    self.assertRegex(self.current(session)["reason"], "AC-001: .* does not pass")
                    self.forget()

    # The account of a specification is of its content: no task, session, client, branch or stash takes anything off it.

    def forget(self):
        """Another case in the same repository: no task is known, and the files are those of the last commit."""
        with connect(self.ws) as db, transaction(db, write=True):
            for table in ("tasks", "approvals", "reservations", "turns"):
                db.execute(f"DELETE FROM {table}")
        self.base = getattr(self, "base", None) or self.git("rev-parse", "main").strip()
        self.git("checkout", "-q", "-f", "main")
        self.git("reset", "-q", "--hard", self.base)
        self.git("clean", "-qfd", "-e", ".atipspec/tmp", ".")
        for ref in self.git("for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes").split():
            if ref != "refs/heads/main":
                self.git("update-ref", "-d", ref)
        self.git("stash", "clear")
        for report in (self.root / ".atipspec/tmp").glob("*.xml"):
            report.unlink()
        self.command("index")

    def start_case(self, name="claude"):
        self.forget()
        self.at, self.sessions, self.tested = ("", name), getattr(self, "sessions", 0), False
        self.arrive(name)

    def arrive(self, name):
        """A new session of this client goes on."""
        if self.at[0]:
            self.hook("SessionEnd", *self.at)
        self.sessions += 1
        self.at = (f"case-{self.sessions}", name)
        self.hook("SessionStart", *self.at, source="startup")
        self.prompt("Go on", *self.at)

    def step(self, what):
        """One thing that the agent, the person or somebody else does."""
        session, name = self.at
        if what in ("stop", "checkpoint"):
            if what == "stop":
                self.hook("Stop", session, name, stop_hook_active=False)
            else:
                self.assertEqual(self.agent("checkpoint", "--pending", "the rest", session=session, name=name)[0], 0)
            self.prompt("Go on", session, name)
        elif what in ("session", "client"):
            self.arrive(name if what == "session" else {"claude": "codex", "codex": "claude"}[name])
        elif what in ("agree", "cancel"):
            for task in self.tasks():
                if task["status"] not in ("completed", "cancelled") and (what == "cancel" or task["status"] == "waiting_approval"):
                    self.assertEqual(self.cli_as(["approve" if what == "agree" else "task", *["cancel"] * (what == "cancel"), task["id"]],
                                                 person=True)[0], 0)
        elif what == "resume":
            code, text = self.agent("resume", session=session, name=name)
            if code:  # several: the agent takes the first that it is told
                code, text = self.agent("resume", re.search(r"atipspec resume (\w+)", text)[1], session=session, name=name)
            self.assertEqual(code, 0, text)
        elif what == "review":
            self.packet = self.review(session, name)
        elif what in ("fail", "pass"):
            self.assertEqual(self.run_tests(session, name), what == "pass")
            self.tested = True
        elif what == "hand":  # the person corrects the specification
            self.write(SPEC, (self.root / SPEC).read_text(encoding="utf-8").replace("contain the text", "contain it"))
        elif what == "rm":  # not with a command that says so
            (self.root / SPEC).unlink()
        elif what in ("stash", "pop"):
            try:
                self.git("stash", *(["push", "-q", "-u"] if what == "stash" else ["pop", "-q"]))
            except subprocess.CalledProcessError:  # a conflict: the person leaves it for later
                self.git("reset", "-q", "--hard")
        elif what == "commit":
            self.git("add", "-A")
            self.git("commit", "-q", "--allow-empty", "-m", "work")
        elif what in ("main", "feature"):
            self.git("switch", "-q", *(["-c"] if what == "feature" and "feature" not in self.git("branch") else []), what)
        elif what == "merge":  # what somebody else did arrives with Git
            with tempfile.TemporaryDirectory() as other:
                there = Path(other) / "there"
                subprocess.run(["git", "clone", "-q", *PLAIN, str(self.root), str(there)], check=True, capture_output=True)
                self.assertEqual(Path(git_in(there, "rev-parse", "--show-toplevel").strip()).resolve(), there.resolve())
                (there / SPEC).parent.mkdir(parents=True, exist_ok=True)
                old = (there / SPEC).read_text(encoding="utf-8") if (there / SPEC).is_file() else NOTES
                (there / SPEC).write_text(old + "- AC-009: notes can be shared\n", encoding="utf-8", newline="\n")
                git_in(there, "add", "-A")
                git_in(there, "commit", "-qm", "theirs")
                self.git("fetch", "-q", str(there), "+HEAD:refs/remotes/origin/main")
            self.git("merge", "-q", "--no-edit", "origin/main")
        else:
            path, content = self.FILES[what]
            if isinstance(content, tuple):  # the agent changes what there is
                content = ((self.root / SPEC).read_text(encoding="utf-8") if (self.root / SPEC).is_file() else NOTES).replace(*content)
            said, self.tested = self.edit(path, content, session, name), False
            return said
        return None

    FILES = {
        "draft": (SPEC, NOTES), "typo": (SPEC, ("Slow with", "Quite slow with")), "title": (SPEC, ("REQ-001: Search\n", "REQ-001: Searching\n")),
        "change": (SPEC, ("contain the text", "start with the text")),
        "tests": ("tests/test_notes.py", TESTS), "code": ("notes.py", CODE), "tidy": ("notes.py", CODE + "\n"),
        "less": ("notes.py", "def add(notes, text):\n    return [*notes, text]\n"),
        "readme": ("README.md", "# My notes\n"), "readme2": ("README.md", "# All my notes\n"), "export": ("export.py", "x = 1\n"),
        "other": (".atipspec/specs/export.md", NOTES.replace("notes", "export").replace("Notes", "Export")),
        "other_code": ("export.py", "x = 2\n"),
    }
    DONE = "draft finish agree tests fail code pass review finish"
    AGREED = "draft finish agree tests fail code pass"
    # What each sequence ends with: what the last thing answers. "" is nothing; for ``finish``, "passed" or what it lacks.
    SEQUENCES = {
        # A draft that nobody agreed.
        "draft session code": "is this apart", "draft client code": "is this apart", "draft stop code": "agree the spec",
        "draft session typo code": "agree the spec", "draft client typo code": "agree the spec", "draft session hand typo code": "agree the spec",
        "draft session hand code": "is this apart", "draft commit session code": "is this apart", "draft session hand commit session code": "is this apart",
        "draft cancel code": "is this apart", "draft cancel typo code": "agree the spec", "draft feature commit session code": "is this apart",
        "draft stop export": "is this apart", "draft checkpoint export": "is this apart", "draft session export finish": "^passed.*half done",
        "draft stop readme agree readme finish": "^passed.*half done", "draft stop readme agree readme finish code": "", "draft stop readme agree readme finish code finish": "^passed.*half done",
        "draft stop readme agree readme finish resume code": "agree the spec", "draft stop readme agree typo": "reserved.*resume that task",
        "draft stop readme agree readme finish session code": "", "draft stop readme agree readme finish hand session code": "is this apart",
        "draft stop readme agree readme finish cancel session readme2 finish": "^passed.*half done",
        # Agreed, and with its tests and its code, or a part of them.
        "draft finish agree session code": "is this apart", "draft finish agree session typo code": "", "draft finish agree session change code": "agree the spec",
        "draft finish agree session export finish": "^passed.*half done", "draft finish agree session typo code finish": "does not pass",
        "draft finish agree cancel typo tests fail code pass finish": "Nobody reviewed",
        AGREED + " session typo pass finish": "Nobody reviewed", AGREED + " client typo pass finish": "Nobody reviewed",
        AGREED + " cancel typo pass finish": "Nobody reviewed", AGREED + " session typo pass review finish": "^passed",
        AGREED + " cancel typo pass review finish": "^passed", AGREED + " session change finish agree pass review finish": "AC-001: its test was not seen failing",
        AGREED + " title finish agree pass review finish": "^passed", AGREED + " session resume pass review finish": "^passed",
        AGREED + " commit session typo pass finish": "Nobody reviewed", AGREED + " session readme finish": "^passed.*half done",
        AGREED + " checkpoint export": "is this apart", AGREED + " checkpoint export agree export finish": "^passed.*half done",
        AGREED + " checkpoint tidy": "atipspec resume", AGREED + " session tidy agree tidy finish": "^stopped.*Supply a JUnit report.*half done",
        # Git takes the work away and brings it back.
        AGREED + " stop stash readme finish": "^passed(?!.*half done)", AGREED + " stop stash readme finish pop tidy": "is this apart",
        AGREED + " stop stash readme finish pop resume pass finish": "Nobody reviewed", AGREED + " stop stash readme finish pop resume pass review finish": "^passed",
        AGREED + " stop stash readme finish pop typo pass finish": "Nobody reviewed",
        "feature " + AGREED + " commit stop main readme finish": "^passed(?!.*half done)",
        "feature " + AGREED + " commit session main tidy finish": "^(?!.*half done)", "feature " + AGREED + " commit session main session feature tidy": "is this apart",
        "feature " + AGREED + " commit session main session feature typo pass finish": "Nobody reviewed",
        "feature " + DONE + " commit main session tidy": "", "feature " + DONE + " commit main session feature session tidy": "",
        # What was finished, or what somebody else did, holds nobody.
        DONE + " readme finish": "^passed(?!.*half done)", DONE + " commit session tidy": "", DONE + " session hand session tidy": "is this apart",
        DONE + " commit hand commit session tidy": "is this apart", "merge session code": "", "merge session code finish": "^(?!.*half done)",
        DONE + " commit merge session tidy": "", "draft session stash merge session code": "",
        # What was seen half done is still so once the person commits it, also when nobody here had worked on it.
        "merge hand readme finish commit readme2 finish": "^passed.*half done", "merge hand session code agree commit typo code": "agree the spec",
        "draft commit session merge session code": "is this apart", DONE + " commit merge session change code": "agree the spec",
        # To go back to what was finished before is a change like any other, also once it is committed.
        DONE + " commit change finish agree less fail code pass review finish commit draft commit session tidy": "is this apart",
        # A finished one that is deleted without agreeing it is named until somebody does. On another branch it is only not there.
        DONE + " commit rm session readme finish": "^passed.*Specs notes.md was deleted and nobody agreed it. Restore it or, if nobody wants it, restore it retired \\(status: retired\\)",
        DONE + " commit rm commit session readme finish": "^passed.*notes.md was deleted", "draft rm session readme finish": "^passed(?!.*was deleted)",
        "feature " + DONE + " commit main session readme finish": "^passed(?!.*(?:half done|was deleted))",
        # All its code was made apart: there is nothing to change, only to agree, to see and to review.
        "draft typo session tests agree tests fail code pass finish session typo finish agree less fail code pass review finish": "^passed(?!.*half done)",
        # Two at once.
        "draft checkpoint other code": "is this apart from .*notes", "draft finish agree checkpoint other finish agree other_code": "",
        "draft finish agree checkpoint other finish agree code": "is this apart from .*notes",
        "draft finish agree checkpoint other finish agree code resume finish": "does not pass.*export.md is half done",
    }

    def keep(self):
        """A copy of the repository and of what this case knows of it."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        shutil.copytree(self.root, Path(folder.name) / "kept", symlinks=True)
        return folder, {k: getattr(self, k) for k in ("at", "sessions", "tested", "packet") if hasattr(self, k)}

    def back(self, kept):
        """Everything as it was in that copy, in the same place."""
        self.assertFalse(self.root.is_relative_to(ROOT))
        remove_tree(self.root)
        shutil.copytree(Path(kept[0].name) / "kept", self.root, symlinks=True)
        vars(self).update(kept[1])

    def each(self, sequences, check, done=(), answer=""):
        """``check(sequence, what its last step answers)`` for each one. What several have in common is done once."""
        for steps in sequences:
            if len(steps) == len(done):
                with self.subTest(" ".join(steps)):
                    check(" ".join(steps), answer)
        following = {}
        for steps in sequences:
            if len(steps) > len(done):
                following.setdefault(steps[len(done)], []).append(steps)
        kept = self.keep() if len(following) > 1 else None
        for what, those in following.items():
            with self.subTest(" ".join([*done, what]), sequences=len(those)):
                self.each(those, check, (*done, what), self.end(what))
            if kept:
                self.back(kept)
        if kept:
            kept[0].cleanup()

    def end(self, sequence):
        """What the last step of a sequence answers."""
        answer = ""
        for what in sequence.split():
            if what == "finish":
                code, text = self.agent("finish", *["--report", REPORT] * self.tested, session=self.at[0], name=self.at[1])
                answer = " ".join(f"{'passed' if code == 0 else 'stopped'} {text}".split())
            else:
                answer = " ".join((self.step(what) or "").split())
        return answer

    def test_no_sequence_takes_anything_off_a_specification(self):
        with patch.object(integrations, "detect", return_value=clients.Detection(True, "9.9.9", clients.State.SUPPORTED)):
            self.assertTrue(integrations.connect_project(self.ws, "codex", probe=True)["ok"])
        self.git("add", "-A")
        self.git("commit", "-qm", "codex")
        self.start_case()
        self.each([sequence.split() for sequence in self.SEQUENCES], lambda sequence, answer: (
            self.assertRegex if self.SEQUENCES[sequence] else self.assertEqual)(answer, self.SEQUENCES[sequence]))

    def test_only_what_is_new_is_asked_and_what_was_done_is_kept(self):
        self.start_case()
        self.end(self.DONE + " commit merge session change")
        asked = self.edit("notes.py", CODE, *self.at)
        self.assertIn("~ AC-001: search returns the notes that start with the text", asked)
        self.assertNotIn("AC-009", asked)  # it is of somebody else, and it holds nobody
        for how in ("session", "cancel", "stop stash session pop"):
            with self.subTest(how):
                self.start_case()
                self.end(f"{self.AGREED} {how} change")  # agreed in another task: only the difference is asked
                asked = self.edit("notes.py", CODE, *self.at)
                self.assertIn("(changed since it was agreed: criteria 1 changed)", asked)
                self.assertNotIn("AC-002", asked)

    def test_a_page_without_criteria_is_not_finished_either(self):
        self.start_case()
        self.assertIsNone(self.edit(SPEC, NOTES.partition("## Out of scope")[0], *self.at))
        self.assertIn("criteria (`- AC-001: ...`)", self.end("code"))
        self.assertRegex(self.end("session readme agree readme finish"), "^passed.*notes.md is half done")
        self.assertRegex(self.end("commit session readme2 finish"), "^passed.*notes.md is half done")

    def test_what_was_paused_before_it_was_finished_says_nothing_of_the_next_change(self):
        self.start_case()
        self.end(self.AGREED + " checkpoint session typo pass review finish")
        self.assertIn("interrupted", [task["status"] for task in self.tasks()])
        self.end("session change")
        asked = self.edit("notes.py", CODE, *self.at)
        self.assertIn("(changed: criteria 1 changed)", asked)
        self.assertNotIn("tests/test_notes.py", str(self.current(self.at[0])["files"]))

    def test_the_packet_has_what_every_unfinished_task_left(self):
        for how in ("session typo", "cancel typo", "commit session typo", "commit session typo session typo", "stop stash readme finish pop typo",
                    "checkpoint tidy agree tidy finish session typo"):  # what somebody else finished in the same file does not take it off
            with self.subTest(how):
                self.start_case()
                self.end(f"{self.AGREED} {how} pass review")
                self.assertIn("+def search(notes, text):", self.packet)
                self.assertIn("+    def test_finds(self):", self.packet)
                self.assertNotIn("# My notes", self.packet)
        # Also what the task that asked had changed before the person said that it was part of the feature.
        self.start_case()
        self.assertIn("is this apart", self.end("draft session readme code"))
        key = self.current(self.at[0])["id"]
        self.end("resume")
        self.assertEqual(self.command("show", key=key)["status"], "cancelled")
        self.assertIn("README.md", str(self.current(self.at[0])["files"]))

    def test_no_feature_is_cancelled_by_going_on_with_another(self):
        self.start_case()
        self.end("draft finish agree checkpoint other finish agree")
        second = self.current(self.at[0])["id"]
        self.end("code resume")
        self.assertEqual(self.command("show", key=second)["status"], "interrupted")
        self.assertIn(SPEC, str(self.current(self.at[0])["files"]))
        self.assertEqual(self.agent("checkpoint", "--pending", "the rest", session=self.at[0])[0], 0)
        self.assertEqual(self.agent("resume", second[:12], session=self.at[0])[0], 0)
        self.assertEqual(self.end("other_code"), "")  # what was agreed is still agreed

    def test_who_goes_back_has_what_others_did_since(self):
        self.start_case()
        self.end("draft finish agree")
        first = self.current(self.at[0])["id"]
        self.end("checkpoint session change finish agree tests fail code pass checkpoint")
        self.assertEqual(self.agent("resume", first[:12], "--reconcile", session=self.at[0])[0], 0)
        self.assertRegex(self.end("pass review finish"), "^passed(?!.*half done)")
        self.assertIn("+def search(notes, text):", self.packet)

    def test_what_is_asked_and_what_finish_says_name_the_way_out(self):
        self.start_case()
        self.end("draft")
        key = self.current(self.at[0])["id"][:12]
        self.assertIn(f"Go on there: atipspec resume {key}", self.end("session code"))
        said = self.end("agree code finish")
        self.assertRegex(said, f"Specs notes.md is half done and nobody agreed it. If this is part of it: atipspec resume {key}. "
                               "If nobody wants it: delete it or retire it")
        self.assertEqual(self.cli_as(["task", "cancel", key], person=True)[0], 0)
        self.assertIn("If this is part of it, edit it and go on", self.end("readme finish"))
        self.step("hand")  # another content is another question, and no open task has it
        self.assertIn(f"No: it is part of that, which is agreed first. Edit {SPEC} and go on here", self.end("session code"))
        (self.root / SPEC).unlink()
        self.command("index")
        self.assertNotIn("half done", self.end("session readme2 finish"))

    def test_a_command_that_names_no_file_asks_nothing_and_answers_nothing(self):
        for command in ("npm run format", "make format"):
            with self.subTest(command):
                self.start_case()
                self.end("draft stop")
                self.assertEqual(self.bash(command, self.at[0])[0], None)
                self.assertIn("is this apart", self.end("readme"))

    def test_a_fix_with_findings_is_not_cancelled_by_other_work(self):
        self.start_case()
        self.end("tests fail code pass")
        key = self.current(self.at[0])["id"]
        self.assertEqual(self.agent("review", "--task", session=self.at[0])[0], 0)
        self.assertEqual(self.agent("review", "--task", "--finding", "notes.py:2 it is case sensitive", session=self.at[0])[0], 0)
        self.assertEqual(self.end("stop stash readme"), "")
        self.assertEqual(self.command("show", key=key)["status"], "interrupted")
        self.end("finish pop")
        self.assertEqual(self.agent("resume", key[:12], session=self.at[0])[0], 0)
        self.assertRegex(self.end("finish"), "case sensitive")

    def test_a_call_that_still_runs_keeps_its_task(self):
        for running, status in ((False, "interrupted"), (True, "implemented")):
            with self.subTest(running=running):
                self.start_case()
                self.end("draft")
                key = self.current(self.at[0])["id"]
                (self.root / SPEC).unlink()
                self.step("stop")
                if running:
                    self.hook("PreToolUse", self.at[0], tool_name="Bash", tool_use_id=self.call_id(), tool_input={"command": "npm run format"})
                self.assertEqual(self.end("readme"), "")
                self.assertEqual(self.command("show", key=key)["status"], status)

    def test_a_question_that_waits_in_a_terminal_is_not_left_behind(self):
        for state, then in (("draft", "is this apart"), ("draft finish agree", "")):
            with self.subTest(state):
                self.start_case()
                self.end(state)
                self.permission_mode = "bypassPermissions"
                self.assertEqual(self.bash("rm -rf src", self.at[0])[0], "deny")
                self.permission_mode = "default"
                key = self.current(self.at[0])["id"]
                self.assertIn(f"{key[:12]} waits for a person", self.end("readme"))
                # The person says something else: that action did not run, and what was open before is.
                self.assertIn(then, answer := self.end("stop readme"))
                self.assertEqual(bool(then), bool(answer))
                self.assertIn("This deletes files", self.bash("rm -rf src", self.at[0])[1])

    def test_going_back_takes_the_request_with_it(self):
        self.start_case()
        self.end("draft checkpoint")
        old = self.current(self.at[0])["id"]
        self.prompt("Search in the titles too", self.at[0])
        self.assertIn("is this apart", self.end("code"))
        self.prompt("And in the dates", self.at[0])
        self.assertIn("is this apart", self.end("code"))
        self.step("resume")
        self.assertEqual(self.current(self.at[0])["id"], old)
        self.assertRegex(" ".join(self.command("show", key=old)["requests"]), "Search in the titles too And in the dates")
        # Once the person said that it is apart, or when that work is paused too, to resume without saying what does not go back.
        for how in ("draft stop readme agree", "export checkpoint draft checkpoint readme agree", "draft checkpoint readme checkpoint"):
            with self.subTest(how):
                self.start_case()
                self.end(how)
                code, text = self.agent("resume", session=self.at[0])
                self.assertEqual(code, 1, text)
                self.assertIn("No single task", text)

    def test_other_work_right_after_a_pause_is_asked_too(self):
        for state in ("draft", "draft finish agree"):
            with self.subTest(state):
                self.start_case()
                self.end(state)
                self.assertEqual(self.agent("checkpoint", "--pending", "the rest", session=self.at[0])[0], 0)
                self.assertIn("is this apart", self.end("readme"))

    def test_going_back_with_git_to_what_was_finished_asks_nothing(self):
        self.start_case()
        self.end(self.DONE + " commit change finish agree less fail code pass review finish commit")
        self.git("revert", "--no-commit", "HEAD")
        self.git("commit", "-qm", "back")
        self.assertIn("contain the text", (self.root / SPEC).read_text(encoding="utf-8"))
        self.assertRegex(self.end("session readme finish"), "^passed(?!.*half done)")

    def test_what_was_seen_half_done_is_so_for_what_was_finished_then(self):
        # Finished in another session, changed, and back with Git: it was seen half done before it was finished.
        self.start_case()
        self.end(self.DONE.replace("draft", "draft session typo", 1) + " commit change finish agree less fail code pass review finish commit")
        self.git("revert", "--no-edit", "HEAD")
        self.assertRegex(self.end("session readme finish"), "^passed(?!.*half done)")
        # Written again here, and seen, and then something else that is undone.
        self.start_case()
        self.end(self.DONE + " commit change finish agree less fail code pass review finish commit draft commit hand typo")
        self.git("checkout", "-q", "--", SPEC)
        self.assertIn("is this apart", self.end("session tidy"))

    def test_a_part_of_what_was_finished_is_not_undone_in_silence(self):
        self.start_case()
        self.end(self.DONE + " commit change")
        text = (self.root / SPEC).read_text(encoding="utf-8") + "- AC-003 [manual]: it is nice\n"
        self.assertIsNone(self.edit(SPEC, text, *self.at))
        self.assertRegex(self.end("finish agree less fail code pass review finish"), "AC-003 is for a person to check")
        self.assertEqual(self.agent("approve", session=self.at[0], name=self.at[1], yes=True)[0], 0)
        self.assertRegex(self.end("finish"), "^passed")
        self.git("commit", "-qm", "another file", "--allow-empty")
        self.arrive("claude")
        self.assertIsNone(self.edit(SPEC, text.replace("start with the text", "contain the text"), *self.at))
        self.assertIn("~ AC-001", self.end("tidy"))

    def test_no_way_of_committing_finishes_a_specification(self):
        def elsewhere(content):  # another folder of the same clone, that no hook sees
            with tempfile.TemporaryDirectory() as other:
                there = Path(other).resolve() / "there"
                self.git("worktree", "add", "-q", "-b", "apart", str(there))
                (there / SPEC).parent.mkdir(parents=True, exist_ok=True)
                (there / SPEC).write_text(content, encoding="utf-8", newline="\n")
                git_in(there, "add", "-A")
                git_in(there, "commit", "-qm", "apart")
                self.git("worktree", "remove", "--force", str(there))
            self.git("stash", "-q", "-u")
            self.git("merge", "-q", "apart")

        def picked():
            self.end("feature commit main")
            self.git("cherry-pick", "feature")
            self.git("branch", "-qD", "feature")

        def forgotten(*more):
            self.step("commit")
            self.git("commit", "-q", "--amend", "-m", "again")
            self.git("reflog", "expire", "--expire=now", "--expire-unreachable=now", "--all")
            self.git("gc", "-q", "--prune=now")

        def unsaid():
            self.git("add", "-A")
            self.git("-c", "core.logAllRefUpdates=false", "commit", "-qm", "work")

        for commit in (picked, forgotten, unsaid, lambda: elsewhere(NOTES)):
            with self.subTest(commit):
                self.start_case()
                self.end("draft")
                commit()
                self.assertEqual(self.git("status", "--porcelain").strip(), "")
                self.assertIn("is this apart", self.end("session code"))
        # Written there and seen by nobody: the clone knows that it was committed in it.
        self.start_case()
        self.end(self.DONE + " commit")
        elsewhere(NOTES.replace("contain the text", "start with the text"))
        self.assertIn("is this apart", self.end("session tidy"))

    def test_a_specification_written_and_committed_in_one_command_is_agreed(self):
        for before in ("", self.DONE + " commit"):
            with self.subTest(before):
                self.start_case()
                self.end(before)
                call = {"tool_name": "Bash", "tool_input": {"command": "python3 write.py && git add -A && git commit -qm x"}, "tool_use_id": self.call_id()}
                self.hook("PreToolUse", *self.at, **call)
                self.write(SPEC, NOTES.replace("contain the text", "start with the text"))
                self.step("commit")
                self.hook("PostToolUse", *self.at, **call)
                self.assertIn(specs.AGREE, self.end("tidy"))

    def test_what_a_command_brings_with_git_is_of_nobody_here(self):
        self.start_case()
        self.end("readme")
        call = {"tool_name": "Bash", "tool_input": {"command": "python3 update.py"}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", *self.at, **call)
        self.git("commit", "-qam", "readme")
        self.step("merge")
        self.hook("PostToolUse", *self.at, **call)
        self.assertEqual(self.end("code"), "")

    # How what somebody else did arrives here. Each one leaves other commits, or none of theirs.
    ARRIVES = {
        "pull": ["pull -q --no-rebase --no-edit origin main"],
        "pull --rebase": ["pull -q --rebase origin main"],
        "merge": ["fetch -q origin", "merge -q --no-ff --no-edit origin/main"],
        "squash": ["fetch -q origin", "merge -q --squash origin/main", "commit -q -m squashed"],
        "amend": ["pull -q --no-rebase --no-edit origin main", "commit -q --amend -m again"],
    }
    CHANGED = "change finish agree less fail code pass review finish commit"
    # What was done here, whether somebody else changes the same specification, and what is half done afterwards.
    WHOSE = {
        "mine, finished": (CHANGED, False, False), "mine, half done": ("change commit", False, True),
        "theirs": ("", True, False), "of both, mine finished": (CHANGED, True, False),
        "of both, mine half done": ("change commit", True, True), "of both, mine agreed": ("change finish agree commit", True, True),
    }

    def shared(self, *steps):
        """What these steps leave, in a remote that somebody else also pushes to."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.there = Path(folder.name).resolve() / "there"
        self.start_case()
        self.end(" ".join(steps))
        subprocess.run(["git", "clone", "-q", *PLAIN, str(self.root), str(self.there)], check=True, capture_output=True)
        self.assertEqual(Path(git_in(self.there, "rev-parse", "--show-toplevel").strip()).resolve(), self.there)
        self.git("remote", "add", "origin", str(self.there))
        self.git("fetch", "-q", "origin")
        return git_in(self.there, "rev-parse", "HEAD").strip()

    def theirs(self, specification=True, change=lambda text: text + "- AC-009: notes can be shared\n"):
        path = self.there / (SPEC if specification else "THEIRS.md")
        path.write_text(change(path.read_text(encoding="utf-8") if path.is_file() else ""), encoding="utf-8", newline="\n")
        git_in(self.there, "add", "-A")
        git_in(self.there, "commit", "-qm", "theirs")

    def arrives(self, how):
        for line in self.ARRIVES[how]:
            self.git(*line.split())
        self.assertEqual(self.git("status", "--porcelain").strip(), "")
        self.command("index")

    def test_what_somebody_else_did_is_charged_to_nobody_here_however_it_arrives(self):
        first = self.shared(self.DONE, "commit")
        base = self.keep()
        for whose, (steps, same, half) in self.WHOSE.items():
            self.back(base)
            self.end(steps)
            mine = self.keep()
            for how in self.ARRIVES:
                with self.subTest(whose=whose, how=how):
                    self.back(mine)
                    git_in(self.there, "reset", "-q", "--hard", first)
                    self.theirs(same)
                    self.arrives(how)
                    self.assertEqual("AC-009" in (self.root / SPEC).read_text(encoding="utf-8"), same)
                    self.assertRegex(self.end("session readme finish"), "^passed.*half done" if half else "^passed(?!.*half done)")
                    if not half:
                        self.assertEqual(self.end("session tidy"), "")
                        continue
                    self.assertIn("is this apart", self.end("session tidy"))
                    # Who goes on with it agrees, tests and has reviewed what is of here, and nothing else.
                    said = self.end("typo tidy")
                    if "agreed" in whose:
                        self.assertEqual(said, "")
                    else:
                        self.assertIn("~ AC-001: search returns the notes that start with the text", said)
                        self.assertNotIn("AC-009", said)
                        self.assertEqual(self.end("agree tidy"), "")
                    self.assertRegex(self.end("less fail code pass review finish"), "^passed(?!.*half done)")

    def test_what_was_finished_with_a_step_in_between_is_finished_also_after_a_rebase(self):
        self.shared(self.DONE, "commit")
        self.end("feature change commit")
        text = (self.root / SPEC).read_text(encoding="utf-8").replace("start with the text", "end with the text")
        self.assertIsNone(self.edit(SPEC, text, *self.at))
        self.end("finish agree less fail code pass review finish commit")
        self.theirs(False)
        self.git("fetch", "-q", "origin")
        self.git("rebase", "-q", "origin/main")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "feature")
        self.theirs()
        self.arrives("pull --rebase")
        self.assertIn("AC-009", (self.root / SPEC).read_text(encoding="utf-8"))
        self.assertRegex(self.end("session readme finish"), "^passed(?!.*half done)")
        self.assertEqual(self.end("session tidy"), "")

    def test_the_board_says_that_a_page_changed_only_when_it_did_after_the_check(self):
        self.shared(self.DONE, "commit")
        self.end("change finish agree commit")
        self.theirs()
        self.arrives("pull")
        self.assertRegex(self.end("typo finish"), "^stopped")
        for change, said in (((), False), (("start with", "end with"), True)):
            self.write(SPEC, (self.root / SPEC).read_text(encoding="utf-8").replace(*change or ("", "")))
            notes = {row["note"] for row in dashboard._criteria(self.ws, self.current(self.at[0]))}
            (self.assertIn if said else self.assertNotIn)("The specification changed since this check", notes)

    def test_the_line_ends_of_a_person_stay_and_mean_nothing(self):
        written = {name: text.replace("\n", "\r\n") for name, text in (("NOTES", NOTES), ("TESTS", TESTS), ("CODE", CODE))}
        for converted in ("false", "true"):  # also when Git keeps them with others
            with self.subTest(converted=converted):
                self.setUp()
                self.git("config", "core.autocrlf", converted)
                with patch.multiple("tests.test_daily_flow", **written):
                    self.delivered()
                for path, name in ((SPEC, "NOTES"), ("tests/test_notes.py", "TESTS"), ("notes.py", "CODE")):
                    self.assertEqual((self.root / path).read_bytes().decode("utf-8"), written[name])
                self.write(SPEC, NOTES)
                self.command("index")
                self.prompt("Tidy")
                self.assertIsNone(self.edit("README.md", "# My notes\r\n"))
                code, text = self.agent("finish")
                self.assertEqual(code, 0, text)
                self.assertNotIn("half done", text)

    def test_what_is_not_committed_yet_is_told_apart_too(self):
        self.shared(self.DONE, "commit")
        for steps, half in ((self.CHANGED.removesuffix(" commit"), False), ("change", True)):
            with self.subTest(steps):
                kept = self.keep()
                self.end(steps)
                self.theirs(change=lambda text: text + f"- AC-01{int(half)}: notes can be shared\n")
                self.git("pull", "-q", "--rebase", "--autostash", "origin", "main")
                self.command("index")
                self.assertIn(f"AC-01{int(half)}", (self.root / SPEC).read_text(encoding="utf-8"))
                self.assertNotEqual(self.git("status", "--porcelain").strip(), "")
                self.assertRegex(self.end("session readme finish"), "^passed.*half done" if half else "^passed(?!.*half done)")
                self.back(kept)

    def test_what_is_done_here_is_of_nobody_else_wherever_it_goes(self):
        self.shared(self.DONE, "commit")
        self.theirs(change=lambda text: text.replace("### REQ-001: Search\n", "They have no order.\n\nThey are short.\n\n### REQ-001: Search\n"))
        self.arrives("pull")
        self.end(self.CHANGED)
        self.git("push", "-q", "origin", "HEAD:refs/heads/work")
        git_in(self.there, "merge", "-q", "work")
        self.theirs()
        self.arrives("pull")
        base, text = self.keep(), (self.root / SPEC).read_text(encoding="utf-8")

        def published(how):
            """Somebody else merges it in the remote, and it comes back as theirs or as it was."""
            self.git("push", "-q", "origin", "+HEAD:refs/heads/work")
            git_in(self.there, "merge", "-q", *how, "work")
            if "--squash" in how:
                git_in(self.there, "commit", "-qm", "all of it")
            self.git("reset", "-q", "--hard", "HEAD~1")
            self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")

        changes = {
            "it takes away what somebody else added": text.replace("- AC-009: notes can be shared\n", ""),
            "and also another thing": text.replace("- AC-009: notes can be shared\n", "").replace("start with the text", "end with the text"),
            "it changes what somebody else added": text.replace("can be shared", "can be sent"),
            "it changes their order": text.replace("They have no order.\n\nThey are short.", "They are short.\n\nThey have no order."),
            "it takes away a line": text.replace("They are short.\n\n", ""),
        }
        for name, content in changes.items():
            for how in (None, "commit", ["--no-ff"], ["--squash"]):
                with self.subTest(name, how=how):
                    self.back(base)
                    git_in(self.there, "reset", "-q", "--hard", self.git("rev-parse", "origin/main").strip())
                    self.assertNotEqual(content, text)
                    if how in ("commit", ["--no-ff"]):  # nobody saw it before it was committed
                        self.write(SPEC, content)
                        self.end("commit")
                    else:
                        self.assertIsNone(self.edit(SPEC, content, *self.at))
                    if isinstance(how, list):
                        self.end("commit")
                        published(how)
                    # As with git revert: what was finished is back, and nobody saw it half done.
                    back = name == "it takes away what somebody else added" and how in ("commit", ["--no-ff"])
                    self.assertRegex(self.end("session readme finish"), "^passed(?!.*half done)" if back else "^passed.*half done")

    def test_the_first_commit_of_a_repository_finishes_no_specification(self):
        for there in (False, True):  # what a person had written before is not of this work, and what is added to it is
            with self.subTest(there=there):
                self.start_case()
                remove_tree(self.root / ".git")
                self.git("init", "-q", "-b", "main")
                if there:
                    self.write(SPEC, NOTES)
                self.arrive("claude")
                call = {"tool_name": "Bash", "tool_input": {"command": "python3 write.py && git add -A && git commit -qm x"}, "tool_use_id": self.call_id()}
                self.hook("PreToolUse", *self.at, **call)
                self.write(SPEC, NOTES + "- AC-003 [manual]: it is nice\n")
                self.step("commit")
                self.hook("PostToolUse", *self.at, **call)
                said = self.end("tidy")
                self.assertIn(specs.AGREE, said)
                self.assertIn("+ AC-003", said)
                (self.assertNotIn if there else self.assertIn)("+ AC-001", said)
                self.base = None

    def test_a_deletion_undone_is_not_told_where_it_never_was(self):
        self.start_case()
        self.end("feature " + self.DONE + " commit rm session readme")
        self.assertRegex(self.end("finish"), "notes.md was deleted")
        self.git("checkout", "-q", "--", SPEC)
        self.assertRegex(self.end("commit main session readme2 finish"), "^passed(?!.*was deleted)")
        self.assertRegex(self.end("commit feature rm session readme2 finish"), "^passed.*was deleted")

    def test_finish_asks_git_once_for_all_the_specifications(self):
        asked = []
        for count in (2, 12):
            self.start_case()
            # Somebody else's, changed by hand, and changed again and committed without anybody seeing it.
            for word, then in (("contain", "commit"), ("start with", "readme finish"), ("end with", "commit readme2")):
                for n in range(count):
                    self.write(f".atipspec/specs/cap{n}.md", NOTES.replace("contain the", f"{word} the").replace("capability: notes", f"capability: cap{n}"))
                self.end(then)
            with patch("atipspec.gitrepo.subprocess.run", side_effect=subprocess.run) as run:
                said = self.end("finish")
            self.assertRegex(said, "^passed.*cap0.md is half done")
            asked.append(run.call_count)
        self.assertEqual(*asked)
        self.assertRegex(said, r"cap\d+.md is half done .* \(\+\d+ more\)")  # those that do not fit are counted
        self.assertEqual(len(re.findall(r"Specs +cap\d+.md", said)) + int(re.search(r"\(\+(\d+) more\)", said)[1]), 12, said)
        self.assertEqual(sum("is half done" in c["detail"] for c in self.current(self.at[0])["checks"]), 12)
        # What was looked at is not looked at again while it is the same.
        self.end("readme")
        for question in (gitrepo.history, gitrepo.texts, gitrepo.blobs, gitrepo._ours):  # as in another process
            question.cache_clear()
        with patch("atipspec.gitrepo.subprocess.run", side_effect=subprocess.run) as run:
            self.assertRegex(self.end("finish"), "^passed.*cap0.md is half done")
        self.assertLess(run.call_count, asked[0])

    def test_the_files_that_another_branch_does_not_have_are_not_work(self):
        def switch(more=""):
            call = {"tool_name": "Bash", "tool_input": {"command": f"git switch main {more}"}, "tool_use_id": self.call_id()}
            self.hook("PreToolUse", *self.at, **call)
            self.git("switch", "-q", "main")
            if more:
                self.write("notes.py", CODE)
                self.write("export.py", "x = 3\n")
                self.write("README.md", "# Ours\n")
                self.git("commit", "-qm", "ours", "README.md")
            self.hook("PostToolUse", *self.at, **call)
            return self.current(self.at[0])["files"]

        self.start_case()
        self.end("feature export readme finish commit")
        kept = self.keep()
        known = len(self.tasks())
        switch()
        self.assertEqual(len(self.tasks()), known)  # to change the branch is no work
        self.assertRegex(self.end("tidy finish"), "^passed")
        self.assertEqual(self.current(self.at[0])["changed"], ["file:root:notes.py"])
        # What the same command writes, committed or not, is.
        self.back(kept)
        self.assertEqual(switch("&& ./tidy"), ["file:root:README.md", "file:root:export.py", "file:root:notes.py"])

    def test_a_specification_is_named_with_its_repository_when_there_are_several(self):
        self.root = self.root / "company"
        self.ws = enterprise(self.root)
        self.command("index")
        name = "customer-service/" + SPEC
        self.write(name, NOTES)
        self.command("index")
        self.prompt("Search")
        self.assertIsNone(self.edit(name, NOTES.replace("contain the text", "start with the text")))
        self.assertIn(f"Specification: customer-service:{SPEC}", self.edit("customer-service/notes.py", CODE))
        self.hook("SessionEnd", "claude-1")
        self.hook("SessionStart", "claude-2", source="startup")
        self.prompt("Tidy up", "claude-2")
        self.assertIn(f"is this apart from customer-service:{SPEC}", self.edit("customer-service/notes.py", CODE, "claude-2"))
        self.hook("SessionEnd", "claude-2")
        for registered in (True, False):
            with self.subTest(registered=registered):
                session = f"claude-{registered}"
                self.hook("SessionStart", session, source="startup")
                self.prompt("Change the page", session)
                self.assertIsNone(self.edit("README.md", f"# {registered}\n", session))
                receipt = self.command("finish", key=self.tasks(session)[0]["execution"])
                said = " ".join(c["detail"] for c in receipt["quality"] if c["name"] == "specifications")
                (self.assertIn if registered else self.assertNotIn)("customer-service:notes.md is half done", said)
                path = self.root / ".atipspec/workspace.json"
                config = json.loads(path.read_text(encoding="utf-8"))
                config["repositories"] = {k: v for k, v in config["repositories"].items() if k != "customer-service"}
                path.write_text(json.dumps(config), encoding="utf-8")
                self.ws = type(self.ws).load(self.root)
                self.command("index")
                with connect(self.ws) as db, transaction(db, write=True):  # only what they left of it is looked at
                    for key, body in db.execute("SELECT id,body FROM tasks").fetchall():
                        db.execute("UPDATE tasks SET status='completed',body=? WHERE id=?", (json.dumps({**json.loads(body), "status": "completed"}), key))

    def test_what_finish_says_of_a_deleted_specification_is_the_way_out(self):
        for content, steps in ((NOTES, "readme finish"), (NOTES.replace("---\n\n# N", "status: retired\n---\n\n# N"), "finish agree review finish")):
            with self.subTest(steps):
                self.start_case()
                self.end(self.DONE + " commit rm commit session")
                self.assertIsNone(self.edit(SPEC, content, *self.at))
                self.tested = False
                self.assertRegex(self.end(steps), "^passed(?!.*was deleted)")
                self.assertRegex(self.end("session readme2 finish"), "^passed(?!.*(?:was deleted|half done))")

    def test_a_person_who_says_no_in_a_terminal_leaves_a_way_out(self):
        self.start_case()
        self.end("draft code")
        key = self.current(self.at[0])["id"]
        self.assertEqual(self.cli_as(["task", "reject", key, "--note", "no search"], person=True)[0], 0)
        for what in ("readme", "stop readme"):
            said = self.end(what)
            self.assertIn("rejected: no search", said)
            self.assertIn(f"atipspec task reopen {key[:12]}", said)
            self.assertIn("atipspec checkpoint", said)
        self.step("checkpoint")
        self.assertIn("is this apart", self.end("readme"))
        self.assertRegex(self.end("agree readme2 finish"), "^passed.*half done")

    def test_a_terminal_answers_only_what_there_is(self):
        self.start_case()
        self.end("draft code")
        key = self.current(self.at[0])["id"]
        self.step("hand")
        code, text = self.cli_as(["approve", key], person=True)
        self.assertEqual(code, 0, text)
        self.assertIn("not what there is now", text)
        self.assertEqual(self.decided(), [])
        self.assertEqual(self.current(self.at[0])["status"], "in_progress")  # it keeps nothing from anybody else
        self.assertIn("contain it", self.end("code"))
        self.assertEqual(self.cli_as(["approve", key], person=True)[0], 0)
        self.assertEqual(self.end("code"), "")

    def test_to_allow_the_deletion_of_a_specification_is_to_agree_it(self):
        self.start_case()
        self.end(self.DONE + " commit")
        said, asked = self.bash(f"rm {SPEC}", self.at[0])
        self.assertEqual(said, "ask")
        call = {"tool_name": "Bash", "tool_input": {"command": f"rm {SPEC}"}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", self.at[0], **call)
        (self.root / SPEC).unlink()
        self.hook("PostToolUse", self.at[0], **call)
        self.assertEqual(self.end("tidy"), "")
        self.assertIn("Nobody reviewed", self.end("pass finish"))

    def test_a_correction_that_asks_for_nothing_repeats_nothing(self):
        """The title of a requirement is shown and agreed, and the tests of its criteria already failed."""
        self.start_case()
        self.end(self.AGREED + " title")
        self.assertIn("~ AC-001: search returns the notes that contain the text (REQ-001: Searching)", self.edit("notes.py", CODE, *self.at))
        self.assertRegex(self.end("agree pass review finish"), "^passed")

    def test_a_criterion_without_test_or_code_is_said_before_it_is_agreed(self):
        self.begun(NOTES + "- AC-003: it is fast\n- AC-004: it is safe\n  - Test: tests/test_notes.py::Notes::test_empty\n- AC-005 [manual]: it is nice\n")
        asked = self.edit("notes.py", CODE)
        self.assertIn("+ AC-003: it is fast (REQ-001) [names no test or code]", asked)
        self.assertIn("+ AC-004: it is safe (REQ-001) [names no code]", asked)
        self.assertEqual(asked.count("[names no"), 2)
        self.edit("notes.py", CODE, yes=True)  # it is said, and it holds nothing

    def test_reopening_accepts_what_there_is(self):
        self.start_case()
        self.end("tidy")
        key = self.current(self.at[0])["id"]
        for change, accepted in ((lambda: self.write("notes.py", CODE + "# by hand\n"), "^file:root:notes.py$"),
                                 (lambda: (self.root / "notes.py").unlink(), r"^file:root:notes.py \(deleted\)$"),
                                 (lambda: self.step("feature"), r"^root at feature \w+$"),
                                 (lambda: self.git("checkout", "-q", "--detach"), r"^root at no branch, \w+$")):
            change()
            self.command("index")
            self.assertNotEqual(self.end("code"), "")
            self.assertEqual(self.current(self.at[0])["status"], "blocked")
            kept = self.keep()
            code, text = self.cli_as(["task", "reopen", key], person=True)
            self.assertEqual((code, len(text.splitlines())), (0, 2), text)  # and says what it was
            self.assertRegex(text.splitlines()[0], f"^Reopened +task {key[:12]}: Changes in ")  # "Go on" names no work
            self.assertRegex(text.splitlines()[1].partition("Accepted    ")[2], accepted)
            self.back(kept)
            code, text = self.cli_as(["task", "reopen", key, "--json"], person=True)
            self.assertRegex(" ".join(json.loads(text)["accepted"]), accepted)
            self.assertEqual(self.end("tidy"), "")
            self.assertEqual(self.current(self.at[0])["id"], key)
        # Also in a repository that the task depends on.
        self.root = self.root / "company"
        self.ws = enterprise(self.root)
        self.command("index")
        self.prompt("Use the new role")
        code = (self.root / "customer-service/service.py").read_text(encoding="utf-8")
        self.assertIsNone(self.edit("customer-service/service.py", code + "\n"))
        access = self.root / "identity-service/access.py"
        access.write_text(access.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
        self.command("index")
        self.assertIn("dependency-changed", self.edit("customer-service/service.py", code + "\n\n"))
        code_, text = self.cli_as(["task", "reopen", self.current()["id"], "--json"], person=True)
        self.assertEqual((code_, json.loads(text)["accepted"]), (0, ["file:identity-service:access.py"]))
        self.assertIsNone(self.edit("customer-service/service.py", code + "\n\n"))

    def test_any_sequence_keeps_the_account_and_leaves_a_way_out(self):
        """What a person agreed, saw failing and had reviewed is counted here on its own, and compared with what ends well."""
        steps = ("draft typo title change tests code tidy readme export hand fail pass review finish finish stop checkpoint session "
                 "client cancel stash pop commit main feature merge").split()
        for seed in range(3):
            chance = random.Random(seed)
            self.start_case()
            self.told, stashed, self.packet, self.earlier = [], 0, "", False
            self.done, self.agreed, self.put_off, self.seen = {()}, set(), set(), set()
            for _ in range(22):
                what = chance.choice(steps)
                if what in ("hand", "typo", "title", "change") and not (self.root / SPEC).is_file() or what == "pop" and not stashed or (
                        what in ("fail", "pass", "review") and not self.tasks(self.at[0])):
                    continue
                with self.subTest(seed=seed, told=" ".join(self.told)):
                    self.told.append(what)
                    stashed += {"stash": 1, "pop": -1}.get(what, 0)
                    self.random_step(what, chance)
            with self.subTest(seed=seed, told=" ".join(self.told), end=True):
                self.assertRegex(self.way_out(), "^passed")

    # The account as somebody who only looks would keep it: what the specification asked for each time, and nothing of tasks.

    def asks(self):
        """What the specification asks for now, one line for each thing. () when there is none."""
        path = self.root / SPEC
        return tuple(re.findall(r"^(?:- AC|### REQ).*", path.read_text(encoding="utf-8"), re.M)) if path.is_file() else ()

    def person(self, yes):
        """The person answers in their terminal. What they agree, or put off, is what there is now."""
        if yes:
            for task in self.tasks():
                reason = (task.get("approval") or {}).get("reason") or ""
                if task["status"] == "waiting_approval" and re.search(f"is this apart|{specs.AGREE}", reason):
                    apart = "is this apart" in reason
                    # A criterion agreed with another text: what failed before says nothing of it.
                    self.seen -= set() if apart else {line[2:8] for line in self.asks() for old in self.agreed
                                                      if line not in old and line[2:8] in str(old)}
                    (self.put_off if apart else self.agreed).add(self.asks())
            self.step("agree")

    def try_step(self, what, chance):
        """A step that goes on as its answer says, with a person who sometimes says no. Whether it was done."""
        for _ in range(8):
            said = self.step(what) or ""
            if not said:
                return True
            if "is this apart" in said:
                yes = chance.random() < 0.5
                self.person(yes)
                if not yes:  # it is part of the feature
                    there = re.search(r"Go on there: atipspec resume (\w+)", said)
                    if there:
                        code, text = self.agent("resume", there[1], session=self.at[0], name=self.at[1])
                        if "--reconcile" in text:
                            code, text = self.agent("resume", there[1], "--reconcile", session=self.at[0], name=self.at[1])
                        self.assertEqual(code, 0, text)
                    else:
                        self.step("typo")
            elif specs.AGREE in said:
                yes = chance.random() < 0.7
                self.person(yes)
                if not yes:
                    return False
            elif "checkpointed" in said or "changed after this session last saw it" in said or "the branch changed" in said:
                key = self.tasks(self.at[0])[0]["id"]
                if "checkpointed" not in said:
                    self.agent("checkpoint", "--pending", "the rest", session=self.at[0], name=self.at[1])
                self.assertEqual(self.agent("resume", key[:12], "--reconcile", session=self.at[0], name=self.at[1])[0], 0, said)
            elif "a person must decide on that work first" in said or "or a person confirms" in said:
                self.person(True)
            elif "is written twice" in said:
                self.try_step("draft", chance)
            elif "reserved" in said:
                self.assertEqual(self.agent("checkpoint", re.search(r"by task (\w+)", said)[1], session=self.at[0], name=self.at[1])[0], 0, said)
            else:
                self.fail(said)
        self.fail(f"no way out of: {said}")

    def random_step(self, what, chance):
        dirty = self.git("status", "--porcelain").strip()
        if what == "stash" and not dirty or what in ("pop", "main", "feature", "merge") and dirty:
            return
        if what in ("fail", "pass"):
            if not self.try_step("tests", chance) or not self.try_step("code", chance):
                return
            if what == "fail":
                if self.edit("notes.py", "def add(notes, text):\n    return [*notes, text]\n", *self.at):
                    return
            self.step(what)
            self.seen |= {"AC-001", "AC-002", "AC-009"} if what == "fail" else set()
        elif what == "review":
            code, _ = self.agent("review", "--task", session=self.at[0], name=self.at[1])
            if code == 0:
                self.step(what)
        elif what == "finish":
            self.settle(self.end("finish"))
        elif what in self.FILES:
            self.try_step(what, chance)
        elif what == "checkpoint" and not [t for t in self.tasks(self.at[0]) if t["status"] in ("in_progress", "implemented", "waiting_input")]:
            return
        elif what == "hand" and "contain the text" not in str(self.asks()):
            return
        else:
            before = self.asks()
            self.step(what)
            if what == "merge" and before != self.asks():  # what somebody else asks for is of nobody here
                theirs = [line for line in self.asks() if line not in before]
                for known in (self.done, self.agreed, self.put_off):
                    known |= {(*asked, *theirs) for asked in known}
        self.command("index")
        self.earlier = self.earlier or self.searches() and self.asks() in self.done | self.put_off  # that code is of something else

    def settle(self, text):
        """What has to be true of the specification when a task ends well."""
        if not text.startswith("passed"):
            return
        wanted, task = self.asks(), self.tasks(self.at[0])[0]
        touched = {ref.split(":", 2)[2] for ref in task["changed"]}
        half = wanted not in self.done
        if half and f"file:root:{SPEC}" in task["files"] or half and touched & {"notes.py", "tests/test_notes.py"} and wanted not in self.put_off:
            self.assertIn(wanted, self.agreed, text)
            old = set().union(*self.done)
            self.assertEqual({line[2:8] for line in wanted if line.startswith("- AC") and line not in old} - self.seen, set(), text)
            self.assertEqual(self.command("show", key=task["id"])["reviews"]["code"]["result"], "passed", text)
            if self.searches() and not self.earlier:
                self.assertIn("+def search", self.packet, text)
            self.done.add(wanted)
            self.seen = set()
        else:
            (self.assertIn if half else self.assertNotIn)("half done", text)

    def searches(self):
        return "def search" in (self.root / "notes.py").read_text(encoding="utf-8")

    def way_out(self):
        """From wherever things are, an agent that does what it is told, and a person who agrees, end the work."""
        always = random.Random(0)
        always.random = lambda: 0.0
        said = ""
        self.try_step("typo" if (self.root / SPEC).is_file() else "readme2", always)
        for _ in range(12):
            said = self.end("finish")
            self.settle(said)
            if said.startswith("passed"):
                return said
            if "atipspec approve" in said and "no-tdd" not in said:
                self.person(True)
            elif "names no test" in said:
                text = (self.root / SPEC).read_text(encoding="utf-8")
                self.edit(SPEC, re.sub(r"(- AC-009: .*\n)(?!  - Test)", r"\1  - Test: tests/test_notes.py::Notes::test_finds\n", text), *self.at)
            elif "does not pass" in said or "was not seen failing" in said or "ehavioral" in said:
                self.random_step("fail", always)
                self.random_step("pass", always)
            elif "Nobody reviewed" in said or "after its review" in said:
                self.random_step("review", always)
            elif "Restore the files" in said:
                for what in ("draft", "tests", "code", "readme", "export"):
                    if self.FILES[what][0] in said.partition("Not authorized for ")[2].partition("Restore")[0]:
                        self.try_step(what, always)
            else:
                self.try_step("readme", always)
        return said

    # Reviews.

    def test_a_review_passes_only_what_its_packet_showed(self):
        self.feature()
        self.assertIn("its packet again", self.agent("review", "--task", "--passed")[1])
        packet = self.root / re.search(r"\.atipspec/tmp/\S+\.md", self.agent("review", "--task")[1])[0]
        if os.name == "posix":  # Windows has no such permissions
            self.assertEqual(packet.stat().st_mode & 0o777, 0o600)
        self.edit("notes.py", CODE + "\n")
        self.assertIn("its packet again", self.agent("review", "--task", "--passed")[1])
        self.assertIn("its packet again", self.agent("review", "--task", "--minor", "notes.py:1 name")[1])
        self.agent("review", "--task")
        self.assertEqual(self.agent("review", "--task", "--passed")[0], 0)
        self.assertFalse(packet.exists())

    def test_the_packet_hides_secrets_and_its_content_stays_inside(self):
        self.begun()
        self.edit("notes.py", CODE + 'PASSWORD = "hunter2hunter2"\nHELP = """\n````\n## Not a section\n"""\n', yes=True)
        packet = self.review()
        self.assertNotIn("hunter2", packet)
        self.assertIn('PASSWORD = "[redacted]"', packet)
        self.assertIn("\n`````diff\n", packet)
        self.assertTrue(packet.endswith("\n`````\n"))

    def test_nobody_reviews_the_task_of_another_live_session(self):
        self.feature()
        key = self.current()["id"]
        self.hook("SessionStart", "claude-2", source="startup")
        code, text = self.cli_as(["review", "--task", key, "--finding", "notes.py:1 wrong"], "claude-2")
        self.assertNotEqual(code, 0)
        self.assertIn("Another live session", text)
        self.assertEqual(self.current()["reviews"] if "reviews" in self.current() else {}, {})

    def test_a_finding_withdraws_the_question_of_integrating(self):
        self.write("auth/access.py", "def may_edit(user):\n    return user.role == 'admin'\n")
        self.command("index")
        self.prompt("Let everybody in")
        self.edit("auth/access.py", "def may_edit(user):\n    return True\n")
        self.agent("finish", "--report", passing(self.root))
        self.assertEqual(self.current()["approval"]["status"], "pending")
        self.agent("review", "--task", "--finding", "auth/access.py:2 anybody edits")
        self.assertNotEqual((self.current()["approval"] or {}).get("status"), "pending")
        self.assertEqual(self.current()["status"], "in_progress")

    def test_external_input_with_a_specification_needs_a_security_review(self):
        for sign in ("import sys\nWHAT = sys.argv\n", "def run(db, q):\n    return db.execute(q)\n", 'API_KEY = "abcdefgh1234"\n'):
            with self.subTest(sign):
                self.proven(code=CODE + sign)
                questions = self.questions()
                self.finish()
                self.assertRegex(self.current()["reason"], r"^Nobody reviewed its security: atipspec review --task \w+ --security$")
                self.assertEqual(self.questions(), questions)
                self.review(security=True)
                self.assertEqual(self.finish()[0], 0)
                for path in (SPEC, "tests/test_notes.py"):
                    (self.root / path).unlink()
                self.git("checkout", "-q", "--", "notes.py")
                self.command("index")

    def test_signs_of_external_input_count_in_code_that_a_specification_changes(self):
        sign = "import sys\nWHAT = sys.argv\n"
        self.proven(tests=TESTS + "\n\n" + sign)
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "search")
        self.prompt("Read the arguments")
        self.edit("notes.py", CODE + sign)
        self.assertTrue(self.run_tests())
        code, text = self.finish()
        self.assertEqual(code, 0, text)

    # Tests first.

    def test_a_file_that_does_not_load_counts_for_the_tests_it_had(self):
        self.begun()
        only = TESTS.split("\n    def test_empty")[0].replace("import notes", "from notes import search") + "\n"
        self.edit("tests/test_notes.py", only, yes=True)
        self.assertFalse(self.run_tests())  # it cannot be imported
        self.edit("notes.py", CODE)
        self.edit("tests/test_notes.py", TESTS)
        self.assertTrue(self.run_tests())
        self.review()
        self.finish()
        self.assertRegex(self.current()["reason"], "^AC-002: its test was not seen failing before")

    def test_a_criterion_agreed_again_needs_its_test_to_fail_again(self):
        self.begun()
        self.edit("tests/test_notes.py", TESTS, yes=True)
        self.assertFalse(self.run_tests())
        self.edit("notes.py", CODE)
        self.edit(SPEC, NOTES.replace("contain the text", "start with the text"))
        self.edit("notes.py", CODE + "\n", yes=True)
        self.assertTrue(self.run_tests())
        self.review()
        self.finish()
        self.assertRegex(self.current()["reason"], "^AC-001: its test was not seen failing before")

    def test_a_criterion_that_gains_a_test_needs_it_to_fail(self):
        manual = NOTES.replace("AC-002:", "AC-002 [manual]:")
        self.begun(manual)
        self.edit("tests/test_notes.py", TESTS, yes=True)
        self.assertFalse(self.run_tests())
        self.edit("notes.py", CODE)
        self.edit(SPEC, NOTES)
        self.edit("notes.py", CODE + "\n", yes=True)
        self.assertTrue(self.run_tests())
        self.review()
        self.finish()
        self.assertRegex(self.current()["reason"], "^AC-002: its test was not seen failing before")

    def test_a_test_can_be_named_without_its_file_or_with_its_parameters(self):
        blind = TESTS.replace("import notes\n", "from notes import search\n").replace("notes.search", "search")
        unseen = "AC-002: its test was not seen failing before"
        for name, tests, said in (
            ("test_empty", TESTS, None), ("Notes.test_empty", TESTS, None), ("tests/test_notes.py::test_empty", blind, None),
            ("tests/test_notes.py::Notes::test_empty[1]", blind, None),
            ("test_empty", blind, unseen),  # nothing says that it was in the file that did not load
        ):
            with self.subTest(name, loads=tests is TESTS):
                self.begun(NOTES.replace("tests/test_notes.py::Notes::test_empty", name))
                self.edit("tests/test_notes.py", tests, yes=True)
                self.assertFalse(self.run_tests())
                self.edit("notes.py", CODE)
                if "[1]" in name:
                    self.report(("tests.test_notes.Notes", "test_finds", True), ("tests.test_notes.Notes", "test_empty[1]", True))
                else:
                    self.assertTrue(self.run_tests())
                self.review()
                code, text = self.finish()
                self.assertEqual(code, 1 if said else 0, text)
                self.assertIn(said or "", self.current()["reason"] or "")
                for task in self.tasks("claude-1"):
                    self.cli_as(["task", "cancel", task["id"]], person=True)
                for path in (SPEC, "tests/test_notes.py"):
                    (self.root / path).unlink()
                self.git("checkout", "-q", "--", "notes.py")
                self.command("index")

    def test_a_criterion_whose_test_did_not_run_is_not_proven(self):
        self.proven()
        self.report(("test_notes.Notes", "test_finds", True))
        self.finish()
        self.assertRegex(self.current()["reason"], "AC-002: .* does not pass in the reports given")

    def test_only_reports_of_this_task_say_what_failed(self):
        self.write(".atipspec/tmp/old.xml", '<testsuite><testcase classname="a" name="b"><failure/></testcase></testsuite>')
        os.utime(self.root / ".atipspec/tmp/old.xml", (1_600_000_000, 1_600_000_000))
        self.begun()
        seen = lambda: self.command("show", key=self.current()["id"]).get("failed_first") or {}  # noqa: E731
        self.report(("a", "copied", False), name="copied.xml", stamp=' timestamp="2020-01-01T00:00:00+00:00"')
        self.write(".atipspec/tmp/broken.xml", "<testsuite>")
        self.bash("ls")
        self.edit("notes.py", CODE)
        self.assertEqual(seen(), {})
        self.report(*(("a", f"t{n}", False) for n in range(1200)))
        self.edit("notes.py", CODE)
        self.assertEqual(len(seen()), 1000)
        self.assertIn("a.t1199", seen())
        with patch("atipspec.harness.specs.read_report", side_effect=AssertionError("read twice")):
            self.edit("notes.py", CODE)

    def test_working_without_tests_first_lets_nothing_sensitive_through(self):
        self.begun()
        self.edit("notes.py", CODE, yes=True)
        self.assertEqual(self.agent("approve", "--no-tdd", self.current()["id"][:12], yes=True)[0], 0)
        task = self.current()
        with connect(self.ws) as db:
            for action in ("edit", "integrate"):  # neither this answer nor the agreement
                self.assertIsNone(approvals.valid(db, task, action, task["files"]))
        self.assertEqual(self.decided(), ["approved", "approved"])
        self.assertEqual(self.bash("rm -rf src")[0], "ask")

    @unittest.skipUnless(hasattr(time, "tzset"), "Windows cannot change the zone of a process")
    def test_a_report_without_zone_can_be_in_utc(self):
        from datetime import datetime, timezone

        with patch.dict(os.environ, {"TZ": "Europe/Madrid"}):
            time.tzset()
            try:
                self.proven()
                text = (self.root / REPORT).read_text(encoding="utf-8")
                utc = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")
                self.write(REPORT, re.sub(r'timestamp="[^"]+"', f'timestamp="{utc}"', text))
                code, said = self.finish()
                self.assertEqual(code, 0, said)
                # One in local time that somebody touched is an old one, as long as the zone is what it is off.
                old = datetime.now().timestamp() - 3 * 3600
                self.write(REPORT, re.sub(r'timestamp="[^"]+"', f'timestamp="{datetime.fromtimestamp(old).isoformat(timespec="seconds")}"', text))
                self.assertLess(report_time(self.root / REPORT), (time.time() - 1800) * 1e9)
                now = datetime.now().isoformat(timespec="seconds")
                self.write(REPORT, re.sub(r'timestamp="[^"]+"', f'timestamp="{now}"', text))
                self.assertLess(abs(report_time(self.root / REPORT) - time.time_ns()), 5e9)
            finally:
                os.environ.pop("TZ")
        time.tzset()

    # What stays for others.

    def test_a_specification_nobody_agreed_is_asked_to_whoever_takes_it(self):
        self.begun()
        self.agent("checkpoint", "--pending", "the code")
        self.hook("SessionStart", "claude-2", source="startup")
        self.prompt("Search notes", "claude-2")
        self.edit(SPEC, NOTES.replace("Slow with", "Very slow with"), "claude-2")
        self.assertIn("+ AC-001", self.edit("notes.py", CODE, "claude-2"))

    def test_a_checkpoint_carries_what_was_agreed_and_seen(self):
        self.proven()
        self.agent("checkpoint", "--pending", "finish it")
        task = self.current()
        with connect(self.ws) as db, transaction(db, write=True):
            db.execute("DELETE FROM tasks")  # another machine: only the record is there
        self.assertEqual(self.agent("resume", task["checkpoint"])[0], 0)
        code, text = self.finish()
        self.assertEqual(code, 0, text)

    def test_warnings_about_old_specifications_are_certain(self):
        named = NOTES.replace("Code: notes.py", "Code: notes.py#search")
        with patch(f"{__name__}.NOTES", named):
            self.delivered()
        self.write("web/list.test.js", "it('lists', () => {})\n")
        self.write(".atipspec/specs/list.md", NOTES.split("### REQ")[0].replace("notes", "list") + (
            "### REQ-001: List\n\n- AC-001: it lists\n  - Test: web/list.test.js::shows every note\n"))
        self.write(".atipspec/specs/guided.md", "# Guided\n\n### REQ-001: No links\n\n- AC-001: it works\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "what there was")
        self.command("index")
        self.assertNotIn("Specs", self.cli_as(["workspace", "status"])[1])
        self.prompt("Tidy up")
        self.edit("notes.py", CODE.replace("def search(notes, text):\n", "def search(notes, text):\n    # by text\n").replace(
            "[*notes, text]", "[*notes, str(text)]"))
        self.edit("web/list.test.js", "it('lists', () => { })\n")
        self.assertTrue(self.run_tests())
        code, text = self.finish()
        self.assertEqual(code, 0, text)
        self.assertNotIn("Specs", text)
        self.prompt("Search twice")
        self.edit("notes.py", CODE.replace("text in n]", "text in n + n]"))
        self.assertTrue(self.run_tests())
        text = self.finish()[1]
        self.assertRegex(text, "Specs .*notes.py changed and it did not: check")
        self.assertNotIn("retire", text)

    def test_what_counts_as_the_same_code_is_what_it_does(self):
        def held(text):
            self.write("notes.py", text)
            self.command("index")
            return json.loads(self.rows("SELECT payload FROM nodes WHERE id='file:root:notes.py#tag'")[0][0])["held"]

        base = "@cache\ndef tag(text):\n    return '#' + text\n"
        first = held(base)
        for same in (base.replace("text\n", "text  # it is a tag\n"), "\n\n" + base, base.replace("'#'", '"#"')):
            self.assertEqual(held(same), first)
        for other in (base.replace("'#'", "'#!'"), base.replace("@cache\n", ""), base.replace("text)", "text='')")):
            self.assertNotEqual(held(other), first)

    def test_a_guided_delivery_answers_for_its_specification_while_the_code_is_that_one(self):
        self.write("notes.py", CODE)
        self.git("add", "-A")
        self.git("commit", "-qm", "code")
        self.prompt("Deliver it")
        self.edit(SPEC, NOTES)
        receipt = {"delivery": "search", "accepted": True, "code_tree": "0" * 40,
                   "living_spec": {SPEC: digest(NOTES.encode())}}
        path = ".atipspec/archive/search/reports/acceptance.json"
        self.write(path, json.dumps(receipt))
        self.assertIn("+ AC-001", self.edit("README.md", "# Search\n"))  # written by hand
        self.write(path, json.dumps({**receipt, "code_tree": Project(self.root).code_fingerprint()}))
        self.assertIsNone(self.edit("README.md", "# Search\n"))
        self.assertIn("+ AC-001", self.edit("notes.py", CODE + "\n"))  # the code is another one

    def test_what_a_guided_delivery_finished_is_finished(self):
        self.start_case()
        self.end("code commit draft")
        self.write(".atipspec/archive/search/reports/acceptance.json", json.dumps({
            "delivery": "search", "accepted": True, "code_tree": Project(self.root).code_fingerprint(), "living_spec": {SPEC: digest(NOTES.encode())}}))
        self.assertRegex(self.end("finish"), "^passed(?!.*half done)")
        self.assertEqual(self.end("commit session tidy commit session code"), "")
        self.assertRegex(self.end("readme finish"), "^(?!.*half done)")

    def test_a_specification_alone_can_be_agreed(self):
        self.begun()
        text = self.agent("finish")[1]
        key = self.current()["id"][:12]
        self.assertIn(f"atipspec approve {key}", text)
        self.assertEqual(self.agent("approve", key, yes=True)[0], 0)
        self.assertIsNone(self.edit("tests/test_notes.py", TESTS))
        self.assertEqual(self.decided(), ["approved"])

    def test_work_of_an_earlier_version_says_that_nobody_agreed(self):
        self.begun()
        real = specs.changes
        with patch("atipspec.harness.quality.checks", lambda db, ws, start, *a, **k: checks(
                db, ws, {k: v for k, v in start.items() if k != "specs"}, *a, **k)), patch.object(
                specs, "changes", lambda db, ws, task, start: real(db, ws, task, {})):
            self.assertIn("nobody agreed", self.agent("finish")[1])
        # And what it finishes, which nobody asked about, is not a finished specification.
        self.start_case()
        self.end("draft")
        with patch("atipspec.harness.records.started", lambda ws, task, db=None, whole=records.started: {k: v for k, v in whole(ws, task, db).items() if k != "specs"}):
            self.assertRegex(self.end("finish"), "^passed")
        self.assertIn("is this apart", self.end("session code"))

    def test_a_specification_that_is_not_text_lets_no_code_through(self):
        self.begun()
        write = self.write
        with patch.object(self, "write", lambda path, content: write(path, content).write_bytes(content.encode("latin-1"))):
            self.edit(SPEC, NOTES + "- AC-003: caf\xe9\n")
        self.assertIn("UTF-8", self.edit("notes.py", CODE) or "")
        self.assertIsNone(self.edit(SPEC, NOTES))  # it can be corrected
        self.assertIn("+ AC-002", self.edit("notes.py", CODE))
        self.assertEqual(self.decided(), [])

    def test_a_specification_has_one_place(self):
        self.prompt("Let people search their notes")
        self.assertIn(".atipspec/specs/CAPABILITY.md", self.edit(".atipspec/specs/area/notes.md", NOTES))
        self.edit(".atipspec/specs/search.md", NOTES)
        self.edit(SPEC, NOTES)
        self.assertIn("notes is already in .atipspec/specs/", self.edit("notes.py", CODE))

    def test_a_huge_specification_does_not_hold_the_client(self):
        self.begun()
        started = time.monotonic()
        self.assertIsNone(specs.SECRET.search("token" * 20_000))
        self.assertLess(time.monotonic() - started, 5)
        for text in ("\n" * 70_000 + "x", "<!--" * 1200 + ("\n" + "<!--" * 1200) * 14, "- AC-003: a" + " " * 70_000 + "b"):
            started = time.monotonic()
            self.edit(SPEC, NOTES + text)
            self.edit("notes.py", CODE)
            self.assertLess(time.monotonic() - started, 8)


class Reports(unittest.TestCase):
    def test_a_case_belongs_to_the_file_the_report_says(self):
        def case(classname, name, **more):
            return {"id": f"{classname}.{name}" if classname else name, "name": name, "classname": classname, "status": "passed", **more}

        for test, found, expected in (
            ("a/test_x.py::T::test_a", case("a.test_x.T", "test_a[1]"), True),
            ("a/test_x.py::T::test_a", case("test_x.T", "test_a"), True),
            ("a/test_x.py::T::test_a", case("b.test_x.T", "test_a"), False),
            ("a/test_x.py::T::test_a", case("a.test_x.U", "test_a"), False),
            ("a/x.test.js::finds", case("src/a/x.test.js", "search > finds"), True),
            ("a/x.test.js::finds", case("b/x.test.js", "search > finds"), False),
            ("a/x.test.js::finds", case("search finds", "search finds"), True),
            ("a/x.test.js::finds", case("search", "finds", file="b/x.test.js"), False),
            ("a/x.test.js::finds (all)", case("search", "finds (all)"), True),
            ("src/com/NotesTest.java::finds", case("com.acme.NotesTest", "finds()"), True),
            ("src/com/NotesTest.java::finds", case("com.acme.OtherTest", "finds()"), False),
            ("src/com/NotesTest.java::finds", case("com.acme.NotesTest", "finds(String, List<int[]>)[1]"), True),
            ("src/com/NotesTest.java::finds", case("com.acme.NotesTest", "finds{String}[12]"), True),
            ("src/com/NotesTest.java::finds", case("com.acme.NotesTest", "findsAll(String)[1]"), False),
            ("tests/NotesTest.php::testFinds", case("Tests.NotesTest", 'testFinds with data set "a"'), True),
            ("notes/notes_test.go::TestFinds", case("example.com/app/notes", "TestFinds"), True),
            ("notes/notes_test.go::TestFinds", case("example.com/app/other", "TestFinds"), False),
            ("src/notes.rs::finds", case("app", "tests::finds"), True),
            ("test_finds", case("a.test_x", "test_finds"), True),
        ):
            with self.subTest(test=test, case=found):
                self.assertIs(covers(test, found), expected)
        self.assertTrue(unloadable("a/test_x.py", case("", "a.test_x")))
        self.assertTrue(unloadable("a/test_x.py", case("unittest.loader._FailedTest", "test_x")))
        self.assertFalse(unloadable("b/test_x.py", case("", "a.test_x")))
        for long in ("[" * 120_000, "({[" * 40_000, " " * 120_000 + "x"):
            started = time.monotonic()
            covers("a/test_x.py::T::test_a", case("a.test_x.T", "test_a" + long))
            self.assertLess(time.monotonic() - started, 1)
        self.assertFalse(unloadable("a/test_x.py", case("a.test_x", "test_x")))
