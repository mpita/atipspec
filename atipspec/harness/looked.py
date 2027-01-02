"""What was looked at of the criteria that no test proves, for whoever works on them later, in any session and with any client:
who said it and how, what shows it, and the files that were there. The register is of the project, and not of a task: a later
change of one of those files makes it earlier than what there is now, and nothing here is ever a proof that it was right.

The file that shows it is copied where Git keeps nothing (``.atipspec/state``), so that the next picture does not take its
place. Only what the assistant names for a criterion is kept, and only for ``evidence_days``."""

from __future__ import annotations

import os
import time
from pathlib import Path

from ..errors import AtipSpecError
from ..trust import canonical, digest, read_regular, timestamp
from . import specs, tracking
from .records import AREA
from .store import SECRET, emit, get, put
from .workspace import PREFERENCES, atomic, local, require

KEY, PLACE = "looked", f"{AREA}/seen"
LARGEST, MOST = 5_000_000, 6


def kept(ws, shown):
    """The same files, with a copy of each one that the next check does not replace."""
    require(len(shown) <= MOST, f"Name up to {MOST} files: the ones that show each thing, and no others")
    for one in shown:
        held = read_regular(local(ws.root, one["path"]))
        require(digest(held) == one["sha"], f"{one['path']} changed while it was read: try again")
        require(len(held) <= LARGEST, f"{one['path']} is too large to keep: {LARGEST // 10**6} MB at most")
        require(one["kind"] != "report" or not SECRET.search(held.decode("utf-8", "replace")), f"{one['path']} seems to hold a secret: leave it out of there")
        copy = local(ws.root, f"{PLACE}/{one['sha'][:32]}{Path(one['path']).suffix.lower()[:6]}")
        if not copy.exists():
            atomic(copy, held)
            os.chmod(copy, 0o600)
        os.utime(copy)  # it is needed from now on
        one["kept"] = copy.relative_to(ws.root).as_posix()
    return shown


def forget(db, ws):
    """Remove the copies that are older than the project wants, but those of a work that is not finished."""
    try:
        folder = local(ws.root, PLACE)
    except AtipSpecError:
        return  # it leads somewhere else, and what is there is not of here
    limit = time.time() - ws.config.get("evidence_days", PREFERENCES["evidence_days"]) * 86400
    held = {e.get("kept") for task in tracking.open_tasks(db, limit=500) for its in (task.get("_looked") or {}).values()
            for one in its.values() for e in one.get("evidence") or []}
    for path in folder.iterdir() if folder.is_dir() else ():
        if path.is_file() and not path.is_symlink() and path.stat().st_mtime < limit and path.relative_to(ws.root).as_posix() not in held:
            path.unlink(missing_ok=True)


def seen(one):
    """Whether somebody says that they looked at it. When a person accepted it as it was and nobody says so, nobody did: it is
    kept, and never told as looked at."""
    return bool(one) and (one.get("by") in ("person", "assistant") or bool(one.get("how")))


def _before(ws, ref, spec, files, current):
    """The files that were there to look at: what the work changed and the code that the page names, without pages nor tests."""
    names = {f"file:{ref.split(':')[1]}:{link.split('#')[0]}" for c in spec.get("criteria", {}).values() for link in c["code"]}
    return {p: current[p] for p in sorted({*files, *names}) if p in current and not specs.is_page(ws, p) and not specs.TEST_PATH.search(p.split(":", 2)[2])}


def record(db, ws, task, current, items):
    """Keep what was said of these criteria. ``items``: {specification: {criterion: {by, how, evidence}}}."""
    held = get(db, KEY, {})
    for ref, its in items.items():
        spec = specs.shape(ws, ref)
        terms, files = specs._terms(spec), _before(ws, ref, spec, task.get("changed") or task["files"], current)
        for ac, one in its.items():
            if ac in terms:
                held.setdefault(ref, {})[ac] = {"said": digest(canonical(terms[ac])), "by": one["by"], "how": one.get("how"), "at": timestamp(),
                                                "task": task["id"], "files": files, "evidence": [
                                                    {k: e.get(k) for k in ("path", "kept", "sha", "kind")} for e in one.get("evidence") or []]}
    put(db, KEY, held)


def finished(db, ws, task, current):
    """A work ended: what was said in it holds for the next ones."""
    record(db, ws, task, current, {ref: {ac: {**had, "evidence": had.get("evidence") or ((task.get("_looked") or {}).get(ref, {}).get(ac) or {}).get("evidence")}
                                         for ac, had in its.items() if not had["stale"]} for ref, its in (task.get("_seen") or {}).items()})
    forget(db, ws)


def held(db, ws, current, refs=None):
    """{specification: {criterion: what was said, with "earlier": whether something of it changed since}}, as the page is now."""
    found = {}
    for ref, its in get(db, KEY, {}).items():
        if ref in current and (refs is None or ref in refs):
            terms = specs._terms(specs.shape(ws, ref))
            found[ref] = {ac: {**one, "earlier": any(current.get(p) != sha for p, sha in one["files"].items())}
                          for ac, one in its.items() if ac in terms and one["said"] == digest(canonical(terms[ac]))}
    return found


def told(db, task, criteria):
    """Add to the criteria of a task that no test proves what is known of each one, whichever work left it."""
    known, current = get(db, KEY, {}), None
    for one in criteria:
        ref = next((ref for ref in task.get("_agreed") or {} if ref.split(":", 2)[2] == one["spec"]), None)
        had = known.get(ref, {}).get(one["criterion"]) if one["method"] == "manual" else None
        if had and had["said"] == digest(canonical(specs._said(task["_agreed"][ref]["criteria"][one["criterion"]]))):
            current = current or tracking.footprint(db)
            one["looked"] = {**{k: had[k] for k in ("by", "how", "at", "evidence")}, "earlier": any(current.get(p) != sha for p, sha in had["files"].items())}
    return criteria


def _made_old(one, changed):
    """Whether what was said of a criterion is earlier than this change of one of its files."""
    return bool(one) and one["earlier"] and bool(set(changed) & set(one["files"]))


def outdated(db, ws, current, changed):
    """The criteria whose last look is earlier than this change of one of the files that were looked at, and those that a person
    only accepted and that changed again: nobody ever looked at them."""
    found = [(ac, seen(one)) for its in held(db, ws, current).values() for ac, one in its.items() if _made_old(one, changed)]
    return sorted({ac for ac, looked in found if looked}), sorted({ac for ac, looked in found if not looked})


def again(db, ws, task, how, evidence, *, changed=None):
    """The assistant looked once more, or for the first time, at what no test proves of a work that ended. It is added to what is
    known, and changes nothing of how that work was accepted. ``changed``: the files of a work that ends now, that made old what was
    said of any page. What it says may be of its own criteria only: then nothing is added."""
    current = tracking.footprint(db)
    known, wanted, named = held(db, ws, current), {}, specs.NAMED.search(how)
    for ref in known if changed else task.get("specs") or {}:
        for ac, criterion in specs.shape(ws, ref).get("criteria", {}).items():
            one = known.get(ref, {}).get(ac)
            if criterion["method"] == "manual" and (_made_old(one, changed) if changed else named or not seen(one) or one["earlier"]):
                wanted.setdefault(ref, {})[ac] = {"by": "assistant", "how": how}
    wanted = specs.about(ws, task.get("specs") or {}, how, wanted)
    if changed and not wanted:
        return []
    require(wanted, "Nothing of this work is left for somebody to look at")
    # Only where a person chose that it looks: what the assistant kept by itself is a proposal, and takes nothing that they accepted as it was.
    require((specs.chosen(db) or {}).get("by") == "assistant", "They did not leave it to you. It is theirs to look at, or to leave to you in their terminal: atipspec looks assistant --with \"WHAT\"")
    shown = kept(ws, specs.proof(ws, task, current, evidence))
    require(shown, "Leave in .atipspec/tmp/ a picture, or a report of what you saw, and name it with --evidence")
    record(db, ws, task, current, {ref: {ac: {**one, "evidence": shown} for ac, one in its.items()} for ref, its in wanted.items()})
    names = sorted(ac for its in wanted.values() for ac in its)
    emit(db, "criterion.looked", task_id=task["id"], criteria=names, evidence=[e["sha"] for e in shown], confidence="OBSERVED")
    return names
