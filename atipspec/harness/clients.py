"""Project-only provider contracts and optional, isolated CLI version probes."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from .workspace import Workspace, local, require


class State(StrEnum):
    SUPPORTED = "SUPPORTED"
    UNSUPPORTED = "UNSUPPORTED"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Detection:
    available: bool
    version: str | None
    hooks: State


def executable():
    """Absolute path of this installation's CLI, so a client started outside the virtual
    environment still reaches it. Falls back to the bare name when none is found."""
    script = Path(sys.argv[0]) if sys.argv and sys.argv[0] else None
    if script and script.name in ("atipspec", "atipspec.exe") and script.is_file():
        return str(script.resolve())
    found = shutil.which("atipspec")
    return str(Path(found).resolve()) if found else "atipspec"


def launch(_ws):
    """MCP server arguments. No --root: the server finds the workspace from the directory the client
    starts it in, so a committed configuration holds no path of this machine."""
    return ["workspace", "mcp"]


def launch_before(ws):
    """Arguments written by 0.4.0rc1 and earlier, recognised only to upgrade them exactly."""
    return ["workspace", "--root", str(ws.root), "mcp"]


def portable_executable():
    """`atipspec` when the one on PATH is this installation (portable across machines); otherwise
    this installation's absolute path, which only works here."""
    running, found = executable(), shutil.which("atipspec")
    return "atipspec" if found and Path(found).resolve() == Path(running).resolve() else running


class ClaudeCode:
    name = "claude"
    # Conservative baseline for command hooks with onFailure=block.
    minimum: tuple[int, int, int] = (2, 1, 295)
    mcp_file = ".mcp.json"
    hooks_file = ".claude/settings.json"
    skill_file = ".claude/skills/atipspec-work/SKILL.md"
    instruction_file = "CLAUDE.md"
    rules_file = None
    rules = ""

    def configuration(self, ws, *, command=None, args=None):
        return {"mcpServers": {"atipspec": {"command": command or portable_executable(),
                                            "args": args if args is not None else launch(ws)}}}


class Codex:
    name = "codex"
    # PreToolUse uses onFailure "block" (fail closed when the hook cannot run), supported for
    # synchronous command hooks from Codex 0.173.0 (openai/codex rust-v0.173.0, #62831). Every
    # event and field AtipSpec reads exists from 0.164.0 (PostModelRequest, #55144).
    minimum: tuple[int, int, int] = (0, 173, 0)
    mcp_file = ".codex/config.toml"
    hooks_file = ".codex/hooks.json"
    skill_file = ".agents/skills/atipspec-work/SKILL.md"
    instruction_file = "AGENTS.md"
    # Rules that make the client ask a person about the approval command, when its hooks cannot.
    # Codex reads the rules of a trusted project when it starts; the strictest rule that matches wins.
    rules_file = ".codex/rules/atipspec.rules"
    rules = "# atipspec:rules (written by atipspec connect codex, removed by atipspec disconnect codex)\n" + "".join(
        f"""prefix_rule(
    pattern = [{", ".join(json.dumps(word) for word in words)}],
    decision = "prompt",
    justification = "A person approves this AtipSpec task here. Read the decision AtipSpec shows before you allow it.",
    match = [{json.dumps(" ".join(words))}, {json.dumps(" ".join(words) + " 0123456789ab")}],
    not_match = ["atipspec tasks", "atipspec task show 0123456789ab"],
)
""" for words in (("atipspec", "approve"), ("atipspec", "task", "approve")))

    def configuration(self, ws, *, command=None, args=None):
        return (
            "[mcp_servers.atipspec]\ncommand = "
            + json.dumps(command or portable_executable(), ensure_ascii=False)
            + "\nargs = "
            + json.dumps(args if args is not None else launch(ws), ensure_ascii=False)
            + "\n"
        )


CLIENTS: dict[str, ClaudeCode | Codex] = {"claude": ClaudeCode(), "codex": Codex()}


def _version(ws, executable):
    """Only invoked by --probe. Do not pass real homes, CLI configuration or tokens."""
    tmp = local(ws.root, ".atipspec/tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp) as folder:
        env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR") if k in os.environ}
        env |= dict.fromkeys((
            "HOME",
            "USERPROFILE",
            "TMP",
            "TEMP",
            "TMPDIR",
            "XDG_CACHE_HOME",
            "CODEX_HOME",
            "CLAUDE_CONFIG_DIR",
        ), folder)
        result = subprocess.run(
            [executable, "--version"],
            env=env,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=5,
            check=False,
        )
        if result.returncode == 0:
            match = re.fullmatch(
                r"(?:codex-cli\s+|claude\s+)?v?(\d+\.\d+\.\d+)(?:\s+\(Claude Code\))?",
                result.stdout.decode("utf-8").strip(),
                re.IGNORECASE,
            )
            if match:
                return match[1]
    return None


def detect(ws: Workspace, client: ClaudeCode | Codex, probe=False) -> Detection:
    executable = shutil.which(client.name)
    if not executable:
        return Detection(False, None, State.UNAVAILABLE)
    version = None
    if probe and not Path(executable).resolve().is_relative_to(ws.root):
        with suppress(OSError, ValueError, subprocess.TimeoutExpired):
            version = _version(ws, str(Path(executable).absolute()))
    if not version:
        return Detection(True, None, State.UNKNOWN)
    supported = os.name == "posix" and tuple(map(int, version.split("."))) >= client.minimum
    return Detection(True, version, State.SUPPORTED if supported else State.UNSUPPORTED)


# What a client offers through its hooks.
OBSERVED = ("hooks", "execution_events", "session_observation", "turn_observation", "interrupt_observation",
            "delegation_observation", "tool_blocking")


def capability_states(detected: Detection, *, mcp: bool, hooks: bool, instructions: bool, name: str = "",
                      rules: bool = False):
    """Per-provider capability matrix. Only documented events and fields are claimed."""

    def configured(ready: bool, support: State):
        if not detected.available:
            return State.UNAVAILABLE
        if support == State.UNSUPPORTED:
            return support
        return support if ready else State.NOT_CONFIGURED

    # An unrecognized older version is not evidence that MCP itself is missing.
    base = State.SUPPORTED if detected.hooks == State.SUPPORTED else State.UNKNOWN
    tools = configured(mcp, base)
    native = configured(hooks, detected.hooks)
    # What this adapter never offers, or nothing at all when the client is not installed.
    absent = State.UNSUPPORTED if detected.available else State.UNAVAILABLE
    return {
        "mcp": tools,
        "tools": tools,
        "instructions": configured(instructions, base),
        **dict.fromkeys(OBSERVED, native),
        "context_transfer": tools,
        # Provider-reported token usage: Codex PostModelRequest.token_usage; Claude Code reports none to hooks.
        "usage": native if name == "codex" else absent,
        **dict.fromkeys(("cost", "approvals", "subagents", "cancellation"), absent),
        # The person decides inside the client: Claude Code shows its own permission prompt for "ask";
        # Codex does not support "ask" in hooks and asks by its own rules, an experimental feature.
        "conversational_decisions": native if name == "claude" or rules else absent,
        "workspace_approvals": State.SUPPORTED if detected.available else State.UNAVAILABLE,
    }


LEGACY_CAPABILITIES = ("tools", "mcp", "hooks", "session_observation", "execution_events", "subagents", "cancellation",
                       "usage", "approvals", "context_transfer")


def describe(ws: Workspace, name: str):
    from .integrations import connect_project

    require(name in CLIENTS, "Unknown coding client")
    client = CLIENTS[name]
    detected = connect_project(ws, name, check=True)
    return {
        "client": client.name,
        "config": client.configuration(ws),
        # Keep the original API describing AtipSpec's MCP interface for existing consumers.
        "capabilities": {key: key in ("tools", "mcp", "context_transfer") for key in LEGACY_CAPABILITIES},
        "scope": "Legacy MCP interface. See states for local configuration. Client trust is external.",
        "states": detected["states"],
        "available": detected["available"],
        "limitations": detected["limitations"],
    }
