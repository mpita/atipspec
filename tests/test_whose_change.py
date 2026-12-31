"""Whose a change is, what it is compared with, and what a person can decide about work that stopped.

One rule for the first two: a test or a check is compared with the last content that somebody answered for. That is what
a task that completed or a person left, what Git brought from others, or what there was before the first work here that
nobody verified. It depends on contents and never on the state of a task.
"""

from __future__ import annotations

import json
import ntpath
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import nullcontext
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import patch

from atipspec import gitrepo
from atipspec.errors import AtipSpecError
from atipspec.gitrepo import history
from atipspec.harness import coordinator, hooks, quality, records, specs, tracking
from atipspec.harness.policy import DECLARED
from atipspec.harness.store import connect, get, transaction
from atipspec.harness.tracking import next_step
from atipspec.harness.workspace import MANIFEST, Workspace
from tests.helpers import remove_tree
from tests.test_risk_and_approval import GUARDED, OPEN, PLAIN, Flow, git_in
from tests.test_stabilization import at_home
from tests.helpers import passing

ROOT = Path(__file__).resolve().parents[1]
STRONG = "def test_a():\n    assert f() == 1\n    assert g() == 2\n"
WEAK = "def test_a():\n    assert True\n"
TEST, GUARD, APP = "tests/test_area.py", "api/orders.py", "app.py"
REPORT = ".atipspec/tmp/junit.xml"
AREA = """---
capability: area
---

# Area

## Goal

People search.

## Out of scope

Fuzzy search.

## Where it fits

`app.py`.

## Risks

None.

## Requirements

### REQ-001: Search

- AC-001: an empty text returns nothing
  - Test: tests/test_area.py::test_a
"""


class Shared(Flow):
    """A workspace with a remote that somebody else also pushes to."""

    def setUp(self):
        super().setUp()
        self.assertFalse(self.root.is_relative_to(ROOT))
        away = tempfile.TemporaryDirectory()
        self.addCleanup(away.cleanup)
        self.other = Path(away.name).resolve() / "other"
        self.other.mkdir()
        self.seed(**{TEST: STRONG, GUARD: GUARDED, APP: "x = 1\n"})
        git_in(self.root, "init", "-q", "-b", "main")
        git_in(self.root, "add", "-A")
        git_in(self.root, "commit", "-qm", "base")
        # The other clone is the remote: no third repository is needed.
        git_in(self.other, "init", "-q", "-b", "main")
        git_in(self.other, "pull", "-q", str(self.root), "main")
        git_in(self.root, "remote", "add", "origin", str(self.other))
        git_in(self.root, "fetch", "-q", "origin")
        self.command("index")

    def theirs(self, path=TEST, text=WEAK):
        (self.other / path).write_text(text, encoding="utf-8", newline="\n")
        git_in(self.other, "add", "-A")
        git_in(self.other, "commit", "-qm", "theirs")

    def pull(self):
        git_in(self.root, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main")

    def commit(self, message="mine"):
        git_in(self.root, "add", "-A")
        git_in(self.root, "commit", "-qm", message)

    def run_shell(self, line, path, text, session="claude-1"):
        self.assertIsNone(self.shell(line, session, run=lambda: self.write(path, text))[0], line)

    def report(self):
        self.write(REPORT, f"<testsuite><testcase classname='t' name='test_a'/></testsuite><!-- {self.call_id()} -->")

    def end(self, session="claude-1"):
        self.report()
        task = next(t for t in self.tasks(session) if t["status"] not in ("completed", "cancelled"))
        receipt = self.command("finish", key=task["execution"], reports=[REPORT])
        return receipt["result"], " ".join(receipt["failures"])

    def weakened_by_command(self, session="claude-1"):
        self.prompt("Tidy the tests", session)
        self.run_shell("sed -i 's/f() == 1/True/' tests/test_area.py", TEST, WEAK, session)
        return self.tasks(session)[0]


class WhoseACommitIs(unittest.TestCase):
    """The only rule, for tests, checks and specifications: of somebody else when a remote has it and it was not made here."""

    def setUp(self):
        at_home(self)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.here, self.there = Path(folder.name).resolve() / "here", Path(folder.name).resolve() / "there"
        self.here.mkdir()
        git_in(self.here, "init", "-q", "-b", "main")
        self.assertEqual(Path(git_in(self.here, "rev-parse", "--show-toplevel").strip()).resolve(), self.here)
        self.base = self.commit(self.here, "a", "1\n2\n3\n4\n5\n")
        subprocess.run(["git", "clone", "-q", *PLAIN, str(self.here), str(self.there)], check=True, capture_output=True)
        git_in(self.there, "checkout", "-q", "--detach")  # so that it can be pushed to
        git_in(self.here, "remote", "add", "origin", str(self.there))
        git_in(self.here, "fetch", "-q", "origin")

    def commit(self, folder, path, text, message="x"):
        (folder / path).write_text(text, encoding="utf-8", newline="\n")
        git_in(folder, "add", "-A")
        git_in(folder, "commit", "-qm", message)
        return git_in(folder, "rev-parse", "HEAD").strip()

    def theirs(self, path="b", text="theirs\n"):
        self.commit(self.there, path, text)
        git_in(self.there, "branch", "-f", "main")

    def whose(self, earlier=None):
        """{file: whether each commit that changed it is of somebody else}, the latest first."""
        head = git_in(self.here, "rev-parse", "HEAD").strip()
        return {name: [others for _, others, *_ in its] for name, its in history(self.here, ".", head, f"{earlier or self.base}..{head}").items()}

    def test_what_is_made_here_is_of_here_also_once_it_is_pushed(self):
        def rebase(*words):
            """Several commits after what somebody else did, each one with what the list says of it."""
            for number in range(len(words)):
                self.commit(self.here, f"c{number}", "mine\n", f"c{number}")
            self.theirs()
            git_in(self.here, "fetch", "-q", "origin")
            line = "; ".join(f"s/^pick/{word}/ if $. == {number}" for number, word in enumerate(words, 1))
            git_in(self.here, "-c", f"sequence.editor=perl -pi -e '{line}'", "-c", "core.editor=true", "rebase", "-q", "-i", "origin/main")

        def side(how):
            git_in(self.here, "switch", "-qc", "side")
            self.commit(self.here, "c0", "mine\n")
            git_in(self.here, "switch", "-q", "main")
            self.commit(self.here, "d", "mine\n")
            if how == "am":
                patch_ = self.here / ".git" / "p"
                patch_.write_text(git_in(self.here, "format-patch", "-1", "--stdout", "side"), encoding="utf-8")
                return git_in(self.here, "am", "-q", str(patch_))
            return git_in(self.here, "cherry-pick", "side")

        ways = {
            "commit": lambda: self.commit(self.here, "c0", "mine\n"),
            "amend": lambda: (self.commit(self.here, "c0", "x\n"), git_in(self.here, "commit", "-q", "--amend", "-m", "again")),
            "cherry-pick": lambda: side("cherry-pick"), "am": lambda: side("am"),
            "revert": lambda: (self.commit(self.here, "c0", "x\n"), git_in(self.here, "revert", "--no-edit", "HEAD")),
            "pick": lambda: rebase("pick"), "reword": lambda: rebase("reword"), "squash": lambda: rebase("pick", "squash"),
            "fixup": lambda: rebase("pick", "fixup"),
        }
        for name, make in ways.items():
            with self.subTest(name):
                self.setUp()
                make()
                found = self.whose()
                self.assertIn("c0", found)
                git_in(self.here, "push", "-q", "origin", "HEAD:refs/heads/shared")
                history.cache_clear()  # each question is remembered
                gitrepo._ours.cache_clear()
                for found in (found, self.whose()):
                    self.assertEqual({path: any(its) for path, its in found.items()}, {path: path == "b" for path in found})

    def test_what_a_remote_brings_is_of_others(self):
        for how in (["pull", "--no-rebase"], ["pull", "--rebase"]):
            with self.subTest(how):
                self.setUp()
                self.commit(self.here, "c", "mine\n")
                self.theirs()
                git_in(self.here, *how, "-q", "--no-edit", "origin", "main")
                self.assertEqual(self.whose(), {"b": [True], "c": [False]})
        # Without a branch of a remote nothing says who made it.
        self.setUp()
        self.theirs()
        git_in(self.here, "pull", "-q", str(self.there), "main")
        self.assertEqual(self.whose(), {"b": [False]})

    def test_what_others_did_is_still_theirs_once_it_is_merged_and_pushed(self):
        """Also from a new clone, where Git writes in no log what each branch of the remote had."""
        self.theirs()
        new = self.here.parent / "new"
        subprocess.run(["git", "clone", "-q", *PLAIN, str(self.there), str(new)], check=True, capture_output=True)
        self.here = new
        git_in(new, "reset", "-q", "--hard", self.base)
        self.commit(new, "c", "mine\n")
        git_in(new, "merge", "-q", "--no-edit", "origin/main")
        git_in(new, "push", "-q", "origin", "HEAD:main")
        self.assertEqual(self.whose(), {"b": [True], "c": [False]})

    def test_what_a_message_says_divides_no_line(self):
        self.theirs()
        git_in(self.here, "pull", "-q", "origin", "main")
        self.commit(self.here, "c", "mine\n", "a\x0cb\x1cc\x85d\u2028e")
        self.assertEqual(self.whose(), {"b": [True], "c": [False]})

    def test_a_start_that_git_threw_away_hides_none_of_the_others(self):
        self.theirs()
        git_in(self.here, "pull", "-q", "origin", "main")
        middle = git_in(self.here, "rev-parse", "HEAD").strip()
        self.theirs("d")
        git_in(self.here, "pull", "-q", "origin", "main")
        head = git_in(self.here, "rev-parse", "HEAD").strip()
        found = {self.base: {"b": head, "d": head}, middle: {"d": head}}
        self.assertEqual(quality.brought(self.here, {self.base, middle}, head), found)
        self.assertEqual(quality.brought(self.here, {self.base, middle, "1" * 40}, head), found)
        self.assertEqual(quality.brought(self.here, {"1" * 40}, head), {})

    def test_what_a_merge_threw_away_shows_nothing_of_others(self):
        """The answer for a commit is the same whatever other works it is asked with."""
        middle = self.commit(self.here, "a", "strong\n")
        self.commit(self.here, "a", "mine\n")
        git_in(self.here, "switch", "-q", "--detach", self.base)
        git_in(self.here, "merge", "-q", "-s", "ours", "--no-edit", "main")
        git_in(self.here, "push", "-q", "origin", "HEAD:main")
        git_in(self.there, "checkout", "-q", "--detach", "main")
        self.theirs("a", "theirs\n")
        git_in(self.here, "pull", "-q", "origin", "main")
        head = git_in(self.here, "rev-parse", "HEAD").strip()
        for starts in ({middle}, {self.base, middle}):
            self.assertEqual(quality.brought(self.here, starts, head)[middle], {}, starts)

    def test_what_a_new_clone_has_is_of_others(self):
        """Git writes in no log where the branches of a new clone come from."""
        self.theirs()
        new = self.here.parent / "new"
        subprocess.run(["git", "clone", "-q", *PLAIN, str(self.there), str(new)], check=True, capture_output=True)
        self.here = new
        self.assertFalse(list((new / ".git/logs/refs/remotes/origin").glob("main")))
        self.commit(new, "c", "mine\n")
        self.assertEqual(self.whose(), {"b": [True], "c": [False]})

    def test_a_commit_of_a_log_that_git_no_longer_has_changes_nothing(self):
        self.theirs()
        git_in(self.here, "pull", "-q", "origin", "main")
        log = self.here / ".git/logs/refs/remotes/origin/main"
        line = log.read_text(encoding="utf-8").splitlines()[-1]
        log.write_text(re.sub("^[0-9a-f]{40} [0-9a-f]{40}", f"{'0' * 40} {'1' * 40}", line) + "\n" + log.read_text(encoding="utf-8"), encoding="utf-8")
        self.commit(self.here, "c", "mine\n")
        self.assertEqual(self.whose(), {"b": [True], "c": [False]})

    def test_a_merge_changes_what_none_of_its_sides_had_and_a_new_name_is_another_file(self):
        self.commit(self.here, "a", "one\n2\n3\n4\n5\n")
        self.theirs("a", "uno\n2\n3\n4\n5\n")
        with self.assertRaises(subprocess.CalledProcessError):
            git_in(self.here, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
        self.commit(self.here, "a", "both\n2\n3\n4\n5\n")
        self.assertEqual(self.whose()["a"][0], False)
        self.assertEqual(sorted(self.whose()["a"]), [False, False, True])
        git_in(self.here, "mv", "a", "z")
        git_in(self.here, "commit", "-qm", "moved")
        self.assertEqual(self.whose("HEAD~1"), {"a": [False], "z": [False]})


class WhatOthersDid(Shared):
    """What Git brings is of nobody here: it stops no task and it is charged to none."""

    def test_a_pull_that_removes_an_assertion_stops_nobody(self):
        for begin in (False, True):
            with self.subTest(declared=begin):
                self.setUp()
                self.prompt("Change x")
                if begin:
                    self.command("begin", goal="Change x", files=["file:root:" + APP], client="claude", session="claude-1")
                self.assertIsNone(self.edit_file(APP, "x = 2\n")[0])
                self.theirs()
                self.pull()
                self.assertEqual(self.end()[0], "passed")

    def test_nor_when_the_agent_runs_it(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        self.theirs()
        call = {"tool_name": "Bash", "tool_input": {"command": "git pull"}, "tool_use_id": "p"}
        self.assertEqual(self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]["permissionDecision"], "ask")
        self.pull()
        self.hook("PostToolUse", "claude-1", **call)
        self.assertEqual(self.tasks("claude-1")[0]["files"], ["file:root:" + APP])
        self.assertEqual(self.end()[0], "passed")

    def test_nor_through_another_session_while_the_first_is_open(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        self.theirs()
        self.pull()
        self.prompt("Add a test", "claude-2")
        self.assertIsNone(self.edit_file(TEST, WEAK + "\n\ndef test_b():\n    assert f() == 3\n", "claude-2")[0])
        self.assertEqual(self.end("claude-2")[0], "passed")

    def test_nor_while_a_command_runs(self):
        self.prompt("Run it")
        self.theirs()
        self.assertIsNone(self.shell("python3 -m pytest -q", run=self.pull)[0])
        self.assertEqual(self.tasks("claude-1"), [])

    def test_nor_what_a_person_had_changed_before_when_it_is_committed_with_the_work(self):
        self.write(TEST, WEAK)
        self.command("index")
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        self.commit()
        self.assertEqual(self.end(), ("passed", ""))

    def test_a_file_that_both_changed_is_asked_unless_the_work_of_here_comes_after(self):
        apart = STRONG + "\n" * 9 + "def test_b():\n    assert h() == 3\n"
        theirs = apart.replace("    assert g() == 2\n", "")
        for how, mine, answer in ((["--no-rebase"], "import os\n", "failed"), (["--rebase"], "import os\n", "passed"),
                                  (["--no-rebase"], None, "failed"), (["--rebase"], None, "failed")):
            with self.subTest(how=how, weakened_here=not mine):
                self.setUp()
                self.write(TEST, apart)
                self.commit()
                git_in(self.root, "push", "-q", "origin", "HEAD:refs/heads/x")
                git_in(self.other, "reset", "-q", "--hard", "x")
                git_in(self.root, "fetch", "-q", "origin")
                self.command("index")
                self.prompt("Tidy the tests")
                self.edit_file(TEST, mine + apart if mine else apart.replace("h() == 3", "True"))
                self.commit()
                self.theirs(text=theirs)
                git_in(self.root, "pull", "-q", *how, "--no-edit", "origin", "main")
                self.assertNotIn("g() == 2", (self.root / TEST).read_text(encoding="utf-8"))
                result, failures = self.end()
                self.assertEqual(result, answer, failures)
                self.assertEqual(": test_a " in failures, how == ["--no-rebase"], failures)

    def test_nor_in_a_folder_of_the_repository_that_is_registered_apart(self):
        self.write("pkg/" + TEST, STRONG)
        self.write("pkg/" + GUARD, GUARDED)
        self.register("pkg")
        self.commit()
        git_in(self.root, "push", "-q", "origin", "HEAD:refs/heads/x")
        git_in(self.other, "reset", "-q", "--hard", "x")
        git_in(self.root, "fetch", "-q", "origin")
        self.command("index")
        self.prompt("Change x")
        self.edit_file("pkg/new.py", "x = 2\n")
        self.commit()
        self.theirs("pkg/" + TEST, STRONG.replace("    assert g() == 2\n", ""))
        self.theirs("pkg/" + GUARD, OPEN)
        self.pull()
        self.assertEqual(self.end(), ("passed", ""))
        self.prompt("Tidy", "claude-2")
        self.run_shell("./tidy", "pkg/" + TEST, WEAK, "claude-2")
        self.commit()
        self.assertIn("weakening", self.end("claude-2")[1])

    def test_what_arrives_later_is_known_in_the_same_process(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        self.commit()
        self.theirs()
        git_in(self.root, "pull", "-q", "--no-rebase", "--no-edit", str(self.other), "main")  # nothing says that it is of a remote
        self.assertIn("weakening", self.end()[1])
        git_in(self.root, "fetch", "-q", "origin")
        self.assertEqual(self.end(), ("passed", ""))

    def test_a_check_that_others_removed_is_theirs_and_the_next_one_is_not(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        self.theirs(GUARD, OPEN + "\n\ndef drop(user):\n    if not user.has_permission('drop'):\n        raise PermissionDenied()\n")
        self.pull()
        self.assertIsNone(self.edit_file(GUARD, (self.root / GUARD).read_text() + "\nY = 1\n")[0])
        self.assertEqual(self.end()[0], "passed")
        self.prompt("Tidy", "claude-2")
        self.edit_file(GUARD, OPEN, "claude-2")
        self.assertIn("person must review", self.end("claude-2")[1])

    def test_a_file_edited_undone_and_pulled_is_compared_with_the_pull(self):
        self.prompt("Tidy the tests")
        self.edit_file(APP, "x = 2\n")
        self.edit_file(TEST, STRONG + "# more\n")
        self.write(TEST, STRONG)
        self.theirs(text=WEAK)
        self.pull()
        self.run_shell("./tidy", TEST, WEAK + "# more\n")
        self.assertEqual(self.end(), ("passed", ""))

    def test_in_a_repository_that_the_work_only_depends_on_any_change_counts(self):
        there, here = self.other.parent / "lib", self.root / "lib"
        for folder in (there, here):
            folder.mkdir()
            git_in(folder, "init", "-q", "-b", "main")
        for number in (1, 2):
            (there / "core.py").write_text(f"A = {number}\n", encoding="utf-8")
            git_in(there, "add", "-A")
            git_in(there, "commit", "-qm", "theirs")
            if number == 1:
                git_in(here, "remote", "add", "origin", str(there))
                git_in(here, "pull", "-q", "origin", "main")
                self.write("web/page.py", "B = 1\n")
                self.register("lib")
                self.register("web", depends=["lib"])
                self.command("index")
                self.command("begin", goal="Change it", files=["file:web:page.py"], client="claude", session="claude-1")
                self.write("web/page.py", "B = 2\n")
        git_in(here, "pull", "-q", "origin", "main")
        self.assertIn("Dependency changed", self.end()[1])

    def test_what_is_changed_after_a_pull_is_compared_with_the_pull(self):
        for commit in (False, True):
            with self.subTest(commit=commit):
                self.setUp()
                self.prompt("Change x")
                self.edit_file(APP, "x = 2\n")
                self.theirs(text=STRONG.replace("    assert f() == 1\n", "    assert h() == 7\n"))
                self.pull()
                self.run_shell("./tidy", TEST, "def test_a():\n    assert h() == 7\n")
                if commit:
                    self.commit()
                failures = self.end()[1]
                self.assertIn("fewer assertions", failures)
                self.assertNotIn("no longer expects 1", failures)  # that was theirs
                self.assertRegex(failures, "no longer expects 2|fewer")


class ManyTasksThatStopped(Shared):
    def questions(self, session, path):
        """What the first change of a session asks Git, in a process of its own."""
        self.prompt("Change a value", session)
        for question in vars(gitrepo).values():
            if hasattr(question, "cache_clear"):
                question.cache_clear()
        with patch("atipspec.gitrepo.subprocess.run", side_effect=subprocess.run) as run:
            self.assertIsNone(self.edit_file(path, STRONG + "    assert k() == 1\n", session)[0])
        return [call.args[0][3] for call in run.call_args_list]

    def test_the_first_change_asks_git_the_same_whatever_their_number(self):
        """Each one started from another commit, and somebody else changed also what it changed."""
        for n in range(3):
            self.write(f"tests/test_new{n}.py", STRONG)
        for n in range(50):
            self.write(f"tests/test_m{n}.py", STRONG)
        self.commit()
        git_in(self.root, "push", "-q", "origin", "HEAD:refs/heads/x")
        git_in(self.other, "reset", "-q", "--hard", "x")
        git_in(self.root, "fetch", "-q", "origin")
        self.command("index")
        asked, stopped = {}, 0
        for number, many in enumerate((1, 10, 50)):
            for n in range(stopped, many):
                self.prompt("Tidy the tests", f"s{n}")
                self.run_shell("./tidy", f"tests/test_m{n}.py", WEAK, f"s{n}")
                self.commit()
                self.hook("SessionEnd", f"s{n}", reason="exit")
                self.theirs(f"tests/test_m{n}.py", STRONG + f"# {n}\n")
                git_in(self.root, "pull", "-q", "--no-rebase", "--no-edit", "-X", "ours", "origin", "main")
            stopped = many
            self.command("index")
            asked[many] = self.questions(f"new{number}", f"tests/test_new{number}.py")
        self.assertEqual({many: len(calls) for many, calls in asked.items()}, dict.fromkeys(asked, len(asked[1])), asked)
        self.assertLess(len(asked[50]), 15, asked[50])
        # And each one is still compared with what there was before it.
        self.prompt("Tidy again", "later")
        self.assertIsNone(self.edit_file("tests/test_m7.py", WEAK + "# more\n", "later")[0])
        self.assertIn("weakening", self.end("later")[1])


class WhatWasDoneHere(Shared):
    """A test weakened here stays compared with what there was before, whatever happens to the task."""

    ENDS = {
        "checkpoint": lambda s, t: s.command("checkpoint", key=t["id"]),
        "cancelled by the agent": lambda s, t: s.command("cancel", key=t["id"]),
        "end of the session": lambda s, t: s.hook("SessionEnd", "claude-1", reason="exit"),
        "commit": lambda s, t: (s.commit(), s.command("checkpoint", key=t["id"])),
        "commit and push": lambda s, t: (s.commit(), git_in(s.root, "push", "-q", "origin", "main:shared"), s.command("checkpoint", key=t["id"])),
        "commit and pull": lambda s, t: (s.commit(), s.theirs(APP, "x = 5\n"), s.pull(), s.command("checkpoint", key=t["id"])),
        "still open": lambda s, t: None,
    }

    def test_no_way_to_end_launders_a_test_weakened_by_a_command(self):
        for name, end in self.ENDS.items():
            with self.subTest(end=name):
                self.setUp()
                task = self.weakened_by_command()
                end(self, task)
                if name == "still open":
                    self.assertIn("weakening", self.end()[1])
                    continue
                self.prompt("Tidy again", "claude-2")
                self.assertIsNone(self.edit_file(TEST, WEAK + "# more\n", "claude-2")[0])
                self.assertIn("weakening", self.end("claude-2")[1])

    def test_nor_a_command_without_a_task_that_also_commits_it(self):
        """What it says is only that it runs the tests: no task was open to remember what there was."""
        more = STRONG + "\n\ndef test_b():\n    assert h() == 3\n"

        def weaken(path=TEST, text=WEAK, commit=True):
            def run():
                self.write(path, text)
                if commit:
                    self.commit()
            self.assertIsNone(self.shell("python3 -m pytest -q", run=run)[0])

        def not_committed_before():
            self.write("tests/test_new.py", STRONG)
            self.command("index")
            weaken("tests/test_new.py")

        def another_session():
            self.prompt("Look", "claude-2")
            self.edit_file(APP, "x = 3\n", "claude-2")
            weaken()

        def paused():
            weaken()
            key = self.tasks("claude-1")[0]["id"]
            self.command("checkpoint", key=key)
            self.command("resume", key=key, client="claude", session="claude-1")

        def others_go_on():
            weaken()
            self.command("index")
            git_in(self.root, "push", "-q", "origin", "HEAD:refs/heads/x")
            git_in(self.other, "reset", "-q", "--hard", "x")
            self.theirs(text=WEAK + "# more\n")
            self.pull()

        ways = {"committed": weaken, "not committed": lambda: weaken(commit=False), "never committed before": not_committed_before,
                "another session is open": another_session, "paused": paused, "others go on from it": others_go_on,
                "a pull before it": lambda: (self.theirs(text=more), self.pull(), self.command("index"), self.prompt("Test it"), weaken()),
                "a pull in the middle": lambda: self.assertIsNone(self.shell("python3 -m pytest -q", run=lambda: (
                    self.theirs(text=more), self.pull(), self.write(TEST, more.replace("    assert g() == 2\n", "")), self.commit()))[0])}
        for name, way in ways.items():
            with self.subTest(name):
                self.setUp()
                self.prompt("Test it")
                way()
                result, failures = self.end()
                self.assertEqual(result, "failed")
                self.assertRegex(failures, "weakening|no committed version|before")
        self.setUp()
        self.prompt("Test it")
        weaken(text=more)
        self.assertEqual(self.end(), ("passed", ""))

    def test_nor_a_commit_that_comes_from_another_branch_of_this_clone(self):
        for how in ("merge", "cherry-pick"):
            with self.subTest(how=how):
                self.setUp()
                self.prompt("Change x")
                self.edit_file(APP, "x = 2\n")
                git_in(self.root, "stash", "-q")
                git_in(self.root, "switch", "-qc", "side")
                self.write(TEST, WEAK)
                self.commit()
                git_in(self.root, "switch", "-q", "main")
                git_in(self.root, "commit", "-q", "--allow-empty", "-m", "so that it is another commit")
                git_in(self.root, how, *(["--no-edit"] if how == "merge" else []), "side")
                git_in(self.root, "stash", "pop", "-q")
                self.assertIn("weakening", self.end()[1])

    def test_a_removed_check_is_still_one_after_a_formatter_rewrites_the_file(self):
        for session in ("claude-1", "claude-3", None):  # the one that paused the work, any other, or out of the sight of AtipSpec
            with self.subTest(session=session):
                self.setUp()
                self.prompt("Tidy")
                self.edit_file(GUARD, OPEN)
                self.command("checkpoint", key=self.tasks("claude-1")[0]["id"])
                if session:
                    self.prompt("Format", session)
                    self.shell("./format", session, run=lambda: self.write(GUARD, OPEN.replace("    return", "\n    return")))
                else:
                    self.write(GUARD, OPEN.replace("    return", "\n    return"))
                for task in self.tasks(session) if session else ():
                    if task["status"] not in ("interrupted", "completed", "cancelled"):
                        self.command("checkpoint", key=task["id"])
                self.prompt("Go on", "claude-2")
                self.assertIsNone(self.edit_file(GUARD, OPEN + "\nX = 1\n", "claude-2")[0])
                self.assertIn("person must review", self.end("claude-2")[1])

    def test_what_a_completed_task_or_a_person_left_is_the_new_reference(self):
        other = "def test_a():\n    assert h() == 3\n"
        for by_hand in (False, True):
            with self.subTest(changed_by_hand_later=by_hand):
                self.setUp()
                task = self.weakened_by_command()
                self.command("checkpoint", key=task["id"])
                self.prompt("Go on", "claude-2")
                self.edit_file(TEST, other, "claude-2")
                self.assertIn("weakening", self.end("claude-2")[1])
                self.person("approve", key=self.tasks("claude-2")[0]["id"])
                self.assertEqual(self.end("claude-2"), ("passed", ""))
                self.prompt("Something else")  # the paused task is touched again, and it is still older work
                if by_hand:
                    self.write(TEST, other + "# by hand\n")
                self.prompt("Add a test", "claude-3")
                self.edit_file(TEST, other + "\n\ndef test_b():\n    assert f() == 3\n", "claude-3")
                self.assertEqual(self.end("claude-3"), ("passed", ""))

    def test_what_a_person_accepted_in_a_task_is_not_asked_in_another_that_was_open(self):
        by_hand = OPEN + "X = 1\n"
        for later in ("the same", "another content", "written by the second"):
            with self.subTest(later):
                self.setUp()
                self.write("hand.py", GUARDED)
                self.command("index")
                for number, session in enumerate(("claude-1", "claude-2")):
                    self.prompt("Change x", session)
                    self.edit_file(f"m{number}.py", "x = 2\n", session)
                self.write("hand.py", by_hand)
                self.assertIn("hand.py", self.end()[1])
                self.person("approve", key=self.tasks("claude-1")[0]["id"])
                self.assertEqual(self.end(), ("passed", ""))
                if later == "another content":
                    self.write("hand.py", by_hand + "Y = 1\n")
                elif later == "written by the second":
                    self.write("hand.py", GUARDED)
                    self.run_shell("./tidy", "hand.py", by_hand, "claude-2")
                result, failures = self.end("claude-2")
                self.assertEqual(result, "passed" if later == "the same" else "failed", failures)
                # It lets nothing run.
                self.assertIn("ask", str(self.hook("PreToolUse", "claude-2", tool_name="Bash", tool_input={"command": "git push origin main"}, tool_use_id="p")))

    def test_a_resumed_task_takes_no_check_removed_by_other_paused_work_as_its_own_start(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        first = self.tasks("claude-1")[0]["id"]
        self.command("checkpoint", key=first)
        self.prompt("Tidy", "claude-2")
        self.edit_file(GUARD, OPEN, "claude-2")
        self.command("checkpoint", key=self.tasks("claude-2")[0]["id"])
        self.command("resume", key=first, reconcile=True, client="claude", session="claude-1")
        self.assertIsNone(self.edit_file(GUARD, OPEN + "\nX = 1\n")[0])
        self.assertIn("person must review", self.end()[1])

    def test_a_file_that_a_person_adds_to_the_scope_can_be_edited_as_it_is(self):
        key = self.command("begin", goal="Change it", files=["file:root:" + APP], client="claude", session="claude-1")["task_id"]
        self.write(GUARD, GUARDED + "\nY = 1\n")
        self.command("index")
        self.person("scope", key=key, files=["file:root:" + APP, "file:root:" + GUARD])
        self.assertIsNone(self.edit_file(GUARD, GUARDED + "\nY = 2\n")[0])

    def test_a_question_about_what_is_no_longer_there_is_dropped(self):
        self.prompt("Tidy")
        self.edit_file(GUARD, OPEN)
        self.end()
        self.assertEqual(self.tasks("claude-1")[0]["status"], "waiting_approval")
        self.write(GUARD, GUARDED + "\nY = 1\n")
        self.assertEqual(self.end(), ("passed", ""))

    def test_a_checkout_that_is_no_longer_whole_is_not_the_one_where_the_task_started(self):
        self.write("web/a.py", "A = 1\n")
        self.write("web/b.py", "B = 1\n")
        git_in(self.root / "web", "init", "-q", "-b", "main")
        git_in(self.root / "web", "add", "-A")
        git_in(self.root / "web", "commit", "-qm", "base")
        self.register("web")
        self.command("index")
        self.command("begin", goal="Change it", files=["file:web:a.py"], client="claude", session="claude-1")
        git_in(self.root / "web", "update-index", "--skip-worktree", "b.py")
        self.assertIn("stale-reference", self.edit_file("web/a.py", "A = 2\n")[0] or "")

    def test_a_followed_branch_is_what_the_task_saw(self):
        git_in(self.root, "branch", "side")
        self.write(GUARD, GUARDED + "\n\nY = 1\n")  # what the other branch does not have
        self.commit()
        self.command("index")
        self.prompt("Change x")
        self.tool("Edit", {"file_path": APP, "new_string": "x = 2\n"})  # the person did not let it
        git_in(self.root, "switch", "-q", "side")  # by the person, with nothing done yet
        self.assertIsNone(self.edit_file(APP, "x = 2\n")[0])
        with connect(self.ws) as db:
            task = tracking.load_task(db, self.tasks("claude-1")[0]["id"])
            self.assertEqual(task["_observed"].get(f"file:root:{GUARD}"), tracking.footprint(db)[f"file:root:{GUARD}"])
        self.assertEqual(self.end(), ("passed", ""))


class InALinkedWorktree(Shared):
    def test_it_is_worked_in_as_in_any_other_clone(self):
        side = self.other.parent / "side"
        git_in(self.root, "worktree", "add", "-q", "-b", "side", str(side))
        self.assertTrue((side / ".git").is_file())
        self.root, self.ws = side, Workspace.load(side)
        self.prompt("Change x")
        self.assertIsNone(self.edit_file(APP, "x = 2\n")[0])
        self.commit()
        self.theirs(GUARD, OPEN)
        self.pull()
        self.assertEqual(self.end(), ("passed", ""))
        with connect(self.ws) as db:
            (its,) = tracking.revisions(db).values()
        self.assertEqual(its, {"revision": git_in(side, "rev-parse", "HEAD").strip(), "branch": "side", "status": "present"})
        self.prompt("Tidy the tests")
        self.run_shell("./tidy", TEST, WEAK)
        self.commit()
        self.assertIn("weakening", self.end()[1])

    def test_a_git_file_that_leads_nowhere_is_a_checkout_that_is_not_whole(self):
        remove_tree(self.root / ".git")
        for named in ("gitdir: ../gone", "", "gitdir: \0"):
            self.write(".git", named)
            self.command("index")
            with connect(self.ws) as db:
                self.assertEqual({r["status"] for r in tracking.revisions(db).values()}, {"partial"}, named)


class WhatOthersLeaveInASpecification(Shared):
    REF = "file:root:.atipspec/specs/area.md"
    LINES = AREA.replace("- AC-001", "They have no order.\n\nThey are short.\n\n- AC-001")

    def setUp(self):
        super().setUp()
        self.write(".atipspec/specs/area.md", self.LINES)
        self.commit("specification")
        git_in(self.other, "pull", "-q", str(self.root), "main")
        git_in(self.root, "fetch", "-q", "origin")
        self.command("index")

    def test_another_order_of_its_lines_is_a_change_of_whoever_made_it(self):
        def moved(text):
            return text.replace("They have no order.\n\nThey are short.", "They are short.\n\nThey have no order.")

        said = self.LINES.replace("returns nothing", "returns an empty list")
        for theirs, here, mine in ((moved(self.LINES), None, False), (None, moved(self.LINES), True), (said, moved(said), True)):
            with self.subTest(theirs=theirs, here=here):
                self.setUp()
                with connect(self.ws) as db:
                    done = {"id": "0" * 32, "_left": {self.REF: specs.noted(db, self.REF, specs.shape(self.ws, self.REF))}}
                if theirs:
                    self.theirs(".atipspec/specs/area.md", theirs)
                    self.pull()
                if here:
                    self.write(".atipspec/specs/area.md", here)
                self.command("index")
                with connect(self.ws) as db:
                    _, was, now = specs.settled(db, self.ws, self.REF, specs.shape(self.ws, self.REF), [done])
                self.assertEqual(specs._mark(was) != specs._mark(now), mine)

    def test_an_unfinished_one_goes_on_with_what_others_changed_in_it(self):
        """What a person agreed and is not finished keeps the session in its task, also after a pull that touches that page."""
        self.prompt("Search")
        self.edit_file(".atipspec/specs/area.md", self.LINES + "- AC-002: a text finds what holds it\n")
        call = {"tool_name": "Edit", "tool_input": {"file_path": APP, "new_string": "x = 2\n"}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]["permissionDecision"], "ask")
        self.write(APP, "x = 2\n")
        self.hook("PostToolUse", "claude-1", **call)
        self.commit()
        self.theirs(".atipspec/specs/area.md", self.LINES.replace("returns nothing", "returns an empty list"))
        self.pull()
        self.command("index")
        self.assertIsNone(self.edit_file(APP, "x = 3\n")[0])
        self.hook("Stop", "claude-1")
        self.prompt("Now write the notes of the release")
        self.assertIsNone(self.edit_file("release.txt", "1.0\n")[0])
        self.assertEqual(len(self.tasks("claude-1")), 1)


class RecordsThatAreGone(Shared):
    def test_the_lost_record_of_one_task_stops_no_other_and_settles_nothing(self):
        task = self.weakened_by_command()
        self.command("checkpoint", key=task["id"])
        records.locate(self.ws, "execution", self.command("show", key=task["id"])["execution"]).unlink()
        packet = self.command("begin", goal="Other", files=["file:root:" + APP])
        self.write(APP, "x = 3\n")
        self.assertEqual(self.command("finish", key=packet["execution"])["result"], "passed")
        self.prompt("Tidy again", "claude-2")
        self.assertIsNone(self.edit_file(TEST, WEAK + "# more\n", "claude-2")[0])
        self.assertRegex(self.end("claude-2")[1], "weakening|earlier version is unknown")

    def test_the_task_that_lost_its_record_says_how_to_leave_it(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        (task,) = self.tasks("claude-1")
        way = f"atipspec task cancel {task['id'][:12]}"
        records.locate(self.ws, "execution", task["execution"]).write_text("{}", encoding="utf-8")
        self.assertIn(way, self.edit_file(APP, "x = 3\n")[0])
        records.locate(self.ws, "execution", task["execution"]).unlink()
        self.assertIn(way, self.edit_file(APP, "x = 3\n")[0])
        with self.assertRaisesRegex(AtipSpecError, way):
            self.command("finish", key=task["execution"])
        self.command("cancel", key=task["id"])
        self.assertIsNone(self.edit_file(APP, "x = 3\n")[0])
        self.assertIn("person must review", self.end()[1])  # nothing says what there was: they decide, and it goes on

    def test_a_repository_that_is_no_longer_registered_stops_nothing(self):
        for closed in ("checkpoint", "cancel", None):
            with self.subTest(closed=closed):
                self.setUp()
                self.write("lib/tests/test_b.py", STRONG)
                git_in(self.root / "lib", "init", "-q", "-b", "main")
                git_in(self.root / "lib", "add", "-A")
                git_in(self.root / "lib", "commit", "-qm", "base")
                self.register("lib")
                self.command("index")
                self.prompt("Tidy")
                self.run_shell("sed -i s/a/b/ lib/tests/test_b.py", "lib/tests/test_b.py", WEAK)
                (task,) = self.tasks("claude-1")
                if closed:
                    self.command(closed, key=task["id"])
                manifest = self.root / MANIFEST
                shared = json.loads(manifest.read_text(encoding="utf-8"))
                del shared["repositories"]["lib"]
                manifest.write_text(json.dumps(shared), encoding="utf-8")
                self.ws = Workspace.load(self.root)
                self.command("index")
                self.prompt("Change x", "claude-2")
                self.assertIsNone(self.edit_file(APP, "x = 2\n", "claude-2")[0])
                self.assertEqual(self.end("claude-2")[0], "passed")
                self.assertIsNone(self.edit_file(APP, "x = 3\n", "claude-3")[0])
                if not closed:  # the one that has files there can still be closed
                    self.command("cancel", key=task["id"])


class Stopped(Shared):
    """Work that stops always has a next step, and what only a person can settle they settle in the chat."""

    # Why the work does not go on: whose turn it is and how. ``chat``: the person answers `atipspec approve ID` in the prompt of
    # the client. ``agent``: it can go on by itself. ``person``: it never passes, or it was their own decision.
    CHECKS = {
        "implementation": ("agent", "make the change"),
        "scope": ("chat", "the other changes stay as they are"),
        "refused change": ("chat", "it stays, although they did not want what it was for"),
        "authorship": ("chat", "the other changes stay as they are"),
        "deletion": ("chat", "the files stay deleted"),
        "reference revisions": ("chat", "it was done for this other branch"),
        "dependencies": ("chat", "it was done with that dependency as it is now"),
        "architecture and contracts": ("agent", "fix the conflict"),
        "static analysis": ("chat", "nothing was checked in that file"),
        "test strength": ("chat", "the tests verify less"),
        "test expectations": ("chat", "that is no longer expected"),
        "specification": ("chat", "what it asks for"),
        "criterion": ("agent", "write or pass its test"),
        "test first": ("chat", "atipspec approve --no-tdd"),
        "review": ("agent", "a new agent reviews it"),
        "security review": ("chat", "it goes on without one"),
        "report freshness": ("agent", "run the tests again"),
        "behavioral tests": ("agent", "run the tests"),
        "JUnit": ("agent", "fix the tests"),
        "risk": ("chat", "the change"),
        "budget": ("chat", "it ends over the budget"),
        "workspace configuration": ("chat", "it ends with the new configuration"),
        "decision": ("chat", "the question that waits"),
        "index consistency": ("agent", "fix the conflict"),
        "guided rules": ("chat", "the commands were run"),
        "verification coverage": ("chat", "that part is not verified"),
    }
    # Reasons that stop one action. The task goes on with any other, and with this one after what is said.
    ACTIONS = {
        "authorization-required": ("chat", "that action"),
        "forbidden": ("person", "never through a client; the task goes on without it"),
        "clarification": ("agent", "ask what has to change"),
        "outside-declared-scope": ("chat", "finish asks about what it changed there"),
        "concurrent-file-change": ("agent", "read it again, checkpoint and resume"),
        "stale-reference": ("chat", "finish asks, or resume --reconcile"),
        "dependency-changed": ("chat", "finish asks, or resume --reconcile"),
        "unindexed-scope": ("agent", "go on without that file"),
        "missing-knowledge": ("agent", "doctor"),
        "insufficient-budget": ("agent", "a smaller scope"),
        "unresolved-conflicts": ("agent", "fix the conflict"),
        "budget-exceeded": ("chat", "finish asks"),
    }

    def test_every_reason_is_in_the_table(self):
        named = set()
        for file in ("quality.py", "specs.py", "records.py", "coordinator.py"):
            text = (ROOT / "atipspec/harness" / file).read_text(encoding="utf-8")
            named |= {name for name in re.findall(r"(?:\badd|\bentry|\byield)\s*\(?\s*\"([\w ]+)\",", text)}
        named |= coordinator.REVIEWABLE
        advisory = {"objective", "specifications", "code", "feature", "look"}
        self.assertEqual(named - advisory, set(self.CHECKS) - {"review"})
        self.assertEqual(set(hooks.NEXT), set(self.ACTIONS))

    def many(self, number=130):
        return {f"gen/a{n}.py": f"A = {n}\n" for n in range(number)}

    def begin(self, *files):
        packet = self.command("begin", goal="Change it", files=[f"file:root:{f}" for f in files], client="claude", session="claude-1")
        return packet["task_id"]

    # Each one leaves a task that only a person can let go, and says what they have to be shown.
    def _scope(self):
        self.begin(APP)
        self.write(APP, "x = 2\n")
        for path, text in self.many().items():
            self.write(path, text)
        return "gen/a0.py"

    def _refused_change(self):
        """As a no in the chat leaves it: see test_tenth_run.py."""
        from atipspec.harness import store, tracking

        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        with store.connect(self.ws) as db, store.transaction(db, write=True):
            task = tracking.required_task(db, self.tasks("claude-1")[0]["id"])
            task["_unwanted"] = {ref: sha for ref, sha in tracking.footprint(db).items() if ref == f"file:root:{APP}"}
            tracking.persist(db, task)
        return "They did not want what this was changed for, and it is still there: app.py"

    def _authorship(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        for path, text in self.many().items():  # they are named, and are no question
            self.write(path, text)
        (self.root / GUARD).unlink()
        return GUARD

    def _deletion(self):
        self.begin(APP, GUARD)
        self.write(APP, "x = 2\n")
        (self.root / GUARD).unlink()
        return GUARD

    def _reference_revisions(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        git_in(self.root, "switch", "-qc", "release/2.x")
        return "release/2.x"

    def _dependencies(self):
        self.write("lib/pyproject.toml", "[project]\nname = 'lib'\n")
        self.write("lib/core.py", "A = 1\n")
        self.register("lib")
        self.write("web/page.py", "B = 1\n")
        self.register("web", depends=["lib"])
        self.command("index")
        self.command("begin", goal="Change it", files=["file:web:page.py"], client="claude", session="claude-1")
        self.write("web/page.py", "B = 2\n")
        self.write("lib/core.py", "A = 2\n")
        return "lib"

    def _test_strength(self):
        self.weakened_by_command()
        return "test_a"

    def _test_expectations(self):
        self.prompt("Tidy")
        self.edit_file(TEST, STRONG.replace("f() == 1", "f() == 9"))
        return "no longer expects"

    def _security_review(self):
        self.prompt("Change it")
        self.edit_file(GUARD, OPEN)
        return "security review"

    def _risk(self):
        self.prompt("Change it")
        self.edit_file(GUARD, OPEN)
        return "access check"

    def _budget(self):
        self.ws.config["budgets"] = {"tools": 1}
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        self.assertIn("budget-exceeded", self.edit_file(APP, "x = 3\n")[0])
        return "budget-exceeded:tools"

    def _workspace_configuration(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        self.ws.config["retention"] = 900
        return "Workspace policy or registry changed"

    def _guided_rules(self):
        self.write(".atipspec/contract.md", "```rules\nrequire-command python3 -m unittest\n```\n")
        self.command("index")
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")
        return "python3 -m unittest"

    def _verification_coverage(self):
        self.register("gone")
        self.entity("payments", "constraint", "Never store a card", links=[{"to": "file:gone:cards.py", "type": "constrains"}])
        self.write("web/page.py", "B = 1\n")
        self.register("web", depends=["gone"])
        self.command("index")
        self.prompt("Change the page")
        self.edit_file("web/page.py", "B = 2\n")
        return "gone"

    def _static_analysis(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = (\n")
        return "app.py"

    def approve_in_the_chat(self, task, how=""):
        call = {"tool_name": "Bash", "tool_input": {"command": f"atipspec approve{how} {task['id'][:12]}"}, "tool_use_id": self.call_id()}
        asked = self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]
        self.assertEqual(asked["permissionDecision"], "ask", asked)
        self.hook("PostToolUse", "claude-1", **call)
        return asked["permissionDecisionReason"]

    def scenarios(self):
        return {name.replace("_", " ").strip(): getattr(self, name) for name in dir(self)
                if name.startswith("_") and name[1:].replace("_", " ") in self.CHECKS}

    def test_a_person_lets_it_go_in_the_chat_and_sees_what(self):
        scenarios = self.scenarios()
        # The others that a person answers have their own tests, in test_daily_flow.py and test_risk_and_approval.py.
        self.assertEqual({k for k, (who, _) in self.CHECKS.items() if who == "chat"} - set(scenarios),
                         {"specification", "test first", "decision"})
        for name, prepare in scenarios.items():
            with self.subTest(reason=name):
                self.setUp()
                shown = prepare()
                self.command("index")
                self.report()
                (task,) = self.tasks("claude-1")
                receipt = self.command("finish", key=task["execution"], reports=[REPORT])
                self.assertIn(name, [c["name"] for c in receipt["quality"] if c.get("required") and c["status"] != "PASSED"])
                self.assertNotEqual(receipt["result"], "passed")
                question = self.approve_in_the_chat(self.command("show", key=task["id"]))
                self.assertIn(shown, question)
                self.assertRegex(next_step(self.command("show", key=task["id"]))[0], "^atipspec finish")
                self.report()
                again = self.command("finish", key=task["execution"], reports=[REPORT])
                self.assertEqual(again["result"], "passed", again["failures"])
                self.assertEqual(self.command("show", key=task["id"])["status"], "completed")

    # What acts outside the task. No answer about the state of a task lets any of them run.
    ACTS = {
        "push": "git push", "push everything": "git push --all", "push to another branch": "git push origin HEAD:release/9.x",
        "merge": "git merge side", "delete": f"rm {APP}", "deploy": "kubectl apply -f k8s/", "publish": "npm publish",
    }

    def _only_a_deletion(self):
        self.begin(APP)
        (self.root / APP).unlink()

    def _asked_specification(self):
        self.prompt("Search")
        self.assertIsNone(self.edit_file(".atipspec/specs/area.md", AREA)[0])
        self.assertIn("AC-001", self.edit_file(APP, "x = 2\n")[0])

    def _asked_test_first(self):
        self.prompt("Search")
        self.edit_file(APP, "x = 2\n")

    def _asked_decision(self):
        self.prompt("Tidy")
        self.edit_file(APP, "x = 2\n")
        self.assertIsNotNone(self.edit_file(".claude/settings.json", "{}")[0])

    def test_what_a_person_accepts_of_a_task_lets_no_action_run(self):
        ended = self.scenarios()
        self.assertEqual({k for k, (who, _) in self.CHECKS.items() if who == "chat"} - set(ended), {"specification", "test first", "decision"})
        ended["a deletion and nothing else"] = self._only_a_deletion
        others = {"specification": self._asked_specification, "test first": self._asked_test_first, "decision": self._asked_decision}
        for name, prepare in {**ended, **others}.items():
            with self.subTest(reason=name):
                self.setUp()
                prepare()
                self.command("index")
                self.report()
                (task,) = self.tasks("claude-1")
                if name in ended:
                    self.command("finish", key=task["execution"], reports=[REPORT])
                self.approve_in_the_chat(task, " --no-tdd" if name == "test first" else "")
                self.ws.config.pop("budgets", None)  # what is over the budget stops everything, whatever was accepted
                state, kept = self.root / ".atipspec", self.other / "kept"
                shutil.copytree(state, kept)
                for act, line in self.ACTS.items():
                    with self.subTest(reason=name, action=act):
                        shutil.rmtree(state)  # each one is the first that comes after the answer
                        shutil.copytree(kept, state)
                        reply = self.hook("PreToolUse", "claude-1", tool_name="Bash", tool_input={"command": line}, tool_use_id=self.call_id())
                        said = reply.get("hookSpecificOutput", {})
                        self.assertIn(said.get("permissionDecision", "it runs"), ("ask", "deny"))
                        self.assertNotIn("waits for a person", said["permissionDecisionReason"])  # it is judged by itself
                if name in ended and name != "budget":  # and it still serves for what it was given
                    self.report()
                    again = self.command("finish", key=task["execution"], reports=[REPORT])
                    self.assertEqual(again["result"], "passed", (name, again["failures"]))

    def test_what_a_person_lets_run_is_not_asked_again_at_the_end(self):
        self.prompt("Tidy")
        self.edit_file(GUARD, OPEN)
        call = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]["permissionDecision"], "ask")
        self.hook("PostToolUse", "claude-1", **call)
        self.assertIsNone(self.shell("git push")[0])  # the same action on the same files

    def test_what_a_person_accepted_is_not_asked_again_after_an_action(self):
        self._risk()
        self.end()
        (task,) = self.tasks("claude-1")
        self.approve_in_the_chat(task)
        self.commit()
        call = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]["permissionDecision"], "ask")
        self.hook("PostToolUse", "claude-1", **call)  # a later yes, that says nothing of the state of the task
        self.assertEqual(self.end(), ("passed", ""))
        # What nobody saw is asked, whatever was answered before.
        self.setUp()
        self._risk()
        self.end()
        (task,) = self.tasks("claude-1")
        self.approve_in_the_chat(task)
        self.hook("PreToolUse", "claude-1", **call)
        self.hook("PostToolUse", "claude-1", **call)
        self.write(GUARD, "def edit_order(user, order):\n    return None\n")
        self.assertNotEqual(self.end()[0], "passed")

    def test_each_question_says_once_what_the_answer_covers(self):
        """The last one on the end of the task, the specification or an action, and with `approvals: all` on every task as well."""
        ending, asked, whole = "Covers: ending this task as it is now", "Covers: what the specification", "Covers: this whole task"
        for every in (False, True):
            for prepare, covers in ((self._risk, ending), (self._asked_specification, asked), (self._edited, whole)):
                with self.subTest(every=every, covers=covers):
                    self.setUp()
                    if covers == ending:
                        prepare()  # it was under way when somebody asked for this
                    if every:
                        path = self.root / MANIFEST
                        path.write_text(path.read_text(encoding="utf-8").replace("{", '{"approvals": "all",', 1), encoding="utf-8")
                        self.ws = Workspace.load(self.root)
                        self.command("index")
                    elif covers == whole:
                        continue  # nobody is asked
                    self.end() if covers == ending else prepare()
                    said = [line for line in self.tasks("claude-1")[0]["approval"]["brief"].split("\n") if line.startswith("Covers: ")]
                    self.assertEqual([line.startswith(covers) for line in said], [True], said)

    def _edited(self):
        self.prompt("Change x")
        self.edit_file(APP, "x = 2\n")

    def test_what_the_agent_can_undo_does_not_hold_it(self):
        self.weakened_by_command()
        self.end()
        (task,) = self.tasks("claude-1")
        self.assertNotEqual(task["status"], "waiting_approval")
        first, *others = next_step(task)
        self.assertIn("atipspec finish", first)  # its own step, and the answer of the person as another way
        self.assertIn("atipspec approve", str(others))
        self.assertIsNone(self.edit_file(TEST, STRONG + "    assert h() == 3\n")[0])
        (task,) = self.tasks("claude-1")
        self.assertEqual((task["status"], task["approval"]), ("in_progress", None))
        self.assertEqual(self.end(), ("passed", ""))

    def test_among_many_files_the_delicate_ones_are_named_first(self):
        for name in ("_scope", "_authorship", "_deletion"):
            with self.subTest(name):
                self.setUp()
                if name == "_deletion":
                    many = {**self.many(), "zz/.github/workflows/zz.yml": "on: push\n"}
                    for path, text in many.items():
                        self.write(path, text)
                    self.command("index")
                    self.prompt("Tidy")
                    self.edit_file(APP, "x = 2\n")
                    self.hook("PreToolUse", "claude-1", tool_name="Bash", tool_input={"command": "./tidy"}, tool_use_id="t")
                    shutil.rmtree(self.root / "gen")
                    shutil.rmtree(self.root / "zz")
                    self.hook("PostToolUse", "claude-1", tool_name="Bash", tool_input={"command": "./tidy"}, tool_use_id="t")
                else:
                    getattr(self, name)()
                    self.write("zz/.github/workflows/zz.yml", "on: push\n")
                self.command("index")
                (task,) = self.tasks("claude-1")
                self.command("finish", key=task["execution"], reports=[passing(self.root)])
                asked = self.command("show", key=task["id"])["approval"]["brief"]
                said = next(line for line in asked.split("\n") if line.startswith("AtipSpec needs"))
                self.assertIn("zz.yml", said)
                if name == "_deletion":
                    self.assertIn("zz.yml", next(line for line in asked.split("\n") if line.startswith("Proposed")))

    def test_reopening_says_how_many_changes_it_does_not_name(self):
        self.begin(*(f"gen/a{n}.py" for n in range(DECLARED)))
        for n in range(DECLARED):
            self.write(f"gen/a{n}.py", f"A = {n}\n")
        self.command("index")
        (task,) = self.tasks("claude-1")
        with connect(self.ws) as db, transaction(db, write=True):
            tracking.block(db, tracking.required_task(db, task["id"]), "forbidden")
        code, text = self.cli("task", "reopen", task["id"], person=True)
        self.assertEqual(code, 0, text)
        accepted = text.splitlines()[1]
        named = re.findall(r"file:root:gen/a\d+\.py", accepted)
        self.assertRegex(accepted, r"\+\d+ more$")
        self.assertEqual(len(named) + int(accepted.split()[-2]), DECLARED)

    def test_the_author_of_an_edit_that_a_person_let_run_is_known(self):
        self._asked_specification()
        call = {"tool_name": "Edit", "tool_input": {"file_path": APP, "new_string": "x = 2\n"}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]["permissionDecision"], "ask")
        self.write(APP, "x = 2\n")
        self.write("gen/other.py", "A = 1\n")  # nobody said this one
        self.hook("PostToolUse", "claude-1", **call)
        (task,) = self.tasks("claude-1")
        self.assertEqual(task["unattributed_changes"], ["file:root:gen/other.py"])
        self.assertIn(f"file:root:{APP}", task["files"])

    def test_what_another_task_left_says_which_one(self):
        for how in ("SessionEnd", "Stop"):
            with self.subTest(how):
                self.setUp()
                self.weakened_by_command()
                self.edit_file(GUARD, OPEN)
                (first,) = self.tasks("claude-1")
                self.hook(how, "claude-1")
                self.commit("merged as it is")
                if how == "Stop":
                    self.command("checkpoint", key=first["id"])
                self.prompt("Something else", "claude-2")
                self.edit_file(TEST, WEAK + "# more\n", "claude-2")
                self.edit_file(GUARD, OPEN + "\nY = 1\n", "claude-2")
                self.report()
                (task,) = self.tasks("claude-2")
                receipt = self.command("finish", key=task["execution"], reports=[REPORT])
                said = {c["name"]: c["detail"] for c in receipt["quality"] if c.get("required") and c["status"] != "PASSED"}
                for name, file in (("test strength", TEST), ("risk", GUARD)):
                    self.assertIn(f"{file} comes from task {first['id'][:12]}, not verified: Tidy the tests", said[name])
                self.assertIn(first["id"][:12], self.command("show", key=task["id"])["approval"]["brief"])

    def test_what_appears_after_the_answer_is_asked_again(self):
        self._scope()
        (task,) = self.tasks("claude-1")
        self.command("finish", key=task["execution"])
        self.approve_in_the_chat(task)
        self.write("gen/later.py", "A = 1\n")
        self.write("gen/a0.py", "A = 'other'\n")
        receipt = self.command("finish", key=task["execution"])
        self.assertNotEqual(receipt["result"], "passed")
        self.assertIn("gen/later.py", self.command("show", key=task["id"])["approval"]["brief"] + " ".join(receipt["failures"]))

    def test_what_is_forbidden_is_never_asked(self):
        self.assertGreater(len(self.many()), DECLARED)
        self.prompt("Change it")
        self.assertIsNotNone(self.edit_file("credentials.json", "{}")[0])
        self.assertIsNone(self.edit_file(APP, "x = 2\n")[0])  # the task goes on without it


class WhatABuildMakesAgain(Shared):
    """A folder that a build makes is deleted without a question, unless something in it can be seen to be of a person."""

    AGAIN = {
        "a bundle": {"dist/app.js": "x", "dist/app.js.map": "{}", "dist/style.css": "a{}", "dist/index.html": "<p>", "dist/types/a.d.ts": "x"},
        "a wheel": {"build/lib/pkg/a.py": "x", "build/bdist.macosx/wheel/pkg/a.py": "x"},
        "a compiler": {"target/CACHEDIR.TAG": "Signature: 8a477f597d28d172789f06886806bc55", "target/debug/app": "x", "target/debug/deps/a.rlib": "x"},
        "dependencies, which are not looked at": {"node_modules/notes/README.md": "x", "node_modules/a/data.sqlite3": "x"},
        "a cache inside": {"dist/app.js": "x", "dist/node_modules/a/README.md": "x"},
        "a source": {"build/tool.py": "x"},
        "a program": {"build/run": "x"},
    }
    # What each kind of project keeps in Git, the folders that it makes, and what is in them.
    PROJECTS = {
        "Maven": (["src/main/resources/db/migration/V1__init.sql", "src/main/resources/help.txt"], ["target"], [
            "target/classes/com/x/App.class", "target/classes/com/x/local/Store.class", "target/classes/META-INF/NOTICE.txt",
            "target/classes/db/migration/V1__init.sql", "target/classes/help.txt", "target/surefire-reports/com.x.AppTest.txt",
            "target/surefire-reports/TEST-com.x.AppTest.xml", "target/maven-status/maven-compiler-plugin/compile/default-compile/createdFiles.lst",
            "target/maven-archiver/pom.properties", "target/site/jacoco/jacoco.csv", "target/jacoco.exec", "target/app-1.0.jar", "target/app-1.0-bin.tar.gz"]),
        "Gradle": (["src/main/resources/data.sql"], ["build", ".gradle"], [
            "build/classes/java/main/com/x/App.class", "build/tmp/kotlin-classes/debug/com/x/data/local/Dao.class", "build/tmp/jar/MANIFEST.MF",
            "build/generated/sources/annotationProcessor/java/main/com/x/local/A.java", "build/resources/main/data.sql", "build/libs/app.jar",
            "build/distributions/app.zip", "build/distributions/app.tar", "build/reports/tests/test/index.html", "build/test-results/test/TEST-x.xml",
            "build/test-results/test/binary/output.bin", "build/outputs/logs/manifest-merger-debug-report.txt", "build/outputs/mapping/release/usage.txt",
            "build/intermediates/runtime_symbol_list/debug/R.txt", ".gradle/8.5/checksums/checksums.lock"]),
        "Go": (["README.md"], ["bin", "dist"], [
            "bin/app", "dist/app_linux_amd64_v1/app", "dist/app_1.0_linux_amd64.tar.gz", "dist/app_1.0_checksums.txt", "dist/CHANGELOG.md",
            "dist/artifacts.json", "dist/config.yaml"]),
        "Make": ([], ["build", "obj"], ["build/app", "build/main.o", "build/main.d", "build/libx.a", "build/x.map", "obj/main.o"]),
        "CRA": (["public/robots.txt", "public/terms.pdf"], ["build"], [
            "build/index.html", "build/asset-manifest.json", "build/manifest.json", "build/robots.txt", "build/terms.pdf", "build/logo192.png",
            "build/service-worker.js", "build/static/js/main.a1.js", "build/static/js/main.a1.js.LICENSE.txt", "build/static/css/main.a1.css.map",
            "build/static/media/terms.a1b2.pdf"]),
        "Angular": (["README.md"], ["dist", ".angular"], [
            "dist/app/browser/index.html", "dist/app/browser/main-A1.js", "dist/app/3rdpartylicenses.txt", "dist/app/prerendered-routes.json",
            "dist/lib/README.md", "dist/lib/fesm2022/lib.mjs", ".angular/cache/17.0/app/vite/deps/_metadata.json"]),
        "Next": (["public/llms.txt"], ["out", ".next"], [
            "out/index.html", "out/index.txt", "out/about.html", "out/about.txt", "out/blog/index.html", "out/blog/index.txt", "out/llms.txt",
            "out/about/__next._tree.txt", "out/_next/static/chunks/a.js", ".next/BUILD_ID", ".next/server/app/index.rsc"]),
        "Vite": (["public/humans.txt"], ["dist", "coverage"], [
            "dist/index.html", "dist/assets/index-A1.js", "dist/assets/a.woff2", "dist/humans.txt", "dist/sw.js", "dist/workbox-a1.js",
            "dist/manifest.webmanifest", "dist/registerSW.js", "coverage/lcov.info", "coverage/lcov-report/index.html", "coverage/clover.xml"]),
        "Sphinx": (["docs/index.rst"], ["docs/_build", "htmlcov"], [
            "docs/_build/html/index.html", "docs/_build/html/_sources/index.rst.txt", "docs/_build/html/_sources/guide.md.txt",
            "docs/_build/html/objects.inv", "docs/_build/html/.buildinfo", "docs/_build/doctrees/index.doctree", "docs/_build/doctest/output.txt",
            "docs/_build/latex/guide.tex", "docs/_build/latex/guide.pdf", "docs/_build/latex/guide.log", "htmlcov/index.html", "htmlcov/.gitignore",
            "htmlcov/status.json", "htmlcov/a_py.html"]),
        "a package of Python": (["pkg/words.txt", "README.md"], ["build", "dist"], [
            "build/lib/pkg/a.py", "build/lib/pkg/words.txt", "build/bdist.linux/wheel/pkg.egg-info/SOURCES.txt",
            "build/bdist.linux/wheel/pkg-1.0.dist-info/top_level.txt", "build/temp.linux/a.o", "dist/pkg-1.0.tar.gz", "dist/pkg-1.0-py3-none-any.whl"]),
        "Rust": (["README.md"], ["target"], [
            "target/CACHEDIR.TAG", "target/.rustc_info.json", "target/debug/app", "target/debug/app.d", "target/debug/deps/liba.rlib",
            "target/debug/build/z-1/out/notes.txt", "target/debug/.fingerprint/a/invoked.timestamp", "target/package/a-1.0/README.md",
            "target/package/a-1.0.crate", "target/doc/a/index.html"]),
        "CMake": (["CMakeLists.txt"], ["build"], [
            "build/CMakeCache.txt", "build/CMakeFiles/TargetDirectories.txt", "build/CMakeFiles/app.dir/link.txt", "build/Makefile",
            "build/cmake_install.cmake", "build/install_manifest.txt", "build/app", "build/Testing/Temporary/LastTest.log",
            "build/Testing/Temporary/CTestCostData.txt", "build/_deps/z-src/README.md", "build/_deps/z-src/doc/z.pdf", "build/_deps/z-src/.git/HEAD"]),
        ".NET": (["App/appsettings.json"], ["App/bin", "App/obj"], [
            "App/bin/Debug/net8.0/App.dll", "App/bin/Debug/net8.0/App.pdb", "App/bin/Debug/net8.0/App.exe", "App/bin/Debug/net8.0/App.deps.json",
            "App/bin/Debug/net8.0/appsettings.json", "App/obj/project.assets.json", "App/obj/App.csproj.nuget.g.props",
            "App/obj/Debug/net8.0/App.csproj.FileListAbsolute.txt", "App/obj/Debug/net8.0/App.AssemblyInfo.cs"]),
    }
    # What a person put there, whatever the project.
    OF_A_PERSON = (
        "data.sqlite3", "app.db", "app.db-wal", "users.mdb", "dump.rdb", "pgdata/base/1/2", "x/PG_VERSION", "mysql/ibdata1", "dump.sql", "dump.sql.gz",
        "prod.dump", "orders.sql.zst", "backup.tar.gz", "backup-2026.zip", "users.csv", "users.csv.gz", "a.parquet", "x.bak",
        "contract.docx", "budget.xlsx", "talk.pptx", "letter.odt", "invoice.pdf", "notes.md", "ideas/plan.txt", "local/plan.js", "clone/.git/HEAD",
        "worktree/.git", ".env", "server.key",
        "server.p12", "server.pfx", "release.jks", "release.keystore", "team.kdbx", "study.ipynb", "logo.psd", "robot.blend", "id_rsa",
    )
    ASKED = {
        "a database": {"build/app.js": "x", "build/data.sqlite3": "x"},
        "a folder of this machine": {"build/local/plan.js": "x"},
        "a text": {"dist/app.js": "x", "dist/notes.md": "x"},
        "data": {"out/result.csv": "x"},
        "a database in a cache of a compiler": {"target/CACHEDIR.TAG": "Signature: 8a477f597d28d172789f06886806bc55", "target/users.db": "x"},
    }

    def deletes(self, files):
        self.setUp()
        self.write(".gitignore", "dist/\nbuild/\nout/\ntarget/\nnode_modules/\n")
        for path, text in files.items():
            self.write(path, text)
        self.command("index")
        self.prompt("Build")
        folder = next(iter(files)).split("/")[0]
        denied = self.shell(f"rm -rf {folder}", run=lambda: subprocess.run(["rm", "-rf", folder], cwd=self.root, check=True))[0]
        return denied, folder

    def project(self, name):
        """A project of this kind once it is built, and how each line that cleans it is answered."""
        tracked, folders, made = self.PROJECTS[name]
        self.setUp()
        self.write(".gitignore", "".join(f"{folder}/\n" for folder in folders))
        for path in tracked:
            self.write(path, f"what {Path(path).name} says\n")
        self.commit()
        for path in made:
            stem = re.sub(r"\.a1b2(?=\.)", "", Path(path).name)  # some give a copy another name
            copied = next((t for t in tracked if Path(t).name == stem), None)
            self.write(path, f"what {stem} says\n" if copied else "x")
        self.command("index")
        self.prompt("Build")
        return folders

    def test_no_kind_of_project_is_asked_about_what_it_makes(self):
        for name in self.PROJECTS:
            with self.subTest(name):
                for folder in self.project(name):
                    self.assertIsNone(self.shell(f"rm -rf {folder}")[0], folder)

    def test_what_a_person_left_there_is_asked_in_every_kind_of_project(self):
        for name in self.PROJECTS:
            folder = self.project(name)[0]
            for file in self.OF_A_PERSON:
                with self.subTest(name, file=file):
                    before = hooks._of_a_person(self.root / folder)
                    self.write(f"{folder}/{file}", "mine")
                    self.assertGreater(len(hooks._of_a_person(self.root / folder)), len(before))
                    place = self.root / folder / Path(file).parts[0]
                    shutil.rmtree(place) if place.is_dir() else place.unlink()
            self.write(f"{folder}/{self.OF_A_PERSON[0]}", "mine")
            self.assertIsNotNone(self.shell(f"rm -rf {folder}")[0])

    def test_it_is_deleted_and_the_task_goes_on(self):
        for name, files in self.AGAIN.items():
            with self.subTest(name):
                denied, folder = self.deletes(files)
                self.assertIsNone(denied)
                self.assertFalse((self.root / folder).exists())
                self.assertNotIn("waiting_approval", [t["status"] for t in self.tasks("claude-1")])
                self.assertIsNone(self.edit_file(APP, "x = 2\n")[0])
                self.assertEqual(self.end()[0], "passed")

    def test_what_nothing_makes_again_is_asked(self):
        for name, files in self.ASKED.items():
            with self.subTest(name):
                self.assertIsNotNone(self.deletes(files)[0])

    def test_when_there_is_no_time_to_look_it_asks(self):
        with patch.object(hooks, "LOOKING", -1):
            self.assertIsNotNone(self.deletes(self.AGAIN["a bundle"])[0])

    def test_a_script_of_a_person_in_bin_is_asked(self):
        for file, text in (("deploy", "#!/bin/sh\ntrue\n"), ("seed.py", "x"), ("up.sh", "x"), ("a.rb", "x"), ("a.pl", "x"), ("a.ps1", "x"), ("a.SQL", "x"), *((f"up.{kind}", "x") for kind in (
                "bash", "zsh", "fish", "js", "mjs", "ts", "bat", "cmd", "php", "lua"))):
            with self.subTest(file):
                self.setUp()
                self.write(".gitignore", "bin/\ndist/\n")
                self.write("bin/app", "\x7fELF")
                self.write(f"bin/net8.0/{file}", text)  # what a build leaves there is deeper
                self.write(f"dist/{file}", text if file != "a.SQL" else "x")
                self.command("index")
                self.prompt("Build")
                self.assertIsNone(self.shell("rm -rf bin")[0]) if file != "a.SQL" else None
                self.write(f"bin/{file}", text)
                self.assertIsNotNone(self.shell("rm -rf bin")[0])
                self.assertIsNone(self.shell("rm -rf dist")[0]) if file != "a.SQL" else None

    def test_only_the_first_level_of_bin_has_the_scripts_of_a_person(self):
        self.write("scripts/deploy", "#!/bin/sh\ntrue\n")
        self.commit()
        self.write(".gitignore", "bin/\n")
        self.write("bin/deploy", "#!/bin/sh\ntrue\n")  # a copy of what Git keeps
        self.write("bin/release/deploy", "\x7fELF")
        self.assertEqual(hooks._of_a_person(self.root / "bin"), [str(self.root / "bin/deploy")])
        self.assertTrue(hooks._made_again(self.ws, self.root / "bin"))

    def test_a_text_whose_name_only_contains_one_of_a_tool_is_of_a_person(self):
        self.assertEqual([file for file in ("legal-strategy.md", "notice-to-self.md", "my-notices-of-today.md", "copyright-claim-draft.txt")
                          if hooks.BY_TOOLS.search(file)], [])

    def test_what_a_tool_gives_a_name_to_is_not_of_a_person(self):
        self.assertEqual([file for file in (
            "static.files/COPYRIGHT-23e9bde6.txt", "static.files/SourceSerif4-LICENSE-a2cfd9d5.md", "static.files/LICENSE-APACHE-a60eea81.txt",
            "linux-unpacked/LICENSE.electron.txt", "ThirdPartyNotices.txt", "NOTICE.md", "js/main.js.LEGAL.txt", "licenses.txt",
        ) if not hooks.BY_TOOLS.search(file)], [])

    def test_too_many_files_are_not_compared_with_those_of_git(self):
        self.write("notes.md", "mine")
        self.commit()
        found = [str(self.root / "notes.md")]
        self.assertTrue(hooks._copies(self.root, found))
        self.assertFalse(hooks._copies(self.root, found * 1001))
        with patch("os.path.getsize", return_value=50_000_001):
            self.assertFalse(hooks._copies(self.root, found))

    def test_what_was_said_of_a_folder_is_forgotten_when_it_is_no_longer_so(self):
        self.assertIsNone(self.deletes(self.AGAIN["a bundle"])[0])
        self.write("dist/notes.md", "x")
        call = {"tool_name": "Bash", "tool_input": {"command": "rm -rf dist"}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]["permissionDecision"], "ask")
        with connect(self.ws) as db:
            self.assertEqual(get(db, "made_again"), [])

    def test_the_same_line_is_judged_again_each_time(self):
        self.assertIsNone(self.deletes(self.AGAIN["a bundle"])[0])
        self.write("dist/notes.md", "x")
        self.assertIsNotNone(self.shell("rm -rf dist")[0])
        self.assertIsNotNone(self.shell("rm -rf dist")[0])

    def test_what_a_tool_makes_is_known_too_when_folders_are_written_as_in_windows(self):
        self.write("target/classes/com/x/local/Store.class", "x")
        self.write("target/classes/help.txt", "x")
        path = SimpleNamespace(**{k: getattr(os.path, k) for k in dir(os.path)})
        path.relpath = lambda *names: os.path.relpath(*names).replace("/", "\\")
        with patch.multiple(hooks, os=SimpleNamespace(walk=os.walk, fspath=os.fspath, path=path), Path=PureWindowsPath):
            self.assertEqual(hooks._of_a_person(self.root / "target"), [])

    @unittest.skipUnless(os.name == "posix", "Windows has no permission that stops its owner from reading")
    def test_a_copy_that_cannot_be_read_is_asked(self):
        self.write("notes.md", "mine")
        self.commit()
        self.write(".gitignore", "dist/\n")
        self.write("dist/notes.md", "mine")
        self.assertTrue(hooks._made_again(self.ws, self.root / "dist"))
        (self.root / "dist/notes.md").chmod(0)
        self.assertFalse(hooks._made_again(self.ws, self.root / "dist"))
        (self.root / "dist/notes.md").chmod(0o600)

    def test_what_was_said_of_a_folder_is_written_only_when_it_changes(self):
        self.deletes(self.AGAIN["a bundle"])
        self.write("dist/app.js", "x")
        with patch.object(hooks, "put", wraps=hooks.put) as put:
            self.assertIsNone(self.shell("rm -rf dist")[0])
            self.write("dist/app.js", "x")
            self.assertIsNotNone(self.shell("rm -rf src")[0])
            self.assertNotIn("made_again", str(put.call_args_list))
            self.write("dist/notes.md", "x")
            self.assertIsNotNone(self.shell("rm -rf dist")[0])
            self.assertIn("made_again", str(put.call_args_list))


class WhatCameInAnArchive(Shared):
    def unpack(self, files, place="."):
        self.prompt("Install")
        self.assertIsNone(self.shell("curl -fsSLo d.tgz https://h.x/d.tgz")[0])
        self.assertIsNone(self.shell(f"mkdir -p {place} && tar xzf d.tgz -C {place}", run=lambda: [self.write(f, "x\n") for f in files])[0])

    def asks(self, line):
        self.assertIn("remote-code", self.shell(line)[0] or "", line)

    def test_the_names_are_the_same_as_windows_writes_them(self):
        known, cwd = {"d.tgz", "C:/w/v/", "C:/w/get.sh"}, PureWindowsPath("C:/w/sub")
        with patch.multiple(hooks, os=SimpleNamespace(path=ntpath, sep="\\", fspath=os.fspath), Path=PureWindowsPath,
                            connect=nullcontext, unpacking=lambda *_: [], downloaded=lambda *_: known):
            self.assertEqual(hooks._brought(self.ws, "claude", "s", cwd, None, False), {*known, "./../v/", "./../get.sh"})

    def test_an_archive_of_many_files_is_known_whole(self):
        many = [f"v/lib/m{n}/a{n}.py" for n in range(700)]
        self.unpack([*many, "v/i.sh", "v/setup.py", "v/Makefile"], "v")
        for line in ("sh v/i.sh", "python3 v/setup.py", "make -C v", "cd v && make", "cd v && pip install .", "pip install ./v",
                     "python3 v/lib/m3/a3.py", "mv v w && sh w/i.sh", "mv v/lib/m3 z && python3 z/a3.py", "cp -r v u; cd u && make"):
            self.asks(line)
        self.assertIsNone(self.shell("mv v w", run=lambda: (self.root / "v").rename(self.root / "w"))[0])
        self.asks("sh w/i.sh")

    def test_the_files_of_the_root_are_not_forgotten(self):
        self.unpack([f"m{n}/a.py" for n in range(700)] + ["z.sh"])
        self.asks("sh z.sh")
        self.asks("python3 m0/a.py")
        self.assertIsNone(self.shell("python3 app.py")[0])

    def test_nothing_is_forgotten_when_there_is_too_much_to_name(self):
        self.unpack([f"a{n}.py" for n in range(1200)])
        self.asks("python3 a1199.py")
        self.asks("python3 a999.py")

    def test_a_folder_copied_into_another_does_not_taint_what_was_there(self):
        self.write("tools/own.sh", "true\n")
        time.sleep(0.05)
        self.unpack(["v/i.sh"], "v")
        self.asks("cp -r v tools && sh tools/v/i.sh")
        self.assertIsNone(self.shell("cp -r v tools && sh tools/own.sh")[0])

    def test_a_file_written_here_in_a_folder_that_came_whole_is_not_of_the_folder(self):
        self.unpack(["v/i.sh", "v/setup.py", "v/Makefile", "v/lib/a.sh"], "v")
        self.asks("sh v/lib/own.sh")
        for tool in ("Write", "Edit"):
            args = {"file_path": f"v/lib/{tool}.sh", "content": "true\n", "new_string": "true\n"}
            self.assertIsNone(self.tool(tool, args, run=lambda name=tool: self.write(f"v/lib/{name}.sh", "true\n"))[0])
            self.assertIsNone(self.shell(f"sh v/lib/{tool}.sh --all")[0])
        self.tool("Edit", {"file_path": "v/i.sh", "new_string": "true\n"}, run=lambda: self.write("v/i.sh", "true\n"))
        for line in ("sh v/i.sh", "sh v/lib/a.sh", "sh v/lib/Write.sh && sh v/i.sh", "sh v/lib/Write.sh | sh v/i.sh", "make -C v", "pip install ./v",
                     "mv v w && sh w/i.sh", "cd v && make", "sh v/lib/*.sh", "sh v/lib/../i.sh"):
            self.asks(line)
        self.assertIsNone(self.shell("mv v w", run=lambda: (self.root / "v").rename(self.root / "w"))[0])
        self.asks("sh w/i.sh")
        self.assertIsNone(self.shell("mv w v", run=lambda: (self.root / "w").rename(self.root / "v"))[0])
        self.assertIsNone(self.shell("curl -fso v/lib/Write.sh https://h.x/w", run=lambda: self.write("v/lib/Write.sh", "x\n"))[0])
        self.asks("sh v/lib/Write.sh")
        shutil.rmtree(self.root / "v")
        self.unpack(["v/i.sh", "v/lib/Edit.sh"], "v")  # another archive brings one with that name
        self.asks("sh v/lib/Edit.sh")

    def test_a_module_of_python_unpacks_too(self):
        self.prompt("Install")
        self.assertIsNone(self.shell("curl -fsSLo d.zip https://h.x/d.zip")[0])
        call = {"tool_name": "Bash", "tool_input": {"command": "python3 -m zipfile -e d.zip v"}, "tool_use_id": "z"}
        self.hook("PreToolUse", "claude-1", **call)  # whether it asks or not, it runs
        self.write("v/i.sh", "x\n")
        self.hook("PostToolUse", "claude-1", **call)
        self.asks("sh v/i.sh")

    def test_a_file_changed_inside_a_folder_that_was_there_is_the_only_one(self):
        self.write("tools/own.sh", "true\n")
        self.write("tools/run.sh", "true\n")
        time.sleep(0.05)
        self.unpack(["tools/run.sh"])
        self.asks("sh tools/run.sh")
        self.assertIsNone(self.shell("sh tools/own.sh")[0])

    def test_a_download_that_failed_is_forgotten_when_the_response_ends(self):
        self.prompt("Install")
        self.assertNotIn("permissionDecision", str(self.hook(
            "PreToolUse", "claude-1", tool_name="Bash", tool_input={"command": "curl -fo i.sh https://h.x/i"}, tool_use_id="c")))
        self.asks("sh i.sh")  # it may be there by then
        self.hook("Stop", "claude-1")
        self.write("i.sh", "true\n")
        self.assertIsNone(self.shell("sh i.sh")[0])
        self.assertIsNone(self.shell("curl -fo j.sh https://h.x/j", run=lambda: self.write("j.sh", "x\n"))[0])
        self.hook("PreToolUse", "claude-1", tool_name="Bash", tool_input={"command": "curl -fo k.sh https://h.x/k && false"}, tool_use_id="k")
        self.write("k.sh", "x\n")  # it was brought, although the command failed
        self.hook("Stop", "claude-1")
        self.asks("sh j.sh")
        self.asks("sh k.sh")

    # What brought the file in each line, which then failed: the client says nothing of a command that fails.
    ARRIVED = (
        "cd sub && curl -O U/i.sh && false", "pushd sub; wget U/i.sh; false", "(cd sub; curl -o i.sh U/i; false)", "env -C sub curl -O U/i.sh",
        "wget -P sub U/i.sh", "wget -qP sub U/i.sh", "wget --directory-prefix=sub U/i.sh", "wget --output-document=sub/i.sh U/i",
        "curl --output-dir sub -O U/i.sh", "curl -K conf -O U/i.sh", "curl -osub/i.sh U/i", "curl -o sub/i.sh U/i -o other/i.sh U/j",
        "curl -o i.sh U/i; mv i.sh sub/; false", "scp h.x:/tmp/i.sh sub/", "rsync h.x:/tmp/i.sh sub/",
        "curl -o i.sh U/i & false", "cd sub && tar xzf ../d.tgz && false", "tar xzf d.tgz -C sub && false",
    )

    def fails(self, line, session, *files, **options):
        self.hook("PreToolUse", session, tool_name="Bash", tool_input={"command": line.replace("U/", "https://h.x/"), **options}, tool_use_id=self.call_id())
        for file in files:
            self.write(file, "x\n")

    def test_no_download_that_arrived_is_forgotten(self):
        for number, line in enumerate(self.ARRIVED):
            with self.subTest(line=line):
                session = f"claude-{number}"
                shutil.rmtree(self.root / "sub", ignore_errors=True)
                self.write("sub/own.sh", "true\n")
                time.sleep(0.03)
                self.prompt("Install", session)
                self.assertIsNone(self.shell("curl -fsSLo d.tgz https://h.x/d.tgz", session)[0])
                self.fails(line, session, *([] if "& false" in line and "&& " not in line else ["sub/i.sh"]))
                self.hook("Stop", session)
                self.write("sub/i.sh", "x\n")
                self.assertIn("remote-code", self.shell("sh sub/i.sh", session)[0] or "it runs")

    def test_a_name_that_two_commands_bring_is_not_forgotten_when_one_fails(self):
        self.prompt("Install")
        self.fails("curl -fo i.sh U/i", "claude-1")
        self.assertIsNone(self.shell("curl -fo bin/i.sh https://h.x/j", run=lambda: self.write("bin/i.sh", "x\n"))[0])
        self.hook("Stop", "claude-1")
        self.asks("sh bin/i.sh")

    def test_a_download_in_the_background_may_arrive_later(self):
        self.prompt("Install")
        self.fails("curl -fo i.sh U/i", "claude-1", run_in_background=True)
        self.hook("Stop", "claude-1")
        self.write("i.sh", "x\n")
        self.asks("sh i.sh")

    def test_what_is_too_much_to_look_at_is_all_of_it(self):
        self.write("tools/own.sh", "true\n")
        time.sleep(0.05)
        with patch.object(hooks, "MOST", 3):
            self.unpack([f"tools/a{n}.txt" for n in range(9)] + ["tools/z/i.sh"], "tools")
        self.asks("sh tools/z/i.sh")

    def test_an_archive_unpacked_in_the_background_may_go_on(self):
        self.prompt("Install")
        self.assertIsNone(self.shell("curl -fsSLo d.tgz https://h.x/d.tgz")[0])
        call = {"tool_name": "Bash", "tool_input": {"command": "tar xzf d.tgz -C v", "run_in_background": True}, "tool_use_id": "b"}
        self.assertNotIn("permissionDecision", str(self.hook("PreToolUse", "claude-1", **call)))
        self.hook("PostToolUse", "claude-1", **call)  # it has only started
        self.write("v/i.sh", "x\n")
        self.asks("sh v/i.sh")

    def test_a_name_that_a_longer_command_brings_too_is_not_forgotten(self):
        self.prompt("Install")
        self.fails("curl -fo i.sh U/i", "claude-1")
        self.fails("mkdir -p bin && curl -fo bin/i.sh U/j", "claude-1", "bin/i.sh")
        self.hook("Stop", "claude-1")
        self.asks("sh bin/i.sh")

    def test_what_another_session_downloads_does_not_count_here(self):
        for session in ("claude-1", "claude-2"):
            self.prompt("Install", session)
        self.fails("curl -fo i.sh U/i", "claude-1")
        self.fails("curl -fo bin/i.sh U/j", "claude-2", "bin/i.sh")
        self.hook("Stop", "claude-1")
        self.write("i.sh", "true\n")
        self.assertIsNone(self.shell("sh i.sh")[0])
        self.assertIn("remote-code", self.shell("sh bin/i.sh", "claude-2")[0] or "it runs")
