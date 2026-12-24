"""Build a synthetic enterprise lab with SIMULATED provider activity for manual inspection.

Every session ID starts with ``simulated-``: the envelopes follow the documented hook
payloads but no Claude Code or Codex process is involved. Use it to look at the monitor
and the dashboard; never present it as real agent activity.

    python -m scripts.demo_activity build/local/demo-lab
    atipspec monitor --root build/local/demo-lab --web --port 8765
"""

from __future__ import annotations

import sys
from pathlib import Path

from atipspec.harness.hooks import handle_hook
from atipspec.harness.service import execute
from tests.enterprise_workspace import enterprise, permissions


def hook(ws, name, session, event, **fields):
    payload = {"session_id": session, "hook_event_name": event, "cwd": str(ws.root), **fields}
    return handle_hook(ws, name, payload)


def edit(ws, name, session, path, content, tool="Edit"):
    target = ws.root / path
    args = {"file_path": path, "new_string": "…"} if tool == "Edit" else {"command": f"*** Begin Patch\n*** Update File: {path}\n*** End Patch"}
    tool = "apply_patch" if tool == "patch" else tool
    reply = hook(ws, name, session, "PreToolUse", tool_name=tool, tool_input=args, tool_use_id=f"{session}-{path}-pre")
    if "deny" in str(reply):
        return reply  # the simulated client respects the decision, as a real one would
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    hook(ws, name, session, "PostToolUse", tool_name=tool, tool_input=args, tool_use_id=f"{session}-{path}-post")


def main(target: Path):
    if target.exists():
        raise SystemExit(f"{target} exists. Remove it yourself or choose another path.")
    ws = enterprise(target)
    execute(ws, "index")

    # 1. A trivial change, verified structurally (no test report is invented for the demo).
    s = "simulated-claude-1"
    hook(ws, "claude", s, "SessionStart")
    hook(ws, "claude", s, "UserPromptSubmit", prompt="Change the Save button label to Save changes", turn_id="t1")
    edit(ws, "claude", s, "frontend/view.ts", "export function display(name: string) { return `Save changes ${name}`; }\n")
    hook(ws, "claude", s, "Stop", turn_id="t1")
    task = execute(ws, "tasks")[0]
    execute(ws, "finish", key=task["execution"])

    # 2. Living memory: a third permission updates the same entity, then the code follows.
    permissions(ws, "read", "write", "invite")
    hook(ws, "claude", s, "UserPromptSubmit", prompt="Add the invite permission to identity access", turn_id="t2")
    edit(ws, "claude", s, "identity-service/access.py",
         "def roles(user_id):\n    return ['read', 'write', 'invite'] if user_id else []\n")
    hook(ws, "claude", s, "Stop", turn_id="t2")

    # 3. Codex works on an authentication change (HIGH): prepared, then a person decides before integration.
    c = "simulated-codex-1"
    hook(ws, "codex", c, "SessionStart")
    hook(ws, "codex", c, "UserPromptSubmit", prompt="Federate Microsoft Entra ID through Keycloak", turn_id="c1")
    edit(ws, "codex", c, "identity-service/auth/federation.py", "PROVIDERS = ['keycloak', 'entra-via-keycloak']\n", tool="patch")
    hook(ws, "codex", c, "PostModelRequest", turn_id="c1", token_usage={"input_tokens": 1840, "output_tokens": 312})
    hook(ws, "codex", c, "Stop", turn_id="c1")

    # 4. A deployment attempt that needs prior authorization, and a forbidden read.
    hook(ws, "codex", c, "UserPromptSubmit", prompt="Deploy the billing service", turn_id="c2")
    hook(ws, "codex", c, "PreToolUse", tool_name="Bash", tool_input={"command": "kubectl apply -f billing.yaml"}, tool_use_id="c2-deploy")
    hook(ws, "codex", c, "PreToolUse", tool_name="Bash", tool_input={"command": "cat .env"}, tool_use_id="c2-env")

    # 5. A session that ends abruptly: the task is checkpointed for another client.
    o = "simulated-claude-2"
    hook(ws, "claude", o, "SessionStart")
    hook(ws, "claude", o, "UserPromptSubmit", prompt="Show the customer status in the billing summary", turn_id="o1")
    edit(ws, "claude", o, "customer-service/service.py", "def ready():\n    return 'active'\n")
    hook(ws, "claude", o, "SessionEnd", reason="other")
    print(target)
    for item in execute(ws, "tasks"):
        print(f"{item['id'][:10]}  {item['status']:22} {item['risk']:9} {item['goal']}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "build/local/demo-lab").resolve())
