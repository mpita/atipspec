"""Local diagnostics. No network, provider invocation or configuration edits by default.

``checks`` lists one line per area with a state: OK, WARN, ERROR, NOT_CONFIGURED,
UNAVAILABLE, UNSUPPORTED or UNKNOWN. ``ok`` is false only for conditions that stop
mandatory policy or the index from working; missing optional clients only warn.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from pathlib import Path

from .. import __version__
from ..errors import AtipSpecError
from .clients import CLIENTS, executable
from .effects import definitions
from .index import refresh
from .pieces import update
from .integrations import behind, connect_project
from .store import INDEX, STATE, agents, connect, damaged, get, monitor, pending_migration
from .workspace import LOCAL, Workspace, local, require


def diagnose(root: Path, *, probe=False, read_only=False):
    """``read_only``: of the index, what the last refresh left. Nothing is written."""
    checks = []

    def check(name, state, detail):
        checks.append({"name": name, "state": state, "detail": detail})

    data = {
        "version": __version__,
        "python": sys.version.split()[0],
        "sqlite": sqlite3.sqlite_version,
        "dependencies": {"git": bool(shutil.which("git"))},
        "workspace": None,
        "ok": False,
        "providers": {},
        "checks": checks,
    }
    check("environment", "OK" if sys.version_info >= (3, 11) else "ERROR", f"Python {data['python']}, {sys.platform}")
    check(
        "dependencies",
        "OK" if data["dependencies"]["git"] else "WARN",
        "git " + ("found" if data["dependencies"]["git"] else "missing: revisions and branches are unknown"),
    )
    cli, running = shutil.which("atipspec"), executable()
    same = bool(cli) and Path(cli).resolve() == Path(running).resolve()
    data["cli"] = {"running": running, "on_path": cli, "same": same}
    if same:
        check("cli", "OK", f"atipspec on PATH is this installation ({running})")
    elif cli:
        # Commands typed in a terminal would run another installation, possibly another version.
        check("cli", "WARN", f"atipspec on PATH ({cli}) is not this installation ({running}). Hooks and MCP use "
              "this one; put it first on PATH or reconnect from the one you want")
    else:
        check("cli", "WARN", "atipspec is not on PATH: connect writes the absolute path of this installation "
              f"({running}) into hooks and MCP; reconnect after moving the environment")
    try:
        ws = Workspace.load(root)
    except (OSError, ValueError, AtipSpecError) as exc:
        data["error"] = str(exc)
        check("workspace", "ERROR", str(exc))
        return data
    data["workspace"] = ws.config["id"]
    check("workspace", "OK", f"{ws.config['id']} with {len(ws.repos)} registered repositories")
    data["team_configuration"] = ws.manifest
    check("team configuration", "OK", f"shared settings from {ws.manifest}"
          + (f"; this machine's paths and preferences in {LOCAL} (not versioned)" if ws.local_settings else ""))
    if ws.ignored:
        # A personal value may tighten the team's, never loosen it: say which were not applied.
        check("personal preferences", "WARN", "Not applied, the team value stays: " + "; ".join(ws.ignored))
    check(
        "configuration",
        "OK",
        f"{len(ws.config['rules'])} workspace rules, context budget {ws.config['tokens']} tokens, "
        f"retention {ws.config.get('retention', 1000)} events, budgets {ws.config.get('budgets') or 'none'}",
    )
    data["permissions"] = {
        "root_writable": os.access(root, os.W_OK),
        "index_directory_writable": os.access(local(root, ".atipspec"), os.W_OK),
    }
    writable = all(data["permissions"].values())
    check("permissions", "OK" if writable else "ERROR", "workspace and .atipspec writable" if writable else
          "cannot write to the workspace or .atipspec")
    from ..legacy import diagnose as legacy_lines

    for path in [ws.root, *(ws.root / spec["path"] for spec in ws.repos.values() if spec["path"] != ".")]:
        label = (path.relative_to(ws.root).as_posix() + "/" if path != ws.root else "") + ".atipspec/config.yaml"
        for state, detail in legacy_lines(path, label):
            check("legacy configuration", state, detail)
            data.setdefault("legacy", []).append({"state": state, "detail": detail})
    data["migration"] = pending = pending_migration(ws)
    if pending:
        check("migration", "WARN", f"The file of tasks and decisions (schema {pending['schema']}) will be updated on next use to schema "
              f"{pending['target']}. A copy is made first in {pending['copy']}")
    if broken := damaged(ws):
        check("storage", "ERROR", "Damaged: " + ", ".join(broken) + ". Run atipspec index --rebuild for the index.")
    try:
        for name in CLIENTS:
            report = connect_project(ws, name, check=True, probe=probe)
            data["providers"][name] = report
            states = report["states"]
            if not report["available"]:
                state = "UNAVAILABLE"
            elif report["configured"]:
                state = "OK" if states["hooks"] == "SUPPORTED" else states["hooks"]
            else:
                state = "NOT_CONFIGURED"
            check(
                f"provider {name}",
                state,
                f"version {report['version'] or 'unknown'}; MCP {states['mcp']}; hooks {states['hooks']}; "
                f"usage {states['usage']}" + (f"; conflicts {report['conflicts']}" if report["conflicts"] else ""),
            )
        earlier, later = zip(*(behind(ws, name) for name in CLIENTS), strict=True)
        files, newer = sorted({f for its in earlier for f in its}), next((v for v in later if v), None)
        data["project_files"] = {"earlier": files, "later": newer}
        check("project files", "WARN" if files or newer else "OK",
              f"written by AtipSpec {newer}, later than this one: update the program ({update(newer)})" if newer else
              f"of an earlier version: {', '.join(files)}. Run atipspec init" if files else "of this version, or edited by a person")
        with connect(ws) as db:
            previous = get(db, "snapshot")
            result = refresh(db, ws) if not read_only else {**(view := monitor(db)), "coverage": view["repositories"]}
            require(result["snapshot"], "Not indexed yet: run `atipspec index`")
            data["index"] = {
                "previous": previous,
                "snapshot": result["snapshot"],
                "updated": previous != result["snapshot"],
                "fts5": result["fts5"],
                "integrity": db.execute("PRAGMA main.quick_check").fetchone()[0],
                "state_integrity": db.execute("PRAGMA state.quick_check").fetchone()[0],
                "files": result["files"],
            }
            check(
                "sqlite",
                "OK" if data["index"]["integrity"] == data["index"]["state_integrity"] == "ok" else "ERROR",
                f"{INDEX} {data['index']['integrity']}, {STATE} {data['index']['state_integrity']}",
            )
            check("index", "OK", f"{result['files']} files, snapshot {result['snapshot'][:12]}" + ", when it was last indexed" * read_only)
            check("fts", "OK" if result["fts5"] else "WARN",
                  "FTS5 search" if result["fts5"] else "FTS5 unavailable: literal search fallback")
            data["policies"] = {
                "workspace_rules": len(ws.config["rules"]),
                "current": db.execute(
                    "SELECT COUNT(*) FROM nodes WHERE kind='policy' AND state='current'"
                ).fetchone()[0],
                "knowledge": result["coverage"][ws.config["knowledge"]]["status"],
            }
            check(
                "knowledge",
                "OK" if data["policies"]["knowledge"] == "present" else "ERROR",
                f"knowledge repository {ws.config['knowledge']} is {data['policies']['knowledge']}",
            )
            data["repositories"] = result["coverage"]
            missing = [r for r, info in result["coverage"].items() if info["status"] != "present"]
            check("repositories", "WARN" if missing else "OK",
                  "partial coverage: " + ", ".join(missing) if missing else "all registered repositories present")
            data["limits"] = result["limits"]
            data["issues"] = result["issues"]
            check("memory", "WARN" if result["issues"] else "OK",
                  f"{len(result['issues'])} conflicts or broken references" if result["issues"] else "consistent")
            sessions = agents(db)
            data["agents"] = len(sessions)
            check("agents", "OK" if sessions else "UNKNOWN",
                  f"{len(sessions)} sessions observed" if sessions else "no client session observed yet. If you already used one here, its hooks "
                  "do not act: trust the project in the client, and ask whether your company manages its settings")
            data["ok"] = not any(item["state"] == "ERROR" for item in checks)
            data["healthy"] = data["ok"] and not data["issues"]
    except (OSError, ValueError, AtipSpecError, sqlite3.Error, TypeError) as exc:
        data["error"] = str(exc)
        check("index", "ERROR", str(exc))
    data["effects"] = definitions()
    data["limitations"] = [
        "Enforcement covers tool calls the client sends to hooks; shell side effects are classified, not sandboxed.",
        "Decisions bind to a task, its session, action, files and risk locally; they are not signatures. "
        "Integration into protected branches needs CI and repository rules.",
        "Token usage is measured only where the provider reports it (Codex PostModelRequest); otherwise estimated.",
        "SQLite coordinates one machine. Teams share knowledge through Git, not through the local state.",
    ]
    return data
