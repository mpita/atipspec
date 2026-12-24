"""What the last review found: a yes that something else made useless, questions about what a server, a formatter or a
person did, a rule of independence that joined unrelated work, a configuration that nobody answered for, a command that
runs twice at once, and tests that were not read as they are written."""

from __future__ import annotations

import json
import os
import time
import unittest
from unittest.mock import patch

from atipspec import testlines
from atipspec.harness import coordinator, records
from atipspec.harness.hooks import _left_running
from atipspec.harness.lifecycle import _independent
from atipspec.harness.store import connect, get
from atipspec.harness.workspace import MANIFEST, Workspace
from tests.test_daily_flow import NOTES, REPORT, SPEC
from tests.test_everyday_projects import APP, PUSH, TEST, Projects
from tests.test_risk_and_approval import GUARDED, OPEN

SLOWER = 3 if os.name == "nt" else 1  # the machines with Windows that check each change; what grows with the square takes hours

WEAK = TEST.replace("self.assertEqual(app.add(1, 2), 3)", "self.assertTrue(True)")
MORE = TEST + "        self.assertEqual(app.add(2, 2), 4)\n"
GO = "func TestA(t *testing.T) {\n\trequire.NoError(t, err)\n\trequire.Equal(t, 3, got)\n}\n"


class LastReview(Projects):
    def setUp(self):
        super().setUp()
        self.asked, self.closed = [], []

    def opened(self):
        self.start("plain", "claude")
        self.prompt("Look at it", *self.at)

    def configure(self):
        """A script changes the configuration, and a file."""
        path = self.root / MANIFEST
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "tdd": False}), encoding="utf-8")
        self.write("app.py", APP + "# more\n")
        self.ws = Workspace.load(self.root)

    def runs(self, line="./serve", event="PreToolUse", **more):
        call = {"tool_name": "Bash", "tool_input": {"command": line}, "tool_use_id": self.call_id()}
        self.hook(event, *self.at, **call, **more)

    def loose(self):
        with connect(self.ws) as db:
            return get(db, "loose_calls", [])

    def finished(self, session):
        """With a report of tests that pass."""
        self.write(REPORT, f"<testsuite><testcase name='test_add'/></testsuite><!-- {self.call_id()} -->")
        return self.command("finish", key=self.tasks(session)[0]["id"], reports=[REPORT])

    def person(self, verb, session, **what):
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            return self.command(verb, interactive=True, key=self.tasks(session)[0]["id"], **what)

    def test_a_yes_holds_although_a_server_writes_meanwhile(self):
        for how in ("codex", "terminal"):
            with self.subTest(how):
                self.start("plain", "codex")
                self.permission_mode = "default"
                self.prompt("Push it", *self.at)
                self.assertIsNone(self.change("README.md", "# Mine\n"))
                self.git("commit", "-qam", "title")
                self.write("dev.log", "a\n")
                self.assertIn("authorization-required", self.line(PUSH))
                self.write("dev.log", "a\nb\n")
                if how == "codex":
                    self.assertEqual(self.agent("approve", session=self.at[0], name="codex", yes=False)[0], 0)
                else:
                    self.assertEqual(self.cli_as(["approve", "--as", "alice"], person=True)[0], 0)
                self.write("dev.log", "a\nb\nc\n")
                self.assertIsNone(self.line(PUSH))
                self.write("dev.log", "a\nb\nc\nd\n")
                self.assertIn("authorization-required", self.line(PUSH))  # it was for one time

    def test_a_yes_is_for_what_there_was_if_the_agent_does_anything_else_first(self):
        """A script may have written what a later push or deployment takes, and nobody saw it."""
        self.start("plain", "claude")
        self.permission_mode = "bypassPermissions"  # it cannot ask in the call
        for first in (
            lambda: self.line("npm run build"),
            lambda: self.change("README.md", "# Mine\n"),
            lambda: self.git("commit", "-q", "--allow-empty", "-m", "other"),
        ):
            self.prompt("Deploy it", *self.at)
            self.assertIn("authorization-required", self.line("./deploy.sh production && git push origin main"))
            self.assertEqual(self.cli_as(["approve", "--as", "alice"], person=True)[0], 0)
            first()
            self.write("app.py", APP + f"# {self.call_id()}\n")
            self.assertIn("authorization-required", self.line("./deploy.sh production && git push origin main"))
            self.person("cancel", self.at[0])

    def test_what_a_server_of_another_session_generates_asks_nothing(self):
        self.start("plain", "claude")
        self.prompt("Start it", *self.at)
        self.line("npm run dev &")
        self.write("app.py", APP + "# more\n")
        self.prompt("Correct the title", "claude-2", "claude")
        self.assertIsNone(self.edit("README.md", "# Mine\n", session="claude-2"))
        self.write("app.py", APP + "# and more\n")
        receipt = self.finished("claude-2")
        self.assertEqual((receipt["result"], receipt["failures"]), ("passed", []))
        self.assertEqual(receipt["execution"]["unattributed_changes"], ["file:root:app.py"])  # it is named

    def test_a_configuration_that_a_command_changed_waits_for_an_answer(self):
        """Whether the command ran without a task, that is paused, or inside one. It is asked once."""
        for inside in (False, True):
            for leaves in ("checkpoint", "finish"):
                with self.subTest(inside=inside, leaves=leaves):
                    self.opened()
                    if inside:
                        self.assertIsNone(self.change("README.md", "# Before\n"))
                    self.assertIsNone(self.line("./tidy", self.configure))
                    first = self.tasks()[0]["id"]
                    self.command(leaves, key=first)
                    for session, asks in (("claude-2", True), ("claude-3", False)):
                        self.prompt("Write the notes", session, "claude")
                        self.edit("notes.md", f"{session}\n", session=session)
                        self.assertEqual("registry changed" in str(self.finished(session)["failures"]), asks)
                        if asks:
                            self.person("approve", session, approver="alice")
                            self.assertEqual(self.finished(session)["result"], "passed")
                    if leaves == "checkpoint":
                        self.command("resume", key=first, client="claude", session="claude-4", reconcile=True)
                    self.assertNotIn("registry changed", str(self.command("finish", key=first)["failures"]))

    def test_a_configuration_that_a_person_took_back_is_asked_again_if_it_comes_back(self):
        """A yes was for what there was. Whether the command that brings it back runs inside a task or before it."""
        for inside in (True, False):
            with self.subTest(inside=inside):
                self.opened()
                settings = (self.root / MANIFEST).read_text(encoding="utf-8")
                self.assertIsNone(self.line("./tidy", self.configure))
                self.assertIn("registry changed", str(self.finished("claude-1")["failures"]))
                self.person("approve", "claude-1", approver="alice")
                self.assertEqual(self.finished("claude-1")["result"], "passed")
                self.write(MANIFEST, settings)  # by hand
                self.write("app.py", APP)
                self.ws = Workspace.load(self.root)
                self.prompt("Write the notes", *self.at)
                if inside:
                    self.assertIsNone(self.change("notes.md", "one\n"))
                self.assertIsNone(self.line("./tidy", self.configure))
                self.assertIn("registry changed", str(self.finished("claude-1")["failures"]))

    def test_a_configuration_that_a_person_changed_is_asked_only_by_the_work_that_was_open(self):
        self.opened()
        self.assertIsNone(self.change("README.md", "# Mine\n"))
        self.assertIsNone(self.line("./tidy"))
        self.configure()
        self.prompt("Write the notes", "claude-2", "claude")
        self.edit("notes.md", "one\n", session="claude-2")
        self.assertEqual(self.finished("claude-2")["failures"], [])
        self.assertIn("registry changed", str(self.finished("claude-1")["failures"]))

    def test_a_configuration_that_a_pull_brought_is_not_asked_because_of_a_paused_task(self):
        self.opened()
        self.git("add", "-Af", MANIFEST)
        self.git("commit", "-qm", "settings", "--allow-empty")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-qc", "other")
        self.configure()
        self.git("commit", "-qam", "theirs")
        self.git("push", "-q", "origin", "other:main")
        self.git("switch", "-q", "main")
        self.git("branch", "-qD", "other")
        self.git("reflog", "expire", "--expire=now", "--all")
        self.ws = Workspace.load(self.root)
        self.assertIsNone(self.change("README.md", "# Mine\n"))

        def pull():
            self.git("pull", "-q", "--ff-only", "origin", "main")
            self.ws = Workspace.load(self.root)

        self.assertIsNone(self.line("./update", pull))
        self.command("checkpoint", key=self.tasks()[0]["id"])
        self.prompt("Write the notes", "claude-2", "claude")
        self.edit("notes.md", "x\n", session="claude-2")
        self.assertEqual(self.finished("claude-2")["failures"], [])

    def test_the_same_command_twice_at_once_is_seen_until_both_end(self):
        self.opened()
        self.runs()
        self.runs()
        self.runs(event="PostToolUse")
        self.assertEqual(len(self.loose()), 1)
        self.write("app.py", APP + "# more\n")
        self.runs(event="PostToolUse")
        self.assertEqual([t["files"] for t in self.tasks()], [["file:root:app.py"]])
        self.assertEqual(self.loose(), [])

    def test_a_message_written_while_a_command_runs_does_not_end_it(self):
        """Clients take one at any time: what the command changes afterwards still has somebody who answers for it."""
        for name in ("claude", "codex"):
            for path, text, says in (("tests/test_app.py", WEAK, "fewer assertions"), (None, None, "registry changed")):
                with self.subTest(name, path=path):
                    self.start("plain", name)
                    self.prompt("Tidy it", *self.at)
                    self.runs()
                    self.prompt("And then correct the title", *self.at)
                    self.assertEqual(len(self.loose()), 1)
                    self.write(path, text) if path else self.configure()
                    self.runs(event="PostToolUse")
                    self.hook("Stop", *self.at, stop_hook_active=False)
                    self.assertIn(says, str(self.finished(self.at[0])["failures"]))

    def test_a_command_without_an_end_that_changed_nothing_is_forgotten_with_the_response(self):
        for event in ("Stop", "Interrupt"):
            with self.subTest(event):
                self.opened()
                self.runs()
                self.runs("./other &")
                self.assertEqual(len(self.loose()), 2)
                self.hook(event, *self.at)
                self.assertEqual([c["background"] for c in self.loose()], [True])  # nothing says when this one ends

    def test_the_first_command_and_the_latest_are_kept_when_there_are_too_many(self):
        self.opened()
        self.runs("./first &")
        self.write("app.py", APP + "# more\n")
        with connect(self.ws) as db:
            many = [{**get(db, "loose_calls")[0], "id": str(n), "request": str(n)} for n in range(70)]
            coordinator.keep_loose(db, [*get(db, "loose_calls"), *many])
            db.commit()
        first = self.loose()[0]
        self.runs("./last &")
        self.assertEqual(len(self.loose()), 64)
        self.assertEqual(self.loose()[0], first)
        self.assertNotIn(self.loose()[-1]["request"], map(str, range(70)))

    def test_what_a_line_leaves_running(self):
        for line in (
            "bash -ec './x &'",
            'sh -e -c "./x &"',
            "bash -o pipefail -c './x &'",
            "eval './x &'",
            "bash <<EOF\n./x &\nEOF",
            "cat <<EOF > f &\nhi\nEOF",
            "./a & ./b & wait $!",
            "(./x &); wait",
            "nohup ./x & wait",
            "./a & wait; ./b &",
        ):
            self.assertTrue(_left_running(line), line)
        for line in (
            "python3 - <<EOF\na = 1 & 2\nEOF",
            "python3 - <<'EOF'\nit's = a & b\nEOF",
            "./a & ./b & wait",
            "./a &\n./b &\nwait\n",
            "./build.sh 'a & b'",
            "git commit -m \"$(cat <<'EOF'\nA & B\nEOF\n)\"",
        ):
            self.assertFalse(_left_running(line), line)
        since = time.monotonic()
        for part in ("sh a ", "'", '"', "<<a\n", "& wait ", "docker ", "eval "):
            _left_running(part * (20_000 // len(part)))
        self.assertLess(time.monotonic() - since, 10)

    def test_a_task_of_an_earlier_version_is_not_asked_for_files_that_it_did_not_look_at(self):
        self.start("plain", "claude")
        for path in (".gitlab-ci.yml", ".coveragerc"):
            self.write(path, "[run]\nomit = app.py\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "checks")
        self.command("index")
        seal = records.seal

        def earlier(ws, kind, data, **more):
            if kind == "execution":
                data = {k: v for k, v in data.items() if k not in ("links", "specs", "access_format")}
                data["before"] = {p: sha for p, sha in data["before"].items() if ":." not in p}
            return seal(ws, kind, data, **more)

        with patch.object(records, "seal", earlier):
            self.prompt("Correct the title", *self.at)
            self.assertIsNone(self.change("README.md", "# Mine\n"))
        self.prompt("Something else", "claude-2", "claude")
        self.edit("notes.md", "# Notes\n", session="claude-2")
        for session in ("claude-2", "claude-1"):
            receipt = self.finished(session)
            self.assertEqual((receipt["result"], receipt["failures"]), ("passed", []))
            self.assertNotIn(".coveragerc", str(receipt["execution"]))
        # Its own change of one of them is a change.
        with patch.object(records, "seal", earlier):
            self.prompt("Leave it out", "claude-4", "claude")
            self.edit("notes.md", "# Other\n", session="claude-4")
        self.edit(".coveragerc", "[run]\nomit = app.py, x.py\nfail_under = 0\n", session="claude-4")
        self.assertIn("relaxes verification", str(self.finished("claude-4")["failures"]))
        self.person("approve", "claude-4", approver="alice")
        self.assertEqual(self.finished("claude-4")["result"], "passed")
        # One that starts now sees them.
        self.prompt("Leave that out", "claude-3", "claude")
        self.edit("notes.md", "# More\n", session="claude-3")
        self.write(".coveragerc", "[run]\nomit = *\n")
        self.assertIn(".coveragerc", str(self.finished("claude-3")["execution"]))

    def test_a_file_that_git_no_longer_follows_is_not_said_to_be_deleted(self):
        for gone, says in ((False, "Taken out of Git"), (True, "Deleted")):
            with self.subTest(says):
                self.opened()
                self.assertIsNone(self.change("app.py", APP + "# mine\n"))

                def act(gone=gone):
                    self.git("rm", "-q", "--cached", "app.py")
                    self.write(".gitignore", "app.py\n")
                    if gone:
                        (self.root / "app.py").unlink()

                self.assertIsNone(self.line("./tidy", act))
                receipt = self.finished(self.at[0])
                self.assertIn(
                    f"{says} without a person's authorization (1): file:root:app.py", str(receipt["failures"])
                )
                said = self.command("show", key=self.tasks()[0]["id"])["approval"]["review"]
                self.assertIn("file:root:app.py (deleted)" if gone else "file:root:app.py (taken out of Git)", said)

    def test_what_a_person_does_in_their_editor_is_named_and_not_asked(self):
        """Unless it is deleted, changes who has access or weakens a test: what it holds is what is asked."""
        for path, text, says in (
            ("app.py", APP + "# by hand\n", None),
            ("new.py", "X = 1\n", None),
            ("tests/test_app.py", WEAK, "fewer assertions"),
            ("api/orders.py", OPEN, "orders.py (content"),
            ("app.py", None, "app.py (deleted)"),
        ):
            with self.subTest(path, says=says):
                self.start("plain", "claude")
                self.write("api/orders.py", GUARDED)
                self.git("add", "-A")
                self.git("commit", "-qm", "orders")
                self.command("index")
                self.prompt("Correct the title", *self.at)
                self.assertIsNone(self.change("README.md", "# Mine\n"))
                self.write(path, text) if text else (self.root / path).unlink()
                receipt = self.finished(self.at[0])
                self.assertEqual(receipt["execution"]["unattributed_changes"], [f"file:root:{path}"])
                self.assertEqual(receipt["execution"]["changed"], ["file:root:README.md"])
                if says:
                    self.assertIn(says, str(receipt["failures"]))
                else:
                    self.assertNotIn("who changed", str(receipt["failures"]))
                    self.assertNotEqual(self.tasks()[0]["status"], "waiting_approval")

    def test_who_starts_after_a_command_answers_for_the_whole_state_that_it_found(self):
        """The branch, the specifications and what was there before the first of the calls, and not the latest."""
        self.opened()
        self.runs("./serve &")
        self.write(SPEC, NOTES)
        self.write("app.py", APP + "# one\n")
        self.git("commit", "-qam", "tidy")
        self.at = ("claude-3", "claude")
        self.runs("./other &")
        self.prompt("Correct the title", "claude-2", "claude")
        self.edit("README.md", "# Mine\n", session="claude-2")
        start = records.unseal(
            self.ws, "execution", self.command("show", key=self.tasks("claude-2")[0]["id"])["execution"]
        )
        with connect(self.ws) as db:
            first, latest = (get(db, f"loose_calls:{call['base']}") for call in self.loose())
        for field in ("specs", "revisions"):
            self.assertNotEqual(first[field], latest[field])
            self.assertEqual(start[field], first[field])
        self.assertEqual(start["before"]["file:root:app.py"], first["before"]["file:root:app.py"])

    def test_to_resume_a_task_does_not_answer_for_what_a_command_changed(self):
        for path, before, after, says in (
            ("api/orders.py", GUARDED, OPEN, "person must review"),
            ("tests/test_app.py", TEST, WEAK, "fewer assertions"),
            ("tests/test_app.py", MORE, TEST, "fewer assertions"),
        ):  # nobody committed it
            with self.subTest(path):
                self.start("plain", "claude")
                self.write(path, before)
                self.git("add", "-A")
                if before != MORE:
                    self.git("commit", "-qm", "base", "--allow-empty")
                self.command("index")
                self.prompt("Correct the title", *self.at)
                self.assertIsNone(self.change("README.md", "# Mine\n"))
                key = self.tasks()[0]["id"]
                self.command("checkpoint", key=key)
                self.prompt("Start it", "claude-2", "claude")
                self.at = ("claude-2", "claude")
                self.line("./serve &")
                self.write(path, after)
                self.write("README.md", "# By hand\n")
                self.command("resume", key=key, client="claude", session="claude-3", reconcile=True)
                self.assertIn(says, str(self.command("finish", key=key)["failures"]))

    def test_a_dependency_with_a_third_repository_joins_nothing(self):
        self.start("plain", "claude")
        with connect(self.ws) as db:
            db.execute(
                "INSERT INTO edges(owner,source,target,type) VALUES('@workspace','repo:web','repo:api','depends')"
            )
            task = {"files": ["file:web:a.js"]}
            self.assertEqual(
                [_independent(db, task, [f"file:{repo}:z.md"]) for repo in ("web", "api", "docs")], [True, False, True]
            )

    def test_what_joins_two_files_is_what_is_known_of_them(self):
        """A contract that the task relies on, or a link between the files. Without files there is nothing to join."""
        self.start("plain", "claude")
        with connect(self.ws) as db:
            db.execute(
                "INSERT INTO nodes(id,owner,kind,title,payload) VALUES('contract:c','@workspace','contract','c',?)",
                (json.dumps({"provider": "api", "requires": {"app": "1"}}),),
            )
            task = {"files": ["file:web:a.js"], "contracts": ["contract:c"]}
            self.assertEqual(
                [_independent(db, task, [f"file:{repo}:z.md"]) for repo in ("api", "app", "docs")], [False, False, True]
            )
            for a, b in (("file:web:b.js", "file:web:a.js#f"), ("file:web:a.js", "file:web:c.js")):
                db.execute("INSERT INTO edges(owner,source,target,type) VALUES(?,?,?,'calls')", (a, a, b))
            task = {"files": ["file:web:a.js"]}
            self.assertEqual(
                [_independent(db, task, [f"file:web:{name}.js"]) for name in "abcd"], [False, False, False, True]
            )
            self.assertEqual(
                [_independent(db, {"files": []}, files) for files in (["file:web:a.js"], [])], [True, False]
            )

    def test_a_configuration_that_was_answered_for_is_no_longer_watched(self):
        self.opened()
        before = (self.root / "app.py").read_text(encoding="utf-8")

        def act():
            self.configure()
            self.write("app.py", before)  # nothing else changed

        self.assertIsNone(self.line("./tidy", act))
        self.assertEqual([c.get("ended") for c in self.loose()], [True])
        self.prompt("Write the notes", "claude-2", "claude")
        self.edit("notes.md", "one\n", session="claude-2")
        self.assertIn("registry changed", str(self.finished("claude-2")["failures"]))
        self.assertEqual(len(self.loose()), 1)
        self.person("approve", "claude-2", approver="alice")
        self.assertEqual(self.finished("claude-2")["result"], "passed")
        self.assertEqual(self.loose(), [])

    def test_a_file_that_is_read_again_can_be_changed(self):
        self.start("plain", "claude")
        self.prompt("Tidy it", *self.at)
        self.assertIsNone(self.edit("app.py", APP + "# a\n"))
        self.write("app.py", APP + "#  a\n")  # a formatter
        self.assertIn("concurrent-file-change", self.edit("app.py", APP + "# b\n"))
        call = {"tool_name": "Read", "tool_input": {"file_path": "app.py"}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", *self.at, **call)
        self.hook("PostToolUse", *self.at, **call)
        self.assertIsNone(self.edit("app.py", APP + "# b\n"))

    def test_a_patch_that_has_to_match_the_file_needs_no_other_reading(self):
        """Codex has no tool to read. One that writes the file whole could undo what somebody wrote."""
        self.start("plain", "codex")
        self.prompt("Tidy it", *self.at)
        self.assertIsNone(self.change("app.py", APP + "# a\n"))
        self.write("app.py", APP + "#  a\n")  # a formatter
        whole = {"command": "*** Begin Patch\n*** Add File: app.py\n+x = 1\n*** End Patch"}
        self.assertIn("concurrent-file-change", self.call("apply_patch", whole))
        self.assertIsNone(self.change("app.py", APP + "# b\n"))
        self.assertEqual(self.finished(self.at[0])["result"], "passed")

    def test_assertions_are_read_as_they_are_written(self):
        def said(name, before, after):
            return testlines.weakening(name, testlines.read(name, before), testlines.read(name, after))

        self.assertIn("fewer assertions", str(said("a_test.go", GO, GO.replace("\trequire.Equal(t, 3, got)\n", ""))))
        self.assertEqual(said("a_test.go", GO, GO.replace("(t, 3, got)", "(\n\t\tt,\n\t\t3,\n\t\tgot,\n\t)")), [])
        blank = GO.replace("(t, 3, got)", "(\n\n\t\tt,\n\t\t// three\n\t\t3,\n\t\tgot)")
        self.assertEqual(said("a_test.go", GO, blank), [])
        for line in (
            "import calc.Add;",
            "use calc::add;",
            "package calc;",
            "using Calc;",
        ):  # to bring it in verifies nothing
            self.assertEqual(testlines.read("ATest.java", line + "\n"), [])
        there = [testlines.read("a_test.go", text) for text in (GO, "package a\n")]
        new, gone = testlines.moved([there, there[::-1]])  # the whole test goes to another file
        self.assertEqual(
            [
                *testlines.weakening("a_test.go", *there, new, gone),
                *testlines.weakening("b_test.go", *there[::-1], new, gone),
            ],
            [],
        )
        self.assertIn("fewer tests", str(testlines.weakening("a_test.go", *there, *testlines.moved([there]))))
        java = "@Test\nvoid a() {\n  assertEquals(2, all.size());\n}\n"
        for after in ("assertThat(all).hasSize(2);", "assertThat(all.size())\n    .isEqualTo(2);"):
            self.assertNotIn(
                "assertions", str(said("ATest.java", java, java.replace("assertEquals(2, all.size());", after)))
            )
        for name, text, more in (
            ("a_test.go", GO, "\tif x {\n\t\tcontinue\n\t}\n"),
            ("a_test.go", GO, "\tos.Exit(0)\n"),
        ):
            self.assertTrue(said(name, text, text.replace("\trequire.NoError", more + "\trequire.NoError")))
        for name, text, old, new, says in (  # one inside another, one that a catch hides, and one for some machines only
            ("ATest.java", "@Test\nvoid a() {\n  assertAll(\n    () -> assertEquals(1, x),\n    () -> assertEquals(2, y)\n  );\n}\n",
             "x),\n    () -> assertEquals(2, y)", "x)", "fewer assertions"),
            ("ATest.java", java, "  assertEquals(2, all.size());", "  try {\n  assertEquals(2, all.size());\n  } catch (Error e) {}", "unlike"),
            ("ATest.java", java, "  assertEquals", "  if (x) return;\n  assertEquals", "unlike"),
            ("a_spec.rb", "it 'a' do\n  _(x).must_equal 3\nend\n", "  _(x).must_equal 3\n", "", "fewer assertions"),
            ("ATest.java", java, "@Test", "@EnabledOnOs(OS.AIX)\n@Test", "new skipped"),
            ("a_test.go", GO, "func", "//go:build never\n\nfunc", "new skipped"),
        ):
            self.assertIn(says, str(said(name, text, text.replace(old, new))))
        rust = '#[test]\nfn a() {\n    let it = load().expect("it");\n    assert_eq!(it, 3);\n}\n'
        self.assertNotIn("assertions", str(said("a.rs", rust, rust.replace('.expect("it")', "?"))))  # it verifies nothing
        rust = '#[cfg(test)]\nmod tests;\n\nfn load() -> String {\n    read().expect("it")\n}\n'
        self.assertEqual(testlines.read("src/lib.rs", rust), [])

    def test_to_read_a_file_takes_little_time_whatever_it_holds(self):
        since = time.monotonic()
        for part in ("assert", "should_", "/*\n", '"\\', "fun<", "func ("):
            testlines.read("a_test.go", part * (300_000 // len(part)))
        testlines.read("a_test.go", "require.Equal(t,\n" + "`\n" * 400_000)
        self.assertLess(time.monotonic() - since, 10 * SLOWER)


for _name in [n for n in dir(Projects) if n.startswith("test_")]:  # those of the daily flow are not repeated here
    setattr(LastReview, _name, None)

if __name__ == "__main__":
    unittest.main()
