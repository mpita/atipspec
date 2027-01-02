"""Shared, bounded service for CLI, MCP, hooks, terminal monitor and dashboard.

Every operation declares its effect and the origins allowed to call it. The check
runs here, so a new entry point cannot bypass it: an approval can only come from the
local CLI, and MCP or hook callers can never write approvals or integration files.
"""

from __future__ import annotations

import json

from ..errors import AtipSpecError
from ..trust import canonical, digest
from . import approvals, given, looked, policy, specs, tracking
from .clients import describe
from .context import Budget, context
from .coordinator import begin, coordinate, finish
from .graph import find, impact, inside, mark_drafts, resolve, walk
from .index import complete, refresh
from .lifecycle import cancel, checkpoint, entitle, external_changes, restore, take_back
from .records import check_evidence, handoff, locate, project_evidence, resume, verify
from .store import (
    CorruptIndex,
    agents,
    connect,
    elapsed,
    emit,
    event_scope,
    events,
    get,
    monitor,
    preserve_corrupt_index,
    put,
    tasks,
    transaction,
)
from .workspace import Workspace, require

ANY = ("cli", "mcp", "hook", "monitor", "dashboard")
DECISIONS = ("approve", "reject", "changes", "redirect", "scope", "reopen")
# Operations that accept or close work: refused while a legacy `trust: required` is present.
ACCEPTING = ("finish", "approve")
MOST = 100  # specifications, and decisions, that are read to say what there is about a folder

# operation: (effect, allowed origins, needs a fresh projection, write transaction)
OPERATIONS = {
    "provider": ("read", ANY, False, False),
    "index": ("index", ("cli", "mcp"), False, True),
    **dict.fromkeys(("init", "register", "locate", "share"), ("index", ("cli",), False, True)),
    "status": ("read", ANY, True, True),
    "search": ("read", ANY, True, True),
    "graph": ("read", ANY, True, True),
    "context": ("read", ANY, True, True),
    "task": ("read", ANY, True, True),
    "tasks": ("read", ANY, False, False),
    "show": ("read", ANY, False, False),
    "agents": ("read", ANY, False, False),
    "events": ("read", ANY, False, False),
    "review": ("read", ANY, True, True),
    "examine": ("state", ("cli",), True, True),
    "approvals": ("read", ANY, False, False),
    "evidence": ("read", ANY, True, True),
    "verify": ("state", ("cli", "mcp"), True, True),
    "begin": ("state", ("cli", "mcp"), True, True),
    "finish": ("state", ("cli", "mcp"), True, True),
    "checkpoint": ("state", ("cli", "mcp"), True, True),
    "handoff": ("state", ("cli", "mcp"), True, True),
    "resume": ("state", ("cli", "mcp"), True, True),
    "cancel": ("state", ("cli",), True, True),
    "withdraw": ("state", ("cli",), True, True),
    "title": ("state", ("cli",), False, True),
    "looks": ("state", ("cli",), False, True),
    **dict.fromkeys(("approve", "reject", "changes", "redirect"), ("approval", ("cli",), False, True)),
    **dict.fromkeys(("scope", "reopen"), ("approval", ("cli",), True, True)),
}


def execute(ws: Workspace, command: str, *, origin="cli", **args):
    require(command in OPERATIONS, f"Unknown operation {command}")
    require(origin in OPERATIONS[command][1], f"{command} is not available from {origin}")
    if origin == "mcp" and command in ("begin", "checkpoint", "resume"):
        args = _as_caller(ws, command, args)
    with event_scope(source=origin, provider=args.get("client")):
        if command in DECISIONS or command == "cancel":
            args["origin"] = origin
            args.setdefault("interactive", False)
        if command in ACCEPTING:
            approvals.refuse_legacy_trust(ws)
        result = dispatch(ws, command, **args)
        if origin == "mcp":
            _account(ws, command, result, args)
        return result


def _as_caller(ws, command, args):
    """Bind an MCP call to the session that makes it. The server does not know its client's session, and
    a model can only guess it: the client's own hook announced this exact call a moment ago."""
    with connect(ws) as db:
        found = tracking.caller(db, tracking.call_digest("mcp__atipspec__" + command, args))
        if command in ("checkpoint", "resume"):
            _not_live_elsewhere(db, ws, args["key"], found)
        if command == "checkpoint":
            return args
        if found:
            return {**args, "client": found[0], "session": found[1]}
        # Inventing a session here would reserve files against the very client that asked.
        observed = [a for a in agents(db) if a["status"] == "active" and args.get("client") in (None, a["provider"])]
        require(
            args.get("session") or not observed,
            "AtipSpec cannot tell which session makes this call: its hook did not announce it. Repeat it with the "
            "client and session of this conversation (the agents tool lists them), or run doctor to check the hooks.",
        )
    return args


def _not_live_elsewhere(db, ws, key, caller, instead=None):
    """An agent may not pause or take over a task another live session is working on. ``instead`` is how the
    caller says it takes the task on purpose."""
    task = tracking.load_task(db, key, optional=True)
    if not task or not task.get("session") or caller == (task["provider"], task["session"]):
        return
    row = db.execute(
        "SELECT status, updated FROM agents WHERE provider=? AND session=?", (task["provider"], task["session"])
    ).fetchone()
    live = row and row["status"] == "active" and elapsed(row["updated"]) < ws.config.get("idle_seconds", 120)
    require(
        not live or task["status"] in ("interrupted",),
        f"Another live session is working on this task ({task['provider']} session {task['session']}). Ask that client "
        + (f"to checkpoint it. To take it over on purpose, say your session:\n  {instead}" if instead else
           f"to checkpoint it, or ask the person to run: atipspec checkpoint {task['id']}"),
    )


def _account(ws, command, result, args=None):
    """Count MCP calls and the size of what they return to the model (H05). A query repeated with
    the same arguments while nothing changed returns nothing new: it is counted as redundant."""
    size = Budget.estimate(json.dumps(result, ensure_ascii=False, default=str))
    with connect(ws) as db:
        signature = digest(canonical({"op": command, "args": args or {}, "snapshot": get(db, "snapshot")}))
        recent = get(db, "recent_queries") or []
        redundant = OPERATIONS[command][0] == "read" and signature in recent
        put(db, "recent_queries", [*recent[-49:], signature])
        emit(db, "mcp.called", operation=command, estimated_tokens=size, confidence="CONFIRMED", redundant=redundant)


def _rebuild(ws, **preserved):
    try:
        with connect(ws) as db:
            return {**refresh(db, ws, rebuild=True), **preserved, "evidence_relinked": _relink(db, ws)}
    except CorruptIndex:
        if preserved:
            raise
        # Only the derived index is moved aside. Tasks, evidence and approvals stay in state.db.
        return _rebuild(ws, preserved=preserve_corrupt_index(ws))


def _relink(db, ws):
    """Project again the evidence that still matches the rebuilt snapshot (graph links only)."""
    linked = 0
    for (key,) in db.execute("SELECT id FROM records WHERE kind='evidence' ORDER BY at DESC LIMIT 200").fetchall():
        try:
            project_evidence(db, key, check_evidence(db, ws, key), ws=ws)
            linked += 1
        except (AtipSpecError, OSError, ValueError):
            continue
    return linked


def dispatch(ws: Workspace, command: str, **args):
    if command == "provider":
        return describe(ws, **args)
    if command == "index" and args.get("rebuild"):
        return _rebuild(ws)
    _, _, fresh, write = OPERATIONS[command]
    with connect(ws) as db:
        if command == "index":
            return refresh(db, ws, asked=True, **args)
        if command in ("init", "register", "locate", "share"):
            return {"workspace": ws.config, "team_configuration": ws.manifest, "local": bool(ws.local_settings),
                    "ignored_preferences": list(ws.ignored), "index": refresh(db, ws)}
        # A paused task is shown with what changed since, so its suggested resume runs.
        if fresh or command == "show" and tracking.paused(tracking.show(db, args["key"])):
            refresh(db, ws)
        if command == "verify":
            return verify(db, ws, **args)
        if command == "finish":
            with transaction(db, write=True):
                return finish(db, ws, **args)
        if command == "evidence":
            record = check_evidence(db, ws, **args)
            project_evidence(db, args["key"], record, ws=ws)
            return record
        with transaction(db, write=write):
            if fresh and not complete(db):  # another session began to read it all again since then: nobody answers from a part
                refresh(db, ws)
            return _operation(db, ws, command, args)


# Operations that are one function of the engine.
PLAIN = {"examine": specs.review, "checkpoint": checkpoint, "cancel": cancel, "withdraw": take_back, "title": entitle, "looks": specs.who_looks, "begin": begin, "search": find,
         "context": context, "task": coordinate}
READS = {"tasks": tasks, "agents": agents, "approvals": approvals.listing, "events": events}


def _operation(db, ws, command, args):
    if command in PLAIN:
        return PLAIN[command](db, ws, **args)
    if command in READS:
        return READS[command](db, **args)
    if command == "show":
        task = tracking.show(db, args["key"])
        task["requests"] = tracking.requests(db, task)
        if note := tracking.required_task(db, task["id"]).get("_note"):
            task["note"] = note
        task["turn_log"] = tracking.turn_log(db, task["id"])
        if tracking.paused(task):
            task["drift"] = external_changes(db, ws, task["checkpoint"])
        return task
    if command in DECISIONS:
        return getattr(approvals, command)(db, ws, **args)
    if command == "review":
        return {
            "issues": monitor(db)["issues"],
            "approvals": approvals.listing(db, limit=20),
            "tasks": [
                t
                for t in tasks(db)
                if t["status"] in ("failed", "blocked", "waiting_approval", "verification_pending", "interrupted",
                                   "implemented")
                or (t["risk"] in ("CRITICAL", "HIGH") and t["status"] not in tracking.TERMINAL)
                or (t.get("memory_review") and t["status"] == "completed")
            ],
        }
    if command == "status":
        return {**monitor(db, **args), **specs.loose(db, ws)}
    if command == "graph":
        start = resolve(db, ws, args.pop("start"), args.pop("cwd", None))
        found = walk(db, start, **args)
        mark_drafts(db, ws, found["nodes"])
        if args.get("direction", "out") != "out":
            found.update(impact(db, ws, start, **{k: args[k] for k in ("depth", "relation", "history") if k in args}))
            if start.startswith("file:"):
                file = start.partition("#")[0]
                found["criteria"] = specs.naming_file(db, ws, file)
                # What the assistant has to know before it changes this file, so that it asks well the first time.
                found["authorized_before"] = sorted({w for why in policy.guarded(db, ws, [file]).values() for w in why} or (
                    {"authorization"} if policy.unread_access(db, ws, [file]) else ()))
                known = [(ac, looked.seen(one)) for its in looked.held(db, ws, tracking.footprint(db)).values() for ac, one in its.items() if file in one["files"]]
                found["looked_at"], found["never_looked"] = (sorted({ac for ac, seen in known if seen is which}) for which in (True, False))
            elif (files := inside(db, start)) is not None:
                pages = specs.pages_naming(db, files)
                found["criteria"], found["criteria_more"] = specs.naming_file(db, ws, *files, most=MOST), max(0, len(pages) - MOST)
                found["decisions"], found["decisions_more"] = given.of_folder(db, ws, start, pages, MOST)
        return found
    if command == "handoff":
        state = args.pop("state")
        return handoff(db, ws, coordinate(db, ws, **args), state)
    if command == "resume":
        key = args["key"]
        require(isinstance(key, str), "Expected a checkpoint, handoff or task ID")
        if len(key) <= 32 or locate(ws, "checkpoint", key, required=False):
            return restore(db, ws, **args)
        require(not args.get("reconcile") and not args.get("client") and not args.get("session"),
                "Handoff records take no resume options")
        return resume(db, ws, key)
