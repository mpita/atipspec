"""Plain-text views: what happened, what is missing and the next step. ``--json`` gives the whole record.

The commands of daily work print them by default, to a terminal or a pipe: an agent reads them, so each one
has a size limit. The rest of the ``workspace`` group and the queries for programs print JSON."""

from __future__ import annotations

import re
import shlex
from collections import Counter

from . import chat, naming
from .approvals import WHOLE, fitted, question
from .quality import GIT_KEEPS
from .specs import TO_CHECK, LEFT, settled_by
from .specs import pending as unagreed, waits
from .store import RUNNING, clean_text, view_line
from .tracking import next_step

# Most characters each short view prints, final newline included.
LIMIT = {"tasks": 1500, "status": 1500, "show": 1200, "receipt": 900, "search": 1500, "impact": 1500}
# Tasks a person or the agent has to act on: listed first, however old.
STUCK = ("blocked", "failed", "waiting_approval")

MARK = {
    "completed": "✔",
    "verified": "✔",
    "in_progress": "▶",
    "implemented": "◆",
    "verification_pending": "◆",
    "waiting_input": "…",
    "waiting_approval": "!",
    "blocked": "✖",
    "failed": "✖",
    "interrupted": "‖",
    "cancelled": "–",
}


def _short(value, width):
    text = clean_text(str(value if value is not None else "—"), width)
    return text if len(text) < width else text[: width - 1] + "…"


def _said(text, width):
    """Shortened, but never the command it ends with."""
    head, mark, command = text.rpartition(": atipspec ")
    if len(text) <= width or not mark:
        return _short(text, width)
    return _short(head, max(20, width - len(mark + command))) + mark + command


def _join(label, values, width, what=""):
    """One line with as many values as fit in ``width``, then how many more there are (of ``what``)."""
    values, shown = list(values), []
    for index, value in enumerate(values):
        rest = len(values) - index - 1
        line = label + ", ".join([*shown, clean_text(str(value), width)]) + (f" +{rest} more" if rest else "")
        if len(line) > width:
            break
        shown.append(clean_text(str(value), width))
    if values and not shown:
        shown = [_short(values[0], max(8, width - len(label) - 12))]
    rest = len(values) - len(shown)
    return label + (", ".join(shown) or "—") + (f" +{rest} more {what}".rstrip() if rest else "")


def _rows(rows, room, more):
    """The first rows that fit in ``room`` characters, newlines included. ``more(kept)`` says what is left."""
    if sum(len(row) + 1 for row in rows) <= room:
        return rows
    kept, used = [], 0
    for row in rows:
        if used + len(row) + 1 + len(more(len(kept) + 1)) + 1 > room:
            break
        kept.append(row)
        used += len(row) + 1
    return [*kept, more(len(kept))]


def _room(limit, *parts):
    return limit - sum(len(line) + 1 for part in parts for line in part)


# What proves that the work does what it says, and what is said elsewhere or says that nothing was there to look at.
PROOF = ("criterion", "review", "security review", "test first", "JUnit")
SAID = ("objective", "test strength", "specifications", "feature", "look", "decision")
LOOKED_AT = (("criterion", "ACCEPTED"), ("criterion", "REVIEWED"))  # who looked at each one is said once, in its own line


def _names(checks):
    """Check names, counted: a line with every mandatory one that did not pass (grouped by result, never
    cut), then the optional ones that did not and the ones that passed."""
    counted = Counter((c["status"] == "PASSED", bool(c.get("required")), c["status"], c["name"])
                      for c in checks if c["status"] not in ("ACCEPTED", "REVIEWED"))
    required, optional, passed = {}, [], []
    for (ok, mandatory, status, name), n in counted.items():
        named = name + (f" x{n}" if n > 1 else "")
        if ok:
            passed.append(named)
        elif mandatory:
            required.setdefault(status, []).append(named)
        else:
            optional.append(f"{name} {status}" + (f" x{n}" if n > 1 else ""))
    line = "; ".join(f"{status}: {', '.join(names)}" for status, names in sorted(required.items()))
    return ["Required, not passed  " + line] if line else [], optional, passed


def no_tasks(status, total):
    return f"No task is {status}. {total} task{'s' * (total != 1)} recorded: atipspec tasks"


def _next(steps):
    return [f"{'Or' if n else 'Next':12}{step.removeprefix('or: ').removeprefix('or ')}" for n, step in enumerate(steps)]


def _state(task):
    """Its status, in the words of who reads it: a page that nobody has agreed is nothing implemented."""
    return "to be agreed" if waits(task) and task["status"] in ("implemented", "waiting_input") else task["status"]


def tasks(items, room=LIMIT["tasks"]):
    if not items:
        return "No tasks recorded. A task starts with the first edit a connected client makes, or with begin."
    items = sorted(items, key=lambda task: task["status"] not in STUCK)  # stable: newest first within each
    header = f"{'':2}{'TASK':12} {'STATUS':21} {'RISK':9} {'CLIENT':7} {'TURNS':>5}  TITLE"
    rows = [
        f"{MARK.get(task['status'], '?'):2}{task['id'][:12]:12} {_state(task):21} {task.get('risk') or '—':9} "
        f"{task.get('provider') or '—':7} {task.get('turns', 0):>5}  {_short(naming.of(task), 72)}"
        for task in items
    ]

    def more(kept):
        states = Counter(task["status"] for task in items[kept:])
        counts = ", ".join(f"{n} {state}" for state, n in states.most_common())
        return f"+{len(items) - kept} more ({counts})\nFilter: atipspec tasks --status STATUS; all: --json"

    return "\n".join([header, *_rows(rows, _room(room, [header]), more)])


def _changes(task):
    """What a person asked to change, and what they accepted as it is: nobody checked it."""
    done = [c for c in task.get("checks") or [] if c["status"] == "ACCEPTED"]
    looked = [str(c.get("detail")).split(" ")[0] for c in task.get("checks") or [] if c["status"] == "REVIEWED"]
    kept = dict.fromkeys(c["name"] for c in done if c["name"] != "criterion")
    by_hand = {True: [], False: []}  # that they looked themselves, or that they accept what they were told: never the one for the other
    for c in done:
        if c["name"] == "criterion":
            by_hand[settled_by(c) not in ("accepted", "unchecked")].append(str(c.get("detail")).split(" ")[0])
    without = {"security review": "a review", "behavioral tests": "a test"}
    alone = [f"Accepted by a person without {what}  {name}" for name, what in without.items() if name in kept]
    rest = _join("Accepted by a person  ", [name for name in kept if name not in without], 200)
    note = [f"To change   {_short(task['note'], 300)}"] if task.get("note") else []
    before = [f"Authorized before it was written  {', '.join(c['authorized'])}: how it ends is checked, and they are not asked again" for c in task.get("checks") or [] if c.get("authorized")]
    return note + before + alone + [rest] * (len(kept) > len(alone)) + [
        _join(label, by_hand[own], 200) for own, label in ((True, "Checked by a person  "), (False, "Accepted by a person, no test proves it  ")) if by_hand[own]] + (
        [_join("Checked by the assistant, as the person chose  ", looked, 200)] if looked else [])


def show(task):
    key = task["id"][:12]
    pending = isinstance(task.get("approval"), dict) and task["approval"].get("status") == "pending"
    head = [f"{naming.of(task)}", f"{MARK.get(task['status'], '?')} {task['id']}  {_state(task)}  "
            f"({task.get('mode')}, risk {task.get('risk')}{', stage ' + task['stage'] if task.get('stage') else ''})"]
    if not pending:  # the brief states the objective as its situation
        head.append(f"Objective   {_short(naming.objective(task), 150)}")
        if waits := unagreed(task):
            head.append(_join("Not agreed  ", [ref.split(":", 2)[2] for ref in waits], 200) + ": a person has to agree it")
    checks = task.get("checks") or []
    # What a person checked is said once, in its own line.
    required, optional, passed = _names([c for c in checks if (c["name"], c["status"]) not in LOOKED_AT])
    head += [*_changes(task), *required]
    tail = []
    tail += _next(next_step(task))
    tail.append(f"Full        atipspec task show {key} --json")

    brief, body = [], []
    approval = task.get("approval")
    if isinstance(approval, dict):
        body.append(f"Approval    {approval.get('status')} for {approval.get('action')} ({approval.get('level')})")
        if pending:
            # Whoever decides reads all of it: the size limit is for the rest of the view.
            brief = ["  " + view_line(line, 1900 if RUNNING in line else 700)
                     for line in question(approval).splitlines()]
    of = {True: [], False: [], None: [], "earlier": [], "known": [], "others": [], "unseen": [], "held": []}
    seen = {(str(c.get("spec")).split(":", 2)[-1], str(c.get("detail")).split(" ")[0]) for c in task.get("checks") or []
            if (c["name"], c["status"]) in LOOKED_AT}
    for its in task.get("criteria_tests") or []:
        if (its["spec"], its["criterion"]) in seen:
            continue  # the line of what a person said of it
        had = its.get("looked")
        looked = had and (had.get("by") in ("person", "assistant") or had.get("how"))  # who only accepted it did not look
        of[(its["failed_first"] or its.get("held") and "held") if its["method"] != "manual" else ("earlier" if had["earlier"] else "known") if looked else "unseen" if had else None if its["own"] else "others"].append(its["criterion"])
    body.extend(_join(label, of[which], 200) for which, label in (
        (True, "Test seen failing first      "), ("held", "Test passed before the code  "), (False, "Test not seen failing yet    "), (None, "For a person to check        "),
        ("known", "Looked at in another moment  "), ("earlier", "Looked at before the last change  "),
        ("unseen", "Accepted in another moment, and nobody checked it  ")) if of[which])
    # Those of earlier work that nobody looked at are no work of this task: they are in the advanced view of the monitor and in --json.
    if optional:
        body.append(_join("Not passed (optional)  ", optional, 160))
    if task.get("reason"):
        body.append(f"Reason      {_short(task['reason'], 200)}")
    body.extend(dict.fromkeys(f"  {c['status']:8} {c['name']}: {_said(str(c.get('detail')), 90)}"
                              for c in sorted(checks, key=lambda c: not c.get("required"))
                              if c["status"] != "PASSED" and (c["name"], c["status"]) not in LOOKED_AT))
    for label, field in (("Author unknown  ", "unattributed_changes"), ("Changed     ", "changed"),
                         ("Files       ", "files"), ("Contracts   ", "contracts"),
                         ("Pending deps ", "pending_dependencies")):
        if task.get(field):
            body.append(_join(label, task[field], 150))
    body.extend(f"Request {n:<3} {_short(naming.asked(text), 150)}" for n, text in enumerate(task.get("requests") or [], 1))
    body.append(f"Client      {task.get('provider')}:{_short(task.get('session'), 60)}   turns {task.get('turns', 0)}")
    if task.get("evidence"):
        body.append(f"Evidence    {task['evidence']} ({task.get('assurance') or 'structural'})")
    if passed:
        body.append(_join("Passed      ", passed, 150))
    room = _room(LIMIT["show"], head, tail)
    body = _rows(body, room, lambda kept: f"  +{len(body) - kept} more lines: see Full")
    cut = 1 if pending else len(body)  # the brief follows the approval
    return "\n".join([*head, *body[:cut], *brief, *body[cut:], *tail]).replace(task.get("execution") or key, key)


def _to_look_at(execution):
    """What the checks cannot tell: whether all that was asked for is done. It is said when there is more than one thing to
    look at, so that what was left aside reaches the person and not only the record."""
    lines = [_join("Was left  ", execution["said_pending"], 300) + ". If any of it is not done, do it or tell the person"] if execution.get("said_pending") else []
    asked = [text for text in execution.get("requests") or [] if len(text.split()) > 3]
    longest = max((sum(bool(line.strip()) for line in text.split("\n")) for text in asked), default=0)
    if len(asked) > 1 or longest > 2:
        what = f"{len(asked)} requests" if len(asked) > 1 else "1 request"
        lines.append(f"Asked for   {what}{f', one of {longest} lines' if longest > 2 else ''}: read it again (atipspec task show {str(execution.get('task_id'))[:12]}"
                     ") and tell the person what is not done")
    return lines


def _proposed(its):
    """What the work proposed to decide, once it ended without waiting for it: how it is asked, or that it was already and nobody insists."""
    if not its:
        return []
    pages = ", ".join(its["pages"])
    if its["missing"]:
        return [f"Proposed    {_short(its['missing'], 400)}"]
    if its["shown"]:
        return [f"Proposed    {pages} waits as it is: they read it, and did not say whether it is decided. Ask nothing about it, unless they said yes to it with something "
                f"else. Then show it again {its['ask_with']}"]
    if not its["ask_with"].startswith("in the chat"):
        return [f"Proposed    {pages}: nobody said yet whether it is decided. Tell them what it is in a sentence and run alone, in this same response: {its['ask_with']}"]
    return [f"Proposed    {pages}: nobody said yet whether it is decided. Show it after what you did, word for word and as a list, {its['ask_with'].removeprefix('in the chat, ')}",
            *(f"  - {chat.visible(clean_text(line, 10**4))}" for line in its["must"])]


def receipt(record):
    """What ``finish`` answers: result, failures, what was and was not checked, and the next step."""
    execution = record.get("execution") or {}
    key = str(execution.get("task_id") or execution.get("id"))[:12]
    if record["result"] == "discarded":
        return f"discarded  task {key}: nothing is left of it, so there is nothing to check\nNext        what they ask now is work of its own"
    if record["result"] == "looked":
        return f"looked  task {key}: {', '.join(record['criteria'])} are kept as checked by the assistant, with what shows it. How that work was accepted stays as it was"
    checks = record.get("quality") or []
    stage = (record.get("task_state") or {}).get("stage")
    # What waits for a person to look did not fail, and it is the last thing to do.
    failures = sorted(record.get("failures") or [], key=lambda f: TO_CHECK in f)
    looks = bool(failures) and all(TO_CHECK in f for f in failures)
    head = [f"{'waiting' if looks else record['result']}  task {key}  risk {execution.get('risk')}{'  stage ' + stage if stage else ''}"]
    required, *_ = _names(checks)
    optional = _names([c for c in checks if c["name"] not in SAID or "Not compared" in str(c.get("detail"))])[1]
    passed = _names(sorted((c for c in checks if c["name"] in PROOF), key=lambda c: PROOF.index(c["name"])))[2]
    detail = [f"Detail      atipspec task show {key} --json"]
    state = {
        **execution, "id": key, "execution": execution.get("id"), "checks": checks,
        "approval": {"status": "pending"} if record.get("decision") else None,
        "status": "completed" if record["result"] == "passed" else "failed",
        **(record.get("task_state") or {}),
    }
    head += _changes(state)
    # A command that lost a report would fail again: it is printed whole or not at all.
    steps = next_step(state, longest=_room(LIMIT["receipt"], head, required, detail) - 110)
    lacks = [str(c["detail"]) for c in checks if c["name"] == "feature"]
    asked = next((n for n, step in enumerate(steps) if "ending with" in step), None) if state.get("must") else None
    shows = [("Show them   " if not asked else "To ask it   show them ") + "word for word, as a list, with what you did:", *(
        f"  - {chat.visible(clean_text(line, 10**4))}" for line in state["must"])] if asked is not None else []
    then = _next(steps) or [f"Next        nothing {'else is required' if lacks else 'left to verify'}"]
    tail = [*then, *detail]  # what they have to read takes no room from what failed
    body = []
    if failures:
        yours = looks and all(LEFT in f for f in failures)  # who reads this is who has to look at it
        title = f"{'For you to look at' if yours else 'Waits for a person' if looks else 'Failures'} ({len(failures)})"
        room = _room(LIMIT["receipt"], head, required, [title], tail)
        width = max(60, min(160, room - 40))
        body = [title, *_rows([f"  - {_said(f, width)}" for f in failures], room,
                              lambda kept: f"  +{len(failures) - kept} more failures: see Detail")]
    body += required if len(body) != len(failures) + 1 or not failures else []  # each failure is there: it says it
    # Optional checks, passed ones and limits only take what is left.
    specs = [f"Specs       {_short(c['detail'], 260)}" for c in checks if c["name"] == "specifications"]
    told = _to_look_at(execution) if record["result"] == "passed" else []
    others = execution.get("unattributed_changes")
    extra = [*told, *(f"{_short(said, 200)}. If this is a new feature, tell the person" for said in lacks)]
    extra += [_join("Author unknown  ", others, 180)] if others else []  # nobody is asked about them: they are named
    if earlier := record.get("looked_before"):
        mine = ((record.get("task_state") or {}).get("looks") or {}).get("by") == "assistant"
        extra.append(_join("Looked at before this change  ", earlier, 180) + (
            f". If you look again, keep it: atipspec finish {key} --checked \"what you saw\" --evidence .atipspec/tmp/PICTURE" if mine else ". Tell them"))
    if held := [str(c["detail"]).split(" ")[0] for c in checks if c.get("held")]:
        extra.append(_join("Already so  ", held, 180) + ": its test passed before the code changed, and was seen failing by itself. Tell them")
    if record["result"] == "passed" and any(c.get("authorized") for c in checks):
        extra.append("Tell them   it is closed, with what you did and what was checked. Nothing waits for them: they authorized that code before")
    from .specs import ALONE, UNLOOKED

    extra += [f"Without     {said}. Tell them" for said in (UNLOOKED, ALONE) if record["result"] == "passed" and any(
        c["name"] in ("look", "review", "security review") and str(c.get("detail")).startswith(said) for c in checks)]
    if unseen := record.get("never_looked"):
        extra.append(_join("Changed again, and nobody ever checked it  ", unseen, 180) + ": a person accepted it as it was. Tell them")
    extra += [*specs, *(f"Alters      {_short(c['alters'], 260)}" for c in checks if c.get("alters")), *(execution.get("consumers") or [])]
    extra += [_short(f"Deleted     {c['detail'].removeprefix(GIT_KEEPS).replace('file:root:', '')}. Tell them: Git keeps it", 260) for c in checks
              if c["name"] == "deletion" and str(c["detail"]).startswith(GIT_KEEPS)]
    left = [str(c["detail"]).split(" ")[0] for c in checks if c["name"] == "criterion" and c["status"] == "SKIPPED"]
    extra += [_join("Left unchecked, and nobody was asked  ", left, 180)] if left else []
    extra += [_join("Not verified  ", optional, 180)] if optional else []
    extra += [_join("Checked  ", passed, 130)] if passed else []
    extra += [_join("Limits  ", record["limits"], 90)] if record.get("limits") else []
    for line in extra:
        if _room(LIMIT["receipt"], head, body, [line], tail) >= 0:
            body.append(line)
    named = [n for n, line in enumerate(body) if line in specs]
    if named and len(named) < len(specs):  # in the room of the last one
        more = f" (+{len(specs) - len(named)} more)"
        body[named[-1]] = _short(body[named[-1]], len(body[named[-1]]) - len(more)) + more
    return "\n".join([*head, *body, *then, *shows, *_proposed(record.get("proposed")), *detail]).replace(execution.get("id") or key, key)


def verified(record):
    """What ``verify`` answers without a work of its own: for the log of a pipeline. The states, one by one, are in --json."""
    from .criteria import text

    if found := record.get("criteria"):
        return text(found, record["result"], record["failures"], record["limits"])
    lines = [f"{record['result']}  {len(record['imported_junit'])} reports; there are no specifications here to prove"]
    return "\n".join([*lines, *(f"  - {_short(said, 300)}" for said in [*record["failures"], *record["limits"]])])


def _notes(view):
    """What the index found wrong, and what it could not see."""
    lines = []
    for mark, field, room in (("!", "issues", 420), ("·", "limits", 240)):
        rows = [f"  {mark} {_short(value, 110)}" for value in view.get(field) or []]
        lines += _rows(rows, room, lambda kept: f"  +{len(rows) - kept} more {field}: atipspec workspace status --json")
    return lines


def status(view):
    repos = view.get("repositories") or {}
    named = sorted(repos.items(), key=lambda item: item[1].get("status") == "present")
    open_tasks = [t for t in view.get("tasks", []) if t["status"] not in ("completed", "cancelled")]
    attention = sum(t["status"] in STUCK for t in open_tasks)
    lines = [
        f"Workspace {_short(view.get('workspace'), 40)}   files {view.get('files')}   "
        f"relations {view.get('relations')}   FTS5 {'yes' if view.get('fts5') else 'no'}",
        _join(f"Repositories  {len(repos)}: ", [f"{k} ({v.get('status')})" for k, v in named], 200),
        f"Tasks         {len(open_tasks)} open, {attention} need attention",
    ]
    if view.get("specifications"):
        lines.append(_join("Specs         no code or test answers for: ", view["specifications"], 200))
    if view.get("lost"):
        lines.append(_join("Specs         ", view["lost"], 300))
    lines += _notes(view)
    if open_tasks:
        lines.append(tasks(open_tasks, _room(LIMIT["status"], lines)))
    return "\n".join(lines)


def _located(item):
    line = item.get("line")
    span = f"-{item['end']}" if item.get("end") else ""
    also = f" (also at {', '.join(map(str, item['also']))})" if item.get("also") else ""
    return f"{item['path']}:{line}{span}{also}" if line else item["path"] or ""


def _users(users):
    """One row per file and caller, tests last."""
    rows = {}
    for user in sorted(users, key=lambda u: "test" in (u["path"] or "")):
        place = f"{user['path']}:{user['line']}" if user["line"] else str(user["path"] or "")
        who = user["symbol"] or ("imports it" if user["how"] == "imports" else "")
        rows[f"    {place}  {who}".rstrip() + ("  (by name)" if user["by"] == "name" else "")] = None
    return list(rows)


def _surer(users, could):
    """Without those found only by name that are told apart, with what they import."""
    told = {one["path"] for one in could}
    return [user for user in users if user["by"] == "link" or user["path"] not in told]


def _could(places, margin):
    """Who could use something, and nobody can know by reading."""
    rows = [f"{margin}{one['path']}:{one['line']}  ({one['imports'] if one['imports'] != '*' else 'a name that is known only while it runs'})" for one in places]
    return [margin[2:] + "Could use it, by what they import:", *_rows(rows, 400, lambda kept: f"{margin}+{len(rows) - kept} more")] if rows else []


def found(hits, query, notes):
    """What ``search`` answers: each definition of the name with its users, then the other matches."""
    command = f"atipspec search {shlex.quote(query)}"
    notes = [f"  · {_short(note, 160)}" for note in notes]
    if not hits:
        return "\n".join([f'No match for "{_short(query, 80)}" in the index.', *notes])
    defined = [h for h in hits if "used_by" in h]
    lines = [] if defined or " " in query.strip() else [f'No definition named "{_short(query, 80)}". Other matches:']
    room = 900 // max(1, len(defined))
    many = len(defined) > 4
    if many:
        lines.append(f"{len(defined)} definitions; for the users of one: atipspec search Class.name, or "
                     "atipspec impact PATH")
    for hit in defined:
        lines.append(f"{hit['title']}  {hit['kind']}  {_located(hit)}")
        users = _users(_surer(hit["used_by"], hit["could_use"]))
        if many:
            lines[-1] += f"  ({len(users)} uses)"
            continue
        could = _could(hit["could_use"], "    ")
        if not users:
            lines += ["  used by: " + ("not known" if could else hit["not_looked_for"] or "no mention in the indexed files"), *could]
            continue
        lines.append("  used by:")
        lines += [*_rows(users, room, lambda kept: f"    +{len(users) - kept} more: {command} --json"), *could]
    others = [h for h in hits if "used_by" not in h]
    # The other matches are a hint: a few of them, the rest counted.
    shown = others[: 5 if defined else 10]
    everything = f"{command} --limit 100 --json"
    if others:
        lines += ["Also matching:"] if defined else []
        for hit in shown:
            excerpt = "" if hit["id"].startswith("file:") else " ".join(hit["excerpt"].split())
            where = _located(hit) if hit["id"].startswith("file:") else hit["id"] + "  (a draft: nobody accepted it)" * (hit["state"] == "proposed")
            # `Sessions not tokens: they expire` reads as the name of a secret and its value, and only one word, or one with a digit, may be that.
            joined = f"{hit['title']}{'. ' if ' ' in excerpt and not re.search(r'[0-9]', excerpt.split()[0]) else ': '}{excerpt}"
            lines.append(f"  {hit['kind']}  {where}  " + (_short(joined, 110) if excerpt else hit["title"] if hit["title"] not in where else ""))
    if more := len(others) - len(shown):
        lines.append(f"  +{more} more matches{' at least' if len(hits) == 100 else ''}: {everything}")
    tail = notes
    lines = _rows([line.rstrip() for line in lines], _room(LIMIT["search"], tail),
                  lambda kept: f"+{len(lines) - kept} more lines: {everything}")
    return "\n".join([*lines, *tail])


def impacted(data, start, notes):
    """What ``impact`` answers: what the file defines, the files that use it and its tests."""
    target = data["start"]
    name = shlex.quote(start)
    present, folder = any(node["id"] == target for node in data["nodes"]), "inside" in data
    path = data.get("path") or target
    absent = (f"no symbol {data['missing_symbol']} in this file" if "missing_symbol" in data else
              "not in the index (deleted, renamed, ignored, retired or unknown)")
    head = [path + (f"  ({data['inside']} files)" if folder else "") if present else f"{path}: {absent}"]
    if any(n["state"] == "proposed" and (n["id"] == target or n["id"] != target.partition("#")[0]) for n in data["nodes"]):  # that its page has a draft says nothing of it
        head.append("Includes draft content (proposed, not accepted).")
    if data["symbols"]:
        head.append(_join(f"Defines ({len(data['symbols'])}): ",
                          [f"{s['title']}:{s['line']}" for s in data["symbols"]], 300))
    tests = {t["path"] for t in data["tests"]}
    grouped, users = {}, _surer(data["users"], data["could_use"])
    for user in users:
        if user["path"] not in tests:
            grouped.setdefault(user["path"] or user["symbol"], []).append(user)
    rows = []
    guessed = 0
    # Linked files first, then importers, as ``users`` comes; what is only a name goes last.
    for where, links in sorted(grouped.items(), key=lambda item: all(u["by"] == "name" for u in item[1])):
        line = min((u["line"] for u in links if u["line"]), default=None)
        names = list(dict.fromkeys(filter(None, ((u.get("of") or "").removeprefix(path) if folder else u["uses"] or u["symbol"] for u in links)))) or [links[0]["how"]]
        by = "  (by name)" if all(u["by"] == "name" for u in links) else ""
        guessed += bool(by)
        rows.append(_join(f"  {where}{f':{line}' if line else ''}  ", names, 120) + by)
    checks = [f"  {t['path']}" + ("  (by name)" if t["by"] == "name" else "") for t in data["tests"]] + [f"  {path}  (through other files)" for path in data.get("tests_through", ())]
    if any("." in s["title"] for s in data["symbols"]):
        notes = [*notes, "Methods: only what the graph links is listed. atipspec search Class.name gives the rest."]
    if folder and users and data["not_looked_for"]:
        notes = [*notes, "There can be more users: " + data["not_looked_for"].removeprefix("not known, as ")]
    tail = [f"  · {_short(note, 160)}" for note in notes]
    full = f"atipspec impact {name} --json"
    criteria = [_join(("Draft criteria" if its.get("state") == "proposed" else "Criteria") + f" in {its['path']}: ", its["criteria"], 200) for its in data.get("criteria") or [] if its["criteria"]]
    decisions = [f"Decided in {its['path']}: {_short(its['title'], 90)}" + ("" if its["agreed"] else "  (no yes of a person is on record)") for its in data.get("decisions", ())]
    for what, said, unread in (("specifications", criteria, data.get("criteria_more", 0)), ("decisions", decisions, data.get("decisions_more", 0))):
        shown = [line for line in _rows(said, 400, lambda kept: "") if line] if folder else said  # of a whole folder there can be thousands
        left = len(said) + unread - len(shown)
        head += shown + [f"+{left} more {what}" + (f": {full}" if not unread else "")] * bool(left)
    if why := data.get("authorized_before"):
        head.append(f"Sensitive: a person authorizes it before it changes ({', '.join(w.removeprefix('file:root:') for w in why)}). Do not ask for it yourself, nor look for how: write the draft, and AtipSpec gives you what to show, so that one yes takes both. Without a draft, edit it with your editor: AtipSpec stops you and says what to ask"
                    if why != ["authorization"] else "It says who may do what: if you change that, a person authorizes it before. Write it with your editor")
    if seen := data.get("looked_at"):
        head.append(_join("Looked at by hand: ", seen, 120) + ". After you change it, look again")
    if unseen := data.get("never_looked"):
        head.append(_join("Accepted by a person, and nobody checked it: ", unseen, 120))
    could = _could(data["could_use"], "  ")
    who = "Used from outside by" if folder else "Used by"
    lines = [*head, f"{who} ({len(rows)} files{'' if folder else f', {guessed} only by name'}):" if rows else f"{who}: only tests" if users else
             f"{who}: {data['not_looked_for'] or ('not known' if could else 'no mention in the indexed files')}"]
    title = f"Tests ({len(checks)}):" if checks else "Tests: none linked to it"
    room = _room(LIMIT["impact"], lines, could, tail, [title])
    shared = room - min(room // 3, sum(len(row) + 1 for row in checks))
    used = _rows(rows, shared, lambda kept: f"  +{len(rows) - kept} more: {full}")
    lines += [*used, *could, title]
    lines += _rows(checks, _room(LIMIT["impact"], lines, tail), lambda kept: f"  +{len(checks) - kept} more: {full}") if checks else []
    return "\n".join([*lines, *tail])


def agents(items):
    if not items:
        return "No client sessions observed. Connect a client with atipspec connect claude|codex."
    return _listed([f"{a['provider']:7} {a['session'][:24]:24} {a['status']:12} turns {a.get('turns') or 0:>3}  "
                    f"task {(a.get('task_id') or '—')[:12]}  last {a.get('updated')}" for a in items])


def _listed(rows):
    return "\n".join(_rows(rows, LIMIT["tasks"], lambda kept: f"+{len(rows) - kept} more: --json"))


def doctor(data):
    checks = data.get("checks") or []
    good = [check["name"] for check in checks if check["state"] == "OK"]
    head = [f"AtipSpec {data['version']}  Python {data['python']}  SQLite {data['sqlite']}",
            "Overall       " + ("OK" if data.get("ok") else "ATTENTION")]
    rows = [f"  {check['state']:14} {check['name']}: {_said(str(check.get('detail')), 200)}"
            for check in sorted(checks, key=lambda check: check["state"] != "ERROR") if check["state"] != "OK"]
    tail = [_join("OK            ", good, 300)]
    return "\n".join([*head, *_rows(rows, _room(LIMIT["status"], head, tail), lambda kept: f"  +{len(rows) - kept} more: --json"), *tail])


def checkpoint(record):
    """What stopping leaves for whoever goes on."""
    task = record["task"]
    left = task["pending"] if task.get("pending_declared") else [
        f'nobody said it: atipspec checkpoint {task["id"][:12]} --pending "what is left"']
    held = task.get("rejected") or f"a person has to decide: {task['reason']}" * (task["status"] == "waiting_approval")
    return "\n".join([
        f"Paused      task {task['id'][:12]}: {naming.of(task)}",
        *([f"Stopped     {_short(held, 300)}"] if held else []),
        _join("Done        ", task["changed"] or ["nothing changed yet"], 300),
        *([_join("Unknown     ", task["unattributed_changes"], 200)] if task.get("unattributed_changes") else []),
        _join("Left        ", left, 400),
        _join("Not passed  ", dict.fromkeys(task.get("verifications_pending") or ["nothing"]), 200),
        *_next(next_step({**task, "status": "interrupted", "reason": "checkpointed"})),
    ])


def begun(packet):
    """A proposed change and, once it has begun, its task."""
    risk, flow, key = packet["risk"], packet["workflow"], packet.get("task_id")
    factors = f" ({', '.join(risk['factors'])})" * bool(risk["factors"])
    read = [f"Read        atipspec context {source['id']}" for source in packet["context"]["sources"]]
    lines = [f"{flow['status']}{'  task ' + key[:12] if key else ''}  risk {risk['level']}{factors}  mode {flow.get('mode')}",
             *([f"Reason      {_short(flow['reason'], 300)}"] if flow.get("reason") else []),
             _join("Steps       ", flow["steps"], 200),
             *_rows(read, 200, lambda kept: f"            +{len(read) - kept} more: --json")]
    if key:
        lines += _next([f"make the change, then: atipspec finish {packet['execution']}" if flow["status"] == "ready" else
                        f"atipspec task show {key[:12]}"])
    return "\n".join(lines)


def indexed(record):
    """The repositories and what the index has of them, after it changes or one of them does."""
    index = record.get("index") or record
    repos = sorted(index["coverage"].items(), key=lambda item: item[1]["status"] == "present")
    return "\n".join([
        f"Indexed       {index['files']} files: " + ", ".join(f"{len(index[k])} {k}" for k in ("added", "modified", "removed")),
        _join(f"Repositories  {len(repos)}: ", [f"{name} ({info['status']})" for name, info in repos], 300), *_notes(index)])


def connection(report):
    """What changed in the files of a client, what stops it and what is left to do."""
    done = {"connect": "Connected", "disconnect": "Disconnected", "check": "Connected" if report["configured"] else "Not connected",
            "dry-run": "Would change"}[report["mode"]] if not report["conflicts"] else "Nothing done"
    lines = [f"{done:13} {report['client']} {report['version'] or '(version unknown)'}   hooks {report['states']['hooks']}   MCP {report['states']['mcp']}",
             *([] if report["conflicts"] else [_join("Files         ", report["changes"] or ["nothing to change"], 300)])]
    said = {**dict.fromkeys(report["links"], "a link, not changed"), **dict.fromkeys(report["kept"], "edited: kept, review it"), **report["reasons"]}
    lines += [f"  ! {file}: {_short(why, 200)}" for file, why in said.items()]
    return "\n".join([*lines, *(f"  · {_short(limit, 200)}" for limit in report["limitations"] if report["mode"] != "disconnect" or "still denies" in limit)])


def approved(record):
    if record.get("message"):
        return record["message"]
    what = f"{RUNNING.lstrip()}{fitted(record['command'], WHOLE, record['task'])}" if record.get("command") else (
        _join("on ", record["files"], 200) if record["files"] else "")
    return (f"Approved    task {record['task'][:12]}: {_short(record.get('title') or record['goal'], 100)}\n"
            f"            {record['action']} {what}\n" + (f"            {record['authorized']}\n" if record.get("authorized") else "") + f"By          {record['approver']}")


def approvals(items):
    if not items:
        return "No approvals recorded."
    return _listed([f"{a.get('decision') or a['status']:18} task {a['task_id'][:12]} {a['action']:9} {_short(a.get('about') or '', 90)}  "
                    f"by {a['approver']}  {_short(a.get('note') or '', 300)}".rstrip() for a in items])


# What the index calls the page of a guided delivery or a specification: people know it by its file.
PAGE = re.compile(r"\blegacy:([\w.-]+):([\w.-]+):([\w.-]+)")


def _page(found):
    repo, folder, name = found.groups()
    return f"{'' if repo == 'root' else repo + ':'}.atipspec/{'' if folder == '.atipspec' else folder + '/'}{name}.md"


def _safe(view):
    """Strip control characters (terminal escapes) and secrets from every line a view prints."""

    def render(*data):
        return "\n".join(PAGE.sub(_page, view_line(line, 8000)) for line in view(*data).split("\n"))

    return render


CODE_VIEWS = {name: _safe(view) for name, view in {"search": found, "impact": impacted}.items()}
VIEWS = {
    name: _safe(view)
    for name, view in {
        "tasks": tasks, "show": show, "receipt": receipt, "status": status, "agents": agents, "doctor": doctor,
        "approvals": approvals, "approved": approved, "checkpoint": checkpoint, "begun": begun,
        "indexed": indexed, "connection": connection, "verified": verified, "message": lambda record: record["message"],
    }.items()
}
