"""Nothing that changed while a command could still write is the starting point of later work until a verification that
completed, or a person, has answered for it: it is in some `finish` or question, whoever made it and whenever.

A command is over when its client says that it ended, unless it runs in the background: then nothing says when it is."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from atipspec.harness.store import connect, get
from atipspec.harness.workspace import MANIFEST, Workspace
from tests.test_daily_flow import REPORT
from tests.test_everyday_projects import APP, TEST, Projects
from tests.test_risk_and_approval import GUARDED, OPEN

GUARD = "api/orders.py"
WEAK = TEST.replace("self.assertEqual(app.add(1, 2), 3)", "self.assertTrue(True)")
SAFE = APP + "# one more\n"


class Unanswered(Projects):
    def opened(self):
        self.start("plain", "claude")
        self.write(GUARD, GUARDED)
        self.git("add", "-A")
        self.git("commit", "-qm", "orders")
        self.command("index")
        self.asked, self.closed = [], []
        self.prompt("Look at it", *self.at)

    def configure(self):
        path = self.root / MANIFEST
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "tdd": False}), encoding="utf-8")
        self.ws = Workspace.load(self.root)

    # What changes: {name: (how, what some answer has to say, or None)}
    EFFECTS = {
        "removes a check of who may": (lambda s: s.write(GUARD, OPEN), "person must review"),
        "weakens a test": (lambda s: s.write("tests/test_app.py", WEAK), "weakening|expects"),
        "changes the configuration": (configure, "registry changed"),
        "deletes a file": (lambda s: (s.root / GUARD).unlink(), "delete"),
        "something harmless": (lambda s: s.write("app.py", SAFE), None),
        "nothing": (lambda s: None, None),
    }

    def starts(self, line="./serve", ends=True, session="claude-1", **more):
        call = {"tool_name": "Bash", "tool_input": {"command": line, **more}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", session, **call), {})
        if ends:
            self.hook("PostToolUse", session, **call)
        return call

    def stops(self, session="claude-1"):
        self.hook("Stop", session, stop_hook_active=False)

    def foreground(self, act):
        self.assertIsNone(self.line("./serve", lambda: act(self)))

    def told(self, act):
        self.starts(run_in_background=True)
        act(self)

    def ampersand(self, act):
        self.starts("./serve > /dev/null 2>&1 &")
        act(self)

    def nohup(self, act):
        self.starts("nohup ./serve")
        act(self)

    def moved_there_by_the_client(self, act):
        call = self.starts(ends=False)
        self.hook("PostToolUse", "claude-1", **call, tool_response={"stdout": "", "backgroundTaskId": "b1"})
        act(self)

    def dead_session(self, act):
        self.starts(ends=False)
        act(self)
        self.at = ("claude-2", "claude")

    def fails(self, act):
        self.starts(ends=False)
        act(self)

    def fails_and_is_run_again(self, act):
        self.starts(ends=False)
        act(self)
        self.starts()

    def two_sessions(self, act):
        self.starts(run_in_background=True)
        self.at = ("claude-2", "claude")
        self.prompt("Correct the title", *self.at)
        self.change("README.md", "# Mine\n")
        act(self)

    def two_sessions_in_the_foreground(self, act):
        call = self.starts(ends=False)
        self.at = ("claude-2", "claude")
        self.next_work()
        act(self)
        self.hook("PostToolUse", "claude-1", **call)

    def after_the_answer(self, act):
        self.starts(run_in_background=True)
        self.stops()
        act(self)

    def after_another_task_ended(self, act):
        self.starts(run_in_background=True)
        self.stops()
        self.next_work("# Before\n")
        act(self)

    def started_inside_a_task(self, act):
        self.change("README.md", "# Before\n")
        self.starts(run_in_background=True)
        self.end()
        act(self)

    def another_client(self, act):
        self.starts(run_in_background=True)
        self.stops()
        self.hook("SessionEnd", "claude-1", reason="exit")
        self.at = ("codex-1", "codex")
        self.hook("SessionStart", *self.at, source="startup")
        act(self)

    def another_client_and_the_session_ends_later(self, act):
        self.starts("(./serve &)")
        act(self)
        self.at = ("codex-1", "codex")

    WAYS = (foreground, told, ampersand, nohup, moved_there_by_the_client, dead_session, fails, fails_and_is_run_again,
            two_sessions, two_sessions_in_the_foreground, after_the_answer, after_another_task_ended, started_inside_a_task,
            another_client, another_client_and_the_session_ends_later)

    def end(self):
        """Verifies what is open: what each receipt says, and whether all of them passed."""
        said, passed = [], True
        for task in self.tasks():
            if task["status"] not in ("completed", "cancelled"):
                self.write(REPORT, f"<testsuite><testcase name='test_add'/></testsuite><!-- {self.call_id()} -->")
                receipt = self.command("finish", key=task["id"], reports=[REPORT])
                passed = passed and receipt["result"] == "passed"
                done = receipt["execution"]
                said += [*receipt["failures"], *(f"changed {p}" for p in [*done["changed"], *done["unattributed_changes"]])]
        return " ".join(said), passed

    def next_work(self, text="# My notes\n"):
        """Somebody asks for something else, that touches none of it."""
        self.prompt("Correct the title", *self.at)
        self.assertIsNone(self.change("README.md", text))
        return self.end()

    def test_whatever_changes_and_however_it_is_in_an_answer(self):
        for way in self.WAYS:
            for effect, (act, says) in self.EFFECTS.items():
                with self.subTest(way.__name__, effect=effect):
                    self.opened()
                    before = {t["id"] for t in self.tasks()}
                    way(self, act)
                    said, passed = self.next_work("# My own notes\n")
                    if effect == "nothing":
                        self.assertTrue(passed, said)
                        self.assertEqual(self.asked, [])
                        self.assertFalse(before)
                    elif says:
                        self.assertFalse(passed, said)
                        self.assertRegex(said, says)
                    else:
                        self.assertIn("app.py", said)

    def decides(self, verb, **what):
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            return self.command(verb, interactive=True, **what)

    def test_who_goes_on_with_that_file_is_compared_with_what_there_was(self):
        """Also when the command commits what it did."""
        for way in (self.told, self.dead_session, self.another_client, self.after_another_task_ended):
            for path, text, says in ((GUARD, OPEN, "person must review"), ("tests/test_app.py", WEAK, "weakening|expects")):
                for commits in (False, True):
                    with self.subTest(way.__name__, path=path, commits=commits):
                        self.opened()

                        def act(_, where=path, what=text, commit=commits):
                            self.write(where, what)
                            if commit:
                                self.git("commit", "-qam", "tidy")

                        way(act)
                        self.prompt("Add a line there", *self.at)
                        self.assertIsNone(self.change(path, text + "\n\nX = 1\n"))
                        said, passed = self.end()
                        self.assertFalse(passed)
                        self.assertRegex(said, says)

    def test_a_test_made_stronger_and_verified_is_what_a_later_one_is_compared_with(self):
        """Nobody has committed it."""
        self.opened()
        self.starts(run_in_background=True)
        self.assertIsNone(self.change("tests/test_app.py", TEST + "        self.assertEqual(app.add(5, 6), 11)\n"))
        self.assertTrue(self.end()[1])
        self.write("tests/test_app.py", TEST)
        said, passed = self.next_work()
        self.assertFalse(passed)
        self.assertRegex(said, "test_add fewer assertions")

    def test_what_was_answered_is_not_asked_again(self):
        """And the command goes on: what it changes later is."""
        self.opened()
        self.starts(run_in_background=True)
        self.write(GUARD, OPEN)
        self.at = ("claude-2", "claude")
        self.assertFalse(self.next_work()[1])
        self.decides("approve", key=self.tasks("claude-2")[0]["id"], approver="alice")
        self.assertTrue(self.end()[1])
        for session in ("claude-2", "claude-1"):
            self.at = (session, "claude")
            self.assertTrue(self.next_work(f"# {session}\n")[1])
        self.assertEqual({t["status"] for t in self.tasks()}, {"completed"})
        self.write(GUARD, OPEN + "\nX = 1\n")
        self.assertIn(GUARD, self.next_work("# Again\n")[0])

    def test_what_a_person_closed_is_theirs(self):
        self.opened()
        self.starts(run_in_background=True)
        self.write(GUARD, OPEN)
        self.stops()
        self.decides("cancel", key=self.tasks()[0]["id"])
        self.stops()
        self.assertEqual([t["status"] for t in self.tasks()], ["cancelled"])
        self.assertTrue(self.next_work()[1])

    def test_a_server_that_changes_nothing_opens_no_task_and_ends_with_its_session(self):
        self.opened()
        self.starts("npm run dev", run_in_background=True)
        for line in ("ls", "git status", "python3 -m pytest -q", "make -n"):
            self.assertIsNone(self.line(line))
        self.stops()
        self.prompt("And this?", *self.at)
        self.stops()
        self.assertEqual((self.tasks(), self.asked), ([], []))
        self.hook("SessionEnd", "claude-1", reason="exit")
        self.assertEqual(self.tasks(), [])
        with connect(self.ws) as db:
            db.execute("UPDATE agents SET updated='2020-01-01T00:00:00Z'")
        self.at = ("claude-2", "claude")
        self.assertTrue(self.next_work()[1])
        with connect(self.ws) as db:
            self.assertEqual(get(db, "loose_calls", []), [])
            self.assertEqual(db.execute("SELECT key FROM main.meta WHERE key GLOB 'loose_calls:*'").fetchall(), [])

    def test_only_what_is_left_running_is(self):
        """An ampersand that is text, or part of another sign, leaves nothing running."""
        for line, kept in (("./tidy && ls", 0), ("./tidy 2>&1 | tail -3", 0), ("./tidy &> out.log", 0), ("./tidy 'a & b'", 0),
                           ("./tidy --url 'https://x.example/?a=1&b=2'", 0), ("./tidy & ./other", 1), ("setsid ./tidy", 1),
                           ("./tidy & disown", 1), ("bash -c './tidy &'", 1), ("docker compose up -d", 1), ("nohup ./tidy", 1)):
            with self.subTest(line):
                self.opened()
                self.starts(line)
                with connect(self.ws) as db:
                    self.assertEqual(len(get(db, "loose_calls", [])), kept)

    def test_a_branch_with_another_configuration_is_no_change_of_it(self):
        """Nor one that a pull brings. One that a commit made here on the way brings is."""
        text = json.dumps({**json.loads((self.root / MANIFEST).read_text(encoding="utf-8")), "tdd": False})
        for made_here in (False, True):
            with self.subTest(made_here=made_here):
                self.opened()
                origin = self.git("remote", "get-url", "origin").strip()
                self.git("add", "-Af", MANIFEST)
                self.git("commit", "-qm", "settings", "--allow-empty")
                self.git("push", "-q", "origin", "main")
                self.git("switch", "-qc", "other")
                (self.root / MANIFEST).write_text(text, encoding="utf-8")
                self.git("commit", "-qam", "theirs")
                self.git("push", "-q", "origin", "other")
                self.assertTrue(origin)
                if not made_here:  # as in a clone where it was fetched
                    self.git("switch", "-q", "main")
                    self.git("branch", "-qD", "other")
                    self.git("reflog", "expire", "--expire=now", "--all")
                else:
                    self.git("switch", "-q", "main")
                self.ws = Workspace.load(self.root)
                self.command("index")

                def switch():
                    self.git("switch", "-q", "other")
                    self.ws = Workspace.load(self.root)

                self.assertIsNone(self.line("git switch other", switch))
                said, passed = self.next_work()
                self.assertEqual(passed, not made_here, said)


for _name in [n for n in dir(Projects) if n.startswith("test_")]:  # those of the daily flow are not repeated here
    setattr(Unanswered, _name, None)

if __name__ == "__main__":
    unittest.main()
