"""The developer's path through AtipSpec, end to end, with the installed CLI.

    python -B -m scripts.developer_flow [--out .audit/release/developer-flow.json]

Run it with the interpreter of a clean install (a venv with the built wheel). Every step goes
through a real entry point: the `atipspec` executable, its hook command reading JSON on stdin,
the MCP server over stdio and the dashboard over HTTP. Two parts are simulated and labelled so:

* SIMULATED_PROVIDER: the hook payloads a client would send (no commercial client runs here);
* SIMULATED_PERSON: decisions a person takes from their own terminal. This script runs inside
  an agent environment, where AtipSpec refuses decisions by design (that refusal is checked
  through the real CLI); the decision itself runs the same service with the identity check
  patched, as the unit tests do.

Nothing is written outside the temporary folder. Exit 0 only when every step passed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

CLI = Path(sys.executable).parent / ("atipspec.exe" if os.name == "nt" else "atipspec")
JUNIT_RUNNER = Path(__file__).resolve().parents[1] / "tests" / "junit_runner.py"


class Flow:
    original_claude_md = b""
    flow_task = flow_evidence = fresh_check = ""

    def __init__(self, root: Path):
        self.root = root
        self.steps = []
        self.env = {**os.environ, "CLAUDE_CODE_ENTRYPOINT": "cli", "GIT_CEILING_DIRECTORIES": str(root.parent)}

    # Entry points ------------------------------------------------------------------------------
    def run(self, *args, body="", expected=0, cwd=None):
        proc = subprocess.run([str(CLI), *args], cwd=cwd or self.root, input=body.encode(), env=self.env,
                              capture_output=True, timeout=60, check=False)
        allowed = expected if isinstance(expected, tuple) else (expected,)
        if args and args[0] == "finish":
            allowed = (0, 1, 2)  # 1 failed, 2 pending: the receipt says which, and the step checks it
        if proc.returncode not in allowed:
            raise AssertionError(f"exit {proc.returncode} for {args}: {proc.stderr.decode()[:400]}")
        return proc.stdout.decode("utf-8")

    def call(self, *args, **kw):
        return json.loads(self.run(*args, **kw))

    def hook(self, session, event, client="claude", **fields):
        payload = {"session_id": session, "hook_event_name": event, "cwd": str(self.root), **fields}
        if client == "claude" and event in ("PreToolUse", "PostToolUse"):
            payload.setdefault("permission_mode", "default")
        return self.call("hook", client, body=json.dumps(payload))

    def tool(self, session, tool, call_id, client="claude", write=None, **tool_input):
        pre = self.hook(session, "PreToolUse", client, tool_name=tool, tool_input=tool_input, tool_use_id=call_id)
        decision = (pre.get("hookSpecificOutput") or {}).get("permissionDecision")
        if decision not in ("deny", "ask") and write:
            write()
            self.hook(session, "PostToolUse", client, tool_name=tool, tool_input=tool_input, tool_use_id=call_id)
        return pre, decision

    def edit(self, session, path, text, call_id, client="claude"):
        def write():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
        return self.tool(session, "Edit", call_id, client, write=write, file_path=path)

    def person(self, op, **args):
        """SIMULATED_PERSON: the decision service, with the terminal identity check patched."""
        from atipspec.harness.service import execute
        from atipspec.harness.workspace import Workspace

        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            return execute(Workspace.load(self.root), op, interactive=True, **args)

    def task(self, session):
        found = [t for t in self.call("tasks", "--json") if t["session"] == session]
        return found[-1] if found else None

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
        return target

    def junit(self, tests_dir, name="junit.xml"):
        report = self.root / ".atipspec/tmp" / name
        report.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, "-B", str(JUNIT_RUNNER), str(self.root / tests_dir), str(report)],
                       cwd=self.root, capture_output=True, timeout=120, check=False)
        return report.relative_to(self.root).as_posix()

    # Recording ---------------------------------------------------------------------------------
    def step(self, number, name, entry, simulated, check):
        started = time.monotonic()
        try:
            evidence = check()
            ok, detail = True, evidence
        except Exception as exc:  # noqa: BLE001 - every failure is recorded and reported
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        self.steps.append({"step": number, "name": name, "entry": entry, "simulated": simulated,
                           "status": "PASS" if ok else "FAIL", "evidence": detail,
                           "seconds": round(time.monotonic() - started, 2)})
        print(f"{'PASS' if ok else 'FAIL'} {number:>2} {name}: {str(detail)[:160]}")
        return ok


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def flow(root: Path) -> Flow:
    f = Flow(root)
    existing = root / "existing"
    root = root / "workspace"
    root.mkdir()
    f.root = root
    subprocess.run(["git", "init", "-q"], cwd=root, check=True, env=f.env)

    def clean_install():
        import atipspec
        from importlib import resources

        location = Path(atipspec.__file__).resolve()
        require("site-packages" in location.parts, f"imported from {location}, not an installed package")
        assets = {p.name for p in resources.files("atipspec").joinpath("resources/dashboard").iterdir()}
        require({"index.html", "app.js", "style.css"} <= assets, f"dashboard assets {assets}")
        version = f.run("--version").strip()
        return f"{version} from {location.parent}; dashboard assets {sorted(assets)}"

    f.step(1, "Clean install", "installed package", None, clean_install)

    def new_project():
        init = f.call("init", "--workspace")
        require((root / ".atipspec/workspace.json").is_file(), "no workspace.json")
        require(f.call("doctor", "--json")["ok"], "doctor not ok")
        text = (root / ".atipspec/workspace.json").read_text(encoding="utf-8")
        require("trust" not in text, "trust written")
        return f"workspace {init['workspace']['id']}, doctor ok, no trust key"

    f.step(2, "New project", "CLI init/doctor", None, new_project)

    def existing_project():
        existing.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=existing, check=True, env=f.env)
        originals = {"src/app.py": "def total(xs):\n    return sum(xs)\n", "CLAUDE.md": "# Team notes\n",
                     ".mcp.json": '{"mcpServers": {"other": {"command": "custom"}}}\n'}
        for name, text in originals.items():
            (existing / name).parent.mkdir(parents=True, exist_ok=True)
            (existing / name).write_text(text, encoding="utf-8", newline="\n")
        before = {n: (existing / n).read_bytes() for n in originals}
        f.run("init", "--workspace", cwd=existing)
        after = {n: (existing / n).read_bytes() for n in originals}
        require(before == after, "init modified existing project files")
        return "existing files byte-identical after init; only .atipspec/ added"

    f.step(3, "Existing project", "CLI init", None, existing_project)

    def recognise():
        f.write("src/app.py", "def total(xs):\n    return sum(xs)\n")
        f.write("tests/test_app.py", "import sys, unittest\nsys.path.insert(0, 'src')\n")
        f.write("auth/permissions.py", 'PERMISSIONS = ["read", "write"]\n')
        f.write("auth/test_permissions.py",
                "import unittest\nfrom permissions import PERMISSIONS\n\n\nclass T(unittest.TestCase):\n"
                "    def test_permissions(self):\n        self.assertEqual(PERMISSIONS, ['read', 'write'])\n")
        f.write("billing/pyproject.toml", "[project]\nname = 'billing'\n")
        f.write("billing/rates.py", "RATE = 1\n")
        f.run("workspace", "register", "billing", "billing", "--depends", "root")
        status = f.call("sync", "--json")
        repositories = f.call("workspace", "status", "--json")["repositories"]
        names = set(repositories) if isinstance(repositories, dict) else {r.get("id", r.get("name")) for r in repositories}
        require({"root", "billing"} <= names, f"repositories {repositories}")
        return f"repositories {sorted(names)}; issues {status['issues']}"

    f.step(4, "Workspace recognition", "CLI register/sync/status", None, recognise)

    def connect():
        claude_md = f.write("CLAUDE.md", "# Team notes\n")
        original = claude_md.read_bytes()
        first = f.call("connect", "claude", "--project", "--json")
        again = f.call("connect", "claude", "--project", "--json")
        require(first["ok"] and again["changes"] == [], "connect not idempotent")
        require(original in claude_md.read_bytes(), "existing instructions not preserved")
        codex = f.call("connect", "codex", "--project", "--json")
        require(codex["ok"], "codex connect")
        limits = first["limitations"] + codex["limitations"]
        f.original_claude_md = original
        return f"claude and codex configured, idempotent; limitations: {limits}"

    f.step(5, "Client connection", "CLI connect", None, connect)

    def remember():
        for entity in (
            {"id": "identity", "kind": "decision", "state": "current", "scope": "workspace",
             "text": "Identity provider: Keycloak"},
            {"id": "user-permissions", "kind": "requirement", "state": "current", "scope": "workspace",
             "text": "Users have two permissions: read and write."},
        ):
            f.run("workspace", "remember", "-", body=json.dumps(entity))
        f.call("sync", "--json")
        started = f.hook("dev", "SessionStart")
        prompt = f.hook("dev", "UserPromptSubmit", prompt="Add the admin permission to user permissions", turn_id="t1")
        text = json.dumps(prompt)
        require("mem:user-permissions" in text, "the relevant requirement was not delivered")
        require("mem:identity" not in text, "an unrelated decision was delivered (context must be selective)")
        again = f.hook("dev", "UserPromptSubmit", prompt="Add the admin permission to user permissions", turn_id="t1b")
        require("mem:user-permissions" not in json.dumps(again), "the same context was delivered twice")
        return f"relevant requirement delivered once, unrelated decision left out; session start: {len(json.dumps(started))} bytes"

    f.step(6, "Automatic context", "hook SessionStart/UserPromptSubmit", "SIMULATED_PROVIDER", remember)

    f.step(7, "Natural-language request", "hook UserPromptSubmit", "SIMULATED_PROVIDER",
           lambda: (require(f.task("dev") is None, "a prompt created a task"), "a prompt is a turn, not a task")[1])

    def classify():
        _, decision = f.edit("dev", "auth/permissions.py", 'PERMISSIONS = ["read", "write", "admin"]\n', "e1")
        task = f.task("dev")
        require(decision not in ("deny", "ask"), f"HIGH edit should be prepared, got {decision}")
        require(task["risk"] == "HIGH" and "decision-before-integration" in task["workflow"], task)
        return f"risk {task['risk']}, mode {task['mode']}, workflow {task['workflow']}"

    f.step(8, "Automatic risk classification", "hook PreToolUse/PostToolUse", "SIMULATED_PROVIDER", classify)

    def trivial():
        f.write("README.md", "# Projet\n")
        f.call("sync", "--json")
        f.hook("doc", "UserPromptSubmit", prompt="Fix the typo in the README title", turn_id="d1")
        _, decision = f.edit("doc", "README.md", "# Project\n", "d-e1")
        f.hook("doc", "Stop", turn_id="d1")
        task = f.task("doc")
        receipt = f.call("finish", task["execution"], "--json")
        require(receipt["result"] == "passed", receipt["failures"])
        require(not [a for a in f.call("approvals", "--json") if a["task_id"] == task["id"]], "decision asked")
        return f"LOW, no decision, no plan: {task['workflow']}; finish passed"

    f.step(9, "Trivial change without ceremony", "hook + CLI finish", "SIMULATED_PROVIDER", trivial)

    def functional():
        packet = f.call("begin", "Add an average function", "--file", "file:root:src/app.py",
                        "--file", "file:root:tests/test_app.py", "--criterion", "test_app.T.test_average", "--json")
        f.write("src/app.py", "def total(xs):\n    return sum(xs)\n\n\ndef average(xs):\n    return total(xs) / len(xs)\n")
        f.write("tests/test_app.py", "import sys, unittest\nsys.path.insert(0, 'src')\nfrom app import average\n\n\n"
                "class T(unittest.TestCase):\n    def test_average(self):\n        self.assertEqual(average([2, 4]), 3)\n")
        missing = f.call("finish", packet["execution"], "--json")
        require(missing["result"] != "passed", "passed without the named criterion")
        report = f.junit("tests", "functional.xml")
        receipt = f.call("finish", packet["execution"], "--report", report, "--json")
        require(receipt["result"] == "passed", (receipt["failures"], (root / report).read_text(encoding="utf-8")[:300]))
        names = {c["name"]: c["status"] for c in receipt["quality"]}
        require(names.get("criterion") == "PASSED", names)
        return f"without tests: {missing['result']}; with a real JUnit run: passed ({names})"

    f.step(10, "Functional change with verification", "CLI begin/finish + real unittest", None, functional)

    def sensitive():
        task = f.task("dev")
        f.edit("dev", "auth/test_permissions.py", "import unittest\nfrom permissions import PERMISSIONS\n\n\n"
               "class T(unittest.TestCase):\n    def test_permissions(self):\n"
               "        self.assertEqual(PERMISSIONS, ['read', 'write', 'admin'])\n", "e2")
        f.hook("dev", "Stop", turn_id="t1")
        require(f.task("dev")["status"] == "implemented", "Stop must not complete the task")
        report = f.junit("auth", "auth.xml")
        receipt = f.call("finish", task["execution"], "--report", report, "--json")
        require(receipt["result"] != "passed", "HIGH integrated without a decision")
        brief = receipt.get("decision") or ""
        require(brief, (receipt["result"], receipt["failures"], f.task("dev")["status"]))
        for part in ("Situation:", "Current decisions and contracts:", "Proposed:", "Impact:", "Risk:", "Options:"):
            require(part in brief, f"brief lacks {part}")
        refused = subprocess.run([str(CLI), "task", "approve", task["id"]], cwd=root, env=f.env,
                                 capture_output=True, stdin=subprocess.DEVNULL, timeout=30, check=False)
        require(refused.returncode != 0, "an agent shell could approve")
        f.person("approve", key=task["id"], approver="alice")
        receipt = f.call("finish", task["execution"], "--report", report, "--json")
        require(receipt["result"] == "passed", receipt["failures"])
        f.flow_task, f.flow_evidence = task["id"], receipt["id"]
        f.fresh_check = f.call("workspace", "evidence", receipt["id"])["result"]
        return "waiting with the full brief; agent approval refused by the CLI; approved by a person; passed"

    f.step(11, "Sensitive change with a human decision", "hook + CLI + decision service", "SIMULATED_PERSON",
           sensitive)

    def forbidden():
        f.hook("sec", "UserPromptSubmit", prompt="Rotate the key in .env", turn_id="s1")
        pre, decision = f.tool("sec", "Edit", "s-e1", file_path=".env")
        require(decision == "deny", pre)
        return "denied: " + pre["hookSpecificOutput"]["permissionDecisionReason"][:80]

    f.step(12, "Forbidden action", "hook PreToolUse", "SIMULATED_PROVIDER", forbidden)

    def held(session, path, goal):
        f.hook(session, "UserPromptSubmit", prompt=goal, turn_id=f"{session}-t")
        f.edit(session, path, "SESSION_ENABLED = True\n", f"{session}-e")
        task = f.task(session)
        f.call("finish", task["execution"], "--json")
        task = f.task(session)
        require(task["status"] == "waiting_approval", task["status"])
        return task

    def corrections():
        task = held("fix", "auth/login.py", "Add remember-me to the login")
        f.person("changes", key=task["id"], note="Put it behind a feature flag")
        reply = f.hook("fix", "UserPromptSubmit", prompt="Continue", turn_id="fix-2")
        require("feature flag" in json.dumps(reply), "the note did not reach the client")
        again = f.hook("fix", "UserPromptSubmit", prompt="Continue again", turn_id="fix-3")
        require("feature flag" not in json.dumps(again), "the note was delivered twice")
        return "the person's note reached the client once"

    f.step(13, "Request for corrections", "decision service + hook", "SIMULATED_PERSON", corrections)

    def redirect():
        task = held("alt", "auth/oauth.py", "Add direct Entra ID login")
        f.person("redirect", key=task["id"], note="Federate Entra ID through Keycloak instead")
        reply = f.hook("alt", "UserPromptSubmit", prompt="Continue", turn_id="alt-2")
        require("Keycloak instead" in json.dumps(reply), "the new direction did not reach the client")
        return "new direction delivered to the client"

    f.step(14, "Change of direction", "decision service + hook", "SIMULATED_PERSON", redirect)

    def scope():
        task = held("scp", "auth/session.py", "Shorten the session timeout")
        f.person("scope", key=task["id"], files=["file:root:auth/session.py", "file:root:auth/flags.py"],
                 note="Also add the flag")
        shown = f.call("task", "show", task["id"], "--json")
        require(set(shown["files"]) == {"file:root:auth/session.py", "file:root:auth/flags.py"}, shown["files"])
        return f"scope now {shown['files']}, status {shown['status']}"

    f.step(15, "Scope change", "decision service + CLI show", "SIMULATED_PERSON", scope)

    def verification():
        require(f.fresh_check == "passed", f"evidence right after finish: {f.fresh_check}")
        # Steps 12-15 changed the workspace since: the same evidence must now be reported stale.
        later = subprocess.run([str(CLI), "workspace", "evidence", f.flow_evidence], cwd=root, env=f.env,
                               capture_output=True, timeout=30, check=False)
        require(later.returncode != 0 and b"Stale evidence" in later.stderr, later.stderr[:200])
        return "evidence valid right after finish; after later changes it is reported stale, never silently valid"

    f.step(16, "Result verification", "CLI workspace evidence", None, verification)

    def evidence():
        show = f.call("task", "show", f.flow_task, "--json")
        require(show["evidence"] == f.flow_evidence and show["status"] == "completed", show["status"])
        return f"task {f.flow_task[:12]} completed with evidence {show['evidence'][:12]}"

    f.step(17, "Evidence", "CLI task show", None, evidence)

    def knowledge():
        entity = {"id": "user-permissions", "kind": "requirement", "state": "current", "scope": "workspace",
                  "text": "Users have three permissions: read, write and admin."}
        f.run("workspace", "remember", "-", body=json.dumps(entity))
        f.call("sync", "--json")
        frame = f.call("context", "user permissions", "--depth", "1")
        text = frame["text"]
        require("three permissions" in text and "two permissions" not in text, "obsolete text served")
        files = list((root / ".atipspec/memory").glob("user-permissions*"))
        require(len(files) == 1, f"one entity file expected, found {files}")
        return "one entity updated in place; context serves only the current definition"

    f.step(18, "Knowledge update", "CLI remember/context", None, knowledge)

    def interruption():
        f.hook("int", "UserPromptSubmit", prompt="Raise the billing rate", turn_id="i1")
        f.edit("int", "billing/rates.py", "RATE = 2\n", "i-e1")
        f.hook("int", "Interrupt")
        task = f.task("int")
        snap = f.call("checkpoint", task["id"], "--pending", "verify", "--json")
        resumed = f.call("resume", snap["id"], "--client", "codex", "--json")
        receipt = f.call("finish", resumed["execution"], "--json")
        shown = f.call("task", "show", task["id"], "--json")
        require(shown["provider"] == "codex" and receipt["result"] in ("passed", "partial"), (shown["provider"], receipt))
        require(not [a for a in f.call("approvals", "--json") if a["task_id"] == task["id"] and a["decision"] == "approved"],
                "an approval moved across sessions")
        return f"interrupted in Claude Code, resumed in Codex from {snap['id'][:12]}, finish {receipt['result']}"

    f.step(19, "Interruption and recovery", "hook + CLI checkpoint/resume/finish", "SIMULATED_PROVIDER", interruption)

    def completion():
        tasks = f.call("tasks", "--json")
        monitor = f.call("monitor", "--json")
        listed = {t["id"]: t["status"] for t in monitor["tasks"]}
        for task in tasks:
            require(listed.get(task["id"], task["status"]) == task["status"], (task["id"], task["status"]))
        completed = [t for t in tasks if t["status"] == "completed"]
        require(completed and all(t.get("evidence") for t in completed), "completed without evidence")
        return f"{len(tasks)} tasks; CLI and monitor agree; every completed task has evidence"

    f.step(20, "Work completed", "CLI tasks/monitor", None, completion)

    def surfaces():
        with subprocess.Popen([str(CLI), "monitor", "--web", "--port", "0"], cwd=root, env=f.env,
                              stdout=subprocess.PIPE) as server:
            try:
                url = urlsplit(server.stdout.readline().decode().strip())
                connection = HTTPConnection("127.0.0.1", url.port, timeout=5)
                connection.request("GET", "/events?" + url.query)  # the printed access token
                with connection.getresponse() as response:
                    for line in response:
                        if line.startswith(b"data: "):
                            snapshot = json.loads(line[6:])
                            break
                connection.close()
            finally:
                server.terminate()
                server.wait(timeout=5)
        web = {t["id"]: t["status"] for t in snapshot["tasks"]}
        cli = {t["id"]: t["status"] for t in f.call("tasks", "--json")}
        require(all(web.get(k, v) == v for k, v in cli.items()), "dashboard and CLI disagree")
        rpc = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n" for i, m, p in (
            (1, "initialize", {"protocolVersion": "2025-06-18"}),
            (2, "tools/call", {"name": "show", "arguments": {"key": f.flow_task}})))
        shown = json.loads(json.loads(f.run("workspace", "mcp", body=rpc).splitlines()[1])["result"]["content"][0]["text"])
        require(shown["status"] == cli[f.flow_task], "MCP and CLI disagree")
        return f"dashboard SSE, MCP and CLI agree on {len(cli)} tasks"

    f.step(21, "Monitor, dashboard and MCP agree", "HTTP/SSE + MCP stdio + CLI", None, surfaces)

    def disconnect():
        f.run("disconnect", "claude")
        f.run("disconnect", "codex")
        require((root / "CLAUDE.md").read_bytes() == f.original_claude_md, "CLAUDE.md not restored exactly")
        require(not (root / ".mcp.json").exists(), "client files left behind")
        # The client's own folder stays, empty: the person may have had it.
        require(not any((root / ".claude").rglob("*")), "client files left behind")
        again = f.call("connect", "claude", "--project", "--json")
        require(again["ok"], "reconnect")
        f.run("disconnect", "claude")
        return "disconnect restored the files byte for byte; reconnect after an update works"

    f.step(22, "Disconnection and product update", "CLI disconnect/connect", None, disconnect)
    return f


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=".audit/release/developer-flow.json")
    args = parser.parse_args()
    if not CLI.is_file():
        raise SystemExit("Run with the interpreter of an environment where AtipSpec is installed")
    with tempfile.TemporaryDirectory(prefix="developer-flow-") as folder:
        result = flow(Path(folder))
    failed = [s for s in result.steps if s["status"] != "PASS"]
    record = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "cli": str(CLI), "python": sys.version.split()[0],
              "steps": result.steps, "passed": len(result.steps) - len(failed), "failed": len(failed)}
    Path(args.out).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{record['passed']}/{len(result.steps)} steps passed; record in {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
