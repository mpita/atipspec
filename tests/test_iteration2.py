"""Cross-component tests using synthetic hook envelopes and a local checkout."""

from __future__ import annotations

import contextlib
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from unittest.mock import patch

from atipspec.cli import main
from atipspec.errors import AtipSpecError
from atipspec.harness import dashboard, mcp, tracking
from atipspec.harness.hooks import handle_hook
from atipspec.harness.lifecycle import handle_event
from atipspec.harness.store import connect, emit, events, transaction
from atipspec.harness.workspace import Workspace, discover
from tests.enterprise_workspace import enterprise, permissions
from tests.test_workspace import Fixture

AREA = "file:root:area.py"


class Lab(Fixture):
    def checkout(self, incomplete=False):
        self.root = self.root / "enterprise-workspace"
        self.ws = enterprise(self.root, incomplete=incomplete)

    def test_enterprise_identity_and_contract(self):
        self.checkout()
        self.assertEqual(self.ws.config, Workspace.initialize(self.root).config)
        first = self.command("index")
        self.assertFalse(first["issues"])
        self.assertEqual(len(first["coverage"]), 7)
        self.assertIn(
            "Python", next(r["technologies"] for r in discover(self.root) if r["path"] == "identity-service")
        )
        self.assertEqual(self.command("index")["added"], [])
        frame = self.command("context", goal="permissions", depth=2)
        self.assertIn("Keycloak", frame["text"])
        self.assertIn("read, write.", frame["text"])
        self.assertNotIn("Invoices", frame["text"])
        permissions(self.ws, "read", "write", "invite")
        delta = self.command("index")
        self.assertEqual(delta["modified"], ["file:project-context:.atipspec/memory/user-access.json"])
        self.assertEqual(self.command("index", rebuild=True)["snapshot"], delta["snapshot"])
        self.assertIn("write, invite", self.command("context", goal="permissions")["text"])
        self.entity("competing", "decision", "Use local accounts", claim="identity-provider")
        self.assertIn("conflicting", str(self.command("context", goal="permissions")["conflicts"]))
        self.write("identity-service/contract.json", '{"roles":"email -> bool"}')
        issues = self.command("verify")["failures"]
        for repo in ["frontend", "customer-service"]:
            self.assertIn("incompatible roles for " + repo, str(issues))

    def test_partial_and_absent_dependencies(self):
        self.checkout(True)
        info = self.command("status")["repositories"]
        self.assertEqual(info["billing-service"]["status"], "partial")
        self.assertEqual(info["notification-service"]["status"], "absent")
        self.assertIn("billing-service", info["notification-service"]["dependencies"])
        self.assertEqual(self.command("verify")["result"], "partial")

    def test_delegation_is_offered_only_to_clients_that_can_delegate(self):
        # EP-06: complex work across repositories with partial coverage.
        self.checkout(True)
        files = ["file:frontend:view.ts", "file:customer-service:service.py"]
        strategies = {
            client: self.command("task", goal="Display account across services", files=files,
                                 client=client)["context"]["recommendation"]
            for client in ("claude", "codex")
        }
        self.assertEqual(strategies["claude"], "DELEGATE")
        self.assertEqual(strategies["codex"], "ISOLATE_RESEARCH")

    def test_at24_complex_change_across_services_completes_with_verification(self):
        self.checkout()
        files = ["file:frontend:view.ts", "file:customer-service:service.py"]
        packet = self.command("begin", goal="Display account status across services", files=files)
        self.assertEqual(packet["workflow"]["mode"], "COMPLEX")
        self.assertTrue({"impact", "coordinate-contracts", "verify-integration"} <= set(packet["workflow"]["steps"]))
        self.write("frontend/view.ts", "export const account = 'active'")
        self.write("customer-service/service.py", "def ready():\n    return 'active'\n")
        self.write(".atipspec/tmp/junit.xml", '<testsuite><testcase classname="customer" name="test_ready"/></testsuite>')
        result = self.command("finish", key=packet["execution"], reports=[".atipspec/tmp/junit.xml"])
        self.assertEqual(result["result"], "passed", result["failures"])
        self.assertEqual(sorted(result["execution"]["changed"]), sorted(files))
        self.assertEqual(self.command("show", key=packet["task_id"])["status"], "completed")

    def test_coordinated_files_and_dependency_change(self):
        self.checkout()
        packet = self.command(
            "begin", goal="Display account", files=["file:frontend:view.ts", "file:customer-service:service.py"]
        )
        self.assertEqual(packet["workflow"]["mode"], "COMPLEX")
        task = self.command("show", key=packet["task_id"])
        self.assertIn("identity-service", task["dependencies"])
        self.assertIn("mem:roles", task["contracts"])
        self.write("frontend/view.ts", "export const account = 2")
        self.write("identity-service/access.py", "def roles(user_id): return []")
        result = self.command("finish", key=packet["execution"])
        self.assertIn("Dependency changed", str(result["failures"]))
        self.assertEqual(result["execution"]["scope_violations"], ["file:identity-service:access.py"])

    def test_dependency_change_is_recovered_by_reconciling(self):
        # Audit B-D3: a dependency changed mid-task is reviewed, reconciled and the work continues.
        self.checkout()
        packet = self.command(
            "begin", goal="Display account", files=["file:frontend:view.ts", "file:customer-service:service.py"]
        )
        self.write("frontend/view.ts", "export const account = 2")
        self.write("identity-service/access.py", "def roles(user_id): return []")
        snap = self.command("checkpoint", key=packet["task_id"])
        with self.assertRaisesRegex(AtipSpecError, "--reconcile"):
            self.command("resume", key=snap["id"])
        resumed = self.command("resume", key=snap["id"], reconcile=True)
        result = self.command("finish", key=resumed["execution"])
        self.assertNotIn("Dependency changed", str(result["failures"]))
        self.assertEqual(result["execution"]["scope_violations"], [])
        self.assertIn("file:frontend:view.ts", result["execution"]["changed"])

    def test_reservations_independent_work_and_stale_version(self):
        def start(file):
            return self.command("begin", goal="edit display", files=[file])

        self.command("index")
        with ThreadPoolExecutor(2) as pool:
            competing = list(pool.map(start, [AREA, AREA]))
        first, other = sorted(competing, key=lambda item: "execution" not in item)
        self.assertIn("reserved", other["workflow"]["reason"])
        second = start("file:root:other.py")
        with connect(self.ws) as db, transaction(db, write=True):
            old = tracking.required_task(db, first["task_id"])
            tracking.persist(db, dict(old))
            with self.assertRaisesRegex(AtipSpecError, "Stale task version"):
                tracking.persist(db, old)
        self.write("area.py", "x=5")
        self.write("other.py", "x=3")
        for task in [first, second]:
            self.assertEqual(self.command("finish", key=task["execution"])["result"], "passed")

    def test_review_weakening_and_named_criteria(self):
        self.write("test_area.py", "def test_sum(): assert 1+1==2")
        packet = self.command("begin", goal="Cover sum", files=["file:root:test_area.py"], criteria=["test_sum"])
        self.write("test_area.py", "def test_sum(): pass")
        report = ".atipspec/tmp/report.xml"
        self.write(report, '<testsuite><testcase name="unrelated"/></testsuite>')
        proof = self.command("finish", key=packet["execution"], reports=[report])
        self.assertIn("Possible weakening", str(proof["failures"]))
        self.assertIn("Missing passing test", str(proof["failures"]))
        self.write(report, '<testsuite><testcase name="test_sum"/></testsuite>')
        self.write("test_area.py", "def test_sum():\n    assert 1+1==2\n    assert 2+2==4\n")
        # The report predates the change. Set it explicitly: two writes can share one clock tick
        # (about 15 ms on Windows), and equal times do not say which came first.
        changed = (self.root / "test_area.py").stat().st_mtime_ns - 2_000_000_000
        os.utime(self.root / report, ns=(changed, changed))
        proof = self.command("finish", key=packet["execution"], reports=[report])
        # AT-34: a report written before the last change cannot describe it.
        self.assertIn("Reports older than the latest change", str(proof["failures"]))
        self.write(report, '<testsuite><testcase name="test_sum"/></testsuite>')
        proof = self.command("finish", key=packet["execution"], reports=[report])
        self.assertEqual(proof["result"], "passed")
        self.assertIn("expected values changed", str(proof["quality"]))


class SessionTests(Fixture):
    """Hook lifecycle: a prompt is a turn, Stop ends a response, only finish completes a task."""

    def send(self, stage, session="abc", **extra):
        return handle_event(self.ws, "claude", stage, session, **extra)

    def start(self, goal="Edit area", session="abc", file=AREA):
        self.send("session.started", session)
        self.send("turn.started", session, goal=goal)
        # A prompt alone never creates a task: the first mutating action does.
        return self.send("pre_action", session, files=[file])

    def hook(self, event, **kwargs):
        return handle_hook(
            self.ws, "claude", {"session_id": "abc", "hook_event_name": event, "cwd": str(self.root), **kwargs}
        )

    def test_actual_lifecycle_and_consistency(self):
        self.assertEqual(self.command("agents"), [])
        self.assertEqual(dashboard.query(self.root, "/events", {})["tasks"], [])
        self.assertIn("AtipSpec", str(self.hook("SessionStart")))
        self.hook("UserPromptSubmit", prompt="Edit area\nnever retain the rest")
        self.assertEqual(self.command("tasks"), [])
        tool = {
            "tool_name": "Write",
            "tool_input": {"file_path": "area.py", "content": "private-body"},
            "tool_use_id": "1",
        }
        self.assertNotIn("deny", str(self.hook("PreToolUse", **tool)))
        self.write("area.py", "x=42")
        self.hook("PostToolUse", **tool)
        stop = self.hook("Stop")
        self.assertIn("unverified changes", stop["systemMessage"])
        (task,) = self.command("tasks")
        # H03: the end of a response is not the end of the task.
        self.assertEqual(task["status"], "implemented")
        self.assertIsNone(task["evidence"])
        self.hook("SessionEnd")
        task = self.command("show", key=task["id"])
        self.assertEqual(task["status"], "interrupted")
        receipt = self.command("finish", key=task["execution"])
        self.assertEqual(receipt["result"], "passed")
        state = dashboard.query(self.root, "/events", {})
        (task,) = state["tasks"]
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["assurance"], "structural")
        self.assertEqual(task["usage"]["tools"], 1)
        self.assertIsNone(task["usage"]["tokens"])
        self.assertEqual(state["agents"][0]["status"], "disconnected")
        self.assertNotIn("private-body", str(state))
        self.assertNotIn("never retain", str(state))
        shown = mcp.call(self.root, "show", {"key": task["id"]})
        self.assertEqual({k: v for k, v in shown.items() if k != "turn_log"}, task)
        self.assertEqual(len(shown["turn_log"]), 1)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["task", "--root", str(self.root), "show", task["id"], "--json"]), 0)
        self.assertEqual(json.loads(output.getvalue()), shown)
        self.assertEqual(self.command("evidence", key=task["evidence"])["result"], "passed")
        self.assertTrue(
            {
                "turn.started",
                "turn.completed",
                "verification.started",
                "verification.completed",
                "task.verified",
                "task.completed",
                "file.changed",
                "risk.evaluated",
                "evidence.recorded",
                "agent.finished",
                "session.disconnected",
                "checkpoint.created",
            }
            <= {e["topic"] for e in state["history"]}
        )

    def test_inspection_is_not_an_implementation_or_permission(self):
        denied = self.hook("PreToolUse", tool_name="Read", tool_input={"file_path": ".env"})
        self.assertIn("deny", str(denied))
        self.send("session.started")
        self.send("turn.started", goal="Explain the area module")
        self.assertFalse(self.send("pre_action", action="inspect")["blocked"])
        self.send("turn.completed")
        # A read-only conversation leaves no task and no evidence behind.
        self.assertEqual(self.command("tasks"), [])
        (session,) = self.command("agents")
        self.assertEqual((session["turns"], session["task_id"]), (1, None))

    def test_disconnect_before_first_edit_and_after_denial(self):
        self.send("session.started")
        self.send("turn.started", goal="Edit area")
        self.assertNotIn("checkpoint", self.send("session.disconnected"))
        allowed = handle_event(self.ws, "codex", "pre_action", "fresh", files=[AREA])
        self.assertFalse(allowed["blocked"])
        denied = handle_event(self.ws, "codex", "pre_action", "fresh", files=["file:root:.env"], action="inspect")
        self.assertTrue(denied["blocked"])
        self.assertEqual(denied["task_id"], allowed["task_id"])
        handle_event(self.ws, "codex", "pre_action", "fresh", files=["file:root:.env"], action="edit")
        handle_event(self.ws, "codex", "session.disconnected", "fresh")
        task = self.command("show", key=denied["task_id"])
        self.assertEqual((task["status"], task["risk"]), ("blocked", "FORBIDDEN"))
        self.assertTrue(task["checkpoint"])

    def test_final_risk_includes_unexpected_sensitive_path(self):
        packet = self.command("begin", goal="Area", files=[AREA])
        self.write("area.py", "x=1")
        self.write("login.py", "PASSWORD_REQUIRED=2")
        report = self.command("finish", key=packet["execution"])
        self.assertEqual(report["execution"]["risk"], "HIGH")
        self.assertEqual(next(c for c in report["quality"] if c["name"] == "risk")["status"], "BLOCKED")

    def test_interruption_restore_to_codex(self):
        task = self.start()
        self.write("area.py", "x=2")
        self.send("post_action", files=[AREA])
        key = self.send("session.disconnected")["checkpoint"]
        paused = self.command("show", key=task["task_id"])
        self.assertEqual((paused["status"], paused["reason"]), ("interrupted", "session-ended"))
        resumed = mcp.call(self.root, "resume", {"key": key, "client": "codex", "session": "xyz"})
        self.assertFalse(resumed["authorization_verified"])
        self.assertEqual(resumed["changes"], [AREA])
        self.assertEqual(resumed["task_id"], task["task_id"])
        self.assertEqual(resumed["goal"], "Edit area")
        self.assertNotEqual(resumed["execution"], task["execution"])
        with self.assertRaisesRegex(AtipSpecError, "already resumed"):
            self.command("resume", key=key)
        started = handle_event(self.ws, "codex", "turn.started", "xyz", goal="Continue")
        self.assertEqual(started["task_id"], task["task_id"])
        # What reaches the receiving model, without the previous conversation (G1).
        for part in (f"Resumed AtipSpec task {task['task_id']}", "Edit area", AREA, "Pending:",
                     "Open checks:", "Approvals did not carry over", f"finish {resumed['execution']}"):
            self.assertIn(part, started["text"])
        response = handle_hook(
            self.ws,
            "codex",
            {
                "session_id": "xyz",
                "hook_event_name": "PreToolUse",
                "tool_name": "apply_patch",
                "tool_input": {"command": "*** Begin Patch\n*** Update File: area.py\n*** End Patch"},
            },
        )
        self.assertNotIn("deny", str(response))
        self.write("area.py", "x=3")
        self.assertEqual(self.command("finish", key=resumed["execution"])["result"], "passed")
        shown = self.command("show", key=task["task_id"])
        self.assertEqual(shown["status"], "completed")
        self.assertEqual(shown["handoffs"][0]["to"], "codex:xyz")

    def test_stale_checkpoint_cannot_authorize(self):
        packet = self.command("begin", goal="Scoped", files=[AREA])
        key = mcp.call(self.root, "checkpoint", {"key": packet["task_id"], "pending": ["complete"]})["id"]
        self.write("area.py", "changed elsewhere")
        with self.assertRaisesRegex(AtipSpecError, "Stale checkpoint"):
            self.command("resume", key=key)
        resumed = self.command("resume", key=key, reconcile=True)
        self.assertFalse(resumed["authorization_verified"])
        self.assertEqual(resumed["external_changes"]["scope"], [AREA])

    def test_unrelated_changes_do_not_block_resumption(self):
        packet = self.command("begin", goal="Scoped", files=[AREA])
        key = self.command("checkpoint", key=packet["task_id"])["id"]
        self.write("unrelated.py")
        resumed = self.command("resume", key=key, client="codex")
        self.assertTrue(resumed["external_changes"]["elsewhere"])
        self.assertEqual(resumed["external_changes"]["scope"], [])

    def test_forbidden_secrets_and_critical_tool(self):
        task = self.start()
        result = self.hook("PreToolUse", tool_name="Read", tool_input={"file_path": ".env"})
        self.assertIn("deny", str(result))
        self.assertIn("forbidden", str(result))
        # A denied read does not stop the task.
        self.assertEqual(self.command("show", key=task["task_id"])["status"], "in_progress")
        self.send("turn.started", goal="Deploy")
        self.assertIn(
            "authorization-required",
            str(self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "deploy"})),
        )
        (pending,) = [t for t in self.command("review")["tasks"] if t["status"] == "waiting_approval"]
        self.assertEqual(pending["approval"]["status"], "pending")

    def test_duplicate_request_bound_to_content_and_session(self):
        task = self.start()
        payload = {"files": [AREA], "event_id": "idempotent", "request": "edit"}
        self.assertFalse(self.send("pre_action", **payload)["blocked"])
        self.assertFalse(self.send("pre_action", **payload)["blocked"])
        self.assertEqual(self.command("show", key=task["execution"])["usage"]["tools"], 2)
        self.assertTrue(self.send("pre_action", **{**payload, "files": ["file:root:.env"]})["blocked"])
        self.write("area.py", "unexpected=1")
        self.assertTrue(self.send("pre_action", **payload)["blocked"])
        self.assertEqual(self.send("pre_action", files=[AREA])["reason"], "concurrent-file-change")

    def test_duration_and_estimate_limits(self):
        self.ws.config["budgets"] = {"estimated_tokens": 0}
        self.assertIn("estimated_tokens", self.start(session="first")["reason"])
        self.ws.config["budgets"] = {"seconds": 1}
        with patch("atipspec.harness.tracking.elapsed", return_value=3):
            self.assertIn("seconds", self.start(session="second", file="file:root:other.py")["reason"])

    def test_budget_observations_and_retries(self):
        for meter, extra in [
            ("tokens", {"tokens": 9}),
            ("cost", {"cost": 0.5}),
            ("tools", {}),
            ("delegations", {"delegation": True}),
            ("retries", {"request": "same"}),
        ]:
            with self.subTest(meter=meter):
                self.ws.config["budgets"] = {meter: 0}
                # A blocked task keeps its reservation, so each case edits its own file.
                own = f"file:root:{meter}.py"
                self.start(session=meter, file=own)
                if meter == "retries":
                    self.assertFalse(self.send("pre_action", meter, action="inspect", **extra)["blocked"])
                stage = "post_action" if meter in {"cost", "tokens"} else "pre_action"
                result = self.send(stage, meter, action="inspect", **extra)
                self.assertEqual(result["reason"], "budget-exceeded:" + meter)
                # A budget stop holds: the session cannot keep working on the task.
                self.assertTrue(self.send("pre_action", meter, files=[own])["blocked"])
                self.assertIn("budget.exceeded", str(self.command("events", limit=500)))


class BusTests(Fixture):
    def test_concurrent_late_replayed_and_redacted(self):
        self.ws.config["retention"] = 42
        self.command("index")

        def writer(idx):
            with connect(self.ws) as db:
                for i in range(10):
                    emit(db, "agent.updated", event_id=f"u{idx}-{i}", confidence="OBSERVED")

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(writer, range(4)))
        with connect(self.ws) as db:
            self.assertIsNone(emit(db, "agent.updated", event_id="u1-9"))
            emit(db, "agent.updated", at="2000-01-01T00:00:00Z", detail="password=example", prompt="do not log")
            emit(db, "agent.updated", at="2001-01-01T00:00:00Z", nested={"token": "example"})
            rows = events(db)
        self.assertEqual(len(rows), 42)
        self.assertEqual(len({e["id"] for e in rows}), 42)
        self.assertTrue(all(b["seq"] > a["seq"] for a, b in pairwise(rows)))
        self.assertTrue(all(e["metrics"]["late"] for e in rows[-2:]))
        self.assertNotIn("example", str(rows))
        self.assertNotIn("do not log", str(rows))
        self.assertEqual(rows[-1]["workspace"], self.ws.config["id"])
