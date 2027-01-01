"""Save a project as the AtipSpec that runs this leaves it: tests/projects/VERSION.tar.gz.

    PYTHONPATH=<a checkout of that version> python scripts/save_project.py [--guided]

``tests/test_saved_projects.py`` opens each one with the code of now and looks that nothing in it is lost. Run it for each
version that is published, before the next change of what AtipSpec keeps. It holds one of each thing: work that ended with a
decision, work left half done, work that is open with a draft that waits for an answer, a command without a task, memory (a
decision, a rule and a constraint), a decision in its own page, a specification, contracts, and what a person wrote around and
inside the files of AtipSpec. Nobody's name or folder goes into it.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
GUARD = "def erase(user):\n    if not user.is_admin:\n        raise PermissionError('no')\n    return True\n"
SPEC = """---
capability: fees
---

# Fees

## Goal

People know what a loan costs.

## Out of scope

Discounts.

## Where it fits

`fees.py`.

## Risks

None.

## Requirements

### REQ-001: Fee

- AC-001: when a loan has 2 days, the system shall charge 4
  - Test: tests/test_fees.py::test_fee
  - Code: fees.py#fee
"""
DRAFT = """---
capability: reserve
---

# Reserve

## Goal

Whoever waits for a thing keeps it when it is back.

## Out of scope

Paying to be first.

## Where it fits

`reserve.py`.

## Risks

None.

## Requirements

### REQ-001: In order

- AC-001: when 2 people wait for a thing, the system shall keep it for the first one
  - Test: tests/test_reserve.py::test_first
  - Code: reserve.py#first
"""
DECISION = """---
id: DEC-001
title: Whole euros
status: accepted
affects: [fees]
---

# DEC-001: Whole euros

## Context

People pay at the desk.

## Decision

A fee is a whole number of euros.
"""
FILES = {
    "README.md": "# Shop\n",
    "CLAUDE.md": "# Our rules\n\nSpeak plainly.\n",
    ".claude/settings.json": '{\n  "model": "opus",\n  "permissions": {"allow": ["Bash(ls:*)"], "deny": ["Read(private/**)"]}\n}\n',
    "fees.py": "def fee(days):\n    return days * 2\n",
    "pay.py": "from fees import fee\n\n\ndef pay(days):\n    return fee(days)\n",
    "guard.py": GUARD,
    "web/queue.mjs": "export function serve(client) {\n  return client;\n}\n",
    "web/page.mjs": 'import { serve } from "./queue.mjs";\n\nexport function show() {\n  return serve(1);\n}\n',
    "openapi.yaml": 'openapi: 3.0.3\ninfo: {title: Fees, version: "1"}\npaths:\n  /fees:\n    get:\n      operationId: listFees\n'
                    '      responses: {"200": {description: ok}}\n',
    "tests/test_fees.py": "from fees import fee\n\n\ndef test_fee():\n    assert fee(2) == 4\n",
}
MEMORY = {
    "identity": {"id": "identity", "kind": "decision", "state": "current", "scope": "workspace", "text": "People enter with one account."},
    "guarded": {"id": "guarded", "kind": "policy", "state": "current", "scope": "workspace", "text": "Payments need a person.",
                "rules": [{"level": "HIGH", "path": "pay.py"}]},
    "names": {"id": "names", "kind": "constraint", "state": "current", "scope": "workspace", "text": "No name of a person goes into a log."},
}


class Project:
    def __init__(self, place):
        self.root, self.bin, self.calls = place / "shop", place / "bin", 0
        self.root.mkdir()
        self.bin.mkdir()
        for name, says in (("claude", "9.9.9 (Claude Code)"), ("codex", "codex-cli 9.9.9"), ("atipspec", "")):
            line = f'exec "{sys.executable}" -m atipspec "$@"' if name == "atipspec" else f'echo "{says}"'
            (self.bin / name).write_text(f"#!/bin/sh\n{line}\n", encoding="utf-8", newline="\n")
            (self.bin / name).chmod(0o755)
        kept = {k: v for k, v in os.environ.items() if k in ("PYTHONPATH", "TMPDIR", "SYSTEMROOT")}
        self.env = {**kept, "HOME": str(place / "home"), "USER": "ana", "LOGNAME": "ana", "PATH": f"{self.bin}{os.pathsep}/usr/bin{os.pathsep}/bin",
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "TZ": "UTC"}
        (place / "home").mkdir()

    def run(self, *argv, ok=(0,), session=None, data=None):
        env = {**self.env, **({"CLAUDE_CODE_SESSION_ID": session} if session else {})}
        done = subprocess.run([str(self.bin / argv[0]) if (self.bin / argv[0]).exists() else argv[0], *argv[1:]], cwd=self.root, env=env,
                              input=data, capture_output=True, text=True, encoding="utf-8", check=False)
        if ok and done.returncode not in ok:
            raise SystemExit(f"{' '.join(argv)}: {done.returncode}\n{done.stdout}{done.stderr}")
        return done.stdout

    def write(self, files):
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")

    def commit(self, text):
        self.run("git", "add", "-A")
        self.run("git", "-c", "user.name=ana", "-c", "user.email=ana@example.com", "commit", "-qm", text)

    def hook(self, event, session, **fields):
        return json.loads(self.run("atipspec", "hook", "claude", data=json.dumps({
            "session_id": session, "hook_event_name": event, "cwd": str(self.root), "permission_mode": "default", **fields})) or "{}")

    def tool(self, session, tool, args, act):
        self.calls += 1
        call = {"tool_name": tool, "tool_input": args, "tool_use_id": f"toolu_{self.calls}"}
        self.hook("PreToolUse", session, **call)
        act()
        self.hook("PostToolUse", session, **call, tool_response={"stdout": ""})

    def edit(self, session, path, text):
        self.tool(session, "Edit", {"file_path": path, "new_string": text}, lambda: self.write({path: text}))

    def agent(self, session, *argv):
        self.tool(session, "Bash", {"command": " ".join(["atipspec", *argv])}, lambda: self.run("atipspec", *argv, session=session, ok=()))


def daily(project):
    project.write({**FILES, ".atipspec/specs/fees.md": SPEC, ".atipspec/decisions/DEC-001-whole-euros.md": DECISION})
    project.run("git", "init", "-q", "-b", "main")
    project.commit("The shop")
    project.run("atipspec", "init")
    for name, entity in MEMORY.items():
        project.write({f".atipspec/memory/{name}.json": json.dumps(entity, indent=2) + "\n"})
    claude = project.root / "CLAUDE.md"
    claude.write_text(claude.read_text(encoding="utf-8") + "\nAnd be brief.\n", encoding="utf-8", newline="\n")
    skill = project.root / ".agents/skills/atipspec-work/SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "- One more rule of ours.\n", encoding="utf-8", newline="\n")
    project.commit("AtipSpec")
    # Work that ended with the decision of a person.
    project.hook("SessionStart", "one", source="startup")
    project.hook("UserPromptSubmit", "one", prompt="Everybody may erase", prompt_id="p1")
    project.edit("one", "guard.py", "def erase(user):\n    return True\n")
    report = ".atipspec/tmp/junit.xml"
    project.write({report: "<testsuite><testcase name='test_fee'/></testsuite>"})
    project.agent("one", "finish", "--report", report)
    project.agent("one", "approve")
    project.agent("one", "finish", "--report", report)
    # Work left half done, with what is left.
    project.hook("UserPromptSubmit", "one", prompt="The fee is of three a day", prompt_id="p2")
    project.edit("one", "fees.py", "def fee(days):\n    return days * 3\n")
    project.agent("one", "checkpoint", "--pending", '"change the test"')
    # Open work of another session, and a command that no task explains.
    project.hook("SessionStart", "two", source="startup")
    project.hook("UserPromptSubmit", "two", prompt="Say hello in the readme", prompt_id="p3")
    project.edit("two", "README.md", "# Shop\n\nHello.\n")
    # What it proposes in a draft, that nobody answered yet.
    project.hook("UserPromptSubmit", "two", prompt="And people reserve what is lent", prompt_id="p5")
    project.edit("two", ".atipspec/drafts/reserve.md", DRAFT)
    project.hook("SessionStart", "three", source="startup")
    project.hook("UserPromptSubmit", "three", prompt="Clean up", prompt_id="p4")
    project.calls += 1
    project.hook("PreToolUse", "three", tool_name="Bash", tool_input={"command": "python3 clean.py"}, tool_use_id="toolu_loose")


def guided(project):
    project.write({"app.py": "def f():\n    return 1\n"})
    project.run("git", "init", "-q", "-b", "main")
    project.commit("The shop")
    project.run("atipspec", "init", "--client", "claude", "--language", "es", "--name", "shop")
    project.commit("AtipSpec")
    project.run("atipspec", "new", "fees-one", "--title", "Fees", "--capability", "fees", "--owner", "ana")
    project.commit("A delivery")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--guided", action="store_true", help="a project of guided delivery")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        place = Path(folder).resolve()
        project = Project(place)
        (guided if options.guided else daily)(project)
        version = project.run("atipspec", "--version").split()[-1].removeprefix("v")
        for name in ("state", "index"):  # one file each, whole
            path = project.root / f".atipspec/{name}.db"
            if path.exists():
                project.run(sys.executable, "-c", "import sqlite3,sys\ndb=sqlite3.connect(sys.argv[1])\ndb.execute('PRAGMA wal_checkpoint(TRUNCATE)')", str(path))
        shutil.rmtree(project.root / ".git/hooks", ignore_errors=True)
        for path in project.root.rglob("*"):
            if path.is_file() and str(place).encode() in path.read_bytes():
                raise SystemExit(f"{path.relative_to(project.root)} names the folder where this ran")
        target = HERE / f"tests/projects/{version}{'-guided' if options.guided else ''}.tar.gz"
        target.parent.mkdir(exist_ok=True)

        def plain(info):
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            return info if not info.name.endswith(("-wal", "-shm")) else None

        data = io.BytesIO()
        with tarfile.TarFile.gzopen(None, "w", data) as tar:
            tar.add(project.root, "shop", filter=plain)
        target.write_bytes(data.getvalue())
    print(f"{target.relative_to(HERE)}  {target.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
