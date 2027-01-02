"""Combine policy and retrieval. The coding client owns tool execution and isolation."""

from __future__ import annotations

import json
import os
import subprocess
from collections import Counter
from contextlib import suppress
from uuid import uuid4

from ..errors import AtipSpecError
from ..roles import ROLES
from ..trust import canonical, digest, read_regular, timestamp
from . import access, approvals, chat, deciding, looked, naming, quality, reach, records, specs, tracking
from .clients import CLIENTS, describe
from .context import context, summary
from .policy import DECLARED, PROCEED, assessment, guarded, left, workflow
from .store import agents, bounded, clean_text, conflicts, emit, event_scope, get, put, title
from .workspace import MANIFEST, RANKS, Workspace, decode, identifier, local, require, strings

# The calls that run without a task, and the configuration among what there was before each one, as if it were indexed.
LOOSE, CONFIG = "loose_calls", f"file:root:{MANIFEST}"
NOTHING_LEFT = "nothing is left of it"
AGREED = "answered_config"  # the latest configuration that a person accepted


def coordinate(
    db,
    ws: Workspace,
    goal: str,
    *,
    files=(),
    action="edit",
    factors=(),
    role=None,
    client=None,
    authorized_task=None,
    call=None,
    unknown=False,
    wrote=(),
    snapshot=None,
    start=None,
    observed=False,
    asking=True,
    goes=(),
    ended=False,
    taken=(),
    **retrieval,
):
    """``start``: the execution record of the work in progress, to judge what its files hold now. ``asking``: a person.
    ``taken``: those that this work has already. One that no index has was looked at when it came in, and does not stop the others.
    ``goes``: of the files, those that the action deletes. A yes to it is about them, and says nothing of the others.
    ``ended``: it ran already, so what is gone and was let go is settled.
    ``retrieval``: how to look for its context, see context()."""
    task = {"goal": goal, "action": action, "files": sorted(set(files)), "factors": sorted(set(factors))}
    require(observed or authorized_task is not None or len(task["files"]) <= DECLARED, f"Use at most {DECLARED} scoped paths")
    risk = assessment(db, ws, task, start)
    risk["unindexed"] = [ref for ref in risk["unindexed"] if ref not in taken]
    # `approvals: all`: one decision of a person per task, whatever its risk.
    # To write its specification is to write the question.
    writing = action == "edit" and specs.only(ws, task["files"])
    ask = ws.config.get("approvals") == "all" and action != "inspect" and not writing and not (
        authorized_task and approvals.agreed(db, authorized_task))
    if ask:
        risk["whole"] = True
    # A person's decision on this task, action and files unblocks the work.
    granted = authorized_task is not None and risk["level"] in ("HIGH", "CRITICAL") and approvals.valid(
        db, authorized_task, action, sorted(goes) or task["files"], call=call, unknown=unknown, wrote=wrote, content=risk["content"],
        acting=True, snapshot=snapshot)
    if action == "delete" and goes:
        # Their yes to a deletion is to those files as they were, and once: one that changed, or that went already with it, is asked again.
        risk["held"] = {ref: holds(ws, ref) for ref in sorted(goes)}
        seen, (done, back) = json.loads((granted or {}).get("body") or "{}").get("held") or {}, ((authorized_task or {}).get(key) or () for key in ("authorized_deletions", "_back"))
        if granted and any((ref in done or ref in back or ref in seen and seen[ref] != its) and not (ended and its is None and ref in done) for ref, its in risk["held"].items()):
            granted = None
    if not granted and action == "edit" and task["files"] and risk["level"] == "CRITICAL" and risk["without_rules"] != "CRITICAL":
        # Only a rule of the project asks before: for the files that it is about, and not for the others of this work.
        guard = guarded(db, ws, task["files"], start)
        if guard and not left(authorized_task, guard, written=True):
            its = [authorized_task["_authorized"][ref] for ref in guard]
            granted = {"id": its[-1]["approval"], "approver": its[-1]["by"]}
    if not granted and action == "edit" and risk["level"] == "CRITICAL" and taken and authorized_task is not None:
        # What a person let change stays answered: another file of the work is judged by what it is.
        settled = [ref for ref in task["files"] if ref in taken and approvals.valid(db, authorized_task, action, [ref], acting=True)]
        rest = [ref for ref in task["files"] if ref not in settled]
        if settled and rest and assessment(db, ws, {**task, "files": rest}, start)["level"] != "CRITICAL":
            granted = approvals.valid(db, authorized_task, action, settled, acting=True)
    if granted:
        emit(db, "approval.used", approval=granted["id"], approver=granted["approver"])
    packet = context(
        db,
        ws,
        goal,
        refs=task["files"][:DECLARED],
        **{"asked": goal, **retrieval},
        complex_task="complex" in factors or len(risk["repositories"]) > 1,
        # Claude Code runs subagents (its delegation tool), so DELEGATE is offered there; for other
        # clients the engine isolates the research instead.
        can_delegate=(client or (authorized_task or {}).get("provider")) == "claude",
    )
    # A file that cannot be read contradicts nothing: it has its own check when the work ends.
    decision = workflow(risk, {**packet, "conflicts": conflicts(db)}, authorized=bool(granted), ask=ask)
    result = {
        "schema": 1,
        "task": task,
        "risk": risk,
        "workflow": decision,
        "context": packet,
        "control": "Workspace dispatch only. HIGH work waits for a person before integration, CRITICAL before acting.",
        "authorization_verified": bool(granted),
    }
    if role:
        require(role in ROLES, "Unknown optional role")
        result["role"] = {"name": role, "instruction": ROLES[role]}
    if client:
        result["provider"] = describe(ws, client)
    emit(db, "risk.evaluated", action=action, level=risk["level"], status=decision["status"], subject=risk["subject"])
    if asking and "request-authorization" in decision["steps"]:
        emit(db, "approval.requested", action=action, level=risk["level"], files=task["files"][:16])
    return result


def access_profiles(db):
    found = ((row[0], json.loads(row[1])) for row in db.execute(
        "SELECT n.id,n.payload FROM nodes n JOIN files f ON f.id=n.id WHERE n.payload!='null'"))
    return {path: profile for path, profile in found if profile}


def left_outside(db, task, before, current, ws):
    """What changed since the task started, that is not in its files and no other task explains, as it is now."""
    changed = set(tracking.difference(before, current)) - set(task["files"])
    changed -= unrelated_changes(db, task, current, ws) if changed else set()
    return {p: current.get(p) for p in changed if p.split(":")[1] not in task["dependencies"]}


def as_it_is(db, ws):
    """What a work that starts now is compared with, and the tests that Git does not hold as they are."""
    names, before = set(), tracking.footprint(db)
    for repo in ws.repos:
        with suppress(OSError, ValueError, subprocess.SubprocessError, AtipSpecError):  # without Git, it stays unknown
            for listing in (("diff", "-z", "--relative", "--no-renames", "--name-only", "HEAD"),
                            ("ls-files", "-z", "-o", "--exclude-standard")):
                names.update(f"file:{repo}:{name}" for name in quality.listed(ws.repository(repo), *listing))
    return {
        "before": {**before, CONFIG: digest(canonical(ws.config))},
        "access": access_profiles(db), "access_format": access.FORMAT,
        "tests": quality.initial_tests(ws, names & before.keys()),
        "revisions": tracking.revisions(db), **specs.begins(db, ws), "links": get(db, "links", []),
    }


def loose_changes(db, ws, call, current):
    """What there was when this call started, but what others brought since, and what changed that no task explains."""
    base = quality.compared(ws, db, [(get(db, f"{LOOSE}:{call['base']}") or as_it_is(db, ws), {})])[0]
    # On another branch, what it has is where the work starts, as for a task that has done nothing yet.
    nobody = {"id": "", "created": call["at"], "files": [], "repositories": [], "dependencies": [],
              "revisions": dict(base.get("revisions") or {})}
    tracking.adopt_revisions(db, ws, nobody, base["before"])
    base["config"] = base["before"].pop(CONFIG, None) or digest(canonical(ws.config))
    changed = set(tracking.difference(base["before"], current))
    return base, changed - unrelated_changes(db, nobody, current, ws) if changed else changed


def rewritten(db, refs):
    """This program wrote these files: the commands that still run did not, and what each one is compared with says it."""
    current = tracking.footprint(db)
    for key in {f"{LOOSE}:{c['base']}" for c in get(db, LOOSE, [])}:
        if held := get(db, key):
            before = {**{ref: sha for ref, sha in held["before"].items() if ref not in refs}, **{ref: current[ref] for ref in refs if ref in current}}
            put(db, key, {**held, "before": before})


def answered(db, ws, agreed):
    """A verification that completed answered for what there is: the calls that may still write are compared with it
    from now on. A day after the last sign of its session, one is over."""
    put(db, AGREED, agreed)
    if not (calls := get(db, LOOSE, [])):
        return
    alive = {(a["provider"], a["session"]) for a in agents(db) if tracking.elapsed(a["updated"]) < 86400}
    base = get(db, "snapshot")
    put(db, f"{LOOSE}:{base}", as_it_is(db, ws))
    keep_loose(db, [{**c, "base": base, "at": timestamp()} for c in calls
                    if (c["provider"], c["session"]) in alive and not c.get("ended")])


def keep_loose(db, calls):
    """Store the calls that run without a task, and what the workspace held before each."""
    put(db, LOOSE, calls)
    used = [f"{LOOSE}:{c['base']}" for c in calls]
    db.execute(f"DELETE FROM state.kept WHERE key GLOB ? AND key NOT IN ({','.join('?' * len(used))})", (LOOSE + ":*", *used))


def unsettled(db, ws, paths=None):
    """The baselines of the content that other work left without verifying it, in its files or out of them. Whoever goes on
    from that content is compared with what there was before it, not with it: otherwise a pause would turn a weakened test, or
    a removed check, into the starting point of the next task. It is so while the file is not what there was, whoever
    rewrote it since, and until a task that completes, or a person, answers for it."""
    current = tracking.footprint(db)
    rows = [json.loads(row[0]) for row in db.execute(
        "SELECT body FROM tasks WHERE execution IS NOT NULL ORDER BY updated DESC,rowid DESC LIMIT 1000")]
    # The latest work first: a prompt touches a paused task, and that is no work.
    rows.sort(key=lambda task: task["status"] == "interrupted" and task.get("_paused") or task["updated"], reverse=True)
    # ``unknown``: tests with no earlier version to compare. ``outside``: what there was of the files that no
    # task declared, which count as a change of the one that takes them.
    # ``of``: the task that left each file, for a person. ``settled``: the place in ``rows`` of the latest that answers for it.
    # ``loose``: what there was before the first call without a task, and what changed. ``config``: before a command.
    # ``began``: how the work that left each file had started, for what the file gave then: see reach.noted().
    found = {"tests": {}, "access": {}, "unknown": set(), "outside": {}, "of": {}, "loose": ({}, set()), "began": {}}
    settled, works, begun = {}, [], {}
    for at, other in enumerate(rows):
        if other["status"] == "completed":
            settled.update(dict.fromkeys((other.get("_observed") or {}).keys() - settled.keys(), at))
        if other["status"] == "completed" and not other.get("_unresolved") or other["status"] == "cancelled" and not other.get("_unattended"):
            continue  # it was verified, or a person closed it and what it left is theirs
        closed = other["status"] in ("interrupted", "cancelled", "completed")
        # An open one holds its own, and one that ended with the yes to what it decided answered for that, and for nothing else.
        outside, inside = set(other.get("_unresolved") or {}), set(other["files"]) if closed and other["status"] != "completed" else set()
        if not closed or {p for p in outside | inside if p not in settled and (paths is None or p in paths)}:
            works.append((at, other, closed, outside, inside))
            with suppress(AtipSpecError):
                begun[other["id"]] = (start := records.started(ws, other, now=current), other)
                start["before"][CONFIG] = other.get("_config")
    starts, uncompared = dict(zip(begun, quality.compared(ws, db, [*begun.values()]), strict=True)), {}
    for at, other, closed, outside, inside in works:
        if start := starts.get(other["id"]):
            found["config"] = start["before"].pop(CONFIG, None) or found.get("config")
            outside = outside if closed else set(left_outside(db, other, start["before"], current, ws))
        else:  # its record is gone: nothing says what there was
            start = {"before": dict.fromkeys(outside | inside, "gone"), "revisions": other.get("revisions")}
        left = {p for p in outside | inside if settled.get(p, at) >= at and (paths is None or p in paths)
                and current.get(p) != start["before"].get(p)}
        settled.update(dict.fromkeys(left, at))
        left -= approvals.accepted(db, other["id"], current)
        tests = {**start.get("tests", {}), **other.get("_tests", {})}
        found["tests"].update({p: tests[p] for p in left if tests.get(p)})
        uncompared.update({p: start for p in left if not tests.get(p)})
        found["of"].update(dict.fromkeys(left, f"{other['id'][:12]}, not verified: {naming.of(other)}"))
        found["outside"].update({p: start["before"].get(p) for p in left & outside})
        found["began"].update(dict.fromkeys(left, start))
        # None: it cannot be compared.
        found["access"].update({p: start["access"].get(p, {}) if access.comparable(start) else None for p in left})
    if calls := get(db, LOOSE, []):
        base, changed = loose_changes(db, ws, calls[0], current)
        found["loose"] = base, changed
        for p in changed if paths is None else changed & set(paths):
            found["outside"].setdefault(p, base["before"].get(p))
            if p not in found["access"]:
                found["access"][p] = base["access"].get(p, {}) if access.comparable(base) else None
                uncompared[p] = base
    committed = quality.committed_shapes(ws, {p: start.get("revisions") for p, start in uncompared.items()})
    committed.update({p: shape for p, start in uncompared.items() if (shape := start.get("tests", {}).get(p))})
    found["tests"].update({p: shape for p, shape in committed.items() if shape})
    found["unknown"].update(p for p, shape in committed.items() if not shape and p in uncompared[p]["before"])
    return found


def test_baseline(ws, files, left):
    """What the tests among these files are compared with: what they hold now, unless other work left it unverified
    and it is weaker than what there was before."""
    now = quality.initial_tests(ws, files)
    return {**{p: shape for p, shape in now.items() if p not in left["unknown"]},
            **{p: shape for p, shape in left["tests"].items() if p not in now or quality.weakening(p, shape, now[p])}}


def holds(ws, ref):
    """What a file holds now, or None when it is not there."""
    with suppress(OSError, AtipSpecError):
        return digest(read_regular(local(ws.repository(ref.split(":")[1]), ref.split(":", 2)[2])))
    return None


def went(ws, task, gone):
    task["authorized_deletions"] = sorted({*(task.get("authorized_deletions") or ()), *gone})
    task["specified"] = {**(task.get("specified") or {}), **{p: specs.GONE for p in gone if specs.is_page(ws, p)}}


def settle_deletions(db, ws, task):
    """What a person let go is let go however it is deleted: they are asked about a patch, and the assistant runs `rm`. It counts if it
    was as they read it the last time that this looked, before and after each call, and it is there no more. Once: when it comes back,
    that yes was used (``_back``), and to delete it is asked again."""
    read = {}
    for row in approvals.granted(db, task["id"], f"{task['provider']}:{task['session']}"):
        for ref, its in (json.loads(row["body"] or "{}").get("held") or {}).items() if row["action"] == "delete" else ():
            read.setdefault(ref, set()).add(its)
    now = {ref: holds(ws, ref) for ref in read}
    if gone := {ref for ref in task.get("_let") or () if ref in now and now[ref] is None}:
        went(ws, task, gone)
    if back := {ref for ref in task.get("authorized_deletions") or () if now.get(ref)}:
        task["authorized_deletions"] = [ref for ref in task["authorized_deletions"] if ref not in back]
        task["specified"] = {ref: its for ref, its in (task.get("specified") or {}).items() if ref not in back or its != specs.GONE}
        task["_back"] = sorted({*(task.get("_back") or ()), *back})
    task["_let"] = sorted(ref for ref, its in now.items() if its and its in read[ref] and ref not in (task.get("_back") or ()))


FOLLOWED = ("AtipSpec follows this session by itself: there is nothing to begin, and a task begun by hand would be another one, with a risk that you say. "
            "Go on with the work. For something that needs a specification, write its draft in .atipspec/drafts/: it says what comes next.")


def begin(db, ws, *, session=None, criteria=(), automatic=False, **options):
    """Start an explicit edit or a hook session whose file scope emerges on first use. What changed while a call ran
    without a task counts as changed by now: see unsettled."""
    require(automatic or options.get("files"), "A coordinated edit needs explicit file scope")
    if not automatic:
        # A session that its hooks follow has its task already: one that its assistant begins by hand would be another, with a risk that it says.
        for variable, client in tracking.SESSION_VARIABLES:
            if (own := os.environ.get(variable)) and db.execute("SELECT 1 FROM turns WHERE status='open' AND provider=? AND session=?", (client, tracking.session_id(own))).fetchone():
                raise AtipSpecError(FOLLOWED)
    require(
        isinstance(criteria, (list, tuple)) and strings(list(criteria)) and len(criteria) <= 100,
        "Expected at most 100 named acceptance tests",
    )
    task_id = uuid4().hex
    session = identifier(session or task_id)
    provider = options.get("client") or "cli"
    existing = tracking.session_task(db, provider, session)
    require(
        # Implemented work only waits for verification: the session may start its next objective.
        not existing or existing["status"] in ("interrupted", "implemented"),
        f"Session already has an open task {existing and existing['id']}. Finish, cancel or checkpoint it first.",
    )
    # The objective is the short form; the request keeps what did not fit in it.
    request_text = bounded(options["goal"])
    options["goal"] = title(options["goal"], 512)
    with event_scope(task_id=task_id, provider=provider):
        packet = coordinate(db, ws, observed=automatic, **options)
    files = packet["task"]["files"]
    current = tracking.footprint(db)
    created = timestamp()
    risk = packet["risk"]
    workflow = packet["workflow"]
    task = {
        "id": task_id,
        "session": session,
        "provider": provider,
        "created": created,
        "_started": created,
        "goal": packet["task"]["goal"],
        "files": files,
        "changed": [],
        "factors": packet["task"]["factors"],
        "criteria": list(criteria),
        "risk": risk["level"],
        "mode": workflow.get("mode", "DIRECT"),
        "workflow": workflow["steps"],
        "reason": workflow["reason"],
        "evidence": None,
        "checks": [],
        "approval": None,
        "revisions": tracking.revisions(db),
        "references": packet["context"]["sources"],
        "context_summary": summary(packet["context"]),
        "status": "created",
        "phase": "context",
        "turns": 0,
        "assurance": None,
        "automatic": automatic,
        "usage": {**dict.fromkeys(("tools", "retries", "delegations", "estimated_tokens", "seconds"), 0),
                  "tokens": None, "cost": None},
        **tracking.metadata(db, files),
    }
    if request_text != task["goal"]:
        task["request"] = request_text
    tracking.count(task, risk["relations"])
    packet["task_id"] = task_id
    task["execution"] = None
    with tracking.scope(task):
        emit(db, "task.created", mode=task["mode"], risk=task["risk"])
        reason = tracking.charge(db, ws, task, estimated=packet["context"]["estimated_tokens"])
        # HIGH or CRITICAL work is created and held for a person; anything else that is not ready is blocked.
        held = workflow["status"] not in PROCEED and workflow["reason"] == "authorization-required"
        if workflow["status"] not in PROCEED and not held:
            reason = workflow["reason"] or workflow["status"]
        if not reason:
            conflicts = tracking.LocalReservations(db).claim(task_id, {p: current.get(p) for p in files})
            if conflicts:
                reason = tracking.reserved(db, conflicts)
        if reason:
            tracking.block(db, task, reason)
            if workflow["status"] == "ready":
                workflow.update(status="blocked", reason=reason)
            return packet
    start, left = as_it_is(db, ws), unsettled(db, ws)
    config, (base, loose) = start["before"].pop(CONFIG), left["loose"]
    start["config"] = config if config == get(db, AGREED) else left.get("config") or config
    start.update({field: base[field] for field in ("config", "specs", "held", "revisions") if field in base})
    task["_config"] = start["config"] if start["config"] != config else None
    task["_came"] = {p: left["of"][p] for p in files if p in left["of"]}
    taken = {p: left["outside"][p] for p in {*files, *loose} if p in left["outside"]}
    if taken:
        # It answers for them from now on, whether it changes them again or not.
        task["_observed"] = {p: current.get(p) for p in taken}
        start["before"] = {p: sha for p, sha in {**start["before"], **taken}.items() if sha is not None}
    record = records.seal(
        ws,
        "execution",
        db=db,
        task_id=task_id,
        data={
            **start,
            "at": created,
            "task": packet["task"],
            "tests": test_baseline(ws, files, left),
            "names": reach.noted(ws, files, start["before"], left["began"]),
            "access": access.joined(access_profiles(db), left["access"]),
            "subject": risk["subject"],
            "task_id": task_id,
            "criteria": task["criteria"],
        },
    )
    task["execution"] = packet["execution"] = record["id"]
    if not automatic:
        tracking.attach_turn(db, provider, session, task)
    if held:
        approvals.request(task, action=risk["action"], level=risk["level"], files=files, reason="authorization-required", risk=risk)
        tracking.block(db, task, "authorization-required", status="waiting_approval")
        return packet
    task["status"] = "in_progress"
    tracking.transition(db, task, "implement" if files else "discover-scope")
    tracking.persist(db, task, "task.started")
    return packet


def unrelated_changes(db, task, after, ws):
    """Changes accounted for by another task: the files of open work, and the content that completed
    or paused work left. Cancelled work accounts for nothing: what it left behind has no owner. And the
    files that are as `atipspec init` or `connect` left them, by its receipts."""
    independent = set()
    for client in CLIENTS:
        with suppress(OSError, ValueError, TypeError, AttributeError, KeyError, AtipSpecError):  # none, or an odd one
            receipt = decode(read_regular(local(ws.root, f".atipspec/state/integrations/{client}.json")))
            independent.update(p for f, its in receipt.items() if after.get(p := f"file:root:{f}") == its["after"])
    for row in db.execute(
        "SELECT body FROM tasks WHERE updated>=? AND id!=? AND execution IS NOT NULL",
        (task["created"], task["id"]),
    ):
        other = json.loads(row[0])
        if other["status"] == "cancelled" and (task["id"] or other.get("_unattended")):
            continue  # for the calls without a task, what a person closed is theirs
        if set(other["repositories"]) & set(task["dependencies"]):
            continue
        for path in other["files"]:
            if other["status"] not in ("completed", "interrupted", "cancelled") or (
                path in other.get("_observed", {}) and other["_observed"][path] == after.get(path)
            ):
                independent.add(path)
    return independent


def finish(db, ws, key, reports=(), unchecked=False, untested=None, checked=None, evidence=()):
    """``unchecked``: it ends although nobody checked what no test can, and it says so. ``checked``: how the assistant says that
    it checked it, and ``evidence`` the files that show it: that ends it if a person left it to the assistant, and else is for the
    person who accepts it. ``untested``: why, if it
    has no tests to run, a person is asked to accept that it ends without them."""
    task = tracking.load_task(db, key, optional=True)
    if task is None:
        moved = tracking.load_task(db, records.unseal(ws, "execution", key).get("task_id"), optional=True)
        raise AtipSpecError(f"A resume replaced this execution. Verify with: atipspec finish {moved['execution']}"
                            if moved else "Task state unavailable. Resume its checkpoint first.")
    require(task["execution"], "This task never started, so there is nothing to verify")
    if task["status"] == "completed" and checked:
        return {"result": "looked", "criteria": looked.again(db, ws, task, clean_text(checked, 600), evidence), "execution": {"id": task["execution"], "task_id": task["id"]}}
    start = records.started(ws, task, db)
    require(task["status"] not in tracking.TERMINAL, f"Task already {task['status']}")
    require(not tracking.paused(task), "Resume this checkpoint before verifying")
    from .lifecycle import withdraw

    task["_unchecked"] = bool(unchecked)
    task["looks"] = specs.standing(db)
    withdraw(db, ws, task)  # the person did not let a call run, and the work goes on to its end without it
    settle_deletions(db, ws, task)  # a line may delete it and end the work
    with tracking.scope(task):
        return _finish(db, ws, start, task, reports, untested, checked, evidence)


def _proof(db, ws, receipt, task, relevant, after, unattributed):
    """What the tests say of this work, for who decides on it: in one line, the first one."""
    from .graph import impact
    from .policy import unproven

    if reports := receipt["imported_junit"]:
        counts = Counter(case["status"] for report in reports for case in report["cases"])
        return ", ".join(f"{counts[s]} {s}" for s in ("failed", "passed", "skipped", "unknown") if counts[s]) or "the report has none"
    given, failing = quality.not_given(ws, task, relevant)
    if given or failing:
        return "none were given to this check" + (f", and {', '.join(given[:3])} has results after the last change" if given else "") + (
            f". Seen failing: {', '.join(failing[:5])}" if failing else "")
    names = [path.split(":", 2)[2] for path in relevant]
    if names and all(map(unproven, names)):
        return "none were run, and no test covers this kind of file: read it"
    code = [path for path in relevant if quality.PROGRAM.search(path) and path in after][:5]
    found = sorted({test["path"] for path in code for test in impact(db, ws, path)["tests"]} - {None})
    others = [path.split(":", 2)[2] for path in unattributed]
    return "none were run" + (f". These look related: {', '.join(found[:4])}{' and more' if len(found) > 4 else ''}" if found else "") + (
        f". It also covers what changed and nobody knows who did: {', '.join(others[:4])}{' and more' if len(others) > 4 else ''}" if others else "")


def _finish(db, ws, start, task, reports, untested=None, checked=None, evidence=()):
    tracking.adopt_revisions(db, ws, task, start["before"])
    after = tracking.footprint(db)
    changed = tracking.difference(start["before"], after)
    unexplained = set(changed) - set(task["files"]) - unrelated_changes(db, task, after, ws)
    # A call that ended with an error reports nothing: what it wrote is claimed here at the latest.
    mine = claim_changes(db, task, unexplained, after) if task.get("automatic") else ()
    tracking.settle_effects(db, task, after, mine)
    found = specs.follow(db, ws, task, start, after)  # with what others left of its specifications
    if checked:
        specs.say_checked(db, ws, task, found, after, checked, looked.kept(ws, specs.proof(ws, task, after, evidence, reports)))
    specs.looked_for_them(task, found, after)
    specs.save(ws, task, ending=True)
    changed = tracking.difference(start["before"], after)
    unexplained -= set(task["files"])
    # What a person accepted in another task while this one was open is not asked again, while it is the same.
    for (other,) in db.execute("SELECT DISTINCT task_id FROM approvals WHERE task_id!=? AND created>=?", (task["id"], start["at"])):
        unexplained -= approvals.accepted(db, other, after)
    unexplained = sorted(unexplained)
    task["_unresolved"] = {p: after.get(p) for p in unexplained}  # for whoever resumes this, or takes those files
    # A declared scope is broken by any other change. A discovered scope is not: nobody knows who made
    # those changes. They are named, and what they hold is checked as the rest.
    unattributed, unexpected = (unexplained, []) if task.get("automatic") else ([], unexplained)
    # What is decided for the first time holds nothing back: it goes on by itself once the rest ends, and it is no part of what is checked.
    beside = deciding.apart(task, changed)
    relevant = sorted(set(changed) & (set(task["files"]) | set(unexplained)) - beside)
    declared = task.get("factors", start["task"]["factors"])
    risk = assessment(db, ws, {**start["task"], "files": [ref for ref in task["files"] if ref not in beside],
                               "factors": sorted(set(declared) | tracking.counted(task, changed))}, start, final=True)
    for path in unexplained:
        external = assessment(db, ws, {"goal": task["goal"], "action": "edit", "files": [path], "factors": []}, start,
                              final=True)
        risk["level"] = max(risk["level"], external["level"], key=RANKS.index)
        for field in ("because", "review"):
            risk[field] += external[field]
        risk["content"].update(external["content"])
        risk["layers"] += external["layers"]  # what a rule says of that file holds as well
        risk["reached"].update(external["reached"])
        risk["matched"] = [*risk["matched"], *external["matched"]]
        risk["without_rules"] = max(risk["without_rules"], external["without_rules"], key=RANKS.index)
    config = digest(canonical(ws.config))
    if set(relevant) <= set(unexplained) and not unexpected and not specs.proposes(ws, task) and _undone(db, task, start, config) and not any(
            path not in after or path in risk["content"] for path in unexplained):
        return _discard(db, task)
    emit(db, "risk.evaluated", action="edit", level=risk["level"], phase="verify")
    risk["consumers"] = specs.consumers(db, ws, relevant, found)
    new = [link for link in get(db, "links", []) if link not in start.get("links", [link])]
    risk["consumers"] += [f"Unverified: {n}" for n in new[:5]] + [f"Unverified: {len(new)} in all"] * (len(new) > 5)
    risk.update(specs.question(db, ws, task, found, rest=bool(beside)))
    from .policy import authorized_before

    tracking.transition(db, task, "verify")
    # HIGH or CRITICAL work, or work that drops existing test expectations, is closed only after
    # a person approved it for these files (before acting, or now at verification).
    if ws.config.get("approvals") == "all" and not approvals.agreed(db, task):
        risk["whole"] = True
    risk["authorized_before"] = authorized_before(db, ws, task, risk, relevant, start)  # never where they decide on every task
    granted = approvals.valid(db, {**task, "risk": risk["level"]}, "integrate", task["files"], now=after)  # not that of an action that was only asked
    if not granted and not risk.get("whole") and not unexplained and (gone := approvals.deleting(db, task, relevant, after)):
        # That deletion is all there is: at the end it would be the same question, with nothing left to review.
        granted, risk["deleted"] = gone, True
    risk["approved_by"] = granted["approver"] if granted else None
    # What the person saw when deciding: anything removed since then is not covered.
    seen = json.loads(granted["body"] or "{}") if granted else {}
    risk["approved_review"] = risk["review"] if risk.get("deleted") else seen.get("review", [])
    risk["approved_content"] = seen.get("content") or {}
    # A command they ran or a review that is missing they confirmed for the content they saw: that of every
    # file, without comments in those that control access.
    held = {**(seen.get("accepts") or {}), **risk["approved_content"]}
    same = held == {**{p: after.get(p) for p in relevant}, **risk["content"]}  # a file that went away since then is another content
    risk["confirmed"] = [*risk["approved_review"], *seen.get("unreviewed", [])] if same else ()
    if same and seen.get("untested") and not untested:
        risk["untested"] = {**seen["untested"], "by": granted["approver"], "approval": granted["id"]}
    outcomes, failures = quality.checks(db, ws, start, task, after, risk, relevant, unexpected, reports,
                                        unattributed=unattributed, found=found)
    said = {}
    if config not in (start["config"], get(db, AGREED)):
        said["workspace configuration"] = (f"configuration {config[:12]}", "Workspace policy or registry changed")
    if reason := tracking.charge(db, ws, task, retry=bool(task["evidence"])):
        said["budget"] = (reason, f"{reason}. The person can raise it in .atipspec/workspace.json, or accept that this work ends over it")
    if left := sorted(ref for ref, sha in (task.get("_unwanted") or {}).items() if ref in changed and after.get(ref) == sha):
        detail = f"They did not want what this was changed for, and it is still there: {', '.join(ref.split(':', 2)[2] for ref in left)}. Undo it, or they accept it as it is"
        said["refused change"] = (detail, detail)
    for name, (item, detail) in said.items():
        settled = risk.get("approved_by") and item in risk["approved_review"]
        outcomes.append(quality.entry(name, "ACCEPTED" if settled else "BLOCKED", detail, items=[item]))
        failures += [] if settled else [detail]
    # A person's rejection, or what else stopped it since an earlier verification, which this one replaces.
    stopped = task.get("rejected") or (
        task["status"] == "blocked" and task["reason"] != task.get("_verdict") and task["reason"])
    if stopped:
        failures.append(stopped)
    # A review asked for by an earlier verification is replaced by this one. Any other question stays open.
    question = approvals.pending(task)
    if question and (question["action"] == "integrate" or question.get("spec")):
        question = task["approval"] = None
    if question:
        outcomes.append(quality.entry("decision", "BLOCKED", f"A person has not answered yet: {question['reason']}. "
                                      f"Ask them: {tracking.ask_with(task)}"))
        failures.append(outcomes[-1]["detail"])
    asked = tracking.requests(db, task, waiting=False)
    # The work this receipt proves: what was asked, who did it, what is only inferred or unknown,
    # and the decision it relied on.
    execution = {
        "id": task["execution"],
        "task_id": task["id"],
        "changed": [p for p in relevant if p not in unattributed],
        "risk": risk["level"],
        "quality": outcomes,
        "scope_violations": unexpected,
        "criteria": task["criteria"],
        **({"consumers": risk["consumers"]} if risk["consumers"] else {}),
        "title": naming.name(task)[0],
        **{field: task.get(field) for field in ("goal", "provider", "session", "checkpoint")},
        "requests": asked,
        "requests_waiting": [r for r in tracking.requests(db, task) if r not in asked and r != task["goal"]],
        # What somebody said that was left. Only who did the work knows whether it is done: it is told, and never dropped in silence.
        "said_pending": [p for p in task.get("pending") or [] if p not in ("implement", "verify") and not p.startswith("fix: ")]
        if task.get("pending_declared") else [],
        "inferred_changes": [p for p in task.get("inferred_changes") or [] if p in relevant],
        "unattributed_changes": unattributed,
        "approval": {k: granted[k] for k in ("id", "approver", "action")} if granted else None,
        # What a person authorized before it was written. It is no acceptance of how it ended: that was checked.
        **({"authorized_before": risk["authorized_before"]} if risk["authorized_before"] else {}),
        # What a person accepted without a proof. It is never among what passed.
        **({"exceptions": [{"check": "behavioral tests", **risk["untested"]}]} if risk.get("untested") and any(
            c["name"] == "behavioral tests" and c["status"] == "ACCEPTED" for c in outcomes) else {}),
    }
    receipt = records.verify(db, ws, reports, execution=execution, extra_failures=failures,
                             confirmed=risk.get("confirmed", ()))
    task["failed_reports"] = _still_failing(task, receipt, outcomes)
    task["unattributed_changes"] = unattributed
    status = "blocked" if task.get("rejected") else outcome(receipt)
    tested = any(c["name"] in ("JUnit", "criterion") and c["status"] == "PASSED" for c in receipt["quality"])
    task.update(
        # Passing reports supplied to finish, not runs AtipSpec observed: no proven provenance.
        assurance="reported" if tested else "structural",
        status=status,
        risk=risk["level"],
        checks=receipt.get("quality", outcomes),
        changed=execution["changed"],
        requests=execution["requests"],
        evidence=receipt["id"],
        _observed={p: after.get(p) for p in {*relevant, *beside}},
        reason=clean_text(" | ".join(receipt["failures"] or receipt["limits"])) or None,
        memory_review=sorted(
            set(task["contracts"])
            | {n["id"] for n in task["references"] if n["kind"] in ("requirement", "specification", "decision")}
        ),
    )
    task["_verdict"] = task["reason"]
    task["_finished"] = tracking.content(after, set(changed) & set(task["files"]))
    if question and not task.get("rejected"):
        status = task["status"] = "waiting_approval"
    # Settings that changed meanwhile are decided first and on their own: they say whether a work can end without tests.
    settings = any(c["name"] == "workspace configuration" and c["status"] not in tracking.SETTLED for c in receipt["quality"])
    untested = None if settings else untested
    if not question and not task.get("rejected") and (risk.get("spec") or _only_review(receipt, untested, settings)):
        # Only a person's review is missing: no decision yet, or the change went beyond the one
        # they took (new removed expectations). Ask with what is new.
        open_checks = sorted((c for c in receipt["quality"] if c.get("required") and c["status"] not in tracking.SETTLED), key=lambda c: len(c["detail"]))
        by_hand = {} if task["_unchecked"] or risk.get("spec") else specs.by_hand(task, found, after)
        rest = [c for c in open_checks if not _by_hand(c)]
        # What the agent can also undo stops nothing: the person accepts it, or the work goes on.
        optional = not risk.get("spec") and (bool(untested) or any(c["name"] in ACCEPTABLE for c in rest) or bool(by_hand) and not rest)
        status = task["status"] = status if optional else "waiting_approval"
        # Everything reviewable, settled before or not: this decision replaces the earlier one.
        unreviewed = [item for c in receipt["quality"] if c["name"] == "security review" for item in c.get("items", [])]
        # Who said that they look at it is asked whether they did, and not to accept what nobody saw.
        own = bool(by_hand) and not rest and bool(task.get("chat")) and (task["looks"] or {}).get("by") == "person" and not any(one["how"] for its in by_hand.values() for one in its.values())
        also = {} if own or untested else deciding.also(db, ws, task, found, beside)
        review = [item for c in receipt["quality"] for item in c.get("items", []) if item not in unreviewed]
        if risk.get("spec"):  # first what is wanted, on its own; the rest is asked once it is agreed
            approvals.request(task, action="edit", level=risk["level"], files=task["files"], reason=risk["reason"], risk=risk)
        else:
            approvals.request(task, action="integrate", level=risk["level"], files=task["files"],
                              # Named before what each one says: a long one hides none of the others.
                              reason="; and ".join([
                                  *([f"{', '.join(c['name'] for c in rest)}: " * (len(rest) > 1) + "; ".join(c["detail"] for c in rest)] if rest else []),
                                  *([f"no test can check {', '.join(ac for its in by_hand.values() for ac in its)}"] if by_hand else [])]),
                              review=review,
                              risk={**risk, "open": [c for c in rest if not c.get("untested")], "unreviewed": unreviewed,
                                    **({"seen": {ref: {ac: one["mark"] for ac, one in its.items()} for ref, its in by_hand.items()},
                                        "how": {ref: {ac: one["how"] for ac, one in its.items()} for ref, its in by_hand.items()},
                                        "specification": specs.to_accept(by_hand)} if by_hand else {}),
                                    **({"own": True} if own else {}), **({"also": also} if also else {}),
                                    "tests": _proof(db, ws, receipt, task, relevant, after, unattributed),
                                    **({"untested": {"reason": untested}} if untested else {}),
                                    "accepts": {p: after.get(p) for p in sorted({*relevant, *also.get("spec", ())})}})
        task["approval"].update({"optional": True} if optional else {})
        receipt["decision"] = task["approval"]["brief"]
        emit(db, "approval.requested", action=task["approval"]["action"], level=risk["level"], files=task["files"][:16])
    if status == "completed":
        answered(db, ws, config if config != start["config"] else get(db, AGREED))
        task["_unresolved"] = {}
        deciding.without(db, task, beside) if beside else None
        if "specs" in start:  # an earlier version did not ask what its specifications need
            task["_left"] = {**(task.get("_left") or {}), **{ref: specs.noted(db, ref, specs.shape(ws, ref)) for ref in specs._own(task)[0]}}
        looked.finished(db, ws, task, after)
        earlier, unseen = looked.outdated(db, ws, after, relevant)
        if (earlier or unseen) and checked and evidence:  # they looked at the page again, with this change in it
            looked.again(db, ws, task, clean_text(checked, 600), evidence, changed=relevant)
            earlier, unseen = looked.outdated(db, ws, after, relevant)  # what it did not name is as it was
        receipt["looked_before"], receipt["never_looked"] = earlier, unseen
        # Verified and closed in one explicit step: every mandatory check passed.
        tracking.transition(db, task, "verified")
        emit(db, "task.verified", evidence=receipt["id"], assurance=task["assurance"])
    tracking.transition(db, task, status)
    tracking.persist(db, task, TOPICS.get(status, "task.updated"))
    if beside and status == "completed":
        other, asked = deciding.goes_on(db, ws, task, beside)
        receipt["proposed"] = {"task": other["id"], "pages": sorted(ref.split(":", 2)[2] for ref in beside), "missing": asked.get("missing"),
                               "must": chat.told(asked["must"], asked.get("outside"), other.get("chat") or other.get("speaks"), asked.get("decided")) if asked.get("must") else [],
                               "ask_with": tracking.ask_with(other), "shown": bool(asked.get("spec")) and other.get("_shown") == approvals.shows(asked)}
    # The recorded state, so the receipt suggests the same next step as the task.
    receipt["task_state"] = {k: task.get(k) for k in ("status", "rejected", "exceeded")}
    receipt["task_state"].update({"note": task["_note"]} if task.get("_note") else {})
    receipt["task_state"].update(stage=specs.stage(task), ask_with=tracking.ask_with(task))
    receipt["task_state"].update({k: task[k] for k in ("chat", "_delegated") if task.get(k)})
    receipt["task_state"]["approval"] = {k: (task.get("approval") or {}).get(k) for k in ("status", "optional", "via", "told", "spec", "accepts", "untested", "own", "no_tdd")
                                         if k in ("status", "optional") or k in (task.get("approval") or {})}
    receipt["task_state"]["approval"].update({k: (task.get("approval") or {}).get(k) for k in ("seen", "how", "reason")})
    receipt["task_state"]["looks"] = task["looks"]
    if task.get("chat") and chat.kind(approvals.pending(task)):  # what they have to read, so that the first time it is all there
        receipt["task_state"]["must"] = approvals.must_tell(task)
    elif task.get("chat") and (task.get("looks") or {}).get("by") == "person":  # and what is theirs to look at, as it will be asked
        agreed = task.get("_agreed") or {}
        receipt["task_state"]["must"] = [text for c in task.get("checks") or [] if c["name"] == "criterion" and c["status"] == "UNKNOWN" and c.get("spec")
                                         if (text := agreed.get(c["spec"], {}).get("criteria", {}).get(str(c["detail"]).split(" ")[0], {}).get("text"))]
    return receipt


def _undone(db, task, start, config):
    """Whether this work, of which nothing is left, changed something once and leaves nothing else that a person answers for."""
    return (task.get("_touched") and not task.get("rejected") and not (approvals.pending(task) or {}).get("unrun")
            and config in (start["config"], get(db, AGREED)))


def _discard(db, task):
    """The work was undone: it is closed without a verification, and what is asked next has a task of its own."""
    task.update(approval=None, changed=[], _unattended=True)
    tracking.set_status(db, task, "cancelled", reason=NOTHING_LEFT, topic="task.cancelled")
    return {"result": "discarded", "execution": {"id": task["execution"], "task_id": task["id"], "risk": task["risk"], "changed": []},
            "quality": [], "failures": [], "limits": [], "task_state": {"status": "cancelled"}}


def claim_changes(db, task, unexplained, current):
    """Add to a discovered scope what this task's own calls changed, and return it."""
    mine = tracking.settle(db, task, unexplained, current) if unexplained else set()
    if mine and not tracking.LocalReservations(db).claim(task["id"], {p: current.get(p) for p in mine}):
        files = sorted(set(task["files"]) | mine)
        task.update(files=files, **tracking.metadata(db, files))
        task.setdefault("_observed", {}).update({p: current.get(p) for p in mine})
    return mine


def _still_failing(task, receipt, outcomes):
    """Reports with failed tests that no later report has made good. Leaving a failed report out of the
    next verification, or approving the work, does not make its tests pass."""
    fresh = not any(c["name"] == "report freshness" and c["status"] != "PASSED" for c in outcomes)
    results = receipt["imported_junit"]
    clean = [r for r in results if r["cases"] and all(c["status"] == "passed" for c in r["cases"])] if fresh else []
    passed = {c["id"] for r in clean for c in r["cases"]}
    failing = [
        {"path": r["path"], "sha256": r["sha256"], "cases": [c["id"] for c in r["cases"] if c["status"] == "failed"][:50]}
        for r in results if any(c["status"] == "failed" for c in r["cases"])
    ]
    replaced = {r["path"] for r in [*clean, *failing]}
    kept = [f for f in task.get("failed_reports") or []
            if f["path"] not in replaced and not (f["cases"] and set(f["cases"]) <= passed)]
    return [*kept, *failing][-20:]


ACCEPTABLE = {"scope", "refused change", "deletion", "reference revisions", "dependencies", "test strength", "workspace configuration", "budget",
              "verification coverage", "static analysis"}
REVIEWABLE = {"risk", "test expectations", "authorship", "guided rules", "security review"} | ACCEPTABLE


def _by_hand(check):
    """Whether this check is what no test proves and waits for a person."""
    return check["name"] == "criterion" and check["status"] == "UNKNOWN" and specs.TO_CHECK in check["detail"]


def _only_review(receipt, untested=None, settings=False):
    """True when the only open mandatory checks are reviews a person can resolve by approving, and, if it is asked for
    (``untested``), that no test was run. With new ``settings``, missing tests do not stop that they are decided."""
    open_ = [c for c in receipt["quality"] if c.get("required") and c["status"] not in tracking.SETTLED]
    if settings:
        open_ = [c for c in open_ if c["name"] != "behavioral tests" or c["status"] == "FAILED"]
    if untested:
        if not any(c.get("untested") for c in open_):
            return False
        open_ = [c for c in open_ if not c.get("untested")]
    by_hand, open_ = any(map(_by_hand, open_)), [c for c in open_ if not _by_hand(c)]
    # A failed rule, a review that the work needs or a forbidden change is not answered with a yes.
    return bool(open_ or untested or by_hand) and all(c["name"] in REVIEWABLE and (c.get("items") or c["name"] == "risk") and (
        c["status"] != "FAILED" or c["name"] == "scope") for c in open_)


EVIDENCE_CHECKS = {"behavioral tests", "criterion", "JUnit", "verification coverage", "test strength", "test first",
                   "review", "security review"}
TOPICS = {"completed": "task.completed", "failed": "task.failed", "blocked": "task.blocked"}


def outcome(receipt):
    """Map a verification record to a task state. SKIPPED and UNKNOWN never count as passed."""
    required = [c for c in receipt["quality"] if c.get("required") and c["status"] not in tracking.SETTLED]
    if any(c["status"] == "FAILED" for c in required) or (receipt["result"] == "failed" and not required):
        return "failed"
    names = {c["name"] for c in required}
    if names & EVIDENCE_CHECKS and names <= EVIDENCE_CHECKS | {"risk"}:  # first the proof, and then a person decides
        return "verification_pending"
    if required or receipt["result"] != "passed":
        return "blocked"
    return "completed"
