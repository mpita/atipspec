"""Synthetic project files and official hook envelopes. Never launch either CLI."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.errors import AtipSpecError
from atipspec.harness import clients, integrations
from atipspec.harness.hooks import EVENTS, STAGES, handle_hook
from atipspec.harness.integrations import connect_project
from atipspec.harness.workspace import Workspace, atomic
from tests.enterprise_workspace import workspace_temp


class Project(unittest.TestCase):
    def setUp(self):
        tmp = workspace_temp()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "Workspace 'Prueba' & más"
        self.root.mkdir()
        self.ws = Workspace.initialize(self.root)
        self.which = self.enterContext(patch.object(clients.shutil, "which", return_value=None))

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}


class ProviderTests(Project):
    def test_absent_provider_fallback_dry_run_check_and_upgrade(self):
        before = self.snapshot()
        for name, client in clients.CLIENTS.items():
            with self.subTest(name=name):
                plan = connect_project(self.ws, name, dry_run=True)
                self.assertEqual(plan["states"]["hooks"], "UNAVAILABLE")
                self.assertEqual(plan["changes"], [client.mcp_file, client.instruction_file])
                self.assertFalse(plan["applied"])
                self.assertFalse(connect_project(self.ws, name, check=True)["ok"])
                self.assertEqual(before, self.snapshot())
                installed = connect_project(self.ws, name, project=True)
                self.assertTrue(installed["configured"])
                self.assertFalse(installed["hooks_configured"])
                self.assertTrue(connect_project(self.ws, name, check=True)["ok"])
                self.assertEqual(connect_project(self.ws, name)["changes"], [])
                detected = clients.Detection(True, "3.0.0", clients.State.SUPPORTED)
                with patch.object(integrations, "detect", return_value=detected):
                    report = connect_project(self.ws, name, check=True, probe=True)
                    self.assertEqual(report["states"]["hooks"], "NOT_CONFIGURED")
                    self.assertFalse(report["ok"])
                    self.assertEqual(connect_project(self.ws, name, probe=True)["changes"], [client.hooks_file])
                connect_project(self.ws, name, disconnect=True)
                self.assertEqual(before, self.snapshot())

    def test_only_explicit_probe_outside_project_version_and_environment(self):
        self.which.return_value = str(self.root / "claude")
        with patch.object(clients.subprocess, "run") as run:
            self.assertIsNone(clients.detect(self.ws, clients.ClaudeCode(), probe=True).version)
            self.which.return_value = str(self.root.parent / "synthetic-client")
            self.assertEqual(clients.detect(self.ws, clients.ClaudeCode()).hooks, "UNKNOWN")
            run.assert_not_called()
            for client, version, expected in (
                (clients.ClaudeCode(), b"2.1.295 (Claude Code)\n", "SUPPORTED"),
                (clients.ClaudeCode(), b"2.1.294 (Claude Code)\n", "UNSUPPORTED"),
                (clients.Codex(), b"codex-cli 0.173.0", "SUPPORTED"),
                (clients.Codex(), b"codex-cli 0.100.0", "UNSUPPORTED"),
                (clients.Codex(), b"codex-cli 0.173.0-beta.1", "UNKNOWN"),
                (clients.Codex(), b"unexpected", "UNKNOWN"),
            ):
                run.return_value = subprocess.CompletedProcess([], 0, stdout=version)
                result = clients.detect(self.ws, client, probe=True)
                if os.name != "posix" and expected == "SUPPORTED":
                    expected = "UNSUPPORTED"
                self.assertEqual(result.hooks, expected)
                self.assertEqual(run.call_args.args[0], [self.which.return_value, "--version"])
                env = run.call_args.kwargs["env"]
                self.assertEqual(env["CODEX_HOME"], env["CLAUDE_CONFIG_DIR"])
                self.assertTrue(Path(env["HOME"]).is_relative_to(self.root))
                self.assertNotIn("OPENAI_API_KEY", env)
                self.assertNotIn("ANTHROPIC_API_KEY", env)
            run.side_effect = subprocess.TimeoutExpired("synthetic-client", 5)
            self.assertEqual(clients.detect(self.ws, clients.Codex(), probe=True).hooks, "UNKNOWN")

    def test_existing_settings_preserved_and_round_trip_byte_exact(self):
        supported = clients.Detection(True, "3.1.0", clients.State.SUPPORTED)
        for name, client in clients.CLIENTS.items():
            with self.subTest(name=name), patch.object(integrations, "detect", return_value=supported):
                original = (
                    '  {"mcpServers": {"other": {"command": "custom", "env": {"TOKEN": "private-fixture"}} }}\r\n'
                    if name == "claude"
                    else '[mcp_servers.other]\r\ncommand = "custom" # preserve comment\r\nenv = {TOKEN="private-fixture"}'
                )
                settings = self.write(client.mcp_file, original)
                instructions = self.write(client.instruction_file, "# Instrucciones originales 🧪")
                existing = {"matcher": "Bash", "hooks": [{"type": "command", "command": "check-other"}]}
                hooks = self.write(
                    client.hooks_file,
                    json.dumps({"hooks": {"PreToolUse": [existing], "Stop": []}}, indent=4),
                )
                before = self.snapshot()
                report = connect_project(self.ws, name, probe=True)
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["states"]["hooks"], "SUPPORTED")
                self.assertEqual(report["states"]["approvals"], "UNSUPPORTED")
                self.assertIn("🧪", instructions.read_text(encoding="utf-8"))
                self.assertIn("private-fixture", settings.read_text(encoding="utf-8"))
                if name == "codex":
                    self.assertIn("# preserve comment", settings.read_text(encoding="utf-8"))
                    servers = tomllib.loads(settings.read_text(encoding="utf-8"))["mcp_servers"]
                else:
                    servers = json.loads(settings.read_text(encoding="utf-8"))["mcpServers"]
                self.assertEqual(servers["other"]["command"], "custom")
                # No path of this machine: the server finds the workspace from its directory.
                self.assertEqual(servers["atipspec"]["args"], ["workspace", "mcp"])
                self.assertNotIn(str(self.root), settings.read_text(encoding="utf-8") + hooks.read_text(encoding="utf-8"))
                groups = json.loads(hooks.read_text(encoding="utf-8"))["hooks"]
                self.assertEqual(set(groups), set(EVENTS[name]))
                self.assertEqual(groups["PreToolUse"][0], existing)
                for event, groups_for_event in groups.items():
                    handler = groups_for_event[-1]["hooks"][0]
                    command = shlex.split(handler["command"])
                    # `atipspec` when it is this installation on PATH; otherwise this installation's path.
                    self.assertEqual(command[0], clients.portable_executable())
                    self.assertEqual(command[1:], ["hook", name])
                    if event == "PreToolUse":
                        # Fail closed in both clients (Codex supports it from 0.173.0).
                        self.assertEqual(handler.get("onFailure"), "block")
                    # Codex caps SessionEnd and Interrupt hooks at 3 seconds.
                    expected = 3 if name == "codex" and event in ("SessionEnd", "Interrupt") else 30
                    self.assertEqual(handler["timeout"], expected)
                receipt = self.root / f".atipspec/state/integrations/{name}.json"
                self.assertNotIn("private-fixture", receipt.read_text(encoding="utf-8") + str(report))
                self.assertEqual(connect_project(self.ws, name, probe=True)["changes"], [])
                self.assertTrue(connect_project(self.ws, name, check=True)["hooks_configured"])
                self.assertTrue(connect_project(self.ws, name, disconnect=True)["ok"])
                self.assertEqual(before, self.snapshot())

    def test_conflicts_no_partial_install_and_no_rewriting_edited_file(self):
        for text in ('{"mcpServers":{"atipspec":{"command":"another"}}}', '{"a":1,"a":2}', "{"):
            self.write(".mcp.json", text)
            before = self.snapshot()
            self.assertEqual(connect_project(self.ws, "claude")["conflicts"], [".mcp.json"])
            self.assertEqual(self.snapshot(), before)
        self.write(".codex/config.toml", "invalid TOML")
        self.assertEqual(connect_project(self.ws, "codex")["conflicts"], [".codex/config.toml"])
        self.write(".codex/config.toml", "# custom config")
        self.assertTrue(connect_project(self.ws, "codex")["applied"])
        self.write("AGENTS.md", "# My new instructions")
        before = self.snapshot()
        report = connect_project(self.ws, "codex", disconnect=True)
        self.assertEqual(report["conflicts"], ["AGENTS.md"])
        self.assertFalse(report["applied"])
        self.assertEqual(before, self.snapshot())

    def test_disable_flags_are_respected(self):
        detected = clients.Detection(True, "3.0.0", clients.State.SUPPORTED)
        self.write(".claude/settings.json", '{"disableAllHooks":true}')
        self.write(".codex/config.toml", "[features]\nhooks = false\n")
        with patch.object(integrations, "detect", return_value=detected):
            for name in clients.CLIENTS:
                report = connect_project(self.ws, name, probe=True)
                self.assertEqual(report["states"]["hooks"], "UNAVAILABLE")
                self.assertTrue(report["configured"])
                self.assertFalse(report["hooks_configured"])

    def test_refuse_linked_files_and_personal_home(self):
        target = self.write("other.txt", "do not edit")
        (self.root / ".mcp.json").hardlink_to(target)
        self.assertEqual(connect_project(self.ws, "claude")["conflicts"], [".mcp.json"])
        (self.root / ".codex").symlink_to(self.root, target_is_directory=True)
        self.assertFalse(connect_project(self.ws, "codex")["applied"])
        self.assertEqual(target.read_text(encoding="utf-8"), "do not edit")
        with patch.object(Path, "home", return_value=self.root), self.assertRaises(AtipSpecError):
            connect_project(self.ws, "codex")

    def test_interrupted_install_rolls_back(self):
        self.write(".mcp.json", "{}")
        before = self.snapshot()

        def fail_receipt(path, data):
            if path.name == "claude.json":
                raise OSError("fixture install failure")
            atomic(path, data)

        with patch.object(integrations, "atomic", side_effect=fail_receipt), self.assertRaises(OSError):
            connect_project(self.ws, "claude")
        self.assertEqual(before, self.snapshot())


class HookTests(Project):
    def setUp(self):
        super().setUp()
        self.dispatch = self.enterContext(patch("atipspec.harness.lifecycle.handle_event"))
        self.dispatch.return_value = {"blocked": False, "reason": None, "text": "safe context"}

    def hook(self, event, name="claude", **fields):
        payload = {"session_id": "workspace-01", "hook_event_name": event, "cwd": str(self.root), **fields}
        return handle_hook(self.ws, name, payload)

    def test_lifecycle_and_minimal_redacted_goal(self):
        for event in EVENTS["claude"]:
            stage = STAGES[event]
            reply = self.hook(
                event,
                prompt="Add users api_key=FAKE\nprivate notes",
                transcript_path="never open",
                turn_id="event-1",
                tool_name="Edit",
                tool_use_id="tool-1",
                tool_input={"file_path": "app.py", "new_string": "raw input"},
            )
            self.assertEqual(self.dispatch.call_args.args, (self.ws, "claude", stage, "workspace-01"))
            self.assertNotIn("permissionDecision", str(reply))
            if event in ("SessionEnd", "Stop", "Interrupt"):
                self.assertEqual(reply, {})
            else:
                self.assertEqual(reply["hookSpecificOutput"]["additionalContext"], "safe context")
            if event == "UserPromptSubmit":
                self.assertEqual(self.dispatch.call_args.kwargs["goal"], "Add users [redacted]")
            if event == "PreToolUse":
                self.assertEqual(self.dispatch.call_args.kwargs["files"], ["file:root:app.py"])
        calls = str(self.dispatch.call_args_list)
        for excluded in ("FAKE", "private notes", "never open", "raw input", "event-1", "tool-1"):
            self.assertNotIn(excluded, calls)

    def test_patch_paths_and_tool_correlation(self):
        self.write("api/file.py", "")
        self.ws = self.ws.register("api", "api", [], [], False, False)
        command = "*** Begin Patch\n*** Delete File: api/file.py\n*** Add File: other.py\n+pass\n*** End Patch"
        args = {"tool_name": "apply_patch", "tool_use_id": "turn-3", "tool_input": {"command": command}}
        self.hook("PreToolUse", "codex", **args)
        first = self.dispatch.call_args.kwargs
        self.assertEqual(first["files"], ["file:api:file.py", "file:root:other.py"])
        self.assertEqual(first["action"], "delete")
        self.hook("PreToolUse", "codex", **args)
        self.assertEqual(first["event_id"], self.dispatch.call_args.kwargs["event_id"])
        self.hook("PostToolUse", "codex", **args)
        self.assertNotEqual(first["event_id"], self.dispatch.call_args.kwargs["event_id"])
        self.assertEqual(first["request"], self.dispatch.call_args.kwargs["request"])

    def test_pre_action_denies_and_other_events_never_overrule_client(self):
        fields = {"tool_name": "Bash", "tool_input": {"command": "cat .env"}}
        self.dispatch.return_value = {"blocked": True, "reason": "forbidden", "text": ""}
        reply = self.hook("PreToolUse", **fields)
        self.assertEqual(self.dispatch.call_args.kwargs["factors"], ["credentials"])
        self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotIn("permissionDecision", str(self.hook("PostToolUse", **fields)))
        self.dispatch.side_effect = RuntimeError("sensitive exception")
        reply = self.hook("PreToolUse", **fields)
        self.assertNotIn("sensitive exception", str(reply))
        self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_missing_malformed_or_escaping_scope_never_reaches_lifecycle(self):
        for fields in (
            {"tool_name": "Edit", "tool_input": {"file_path": "../app.py"}},
            {"tool_name": "apply_patch", "tool_input": {"command": "no file paths"}},
            {"tool_name": "Bash", "tool_input": {}},
            {"tool_name": "Edit", "tool_input": {"file_path": "file.py"}, "cwd": str(self.root.parent)},
            {"session_id": ""},
        ):
            reply = self.hook("PreToolUse", "codex", **fields)
            self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")
        self.dispatch.assert_not_called()


class PortableConfigurationTests(unittest.TestCase):
    """EP-03: client files hold no path of this machine; earlier forms upgrade and undo exactly."""

    def setUp(self):
        import tempfile

        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name).resolve()
        self.ws = Workspace.initialize(self.root)

    def tearDown(self):
        self.folder.cleanup()

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and ".atipspec" not in p.parts}

    def test_files_written_by_0_4_0rc1_are_upgraded_and_removed_byte_for_byte(self):
        from atipspec.harness import integrations

        supported = clients.Detection(True, "9.9.9", clients.State.SUPPORTED)
        original_hooks = integrations._hooks
        (self.root / "CLAUDE.md").write_bytes(b"# Team notes\n")
        before = self.snapshot()

        def rc_hooks(ws, name, **kw):
            if kw:
                return original_hooks(ws, name, **kw)
            return original_hooks(ws, name, program=clients.executable(), rooted=True, blocking=("claude",))

        for name in ("claude", "codex"):
            with self.subTest(name=name), patch.object(integrations, "detect", return_value=supported):
                with patch.object(integrations, "_hooks", rc_hooks), \
                        patch.object(clients, "launch", clients.launch_before), \
                        patch.object(clients, "portable_executable", clients.executable):
                    self.assertTrue(connect_project(self.ws, name, probe=True)["ok"])
                # The root as the files spell it: JSON and TOML double a Windows path's backslashes.
                spelled = {str(self.root), str(self.root).replace("\\", "\\\\")}
                text = "".join(v.decode("utf-8") for v in self.snapshot().values())
                self.assertTrue(any(form in text for form in spelled), text)  # the old form names it
                upgraded = connect_project(self.ws, name, probe=True)
                self.assertTrue(upgraded["ok"], upgraded)
                self.assertTrue(upgraded["upgraded"])
                text = "".join(v.decode("utf-8") for v in self.snapshot().values())
                self.assertFalse([form for form in spelled if form in text], text)  # no path of this machine
                self.assertEqual(connect_project(self.ws, name, probe=True)["changes"], [])  # idempotent
                self.assertTrue(connect_project(self.ws, name, disconnect=True)["ok"])
                self.assertEqual(self.snapshot(), before)

    def test_hooks_and_mcp_find_the_workspace_from_a_subdirectory(self):
        from atipspec.harness.cli import _project

        (self.root / "src/deep").mkdir(parents=True)
        self.assertEqual(_project(str(self.root / "src/deep")), self.root)
