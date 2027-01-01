"""Human decisions proportional to risk and the legacy `trust` migration (owner decision, 2026-12-20).

Numbers in test names refer to the fifteen acceptance checks of that decision. Provider
sessions are SIMULATED_PROVIDER envelopes; guided commands run through the real CLI entry point.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.cli import main
from atipspec.errors import AtipSpecError
from atipspec.harness.doctor import diagnose
from atipspec.harness.workspace import Workspace
from atipspec.legacy import LegacyTrustRequired
from tests.test_acceptance import AREA, Hooks
from tests.helpers import passing

CONFIG = ".atipspec/config.yaml"
GUIDED = "name: lab\nlanguage: en\n"


class LegacyTrustTests(Hooks):
    def config(self, trust=None):
        text = GUIDED + (f"trust: {trust}\n" if trust else "")
        self.write(CONFIG, text)
        return text

    def guided(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue() + err.getvalue()

    def finish_ok(self):
        packet = self.command("begin", goal="Tidy area", files=[AREA])
        self.write("area.py", "x = 2")
        return self.command("finish", key=packet["execution"])

    def test_01_new_projects_never_write_trust(self):
        from atipspec.install import init_project
        from atipspec.project import DEFAULT_POLICIES

        self.assertNotIn("trust", DEFAULT_POLICIES)
        fresh = self.root / "fresh"
        fresh.mkdir()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), \
                patch("sys.stdin", io.StringIO("")):
            init_project(fresh, clients=[], name="fresh", language="en")
        self.assertNotIn("trust", (fresh / CONFIG).read_text(encoding="utf-8"))
        self.assertNotIn("trust", (Workspace.initialize(fresh).root / ".atipspec/workspace.json").read_text(encoding="utf-8"))

    def test_02_project_without_trust_works(self):
        self.config()
        self.assertEqual(self.finish_ok()["result"], "passed")
        self.assertFalse([c for c in diagnose(self.root)["checks"] if c["name"] == "legacy configuration"])

    def test_03_04_optional_is_obsolete_in_doctor_and_blocks_nothing(self):
        self.config("optional")
        self.assertEqual(self.finish_ok()["result"], "passed")
        (line,) = [c for c in diagnose(self.root)["checks"] if c["name"] == "legacy configuration"]
        self.assertEqual(line["state"], "WARN")
        self.assertIn("obsolete", line["detail"])
        code, output = self.guided("check", "missing-delivery")
        self.assertNotIn("earlier AtipSpec version", output)

    def test_05_06_required_stops_every_way_to_accept_or_integrate(self):
        original = self.config("required")
        packet = self.command("begin", goal="Tidy area", files=[AREA])
        self.write("area.py", "x = 2")
        for label, run in (
            ("finish", lambda: self.command("finish", key=packet["execution"])),
            ("approve", lambda: self.command("approve", key=packet["task_id"], interactive=True)),
        ):
            with self.subTest(interface=label), self.assertRaises(LegacyTrustRequired) as raised:
                run()
            text = str(raised.exception)
            for phrase in ("earlier AtipSpec version", "no longer uses cryptographic acceptance",
                           "human decision proportional to risk", "delete the `trust` line"):
                self.assertIn(phrase, text)
        for command in (("check", "x"), ("accept", "x", "proposal", "--code", "0000-0000"), ("deliver", "x"),
                        ("merge-check", "--base", "HEAD")):
            with self.subTest(command=command[0]):
                code, output = self.guided(*command)
                self.assertEqual(code, 1)
                self.assertIn("no longer uses cryptographic acceptance", output)
        push = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "git push origin main"})
        self.assertEqual(push["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("earlier AtipSpec version", push["hookSpecificOutput"]["permissionDecisionReason"])
        # 8: the configuration is never rewritten for the person.
        self.assertEqual((self.root / CONFIG).read_text(encoding="utf-8"), original)

    def test_07_queries_and_diagnostics_keep_working_with_required(self):
        self.config("required")
        self.assertTrue(self.command("index")["snapshot"])
        self.assertIsInstance(self.command("search", query="area"), list)
        self.assertTrue(self.command("context", goal="area module")["mandatory_complete"])
        self.assertEqual(self.command("tasks"), [])
        report = diagnose(self.root)
        self.assertFalse(report["ok"])
        (line,) = [c for c in report["checks"] if c["name"] == "legacy configuration"]
        self.assertEqual(line["state"], "ERROR")
        code, output = self.guided("status")
        self.assertNotIn("earlier AtipSpec version", output)

    def test_09_removing_the_line_lets_work_continue(self):
        self.config("required")
        with self.assertRaises(LegacyTrustRequired):
            self.finish_ok()
        self.config()  # the person deletes the line
        packet = self.command("begin", goal="Again", files=["file:root:other.py"])
        self.write("other.py", "y = 1")
        self.assertEqual(self.command("finish", key=packet["execution"])["result"], "passed")

    def test_h04_absent_valid_invalid_and_unreadable_configs_are_told_apart(self):
        from atipspec.legacy import LegacyConfigUnreadable, inspect

        config = self.root / CONFIG
        self.assertEqual(inspect(self.root)[0], "absent")
        self.config()
        self.assertEqual(inspect(self.root)[:2], ("valid", {"name": "lab", "language": "en"}))
        packet = self.command("begin", goal="Tidy area", files=[AREA])
        self.write("area.py", "x = 2")
        target = self.root / "elsewhere.yaml"
        target.write_text("trust: required\n", encoding="utf-8")
        broken = {
            "invalid YAML": ("invalid", lambda: config.write_text("trust: required\n- item\n", encoding="utf-8")),
            "repeated key": ("invalid", lambda: config.write_text("trust: required\ntrust: optional\n",
                                                                  encoding="utf-8")),
            "not UTF-8": ("unreadable", lambda: config.write_bytes(b"trust: required\nname: \xff\xfe\n")),
            "link": ("unreadable", lambda: (config.unlink(), config.symlink_to(target))),
        }
        for label, (expected, make) in broken.items():
            with self.subTest(case=label):
                make()
                state, data, problem = inspect(self.root)
                self.assertEqual((state, data), (expected, {}))
                # Never read as "no trust key": accepting and integrating stop with the reason.
                with self.assertRaisesRegex(LegacyConfigUnreadable, "Cannot read .atipspec/config.yaml"):
                    self.command("finish", key=packet["execution"])
                lines = [c for c in diagnose(self.root)["checks"] if c["name"] == "legacy configuration"]
                self.assertEqual([c["state"] for c in lines], ["ERROR"])
                self.assertIn(problem, lines[0]["detail"])
                # Queries keep working, and the file is left exactly as it was.
                before = config.read_bytes()
                self.assertTrue(self.command("tasks"))
                self.command("search", query="area")
                self.assertEqual(config.read_bytes(), before)
                if config.is_symlink():
                    config.unlink()
        # Repaired: work continues. Files edited mid-task outside its scope keep that task from passing,
        # so the check is made with the next task.
        self.config()
        target.unlink()
        self.command("cancel", key=packet["task_id"])
        next_task = self.command("begin", goal="Tidy area again", files=[AREA])
        self.write("area.py", "x = 3")
        receipt = self.command("finish", key=next_task["execution"])
        self.assertEqual(receipt["result"], "passed", receipt["failures"])

    def test_required_in_a_registered_repository_is_found(self):
        self.register("service")
        (self.root / "service/.atipspec").mkdir(parents=True)
        (self.root / "service/.atipspec/config.yaml").write_text(GUIDED + "trust: required\n", encoding="utf-8")
        with self.assertRaisesRegex(LegacyTrustRequired, "service/.atipspec/config.yaml"):
            self.finish_ok()


class DecisionModelTests(Hooks):
    def person(self, op, **args):
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            return self.command(op, interactive=True, **args)

    def critical(self, session="abc", name="claude", **fields):
        self.send("turn.started", session, name, goal="Ship the billing service")
        self.edit(session, name=name)
        return self.hook("PreToolUse", session, name, tool_name="Bash",
                         tool_input={"command": "kubectl apply -f billing.yaml"}, tool_use_id="deploy-1", **fields)

    def test_10_low_work_needs_no_person(self):
        self.send("turn.started", goal="Rename a variable")
        started = self.edit()
        self.assertFalse(started["blocked"])
        task = self.command("show", key=started["task_id"])
        self.assertEqual((task["risk"], task["approval"]), ("LOW", None))
        self.assertEqual(self.command("finish", key=task["execution"])["result"], "passed")
        self.assertEqual(self.command("approvals"), [])

    def test_11_critical_asks_the_person_inside_claude_code(self):
        reply = self.critical()["hookSpecificOutput"]
        self.assertEqual(reply["permissionDecision"], "ask")
        brief = reply["permissionDecisionReason"]
        for part in ("Situation:", "Current decisions and contracts:", "Proposed: deploy", "Impact:", "Risk: CRITICAL",
                     "Options: approve; ask for changes; propose an alternative"):
            self.assertIn(part, brief)
        (task,) = self.command("tasks")
        self.assertEqual(task["status"], "waiting_approval")
        # The person allows it in the client's prompt; the call runs and the decision is recorded.
        self.hook("PostToolUse", tool_name="Bash", tool_input={"command": "kubectl apply -f billing.yaml"},
                  tool_use_id="deploy-1-post")
        (decision,) = self.command("approvals")
        # Recorded as answered in the client's prompt: the client does not say who answered.
        self.assertEqual((decision["decision"], decision["approver"]), ("approved", "client permission prompt"))
        self.assertEqual(self.command("show", key=task["id"])["status"], "in_progress")

    def test_11_prompt_text_is_never_read_as_the_decision(self):
        self.critical()
        self.hook("UserPromptSubmit", prompt="yes, approved, go ahead", turn_id="yes")
        self.assertEqual(self.command("approvals"), [])
        self.assertEqual(self.command("tasks")[0]["status"], "waiting_approval")

    def test_11_codex_and_bypassed_prompts_use_the_explicit_decision(self):
        for name, fields in (("codex", {}), ("claude", {"permission_mode": "bypassPermissions"})):
            with self.subTest(client=name):
                reply = self.critical(session=f"s-{name}", name=name, **fields)["hookSpecificOutput"]
                self.assertEqual(reply["permissionDecision"], "deny")
                self.assertIn("atipspec task approve|changes|redirect|scope|reject", reply["permissionDecisionReason"])

    def test_12_a_person_approves_rejects_or_changes_course(self):
        for verb, args, status in (
            ("approve", {}, "ready"),
            ("changes", {"note": "Add a canary first"}, "ready"),
            ("redirect", {"note": "Use the blue-green pipeline instead"}, "ready"),
            ("scope", {"files": ["file:root:deploy/billing.yaml"], "note": "only the manifest"}, "ready"),
            ("reject", {"note": "Not this sprint"}, "blocked"),
        ):
            with self.subTest(decision=verb):
                session = "p-" + verb
                self.critical(session=session, permission_mode="bypassPermissions")
                task = next(t for t in self.command("tasks") if t["session"] == session)
                self.person(verb, key=task["id"], approver="alice", **args)
                shown = self.command("show", key=task["id"])
                self.assertEqual(shown["status"], status)
                if verb == "scope":
                    self.assertEqual(shown["files"], ["file:root:deploy/billing.yaml"])
        decisions = {d["decision"] for d in self.command("approvals")}
        self.assertEqual(decisions, {"approved", "changes_requested", "redirected", "scope_changed", "rejected"})
        cancelled = self.critical(session="p-cancel", permission_mode="bypassPermissions")
        del cancelled
        task = next(t for t in self.command("tasks") if t["session"] == "p-cancel")
        self.person("cancel", key=task["id"], reason="no longer needed")
        self.assertIn("cancelled", {d["decision"] for d in self.command("approvals")})

    def test_12_redirection_reaches_the_client_once(self):
        self.critical(permission_mode="bypassPermissions")
        (task,) = self.command("tasks")
        self.person("redirect", key=task["id"], approver="alice", note="Use the blue-green pipeline instead")
        reply = self.hook("UserPromptSubmit", prompt="Continue", turn_id="after", permission_mode="bypassPermissions")
        self.assertIn("new direction: Use the blue-green pipeline instead", reply["hookSpecificOutput"]["additionalContext"])
        again = self.hook("UserPromptSubmit", prompt="Next", turn_id="after-2", permission_mode="bypassPermissions")
        self.assertNotIn("new direction", str(again))

    def test_13_substantial_change_is_evaluated_again(self):
        self.critical(permission_mode="bypassPermissions")
        (task,) = self.command("tasks")
        self.person("approve", key=task["id"], approver="alice")
        same = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "kubectl apply -f billing.yaml"},
                         permission_mode="bypassPermissions")
        self.assertNotIn("deny", str(same))  # minor repetition within the decision: no new question
        wider = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "rm -rf build"},
                          permission_mode="bypassPermissions")
        self.assertEqual(wider["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_14_no_ssh_dependency(self):
        report = diagnose(self.root)
        self.assertEqual(set(report["dependencies"]), {"git"})
        package = Path(__file__).resolve().parents[1] / "atipspec"
        offenders = [p.name for p in package.rglob("*.py") if "ssh-keygen" in p.read_text(encoding="utf-8")]
        self.assertEqual(offenders, [])
        run = subprocess.run([sys.executable, "-B", "-c", "import atipspec.cli, atipspec.harness.service"],
                             env={"PATH": "/nonexistent"}, capture_output=True, check=False)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_15_indexing_cache_and_quality_still_use_fingerprints(self):
        self.write("area.py", "x = 1")
        self.command("index")
        self.write("area.py", "x = 2")
        self.assertEqual(self.command("index")["modified"], [AREA])
        self.command("context", goal="area module")
        self.assertTrue(self.command("context", goal="area module")["cache_hit"])
        self.write("tests/test_area.py", "def test_a():\n    assert f() == 1\ndef test_b():\n    assert f() == 2\n")
        packet = self.command("begin", goal="Change tests", files=["file:root:tests/test_area.py"])
        self.write("tests/test_area.py", "def test_a():\n    assert f() == 1\n")
        receipt = self.command("finish", key=packet["execution"])
        self.assertIn("test test_b removed", str(receipt["failures"]))
        with self.assertRaises(AtipSpecError):
            self.write("area.py", "x = 3")
            self.command("evidence", key=receipt["id"])  # stale evidence is detected by snapshot


class InstructionUpgradeTests(Hooks):
    def test_earlier_instruction_block_is_upgraded_and_removed_exactly(self):
        from atipspec.harness import integrations, pieces
        from atipspec.harness.integrations import INSTRUCTIONS, connect_project

        earlier = pieces.signed("workspace", "Use the AtipSpec tools. Never self-approve.\n")

        self.write("CLAUDE.md", "# Team notes\n")
        with patch.object(integrations, "INSTRUCTIONS", earlier):
            self.assertTrue(connect_project(self.ws, "claude")["ok"])
        self.assertIn(earlier, (self.root / "CLAUDE.md").read_text(encoding="utf-8"))
        report = connect_project(self.ws, "claude")
        self.assertTrue(report["ok"], report)
        text = (self.root / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn(INSTRUCTIONS, text)
        self.assertNotIn("Never self-approve", text)
        self.assertTrue(connect_project(self.ws, "claude", disconnect=True)["ok"])
        self.assertEqual((self.root / "CLAUDE.md").read_text(encoding="utf-8"), "# Team notes\n")


class AuditFindingTests(Hooks):
    """Findings H01-H03 of the release audit (2026-12-20)."""

    def person(self, op, **args):
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            return self.command(op, interactive=True, **args)

    def junit(self, *cases, failed=()):
        body = "".join(
            f'<testcase name="{c}">' + ('<failure message="assertion"/>' if c in failed else "") + "</testcase>"
            for c in cases
        )
        from datetime import datetime

        # A real run states its own time; it tells this run from an earlier report (P6).
        run = datetime.now().astimezone().isoformat()
        self.write(".atipspec/tmp/junit.xml", f'<testsuite timestamp="{run}">{body}</testsuite>')
        return [".atipspec/tmp/junit.xml"]

    def test_h01_approving_an_edit_does_not_approve_its_integration(self):
        rates = "file:root:billing/rates.py"
        self.entity("guard", "policy", rules=[{"path": "billing/*", "level": "CRITICAL"}])
        self.write("billing/rates.py", "RATE = 1\n")
        self.command("index")
        self.send("turn.started", goal="Raise the rate")
        held = self.edit(file=rates, content="RATE = 2\n")
        self.assertTrue(held["blocked"], held)
        task = self.command("show", key=held["task_id"])
        self.assertEqual((task["status"], task["approval"]["action"]), ("waiting_approval", "edit"))
        self.person("approve", key=task["id"], approver="alice")
        self.assertFalse(self.edit(file=rates, content="RATE = 2\n")["blocked"])
        # Pushing the approved edit is an integration: the person decides it separately.
        push = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "git push origin main"},
                         tool_use_id="push-1")["hookSpecificOutput"]
        self.assertEqual(push["permissionDecision"], "ask")
        waiting = self.command("show", key=task["id"])
        self.assertEqual((waiting["status"], waiting["approval"]["action"]), ("waiting_approval", "integrate"))

    def test_h01_finishing_approved_critical_edits_still_needs_the_integration_decision(self):
        rates = "file:root:billing/rates.py"
        self.entity("guard", "policy", rules=[{"path": "billing/*", "level": "CRITICAL"}])
        self.write("billing/rates.py", "RATE = 1\n")
        self.command("index")
        self.send("turn.started", goal="Raise the rate")
        task = self.command("show", key=self.edit(file=rates, content="RATE = 2\n")["task_id"])
        self.person("approve", key=task["id"], approver="alice")
        self.edit(file=rates, content="RATE = 2\n")
        receipt = self.command("finish", key=task["execution"], reports=[passing(self.root)])
        self.assertNotEqual(receipt["result"], "passed")
        waiting = self.command("show", key=task["id"])
        self.assertEqual((waiting["status"], waiting["approval"]["action"]), ("waiting_approval", "integrate"))
        self.person("approve", key=task["id"], approver="alice")
        receipt = self.command("finish", key=task["execution"], reports=[passing(self.root)])
        self.assertEqual(receipt["result"], "passed", receipt["failures"])
        decisions = sorted(d["action"] for d in self.command("approvals"))
        self.assertEqual(decisions, ["edit", "integrate"])

    def test_h02_a_call_that_ran_without_a_prompt_is_not_recorded_as_a_decision(self):
        command = {"tool_name": "Bash", "tool_input": {"command": "kubectl apply -f billing.yaml"}}
        self.send("turn.started", goal="Ship the billing service")
        self.edit()
        asked = self.hook("PreToolUse", tool_use_id="deploy-1", **command)["hookSpecificOutput"]
        self.assertEqual(asked["permissionDecision"], "ask")
        # The client switched to a mode without prompts before running it.
        self.hook("PostToolUse", tool_use_id="deploy-1-post", permission_mode="bypassPermissions", **command)
        (record,) = self.command("approvals")
        self.assertEqual((record["decision"], record["approver"]), ("unconfirmed", "client permission prompt"))
        (task,) = self.command("tasks")
        self.assertEqual((task["status"], task["approval"]["status"]), ("waiting_approval", "pending"))
        # A person still decides, explicitly.
        self.person("approve", key=task["id"], approver="alice")
        self.assertEqual(self.command("show", key=task["id"])["status"], "ready")

    def test_h02_sdk_unknown_or_missing_modes_never_count_as_a_person(self):
        from atipspec.harness.hooks import handle_hook

        command = {"tool_name": "Bash", "tool_input": {"command": "kubectl apply -f billing.yaml"}}
        cases = (("sdk-py", "default"), ("cli", None), ("cli", "someNewMode"))
        for index, (entrypoint, mode) in enumerate(cases):
            with self.subTest(entrypoint=entrypoint, mode=mode):
                session = f"h02-{index}"
                self.send("turn.started", session, goal="Ship the billing service")
                self.edit(session)
                payload = {"session_id": session, "hook_event_name": "PreToolUse", "cwd": str(self.root),
                           "tool_use_id": f"d-{index}", **command}
                if mode:
                    payload["permission_mode"] = mode
                with patch.dict("os.environ", {"CLAUDE_CODE_ENTRYPOINT": entrypoint}):
                    reply = handle_hook(self.ws, "claude", payload)["hookSpecificOutput"]
                self.assertEqual(reply["permissionDecision"], "deny")
                self.assertIn("never decide for them", reply["permissionDecisionReason"])

    def test_h03_dropping_a_permission_after_the_decision_is_evaluated_again(self):
        code, tests = "file:root:auth/permissions.py", "file:root:tests/test_permissions.py"
        self.write("auth/permissions.py", 'PERMISSIONS = ["read", "write"]\n')
        self.write("tests/test_permissions.py",
                   'def test_permissions():\n    assert PERMISSIONS == ["read", "write"]\n')
        self.command("index")
        packet = self.command("begin", goal="Add the admin permission", files=[code, tests])
        self.write("auth/permissions.py", 'PERMISSIONS = ["read", "write", "admin"]\n')
        self.write("tests/test_permissions.py",
                   'def test_permissions():\n    assert PERMISSIONS == ["read", "write", "admin"]\n')
        receipt = self.command("finish", key=packet["execution"], reports=self.junit("test_permissions"))
        task = self.command("show", key=packet["task_id"])
        self.assertEqual((task["status"], task["approval"]["action"]), ("waiting_approval", "integrate"), receipt)
        self.assertEqual(task["approval"]["review"], [])
        self.person("approve", key=packet["task_id"], approver="reviewer")
        # Same files, same action, same risk: but "write", which had to stay, is dropped as well.
        self.write("auth/permissions.py", 'PERMISSIONS = ["read", "admin"]\n')
        self.write("tests/test_permissions.py", 'def test_permissions():\n    assert PERMISSIONS == ["read", "admin"]\n')
        receipt = self.command("finish", key=packet["execution"], reports=self.junit("test_permissions"))
        self.assertNotEqual(receipt["result"], "passed")
        expectations = next(c for c in receipt["quality"] if c["name"] == "test expectations")
        self.assertEqual(expectations["status"], "BLOCKED")
        self.assertIn("after the decision of reviewer", expectations["detail"])
        self.assertIn("write", expectations["detail"])
        task = self.command("show", key=packet["task_id"])
        self.assertEqual((task["status"], task["approval"]["action"]), ("waiting_approval", "integrate"))
        self.assertTrue(any("write" in item for item in task["approval"]["review"]))
        # Once the person has seen the removal, minor work inside the same decision does not ask again.
        self.person("approve", key=packet["task_id"], approver="reviewer", note="write moves to admin")
        receipt = self.command("finish", key=packet["execution"], reports=self.junit("test_permissions"))
        self.assertEqual(receipt["result"], "passed", receipt["failures"])

    def test_h03_code_that_drops_a_kept_permission_fails_its_tests(self):
        code, tests = "file:root:auth/permissions.py", "file:root:tests/test_permissions.py"
        self.write("auth/permissions.py", 'PERMISSIONS = ["read", "write"]\n')
        self.write("tests/test_permissions.py",
                   'def test_permissions():\n    assert "write" in PERMISSIONS\n')
        self.command("index")
        packet = self.command("begin", goal="Add the admin permission", files=[code])
        self.write("auth/permissions.py", 'PERMISSIONS = ["read", "admin"]\n')
        reports = self.junit("test_permissions", failed=("test_permissions",))
        receipt = self.command("finish", key=packet["execution"], reports=reports)
        self.assertEqual(receipt["result"], "failed")
        self.assertNotEqual(self.command("show", key=packet["task_id"])["status"], "completed")


class LegacyLeftoverTests(Hooks):
    def test_h05_the_harness_never_asks_for_guided_acceptance_codes_or_trust(self):
        from atipspec.harness import clients, effects, integrations, mcp

        supported = clients.Detection(True, "3.1.0", clients.State.SUPPORTED)
        with patch.object(integrations, "detect", return_value=supported):
            for name in ("claude", "codex"):
                self.assertTrue(integrations.connect_project(self.ws, name, probe=True)["ok"])
        written = [p for p in self.root.rglob("*") if p.is_file() and p.suffix not in (".db", ".db-wal", ".db-shm")]
        text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in written).lower()
        for leftover in ("trust", "--code", "acceptance code", "signature", "ssh", "attestation"):
            self.assertNotIn(leftover, text, leftover)
        self.assertFalse({"accept", "deliver"} & set(mcp.TOOLS))
        # A guided `accept` run by an agent is not a harness decision: the client's own prompt applies.
        self.assertNotIn("accept", effects.DECISIONS)


class ShellChangeTests(Hooks):
    """Audit B-D1: a test weakened by a shell command in a hook session is still detected."""

    TEST = "tests/test_area.py"
    STRONG = "def test_a():\n    assert 1 + 1 == 2\n\ndef test_b():\n    assert 2 + 2 == 4\n"

    def session_with_shell_edit(self, session, line="sed -i '' '/test_b/,$d' tests/test_area.py"):
        self.send("turn.started", session, goal="Tidy the area module")
        self.edit(session, content="x = 2")
        command = {"tool_name": "Bash", "tool_input": {"command": line}}
        self.hook("PreToolUse", session, tool_use_id=f"{session}-sed", **command)
        self.write(self.TEST, "def test_a():\n    assert 1 + 1 == 2\n")  # what the command did
        self.hook("PostToolUse", session, tool_use_id=f"{session}-sed-post", **command)
        self.hook("Stop", session, turn_id=f"{session}-t")
        (task,) = [t for t in self.command("tasks") if t["session"] == session]
        return task

    def test_b_d1_committed_test_weakened_by_a_command_is_detected(self):
        self.write(self.TEST, self.STRONG)
        git = ["git", "-c", "user.name=lab", "-c", "user.email=lab@example.invalid"]
        for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "lab"]):
            subprocess.run(git + argv, cwd=self.root, check=True, capture_output=True)
        self.command("index")
        task = self.session_with_shell_edit("shell-git")
        receipt = self.command("finish", key=task["execution"])
        self.assertNotEqual(receipt["result"], "passed")
        self.assertIn("test_b", str(receipt["failures"]))
        self.assertNotEqual(self.command("show", key=task["id"])["status"], "completed")

    def test_b_d1_uncommitted_test_changed_by_a_command_needs_a_person(self):
        self.write(self.TEST, self.STRONG)
        self.command("index")
        task = self.session_with_shell_edit("shell-plain")
        self.write(".atipspec/tmp/junit.xml", '<testsuite><testcase name="test_a"/></testsuite>')
        receipt = self.command("finish", key=task["execution"], reports=[".atipspec/tmp/junit.xml"])
        self.assertNotEqual(receipt["result"], "passed")
        self.assertIn("test test_b removed", str(receipt["failures"]))  # the command named it: what it held before was looked at
        self.assertIn("Situation:", receipt["decision"])
        self.assertEqual(self.command("show", key=task["id"])["approval"]["status"], "pending")

    def test_one_that_the_command_does_not_name_needs_a_person_too(self):
        self.write(self.TEST, self.STRONG)
        self.command("index")
        task = self.session_with_shell_edit("shell-plain", "sh tidy.sh")
        self.write(".atipspec/tmp/junit.xml", '<testsuite><testcase name="test_a"/></testsuite>')
        receipt = self.command("finish", key=task["execution"], reports=[".atipspec/tmp/junit.xml"])
        self.assertNotEqual(receipt["result"], "passed")
        self.assertIn("earlier version is unknown", str(receipt["failures"]))
        self.assertEqual(self.command("show", key=task["id"])["status"], "waiting_approval")


class OwnCommitTests(Hooks):
    """Audit B-D2: the agent committing its own work does not make its task stale."""

    GIT = ["git", "-c", "user.name=lab", "-c", "user.email=lab@example.invalid"]

    def git(self, *argv):
        done = subprocess.run(self.GIT + list(argv), cwd=self.root, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def committed_session(self, session, *branches):
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        for branch in branches:
            self.git("branch", branch)
        self.command("index")
        self.send("turn.started", session, goal="Tidy the area module")
        self.assertFalse(self.edit(session, content="x = 2")["blocked"])

    def shell(self, session, command, effect):
        call = {"tool_name": "Bash", "tool_input": {"command": command}}
        self.hook("PreToolUse", session, tool_use_id=f"{session}-{len(command)}", **call)
        effect()
        self.hook("PostToolUse", session, tool_use_id=f"{session}-{len(command)}-post", **call)

    def test_b_d2_committing_its_own_work_keeps_the_task_valid(self):
        self.committed_session("own")
        self.shell("own", "git add -A && git commit -m wip",
                   lambda: (self.git("add", "-A"), self.git("commit", "-qm", "wip")))
        self.assertFalse(self.edit("own", content="x = 3")["blocked"])
        (task,) = [t for t in self.command("tasks") if t["session"] == "own"]
        receipt = self.command("finish", key=task["execution"])
        self.assertEqual(receipt["result"], "passed", receipt["failures"])

    def test_b_d2_switching_branch_under_the_task_is_still_stale(self):
        self.committed_session("branch", "other")
        self.shell("branch", "git switch other", lambda: self.git("switch", "-q", "other"))
        reply = self.edit("branch", content="x = 3")
        self.assertEqual(reply["reason"], "stale-reference")


class ForbiddenAndCancelTests(Hooks):
    def person(self, op, **args):
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            return self.command(op, interactive=True, **args)

    def test_b_d4_a_forbidden_change_can_never_be_approved_at_finish(self):
        packet = self.command("begin", goal="Tidy area", files=[AREA])
        self.write("area.py", "x = 2")
        # A policy published while the work was in progress makes the file forbidden.
        self.entity("lock", "policy", rules=[{"path": "area.py", "level": "FORBIDDEN"}])
        receipt = self.command("finish", key=packet["execution"])
        risk = next(c for c in receipt["quality"] if c["name"] == "risk")
        self.assertEqual(risk["status"], "FAILED")
        task = self.command("show", key=packet["task_id"])
        self.assertNotEqual(task["status"], "waiting_approval")
        with self.assertRaisesRegex(AtipSpecError, "No decision is pending"):
            self.person("approve", key=packet["task_id"], approver="alice")

    def test_b_d5_cancelling_a_pending_decision_is_the_persons_decision(self):
        self.send("turn.started", goal="Ship the billing service")
        self.edit()
        self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "kubectl apply -f billing.yaml"},
                  tool_use_id="deploy-cancel", permission_mode="bypassPermissions")
        (task,) = self.command("tasks")
        self.assertEqual(task["status"], "waiting_approval")
        # From an agent, or without a terminal: refused, nothing recorded.
        with self.assertRaisesRegex(AtipSpecError, "interactive terminal"):
            self.command("cancel", key=task["id"])
        self.assertEqual(self.command("approvals"), [])
        self.person("cancel", key=task["id"], reason="not this week")
        (record,) = self.command("approvals")
        self.assertEqual(record["decision"], "cancelled")
        self.assertNotIn(record["approver"], ("claude", "codex", "abc", "claude:abc"))
        # Work no one is deciding on can still be abandoned by whoever started it.
        packet = self.command("begin", goal="Tidy area", files=[AREA])
        self.assertEqual(self.command("cancel", key=packet["task_id"])["status"], "cancelled")


class KnowledgeProposalTests(Hooks):
    """Audit A-D3 and the self-escalation path it exposed."""

    def owner(self, entity_id):
        row = next(s for s in self.command("context", goal=entity_id, refs=[entity_id])["sources"] if s["id"] == entity_id)
        return row["owner"]

    def test_editing_the_sources_of_the_controls_needs_a_person_first(self):
        self.entity("guard", "policy", rules=[{"path": "secrets/*", "level": "FORBIDDEN"}])
        self.command("index")
        policy_file = self.owner("mem:guard").split(":", 2)[2]
        for index, target in enumerate((".atipspec/workspace.json", policy_file, ".claude/settings.json")):
            with self.subTest(target=target):
                session = f"gov-{index}"
                self.send("turn.started", session, goal="Relax the rules")
                reply = self.hook("PreToolUse", session, tool_name="Edit", tool_input={"file_path": target},
                                  tool_use_id=f"gov-{index}", permission_mode="bypassPermissions")
                self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny", target)
                task = next(t for t in self.command("tasks") if t["session"] == session)
                if target == ".atipspec/workspace.json":
                    # Not an indexed source: an agent cannot edit it at all.
                    self.assertIn("unindexed-scope", task["reason"])
                else:
                    self.assertEqual((task["status"], task["risk"]), ("waiting_approval", "CRITICAL"))

    def test_a_d3_an_undecided_knowledge_change_is_proposed_not_current(self):
        self.entity("users", text="Users have two permissions: read, write")
        self.command("index")
        memory = self.owner("mem:users")
        self.send("turn.started", "mem", goal="Add the admin permission")
        reply = self.edit("mem", file=memory, content=(self.root / memory.split(":", 2)[2]).read_text(encoding="utf-8")
                          .replace("read, write", "read, write, admin"))
        self.assertFalse(reply["blocked"], reply)  # HIGH: prepared, decided before integration
        frame = self.command("context", goal="users permissions", refs=["mem:users"])
        (source,) = [s for s in frame["sources"] if s["id"] == "mem:users"]
        self.assertTrue(source["state"].startswith("proposed by task"), source)
        self.assertNotIn("mem:users", frame["sections"]["direct"])
        self.assertTrue(any("shown as proposed" in limit for limit in frame["limits"]))

    def test_a_d2_a_declared_replacement_is_never_served_as_current(self):
        self.entity("identity", "decision", text="Identity provider: Keycloak")
        self.entity("entra", "decision", text="Identity provider: Entra ID",
                    links=[{"type": "supersedes", "to": "mem:identity"}])
        index = self.command("index")
        self.assertIn("mem:entra: supersedes mem:identity, which is still marked current", index["issues"])
        frame = self.command("context", goal="identity provider", refs=["mem:identity", "mem:entra"])
        current = {s["id"] for s in frame["sources"] if s["state"] == "current"}
        self.assertIn("mem:entra", current)
        self.assertNotIn("mem:identity", current)
        self.assertTrue(any("mem:identity is superseded by mem:entra" in limit for limit in frame["limits"]))
        self.assertNotEqual(self.command("verify")["result"], "passed")


class CheckBasisTests(Hooks):
    def test_every_check_says_whether_it_is_deterministic_heuristic_or_human(self):
        packet = self.command("begin", goal="Tidy area", files=[AREA])
        self.write("area.py", "x = 2")
        receipt = self.command("finish", key=packet["execution"])
        basis = {c["name"]: c["basis"] for c in receipt["quality"]}
        self.assertEqual(basis["objective"], "human")
        self.assertEqual(basis["risk"], "human")
        self.assertEqual(basis["scope"], "deterministic")
        self.assertEqual(basis["index consistency"], "deterministic")
        self.assertTrue(set(basis.values()) <= {"deterministic", "heuristic", "human"})


class AcceptanceStrengthTests(Hooks):
    """Scenarios the release audit found thinly evidenced, now checked through the hook entry point."""

    def person(self, op, **args):
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            return self.command(op, interactive=True, **args)

    def test_at59_secrets_never_reach_any_stored_byte_or_view(self):
        from atipspec.harness import dashboard

        secrets = ("hunter2-NEVER-STORED", "ghp_abcdefghijklmnopqrstuvwxyz0123", "AKIAABCDEFGHIJKLMNOP")
        self.hook("UserPromptSubmit", prompt=f"Use password={secrets[0]} to fix login", turn_id="s1")
        self.hook("PreToolUse", tool_name="Bash", tool_use_id="sec-1",
                  tool_input={"command": f"curl -H 'Authorization: token {secrets[1]}' https://example.invalid"})
        self.hook("PreToolUse", tool_name="Bash", tool_use_id="sec-2",
                  tool_input={"command": f"export AWS_ACCESS_KEY_ID={secrets[2]}"})
        self.edit(content="x = 2")
        stored = b"".join(p.read_bytes() for p in (self.root / ".atipspec").rglob("*") if p.is_file())
        (task,) = self.command("tasks")
        views = json.dumps([dashboard.query(self.root, "/task", {"id": [task["id"]]}), self.command("tasks"),
                            self.command("events", limit=500), self.command("status")], default=str)
        for secret in secrets:
            self.assertNotIn(secret.encode(), stored, secret)
            self.assertNotIn(secret, views, secret)

    def test_at28_another_file_or_a_higher_risk_needs_a_new_decision(self):
        rates = "file:root:billing/rates.py"
        self.entity("guard", "policy", rules=[{"path": "billing/*", "level": "CRITICAL"}])
        self.write("billing/rates.py", "RATE = 1\n")
        self.write("billing/fees.py", "FEE = 1\n")
        self.command("index")
        self.send("turn.started", goal="Raise the rate")
        task = self.command("show", key=self.edit(file=rates, content="RATE = 2\n")["task_id"])
        self.person("approve", key=task["id"], approver="alice")
        self.assertFalse(self.edit(file=rates, content="RATE = 3\n")["blocked"])  # minor change, same decision
        other = self.edit(file="file:root:billing/fees.py", content="FEE = 2\n")
        self.assertTrue(other["blocked"])  # another file: a new decision
        self.assertEqual(self.command("show", key=task["id"])["status"], "waiting_approval")

    def test_at31_an_unknown_tool_is_treated_conservatively(self):
        self.send("turn.started", goal="Tidy the area module")
        reply = self.hook("PreToolUse", tool_name="brand_new_tool", tool_use_id="unknown-1",
                          tool_input={"file_path": "area.py"})
        self.assertNotIn("deny", json.dumps(reply))
        self.write("area.py", "x = 2")
        self.hook("PostToolUse", tool_name="brand_new_tool", tool_use_id="unknown-1", tool_input={"file_path": "area.py"})
        (task,) = self.command("tasks")
        self.assertIn(task["risk"], ("MODERATE", "HIGH"))
        receipt = self.command("finish", key=task["execution"])
        self.assertNotEqual(receipt["result"], "passed")  # unknown effect: tests are required

    def test_at41_two_clients_on_different_files_both_finish(self):
        self.write("other.py", "y = 1")
        self.command("index")
        self.hook("UserPromptSubmit", "one", prompt="Tidy the area module", turn_id="a")
        self.hook("UserPromptSubmit", "two", "codex", prompt="Tidy the other module", turn_id="b")
        self.edit("one", content="x = 2")
        self.edit("two", file="file:root:other.py", content="y = 2", name="codex")
        for session in ("one", "two"):
            (task,) = [t for t in self.command("tasks") if t["session"] == session]
            receipt = self.command("finish", key=task["execution"])
            self.assertEqual(receipt["result"], "passed", (session, receipt["failures"]))


class KnowledgeKindsTests(Hooks):
    """EP-04: the entities the directive lists, and approved, observed, inferred, proposed and obsolete told apart."""

    def test_business_rules_acceptance_criteria_risks_and_inferred_knowledge(self):
        for kind in ("business_rule", "acceptance_criterion", "risk"):
            self.entity(f"sample-{kind}", kind, text=f"Invoices round to cents ({kind})")
        self.entity("guess", "requirement", text="Invoices probably round half up", state="inferred")
        self.command("index")
        frame = self.command("context", goal="invoices round cents",
                             refs=["mem:sample-business_rule", "mem:sample-acceptance_criterion", "mem:sample-risk",
                                   "mem:guess"])
        states = {s["id"]: (s["state"], s["section"]) for s in frame["sources"]}
        for kind in ("business_rule", "acceptance_criterion", "risk"):
            self.assertEqual(states[f"mem:sample-{kind}"][0], "current")
        self.assertEqual(states["mem:guess"], ("inferred", "expandable"))


class LateEventTests(Hooks):
    def test_b_d6_a_late_post_action_after_stop_does_not_reopen_the_task(self):
        call = {"tool_name": "Edit", "tool_input": {"file_path": "area.py"}, "tool_use_id": "late-1"}
        self.hook("UserPromptSubmit", prompt="Tidy the area module", turn_id="t")
        self.hook("PreToolUse", **call)
        self.write("area.py", "x = 2")
        self.hook("Stop", turn_id="t")
        (task,) = self.command("tasks")
        self.assertEqual(task["status"], "implemented")
        self.hook("PostToolUse", **call)  # arrives after Stop
        self.assertEqual(self.command("show", key=task["id"])["status"], "implemented")


class PrivacyTests(Hooks):
    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_p8_operational_state_is_readable_by_its_owner_only(self):
        self.hook("UserPromptSubmit", prompt="Tidy the area module", turn_id="p8")
        self.edit(content="x = 2")
        for name in ("index.db", "state.db", "state.db-wal", "index.db-wal"):
            path = self.root / ".atipspec" / name
            if path.exists():
                self.assertEqual(oct(path.stat().st_mode & 0o777), oct(0o600), name)
        for folder in ("state", "tmp"):
            path = self.root / ".atipspec" / folder
            if path.exists():
                self.assertEqual(path.stat().st_mode & 0o077, 0, folder)
        records = [p for p in (self.root / ".atipspec/state").rglob("*") if p.is_file()]
        self.assertTrue(records)
        self.assertTrue(all(p.stat().st_mode & 0o077 == 0 for p in records))


class ReportProvenanceTests(Hooks):
    """P6: an old report with a refreshed file date, or one reused across a change, is not fresh."""

    def finish_with(self, report_text, *, mtime_after_change=True, run_offset=0):
        import time
        from datetime import datetime, timedelta

        packet = self.command("begin", goal="Tidy area", files=[AREA], criteria=["test_area"])
        self.write("area.py", "x = 2")
        run = (datetime.now().astimezone() + timedelta(seconds=run_offset)).isoformat()
        report = self.write(".atipspec/tmp/junit.xml", report_text.replace("{run}", run))
        if mtime_after_change:
            later = time.time_ns() + 2_000_000_000
            os.utime(report, ns=(later, later))  # `touch`: the file looks newer than the change
        return self.command("finish", key=packet["execution"], reports=[".atipspec/tmp/junit.xml"])

    def test_p6_a_touched_report_with_an_old_run_time_is_stale(self):
        receipt = self.finish_with('<testsuite timestamp="{run}"><testcase name="test_area"/></testsuite>',
                                   run_offset=-3600)
        freshness = next(c for c in receipt["quality"] if c["name"] == "report freshness")
        self.assertEqual(freshness["status"], "FAILED")
        self.assertNotEqual(receipt["result"], "passed")

    def test_p6_a_fresh_report_passes_and_is_labelled_reported_not_proven(self):
        receipt = self.finish_with('<testsuite timestamp="{run}"><testcase name="test_area"/></testsuite>',
                                   run_offset=5)
        self.assertEqual(receipt["result"], "passed", receipt["failures"])
        (task,) = self.command("tasks")
        self.assertEqual(task["assurance"], "reported")
        self.assertIn("no authenticated test provenance", receipt["assurance"])

    def test_p6_an_identical_report_reused_across_a_change_is_not_accepted_as_fresh(self):
        text = '<testsuite><testcase name="test_area"/></testsuite>'
        first = self.finish_with(text)
        self.assertEqual(first["result"], "passed", first["failures"])
        packet = self.command("begin", goal="Tidy area again", files=[AREA], criteria=["test_area"])
        self.write("area.py", "x = 3")
        report = self.write(".atipspec/tmp/junit.xml", text)  # same bytes, new file date
        import time

        later = time.time_ns() + 2_000_000_000
        os.utime(report, ns=(later, later))
        second = self.command("finish", key=packet["execution"], reports=[".atipspec/tmp/junit.xml"])
        freshness = next(c for c in second["quality"] if c["name"] == "report freshness")
        self.assertEqual(freshness["status"], "UNKNOWN")
        self.assertNotEqual(second["result"], "passed")


class TaskIdentityTests(Hooks):
    """P7: one objective per task where the evidence allows it, without invented certainty."""

    def prompt(self, text, session="p7", **fields):
        return self.hook("UserPromptSubmit", session, prompt=text, **fields)

    def edit_via_hook(self, path, content, session="p7", call=None):
        call = call or f"{session}-{path}-{len(content)}"
        self.hook("PreToolUse", session, tool_name="Edit", tool_input={"file_path": path}, tool_use_id=call)
        self.write(path, content)
        self.hook("PostToolUse", session, tool_name="Edit", tool_input={"file_path": path}, tool_use_id=call)

    def session_tasks(self, session="p7"):
        return [t for t in self.command("tasks") if t["session"] == session]

    def test_a_prompt_repeated_without_turn_id_is_one_submission(self):
        self.prompt("Tidy the area module")
        self.edit_via_hook("area.py", "x = 2")
        self.prompt("Tidy the area module")  # the same delivery again, no turn ID
        (task,) = self.session_tasks()
        self.assertEqual(task["turns"], 1)
        duplicates = [e for e in self.command("events", limit=500) if e["topic"] == "event.duplicate"]
        self.assertEqual(duplicates[-1]["confidence"], "INFERRED")
        self.prompt("Now rename the variable")  # a different request is a new turn
        self.assertEqual(self.session_tasks()[0]["turns"], 2)

    def test_what_tells_that_it_came_twice_is_the_time_between_both(self):
        """And not the second of the clock at which the first one came."""
        for second in (0, 4, 9):
            for after, turns in ((1, 1), (9, 1), (11, 2)):
                with self.subTest(second=second, after=after):
                    session = f"clock-{second}-{after}"
                    for at in (second, second + after):
                        with patch("atipspec.harness.lifecycle.timestamp", lambda at=at: f"2027-01-02T10:00:{at:02}.000000Z"):
                            self.prompt("yes", session)
                    (agent,) = [a for a in self.command("agents") if a["session"] == session]
                    self.assertEqual(agent["turns"], turns)

    def test_an_unrelated_request_after_completed_work_gets_its_own_task(self):
        self.write("other.py", "y = 1\n")
        self.command("index")
        self.prompt("Tidy the area module", turn_id="t1")
        self.edit_via_hook("area.py", "x = 2")
        self.hook("Stop", "p7", turn_id="t1")
        self.prompt("Fix the other module", turn_id="t2")
        self.edit_via_hook("other.py", "y = 2\n")
        tasks = {t["goal"]: t for t in self.session_tasks()}
        self.assertEqual(set(tasks), {"Tidy the area module", "Fix the other module"})
        self.assertEqual(tasks["Tidy the area module"]["status"], "implemented")
        self.assertEqual(tasks["Tidy the area module"]["files"], ["file:root:area.py"])
        split = [e for e in self.command("events", limit=500) if e["topic"] == "task.split"]
        self.assertEqual(split[-1]["confidence"], "INFERRED")

    def test_a_clarification_or_a_related_file_stays_in_the_same_task(self):
        self.write("helper.py", "from area import x\n")
        self.command("index")
        self.prompt("Tidy the area module", turn_id="t1")
        self.edit_via_hook("area.py", "x = 2")
        self.hook("Stop", "p7", turn_id="t1")
        self.prompt("Also keep the old value in a comment", turn_id="t2")
        self.edit_via_hook("area.py", "x = 2  # was 1")
        self.hook("Stop", "p7", turn_id="t2")
        self.prompt("And update its caller", turn_id="t3")
        self.edit_via_hook("helper.py", "from area import x\nprint(x)\n")  # imports area: related
        (task,) = self.session_tasks()
        self.assertEqual(sorted(task["files"]), ["file:root:area.py", "file:root:helper.py"])


class WasteDetectionTests(Hooks):
    """EP-13: loops, redundant queries, unnecessary retrievals and repeated indexing are detected."""

    def counters(self):
        from atipspec.harness.store import connect
        from atipspec.harness.usage import accounting

        with connect(self.ws) as db:
            return accounting(db)["redundant"]

    def test_loops_redundant_queries_retrievals_and_reindexing(self):
        import time

        from atipspec.harness import mcp

        self.entity("users", text="Users have two permissions: read and write")
        self.command("index")
        # The same request three times while nothing changes: a suspected loop.
        self.send("turn.started", "w", goal="Tidy the area module")
        self.edit("w", content="x = 2")
        for n in range(3):
            self.send("pre_action", "w", files=[AREA], request="same-request")
        self.assertEqual(self.counters()["loops"], 1)
        # The same MCP query twice on an unchanged workspace.
        mcp.call(self.root, "search", {"query": "permissions"})
        mcp.call(self.root, "search", {"query": "permissions"})
        self.assertGreaterEqual(self.counters()["redundant_queries"], 1)
        # A second prompt about the same thing: retrieved again, nothing new to deliver.
        self.hook("UserPromptSubmit", "r", prompt="Explain the users permissions", turn_id="r1")
        self.hook("UserPromptSubmit", "r", prompt="Explain the users permissions again", turn_id="r2")
        self.assertGreaterEqual(self.counters()["unnecessary_retrievals"], 1)
        # A file touched without changing its content is read again for nothing.
        path = self.root / "area.py"
        later = time.time_ns() + 3_000_000_000
        os.utime(path, ns=(later, later))
        self.command("index")
        self.assertGreaterEqual(self.counters()["repeated_indexing"], 1)


class ContextExplanationTests(Hooks):
    def test_every_retrieved_entry_says_why_it_is_there(self):
        self.entity("users", text="Users have two permissions: read and write")
        self.entity("guard", "policy", rules=[{"level": "LOW"}])
        self.command("index")
        frame = self.command("context", goal="users permissions", refs=["mem:users"])
        self.assertTrue(frame["sources"])
        for source in frame["sources"]:
            self.assertTrue(source["why"], source)
