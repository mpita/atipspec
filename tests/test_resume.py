"""What a new assistant reads when it goes on with the task of another one: all that it needs, and nothing else.

One table: each state in which work is left, by each client, for the other one. Whatever the answer offers runs in the
session of the client that reads it."""

import os
import re
import shlex

from atipspec.harness import tracking
from atipspec.harness.memory import remember
from atipspec.harness.store import connect, transaction
from tests import test_daily_flow as daily
from tests.helpers import passing

CLIENTS = (("claude-1", "claude"), ("codex-1", "codex"))
LEAKS = "def can(u):\n    return True\n"
GUARD = "def can(u):\n    return u.active\n"
LONG = "Search the notes " + "whatever their case, " * 94 + "THE END"  # what is kept of a request: 2000 characters
NOTE = "Keep the check of the active user and add a test for it " * 4 + "THE END"

# What each state has to say, in this order, and how many characters it may take.
TABLE = {
    "in_progress": (600, "1. Fix the title of the readme", "Changed so far: file:root:README.md", "Pending: verify", "Nobody recorded what is left",
                    "Open checks: none recorded", "When done: atipspec finish"),
    "paused": (1500, "1. Let people search their notes", "2. Also accept a list of words", "Changed so far:", "Pending: write search in notes.py",
               ".atipspec/specs/notes.md (agreed)", "AC-001: search returns the notes that contain the text", "AC-002: an empty text returns nothing",
               "Open checks:", "criterion BLOCKED: AC-001: tests/test_notes.py::Notes::test_finds does not pass", "When done: atipspec finish"),
    "rejected": (1500, f"Stopped: rejected: {NOTE}", "1. Change who may enter", "Changed so far: file:root:auth/login.py", "Pending:",
                 "Open checks:", "Before anything else: rejected; a person, in their terminal: atipspec task reopen"),
    "decision": (1500, "Waits for a person's decision: ", "Proposed: deploy", "terraform apply", "Risk: ", "1. Fix the title of the readme",
                 "Changed so far: file:root:README.md", "Open checks: none recorded", "Before anything else: a person, in the chat or their terminal: atipspec approve"),
    "changes": (1500, f"A person asked for changes: {NOTE}", "1. Change who may enter", "Changed so far: file:root:auth/login.py", "Open checks:",
                "When done: atipspec finish"),
    "findings": (1500, "1. Let people search their notes", "Changed so far:", "Pending: write the docs", "Review finding to fix: notes.py:6 it ignores the case",
                 "AC-001:", "When done: fix notes.py:6 it ignores the case; then: atipspec review --task"),
    "reviewed": (1500, "1. Let people search their notes", "Reviews: code passed", "Open checks: none recorded", "When done: atipspec finish"),
    "long_request": (3000, f"1. {LONG}", "Changed so far: file:root:README.md", "Pending:", "When done: atipspec finish"),
    "decisions": (1500, "1. Fix the title of the readme", "mem:choice-00", "mem:choice-11", "When done: atipspec finish"),
}


class Resumed(daily.Daily):
    def lets(self, *call):
        """The assistant makes a call that only a person allows, and nobody has answered it."""
        session, name = self.at
        reply = self.hook("PreToolUse", session, name, tool_name="Bash", tool_input={"command": "terraform apply"}, tool_use_id=self.call_id())
        self.assertRegex(str(reply), "'permissionDecision': '(ask|deny)'")

    def edits(self, path, content):
        self.assertIsNone(self.edit_file(path, content, *self.at)[0])

    def runs(self, *argv, code=0):
        found, text = self.agent(*argv, session=self.at[0], name=self.at[1])
        self.assertIn(found, code if isinstance(code, tuple) else (code,), text)
        return text

    def in_progress(self):
        self.prompt("Fix the title of the readme", *self.at)
        self.edits("README.md", "# My notes\n")

    def specified(self):
        self.prompt("Let people search their notes", *self.at)
        self.edits(daily.SPEC, daily.NOTES)
        self.edit_file("notes.py", daily.CODE, *self.at)
        self.person_says("approve")
        self.edits("notes.py", daily.CODE)

    def paused(self):
        self.specified()
        self.prompt("Also accept a list of words", *self.at)
        self.runs("finish", code=(1, 2))
        self.runs("checkpoint", "--pending", "write search in notes.py")

    def sensitive(self):
        self.write("auth/login.py", GUARD)
        self.write("app.py", "from auth.login import can\n\n\ndef run(u):\n    return can(u)\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "login")
        self.command("index")
        self.prompt("Change who may enter", *self.at)
        self.edit_file("auth/login.py", LEAKS, *self.at)
        if self.current(self.at[0])["status"] == "waiting_approval":
            self.person_says("approve")
            self.edits("auth/login.py", LEAKS)
        self.write("auth/login.py", LEAKS + "# all\n")
        self.runs("finish", "--report", passing(self.root), code=(1, 2))
        self.assertEqual(self.current(self.at[0])["approval"]["status"], "pending")

    def person_says(self, verb, *more):
        code, text = self.cli_as(["task", verb, self.current(self.at[0])["id"], *more], person=True)
        self.assertEqual(code, 0, text)
        return text

    def rejected(self):
        self.sensitive()
        self.person_says("reject", "--note", NOTE)

    def changes(self):
        self.sensitive()
        self.person_says("changes", "--note", NOTE)

    def decision(self):
        self.in_progress()
        self.lets()

    def findings(self):
        self.specified()
        self.runs("finish", code=(1, 2))
        self.runs("review", "--task")
        self.runs("review", "--task", "--finding", "notes.py:6 it ignores the case")
        self.runs("checkpoint", "--pending", "write the docs")

    def reviewed(self):
        self.prompt("Let people search their notes", *self.at)
        self.edits(daily.SPEC, daily.NOTES)
        self.edit_file("tests/test_notes.py", daily.TESTS, *self.at)
        self.person_says("approve")
        self.edits("tests/test_notes.py", daily.TESTS)
        self.assertFalse(self.run_tests(*self.at))
        self.edits("notes.py", daily.CODE)
        self.assertTrue(self.run_tests(*self.at))
        self.runs("finish", "--report", daily.REPORT, code=(1, 2))
        self.runs("review", "--task")
        self.runs("review", "--task", "--passed")

    def long_request(self):
        self.prompt(LONG, *self.at)
        self.edits("README.md", "# My notes\n")

    def decisions(self):
        for n in range(12):
            remember(self.ws, {"id": f"choice-{n:02}", "kind": "decision", "scope": "workspace", "state": "current", "text": f"The readme title says {n}"})
        self.command("index")
        self.in_progress()

    def left(self, state, at):
        """The work of ``state``, left by one client. Returns its task."""
        self.setUp()
        self.at = at
        self.hook("SessionStart", *at, source="startup")
        getattr(self, state)()
        task = self.current(at[0])
        self.hook("SessionEnd", *at)
        return task

    def resumes(self, task, to, *more):
        self.at = to
        self.hook("SessionStart", *to, source="startup")
        self.prompt("Go on with it", *to)
        return self.runs("resume", task["id"][:12], *more)

    def test_the_other_client_gets_all_it_needs_and_its_next_step_runs(self):
        for state, (most, *said) in TABLE.items():
            for at, to in (CLIENTS, CLIENTS[::-1]):
                with self.subTest(state, to=to[1]):
                    task = self.left(state, at)
                    text = self.resumes(task, to)
                    if folder := os.environ.get("ATIPSPEC_SHOW"):
                        with open(os.path.join(folder, f"{state}-{to[1]}.txt"), "w", encoding="utf-8") as file:
                            file.write(text)
                    self.assertLessEqual(len(text), most, text)
                    self.assertEqual(text.splitlines()[0], f"Resumed AtipSpec task {task['id']} (from {at[1]}:{at[0]})")
                    places = [text.find(part) for part in said]
                    self.assertNotIn(-1, places, (said, text))
                    self.assertEqual(places, sorted(places), text)
                    self.runs_as_offered(text.splitlines()[-1], to)

    def runs_as_offered(self, line, to):
        argv = shlex.split(line[line.index("atipspec "):])[1:]
        if "a person" in line:
            code, text = self.cli_as(argv, person=True)
        else:
            code, text = self.agent(*argv, session=to[0], name=to[1])
        self.assertIn(code, (0, 1, 2) if argv[0] == "finish" else (0,), text)
        self.assertNotRegex(text, "(?i)unknown task|another live|replaced|resume (it|this)|usage:")
        (task,) = self.tasks()
        self.assertEqual((task["session"], task["provider"]), to)

    def test_who_reads_it_is_not_told_the_same_again(self):
        for at, to in (CLIENTS, CLIENTS[::-1]):
            with self.subTest(to=to[1]):
                task = self.left("in_progress", at)
                self.assertIn("Resumed AtipSpec", self.resumes(task, to))
                self.assertNotIn("Resumed AtipSpec", str(self.prompt("Now the second line", *to)))
                self.hook("SessionEnd", *to)
                # Handed over from a terminal, or read as a record: the client has not seen it.
                self.assertEqual(self.cli_as(["resume", task["id"], "--session", at[0], "--client", at[1]], person=True)[0], 0)
                self.assertIn("Resumed AtipSpec", str(self.prompt("Go on", *at)))
                self.hook("SessionEnd", *at)
                self.at = to
                self.runs("resume", task["id"], "--json")
                self.assertIn("Resumed AtipSpec", str(self.prompt("Go on", *to)))

    def test_the_changes_a_person_asked_for_are_said_until_they_accept_the_work(self):
        task = self.left("changes", CLIENTS[0])
        self.assertIn(NOTE, self.resumes(task, CLIENTS[1]))
        self.assertNotIn(NOTE, str(self.prompt("Go on", *self.at)))  # it has just read it
        for argv in (("task", "show"), ("finish",)):
            self.assertIn(f"\nTo change   {NOTE}\n", self.runs(*argv, code=(0, 1, 2)))
        self.hook("SessionEnd", *self.at)
        self.assertIn(NOTE, self.resumes(task, CLIENTS[0]))
        self.runs("finish", "--report", passing(self.root), code=(1, 2))
        self.person_says("approve")
        self.assertNotIn(NOTE, self.runs("task", "show"))

    def test_from_a_terminal_it_stays_with_a_session_that_is_there(self):
        self.at = CLIENTS[0]
        self.in_progress()
        task = self.current()
        text = self.runs("checkpoint")
        self.assertIn(f"\nNext        atipspec resume {task['id'][:12]}\n", text)
        self.assertEqual(self.cli_as(["resume", task["id"][:12]], person=True)[0], 0)
        self.assertEqual(self.current()["id"], task["id"])
        self.hook("SessionEnd", *self.at)
        self.assertEqual(self.cli_as(["resume", task["id"][:12]], person=True)[0], 0)
        self.assertEqual(self.tasks("claude-1"), [])  # that one ended: the next session of the client takes it

    def test_a_long_check_and_a_long_note_say_where_the_rest_is(self):
        self.at = CLIENTS[0]
        self.sensitive()
        self.person_says("scope", "--note", "n" * 1990, *[word for n in range(9) for word in ("--file", f"file:root:auth/{n}{'x' * 60}.py")])
        with connect(self.ws) as db, transaction(db, write=True):
            task = tracking.required_task(db, self.current()["id"])
            task["checks"] = [{"name": "scope", "status": "BLOCKED", "required": True, "detail": "y" * 400}]
            tracking.persist(db, task)
        whole = f"atipspec task show {task['id'][:12]} --json"
        self.runs("checkpoint")
        text = self.runs("resume")
        self.assertRegex(text, rf"\nA person asked for changes: scope changed .*n … \[cut: {whole}\]\n")
        self.assertRegex(text, rf"\nOpen checks: \(whole in {whole}\)\n  scope BLOCKED: y+…\n")
        self.assertIn("n" * 1990, self.runs(*shlex.split(whole)[1:]))
        self.assertIn(task["id"][:12], self.runs("approvals"))

    def test_what_is_cut_says_where_the_rest_is(self):
        self.at = CLIENTS[0]
        many = "".join(f"- AC-{n:03}: {'the search finds it ' * 20}{n}\n  - Test: tests/test_notes.py::Notes::test_{n}\n" for n in range(1, 13))
        self.prompt("Let people search their notes", *self.at)
        self.edits(daily.SPEC, daily.NOTES[:daily.NOTES.index("- AC-001")] + many)
        self.edit_file("notes.py", daily.CODE, *self.at)
        self.person_says("approve")
        self.edits("notes.py", daily.CODE)
        self.runs("finish", code=(1, 2))
        self.runs("checkpoint", *[word for n in range(3) for word in ("--pending", f"{n} " + "write it " * 100)])
        text, key = self.runs("resume"), self.current()["id"][:12]
        self.assertIn(f" … [cut: atipspec task show {key} --json]\n", text)
        self.assertRegex(text, r"AC-001: (the search finds it )+.* … \[cut: \.atipspec/specs/notes\.md\]\n")
        self.assertRegex(text, r"\n  \+\d+ more in \.atipspec/specs/notes\.md\n")
        self.assertRegex(text, rf"\n  \+\d+ more: atipspec task show {key} --json\n")


# The tests of the daily flow run in their module.
for name in [name for name in dir(daily.Daily) if name.startswith("test")]:
    setattr(Resumed, name, None)
