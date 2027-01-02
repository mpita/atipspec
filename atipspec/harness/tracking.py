"""Local cooperative reservations and versioned task projections.

The transaction boundary belongs to the service. A remote implementation would
need its own shared compare-and-swap and leasing primitives.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import time
from contextlib import suppress
from itertools import islice, takewhile

from ..errors import AtipSpecError
from ..gitrepo import history
from ..trust import canonical, digest, timestamp
from .store import (agents, ask_with, clean_text, elapsed, emit, event_scope, get, headline, legacy_rejection,
                    public_task, put, records)
from . import naming
from .clients import CLIENTS
from .workspace import MANIFEST, identifier, require

# Task states (EP-09). Terminal states never reopen; every other state is "open".
STATES = (
    "created",
    "ready",
    "in_progress",
    "waiting_input",
    "waiting_approval",
    "blocked",
    "implemented",
    "verification_pending",
    "verified",
    "completed",
    "failed",
    "interrupted",
    "cancelled",
)
TERMINAL = ("completed", "cancelled")
OPEN = tuple(s for s in STATES if s not in TERMINAL)
# States in which the client is expected to keep working on the task.
WORKING = ("created", "ready", "in_progress")


def normalize(task):
    if task is not None:
        task.setdefault("turns", 0)
        legacy_rejection(task)
    return task


def paused(task):
    """Paused on purpose: only a resume continues it."""
    return task.get("status") == "interrupted" and task.get("reason") in ("checkpointed", "handoff")


def undecided(task):
    """Paused with an answer only a person gives: its content was rejected, or waits for a decision."""
    approval = task.get("approval")
    return bool(task.get("rejected") or isinstance(approval, dict) and approval.get("status") == "pending" and not approval.get("optional"))


class LocalReservations:
    def __init__(self, db):
        self.db = db

    def claim(self, task_id, paths):
        require(self.db.in_transaction, "Claims need a workspace transaction")
        conflicts = []
        for path in paths:
            row = self.db.execute("SELECT task_id FROM reservations WHERE path=?", (path,)).fetchone()
            if row and row[0] != task_id:
                conflicts.append(path)
        if not conflicts:
            self.db.executemany(
                "INSERT OR IGNORE INTO reservations VALUES(?,?,?)", [(p, task_id, sha) for p, sha in paths.items()]
            )
        return conflicts

    def release(self, task_id):
        self.db.execute("DELETE FROM reservations WHERE task_id=?", (task_id,))


def footprint(db):
    return {row[0]: row[1] for row in db.execute("SELECT id,sha FROM files ORDER BY id")}


def difference(before, after):
    return sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))


def delicate(files, risk):
    """These files, first the ones that need a person by what they are: many are shown cut."""
    return sorted(files, key=lambda path: (path not in (risk.get("content") or {}), path))


def metadata(db, files):
    coverage = get(db, "coverage", {})
    repos = sorted({key.split(":", 2)[1] for key in files})
    contracts = set()
    deps = set()
    for repo in repos:
        deps.update(coverage.get(repo, {}).get("dependencies") or [])
        contracts.update(row[0] for row in db.execute(
            """SELECT n.id FROM edges e JOIN nodes n ON n.id=e.target
            WHERE e.source=? AND n.kind='contract' AND n.state='current'""",
            ("repo:" + repo,),
        ))
    for key in files:
        contracts.update(row[0] for row in db.execute(
            """SELECT DISTINCT n.id FROM edges e JOIN nodes n ON n.id=e.source
            WHERE e.target IN (SELECT id FROM nodes WHERE owner=?) AND n.kind='contract'
            AND n.state='current'""",
            (key,),
        ))
    dependencies = sorted(deps - set(repos))
    return {
        "repositories": repos,
        "contracts": sorted(contracts),
        "dependencies": dependencies,
        "pending_dependencies": [r for r in dependencies if coverage.get(r, {}).get("status") != "present"],
    }


def revisions(db):
    return {
        r: {k: detail.get(k) for k in ("revision", "branch", "status", "inside") if k != "inside" or k in detail}
        for r, detail in get(db, "coverage", {}).items()
    }


def commit_of(sides, repo):
    """The commit where a repository was, or the one of the repository that it is a folder of."""
    return (side := (sides or {}).get(repo) or {}).get("revision") or side.get("inside")


def drifted(task, actual, *, everywhere=False):
    """Repositories whose state moved under the task. In the task's own repositories a new commit is
    expected (the agent may commit its work; file changes are checked one by one elsewhere); a
    switched branch or a vanished checkout is not. Dependencies and knowledge stay as read. ``everywhere``: also
    in the repositories where the task has no file yet."""
    moved = []
    for repo in dict.fromkeys([*task["repositories"], *task["dependencies"], *(actual if everywhere else ())]):
        before, now = task["revisions"].get(repo) or {}, actual.get(repo) or {}
        keys = ("revision", "branch", "status") if repo in task["dependencies"] else ("branch", "status")
        if any(before.get(k) != now.get(k) for k in keys):
            moved.append(repo)
    return moved


# Others work on these too: a branch created with such a name is not one of the task.
SHARED = re.compile(r"(?:main|master|trunk|develop|production)$|(?:release|stable)s?(?:$|[-/_.])", re.IGNORECASE)


def git_state(ws, repo, revision, files, new=None):
    """What creating a branch leaves as it was: the commit, the index, the files and every other branch. ``new``
    is left out, so the state is the earlier one only if that branch did not exist. None when it cannot be told."""
    from .index import git

    try:
        root = ws.repository(repo)
        refs = git(root, "for-each-ref", "--format=%(objectname) %(refname)%(symref)", "refs/heads", "refs/remotes")
        index = git(root, "ls-files", "-s", "-z")
    except (OSError, ValueError, AtipSpecError, subprocess.SubprocessError):
        return None
    names = refs.stdout.decode("utf-8", "replace").split("\n")
    line = f"{revision} refs/heads/{new}"
    if not revision or refs.returncode or index.returncode or new and (line not in names or SHARED.match(new) or any(
            " refs/remotes/" in name and name.endswith("/" + new) for name in names)):
        return None
    heads = [name for name in names if " refs/heads/" in name and not (new and name == line)]
    return digest(canonical([revision, heads, digest(index.stdout), files]))


def adopt_revisions(db, ws, task, before):
    """Another branch is where the work goes on, if there was none to protect: when a call of this task that
    changed it started, or now, whoever did it (``before`` is what the task started from). With work done, only
    a branch that such a call created, and changed nothing else, is followed: it is where the work goes on, and
    what it is compared with stays. For any other the task keeps what it knew and its next change is stopped."""
    from .quality import listed

    actual = revisions(db)
    moved = drifted(task, actual, everywhere=True)
    current = footprint(db) if moved else {}
    untouched = all(current.get(p) == before.get(p) for p in task["files"])
    for repo in moved:
        there = (actual.get(repo) or {}).get("status") == (task["revisions"].get(repo) or {}).get("status")
        if untouched and there and repo not in task["dependencies"]:
            root, was, now = ws.repository(repo), task["revisions"][repo]["revision"], actual[repo]["revision"]
            if was and now and was != now:
                with suppress(OSError, ValueError, subprocess.SubprocessError):  # when Git cannot tell, it stays as the task knew it
                    # What the other branch has is where the work starts. What was changed here on the way to it is not.
                    here = {name for name, done in history(root, ".", now, f"{was}..{now}").items() if not all(others for _, others, *_ in done)}
                    here |= listed(root, "diff", "-z", "--no-renames", "--name-only", now) | listed(root, "ls-files", "-z", "-o", "--exclude-standard")
                    here |= listed(root, "ls-files", "-z", "-o", "--", MANIFEST)  # also when Git ignores it
                    for key in difference(before, current):
                        if key.startswith(f"file:{repo}:") and key.split(":", 2)[2] not in here:
                            before.pop(key, None)
                            before.update({key: current[key]} if key in current else {})
                            task.setdefault("_before", {})[key] = {"sha": current.get(key), "revision": now}
                            task.setdefault("_observed", {})[key] = current.get(key)
            task["revisions"][repo] = actual[repo]
        if any(c["mutation"] and repo not in c.get("moved", ()) and not any(
                sha != (before.get(path) or "gone") for path, sha in (c.get("scope") or {}).items()) for c in task.get("_calls") or []):
            task["revisions"][repo] = actual.get(repo)
        elif there and repo in actual and repo not in task["dependencies"] and (branch := actual[repo].get("branch")):
            states = [c["git"][repo] for c in task.get("_calls") or [] if repo in (c.get("git") or {}) and repo not in c["moved"]]
            if states and git_state(ws, repo, actual[repo]["revision"], current, branch) in states:
                task["revisions"][repo] = {**task["revisions"][repo], "branch": branch}


SHORT_ID = 6


def resolve(db, key):
    """The full ID for the short form the CLI prints. Any other key is returned as it is."""
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{1,31}", key):
        return key
    require(len(key) >= SHORT_ID, f"Give at least {SHORT_ID} characters of the task ID")
    found = [r[0] for r in db.execute("SELECT id FROM tasks WHERE id GLOB ? ORDER BY id LIMIT 6", (key + "*",))]
    require(len(found) < 2, f"Several tasks start with {key}: {', '.join(found)}")
    return found[0] if found else key


def _row(db, key):
    key = resolve(db, key)
    return db.execute("SELECT * FROM tasks WHERE id=? OR execution=?", (key, key)).fetchone()


UNKNOWN_TASK = "Unknown task or execution. List the tasks with: atipspec tasks"


def load_task(db, key, *, optional=False):
    row = _row(db, key)
    if not row and optional:
        return None
    require(row, UNKNOWN_TASK)
    return normalize(json.loads(row["body"]))


def required_task(db, key) -> dict:
    task = load_task(db, key)
    assert task is not None
    return task


def turn_log(db, key):
    return [dict(row) for row in db.execute(
        "SELECT id,provider,session,started,ended,status FROM turns WHERE task_id=? ORDER BY started LIMIT 200", (key,))]


def show(db, key):
    from .specs import traced

    row = _row(db, key)
    require(row, UNKNOWN_TASK)
    from .looked import told

    task = json.loads(row["body"])
    criteria = told(db, task, traced(task))
    return {**public_task(row), **({"criteria_tests": criteria} if criteria else {})}


# States of the work a session is on. Implemented or paused work waits; it is not what comes next.
CURRENT = (*WORKING, "waiting_input", "waiting_approval", "blocked")


def stored(db, where="1", *args):
    """The tasks that meet a condition, the latest first."""
    return (normalize(json.loads(body)) for (body,) in db.execute(
        f"SELECT body FROM tasks WHERE {where} ORDER BY updated DESC,rowid DESC", args))


def session_task(db, provider, session):
    """The task a session works on: its current one, even when an earlier one was verified after it."""
    found = list(islice(stored(db, "provider=? AND session=?", provider, session), 50))
    current = next((task for task in found if task["status"] in CURRENT), None)
    return current or (found[0] if found and found[0]["status"] in OPEN else None)


def open_tasks(db, limit=8):
    return list(islice((task for task in stored(db, "status NOT IN ('completed','cancelled')") if task["status"] in OPEN), limit))


def scope(task):
    return event_scope(task_id=task["id"], execution=task["execution"], provider=task["provider"])


def persist(db, task, topic="task.updated"):
    """Fail closed on stale state and never leave half a reservation."""
    require(db.in_transaction, "Task changes need a workspace transaction")
    previous = task.get("version", 0)
    # A person's rejection stands, whatever else happens to the task, until a person lifts it.
    if task.get("rejected") and task["status"] not in ("blocked", "interrupted", "cancelled"):
        task.update(status="blocked", reason=task["rejected"])
    task["_touched"] = bool(task.get("_touched") or task.get("changed"))  # it changed something once, also if it was undone
    task["updated"] = timestamp()
    task["title"], task["title_from"] = naming.name(task)
    task["version"] = previous + 1
    task["usage"]["seconds"] = round(task.get("_prior_seconds", 0) + elapsed(task["_started"]), 3)
    values = (
        task["execution"],
        task["session"],
        task["provider"],
        task["status"],
        task["updated"],
        task["version"],
        json.dumps(task, ensure_ascii=False),
        task["id"],
    )
    if previous:
        changed = db.execute(
            """UPDATE tasks SET execution=?,session=?,provider=?,status=?,updated=?,version=?,body=?
                    WHERE id=? AND version=?""",
            (*values, previous),
        )
        require(changed.rowcount == 1, "Stale task version. Reload the task.")
    else:
        db.execute(
            """INSERT INTO tasks(execution,session,provider,status,updated,version,body,id)
                      VALUES(?,?,?,?,?,?,?,?)""",
            values,
        )
    require(task["status"] in STATES, f"Unknown task state {task['status']}")
    # Another task would take that content as its starting point, and nobody would look at it again.
    if task["status"] in ("interrupted", *TERMINAL) and not (task["status"] == "interrupted" and undecided(task)):
        LocalReservations(db).release(task["id"])
    with scope(task):
        emit(
            db,
            topic,
            status=task["status"],
            phase=task["phase"],
            risk=task["risk"],
            reason=task.get("reason"),
            version=task["version"],
            evidence=task.get("evidence"),
        )


def transition(db, task, phase):
    if task["phase"] != phase:
        task["phase"] = phase
        with scope(task):
            emit(db, "phase.changed", phase=phase)


def set_status(db, task, status, *, reason=None, topic="task.updated", phase=None):
    task.update(status=status, reason=reason)
    transition(db, task, phase or status)
    persist(db, task, topic)


def block(db, task, reason, *, status="blocked"):
    set_status(db, task, status, reason=reason, topic="task.blocked" if status == "blocked" else "task.updated")


# What a client sets in the commands it runs to say which session they belong to.
SESSION_VARIABLES = (("CLAUDE_CODE_SESSION_ID", "claude"), ("CODEX_THREAD_ID", "codex"))


def asking():
    """The sessions of the clients that run this process, as their variables say."""
    return {(client, session_id(value)) for name, client in SESSION_VARIABLES if (value := os.environ.get(name))}


def meant(db, verb, options, root=None):
    """``options`` of ``verb`` (show, checkpoint, resume, finish, title, withdraw or examine) with the task meant when no ID is given: the
    one of the session that runs it (its current one when it holds several), else the only one that fits: of
    another session, only to resume one that stopped. For resume, also the client and session that go on with it.
    ``root`` is the one given, for the commands it suggests."""
    key, client, session = options.get("key"), options.get("client"), options.get("session")
    mine = asking()
    here = [m for m in mine if client in (None, m[0])]

    def going_on(task):
        """What is given, else those that ask, else (from a terminal) those that hold ``task``."""
        if not session and len(here) == 1:
            return here[0]
        if not session and (here or not mine and client in (None, task["provider"])):
            return client, task["session"] or None
        return client, session

    if key:
        if len(here) == 1 and not session:
            options["client"], options["session"] = here[0]
        elif verb == "resume" and not mine and not session and (task := load_task(db, key, optional=True)) and not db.execute(
                "SELECT 1 FROM agents WHERE provider=? AND session=? AND status='disconnected'", (task["provider"], task["session"])).fetchone():
            options["client"], options["session"] = going_on(task)
        return options

    def owned(found):
        return [t for t in found if (t["provider"], t["session"]) in mine] if mine else found

    tasks_ = open_tasks(db, limit=None)
    # An explicit session also says whose task, when it holds one.
    pool = session and [t for t in tasks_ if t["session"] == session_id(session) and client in (None, t["provider"])]
    pool = pool or owned(tasks_)

    def fits(t):
        return t["status"] == "interrupted" if verb == "resume" else not paused(t)

    own = [t for t in pool if fits(t)]
    if verb == "resume" and (asked := {key for t in pool if t["status"] in CURRENT for ref, (mark, key) in (t.get("beside") or {}).items()
                                       if (t.get("specified") or {}).get(ref) != mark}):
        own = [t for t in tasks_ if t["id"] in asked]  # it is part of that one, says the person
    if verb == "resume" and len(mine) == 1 and not pool:
        handed = [t for t in tasks_ if t.get("unclaimed") and t["provider"] == next(iter(mine))[0]]
        live = {(a["provider"], a["session"]) for a in agents(db) if a["status"] == "active"}
        own = handed or [t for t in tasks_ if fits(t) and (paused(t) or (t["provider"], t["session"]) not in live)]
    if verb in ("resume", "show"):
        own = own or pool
    task = None
    # Two sets of variables: one client runs inside another, and they do not tell which one asks.
    if len(own) == 1 and len(mine) < 2:
        task = own[0]
    elif len(own) > 1 and len(mine) == 1 and verb != "resume":
        current = session_task(db, *next(iter(mine)))
        task = next((t for t in own if current and t["id"] == current["id"] and t["status"] in CURRENT), None)
    elif verb == "show" and not own:
        task = next((t for t in stored(db) if not mine or (t["provider"], t["session"]) in mine), None)
    if task:
        options["key"] = task["id"]
        if verb == "resume":
            options["client"], options["session"] = going_on(task)
        return options

    command = {"show": "task show", "withdraw": "task withdraw", "examine": "review --task"}.get(verb, verb)
    kept = "".join(f" --{name} {shlex.quote(value)}" for name, given in (("report", "reports"), ("pending", "pending"))
                   for value in options.get(given) or ())
    if len(own) < 2 or len(mine) > 1:
        own = [t for t in tasks_ if verb == "show" or fits(t)] or tasks_
    require(own, f"No open task: nothing to {dict(examine='review', checkpoint='pause').get(verb, verb)}. "
                 f"Closed ones: {rooted('atipspec tasks', root)}")
    lines = [f"No single task for `atipspec {command}`{' in this session' if mine else ''}. Give its ID:"]
    for task in own[:5]:
        if verb == "resume" or verb != "show" and paused(task):
            to, at = going_on(task)
            flags = " --reconcile" if options.get("reconcile") else ""
            line = resume_command({**task, "provider": to or task["provider"], "session": at}, flags)
        else:
            line = f"atipspec {command} {task['id'][:12]}{kept}"
        # The goal is the person's text: on a comment line, so that copying a line executes none of it.
        lines += [f"  # {task['status']}: {' '.join(naming.of(task).split())}", f"  {rooted(line, root)}"]
    if len(own) > 5:
        lines.append(f"  +{len(own) - 5} more: " + rooted("atipspec tasks", root))
    raise AtipSpecError("\n".join(lines))


def rooted(line, root):
    """A suggested command that keeps the --root it was asked with."""
    return f"{line} --root {shlex.quote(str(root))}" if root else line


# Claude Code gives a prompt typed while it answers the ID of the answer in progress, and runs it
# later under an ID no prompt event announced. Such a prompt waits as `queued`.
QUEUES = ("claude",)


def _turn_id(provider, session, key):
    return digest(canonical({"provider": provider, "session": session, "turn": key}))[:32]


def _session_turns(db, provider, session, *states):
    marks = ",".join("?" for _ in states)
    return records(db, f"SELECT * FROM turns WHERE provider=? AND session=? AND status IN ({marks}) ORDER BY started,rowid",
                   provider, session, *states)


def _answering(db, provider, session):
    """The turn ID of the response the client is, or was last, working on."""
    row = db.execute("SELECT turn FROM agents WHERE provider=? AND session=?", (provider, session)).fetchone()
    return row["turn"] if row else None


def answering_turn(db, provider, session):
    """The same, also when that response has just ended."""
    return _answering(db, provider, session)


def answering(db, provider, session):
    """The turn that this session is answering, or None."""
    return next(iter(_session_turns(db, provider, session, "open")), None)


def _end_turns(db, turns, status, task=None, confidence="OBSERVED"):
    for turn in turns:
        db.execute(
            "UPDATE turns SET status=?, ended=?, task_id=coalesce(task_id,?) WHERE id=?",
            (status, timestamp(), task["id"] if task else None, turn["id"]),
        )
        emit(
            db,
            "turn.completed" if status == "completed" else "turn.interrupted",
            confidence=confidence,
            provider=turn["provider"],
            task_id=(task or {}).get("id") or turn["task_id"],
            session=turn["session"],
            turn=turn["id"],
        )


def known(db, provider, session, phase):
    db.execute("INSERT OR IGNORE INTO agents(provider,session,phase,updated,status,started,turns) VALUES(?,?,?,?,'active',?,0)",
               (provider, session, phase, now := timestamp(), now))


def open_turn(db, provider, session, task, summary, key, chosen=()):
    """A turn is one prompt and the response it produces. It never creates a task. ``chosen``: the questions of a
    tool that it answers."""
    known(db, provider, session, "turn.started")
    turn = _turn_id(provider, session, key or digest(canonical({"at": timestamp(), "text": summary})))
    status = "open"
    if key and (
        turn == _answering(db, provider, session) or db.execute("SELECT 1 FROM turns WHERE id=?", (turn,)).fetchone()
    ):
        # Sent during that response, or before the client took the next prompt.
        status = "queued" if provider in QUEUES else "open"
        during, left = {t["id"] for t in _session_turns(db, provider, session, "open")}, get(db, APART, {})
        if chosen and during & left.keys():
            answered = {*map(_asked, chosen)}
            put(db, APART, left := {t: its for t, all_ in left.items() if (its := [q for q in all_ if t not in during or q not in answered])})
            if not during & left.keys():  # all that a tool asked them in this response has its answer
                put(db, ASKING, [t for t in get(db, ASKING, []) if t not in during])
        turn = _turn_id(provider, session, digest(canonical({"during": turn, "text": summary})))
    else:
        # A prompt with its own response: what was open got no end event, and what waited was
        # answered inside the response that ended.
        _end_turns(db, _session_turns(db, provider, session, "open"), "interrupted", confidence="INFERRED")
        _end_turns(db, _session_turns(db, provider, session, "queued"), "completed", confidence="INFERRED")
        db.execute("UPDATE agents SET turn=? WHERE provider=? AND session=?", (turn, provider, session))
    db.execute(
        "INSERT OR IGNORE INTO turns(id,provider,session,task_id,started,status,summary) VALUES(?,?,?,?,?,?,?)",
        (turn, provider, session, task["id"] if task else None, timestamp(), status, summary or None),
    )
    db.execute("UPDATE agents SET turns=coalesce(turns,0)+1 WHERE provider=? AND session=?", (provider, session))
    emit(
        db,
        "turn.started",
        confidence="OBSERVED",
        provider=provider,
        task_id=task["id"] if task else None,
        session=session,
        turn=turn,
        queued=status == "queued",
    )
    return turn


def take_queued(db, provider, session, key):
    """An event of a response nobody announced: the client took the prompts that waited."""
    if not key:
        return False
    turn = _turn_id(provider, session, key)
    if turn == _answering(db, provider, session) or db.execute("SELECT 1 FROM turns WHERE id=?", (turn,)).fetchone():
        return False
    waiting = _session_turns(db, provider, session, "queued")
    if waiting:
        _end_turns(db, _session_turns(db, provider, session, "open"), "completed", confidence="INFERRED")
        for item in waiting:
            linked = load_task(db, item["task_id"], optional=True) if item["task_id"] else None
            # A task that closed while the prompt waited did not answer it.
            kept = item["task_id"] if linked and linked["status"] not in TERMINAL else None
            db.execute("UPDATE turns SET status='open', task_id=? WHERE id=?", (kept, item["id"]))
    db.execute("UPDATE agents SET turn=? WHERE provider=? AND session=?", (turn, provider, session))
    return bool(waiting)


def current_goal(db, provider, session):
    """What the prompt being answered asks: the first one when the client took several together. A yes, or a choice, asks for
    what was being talked about: the latest prompt before it that says something, if it opened no work."""
    turn = next(iter(_session_turns(db, provider, session, "open")), {})
    said, before, asked = turn.get("summary") or "", _before(db, provider, session), get(db, ASKING, [])
    yes, chosen = naming.answers(said, bool(before) and before[0]["id"] in asked), naming.picked(said)
    # A doubt about what they asked for, and one or more answers: the work is still that request, and what they answered goes with it.
    offers = get(db, OFFERS, [])
    since = list(takewhile(lambda t: t["id"] in asked and t["id"] not in offers and not naming.LEAVES.match(t["summary"] or ""), before))
    first = next((n for n, t in enumerate(since) if t["summary"] and naming.orders(t["summary"])), None)
    if first is not None and (yes or naming.replies(said, since[first]["summary"])):
        answers = [t["summary"] for t in reversed(since[:first]) if t["summary"] and (
            naming.picked(t["summary"]) or not naming.answers(t["summary"]) and not naming.is_question(t["summary"]))]
        if answers or chosen or not yes:
            return headline(" ".join(f"{text.split(chr(10))[0].rstrip(' .;,')}." for text in (
                naming.order(since[first]["summary"]), *answers, *([said] if chosen or not yes else []))))
    if yes:
        earlier = [t["summary"] for t in before if t["summary"] and not naming.answers(t["summary"])]
        asked = [text for text in earlier if not naming.is_question(text)]
        return headline(asked[0] if asked else naming.says(said) or (earlier or [said])[0]) or "Edit workspace"
    return headline(said) or "Edit workspace"


OFFERS = "offered_in_turns"  # those of them that only offered to go on
ASKING = "asked_in_turns"  # the responses that ended with a question for the person: what they write next answers it


def _before(db, provider, session):
    """The prompts of this session before the one being answered, the latest first, until one that belongs to some work."""
    turns = records(db, "SELECT * FROM turns WHERE provider=? AND session=? ORDER BY started DESC,rowid DESC LIMIT 50", provider, session)
    while turns and turns[0]["status"] in ("open", "queued"):
        turns.pop(0)
    return list(takewhile(lambda turn: not turn["task_id"], turns))


APART = "asked_with_a_tool"  # the questions that a tool made in each of those responses and have no answer, never their text


def _asked(question):
    return digest(" ".join(question.split())[:100].encode())[:16]  # a client may cut a long one


def asks_them(db, provider, session, asking=True, courtesy=False, apart=()):
    """Keep that the response being given asks them something: with a tool that does not wait for their answer (``apart``: its
    questions) or, at its end, with its last words (``asking``). Returns whether it waits for their answer when it ends: not when they
    wrote anything during it."""
    turns, before = [turn["id"] for turn in _session_turns(db, provider, session, "open")], get(db, ASKING, [])
    already = any(turn in before for turn in turns)
    if turns and (asking or already):  # with all that they wrote during it
        put(db, ASKING, [*(turn for turn in before if turn not in turns), *turns][-100:])
        if apart:
            had = get(db, APART, {})
            put(db, APART, dict([*had.items(), (turns[0], sorted({*had.get(turns[0], ()), *map(_asked, apart[:20])}))][-50:]))
        if courtesy and not already:  # "anything else?" is a question, and no doubt about what they asked for
            put(db, OFFERS, [*get(db, OFFERS, []), *turns][-100:])
    return bool(asking) or already and len(turns) == 1


def close_turn(db, provider, session, status, task=None):
    states = ("open",) if status == "completed" else ("open", "queued")
    _end_turns(db, _session_turns(db, provider, session, *states), status, task)


def attach_turn(db, provider, session, task, *, moved_from=None, resumed=False):
    """Link the prompts this work may answer. A prompt that waits counts: the client can answer it
    inside the current response without saying so. ``resumed``: this work goes on after another one that the same prompt
    asked for, and that has it already."""
    for turn in _session_turns(db, provider, session, "open", "queued"):
        if turn["task_id"] in (None, moved_from):
            db.execute("UPDATE turns SET task_id=? WHERE id=?", (task["id"], turn["id"]))
        elif turn["task_id"] != task["id"] and turn["summary"] and turn["status"] == "open" and not resumed:
            # One prompt, two tasks: the first keeps the turn and this one keeps the request.
            task["prior_requests"] = [*(task.get("prior_requests") or []), [turn["started"], turn["summary"]]]
    # What was agreed in the chat before the first change is asked for as well, and whoever goes on has to know it.
    asked, answer = get(db, ASKING, []), any(naming.answers(t["summary"] or "") for t in _session_turns(db, provider, session, "open"))
    for turn in _before(db, provider, session):
        if turn["id"] not in asked and not answer:
            break
        db.execute("UPDATE turns SET task_id=? WHERE id=?", (task["id"], turn["id"]))
        answer = naming.answers(turn["summary"] or "")  # it went on with the one before as well


def requests(db, task, *, waiting=True):
    """Everything the person asked for in this task, in order, across sessions and clients. Prompts
    the client has not taken yet can be left out: finished work does not answer them. A closed task
    keeps the ones its evidence was sealed with."""
    if task["status"] in TERMINAL and task.get("requests"):
        return task["requests"]
    asked = [tuple(r) for r in db.execute(
        "SELECT started,summary FROM turns WHERE task_id=? AND summary IS NOT NULL AND (? OR status!='queued') "
        "ORDER BY started,rowid LIMIT 200",
        (task["id"], waiting),
    )]
    asked = sorted([*map(tuple, task.get("prior_requests") or []), *asked], key=lambda entry: entry[0])
    declared = [task["request"]] if task.get("request") else []
    return list(dict.fromkeys([*declared, *(text for _, text in asked)])) or ([] if task["goal"] == naming.NOBODY else [task["goal"]])


# Observed calls. A hook announces an MCP call before the server receives it, with the session that
# makes it; the server does not know that session and must not take it from the model.
CALLS = "mcp_calls"


def call_digest(tool, args):
    return digest(canonical({"tool": tool, "input": args}))


def announce(db, provider, session, request):
    calls = [c for c in get(db, CALLS, []) if c != [provider, session, request]]
    put(db, CALLS, [*calls[-49:], [provider, session, request]])


def conclude(db, provider, session, request=None):
    calls = get(db, CALLS, [])
    left = [c for c in calls if c[:2] != [provider, session] or (request and c[2] != request)]
    if left != calls:
        put(db, CALLS, left)


def caller(db, request):
    """The (provider, session) that announced this exact call, or None when no hook did."""
    found = [c for c in get(db, CALLS, []) if c[2] == request]
    require(len(found) < 2, "Two sessions announced this same call and AtipSpec cannot tell which one makes it. "
            "Repeat it when the other session ends its response, or ask the person to run it from the CLI.")
    return (found[0][0], found[0][1]) if found else None


def session_id(session):
    """The name under which a session of a client is stored."""
    session = clean_text(session, 128)
    try:
        return identifier(session)
    except AtipSpecError:
        return digest(session.encode())


# Names of the files that the commands of a session brought from elsewhere: to run one asks a person.
# What a client that asks for nothing deleted and Git gives back: who, session, call, path, file and its content.
GIVEN_BACK = "given_back"


def given_back(db, before, paths):
    """Those of ``paths`` that were deleted so, as they were ``before`` the work."""
    known = {(entry[4], entry[5]) for entry in get(db, GIVEN_BACK, [])}
    return [path for path in paths if (path, before.get(path)) in known]


DOWNLOADS = "downloads"
UNPACKING = "unpacking"


def unpacking(db, provider, session, request=None, places=(), again=()):
    """Note where a command is about to leave files: the folders, which end in "/", when its line does not say their names, and
    each file that is sure to be there or nowhere. Without places, return what is noted for the session, and forget the
    one of a ``request`` that ended. ``again``: names that now another command brings too, so nowhere is sure for them."""
    known = get(db, UNPACKING, [])
    if places or again:
        known = [[*e[:4], [p for p in e[4] if e[:2] != [provider, session] or p.rpartition("/")[2] not in again]] for e in known]
        put(db, UNPACKING, [*known[-19:], *[[provider, session, request, time.time(), list(places)]] * bool(places)])
        return []
    if request and (left := [e for e in known if e[:3] != [provider, session, request]]) != known:
        put(db, UNPACKING, left)
    return [e[2:] for e in known if e[:2] == [provider, session]]


def downloaded(db, provider, session, names=(), failed=()):
    known = [e for e in get(db, DOWNLOADS, []) if e[:2] != [provider, session] or e[2] not in failed]
    fresh = [e for e in ([provider, session, n] for n in names) if e not in known]
    if fresh or failed:
        known = [*known, *fresh[-1000:]][-3000:]
        put(db, DOWNLOADS, known)
    return {n for p, s, n in known if (p, s) == (provider, session)}


# Authorship of changes no declared scope explains. Each call that may write leaves what was already
# changed when it started; only what changed afterwards can be its work.
CALL_LIFETIME = 3600


# Text no program runs: how it was written says nothing about the behaviour to verify.
PROSE = (".md", ".mdx", ".rst", ".adoc", ".txt")
# What a file's relations add to its risk. They count even if the change itself removes the relation.
RELATIONS = {"dependencies", "architecture"}


def watch(task, request, seen, *, mutation, scope=None, factors=(), moved=(), git=None, config=None, ours=False):
    """``scope`` is the content of the task's own files, to know later whether this call changed them, and
    ``moved`` the repositories whose branch had changed, ``git`` the state of each (git_state), ``config`` its hash.
    ``ours``: its line runs a command of AtipSpec, which reads what there is while that line goes on."""
    unwatch(task, request)
    for call in task["_calls"]:  # one that never said it ended did not create what is there when the next one starts
        call["git"] = {r: s for r, s in (call.get("git") or {}).items() if (git or {}).get(r, s) == s}
    # Beyond this many earlier changes nothing is claimed: the author stays unknown.
    known = {path: sha or "gone" for path, sha in seen.items()} if len(seen) <= 500 else None
    task["_calls"] = [*task["_calls"][-15:],
                      {"request": request, "seen": known, "mutation": mutation, "at": timestamp(),
                       "scope": {path: sha or "gone" for path, sha in (scope or {}).items()},
                       "factors": sorted(factors), "moved": list(moved), "git": git or {}, "config": config, "ours": ours}]


def unwatch(task, request=None):
    """Forget one call, or all of them."""
    task["_calls"] = [c for c in task.get("_calls") or [] if request and c["request"] != request]


def count(task, factors, paths=("*",)):
    """Factors the verification takes into account while one of these files is changed; ``*``, always."""
    effects = task.setdefault("effects", {})
    for path in paths if factors else ():
        effects[path] = sorted(set(effects.get(path, [])) | set(factors))


# What was dangerous or not known of a call before it ran. Once it ended, its work has the risk of what it changed.
OF_THE_CALL = {"irreversible", "uncertain", "unsaid"}


def counted(task, changed):
    """What these files add to the risk for how they were written. A tool that nobody knows may have done something else as well."""
    effects = task.get("effects") or {}
    found = {*effects.get("*", ()), *(f for path, factors in effects.items() if path in changed for f in factors if f not in OF_THE_CALL)}
    return found - {"unfamiliar"} | {"uncertain"} if "unfamiliar" in found else found


def unsure(task, changed):
    """The files of a change that a call wrote without saying it before: a test has to answer for them, whatever their risk."""
    return [path for path, factors in (task.get("effects") or {}).items() if path in changed and "uncertain" in factors]


def settle_effects(db, task, current, claimed=(), request=None):
    """What a call with uncertain effects did to the files of its task is known when it ends. Its factors
    count at verification for the files it changed that a program runs, and for nothing else."""
    for call in task.get("_calls") or []:
        if request in (None, call["request"]):
            if call.get("config") not in (None, get(db, "config_hash")):
                task["_config"] = task.get("_config") or call["config"]
            scope = call.get("scope") or {}
            changed = {p for p, sha in scope.items() if sha != (current.get(p) or "gone")}
            count(task, call.get("factors"), [p for p in changed | set(claimed) if not p.lower().endswith(PROSE)])
            for path in changed:
                # Its own change, unless someone else had already touched the file when it started.
                observed = task.setdefault("_observed", {})
                if call["mutation"] and path in observed and scope[path] == (observed[path] or "gone"):
                    observed[path] = current.get(path)


def strength(task, path, sha, *, rival=False):
    """2: changed while a call that edits was running; 1: while a command that may write was; 0: neither. For a
    ``rival``, a call that waits for a person's answer explains nothing: it may never run."""
    found = 0
    asked = {a.get("call") for a in (task.get("approval"), *(task.get("_asked") or []))
             if a and a.get("status") == "pending"} if rival else ()
    for call in task.get("_calls") or []:
        if call["seen"] is None or call["request"] in asked or elapsed(call["at"]) > CALL_LIFETIME:
            continue
        if call["seen"].get(path) != (sha or "gone"):
            found = max(found, 2 if call["mutation"] else 1)
    return found


def authorship(db, task, paths, current):
    """Split unexplained changes: those this task's calls explain, and those with no known author.
    What another running session explains better is left to that session."""
    others = [t for t in open_tasks(db, limit=50) if t["id"] != task["id"]]
    mine, unknown = set(), set()
    for path in paths:
        own = strength(task, path, current.get(path))
        rival = max((2 if path in (t.get("unattributed_changes") or []) else strength(t, path, current.get(path), rival=True)
                     for t in others), default=0)
        if own > rival:
            mine.add(path)
        elif own == rival:
            unknown.add(path)
    return mine, unknown


def settle(db, task, paths, current, *, tool=None):
    """Record the authorship of unexplained changes and return the ones this task's calls made."""
    paths = set(paths)
    mine, unknown = authorship(db, task, paths, current)
    known = set(task.get("unattributed_changes") or [])
    task["unattributed_changes"] = sorted(((known & paths) | unknown) - mine)
    fresh = sorted(unknown - known)
    if fresh:
        emit(db, "file.unattributed", confidence="UNKNOWN", files=fresh[:32], tool=tool)
    if mine and task["automatic"]:
        task["inferred_changes"] = sorted(set(task.get("inferred_changes") or []) | mine)
        emit(db, "file.attributed", confidence="INFERRED", files=sorted(mine)[:32], tool=tool)
    return mine


def reserved(db, conflicts):
    """Who holds the files, and the way out."""
    held, first = [], {}
    for path in conflicts:
        row = db.execute("SELECT task_id FROM reservations WHERE path=?", (path,)).fetchone()
        task = load_task(db, row[0], optional=True) if row else None
        if task:
            held.append(f"{path} by task {task['id']} ({task['provider']} session {task['session']}, {task['status']})")
            if task.get("rejected"):
                first[task["id"]] = f"a person rejected that work and only they lift it: atipspec task reopen {task['id'][:12]}"
            elif undecided(task):
                first[task["id"]] = f"a person must decide on that work first: atipspec approve {task['id'][:12]}"
        else:
            held.append(path)
    if first:
        return "reserved: " + "; ".join(held) + ". " + "; ".join(first.values()) + ". Until then work on other files."
    return ("reserved: " + "; ".join(held) + ". Work on other files, resume that task if it is yours to continue "
            "(atipspec resume ID), or ask the person to checkpoint or cancel it.")


REPORT = ".atipspec/tmp/junit.xml"


# Mandatory checks that only a JUnit report settles.
REPORT_CHECKS = ("behavioral tests", "criterion", "JUnit", "report freshness")
# Nothing is left to do: it passed, a person accepted it as it is, or the assistant looked at it, as that person chose.
SETTLED = ("PASSED", "ACCEPTED", "REVIEWED")


def finish_command(task):
    """The command that verifies the task, ready to paste. It names the reports already in use, and the
    default one when a report is required and none is."""
    from .policy import needs_tests

    checks = task.get("checks") or []
    reports = list(dict.fromkeys(c["report"] for c in checks if c.get("report")))
    missing = any(c.get("required") and c["status"] not in SETTLED and c["name"] in REPORT_CHECKS for c in checks)
    files, factors = task.get("changed") or task.get("files") or [], {*(task.get("factors") or []), "dependencies"}
    needs = task.get("risk") in ("MODERATE", "HIGH", "CRITICAL") and needs_tests({"level": task["risk"], "factors": factors}, files, files)
    if not reports and (missing or needs or task.get("criteria")):
        reports = [REPORT]
    return f"atipspec finish {task['execution']}" + "".join(f" --report {shlex.quote(p)}" for p in reports)


def reports(ws, task):
    """The reports of tests that the last check of this work used and are still there, or the usual one."""
    used = dict.fromkeys(c["report"] for c in task.get("checks") or [] if c.get("report"))
    return [name for name in used or [REPORT] if (ws.root / name).is_file()]


def resume_command(task, flags=""):
    client = f" --client {task['provider']}" if task.get("provider") in CLIENTS else ""
    session = str(task.get("session") or "")  # the same session keeps its approvals
    session = f" --session {shlex.quote(session)}" if 0 < len(session) <= 128 else ""
    return f"atipspec resume {str(task.get('id'))[:12]}{flags}{session}{client}"


def findings(task):
    """What the reviews of the work as it is now ask to fix."""
    return [f for r in (task.get("reviews") or {}).values() if not r.get("stale") for f in r.get("findings") or []]


def unmet(task):
    """The mandatory checks of the last verification that did not pass, without the reviews that were recorded after it."""
    done = {"review" if kind == "code" else "security review" for kind, r in (task.get("reviews") or {}).items()
            if r["result"] != "asked" and not r.get("stale")}
    return [c for c in task.get("checks") or [] if c.get("required") and c["status"] not in SETTLED and c["name"] not in done]


def lacks_failing_first(task):
    """Whether all that this work lacks to end is a test seen failing first, which a person can do without. Not while one of
    them is of what was already so: the assistant sees that one fail by itself, and nobody is asked."""
    left = unmet(task)
    return bool(left) and all(c["name"] == "test first" and not c.get("alone") for c in left) and task["status"] not in TERMINAL and not task.get("rejected")


class Step(str):
    """A line the CLI prints. For a person who only looks: ``say`` what happens, ``run`` the command if it is theirs to
    run, and ``waits`` when nothing goes on without them."""

    def __new__(cls, line, say="", run=None, waits=False):
        step = super().__new__(cls, line)
        step.say, step.run, step.waits = say, run, waits
        return step


def choices(task):
    """What a person can choose when they asked to stop and look: only what fits this work now. It is no question of
    AtipSpec: whoever was told to go on does not ask."""
    if task.get("status") in TERMINAL or undecided(task) or not (task.get("specs") or task.get("pending_declared")):
        return []  # it ended, a decision waits already, or it is too small to choose
    left = [p for p in task.get("pending") or [] if p not in ("implement", "verify")] if task.get("pending_declared") else []
    return [f"go on with what is left{': ' + ' '.join(clean_text(left[0], 90).split()) if left else ''}",
            *(["look at what is done"] if task.get("changed") else []),
            *(["change what was agreed"] if task.get("specs") else []),
            "leave it saved for later"]


def content(now, paths):
    """One value for what these files hold: the same one says that nothing changed in them."""
    return digest(canonical({p: now.get(p) for p in sorted(paths)}))


def next_step(task, *, longest=300):
    """What moves this task on: the only place that decides it, from the recorded state and checks,
    never from the wording of a message. The first line is the step, the rest are other ways; a command
    always ends its line."""
    steps = _next_step(task, longest=longest)
    checks = [c for c in task.get("checks") or [] if c.get("required") and c["status"] not in SETTLED]
    if steps and (task.get("approval") or {}).get("status") == "pending" and {c["name"] for c in checks} == {"security review"} and any(
            c.get("authorized") for c in task.get("checks") or []):
        # They authorized that code before it was written. What is left is a review, and somebody can do it: they are asked only if nobody can.
        key = str(task.get("id"))[:12]
        return [Step(f"a new agent reviews its security, and it ends without asking them again: atipspec review --task {key} --security", "Needs a security review"),
                Step(f"or: if no agent can, {steps[0]}", "Or accept it without that review", steps[0].run, steps[0].waits), *steps[1:]]
    return steps


def _next_step(task, *, longest=300):
    from .coordinator import REVIEWABLE
    from .render import _join
    from .specs import TO_CHECK, asks_for, only_pages, waits

    status, key = task.get("status"), str(task.get("id"))[:12]
    if status in TERMINAL:
        return []
    checks, approval = task.get("checks") or [], task.get("approval")
    open_ = {c["name"]: c for c in checks if c.get("required") and c["status"] not in SETTLED}
    person = "a person, in their terminal: atipspec task"
    chat, ask = "a person, in the chat or their terminal:", ask_with(task)
    cancel = f"{person} cancel {key}"

    def finish(before="", say=None):
        command = finish_command(task)
        if len(command) > longest:
            command = (f"rerun atipspec finish {task['execution']} with the same --report options "
                       f"({command.count(' --report ')}); they are listed by: atipspec task show {key} --json")
        usual = {"interrupted": "Stopped midway", "blocked": "Fixing what failed", "failed": "Fixing what failed",
                 "verified": "Verified"}.get(status) or {
            "specification": "Writing what is decided" if asks_for(task) == "decision" else "Writing the specification", "review": "Needs a review", "validation": "Needs verification"}.get(
            task.get("stage")) or ("Needs verification" if status in ("implemented", "verification_pending") else "Implementing")
        return Step(before + command, say or ("Accepted, and nothing written yet" if status == "implemented" and only_pages(task) and task.get("stage") == "implementation" else usual))

    unchecked = [Step(f"or: if they want it unchecked: atipspec finish {key} --unchecked"
                      + "".join(f" --report {shlex.quote(r)}" for r in dict.fromkeys(c["report"] for c in checks if c.get("report"))),
                      "Or finish it unchecked")]
    told = bool((approval or {}).get("told"))  # in the chat it waits for a person once they were shown it, and not before
    accepts = (Step(f"show them what you checked and how, {ask}", "Waits for you to accept it" if told else "Your assistant shows you how it ends", None, told)
               if task.get("chat") else
               Step(f"tell them in a sentence what you checked and how, then, alone: {ask}", "Waits for you to accept it", ask, True))

    def looked():
        """What is left when only a person accepts what no test proves: who looks at it is asked once in a project."""
        said, by = {how for its in ((approval or {}).get("how") or {}).values() for how in its.values()}, task.get("looks") or {}
        left = bool(task.get("_delegated"))
        if left and by.get("by") == "assistant" and (approval or {}).get("seen"):
            given = f" with {by['with']}" if by.get("with") else ""
            look = finish_command(task).replace(str(task.get("execution")), key) + ' --checked "what you opened and what you saw" --evidence .atipspec/tmp/PICTURE'
            return [Step(f"they left it to you: look at it{given}, leave a picture or a report of what you see in .atipspec/tmp/ and run: {look}. It ends then, and "
                         "nobody asks them. If it is wrong, fix it and look again", "Your assistant looks at it"),
                    Step(f"or: if you cannot look at it, or it depends on their taste, tell them so and what you saw, {ask}" if task.get("chat") else
                         f"or: if you cannot, tell them so and what to look at, then, alone: {ask}", "Or accept it as it is", None if task.get("chat") else ask), *unchecked]
        if said - {None} or not (approval or {}).get("seen"):
            return [accepts, *unchecked]
        look = finish_command(task).replace(str(task.get("execution")), key) + ' --checked "what you opened and what you saw"'
        if by.get("by") == "assistant":
            given = f", with {by['with']}" if by.get("with") else ""
            how = f"they chose that you look at it{given}" if by.get("chosen") else f"it was kept that you look at it{given}, though no proposal that they accepted says so"
            return [Step(f"{how}: {look}", "Your assistant looks at it"),
                    Step(f"or: if you cannot, tell them so and what to look at, then, alone: {ask}", "Or accept it as it is", ask), *unchecked]
        if by.get("by") == "person":
            if task.get("chat"):
                from .chat import asks

                question = ask if (approval or {}).get("status") == "pending" else f"in the chat, ending with: {asks('own', task['chat'])}"
                return [Step(f"tell them what to open and what to look at, {question}",
                             "Waits for you to look at it" if told else "Your assistant tells you what to look at", None, told), *unchecked]
            own = f"atipspec approve --seen {key}" if str(approval.get("reason")).startswith("no test can check") else ask
            return [Step(f"tell them what to open and what to look at, then, alone: {own}", "Waits for you to look at it", own, True), *unchecked]
        return [Step("ask them once, in the chat, who looks at what no test proves: they do, or you with a browser or what they say. Keep it: "
                     'atipspec looks person, or atipspec looks assistant --with "WHAT". It says how to go on: atipspec finish '
                     f"{key}", "Waits for you to say who looks at what no test proves", None, True),
                Step(f"or: if they accept it as it is, alone: {ask}", "Or accept it as it is", ask), *unchecked]

    if isinstance(approval, dict) and approval.get("status") == "pending" and approval.get("optional") and approval.get("seen"):
        return looked()
    if isinstance(approval, dict) and approval.get("status") == "pending" and approval.get("optional"):
        return [*next_step({**task, "approval": None}, longest=longest), Step(
            f"or: if they accept it, {chat} {ask}", "Or accept it as it is", ask)]
    if task.get("phase") == "approved" and (approval or {}).get("action") == "integrate":  # whatever was accepted, and nothing changed since
        return [finish(say="Approved: ready to finish")]
    if task.get("exceeded"):  # no decision gets it to pass
        return [Step(f"the budget is exceeded, finishing cannot pass; {cancel}", "Over budget: cancel it",
                     f"atipspec task cancel {key}", True)]
    if isinstance(approval, dict) and approval.get("status") == "pending" and approval.get("via") == "chat":
        from .chat import kind

        what = kind(approval) or ""
        by, how = task.get("looks") or {}, {h for its in (approval.get("how") or {}).values() for h in its.values()}
        if what == "accept" and approval.get("seen") and by.get("by") == "assistant" and task.get("_delegated") and None in how:
            return looked()[:2]  # first what they left to the assistant: they are asked for the rest, and not for that
        return [Step(f"show it to them {ask}", {"spec": "Read the specification that is proposed", "spec without": "Read the specification that is proposed", "decision": "Say whether it is decided",
                                               "beside": "Say whether this is part of what is not finished", "own": "Say whether you checked it"}.get(
                                                   what, "Say whether you accept it") if told else "Your assistant has to show it to you", None, told),
                Step("or: if they want it different, change it and show it again", "Or ask for changes")]
    if isinstance(approval, dict) and approval.get("status") == "pending":
        return [Step(f"{chat} {ask}", "Needs your approval", ask, True),
                Step("or: if they want it different, change it and finish again; they, in a terminal: "
                     f'atipspec task changes {key} --note "what to change"', "Or ask for changes",
                     f'atipspec task changes {key} --note "what to change"'),
                Step(f"or: atipspec task reject {key}", "Or reject it", f"atipspec task reject {key}")]
    if task.get("rejected"):
        return [Step(f"rejected; {person} reopen {key}", "Rejected: reopen it", f"atipspec task reopen {key}", True),
                Step(f"or: atipspec task cancel {key}", "Or cancel it", f"atipspec task cancel {key}")]
    if paused(task):
        say = "Paused: ask your assistant to continue it"
        if task.get("drift"):
            what = _join("changed since the checkpoint: ", task["drift"], 100)
            return [Step(f"{what}; review it, then: atipspec resume {key} --reconcile", say)]
        return [Step(f"atipspec resume {key}", say)]
    if status in ("implemented", "waiting_input") and waits(task):
        if task.get("incomplete"):
            return [Step(f"complete the page, then: {ask}", "What is decided is not complete yet" if asks_for(task) == "decision" else "The specification is not complete yet")]
        if task.get("chat"):
            return [Step(f"show it to them {ask}", "Your assistant has to show it to you")]
        return [Step(f"alone: {ask}", "Say whether it is decided" if asks_for(task) == "decision" else "Waits for you to agree the specification", ask, True)]
    if not task.get("execution"):
        return [Step(f"it never started; {cancel}", "It never started: cancel it", f"atipspec task cancel {key}", True),
                "then begin it again"]
    if task.get("risk") == "FORBIDDEN":
        return [Step(f"revert the forbidden change, or {cancel}", "Has a forbidden change to revert")]
    if "workspace configuration" in open_:
        return [finish("restore the workspace configuration, then: ", "The workspace configuration changed"), f"or {cancel}"]
    if found := findings(task):
        return [Step(f"{_join('fix ', found, 100)}; then: atipspec review --task {key}", "Fixing review findings")]
    if lacks_failing_first(task):
        return [finish("make that test fail without the change and pass with it, then: ", "Needs a test that fails first"),
                Step(f"or: if they agree to do without it: atipspec approve --no-tdd {key}" if task.get("chat") else f"or: if they agree to do without it: {ask}",
                     "Or do without it", None if task.get("chat") else ask)]
    left = {c["name"] for c in unmet(task)}
    if open_ and not left:
        return [finish(say="Needs verification")]
    if open_ and not left - {"review", "security review", "criterion"} and "criterion" in left and all(
            TO_CHECK in str(c.get("detail")) for c in unmet(task) if c["name"] == "criterion"):
        left -= {"criterion"}  # last of all: what a person checks has to be what they get
        if not left:
            return looked()
    if left and left <= {"review", "security review"}:
        line = f"a new agent reviews it: atipspec review --task {key}{'' if 'review' in left else ' --security'}"
        return [Step(line, "Needs a review")]
    if status in ("blocked", "failed"):  # a verdict: some of it no new finish can change
        if "verification coverage" in open_:
            return [finish("complete the coverage named in Limits, then: ", "Needs more verification"), f"or {cancel}"]
        if "reference revisions" in open_ or "dependencies" in open_:
            line = f"finish keeps the old references; review the changes, then: atipspec resume {key} --reconcile"
            return [Step(line, "What it relies on changed"), "then finish with the execution that resume returns"]
    if status == "waiting_approval" or (status == "blocked" and not open_):
        return [Step(f"{person} reopen {key}", "Stopped: reopen it", f"atipspec task reopen {key}", True),
                Step(f"or: atipspec task cancel {key}", "Or cancel it", f"atipspec task cancel {key}")]
    if status == "waiting_input":
        return [finish("nothing changed yet; make the change, then: ", "Nothing changed yet")]
    without = [Step(f'or: no test can be run? Ask them why: atipspec approve --no-tests "WHY" {key}',
                    "Or accept it without tests", f'atipspec approve --no-tests "WHY" {key}')] if open_.get("behavioral tests", {}).get("untested") and (
        left - {"behavioral tests"} <= REVIEWABLE) else []
    return [finish("fix, then: " if status in ("blocked", "failed") else ""), *without]


def agent(db, provider, session, phase, task=None, *, end=False, state=None):
    agent_id = task["id"] if task else None
    existed = db.execute("SELECT status FROM agents WHERE provider=? AND session=?", (provider, session)).fetchone()
    state = state or ("disconnected" if end else "active")
    now = timestamp()
    db.execute(
        """INSERT INTO agents(provider,session,task_id,phase,updated,status,started,turns)
                  VALUES(?,?,?,?,?,?,?,0)
           ON CONFLICT(provider,session) DO UPDATE SET task_id=excluded.task_id, phase=excluded.phase,
                  updated=excluded.updated, status=excluded.status""",
        (provider, session, agent_id, phase, now, state, now),
    )
    topic = ("agent.finished" if end else ("agent.updated" if existed and existed[0] == "active" else "agent.started"))
    emit(
        db,
        topic,
        confidence="OBSERVED",
        provider=provider,
        task_id=agent_id,
        execution=task.get("execution") if task else None,
        phase=phase,
        session=session,
    )


def charge(
    db, ws, task, *, tool=None, request=None, delegation=False, estimated=0, tokens=None, cost=None, retry=False
):
    """Count observable operations. Never convert context estimates into billed usage."""
    meter = task["usage"]
    meter["seconds"] = task.get("_prior_seconds", 0) + elapsed(task["_started"])
    meter["estimated_tokens"] += estimated
    meter["tools"] += bool(tool)
    meter["delegations"] += bool(delegation)
    if request:
        signature = digest(canonical({"request": request, "snapshot": get(db, "snapshot")}))
        recent = task.setdefault("_recent", [])
        if signature in recent:
            retry = True
            with scope(task):
                emit(db, "task.updated", repeat=True, tool=tool, confidence="INFERRED")
                if recent.count(signature) == 2:
                    # The same request a third time with nothing changed in between: a likely loop.
                    emit(db, "loop.suspected", tool=tool, repeats=3, confidence="INFERRED")
        task["_recent"] = [*recent[-15:], signature]
    meter["retries"] += bool(retry)
    for name, value in (("cost", cost), ("tokens", tokens)):
        if value is not None:
            require(type(value) in (float, int) and 0 <= value <= 10**12, "Invalid metering observation")
            meter[name] = (meter[name] or 0) + value
    task.pop("exceeded", None)
    for name, limit in ws.config.get("budgets", {}).items():
        if meter[name] is not None and meter[name] > limit:
            with scope(task):
                emit(db, "budget.exceeded", resource=name, used=meter[name], limit=limit)
            task["exceeded"] = "budget-exceeded:" + name
            return task["exceeded"]
    return None
