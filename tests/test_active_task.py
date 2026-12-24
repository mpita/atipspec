"""The daily commands work on the task one means, without its ID, and never pick another session's."""
import contextlib
import io
import json
import os
import shlex
import unittest
from unittest import mock

from atipspec.cli import build_parser, main
from atipspec.harness.effects import classify_shell
from atipspec.harness import approvals, tracking
from atipspec.harness.store import connect, transaction
from tests.test_stabilization import Clients

MARKERS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")


class ActiveTask(Clients):
    def setUp(self):
        super().setUp()
        self.command("index")

    def work(self, name="area.py", session="claude-1", client="claude"):
        self.prompt(f"Tidy {name}", session, client)
        self.edit_file(name, "x = 2\n", session, client)
        (task,) = self.tasks(session)
        return task

    def run_cli(self, *argv, code=0, **env):
        """``argv`` without ``--root``, in a process whose session variables are exactly ``env``."""
        out, err = io.StringIO(), io.StringIO()
        command, *rest = argv
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            for marker in MARKERS:
                if marker not in env:
                    os.environ.pop(marker, None)
            status = main([command, "--root", str(self.root), *rest])
        self.assertEqual(status, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def state(self, task):
        return self.command("show", key=task["id"])

    def test_the_only_task_goes_through_the_four_commands(self):
        task = self.work()
        self.assertIn(task["id"], self.run_cli("task", "show"))
        self.run_cli("checkpoint")
        self.assertEqual(self.state(task)["status"], "interrupted")
        self.run_cli("resume")
        resumed = self.state(task)
        # The same session keeps it, so what a person approved there stays.
        self.assertEqual((resumed["provider"], resumed["session"]), ("claude", "claude-1"))
        self.assertNotIn(resumed["status"], ("interrupted", "completed"))
        self.assertTrue(self.run_cli("finish").startswith("passed"))
        self.assertIn(task["id"], self.run_cli("task", "show"))

    def test_no_task_is_an_error_with_the_next_step(self):
        for command in (("task", "show"), ("checkpoint",), ("resume",), ("finish",)):
            text = self.run_cli(*command, code=1)
            self.assertIn("atipspec tasks", text, command)

    def test_two_open_tasks_are_listed_and_none_is_chosen(self):
        first, second = self.work("a.py", "one"), self.work("b.py", "two")
        for command, line in ((("finish",), "atipspec finish "), (("checkpoint",), "atipspec checkpoint "),
                              (("task", "show"), "atipspec task show ")):
            text = self.run_cli(*command, code=1)
            for task in (first, second):
                self.assertIn(line + task["id"][:12], text)
                self.assertIn(task["goal"], text)
        self.assertEqual({t["status"] for t in self.tasks()}, {first["status"]})

    def test_at_most_five_candidates_are_listed(self):
        for n in range(7):
            self.work(f"f{n}.py", f"s{n}")
        text = self.run_cli("finish", code=1)
        self.assertEqual(text.count("atipspec finish "), 5)
        self.assertIn("+2 more", text)

    def test_the_id_still_works(self):
        first, _ = self.work("a.py", "one"), self.work("b.py", "two")
        self.assertIn(first["id"], self.run_cli("task", "show", first["id"][:12]))
        self.run_cli("checkpoint", first["id"])
        self.assertEqual(self.state(first)["status"], "interrupted")

    def test_a_known_session_gets_its_own_task(self):
        first, second = self.work("a.py", "one"), self.work("b.py", "two")
        text = self.run_cli("task", "show", CLAUDE_CODE_SESSION_ID="two")
        self.assertIn(second["id"], text)
        self.assertNotIn(first["id"], text)
        self.run_cli("checkpoint", CLAUDE_CODE_SESSION_ID="two")
        self.assertEqual(self.state(first)["status"], first["status"])
        self.run_cli("resume", CLAUDE_CODE_SESSION_ID="two")
        self.assertEqual(self.state(second)["session"], "two")

    def test_a_known_session_never_takes_the_task_of_another(self):
        task = self.work("a.py", "one")
        for command in (("task", "show"), ("checkpoint",), ("finish",)):
            text = self.run_cli(*command, code=1, CLAUDE_CODE_SESSION_ID="other")
            self.assertIn("this session", text)
            self.assertIn(task["id"][:12], text)
        self.assertEqual(self.state(task)["status"], task["status"])
        other = self.work("b.py", "two")
        for paused in (task, other):
            self.run_cli("checkpoint", paused["id"])
        text = self.run_cli("resume", code=1, CLAUDE_CODE_SESSION_ID="other")  # it may be any of the two
        for paused in (task, other):
            self.assertIn(f"atipspec resume {paused['id'][:12]}", text)
            self.assertIn(paused["goal"], text)
        self.run_cli("task", "cancel", other["id"])
        self.run_cli("resume", CLAUDE_CODE_SESSION_ID="other")  # the only one that stopped is the one that is meant
        self.assertEqual(self.state(task)["session"], "other")

    def test_a_paused_task_is_for_resume_and_show(self):
        paused, working = self.work("a.py", "one"), self.work("b.py", "two")
        self.run_cli("checkpoint", paused["id"])
        self.run_cli("finish")  # the only one that is not paused
        self.assertEqual(self.state(working)["status"], "completed")
        self.assertIn(paused["id"], self.run_cli("task", "show"))
        self.assertIn("atipspec resume " + paused["id"][:12], self.run_cli("finish", code=1))
        self.run_cli("resume")
        self.assertNotEqual(self.state(paused)["status"], "interrupted")

    def test_each_client_gets_its_own_task(self):
        claude, codex = self.work("a.py", "one"), self.work("b.py", "two", "codex")
        self.assertIn(codex["id"], self.run_cli("task", "show", CODEX_THREAD_ID="two"))
        self.assertIn(claude["id"], self.run_cli("task", "show", CLAUDE_CODE_SESSION_ID="one"))
        # One client run from inside the other: the variables do not tell which one asks.
        text = self.run_cli("finish", code=1, CLAUDE_CODE_SESSION_ID="one", CODEX_THREAD_ID="none")
        self.assertIn(claude["id"][:12], text)

    def suggested(self, text):
        """The first command an error suggests, as a person copies it."""
        line = next(line for line in text.splitlines() if line.startswith("  atipspec "))
        return shlex.split(line.strip().split("   ")[0])[1:]

    def holder(self, task):
        state = self.state(task)
        return state["provider"], state["session"]

    def test_a_task_left_without_checkpoint_is_resumed_from_a_terminal(self):
        task = self.work()
        self.run_cli("resume", "--client", "codex")
        provider, session = self.holder(task)
        self.assertEqual(provider, "codex")
        self.assertNotEqual(session, "claude-1")  # another client never takes over the session name

    def handed(self, name="area.py", session="claude-1"):
        """A task of Claude that a person hands to Codex from a terminal."""
        task = self.work(name, session)
        self.run_cli("resume", task["id"], "--client", "codex")
        return task

    def test_the_next_new_session_goes_on_with_what_a_person_handed_over(self):
        self.hook("SessionStart", "cx-old", "codex", source="startup")
        task = self.handed()
        self.edit_file("other.py", "x = 1\n", "cx-old", "codex")  # it was there before: it works on its own
        self.assertNotEqual(self.holder(task), ("codex", "cx-old"))
        self.hook("SessionStart", "cx-new", "codex", source="startup")
        self.prompt("Go on", "cx-new", "codex")
        self.shell("ls", "cx-new", "codex")
        self.assertNotEqual(self.holder(task), ("codex", "cx-new"))  # to read takes nothing
        denied, _ = self.edit_file("area.py", "x = 3\n", "cx-new", "codex")
        self.assertIsNone(denied)
        self.assertEqual(self.holder(task), ("codex", "cx-new"))
        self.assertIn("Go on", self.state(task)["requests"])
        # The one after finds nobody's work: it opens its own task, and that file is taken.
        self.hook("SessionStart", "cx-next", "codex", source="startup")
        self.assertIn("reserved", self.edit_file("area.py", "x = 4\n", "cx-next", "codex")[0])
        self.assertEqual(self.holder(task), ("codex", "cx-new"))

    def test_with_two_tasks_handed_over_none_is_chosen(self):
        tasks = [self.handed("a.py", "one"), self.handed("b.py", "two")]
        self.hook("SessionStart", "cx-new", "codex", source="startup")
        self.edit_file("c.py", "x = 3\n", "cx-new", "codex")
        self.assertNotIn(("codex", "cx-new"), [self.holder(t) for t in tasks])
        text = self.run_cli("resume", code=1, CODEX_THREAD_ID="cx-other")
        for task in tasks:
            self.assertIn(task["id"][:12], text)

    def test_what_was_handed_over_brings_no_approval(self):
        task = self.handed()
        with connect(self.ws) as db, transaction(db, write=True):
            taken = tracking.required_task(db, task["id"])
            approvals.request(taken, action="edit", level="CRITICAL", files=taken["files"], reason="x")
            approvals._record(db, taken, taken["approval"], "approved", "alice", f"codex:{taken['session']}", None)
            taken["approval"] = None
            tracking.persist(db, taken)
        self.hook("SessionStart", "cx-new", "codex", source="startup")
        self.edit_file("area.py", "x = 3\n", "cx-new", "codex")
        self.assertEqual(self.holder(task), ("codex", "cx-new"))
        self.assertEqual([a["status"] for a in self.command("approvals")], ["revoked"])

    def test_resume_prefers_the_paused_task(self):
        paused, working = self.work("a.py", "one"), self.work("b.py", "two")
        self.run_cli("checkpoint", paused["id"])
        self.run_cli("resume")
        self.assertNotEqual(self.state(paused)["status"], "interrupted")
        self.assertEqual(self.holder(working), ("claude", "two"))

    def test_the_suggested_resume_lets_the_asking_session_edit(self):
        for command in (("resume", "--client", "codex"), ("resume",), ("finish",)):
            with self.subTest(command=command):
                name = f"f{len(self.tasks())}.py"
                task = self.work(name, "old-" + name)
                if command == ("finish",):
                    self.run_cli("checkpoint", task["id"])
                asking = "cx-" + name
                self.prompt("Go on", asking, "codex")
                text = self.run_cli(*command, code=1, CODEX_THREAD_ID=asking)
                line = next(x for x in text.splitlines() if task["id"][:12] in x)
                argv = shlex.split(line.strip().split("   ")[0])[1:]
                self.assertEqual(argv[:2], ["resume", task["id"][:12]])
                self.assertEqual(self.holder(task), ("claude", "old-" + name))  # nothing was taken
                self.run_cli(*argv)  # copied as it is, even into a terminal
                self.assertIsNone(self.edit_file(name, "x = 3\n", asking, "codex")[0])
                self.run_cli("finish", task["id"])  # the next round starts with nothing open

    def test_resume_by_id_stays_in_the_session_that_asks(self):
        task = self.work()
        self.run_cli("checkpoint", task["id"])
        self.prompt("Go on", "cx-new", "codex")
        self.run_cli("resume", task["id"][:12], "--client", "codex", CODEX_THREAD_ID="cx-new")
        self.assertEqual(self.holder(task), ("codex", "cx-new"))
        self.assertIsNone(self.edit_file("area.py", "x = 3\n", "cx-new", "codex")[0])
        # Without --client too, and the variables of the other client do not count for an explicit one.
        self.run_cli("resume", task["id"], CLAUDE_CODE_SESSION_ID="cl-new")
        self.assertEqual(self.holder(task), ("claude", "cl-new"))
        self.run_cli("resume", task["id"], "--client", "codex", CLAUDE_CODE_SESSION_ID="cl-new")
        self.assertNotIn(self.holder(task)[1], ("cl-new", "cx-new"))

    def test_an_explicit_session_always_wins(self):
        task = self.work()
        self.run_cli("resume", "--session", "chosen", CLAUDE_CODE_SESSION_ID="claude-1")
        self.assertEqual(self.holder(task), ("claude", "chosen"))
        self.run_cli("resume", task["id"], "--session", "again", CLAUDE_CODE_SESSION_ID="other")
        self.assertEqual(self.holder(task), ("claude", "again"))
        second = self.work("b.py", "two")
        self.run_cli("resume", "--session", "two")  # it also says which of the two
        self.assertEqual(self.holder(second), ("claude", "two"))
        self.run_cli("resume", "--session", "again", CLAUDE_CODE_SESSION_ID="nobody")
        self.assertEqual(self.holder(task), ("claude", "again"))

    def test_an_approval_stays_with_its_session_only(self):
        apply = {"tool_name": "Bash", "tool_input": {"command": "terraform apply"}}

        def asked(session):
            return self.hook("PreToolUse", session, "claude", tool_use_id=self.call_id(), **apply)

        task = self.work()
        self.assertIn("permissionDecision", str(asked("claude-1")))
        self.person("approve", key=task["id"], approver="alice")
        self.run_cli("checkpoint", task["id"])
        self.run_cli("resume", task["id"], CLAUDE_CODE_SESSION_ID="claude-1")
        self.assertNotIn("permissionDecision", str(asked("claude-1")))  # its approval came back with it
        self.run_cli("checkpoint", task["id"])
        self.prompt("Go on", "claude-2")
        self.run_cli("resume", task["id"], CLAUDE_CODE_SESSION_ID="claude-2")
        self.assertEqual(self.command("approvals")[0]["status"], "revoked")
        self.assertIn("permissionDecision", str(asked("claude-2")))

    def test_suggestions_keep_the_options_given(self):
        self.work("a.py", "one"), self.work("b.py", "two")
        for argv, kept in ((("finish", "--report", "a b.xml"), ["--report", "a b.xml"]),
                           (("checkpoint", "--pending", "write tests"), ["--pending", "write tests"]),
                           (("resume", "--reconcile"), ["--reconcile"])):
            with self.subTest(argv=argv):
                suggested = self.suggested(self.run_cli(*argv, code=1))
                self.assertEqual(suggested[0], argv[0])
                self.assertLessEqual(set(kept), set(suggested))
        # From a terminal, resume names the session that holds each one.
        self.assertIn("--session", self.suggested(self.run_cli("resume", code=1)))

    def test_a_known_session_does_not_take_a_live_task_by_its_id(self):
        task = self.work("a.py", "one")
        self.prompt("Look around", "two")
        for reconcile in ((), ("--reconcile",)):
            text = self.run_cli("resume", task["id"], *reconcile, code=1, CLAUDE_CODE_SESSION_ID="two")
            self.assertIn("Another live session", text)
            self.assertEqual(self.state(task)["session"], "one")
        line = next(x for x in text.splitlines() if x.strip().startswith("atipspec resume"))
        argv = shlex.split(line.strip())[1:]
        self.assertIn("--reconcile", argv)
        self.run_cli(*argv, CLAUDE_CODE_SESSION_ID="two")  # said on purpose
        self.assertEqual(self.state(task)["session"], "two")

    def test_a_session_with_work_done_and_work_going_on_means_the_current_one(self):
        first = self.work("a.py", "one")
        self.hook("Stop", "one")
        self.prompt("Now something unrelated: write the billing exporter", "one")
        self.edit_file("billing/export.py", "x = 3\n", "one")
        self.hook("Stop", "one")
        self.prompt("And add its header", "one")
        tasks = self.tasks("one")
        self.assertEqual(len(tasks), 2, tasks)
        current = next(t for t in tasks if t["id"] != first["id"])
        self.run_cli("checkpoint", CLAUDE_CODE_SESSION_ID="one")
        self.assertEqual(self.state(current)["status"], "interrupted")
        self.assertNotEqual(self.state(first)["status"], "interrupted")

    def test_a_goal_never_shares_the_line_of_a_suggested_command(self):
        self.prompt("Tidy $(touch pwned); echo done", "one")
        self.edit_file("a.py", "x = 2\n", "one")
        self.work("b.py", "two")
        text = self.run_cli("finish", code=1)
        for line in text.splitlines():
            if "$(touch" in line:
                self.assertTrue(line.lstrip().startswith("#"), line)
            if line.strip().startswith("atipspec finish"):
                self.assertEqual(len(shlex.split(line)), 5, line)  # atipspec finish ID --root DIR

    def test_suggestions_keep_the_root_given(self):
        self.work("a.py", "one"), self.work("b.py", "two")
        root = shlex.quote(str(self.root))
        for argv in (("finish",), ("checkpoint",), ("resume",)):
            text = self.run_cli(*argv, code=1)
            self.assertIn(f"--root {root}", self.suggested_line(text, argv[0]), argv)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["task", "--root", str(self.root), "show"]), 1)
        line = self.suggested_line(err.getvalue(), "task")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(shlex.split(line)[1:]), 0)  # it runs as printed

    def suggested_line(self, text, command):
        return next(x.strip() for x in text.splitlines() if x.strip().startswith("atipspec " + command))

    def test_show_prefers_work_that_is_not_paused(self):
        paused, working = self.work("a.py", "one"), self.work("b.py", "two")
        self.run_cli("checkpoint", paused["id"])
        self.assertIn(working["id"], self.run_cli("task", "show"))

    def test_show_gives_a_session_its_own_closed_task_not_another_s_open_one(self):
        other = self.work("a.py", "one")
        self.run_cli("finish")
        mine = self.work("b.py", "two")
        self.run_cli("finish")
        third = self.work("c.py", "three")
        text = self.run_cli("task", "show", CLAUDE_CODE_SESSION_ID="one")
        self.assertIn(other["id"], text)
        self.assertNotIn(mine["id"], text)
        self.assertNotIn(third["id"], text)
        self.assertIn("this session", self.run_cli("task", "show", code=1, CLAUDE_CODE_SESSION_ID="none"))

    def test_an_old_paused_task_is_not_hidden_by_newer_closed_ones(self):
        task = self.work()
        self.run_cli("checkpoint")
        with connect(self.ws) as db:
            for n in range(501):
                db.execute(
                    "INSERT INTO tasks(execution,session,provider,status,updated,version,body,id) "
                    "VALUES(NULL,'s','claude','completed','9999',1,?,?)", ('{"status": "completed"}', f"{n:032x}"))
        self.run_cli("resume")
        self.assertNotEqual(self.state(task)["status"], "interrupted")

    def test_the_listed_goals_carry_no_control_characters(self):
        first, _ = self.work("a.py", "one"), self.work("b.py", "two")
        with connect(self.ws) as db:
            body = json.loads(db.execute("SELECT body FROM tasks WHERE id=?", (first["id"],)).fetchone()[0])
            body["goal"] = "\x1b[2Jgone"
            db.execute("UPDATE tasks SET body=? WHERE id=?", (json.dumps(body), first["id"]))
        self.assertNotIn("\x1b", self.run_cli("finish", code=1))

    def test_help_is_a_read_only_as_the_command(self):
        self.assertEqual(classify_shell("atipspec help --all").action, "inspect")
        self.assertNotEqual(classify_shell("atipspec install --client help").action, "inspect")


class DailyHelp(unittest.TestCase):
    def help(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with contextlib.suppress(SystemExit):
                main(list(argv))
        return out.getvalue()

    def listed(self, text):
        return [line.split()[0] for line in text.splitlines() if line.startswith("    ") and line[4:5].isalpha()]

    def test_help_shows_the_daily_commands_and_says_where_the_rest_are(self):
        text = self.help("--help")
        self.assertLessEqual(len(self.listed(text)), 12)
        self.assertIn("atipspec help --all", text)

    def test_help_all_names_every_command_once_by_group(self):
        text = self.help("help", "--all")
        parser = build_parser()
        every = next(a for a in parser._actions if a.dest == "command").choices
        names = [line.split()[0] for line in text.splitlines() if line.startswith("  ")]
        self.assertCountEqual(names, set(every) - {"help"})
        for title in ("Daily", "Guided delivery", "Integration", "Maintenance"):
            self.assertIn(title + ":", text)

    def test_a_hidden_command_keeps_its_own_help(self):
        self.assertIn("--base", self.help("merge-check", "--help"))


if __name__ == "__main__":
    unittest.main()
