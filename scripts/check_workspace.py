"""Exercise the installed AtipSpec CLI and local HTTP/SSE using a disposable offline checkout."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

from tests.enterprise_workspace import enterprise, workspace_temp


def smoke(root: Path):
    cli = Path(sys.executable).parent / ("atipspec.exe" if os.name == "nt" else "atipspec")
    if not cli.is_file():
        raise SystemExit("Install AtipSpec in this virtual environment first")

    def run(*args, body="", expected=0):
        proc = subprocess.run(
            [cli, *args], cwd=root, input=body.encode(), timeout=20, capture_output=True, check=False
        )
        if proc.returncode != expected:
            raise RuntimeError(f"Unexpected exit {proc.returncode} for {args}: {proc.stderr[:500]!r}")
        return proc.stdout.decode("utf-8")

    def call(*args, **kw):
        return json.loads(run(*args, **kw))

    def require(condition, reason):
        if not condition:
            raise ValueError(reason)

    require(call("init", "--workspace")["index"]["files"] >= 18, "Initialization")
    require(call("doctor", "--json")["ok"], "Diagnostics")
    for client in ("claude", "codex"):
        require(not call("connect", client, "--project", "--dry-run", "--json")["applied"], "Dry run mutated configuration")
        require(call("connect", client, "--project", "--json")["configured"], "Project connection")
        require(call("connect", client, "--check", "--json")["ok"], "Connection check")
        require(call("connect", client, "--project", "--disconnect", "--json")["ok"], "Disconnect")
    print("Project configuration and diagnostics OK")
    require(call("sync", "--json")["issues"] == [], "Workspace issues")
    require(call("search", "Keycloak", "--json")[0]["id"] == "mem:identity", "Search")
    require("Keycloak" in call("context", "permissions", "--depth", "2")["text"], "Context")
    require(call("graph", "repo:frontend", "--relation", "depends")["edges"], "Dependencies")
    require(call("impact", "repo:identity-service", "--relation", "depends", "--json")["edges"], "Impact")
    require(
        call("task", "assess", "Read", "--file", "file:root:.env", "--json", expected=2)["risk"]["level"] == "FORBIDDEN",
        "Risk",
    )
    require(call("verify")["result"] == "passed", "Local checks")
    print("Memory, graph, policy and verification OK")

    with subprocess.Popen([cli, "monitor", "--web", "--port", "0"], cwd=root, stdout=subprocess.PIPE) as server:
        try:
            assert server.stdout is not None
            url = urlsplit(server.stdout.readline().decode().strip())
            require(url.hostname == "127.0.0.1" and url.port, "Loopback address")

            def request(path, headers=None):
                connection = HTTPConnection("127.0.0.1", url.port, timeout=5)
                try:
                    # The access token printed with the address (EP-16 access control).
                    connection.request("GET", path + ("&" if "?" in path else "?") + url.query, headers=headers or {})
                    with connection.getresponse() as response:
                        require(response.status == 200, path)
                        if path != "/events":
                            return response.read()
                        for line in response:
                            if line.startswith(b"data: "):
                                return json.loads(line[6:])
                        raise ValueError("No SSE data")
                finally:
                    connection.close()

            require(b"AtipSpec" in request("/") and b"EventSource" in request("/app.js"), "Bundled assets")
            denied = HTTPConnection("127.0.0.1", url.port, timeout=5)
            denied.request("GET", "/events")
            require(denied.getresponse().status == 403, "Dashboard without the access token")
            denied.close()
            initial = request("/events")
            assert isinstance(initial, dict)
            require(not initial["agents"], "No fictitious agent")
            started = call("begin", "Add a heading", "--file", "file:root:guide.md", "--client", "claude", "--json")
            (root / "guide.md").write_bytes(b"# Guide\n")
            snap = call("checkpoint", started["task_id"], "--pending", "verify", "--json")
            restored = call("resume", snap["id"], "--client", "codex", "--json")
            proof = call("finish", restored["execution"], "--json")
            require(proof["result"] == "passed", "Cross-provider checkpoint")
            task = call("task", "show", started["task_id"], "--json")
            require(task["status"] == "completed" and task["provider"] == "codex", "Task record")
            listed = {k: v for k, v in task.items() if k != "turn_log"}
            require(call("monitor", "--json")["tasks"][0] == listed, "Terminal view")
            require(call("workspace", "evidence", proof["id"])["result"] == "passed", "Evidence")
            require(not call("review")["issues"], "Review")

            def rpc(i, method, **params):
                return json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"

            transcript = rpc(1, "initialize", protocolVersion="2025-06-18") + rpc(2, "tools/list")
            transcript += rpc(3, "tools/call", name="show", arguments={"key": task["id"]})
            results = [
                json.loads(line)["result"] for line in run("workspace", "mcp", body=transcript).splitlines()
            ]
            require(len(results[1]["tools"]) == 14 and json.loads(results[2]["content"][0]["text"]) == task, "MCP")
            replay = request("/events", {"Last-Event-ID": str(initial["sequence"])})
            assert isinstance(replay, dict)
            require(replay["tasks"][0] == listed and not replay["gap"], "SSE replay")
            require(all(e["seq"] > initial["sequence"] for e in replay["history"]), "Cursor")
            print("CLI, MCP stdio, terminal, dashboard HTTP and SSE reconnect OK")

            def hook(event, **fields):
                return call(
                    "hook",
                    "claude",
                    body=json.dumps(
                        {"session_id": "fixture", "hook_event_name": event, "cwd": str(root), **fields}
                    ),
                )

            hook("SessionStart")
            hook("UserPromptSubmit", prompt="Edit heading", turn_id="t1")
            require(not [t for t in call("tasks", "--json") if t["session"] == "fixture"], "A prompt is not a task")
            denied = hook("PreToolUse", tool_name="Edit", tool_input={"file_path": ".env"})
            require(denied["hookSpecificOutput"]["permissionDecision"] == "deny", "Forbidden action")
            edit = {"tool_name": "Edit", "tool_input": {"file_path": "guide.md"}}
            require("deny" not in json.dumps(hook("PreToolUse", **edit)), "Scoped edit allowed")
            (root / "guide.md").write_bytes(b"# Guide\n\nUpdated by the simulated session.\n")
            hook("PostToolUse", **edit)
            hook("Stop", turn_id="t1")
            denied_first = [t for t in call("tasks", "--json") if t["session"] == "fixture" and t["status"] == "cancelled"]
            require(len(denied_first) == 1, "A task denied before it started is recorded and closed")
            (session_task,) = [t for t in call("tasks", "--json") if t["session"] == "fixture" and t["status"] != "cancelled"]
            require(session_task["status"] == "implemented", f"Stop never completes a task: {session_task}")
            # The exact command only asks the person, and no decision waits here. With anything else it is the agent who decides.
            before = call("task", "show", session_task["id"], "--json")
            for more in ("", " --as alice"):
                shell = {"tool_name": "Bash", "tool_input": {"command": f"atipspec task approve {session_task['id']}{more}"}}
                require("deny" in json.dumps(hook("PreToolUse", **shell)), "Agent self-approval denied")
                after = call("task", "show", session_task["id"], "--json")
                changed = {k: (before.get(k), after.get(k)) for k in {*before, *after} if before.get(k) != after.get(k)}
                require(not changed and not call("approvals", "--json"), f"The denied attempt changed the task: {changed}")
            hook("SessionEnd")
            require(call("agents", "--json")[0]["status"] == "disconnected", "Disconnect")
            final = call("task", "show", session_task["id"], "--json")
            # The denied attempts left no trace in the task: only the end of the session pauses it, with
            # a checkpoint for whoever resumes it.
            require(final["status"] == "interrupted" and final["reason"] == "session-ended" and final["checkpoint"],
                    f"Paused and checkpointed: {final['status']} {final['reason']}")
            print("Simulated hook stdin, turns, denial, self-approval refusal and disconnect OK")
        finally:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    with workspace_temp() as folder:
        workspace = enterprise(Path(folder) / "enterprise-workspace")
        smoke(workspace.root)
