"""What is proposed to be decided, beside the rest of a work.

Something that is decided for the first time holds nothing back. So it ends with the yes of a person, without anything else to check; it goes on
waiting by itself when the work in which it came up ends before they answer; and if nobody answered, it is asked with the next
proposal of the same session, in one question. What another session proposed is never asked here."""

from __future__ import annotations

from ..trust import read_regular
from . import approvals, chat, decisions, drafts, specs, tracking
from .clients import CLIENTS
from .records import started


# What is said after a yes to what is decided, when nothing else of that work is left: whoever gives it may have asked for more.
REST = "If something is left of what they asked, go on now with it and ask nothing else. Nothing else is needed for it."


def only_decides(task):
    """Whether all that there is of a work is something that it proposes to decide, and that holds nothing back: what they ask next goes on
    beside it, and nobody has to say what becomes of it."""
    return bool(specs.pending(task)) and not specs.holding(task) and not task.get("beside") and (specs.only_pages(task) or not task.get("changed"))


def without(db, task, refs):
    """This work does not answer for these pages any more."""
    for its in ("specs", "written", "specified", "_specs", "_before", "_observed", "_agreed", "_saved", "_left"):
        if task.get(its):
            task[its] = {ref: one for ref, one in task[its].items() if ref not in refs}
    files = [ref for ref in task["files"] if ref not in refs]
    task.update(files=files, changed=[ref for ref in task.get("changed") or () if ref not in refs], _free=[], **tracking.metadata(db, files))


def apart(task, changed):
    """The pages that go on waiting by themselves when this work ends, as it did something else: see goes_on."""
    waits = {*specs.pending(task)}
    return set() if not waits or task.get("beside") or specs.holding(task) or not {*changed} & {*task["files"]} - waits else waits


def also(db, ws, task, found, refs):
    """What this work proposes to decide, to be asked in the same question as how it ends, when a person has to accept that: {"spec": what they say yes to,
    "must": the lines that they read}. Nothing when it is not ready, nor where a client asks it in a window of its own."""
    asked = specs.question(db, ws, task, found) if refs and task.get("chat") else {}
    if "missing" in asked or not asked.get("must") or asked["spec"].keys() != {*refs}:
        return {}
    for ref in refs:  # what its page will have is what there is now: else it would be another work than the one that they accept
        _, repo, name = ref.split(":", 2)
        if decisions.accepted(raw := read_regular(drafts.place(ws.repository(repo), name))) != raw:
            return {}
    return {"spec": asked["spec"], "must": chat.told(asked["must"], asked.get("outside"), task["chat"], asked.get("decided"))}


def _takes(db, ws, task, refs, start, current):
    """This work answers for these pages from now on. Returns those that it could take."""
    taken = [ref for ref in refs if not tracking.LocalReservations(db).claim(task["id"], {ref: current.get(ref)})]
    if taken:
        files = sorted({*task["files"], *taken})
        task.update(files=files, changed=sorted({*(task.get("changed") or ()), *taken}), **tracking.metadata(db, files))
        task.setdefault("_observed", {}).update({ref: current.get(ref) for ref in taken})
        specs.follow(db, ws, task, start, current)
    return taken


def goes_on(db, ws, task, refs):
    """A work ended, and what it proposes to decide still waits for a person: it is of the work that its session has open or, without one, it
    has one of its own from now on. Returns it, with the question that it asks."""
    from .coordinator import begin
    from .lifecycle import _speaks

    here = tracking.session_task(db, task["provider"], task["session"])
    if here and here["id"] != task["id"] and here.get("execution") and here["status"] not in ("interrupted", "implemented"):
        with tracking.scope(here):
            start, current = started(ws, here, db), tracking.footprint(db)
            _takes(db, ws, here, sorted(refs), start, current)
            tracking.persist(db, here)
            return here, specs.question(db, ws, here, specs.follow(db, ws, here, start, current))
    known = {its: task.get(its) for its in ("_shown", "_proposed", "_listed", "_listed_in")}  # what they were shown already is not insisted on
    client = task["provider"] if task["provider"] in CLIENTS else None
    packet = begin(db, ws, goal=task["goal"], files=sorted(refs), client=client, session=task["session"], automatic=True, factors=[], depth=1)
    other = tracking.required_task(db, packet["task_id"])
    if not other.get("execution"):
        return other, {}
    with tracking.scope(other):
        _speaks(db, other)
        other.update(known, turns=max(1, task.get("turns", 0)), changed=sorted(refs))
        asked = specs.question(db, ws, other, specs.follow(db, ws, other, started(ws, other, db), tracking.footprint(db)))
        tracking.persist(db, other)
    return other, asked


def waiting(db, provider, session, but=None):
    """The works of a session that only wait for a person to say whether something is decided, the latest first. One that was put off on
    purpose waits for whoever resumes it."""
    return [other for other in tracking.stored(db, "provider=? AND session=? AND status NOT IN ('completed','cancelled')", provider, session)
            if other["id"] != but and other.get("execution") and not other.get("beside") and specs.pending(other) and (specs.only_pages(other) or not other.get("changed"))
            and specs.asks_for(other) == "decision" and not tracking.paused(other) and not other.get("rejected")]


def gathered(db, ws, task, start, current, shown=None):
    """What this session proposed to decide in another work, and nobody answered, is of this one from now on: it is asked with what this one
    proposes. What holds the code back stays where it is, unless it is the one that they are ``shown``. Returns whether there was something."""
    taken = []
    for other in [other for other in waiting(db, task["provider"], task["session"], but=task["id"]) if not specs.holding(other) or other["id"] == (shown or {}).get("id")]:
        refs = [ref for ref in specs.pending(other) if ref in other["files"]]
        without(db, other, refs)
        other["approval"] = None
        with tracking.scope(other):
            tracking.set_status(db, other, "cancelled", reason=f"what it proposes goes on in task {task['id'][:12]}", topic="task.cancelled")
        taken += _takes(db, ws, task, refs, start, current)
    return bool(taken)


def left(db, ws, provider, session):
    """What is proposed to be decided, and no open work of this session asks about: [the draft, how to go on with it], or None."""
    from .given import waiting as drafted

    works = tracking.open_tasks(db, limit=None)
    for ref, draft in sorted(drafted(ws).items()):
        if not drafts.is_decision(ref) or draft == ref.split(":", 2)[2]:
            continue
        its = next((work for work in works if ref in specs.pending(work)), None)
        if its is None:
            return [draft, "write it again with your editor, also as it is"]
        if tracking.paused(its) and (its["provider"], its["session"]) == (provider, session):
            return [draft, f"atipspec resume {its['id'][:12]}"]
    return None


def ended(db, ws, task, *, close=True):
    """A work that only proposed what is decided ends with their yes: each page is in its place, and nothing else of it is to be checked. It is
    closed when the response to that yes ends: until then it is the work of what is left of what they asked, and the one that they may not want any more.
    Returns whether it is over. What changed meanwhile, and nobody answered for, is left for whoever goes on from it."""
    from .coordinator import left_outside
    from .index import refresh
    from .quality import entry

    if task["status"] in tracking.TERMINAL or tracking.paused(task) or not task.get("execution") or specs.pending(task) or not any(map(drafts.is_decision, task.get("specified") or ())):
        return False
    refresh(db, ws)
    start, current = started(ws, task, db), tracking.footprint(db)
    changed = {*tracking.difference(start["before"], current)} & {*task["files"]}
    accepted = task.get("specified") or {}
    if not changed or any(not specs.is_page(ws, ref) or not drafts.is_decision(ref) or ref not in accepted for ref in changed) or approvals.pending(task):
        return False
    if not close:
        return True
    own, who = sorted(changed), (task.get("approval") or {}).get("by") or "a person"
    task.update(
        changed=own, reason=None, _unresolved=left_outside(db, task, start["before"], current, ws), _observed={ref: current.get(ref) for ref in own},
        _left={**(task.get("_left") or {}), **{ref: specs.noted(db, ref, specs.shape(ws, ref)) for ref in own}},
        checks=[entry("decision", "ACCEPTED", f"{', '.join(ref.split(':', 2)[2] for ref in own)}: accepted by {who}", by="person")])
    with tracking.scope(task):
        tracking.set_status(db, task, "completed", topic="task.completed")
    return True


def asks(task):
    """The question about the pages of this work that wait."""
    return chat.asks(specs.asks_for(task), task["chat"])
