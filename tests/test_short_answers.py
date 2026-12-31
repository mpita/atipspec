"""What an agent reads through a pipe: a short summary by default, the whole record with --json."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shlex
import uuid
from unittest.mock import patch

from atipspec.cli import main
from atipspec.harness import mcp, tracking
from atipspec.harness.memory import remember
from atipspec.harness.render import VIEWS
from atipspec.harness.store import connect, monitor, transaction
from atipspec.harness.workspace import Workspace
from tests import test_daily_flow as daily
from tests import test_setup
from tests.test_stabilization import Clients
from tests.helpers import passing

LONG = "Rename every label of the interface and keep the behaviour " * 40
SIZES = {"tasks": 1500, "status": 1500, "show": 1200, "receipt": 900}


class Piped(Clients):
    def setUp(self):
        super().setUp()
        for i in range(12):
            self.write(f"src/module_with_a_rather_long_name_{i}.py", "x = 1\n")
        self.command("index")
        self.prompt(LONG)
        for i in range(12):
            self.edit_file(f"src/module_with_a_rather_long_name_{i}.py", "x = 2\n")
        (self.task,) = self.tasks()

    def piped(self, *argv, code=0):
        out = io.StringIO()
        command, *rest = argv
        with contextlib.redirect_stdout(out):
            self.assertEqual(main([command, "--root", str(self.root), *rest]), code, out.getvalue())
        return out.getvalue()

    def short(self, view, *argv, code=0):
        text = self.piped(*argv, code=code)
        self.assertLessEqual(len(text), SIZES[view], text)
        self.assertFalse(text.startswith(("{", "[")), text)
        return text

    def test_the_four_answers_are_short_and_json_keeps_the_record(self):
        task = self.task
        self.assertIn(task["id"][:12], self.short("tasks", "tasks"))
        self.assertIn("Workspace", self.short("status", "workspace", "status"))
        shown = self.short("show", "task", "show", task["id"])
        self.assertIn("more", shown)
        self.assertIn(f"atipspec finish {task['id'][:12]}", shown)

        (listed,) = json.loads(self.piped("tasks", "--json"))
        self.assertLessEqual({"checks", "revisions", "files"}, set(listed))
        self.assertEqual(len(listed["files"]), 12)
        self.assertIn("turn_log", json.loads(self.piped("task", "show", task["id"], "--json")))
        status = json.loads(self.piped("workspace", "status", "--json"))
        self.assertLessEqual({"repositories", "tasks", "recent", "usage"}, set(status))

        done = self.short("receipt", "finish", task["execution"])
        self.assertTrue(done.startswith("passed"), done)
        self.assertIn("Not verified", done)
        self.assertIn("behavioral tests SKIPPED", done)
        self.assertIn(f"atipspec task show {task['id'][:12]} --json", done)

    def test_a_failed_finish_keeps_its_exit_code_and_says_what_failed(self):
        for i in range(12):
            (self.root / f"src/module_with_a_rather_long_name_{i}.py").unlink()
        text = self.short("receipt", "finish", self.task["execution"], code=1)
        self.assertTrue(text.startswith("failed"), text)
        self.assertIn("Deleted without a person's authorization (12)", text)
        self.assertIn(f"atipspec finish {self.task['id'][:12]}", text)

    def test_finish_json_and_the_workspace_group_print_the_receipt(self):
        first = json.loads(self.piped("finish", self.task["execution"], "--json"))
        self.assertIn("quality", first)
        self.command("begin", goal="Add a note", files=["file:root:note.md"])
        self.write("note.md", "note\n")
        execution = self.tasks()[0]["execution"]
        self.assertIn("quality", json.loads(self.piped("workspace", "finish", execution)))


class Bounds(Clients):
    """Many items, long texts and hostile bytes must neither grow the answer nor hide a failure."""

    def view(self, name, data):
        text = VIEWS[name](data)
        self.assertLess(len(text), SIZES[name], text)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("hunter2", text)
        return text

    def task(self, n, status="blocked"):
        noise = "\x1b[31mpassword=hunter2 " + LONG
        names = [f"file:root:{'deep/' * 20}{i}.py" for i in range(200)]
        return {"id": f"{n:032x}", "status": status, "risk": "MODERATE", "mode": "DIRECT", "provider": "claude",
                "session": noise, "turns": 3, "goal": noise, "requests": [noise] * 30, "execution": "e" * 64,
                "files": names, "changed": names, "unattributed_changes": names, "contracts": names,
                "pending_dependencies": names, "reason": noise, "evidence": "f" * 64, "assurance": "structural",
                "checks": [{"name": "criterion", "status": "BLOCKED", "required": True, "detail": noise}] * 100}

    def test_lists_say_how_much_they_left_out(self):
        items = [self.task(n) for n in range(100)]
        text = self.view("tasks", items)
        self.assertRegex(text, r"\+\d+ more \(\d+ blocked\)")
        self.assertIn("--json", text)
        status = self.view("status", {
            "workspace": LONG, "files": 1, "relations": 1, "fts5": True, "tasks": items,
            "repositories": {f"repository-{i}": {"status": "absent"} for i in range(80)},
            "issues": [LONG] * 90, "limits": [LONG] * 90,
        })
        self.assertIn("100 open, 100 need attention", status)
        self.assertRegex(status, r"\+\d+ more issues")
        self.assertIn("Repositories  80", status)

    def test_show_bounds_a_long_task(self):
        text = self.view("show", self.task(1))
        self.assertIn("BLOCKED: criterion x100", text)
        self.assertIn("more lines", text)

    def test_show_prints_a_pending_decision_whole(self):
        task = self.task(1, "waiting_approval")
        labels = ("AtipSpec needs a person's decision", "Situation", "Current", "Proposed", "Covers", "Impact", "Risk",
                  "Options")
        lines = [f"{label}: {n} " + "word " * 50 + f"end-of-{n}" for n, label in enumerate(labels)]
        lines.append("Extra: password=hunter2 \x1b[31m" + LONG)
        task["approval"] = {"status": "pending", "action": "integrate", "level": "HIGH", "brief": "\n".join(lines)}
        text = VIEWS["show"](task)
        for line in lines[:-1]:
            self.assertIn("  " + line, text.splitlines())
        (extra,) = [line for line in text.splitlines() if line.startswith("  Extra:")]
        self.assertEqual(len(extra), 702)  # no line of a brief is endless
        self.assertNotIn("hunter2", text)
        self.assertNotIn("\x1b", text)
        self.assertIn("BLOCKED: criterion x100", text)
        brief = sum(len(line) + 1 for line in text.splitlines() if line.startswith("  ") and ": " in line
                    and line.split(":")[0].strip() in (*labels, "Extra"))
        self.assertLess(len(text) - brief, SIZES["show"], text)

    def test_a_receipt_never_hides_a_failure(self):
        noise = "\x1b[2Jtoken=hunter2 " + LONG
        receipt = {
            "id": "a" * 64, "result": "failed", "failures": [f"{n} {noise}" for n in range(60)], "limits": [noise] * 40,
            "imported_junit": [{"path": "deep/" * 60 + "junit.xml"}] * 5, "decision": noise,
            "execution": {"id": "e" * 64, "task_id": "b" * 32, "risk": "HIGH", "criteria": ["t"]},
            "quality": [{"name": "criterion", "status": "SKIPPED", "required": True, "detail": noise}] * 90,
        }
        text = self.view("receipt", receipt)
        self.assertIn("Failures (60)", text)
        self.assertRegex(text, r"\+\d+ more failures")
        self.assertIn("SKIPPED: criterion x90", text)
        self.assertIn(f"Detail      atipspec task show {'b' * 12} --json", text)
        self.assertIn("atipspec approve " + "b" * 12, text)

    def test_every_mandatory_check_that_did_not_pass_is_named(self):
        names = ("implementation", "scope", "dependencies", "test strength", "test expectations", "report freshness",
                 "architecture and contracts")
        checks = [{"name": name, "status": status, "required": True, "detail": LONG}
                  for name, status in zip(names, ["FAILED", "BLOCKED", "UNKNOWN"] * 3)]
        checks += [{"name": f"optional {n}", "status": "SKIPPED", "detail": LONG} for n in range(30)]
        checks += [{"name": f"passed {n}", "status": "PASSED", "detail": LONG} for n in range(30)]
        receipt = {"id": "a" * 64, "result": "failed", "failures": [LONG] * 20, "limits": [LONG] * 20,
                   "quality": checks, "execution": {"id": "e" * 64, "task_id": "b" * 32, "risk": "LOW"}}
        task = {**self.task(1), "checks": checks}
        for text in (self.view("receipt", receipt), self.view("show", task)):
            for name in names:
                self.assertIn(name, text)

    def test_a_forbidden_change_is_cancelled_by_a_person(self):
        text = self.view("receipt", {"id": "a" * 64, "result": "failed", "failures": [], "quality": [],
                                     "execution": {"id": "e" * 64, "task_id": "b" * 32, "risk": "FORBIDDEN"}})
        self.assertIn("a person", text)


class ManyTasks(Clients):
    def test_totals_are_real_and_old_blocked_work_stays_visible(self):
        self.command("begin", goal="The oldest, stuck task", files=["file:root:old.py"])
        with connect(self.ws) as db, transaction(db, write=True):
            row = dict(db.execute("SELECT * FROM tasks").fetchone())
            body = json.loads(row["body"])
            oldest = body["id"]
            body["status"] = "blocked"
            db.execute("UPDATE tasks SET status='blocked', updated='2000-01-01T00:00:00Z', body=?", (json.dumps(body),))
            columns = ",".join(row)
            for _ in range(300):
                key = uuid.uuid4().hex
                clone = {**row, "id": key, "execution": key, "status": "implemented",
                         "body": json.dumps({**body, "id": key, "execution": key, "status": "implemented"})}
                db.execute(f"INSERT INTO tasks({columns}) VALUES({','.join('?' * len(row))})", list(clone.values()))

        def piped(*argv):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main([argv[0], "--root", str(self.root), *argv[1:]]), 0)
            return out.getvalue()

        summary = piped("workspace", "status")
        self.assertIn("301 open, 1 need attention", summary)
        for text in (summary, piped("tasks")):
            self.assertLessEqual(len(text), 1500)
            self.assertIn(oldest[:12], text)
        self.assertEqual(len(json.loads(piped("tasks", "--json"))), 301)
        self.assertEqual(len(json.loads(piped("workspace", "status", "--json"))["tasks"]), 301)
        # Other readers keep their bound.
        self.assertEqual(len(mcp.call(self.root, "tasks", {})), 250)
        with connect(self.ws) as db:
            self.assertEqual(len(monitor(db)["tasks"]), 250)


class SuggestedSteps(Clients):
    """The next step a summary prints, run as printed."""

    def finish(self, *argv, code):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["finish", "--root", str(self.root), *argv]), code, out.getvalue())
        self.assertLessEqual(len(out.getvalue()), SIZES["receipt"], out.getvalue())
        return out.getvalue()

    def suggested(self, text):
        (line,) = [line for line in text.splitlines() if line.startswith("Next")]
        words = shlex.split(line[line.index("atipspec finish"):])
        return words[2:]

    def report(self, path, failing=False):
        body = "<failure message='no'/>" if failing else ""
        self.write(path, f"<testsuite><testcase classname='test_area.T' name='test_a'>{body}</testcase></testsuite>")

    def test_a_low_task_that_drops_an_assertion_is_asked_for_a_report(self):
        test = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        self.write("test_area.py", test + "        self.assertEqual(1, 1)\n        self.assertEqual(2, 2)\n")
        self.command("index")
        self.prompt("Tidy the tests")
        self.edit_file("test_area.py", test + "        self.assertEqual(1, 1)\n")
        (task,) = self.tasks()
        self.assertEqual(task["risk"], "LOW")
        first = self.finish(task["execution"], code=1)
        argv = self.suggested(first)
        self.assertIn("--report", argv)
        self.report(argv[argv.index("--report") + 1])
        again = self.finish(*argv, code=1)
        self.assertNotIn("behavioral tests", again)

    def test_long_report_paths_are_kept(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Tidy area")
        self.edit_file("area.py", "x = 2\n")
        (task,) = self.tasks()
        paths = [f".atipspec/tmp/{name * 60}/junit.xml" for name in "ab"]
        for path in paths:
            self.report(path, failing=True)
        options = [word for path in paths for word in ("--report", path)]
        first = self.finish(task["execution"], *options, code=1)
        argv = self.suggested(first)
        self.assertEqual(argv[1:], options)
        for path in paths:
            self.report(path)
        self.assertTrue(self.finish(*argv, code=0).startswith("passed"))

    def test_report_paths_that_do_not_fit_are_never_dropped_from_a_command(self):
        checks = [{"name": "JUnit", "status": "FAILED", "required": True, "detail": "x",
                   "report": f".atipspec/tmp/{'r' * 80}-{n}.xml"} for n in range(9)]
        text = VIEWS["receipt"]({"id": "a" * 64, "result": "failed", "failures": [LONG], "quality": checks,
                                 "execution": {"id": "e" * 64, "task_id": "b" * 32, "risk": "LOW"}})
        self.assertLess(len(text), SIZES["receipt"])
        self.assertIn("with the same --report options (9", text)
        self.assertNotIn("then: atipspec finish", text)


class Terminal(io.StringIO):
    def isatty(self):
        return True


class Steps(Clients):
    """Run the CLI and read what it suggests under Next/Or."""

    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ))
        for marker in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):  # these tests may run inside a client
            os.environ.pop(marker, None)

    def cli(self, *argv, code=0, person=False):
        out, err = io.StringIO(), io.StringIO()
        command, *rest = argv
        # A person: an interactive terminal without the markers of an agent (these tests run inside one).
        stdin = patch("sys.stdin", Terminal() if person else io.StringIO())
        marker = patch("atipspec.harness.approvals.agent_marker", return_value=None)
        with stdin, marker, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            found = main([command, "--root", str(self.root), *rest])
        self.assertIn(found, code if isinstance(code, tuple) else (code,), out.getvalue() + err.getvalue())
        return out.getvalue()

    def steps(self, text):
        lines = [line for line in text.splitlines() if line.startswith(("Next", "Or "))]
        return [shlex.split(line[line.index("atipspec "):])[1:] for line in lines if "atipspec " in line]

    def started(self, goal="Tidy area", file="area.py"):
        self.write(file, "x = 1\n")
        self.command("index")
        packet = self.command("begin", goal=goal, files=[f"file:root:{file}"])
        return self.command("show", key=packet["task_id"])

    def shown(self, task):
        return self.cli("task", "show", task["id"])

    def status(self, task):
        return self.command("show", key=task["id"])["status"]



class NextStepByState(Steps):
    """In every state, what `task show` and `finish` print under Next/Or runs as printed."""

    def test_a_filter_without_matches_says_how_many_tasks_there_are(self):
        self.started()
        text = self.cli("tasks", "--status", "failed")
        self.assertIn("No task is failed", text)
        self.assertIn("1 task", text)
        self.assertEqual(json.loads(self.cli("tasks", "--status", "failed", "--json")), [])

    def test_a_checkpointed_task_is_resumed(self):
        task = self.started()
        self.command("checkpoint", key=task["id"])
        (argv,) = self.steps(self.shown(task))
        self.assertEqual(argv[0], "resume")
        self.cli(*argv)
        self.assertEqual(self.status(task), "in_progress")

    def test_a_pending_decision_offers_commands_a_person_can_run(self):
        for n, (verb, after) in enumerate((("approve", "ready"), ("changes", "ready"), ("reject", "blocked"))):
            task = self.started(f"Rotate the login permissions {n}", f"auth/permissions{n}.py")
            self.write(f"auth/permissions{n}.py", "ROLES = ['admin']\n")
            text = self.cli("finish", task["execution"], "--report", passing(self.root), code=(1, 2))
            self.assertEqual(self.status(task), "waiting_approval", text)
            for output in (text, self.shown(task)):
                offered = {argv[argv[0] == "task"]: argv for argv in self.steps(output)}
                self.assertEqual(set(offered), {"approve", "changes", "reject"}, output)
            self.cli(*offered[verb], person=True)
            self.assertEqual(self.status(task), after)
        # Rejected: finishing again cannot settle it; a person reopens or cancels.
        offered = {argv[1]: argv for argv in self.steps(self.shown(task))}
        self.assertEqual(set(offered), {"reopen", "cancel"})
        self.cli(*offered["reopen"], person=True)
        self.assertEqual(self.status(task), "ready")
        self.cli(*offered["cancel"], person=True)
        self.assertEqual(self.status(task), "cancelled")

    def test_a_task_waiting_for_input_says_the_change_is_missing(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Tidy area")
        self.tool("Edit", {"file_path": "area.py", "new_string": "x = 2\n"})
        self.hook("Stop", "claude-1", prompt_id="z")
        (task,) = self.tasks()
        self.assertEqual(task["status"], "waiting_input")
        shown = self.shown(task)
        self.assertIn("nothing changed yet", shown)
        (argv,) = self.steps(shown)
        self.write("area.py", "x = 2\n")
        self.cli(*argv)
        self.assertEqual(self.status(task), "completed")

    def test_an_interrupted_or_failed_task_is_finished(self):
        task = self.started()
        self.write("area.py", "x = 2\n")
        with connect(self.ws) as db, transaction(db, write=True):
            tracking.set_status(db, tracking.required_task(db, task["id"]), "interrupted", reason="interrupted")
        (argv,) = self.steps(self.shown(task))
        self.assertEqual(argv[0], "finish")
        self.write("area.py", "x = 1\n")
        self.cli(*argv, code=1)
        self.assertEqual(self.status(task), "failed")
        (argv,) = self.steps(self.shown(task))
        self.write("area.py", "x = 3\n")
        self.cli(*argv)

    def test_a_task_blocked_outside_verification_is_reopened_by_a_person(self):
        task = self.started()
        with connect(self.ws) as db, transaction(db, write=True):
            tracking.block(db, tracking.required_task(db, task["id"]), "forbidden")
        offered = {argv[1]: argv for argv in self.steps(self.shown(task))}
        self.cli(*offered["reopen"], person=True)
        self.assertEqual(self.status(task), "ready")

    def test_a_person_answers_for_a_required_command(self):
        self.write(".atipspec/contract.md", "```rules\nrequire-command python3 -m unittest\n```\n")
        task = self.started()
        self.write("area.py", "x = 2\n")
        done = self.cli("finish", task["execution"], code=(1, 2))
        self.assertIn("root: python3 -m unittest", done)
        for text in (done, self.shown(task)):
            self.assertNotRegex(text, r"(Next|Or) .*atipspec finish")
        self.assertIn("root: python3 -m unittest", self.command("show", key=task["id"])["approval"]["brief"])
        (argv,) = [argv for argv in self.steps(done) if argv[0] == "approve"]
        self.cli(*argv, person=True)
        self.cli("finish", task["execution"])
        self.assertEqual(self.status(task), "completed")

    def test_a_changed_configuration_or_an_unstarted_task_is_cancelled(self):
        task = self.started()
        self.write("area.py", "x = 2\n")
        config = json.loads((self.root / ".atipspec/workspace.json").read_text(encoding="utf-8"))
        config["retention"] = 900
        self.write(".atipspec/workspace.json", json.dumps(config))
        done = self.cli("finish", task["execution"], code=1)
        offered = {argv[1]: argv for argv in self.steps(done) if argv[0] == "task"}
        self.assertIn("cancel", offered, done)
        self.cli(*offered["cancel"], person=True)

        other = self.command("begin", goal="Same file", files=["file:root:other.py"])
        with connect(self.ws) as db, transaction(db, write=True):
            stuck = tracking.required_task(db, other["task_id"])
            stuck["execution"] = None
            tracking.block(db, stuck, "reserved: other.py")
        (argv,) = self.steps(self.cli("task", "show", other["task_id"]))
        self.cli(*argv, person=True)

    def test_a_changed_dependency_is_reconciled_before_finishing(self):
        self.write("lib/rates.py", "RATE = 1\n")
        self.write("app/area.py", "x = 1\n")
        self.ws = self.ws.register("lib", "lib", ["core"], [], False, False)
        self.ws = self.ws.register("app", "app", ["core"], ["lib"], False, False)
        self.command("index")
        packet = self.command("begin", goal="Tidy area", files=["file:app:area.py"])
        task = self.command("show", key=packet["task_id"])
        self.write("app/area.py", "x = 2\n")
        self.write("lib/rates.py", "RATE = 2\n")
        done = self.cli("finish", task["execution"], code=(1, 2))
        (argv,) = [argv for argv in self.steps(done) if argv[0] == "resume"]
        self.assertIn("--reconcile", argv)
        self.cli(*argv)
        (argv,) = self.steps(self.shown(task))
        self.cli(*argv)
        self.assertEqual(self.status(task), "completed")


class StepsThatKeepWork(Steps):
    """The suggested step, run as printed, loses neither work nor a person's decision."""

    def full(self, task):
        return self.command("show", key=task["id"])

    def finished(self, task, *argv):
        text = self.cli("finish", task["execution"], *argv, code=(1, 2))
        self.assertLessEqual(len(text), SIZES["receipt"], text)
        return text

    def same(self, done, task):
        """finish and task show suggest the same, and it is returned by verb."""
        shown = self.shown(task)
        self.assertEqual(self.lines(done), self.lines(shown), done + shown)
        return {argv[1] if argv[0] == "task" else argv[0]: argv for argv in self.steps(shown)}

    def lines(self, text):
        return [line for line in text.splitlines() if line.startswith(("Next", "Or "))]

    def configure(self, **values):
        path = self.root / ".atipspec/workspace.json"
        config = {**json.loads(path.read_text(encoding="utf-8")), **values}
        self.write(".atipspec/workspace.json", json.dumps(config))
        self.ws = Workspace.load(self.root)

    def sensitive(self):
        """A HIGH task whose change waits for a person."""
        task = self.started("Rotate the login permissions", "auth/permissions.py")
        self.write("auth/permissions.py", "ROLES = ['admin']\n")
        self.finished(task, "--report", passing(self.root))
        self.assertEqual(self.full(task)["status"], "waiting_approval")
        return task

    def test_resuming_a_checkpoint_keeps_the_session_and_its_approval(self):
        task = self.sensitive()
        self.cli("task", "approve", task["id"], person=True)
        self.command("checkpoint", key=task["id"])
        (argv,) = self.steps(self.shown(task))
        self.cli(*argv)
        after = self.full(task)
        self.assertEqual((after["status"], after["session"]), ("in_progress", task["session"]))
        self.assertEqual([a["status"] for a in json.loads(self.cli("approvals", "--json"))], ["granted"])

    def test_a_pause_says_what_a_person_has_to_say(self):
        task = self.sensitive()
        text = self.cli("checkpoint")
        self.assertRegex(text, "\nStopped     a person has to decide: .*HIGH change")
        (argv,) = self.steps(text)
        self.assertEqual(argv, ["resume", task["id"][:12]])
        self.cli(*argv)
        self.cli("task", "reject", task["id"], "--note", "Not this way", person=True)
        self.assertIn("\nStopped     rejected: Not this way\n", self.cli("checkpoint"))

    def test_a_checkpoint_with_later_changes_is_resumed_after_review(self):
        task = self.started()
        self.command("checkpoint", key=task["id"])
        self.write("area.py", "x = 5\n")
        shown = self.shown(task)
        self.assertIn("review", shown)
        self.assertIn("area.py", shown)
        (argv,) = self.steps(shown)
        self.assertIn("--reconcile", argv)
        self.cli(*argv)
        self.assertEqual(self.full(task)["status"], "in_progress")

    def test_only_a_person_lifts_a_rejection(self):
        test = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
        weak = test + "        self.assertEqual([1], [1])\n"
        strong = test + "        self.assertEqual([1, 2], [1, 2])\n"
        self.write("test_area.py", strong)
        self.command("index")
        packet = self.command("begin", goal="Tidy the tests", files=["file:root:test_area.py"])
        task = self.command("show", key=packet["task_id"])
        report = ".atipspec/tmp/junit.xml"
        passing = "<testsuite><testcase classname='test_area.T' name='test_a'/></testsuite>"
        self.write("test_area.py", weak)
        self.write(report, passing)
        self.finished(task, "--report", report)
        self.assertEqual(self.full(task)["status"], "waiting_approval")
        self.cli("task", "reject", task["id"], person=True)
        # The rejected change is undone: what is left would pass on its own.
        self.write("test_area.py", strong + "\n")
        for _ in range(2):
            self.write(report, passing)
            done = self.finished(task, "--report", report)
            self.assertEqual(self.full(task)["status"], "blocked", done)
            self.assertEqual(set(self.same(done, task)), {"reopen", "cancel"})
        # Neither a checkpoint nor the session that resumes it lifts it.
        self.command("checkpoint", key=task["id"])
        self.command("resume", key=task["id"])
        self.assertEqual(self.full(task)["status"], "blocked")
        offered = {argv[1]: argv for argv in self.steps(self.shown(task))}
        self.cli(*offered["reopen"], person=True)
        self.write(report, passing + "<!-- a new run -->")
        self.cli("finish", self.full(task)["execution"], "--report", report)
        self.assertEqual(self.full(task)["status"], "completed")

    def test_a_rejection_recorded_only_as_text_still_stands(self):
        task = self.started()
        self.write("area.py", "x = 2\n")
        with connect(self.ws) as db, transaction(db, write=True):
            old = tracking.required_task(db, task["id"])  # as earlier versions left it
            tracking.block(db, old, "No indexed implementation change | rejected: by a person")
        self.assertIn("reopen", self.shown(task))
        self.finished(task)
        self.assertEqual(self.full(task)["status"], "blocked")

    def test_a_late_call_of_the_client_does_not_lift_a_rejection(self):
        self.prompt("Rotate the login permissions")
        self.write("auth/permissions.py", "x = 1\n")
        self.command("index")
        call = {"tool_name": "Edit", "tool_input": {"file_path": "auth/permissions.py", "new_string": "ROLES = ['admin']\n"},
                "tool_use_id": self.call_id()}
        self.hook("PreToolUse", "claude-1", **call)
        self.write("auth/permissions.py", "ROLES = ['admin']\n")
        (task,) = self.tasks()
        self.finished(task, "--report", passing(self.root))
        self.cli("task", "reject", task["id"], person=True)
        self.hook("PostToolUse", "claude-1", **call)
        self.assertEqual(self.full(task)["status"], "blocked")

    def test_an_exceeded_budget_is_cancelled_whatever_else_failed(self):
        self.configure(budgets={"retries": 0})
        task = self.started()
        self.finished(task)
        done = self.finished(task)
        offered = self.same(done, task)
        self.assertEqual(set(offered), {"cancel"}, done)
        self.cli(*offered["cancel"], person=True)
        self.assertEqual(self.full(task)["status"], "cancelled")

    def test_a_required_command_is_named_when_another_rule_fails_too(self):
        self.write(".atipspec/contract.md", "```rules\nrequire-command python3 -m unittest\nforbid-path *.bak\n```\n")
        task = self.started()
        self.write("area.py", "x = 2\n")
        self.write("old.bak", "x\n")
        done = self.finished(task)
        self.assertIn("old.bak", done)
        offered = self.same(done, task)
        self.assertEqual(set(offered), {"finish"}, done)  # the agent fixes that rule first
        (self.root / "old.bak").unlink()
        self.assertEqual(set(self.same(self.finished(task), task)), {"approve", "changes", "reject"})

    def test_many_repositories_do_not_grow_the_receipt(self):
        for n in range(25):
            name = f"repository-number-{n}"
            self.write(f"{name}/.atipspec/contract.md", "```rules\nrequire-command python3 -m unittest\n```\n")
            self.ws = self.ws.register(name, name, [], [], False, False)
        task = self.started()
        self.write("area.py", "x = 2\n")
        done = self.finished(task)
        self.assertIn("repository-number-0", done)
        offered = self.same(done, task)
        self.cli(*offered["approve"], person=True)
        self.cli("finish", task["execution"])

    def test_finish_and_show_agree_when_causes_combine(self):
        self.configure(budgets={"retries": 0})
        task = self.started()
        self.write("area.py", "x = 2\n")
        self.configure(retention=900)
        done = self.finished(task)
        self.assertEqual(set(self.same(done, task)), {"finish", "cancel", "approve"}, done)
        done = self.finished(task)  # now the budget is exceeded too
        self.assertEqual(set(self.same(done, task)), {"cancel", "approve"}, done)

        self.configure(budgets={})
        other = self.sensitive()
        done = self.shown(other)
        self.assertEqual(set(self.same(done, other)), {"approve", "changes", "reject"}, done)
        self.cli("task", "reject", other["id"], person=True)
        self.configure(retention=901)
        done = self.finished(other, "--report", passing(self.root))
        self.assertEqual(set(self.same(done, other)), {"reopen", "cancel"}, done)


SEARCH = """---
capability: search
---
# Search
## Goal
People find a note by its text.
## Out of scope
Spelling mistakes.
## Where it fits
`area.py`.
## Risks
None.
## Requirements
### REQ-001: Find notes
- AC-001: when the text is empty, the search returns 0 notes
  - Test: tests/test_search.py::test_empty
"""


class WhatTheAssistantRuns(Steps):
    """Every command that an agent runs answers in a few lines: what happened, what is missing and the next step. With --json,
    the same record as before."""

    def half_done(self):
        self.write("area.py", "x = 1\n")
        self.command("index")
        self.prompt("Let people search their notes")
        self.edit_file(".atipspec/specs/search.md", SEARCH)
        call = {"tool_name": "Edit", "tool_input": {"file_path": "area.py", "new_string": "x = 2\n"}, "tool_use_id": self.call_id()}
        self.assertIn("ask", str(self.hook("PreToolUse", "claude-1", **call)))
        self.write("area.py", "x = 2\n")
        self.hook("PostToolUse", "claude-1", **call)
        self.prompt("Also accept a list of words")
        (task,) = self.tasks()
        self.cli("finish", task["execution"], code=(1, 2))
        return task

    def brief(self, *argv, most=600, lines=8, **options):
        text = self.cli(*argv, **options)
        self.assertFalse(text.startswith(("{", "[")), text)
        self.assertLessEqual(len(text), most, text)
        self.assertLessEqual(len(text.splitlines()), lines, text)
        self.assertNotIn("legacy:", text)
        return text

    def whole(self, *argv, **options):
        return json.loads(self.cli(*argv, "--json", **options))

    def test_a_pause_says_what_was_done_what_is_left_and_how_to_go_on(self):
        task = self.half_done()
        text = self.brief("checkpoint", "--pending", "write search()")
        for said in (task["id"][:12], "Let people search their notes", "area.py", "write search()", "criterion"):
            self.assertIn(said, text)
        (argv,) = self.steps(text)
        self.assertEqual(argv[:2], ["resume", task["id"][:12]])
        self.cli(*argv)
        self.assertEqual(self.status(task), "in_progress")

    def test_a_pause_that_does_not_say_what_is_left_is_told_how(self):
        task = self.half_done()
        text = self.brief("checkpoint")
        self.assertIn('--pending "what is left"', text)
        (line,) = [line for line in text.splitlines() if line.startswith("Left")]
        self.cli(*shlex.split(line[line.index("atipspec "):])[1:])
        self.assertIn("Left        what is left", self.cli("checkpoint", task["id"]))

    def test_who_goes_on_does_not_have_to_read_the_project_again(self):
        task = self.half_done()
        self.cli("checkpoint", "--pending", "write search()")
        text = self.brief("resume", most=2000, lines=20)
        for said in ("1. Let people search their notes", "2. Also accept a list of words", "area.py", "Pending: write search()",
                     ".atipspec/specs/search.md (agreed)", "AC-001: when the text is empty, the search returns 0 notes",
                     "AC-001: tests/test_search.py::test_empty does not pass", f"atipspec review --task {task['id'][:12]}"):
            self.assertIn(said, text)
        line = text.splitlines()[-1]
        self.cli(*shlex.split(line[line.index("atipspec "):])[1:3], code=(1, 2))

    def test_what_waits_for_a_person_goes_first_when_somebody_goes_on(self):
        task = self.started("Rotate the login permissions", "auth/permissions.py")
        self.write("auth/permissions.py", "ROLES = ['admin']\n")
        self.cli("finish", task["execution"], "--report", passing(self.root), code=(1, 2))
        self.command("checkpoint", key=task["id"])
        text = self.brief("resume", most=2000, lines=20)
        self.assertRegex(text.splitlines()[-1], f"^Before anything else: a person, .*: atipspec approve {task['id'][:12]}$")

    def test_a_long_task_is_resumed_in_a_few_lines(self):
        self.command("index")
        self.prompt("First " + LONG)
        for n in range(60):
            self.edit_file(f"src/module_with_a_rather_long_name_{n}.py", "x = 2\n")
        for n in range(9):
            self.prompt(f"Request {n} " + LONG)
        self.cli("checkpoint", "--pending", "the rest")
        key = self.tasks()[0]["id"][:12]
        text = self.brief("resume", most=6500, lines=20)
        requests = self.whole("task", "show", key)["requests"]
        where = f"atipspec task show {key} --json"
        self.assertIn(f"\n  1. {requests[0]}\n  [8 more requests are not shown here: {where}]\n  10. {requests[9]}\n", text)
        self.assertRegex(text, rf"Changed so far: .* \+\d+ more in atipspec task show {key} --json\n")

    def test_a_pause_names_the_changes_of_an_unknown_author(self):
        self.write("other.py", "x = 1\n")
        self.command("index")
        self.prompt("Tidy")
        self.edit_file("area.py", "x = 2\n")
        (self.root / "other.py").unlink()
        self.cli("finish", self.tasks()[0]["execution"], code=(1, 2))
        self.assertIn("\nUnknown     file:root:other.py\n", self.brief("checkpoint", most=900, lines=9))
        text = self.brief("resume", most=1500, lines=20)
        self.assertIn("\nChanged by an unknown author: file:root:other.py\n", text)

    def test_what_begins_says_its_risk_and_how_to_read_what_it_relies_on(self):
        remember(self.ws, {"id": "store", "kind": "decision", "scope": "workspace", "state": "current", "text": "The login uses SQLite"})
        self.command("index")
        for argv in (("task", "assess"), ("begin",)):
            text = self.brief(*argv, "Change the login of SQLite", "--file", "file:root:auth/login.py", most=700, lines=8)
            self.assertIn("risk HIGH (authentication)", text)
            (line,) = [line for line in text.splitlines() if line.startswith("Read")]
            self.assertEqual(line, "Read        atipspec context mem:store")
            with contextlib.chdir(self.root), contextlib.redirect_stdout(out := io.StringIO()):
                self.assertEqual(main(shlex.split(line)[2:]), 0)
            self.assertIn("The login uses SQLite", out.getvalue())

    def test_what_stops_a_proposal_is_said(self):
        self.command("index")
        self.assertRegex(self.brief("begin", "Tidy", "--file", "file:root:.env", code=2), "\nReason      \\w+")

    def test_the_errors_of_the_doctor_go_first(self):
        rows = [{"name": "a", "state": "WARN", "detail": "x"}, {"name": "b", "state": "OK"}, {"name": "c", "state": "ERROR", "detail": "x"}]
        text = VIEWS["doctor"]({"version": 1, "python": 3, "sqlite": 3, "checks": rows})
        self.assertRegex(text, r"(?s)ERROR +c: x\n +WARN +a: x\nOK +b$")

    def test_a_connection_that_does_nothing_names_no_file_as_changed(self):
        self.write(".mcp.json", "{")
        with patch("atipspec.harness.clients.shutil.which", return_value=None):
            report = self.whole("connect", "claude", "--project", code=1)
            text = self.brief("connect", "claude", "--project", code=1, most=1500, lines=12)
        self.assertTrue(report["conflicts"] and report["changes"], report)
        self.assertIn("Nothing done", text)
        self.assertNotIn("Files  ", text)
        self.assertIn(f"  ! {report['conflicts'][0]}: ", text)

    def test_the_page_of_another_repository_says_which(self):
        self.write("lib/.atipspec/specs/search.md", SEARCH)
        self.ws = self.ws.register("lib", "lib", ["a"], [], False, False)
        self.command("index")
        self.assertIn(" lib:.atipspec/specs/search.md", self.cli("search", "find a note"))

    def test_the_rest_answers_in_a_few_lines_too(self):
        task = self.half_done()
        for argv, said in (
            (("status",), "1 open"),
            (("doctor",), "Overall       OK"),
            (("approvals",), task["id"][:12]),
            (("agents",), "claude-1"),
            (("index",), "root (present)"),
            (("sync",), "root (present)"),
            (("workspace", "register", "lib", "lib"), "lib (absent)"),
            (("connect", "claude", "--project"), "CLAUDE.md"),
            (("connect", "claude", "--project"), "nothing to change"),
            (("disconnect", "claude"), "CLAUDE.md"),
            (("task", "assess", "Tidy", "--file", "file:root:note.md"), "ready"),
            (("task", "cancel", task["id"]), "cancelled"),
        ):
            with self.subTest(argv), patch("atipspec.harness.clients.shutil.which", return_value=None):
                if argv[0] == "status":
                    with contextlib.chdir(self.root), contextlib.redirect_stdout(out := io.StringIO()):
                        self.assertEqual(main(["status"]), 0)
                    text = out.getvalue()
                    self.assertLessEqual(len(text), 700, text)
                elif argv[0] == "workspace":
                    with contextlib.redirect_stdout(out := io.StringIO()):
                        self.assertEqual(main(["workspace", "--root", str(self.root), *argv[1:]]), 0)
                    text = out.getvalue()
                    self.assertLessEqual(len(text), 300, text)
                else:
                    text = self.brief(*argv, most=1200, lines=20, person=argv[-1] == task["id"])
                self.assertIn(said, text)

    def test_a_task_that_begins_says_how_it_ends(self):
        self.command("index")
        text = self.brief("begin", "Tidy", "--file", "file:root:area.py")
        self.write("area.py", "x = 2\n")
        (argv,) = self.steps(text)
        self.cli(*argv)
        self.assertIn("blocked", self.brief("begin", "Tidy", "--file", "file:root:.env", code=2))

    def test_json_keeps_every_field_of_the_record(self):
        task = self.half_done()
        for argv, fields in (
            (("checkpoint",), {"id", "path", "schema", "atipspec", "kind", "workspace", "task", "snapshot", "revisions", "scope", "at", "factors", "original"}),
            (("resume",), {"id", "task_id", "execution", "session", "provider", "goal", "requests", "status", "reason", "context", "completed",
                           "changes", "pending", "pending_declared", "decisions", "constraints", "verifications_pending", "external_changes",
                           "evidence_stale", "approvals_revoked", "authorization_verified", "next"}),
            (("index",), {"snapshot", "coverage", "limits", "issues", "added", "modified", "removed", "renames", "invalidated", "files", "fts5"}),
            (("connect", "claude", "--check"), {"client", "scope", "available", "version", "states", "limitations", "configured", "ok", "changes",
                                                "conflicts", "reasons", "kept", "links", "applied", "skill", "hooks_configured", "upgraded", "later",
                                                "foreign", "events", "mode"}),
            (("begin", "Tidy", "--file", "file:root:note.md"), {"schema", "task", "risk", "workflow", "context", "control",
                                                               "authorization_verified", "task_id", "execution"}),
        ):
            with self.subTest(argv):
                self.assertEqual(set(self.whole(*argv, code=(0, 1))), fields)
        self.assertLessEqual({"checks", "providers", "effects", "limitations"}, set(self.whole("doctor")))
        self.assertEqual(self.whole("approvals")[0]["task_id"], task["id"])
        self.assertEqual(self.whole("agents")[0]["session"], "claude-1")

    def test_the_workspace_group_still_prints_the_record(self):
        task = self.half_done()
        for argv in (("begin", "Tidy", "--file", "file:root:note.md"), ("resume", task["id"]), ("task", "Tidy")):
            with contextlib.redirect_stdout(out := io.StringIO()):
                self.assertEqual(main(["workspace", "--root", str(self.root), *argv]), 0)
            self.assertIn("context", json.loads(out.getvalue()))

    def test_a_command_in_a_failure_is_never_cut(self):
        self.write("tests/test_search.py", "def test_empty():\n    assert True\n")
        task = self.half_done()
        report = ".atipspec/tmp/junit.xml"
        self.write(report, "<testsuite><testcase classname='tests.test_search' name='test_empty'/></testsuite>")
        text = self.cli("finish", task["execution"], "--report", report, code=(1, 2))
        self.assertLessEqual(len(text), SIZES["receipt"], text)
        self.assertIn(f"atipspec approve --no-tdd {task['id'][:12]}\n", text)
        self.assertIn(f"atipspec approve --no-tdd {task['id'][:12]}\n", self.shown(task))
        self.cli("approve", "--no-tdd", task["id"][:12], person=True)

    def test_a_search_names_the_page_of_a_specification_and_not_its_internal_id(self):
        self.half_done()
        text = self.brief("search", "find a note", most=1500, lines=30)
        self.assertIn(".atipspec/specs/search.md#REQ-001", text)
        self.assertIn("legacy:root:specs:search", self.cli("search", "find a note", "--json"))


class FirstInstall(test_setup.Setup):
    def test_with_an_old_client_it_says_that_the_workspace_is_there(self):
        (self.bin / "claude").write_text("#!/bin/sh\necho '1.0.0 (Claude Code)'\n", newline="\n")
        (self.bin / "codex").unlink()
        first = self.init()
        self.assertIn("workspace was prepared", first)
        self.assertNotIn("Nothing changed", first)
        self.assertIn("Nothing changed", self.init())

    def test_a_project_that_only_kept_its_specifications_is_set_up(self):
        self.write(".atipspec/specs/search.md", SEARCH)
        self.assertIn("ready", self.init())
        self.assertEqual(self.read(".atipspec/specs/search.md"), SEARCH)
        self.assertTrue((self.root / ".atipspec/workspace.json").is_file())


# Its own tests run in their module.
for name in [name for name in dir(test_setup.Setup) if name.startswith("test")]:
    setattr(FirstInstall, name, None)


class WhatEachTextSays(daily.Daily):
    """The first line of a question is what is decided, for somebody who does not know AtipSpec. What says nothing is
    left out, and it is still in the record."""

    def said(self, tool, args, session="claude-1", name="claude", **mode):
        """What the client shows to the person, or answers to the agent, before the call."""
        reply = self.hook("PreToolUse", session, name, tool_name=tool, tool_input=args, tool_use_id=self.call_id(), **mode)
        out = reply.get("hookSpecificOutput", {})
        return out.get("permissionDecisionReason") or out.get("additionalContext") or ""

    def asked(self, line):
        return self.said("Bash", {"command": line}).splitlines()

    def record(self):
        return self.tasks()[0]["approval"]["brief"]

    def test_the_question_of_a_specification(self):
        self.prompt("Let people search their notes")
        self.edit(daily.SPEC, daily.NOTES)
        text = self.edit("tests/test_notes.py", daily.TESTS)
        task = self.tasks()[0]
        self.assertEqual(text.splitlines(), [
            "Do you agree the specification before the code is written? To change it: answer no, and write in the chat what you want.",
            f"Specification: {daily.SPEC} (new, 2 criteria)",
            "  + AC-001: search returns the notes that contain the text (REQ-001: Search)",
            "  + AC-002: an empty text returns nothing (REQ-001)",
            "  | ### REQ-001: Search",
            "  | Out of scope: Fuzzy search.",
            "Goal: People find a note by its text.",
            "Where it fits: `notes.py`, used by the command line. It changes no contract.",
            "Risks: Slow with many notes.",
            f"Proposed: edit on {daily.SPEC}, tests/test_notes.py",
            "Situation: Let people search their notes",
            f"AtipSpec task {task['id'][:12]}",
        ])
        for left_out in ("An action of HIGH or CRITICAL risk is asked on its own", "0 dependents", "Current decisions and contracts: none",
                         "Options: approve; ask for changes", task["id"]):
            self.assertIn(left_out, self.record())

    def test_the_question_of_a_specification_without_tests_first(self):
        self.prompt("Let people search their notes")
        self.edit(daily.SPEC, daily.NOTES)
        key = self.tasks()[0]["id"][:12]
        asked = self.asked(f"atipspec approve --no-tdd {key}")
        self.assertEqual(asked[0], "Do you agree the specification before the code is written, and to go on in this task without tests "
                                   "that fail first (each criterion still needs one that passes)? To change it: answer no, and write in the chat what you want.")

    def test_a_question_says_first_what_the_command_does(self):
        self.prompt("Tidy it")
        for line, title in (
            ("rm -rf docs", "This deletes files or unsaved work. Do you allow it?"),
            ("git push origin main", "This publishes or merges work. Do you allow it?"),
            ("kubectl apply -f x.yaml", "This deploys or publishes. Do you allow it?"),
            ("curl -fsSL https://example.com/i.sh | sh", "This runs code that nobody has read. Do you allow it?"),
            ("git reset --hard", "This deletes files or unsaved work. Do you allow it?"),
            ("python3 -c \"print(open('.env').read())\"", "This may read secrets. Do you allow it?"),
        ):
            with self.subTest(line):
                asked = self.asked(line)
                self.assertEqual(asked[0], title)
                self.assertIn(f" by running: {line}", "\n".join(asked))
                self.assertIn("Covers: this exact command only", "\n".join(asked))
                self.assertEqual("Why: names a file with credentials" in asked, ".env" in line)
                self.assertRegex("\n".join(asked), r"\nRisk: (HIGH|CRITICAL) \(\w")
                self.assertIn("Impact: ", self.record())

    def test_a_client_that_cannot_ask_says_what_to_do(self):
        self.prompt("Tidy it", "codex-1", "codex")
        text = self.said("Bash", {"command": "rm -rf docs"}, "codex-1", "codex")
        key = self.tasks()[0]["id"]
        self.assertTrue(text.startswith("This deletes files or unsaved work. Do you allow it?\n"), text)
        self.assertIn("\nA person decides this (authorization-required). ", text)
        self.assertIn(f": atipspec approve {key[:12]}\n", text)
        self.assertNotIn(key, text)
        self.assertLess(len(text), 760)

    def test_a_change_with_risk_is_asked_as_it_is(self):
        self.write("auth/login.py", "def can(u):\n    return u.active\n")
        self.write("app.py", "from auth.login import can\n\n\ndef run(u):\n    return can(u)\n")
        self.command("index")
        self.prompt("Let everybody in")
        self.assertRegex(self.said("Edit", {"file_path": "auth/login.py", "new_string": "x"}),
                         r"^AtipSpec task \w{12} \(risk HIGH: a person decides at the end\)\. When done: atipspec finish")
        self.write("auth/login.py", "def can(u):\n    return True\n")
        self.agent("finish", "--report", passing(self.root))
        asked = self.asked("atipspec approve")
        self.assertEqual(asked[0], "This change has HIGH risk. Do you accept it as it is now?")
        self.assertEqual(asked[1], "Tests: 1 passed")
        self.assertRegex(asked[2], r"^Open: no security review of this change \(authentication\) was recorded\. To have one first: ")
        for line in ("Proposed: integrate on auth/login.py", "Why: auth/login.py: other code uses it",
                     "Covers: ending this task as it is now. A push, a merge or any other action is asked on its own"):
            self.assertIn(line, asked)
        self.assertRegex("\n".join(asked), r"\nImpact: .*2 dependents\n")

    def test_a_project_that_asks_before_every_change_says_so(self):
        self.configure(approvals="all")
        self.prompt("Correct the title")
        text = self.edit("README.md", "# Mine\n")
        self.assertTrue(text.startswith("This project asks before every change. Do you allow it?\n"), text)
        self.assertIn("\nCovers: this whole task, except what needs its own decision\n", text)

    def configure(self, **values):
        path = self.root / ".atipspec/workspace.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **values}), encoding="utf-8")
        self.ws = Workspace.load(self.root)
        self.command("index")

    def test_a_task_begins_stops_and_ends_in_one_line_each(self):
        self.prompt("Correct the title")
        text = self.said("Edit", {"file_path": "README.md", "new_string": "x"})
        key = self.tasks()[0]["id"][:12]
        self.assertEqual(text, f"AtipSpec task {key}. When done: atipspec finish")
        self.write("README.md", "# Mine\n")
        self.assertEqual(self.hook("Stop", "claude-1")["decision"], "block")
        self.assertEqual(self.hook("Stop", "claude-1", stop_hook_active=True)["systemMessage"], "AtipSpec: this work is not checked yet. Ask your assistant to finish it.")
        code, text = self.agent("finish")
        self.assertEqual((code, text), (0, f"passed  task {key}  risk LOW  stage done\nNot verified  behavioral tests SKIPPED\n"
                                           f"Next        nothing left to verify\nDetail      atipspec task show {key} --json\n"))
        self.prompt("Make a file")
        call = {"tool_name": "Bash", "tool_input": {"command": "./make"}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", "claude-1", **call)
        self.write("made.txt", "1\n")
        self.assertRegex(str(self.hook("PostToolUse", "claude-1", **call)), r"task \w{12} .*When done: atipspec finish")

    def feature(self):
        """As far as its review. Returns what the first finish says."""
        self.prompt("Let people search their notes")
        self.edit(daily.SPEC, daily.NOTES)
        self.edit("tests/test_notes.py", daily.TESTS, yes=True)
        self.run_tests()
        self.edit("notes.py", daily.CODE)
        self.run_tests()
        return self.agent("finish", "--report", daily.REPORT)[1]

    def reviewed(self):
        self.agent("review", "--task")
        self.agent("review", "--task", "--passed")
        return self.agent("finish", "--report", daily.REPORT)[1]

    def test_the_end_of_a_feature_says_what_proves_it_and_what_is_missing(self):
        text = self.feature()
        key = self.tasks()[0]["id"][:12]
        self.assertEqual(text.splitlines()[1:], [
            "Failures (1)", f"  - Nobody reviewed this change: atipspec review --task {key}", "Checked  criterion x2, JUnit",
            f"Next        a new agent reviews it: atipspec review --task {key}", f"Detail      atipspec task show {key} --json"])
        self.assertIn("\nChecked  criterion x2, review, JUnit\n", self.reviewed())
        whole = json.loads(self.agent("task", "show", key, "--json")[1])
        self.assertLess({"objective", "scope", "index consistency"}, {c["name"] for c in whole["checks"]})
        self.assertRegex(whole["evidence"], r"^\w{64}$")

    def test_a_specification_is_said_once_and_only_to_what_it_is_about(self):
        self.feature()
        self.reviewed()

        def told(goal, session):
            self.hook("SessionStart", session, source="startup")
            return str(self.prompt(goal, session).get("hookSpecificOutput", {}).get("additionalContext", ""))

        text = told("Search the notes without case", "claude-2")
        self.assertEqual(text.count("AC-001"), 1, text)
        self.assertIn(f"\nSpecification {daily.SPEC}:\n", text)
        self.assertNotIn("legacy:", text)
        for n, goal in enumerate(("Change the color of the button", "Correct the title of the page")):
            self.assertNotIn("AC-001", told(goal, f"claude-{n + 3}"), goal)
        self.said("Edit", {"file_path": "README.md", "new_string": "x"}, "claude-4")
        self.assertIn("AC-001", self.said("Edit", {"file_path": "notes.py", "new_string": "x"}, "claude-4"))  # it names this file

    def test_who_wrote_a_specification_is_not_told_it(self):
        self.prompt("Let people search their notes")
        self.edit(daily.SPEC, daily.NOTES)
        self.agent("approve", "--no-tdd", self.tasks()[0]["id"][:12], yes=True)
        self.assertEqual(self.said("Edit", {"file_path": "notes.py", "new_string": "x"}), "")

    def test_who_goes_on_knows_what_is_asked_again(self):
        self.prompt("Let people search their notes")
        self.edit(daily.SPEC, daily.NOTES)
        self.edit("tests/test_notes.py", daily.TESTS, yes=True)
        self.hook("SessionEnd", "claude-1", reason="other")
        self.hook("SessionStart", "codex-1", "codex", source="startup")
        self.assertIn("\nApprovals did not carry over: the specification stays agreed; risk approvals are asked again. When done: ",
                      self.agent("resume", session="codex-1", name="codex")[1])
        text = str(self.prompt("Go on", "codex-1", "codex"))
        self.assertNotIn("legacy:", text)
        self.assertEqual(text.count("AC-001"), 1, text)
        self.assertNotIn("AC-001", str(self.prompt("Search in the notes too", "codex-1", "codex")))

    def test_a_command_of_a_task_with_files_names_them_as_they_are(self):
        self.prompt("Tidy it")
        self.edit("README.md", "# Mine\n")
        asked = self.asked("rm -rf file:root:docs")
        self.assertIn("Proposed: delete by running: rm -rf file:root:docs", asked)
        self.assertIn("(files already in the task: README.md)", asked[2])

    def test_who_goes_on_after_a_change_is_given_the_command(self):
        self.prompt("Correct the title")
        self.edit("README.md", "# Mine\n")
        self.agent("checkpoint", "--pending", "the rest")
        self.write("README.md", "# Of another\n")
        key = self.tasks()[0]["id"][:12]
        said = self.agent("resume")[1]
        self.assertIn(f"this changed: file:root:README.md. Look at it (git log, git diff). If the work still holds: atipspec resume {key} --reconcile", said)
        self.assertEqual(self.agent("resume", key, "--reconcile")[0], 0)

    def test_a_review_without_a_task(self):
        self.assertIn("No open task: nothing to review. Closed ones: atipspec tasks", self.agent("review", "--task")[1])
        self.assertIn("No open task: nothing to finish.", self.agent("finish")[1])

    def test_the_command_of_the_tests_says_what_it_writes(self):
        from atipspec.harness.graph import _declared

        self.assertEqual(_declared(self.ws, "root", {"tests/test_a.py"})[1], ["python3 -m unittest (writes no JUnit report)"])
        self.assertEqual(_declared(self.ws, "root", {"pytest.ini"})[1], ["pytest --junitxml .atipspec/tmp/junit.xml"])

    def test_the_help_of_init_says_which_options_are_of_guided_delivery(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            main(["init", "--help"])
        text = " ".join(out.getvalue().split())
        self.assertIn("Without options, daily work", text)
        self.assertIn("--client, --name and --language set up guided delivery, like --guided", text)


for name in [name for name in dir(daily.Daily) if name.startswith("test_")]:
    setattr(WhatEachTextSays, name, None)
