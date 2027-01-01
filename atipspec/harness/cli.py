"""Workspace commands share the installed entry point with optional guided delivery."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from contextlib import nullcontext
from pathlib import Path

from ..errors import AtipSpecError
from ..roles import ROLES
from ..trust import read_regular
from ..ui import visible
from .approvals import agent_marker
from .clients import CLIENTS
from .policy import ACTIONS, FACTORS
from .store import clean_text
from .workspace import (LOCAL, MANIFEST, Unusable, Workspace, decode, discover, local, outer_workspace, require,
                        setup_lock)


def short(parser, view):
    """This command prints a summary, and the whole record with --json."""
    parser.add_argument("--json", action="store_true", dest="as_json", help="the whole record instead of a summary")
    parser.set_defaults(summary=view)


MEANT = "without it, the task of this session or the only one that fits"


def graph_arguments(graph, default_direction="out"):
    graph.add_argument("start")
    graph.add_argument("--direction", choices=("in", "out", "both"), default=default_direction)
    graph.add_argument("--depth", type=int, default=1)
    graph.add_argument("--limit", type=int, default=80)
    graph.add_argument("--relation")
    graph.add_argument("--history", action="store_true")


def register(commands):
    group = commands.add_parser("workspace", help="local agent workspace, memory, impact and verification")
    group.add_argument("--root", type=Path, help="workspace directory (default: current directory)")
    sub = group.add_subparsers(dest="operation", required=True)
    init = sub.add_parser("init", help="add a workspace without changing guided deliveries")
    init.add_argument("--shared", metavar="DIR",
                      help="use the team configuration published in this knowledge checkout")
    locate = sub.add_parser("locate", help="record where a repository lives on this machine (local.json)")
    locate.add_argument("name")
    locate.add_argument("path")
    sub.add_parser("share", help="publish the team configuration in the knowledge repository")
    back = sub.add_parser("restore", help="list the copies of the tasks and decisions of this machine, or put one back (a person at a terminal)")
    back.add_argument("copy", nargs="?", help="one of the listed copies; what is there now is copied first")
    short(back, "message")
    sub.add_parser("discover", help="suggest local projects and technologies")
    repo = sub.add_parser("register", help="register one repository, present or absent")
    repo.add_argument("name")
    repo.add_argument("path")
    repo.add_argument("--team", action="append", dest="teams", default=[])
    repo.add_argument("--depends", action="append", default=[])
    repo.add_argument("--knowledge", action="store_true")
    repo.add_argument("--partial", action="store_true")
    sub.add_parser("remember", help="upsert an entity from JSON on stdin or a local path").add_argument(
        "source", nargs="?", default="-"
    )
    status = sub.add_parser("status", help="show coverage, diagnostics and recent metrics")
    short(status, "status")
    short(repo, "indexed")
    sub.add_parser("index", help="refresh the derived graphs").add_argument("--rebuild", action="store_true")
    search = sub.add_parser("search", help="search current and observed nodes")
    search.add_argument("query")
    search.add_argument("--history", action="store_true")
    search.add_argument("--limit", type=int, default=15)
    graph = sub.add_parser("graph", help="bounded dependency and impact query")
    graph_arguments(graph)
    for name, said in (
        ("context", "retrieve relevant current context"),
        ("task", "evaluate risk and select an adaptive workflow"),
        ("begin", "start a scoped client edit and record its baseline"),
        ("handoff", "save a portable state transfer"),
    ):
        parser = sub.add_parser(name, help=said)
        parser.add_argument("goal")
        parser.add_argument("--budget", type=int)
        parser.add_argument("--depth", type=int, default=1)
        if name == "context":
            parser.add_argument("--ref", action="append", dest="refs", default=[])
            parser.add_argument("--independent", action="store_true")
            parser.add_argument("--restart", action="store_true")
            parser.add_argument("--history", action="store_true")
            parser.add_argument("--goal-changed", action="store_true")
            continue
        parser.add_argument("--file", dest="files", action="append", default=[], help="file:<repository>:<path>")
        parser.add_argument("--factor", dest="factors", action="append", choices=sorted(FACTORS), default=[])
        if name == "begin":
            parser.add_argument("--client", choices=sorted(CLIENTS))
            parser.add_argument("--session")
            parser.add_argument(
                "--criterion", dest="criteria", action="append", default=[], help="required JUnit test ID"
            )
            continue
        parser.add_argument("--action", choices=ACTIONS, default="edit")
        if name == "handoff":
            parser.add_argument("--state", default="-", help="structured state JSON path or stdin")
        else:
            parser.add_argument("--role", choices=sorted(ROLES))
            parser.add_argument("--client", choices=sorted(CLIENTS))
    sub.add_parser("verify", help="check the indexed content and bind optional JUnit results").add_argument(
        "--report", action="append", dest="reports", default=[]
    )
    finish = sub.add_parser("finish", help="verify the observed edit against its baseline and scope")
    finish.add_argument("key", nargs="?", help=f"task or execution ID; {MEANT}")
    finish.add_argument("--report", action="append", dest="reports", default=[])
    finish.add_argument("--unchecked", action="store_true", help="end although nobody checked what is marked [manual]")
    finish.add_argument("--checked", metavar="HOW", help="how you checked what is marked [manual]")
    finish.add_argument("--evidence", action="append", default=[], metavar="FILE",
                        help="a picture or a report of what you saw, in .atipspec/tmp/ (repeatable): it ends what the person left to you")
    finish.add_argument("--json", action="store_true", dest="as_json", help="the whole receipt instead of a summary")
    resume = sub.add_parser("resume", help="validate and resume an open task, a checkpoint or a handoff")
    resume.add_argument("key", nargs="?", help=f"task ID, checkpoint SHA-256 or handoff SHA-256; {MEANT}")
    resume.add_argument("--client", choices=CLIENTS)
    resume.add_argument("--session")
    resume.add_argument(
        "--reconcile", action="store_true", help="accept reviewed external changes to the task's scope or references"
    )
    sub.add_parser("evidence", help="check local evidence against the current snapshot").add_argument("key")
    sub.add_parser("provider", help="display capabilities and MCP configuration").add_argument(
        "name", choices=CLIENTS
    )
    sub.add_parser("events", help="read the latest workspace events").add_argument(
        "--after", type=int, help="follow the log from this sequence number instead"
    )
    sub.add_parser("mcp", help="serve local MCP tools over stdio")
    sub.add_parser("dashboard", help="start loopback monitoring").add_argument("--port", type=int, default=8765)
    register_shortcuts(commands, sub)


def register_shortcuts(commands, sub):
    described = {action.dest: action.help for action in sub._choices_actions}

    def operation(name, help_text, *, target=None, shared=None, view=None):
        parents = [sub.choices[shared]] if shared else []
        parser = commands.add_parser(name, help=help_text, parents=parents, add_help=not parents)
        parser.add_argument("--root", type=Path, help="workspace directory")
        parser.set_defaults(operation=target or name)
        if view:
            short(parser, view)
        return parser

    views = {"sync": "indexed", "index": "indexed", "search": "search", "begin": "begun", "resume": "resume"}
    for name in ("sync", "index", "graph", "search", "begin", "finish", "resume"):
        target = "index" if name == "sync" else name
        shortcut = operation(name, described[target], target=target, shared=target, view=views.get(name))
        if name == "finish":
            shortcut.set_defaults(summary="receipt")  # `workspace finish` keeps printing JSON
    traced = operation("impact", "what uses a file, symbol or entity, and its tests", target="graph", view="impact")
    graph_arguments(traced, "in")
    approve = operation("approve", "approve the decision that waits for you (a person at an interactive terminal)",
                        view="approved")
    approve.add_argument("key", nargs="?", help="task ID; needed when several decisions wait")
    approve.add_argument("--note", help="a note for the record")
    own = approve.add_mutually_exclusive_group()
    own.add_argument("--no-tdd", action="store_true", help="let that task go on without tests that fail first")
    own.add_argument("--no-tests", metavar="WHY", help="accept that the task ends without tests, and say why; it never counts as passed")
    own.add_argument("--seen", action="store_true", help="say that you checked what that task marks [manual]")
    approve.add_argument("--as", dest="approver", help="your name (default: local user name)")
    task = operation("task", "inspect, assess, approve or cancel a task")
    verbs = task.add_subparsers(dest="verb", required=True)
    shown = verbs.add_parser("show", help="task state, turns, checks and evidence")
    shown.add_argument("key", nargs="?", help=f"task ID; {MEANT}")
    shown.add_argument("--root", type=Path, default=argparse.SUPPRESS, help="workspace directory")
    short(shown, "show")
    short(verbs.add_parser("assess", parents=[sub.choices["task"]], add_help=False, help="evaluate a proposed change"), "begun")
    cancel = verbs.add_parser("cancel", help="close an open task without completing it")
    cancel.add_argument("key")
    cancel.add_argument("--reason", default="cancelled by user")
    short(cancel, "show")
    back = verbs.add_parser("withdraw", help="do without an action that waits for a decision and did not run; approves nothing")
    back.add_argument("key", nargs="?", help=f"task ID; {MEANT}")
    short(back, "message")
    for verb, text in (
        ("approve", "approve the pending HIGH or CRITICAL action; the work continues"),
        ("changes", "send it back with the modifications you want (--note)"),
        ("redirect", "propose an alternative or a new direction (--note)"),
        ("scope", "change which files the task may touch (--file)"),
        ("reject", "reject it; the task stops until reopened or cancelled"),
        ("reopen", "return a blocked, rejected or waiting task to work"),
    ):
        decision = verbs.add_parser(verb, help=f"{text} (a person at an interactive terminal)")
        decision.add_argument("key")
        decision.add_argument("--note", help="your decision, the changes or the alternative")
        short(decision, {"approve": "approved", "reopen": "message"}.get(verb, "show"))
        if verb != "reopen":
            decision.add_argument("--as", dest="approver", help="your name (default: local user name)")
        if verb == "scope":
            decision.add_argument("--file", dest="files", action="append", default=[], help="file:<repository>:<path>")
    from .tracking import STATES

    listed = operation("tasks", "list tracked tasks", view="tasks")
    listed.add_argument("--status", choices=STATES)
    operation("approvals", "list recorded approvals", view="approvals").add_argument("--task", dest="task_id")
    operation("agents", "list observed agent sessions", view="agents")
    checkpoint = operation("checkpoint", "pause a task and capture its state", view="checkpoint")
    checkpoint.add_argument("key", nargs="?", help=f"task ID; {MEANT}")
    checkpoint.add_argument("--pending", action="append", default=[])
    titled = operation("title", "give a task the name that people read in every view", view="show")
    titled.add_argument("text", help="a few words about the work")
    titled.add_argument("key", nargs="?", help=f"task ID; {MEANT}")
    looks = operation("looks", "keep who looks at what no test proves, as the person said once", view="message")
    looks.add_argument("by", nargs="?", choices=("person", "assistant"), help="without it: who does now")
    looks.add_argument("--with", dest="tool", metavar="WHAT", help="what the assistant looks with, such as a browser")
    doctor = operation("doctor", "check local setup, index and provider availability", view="doctor")
    connect = operation("connect", "configure one project integration", view="connection")
    connect.add_argument("name", choices=CLIENTS)
    for flag in ("dry-run", "project", "check", "disconnect", "probe"):
        connect.add_argument("--" + flag, action="store_true")
    disconnect = operation("disconnect", "remove exactly what connect added for one client", view="connection")
    disconnect.add_argument("name", choices=CLIENTS)
    disconnect.add_argument("--dry-run", action="store_true")
    doctor.add_argument("--probe", action="store_true")
    operation("hook", "receive a provider hook on stdin").add_argument("name", choices=CLIENTS)
    monitor = operation("monitor", "watch local activity and task evidence")
    monitor.add_argument("--web", action="store_true")
    monitor.add_argument("--open", action="store_true", dest="open_browser")
    monitor.add_argument("--port", type=int, default=8765)
    monitor.add_argument("--json", action="store_true", dest="as_json")
    monitor.add_argument("--once", action="store_true")
    monitor.add_argument("--filter", dest="task_filter")


def _hook(options) -> int:
    """Hook entry point. Everything, including resolving --root, runs inside the failure guard."""
    from .hooks import handle_hook

    raw = getattr(sys.stdin, "buffer", sys.stdin).read(1_000_001)
    raw = raw if isinstance(raw, str) else raw.decode("utf-8", "replace")
    try:
        payload = decode(raw)
        root = (options.get("root") or _project(payload.get("cwd"))).resolve(strict=True)
        response = handle_hook(Workspace.load(root), options["name"], payload)
    except Exception as exc:  # noqa: BLE001 - never leak payloads, paths or tracebacks
        print("AtipSpec" + (f": {visible(str(exc))}" if isinstance(exc, Unusable) else
                            " hook validation failed. Run atipspec doctor."), file=sys.stderr)
        # Exit 2 blocks a tool call (fail closed). On Stop it would force the model to keep
        # going and on UserPromptSubmit it would drop the prompt, so other events fail open.
        return 2 if '"PreToolUse"' in raw else 0
    print(json.dumps(response, ensure_ascii=False))
    return 0


def _project(cwd=None) -> Path:
    """The workspace a client session runs in, without a path written into shared configuration:
    the nearest workspace above the session directory (Claude Code also names it)."""
    from .workspace import find_root

    for start in (cwd, os.environ.get("CLAUDE_PROJECT_DIR"), os.getcwd()):
        if isinstance(start, str) and start and Path(start).is_dir():
            found = find_root(Path(start))
            if found:
                return found
    return Path.cwd()


def _nested(root):
    """A workspace inside another is a person's call: the rules of the outer one do not reach it. Refuses an
    agent; for a person, gives the warning."""
    if any((root / file).is_file() for file in (MANIFEST, LOCAL)) or not (outer := outer_workspace(root)):
        return None
    require(not agent_marker(), f"This folder is inside the AtipSpec workspace {outer}: work there. "
                                "Only a person, in a terminal, may set up another one here.")
    return f"Warning: this folder is inside the AtipSpec workspace {outer}, whose rules do not apply here."


def run(args) -> int:
    from . import approvals
    from .memory import remember, ruled
    from .service import DECISIONS, _not_live_elsewhere, execute
    from .store import connect

    from .render import CODE_VIEWS, VIEWS, no_tasks

    options = vars(args).copy()
    options.pop("command")
    op = options.pop("operation")
    quiet = options.pop("quiet", False)
    as_json = options.pop("as_json", False) if op != "monitor" else False
    # The same answer at a terminal and through a pipe.
    view = options.pop("summary", None)
    if op in ("tasks", "status"):
        options["limit"] = None  # totals and --json cover every task; other readers keep their bound
    if op == "hook":
        return _hook(options)
    # The hook that asks the person finds the workspace from the session folder: so does the command.
    above = op in ("mcp", "approve", "search", "graph", "examine") or options.get("verb") == "approve"
    given = options.pop("root", None)
    root = (given or (_project() if above else Path.cwd())).resolve(strict=True)
    if "verb" in options:
        verb = options.pop("verb")
        op = "task" if verb == "assess" else verb
    if op in (*DECISIONS, "cancel"):
        # Recorded only for a person at a terminal; agents run without one (and hooks deny it).
        options["interactive"] = sys.stdin.isatty()
    if op == "looks":
        from .approvals import agent_marker

        # What a person chose only they change: at their terminal, and not in a process that an assistant started.
        options["person"] = sys.stdin.isatty() and not agent_marker()

    def document(source):
        return decode(sys.stdin.read() if source == "-" else read_regular(local(root, source)))

    if op == "doctor":
        from .doctor import diagnose

        result = diagnose(root, **options)
    elif op == "discover":
        result = discover(root)
    else:
        shared = options.pop("shared", None) if op == "init" else None
        if op == "init" and (warning := _nested(root)):
            print(warning, file=sys.stderr)
        with setup_lock(root) if op == "init" else nullcontext():
            if shared:
                ws = Workspace.join(root, shared)
            else:
                ws = Workspace.initialize(root) if op == "init" else Workspace.plain(root) if op == "verify" else Workspace.load(root)
        if op == "restore":
            print(_restore(ws, options["copy"], as_json))
            return 0
        if op in ("locate", "register"):
            ws = getattr(ws, op)(**options)
            options = {}
        if op == "share":
            ws = ws.share()
        if op == "monitor":
            from .monitor import run_monitor

            return run_monitor(ws, **options)
        if op == "mcp":
            from .mcp import serve

            serve(root, getattr(sys.stdin, "buffer", sys.stdin), sys.stdout)
            return 0
        if op == "dashboard":
            from .dashboard import serve_dashboard

            serve_dashboard(root, options["port"])
            return 0
        if op in ("show", "checkpoint", "resume", "finish", "examine", "title", "withdraw"):
            from .records import locate
            from .tracking import meant

            key = options["key"]
            # With an ID only resume needs it, and a handoff record takes no client or session.
            if key and op == "examine":
                with connect(ws) as db:
                    caller = meant(db, op, {"key": key})
                    if caller.get("session"):  # an agent does not say of another live session that its work passes
                        _not_live_elsewhere(db, ws, key, (caller["client"], caller["session"]))
            if key is None or op == "resume" and (len(key) <= 32 or locate(ws, "checkpoint", key, required=False)):
                with connect(ws) as db:
                    named = options.get("session")
                    options = meant(db, op, options, root=given)
                    if op == "resume" and not named:
                        _not_taking(db, ws, options, given)
        if op == "handoff":
            options["state"] = document(options["state"])
        if op == "graph":
            options["cwd"] = str(Path.cwd())
        if view == "impact" and options["direction"] == "out":
            view = None  # outgoing edges are not users: the record says them
        query, limit = options.get("query"), options.get("limit")
        if view == "search" and not as_json and limit == 15:
            options["limit"] = 100  # to count what the summary leaves out
        if op == "remember":
            entity = document(options["source"])
            if approvals.agent_marker() and (rule := ruled(ws, entity)):
                # Its client asks the person before an editor writes that file, and here it would be known only when the work ends.
                raise AtipSpecError(f"{rule} is a rule of this project that is in force, and a person decides before it changes. Change "
                                    f".atipspec/memory/{rule}.json with your editor: they are asked then")
            path = remember(ws, entity)
            result = {"source": path, "index": execute(ws, "index")}
        elif op in ("connect", "disconnect"):
            from .integrations import connect_project

            result = connect_project(ws, **options, **{"disconnect": True} if op == "disconnect" else {})
        else:
            result = execute(ws, op, **options)
    if quiet:
        return 0  # `init --guided` has already said what it did
    if view == "resume" and not as_json and "task_id" in result:  # a handoff record is read whole
        from .lifecycle import resumed

        view, result = "message", {"message": resumed(ws, result["task_id"])}
    if view in ("search", "impact") and not as_json:
        from .graph import unread

        with connect(ws) as db:
            notes = unread(db)
        print(CODE_VIEWS[view](result, query if view == "search" else result["path"] or result["start"], notes))
    elif view == "tasks" and not as_json and not result and options.get("status"):
        total = len(execute(ws, "tasks", limit=None))
        print(no_tasks(options["status"], total))
    elif view in VIEWS and not as_json:
        print(VIEWS[view](result))
    else:
        print(visible(json.dumps(result, indent=2, ensure_ascii=False)))
    if not isinstance(result, dict):
        return 0
    if op in ("doctor", "connect", "disconnect"):
        return 0 if result["ok"] else 1
    if op == "task" and result["workflow"]["status"] != "ready":
        return 2  # an assessment that is not plainly ready needs attention
    if op == "begin" and result["workflow"]["status"] not in ("ready", "isolation-required"):
        return 2  # HIGH work may start, prepared in isolation and reviewed before integration
    if op in ("verify", "finish") and result["result"] not in ("passed", "discarded", "looked"):
        return 1 if result["result"] == "failed" else 2
    return 0


def _restore(ws, name, as_json):
    """The copies of the state, or what putting one back did. It changes what people decided: only one of them does it."""
    from .store import COPIES, copies, restore_state

    if not name:
        found = copies(ws)
        if as_json:
            return visible(json.dumps(found, indent=2, ensure_ascii=False))
        return "\n".join([*(f"{c['copy']}  {c.get('unreadable') or str(c['tasks']) + ' tasks'}" for c in found), "To put one back: atipspec workspace restore COPY"]
                         if found else [f"There are no copies. AtipSpec makes one in {COPIES}/ before it updates that file."])
    require(sys.stdin.isatty() and not agent_marker(), "Only a person, in their own terminal, puts a copy back")
    done = restore_state(ws, name)
    if as_json:
        return visible(json.dumps(done, indent=2, ensure_ascii=False))
    return (f"Restored    {name}: {done['tasks']} tasks\n" + (f"Before      {done['before']}\n" if done["before"] else "")
            + "To go back to an earlier AtipSpec, install it now, before you open your assistant.")


def _not_taking(db, ws, options, root):
    """A session AtipSpec knows, read from the environment, does not take a task from a live one unasked."""
    from .service import _not_live_elsewhere
    from .tracking import resume_command, rooted

    key, client, session = options["key"], options.get("client"), options.get("session")
    if not db.execute("SELECT 1 FROM agents WHERE provider=? AND session=?", (client, session)).fetchone():
        return
    flags = " --reconcile" if options.get("reconcile") else ""
    command = resume_command({"id": key, "provider": client, "session": session}, flags)
    _not_live_elsewhere(db, ws, key, (client, session), rooted(command, root))


def compatible(args):
    """Preserve guided slugs and installation flags. A workspace-only project needs no guided config."""
    root = Path.cwd()
    dot = root / ".atipspec"
    available = (dot / "workspace.json").is_file()
    guided = (dot / "config.yaml").is_file()
    command = args.command
    opts = {}
    if command == "init":
        if not guided:  # there, nothing creates a workspace but `run`, which looks as well
            _nested(root)  # refuses before anything is written; who creates the workspace says the warning
        if args.workspace:
            if args.client or args.language or args.name or args.guided:
                raise ValueError("Use guided init for --guided, --client, --language or --name")
        elif args.client or args.language or args.name or guided:
            return None
        elif args.guided or (not available and (
                any((dot / part).exists() for part in ("framework", "deliveries", "contract.md"))
                or (dot / "specs").is_dir() and not any((dot / "specs").glob("*.md")))):
            # The guided setup, plus a lightweight workspace. What is left of one is for it to report. The pages
            # of specs/ alone are of daily work: a project that did not keep workspace.json.
            from ..install import init_project

            init_project(root)
            opts = {"quiet": True}
        else:
            from .integrations import setup_project

            return setup_project(root)
    elif command == "status":
        if args.slug or (not args.workspace and (guided or not available)):
            return None
        opts = {"as_json": args.format == "json", "summary": "status"}
    elif command == "context":
        if not args.workspace and (guided or not available):
            return None
        if args.out or args.summary or args.task or args.role:
            raise ValueError("Use guided context for delivery-specific options")
        opts = {"goal": args.slug, "refs": args.ref, **{k: getattr(args, k) for k in ("depth", "history", "budget")}}
    else:
        if args.slug:
            if command == "verify" and args.report:
                raise ValueError("Guided verification reads reports from the approved plan")
            return None
        if command == "verify":
            if args.task or args.timeout != 1800:
                raise ValueError("Specify a delivery slug for guided verification")
            opts = {"reports": args.report, "as_json": args.as_json, "summary": "verified"}
        if command == "review":
            result = {k: getattr(args, k) for k in ("passed", "findings", "minor", "note", "security")}
            if args.out:
                raise ValueError("Specify a delivery slug for a review packet")
            if args.task is not None:
                command, opts = "examine", {"key": args.task or None, "summary": "message", **result}
            elif any(result.values()):
                raise ValueError("Say which task was reviewed: atipspec review --task ID")
    # An agent works in any folder of the project; the other names here belong to the one where they run.
    asked = argparse.Namespace(command=command, operation=command, root=None if command == "examine" else root, **opts)
    if command != "verify":
        return run(asked)
    try:
        asked.reports = [_inside(root, name) for name in args.report]
        return run(asked)
    except (AtipSpecError, OSError, ValueError, sqlite3.Error) as exc:  # nothing was looked at: it is no failed test
        said = clean_text(str(exc).replace(str(root.resolve()), "."), 400)
        if args.as_json:
            print(json.dumps({"result": "error", "error": said}, ensure_ascii=False))
        print(f"AtipSpec: error: {said}", file=sys.stderr)
        return 2


def _inside(root, name):
    """A report as the workspace names it, however who runs this wrote it: `./junit.xml`, or its whole path."""
    path = Path(os.path.normpath(name))
    folder = next((folder for folder in (root, root.resolve()) if path.is_relative_to(folder)), None)
    return (path.relative_to(folder) if folder else path).as_posix() if name else ""
