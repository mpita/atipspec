"""Read-only loopback dashboard with same-origin assets and resumable event streams.

Every route is a GET that shows what is already recorded, as it was recorded: none refreshes the index, decides
anything, edits configuration or runs commands. What cannot be read says so in its own place. Host and Origin are
checked against the loopback address actually bound, so a DNS-rebinding page cannot
read the workspace.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import re
import secrets
import time
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ..accept import contract_level
from ..errors import AtipSpecError
from ..legacy import CONFIG
from ..project import resource_root
from . import approvals, looked, naming, specs, tracking, words
from .graph import around, mark_drafts, search, within
from .monitor import read_view
from .records import unseal
from .store import UNREADABLE, CorruptIndex, CorruptState, clean_text, connect, events, get, listed, records, safe_metrics, transaction
from .workspace import Workspace, require

ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
ROUTES = ("/events", "/search", "/graph", "/evidence", "/task", "/workspace", "/diagnostics")


def _cursor(value):
    if value is None:
        return None
    require(value.isdecimal() and len(value) <= 19 and int(value) < 2**63, "Invalid event cursor")
    return int(value)


def _param(params, name, default=""):
    value = params.get(name, [default])[0]
    require(isinstance(value, str) and len(value) <= 400, f"Invalid {name}")
    return value


def _search(db, params):
    text = _param(params, "q").strip()
    repo = _param(params, "repo")
    domain = _param(params, "domain")
    kind = _param(params, "kind")
    # Domains use explicitly connected knowledge and implementation nodes within two hops.
    by_domain = None
    if domain:
        by_domain = set(within(db, domain, depth=2)[0])
    if text:
        candidates = search(db, text, limit=100, kind=kind, scope=repo and "repo:" + repo, among=by_domain)
    elif by_domain:
        candidates = records(
            db,
            """SELECT id,title,kind,scope,state,owner FROM nodes WHERE id IN (SELECT value FROM json_each(?))
            AND state IN ('current','observed') ORDER BY kind,title""",
            json.dumps(sorted(by_domain)),
        )
    else:
        candidates = records(
            db,
            """SELECT id,title,kind,scope,state,owner FROM nodes WHERE (?='' OR scope=?)
            AND (?='' OR kind=?) AND state IN ('current','observed') AND kind NOT IN ('directory','file')
            ORDER BY state,kind,title LIMIT 60""",
            repo, "repo:" + repo, kind, kind,
        )
    return [
        item
        for item in candidates
        if (not repo or item["scope"] == "repo:" + repo)
        and (not kind or item["kind"] == kind)
        and (by_domain is None or item["id"] in by_domain)
    ][:40]


def _repo(ws, name):  # its folder: "root" says nothing to a person
    return (ws.root / ws.repos.get(name, {}).get("path", name)).resolve().name


UNCHECKED, BEFORE = "Finished, with something left unchecked", "Finished. It was looked at before the last change"
UNSEEN = "Finished. Accepted without checking"


def _ended(task, earlier=(), since=()):
    """What a work that ended still lacks: it is not all verified because nobody works on it. ``since``: what somebody looked at
    after it ended, and is as it was then."""
    if task.get("status") != "completed":
        return []
    checks = [((c.get("spec"), str(c.get("detail")).split(" ")[0]), c) for c in task.get("checks") or [] if c["name"] == "criterion"]
    if any(c["status"] not in ("PASSED", "REVIEWED", "ACCEPTED") and ac not in since for ac, c in checks):
        return [{"text": UNCHECKED, "command": None}]
    by = {ac: specs.settled_by(c) for ac, c in checks if c["status"] in ("REVIEWED", "ACCEPTED")}
    if any(who == "unchecked" and ac not in since for ac, who in by.items()):  # nobody looked: it is never told as looked at
        return [{"text": UNSEEN, "command": None}]
    return [{"text": BEFORE, "command": None}] if by.keys() & set(earlier) else []


def _looked(db, ws, refs=None):
    """The criteria that somebody looked at, by what was said of each one last: (those that changed since, those that did not).
    Each one is of its page: another page has others with the same number."""
    known = [((ref, ac), one["earlier"]) for ref, its in looked.held(db, ws, tracking.footprint(db), refs).items() for ac, one in its.items() if looked.seen(one)]
    return {one for one, earlier in known if earlier}, {one for one, earlier in known if not earlier}


def _only_acts(task):
    """Whether what was asked is an action that waits for a permission, and no work: it changed nothing and specifies nothing."""
    question = task.get("approval") or {}
    return bool(question.get("status") == "pending" and question.get("command")) and not (task.get("changed") or task.get("files") or task.get("specs"))


def _next(task):
    """The next step of a task for who looks at the page (a sentence and, apart, the command that is theirs to run) and
    whether nothing goes on without them. A task that cannot be read says so and takes nothing else away."""
    try:
        found = [tracking.Step("", UNREADABLE)] if task.get("unreadable") else tracking.next_step(task)
        found = [s for s in found if isinstance(s, tracking.Step)]
        return [{"text": s.say, "command": s.run} for s in found], any(s.waits for s in found)
    except Exception:  # noqa: BLE001 - whatever is wrong in its record
        return [{"text": UNREADABLE, "command": None}], False


def _where(task):
    question = task.get("approval") or {}
    if question.get("status") != "pending":
        return "chat" if task.get("chat") else "terminal" if _next(task)[0][0].get("command") else "chat"
    return "chat" if question.get("via") == "chat" else "client" if question.get("via") == "client-prompt" or question.get("chat") else "terminal"


def _asks(task, lang):
    question = task.get("approval") or {}
    if question.get("status") != "pending" or question.get("via") == "chat":
        return None
    first = words.question(approvals.question(question).split("\n")[0], lang)
    return clean_text(first.replace(" " + words.say(approvals.CORRECT, lang), ""), 300)


def _decided(db, ws, decision):
    """How a person decides on a proposal: what the CLI says when it creates one."""
    _, repo, path = decision["owner"].split(":", 2)
    affects = [row[0].partition(":specs:")[2] for row in db.execute(
        "SELECT target FROM edges WHERE source=? AND type='affects'", (decision["id"],))]
    place = Path(ws.repos.get(repo, {}).get("path", repo))
    if path.endswith(".md") and contract_level({"affects": affects}) and (ws.root / place / CONFIG).is_file():
        return "It is accepted with the contract: present `atipspec proposal contract`; never edit its status by hand"
    values = "status to accepted or rejected" if path.endswith(".md") else "state to current or discarded"
    return f"To decide, set {values} in {(place / path).as_posix()}"


def _board(db, ws, view):
    """The next step of each task, its stage, what waits for a person and what a live session works on."""
    staged = [t for t in view["tasks"] if t["stage"]]  # a cancelled one has none
    earlier, since = _looked(db, ws)
    steps = {t["id"]: (_ended(t, earlier, since), False) if t["status"] in tracking.TERMINAL else _next(t) for t in staged}
    waiting, by_id_ = [key for key, (_, waits) in steps.items() if waits], {t["id"]: t for t in staged}
    # A session works while its turn is open, or once it changes something again after it ended one.
    by_id, live = {t["id"]: t for t in staged}, {}
    for agent in db.execute("""SELECT task_id,updated,(julianday(updated)-2440587.5)*86400 AS at,EXISTS(SELECT 1 FROM turns WHERE
            status='open' AND provider=agents.provider AND session=agents.session) AS answering FROM agents WHERE status='active'
            AND (julianday('now')-julianday(updated))*86400<? ORDER BY updated""", (view["idle_seconds"],)):
        task = by_id.get(agent["task_id"])
        if task and (agent["answering"] or task["status"] == "in_progress" and agent["updated"] >= task["updated"]):
            live[task["id"]] = agent["at"]  # the newest last
    running = [t["id"] for t in staged if t["id"] in live and t["id"] not in waiting
               and t["status"] not in tracking.TERMINAL and not tracking.paused(t)]
    found = {stage: [t["id"] for t in staged if t["stage"] == stage and not _only_acts(t)] for stage in specs.STAGES}
    conflicts = [i for i in view["issues"] if re.search(r": (conflicting |observed behavior differs|supersedes )", i)]
    return {
        "next": {key: found for key, (found, _) in steps.items()},
        "where": {t["id"]: ", ".join(_repo(ws, r) for r in t.get("repositories") or []) if len(ws.repos) > 1 else ""
                  for t in staged},
        # What a person decides without being a task (two pieces of knowledge that disagree), and what else blocks finish.
        "notes": [{"status": "blocked", "kind": "Knowledge conflict: it blocks finish", "text": clean_text(i, 300)} for i in conflicts]
                 + [{"status": "pending", "kind": "Decision to accept or discard",
                     "text": f"{clean_text(p['id'], 80)}: {clean_text(p['title'], 160)}. " + _decided(db, ws, p)} for p in view["pending_decisions"]],
        "blocks": [clean_text(i, 300) for i in view["issues"] if i not in conflicts],
        "columns": [{"stage": k, "count": len(v), "tasks": v[:5] if k == "done" else v} for k, v in found.items()],
        "waiting": waiting,
        # Where a person answers what waits for them. In a terminal it takes a command, and nowhere else.
        "answer": {key: _where(by_id_[key]) for key in waiting},
        # What they decide, in the words of its question. In the chat they have just read it: there the next step says it.
        "asks": {key: _asks(by_id_[key], get(db, "language", "en")) for key in waiting},
        "running": running,
        # When the first of those sessions stops counting as alive: no event says so.
        "expires": min((live[key] + view["idle_seconds"] for key in running), default=None),
    }


def _criteria(ws, task, kept=None, db=None):
    """The criteria of the specifications of a task, the tests that prove each one and what the last check said. ``kept``: the
    task as it is recorded, that says what was in each page before: ``own`` are the criteria that this work added or changed."""
    kept = kept or {}
    seen, held = kept.get("_seen") or {}, looked.held(db, ws, tracking.footprint(db), set(task.get("specs") or {})) if db else {}
    found, checks = [], task.get("checks") or []
    # The CLI adds no row for a test not seen failing: "test first" says which.
    unseen = [pair for c in checks for pair in c.get("unseen") or []]
    for ref in [ref for ref in task.get("specs") or {} if not specs.is_decision(ref)]:  # what is decided asks for nothing that is proved
        _, repo, path = ref.split(":", 2)
        name = (f"{_repo(ws, repo)}/" if len(ws.repos) > 1 else "") + Path(path).stem
        shape = specs.shape(ws, ref)
        criteria, other = shape.get("criteria", {}), specs._mark(shape) != (task.get("written") or task["specs"]).get(ref)
        if not criteria:
            found.append({"spec": name, "id": "", "text": "No criteria to show: it was deleted or retired, or it cannot be read",
                          "method": "", "proof": [], "result": "UNKNOWN", "note": "", "own": True})
        before = specs._terms(((kept.get("_specs") or {}).get(ref) or {}).get("spec") or {})
        now = specs._terms(shape)
        for key, criterion in criteria.items():
            named = re.compile(re.escape(key) + r"(?![\w-])")
            check = {"detail": "The specification changed since this check"} if other and checks else next((c for c in checks if c["name"] == "criterion" and c.get("spec") == ref and named.match(c.get("detail") or "")),
                         {"status": "UNKNOWN", "detail": f"{key} passes, but was not seen failing first"} if [ref, key] in unseen else {})
            if "status" not in check and not (had := seen.get(ref, {}).get(key, {"stale": True})).get("stale"):
                check = {"status": "REVIEWED" if had.get("by") == "assistant" else "ACCEPTED", "by": specs.said_by(had), "detail": specs._of(key, had, criterion["text"], had.get("how"))}  # the next check records it
            said, last = str(check.get("detail") or ""), held.get(ref, {}).get(key)
            later = bool(last) and looked.seen(last) and not last["earlier"]  # somebody looked at it after that, and it is as it was then
            found.append({"spec": name, "id": key, "text": clean_text(criterion["text"], 300), "method": criterion["method"],
                          "proof": [clean_text(t, 200) for t in criterion["tests"]], "result": check.get("status"),
                          "note": "" if check.get("status") == "PASSED" else clean_text(said.partition(" ")[2] if check.get("status") in ("ACCEPTED", "REVIEWED") else said, 300),
                          "how": clean_text((seen.get(ref, {}).get(key) or {}).get("how") or "", 300) if check.get("status") in ("ACCEPTED", "REVIEWED") else "",
                          "accepted": check.get("status") == "ACCEPTED" and specs.settled_by(check) in ("accepted", "unchecked"),
                          "unchecked": check.get("status") == "ACCEPTED" and specs.settled_by(check) == "unchecked" and not later, "own": before.get(key) != now.get(key),
                          **({"looked": {**{k: had[k] for k in ("by", "at", "earlier")}, "seen": looked.seen(had)}} if (had := held.get(ref, {}).get(key)) else {})})
    return found


def _task(db, ws, key):
    task = tracking.show(db, key)
    task.update(next=_ended(task, *_looked(db, ws, set(task.get("specs") or {}))) if task["status"] in tracking.TERMINAL else _next(task)[0], criteria=_criteria(ws, task, tracking.required_task(db, task["id"]), db),
                reviews_needed=specs.reviews(task))
    task["summary"] = _summary(db, ws, task)
    if (question := task.get("approval") or {}).get("status") == "pending":
        task["asked"] = words.question(approvals.question(question), get(db, "language", "en"))
    task["turn_log"] = tracking.turn_log(db, task["id"])
    task["events"] = events(db, after=0, limit=10000, task_id=task["id"])[-400:]
    return task


CLIENT = {"claude": "Claude Code", "codex": "Codex"}
CHECKED = {"PASSED": "verified by a test", "REVIEWED": "checked by the assistant", "ACCEPTED": "checked by a person", "SKIPPED": "left unchecked"}


def _summary(db, ws, task):
    """What somebody who opens a task wants to know first, in sentences: what was asked, who works on it, what is done,
    what is left and what may go wrong. The rest of the page says where each thing comes from."""
    every, ended = [c for c in task["criteria"] if c["id"]], task["status"] in tracking.TERMINAL
    criteria = [c for c in every if c["own"]]  # the rest of the page was there before, and is no work of this task
    unseen = [c["id"] for c in criteria if c.get("unchecked")]  # a person took it as it was and nobody looked: it is told as that
    by = {state: [c["id"] for c in criteria if c["result"] == state and not c.get("accepted")] for state in CHECKED}
    told = [c["id"] for c in criteria if c.get("accepted") and not c.get("unchecked")]
    changed = [p.partition(":")[2].removeprefix("root:") for p in task.get("changed") or []]
    reviewed = [kind for kind, r in (task.get("reviews") or {}).items() if r["result"] == "passed" and not r.get("stale")]
    lang = get(db, "language", "en")

    def say(text, *given):
        return words.say(text, lang, *given)

    def some(names, most):
        return ", ".join(names[:most]) + "…" * (len(names) > most)

    done = [say("{0} of {1} criteria {2}: {3}", len(found), len(criteria), say(CHECKED[state]), some(found, 12))
            for state, found in by.items() if found and state != "SKIPPED"]
    done += [say("{0} of {1} criteria {2}: {3}", len(told), len(criteria), say("accepted by a person"), some(told, 12))] if told else []
    done += [say("1 file changed: {0}", changed[0]) if len(changed) == 1 else say("{0} files changed: {1}", len(changed), some(changed, 6))] if changed else []
    own = specs.alone(task)  # it is told as what it was: nobody else read it
    done += [say(("The agent reviewed {0} itself: no new agent read it" if kind in own else "The agent says that another agent reviewed {0}").format(
        "its security" if kind == "security" else "it")) for kind in reviewed]
    done += [say("Authorized before it was written: {0}", ", ".join(c["authorized"])) for c in task.get("checks") or [] if c.get("authorized")]
    left = [] if ended else [clean_text(p, 600) for p in task.get("pending") or []] if task.get("pending_declared") else []
    open_ = [c["id"] for c in criteria if c["result"] not in CHECKED]
    left += [say("Accepted without checking: {0}", some(unseen, 12))] if unseen else []
    left += [say("{0} criteria not verified: {1}", len(open_), some(open_, 12))] if open_ else []
    left += [say("Left unchecked: {0}", ", ".join(by["SKIPPED"]))] if by["SKIPPED"] else []
    earlier = [c["id"] for c in criteria if (c.get("looked") or {}).get("earlier") and c["looked"].get("seen")]
    left += [say(specs.UNLOOKED)] if any(c["name"] == "look" for c in task.get("checks") or []) else []
    left += [say("Looked at before the last change: {0}", some(earlier, 12))] if earlier else []
    left += [] if ended else [say(f"{'Security review' if kind == 'security' else 'Review'} by another agent")
                              for kind in task["reviews_needed"] if kind not in reviewed]
    level, signs = task.get("risk"), {*(task.get("factors") or []), *(task.get("sensitive") or [])}
    said = [say(means) for sign, means in approvals.SAYS.items() if sign in signs]
    risks = [say(f"{str(level).capitalize()} risk") + (f": {say(', and ').join(said)}" if said else "")] if said or level in ("HIGH", "CRITICAL", "FORBIDDEN") else []
    for ref in task.get("specs") or {}:
        if page := specs.shape(ws, ref).get("page", {}).get("risks"):
            risks.append(clean_text(" ".join(page.split()), 600))
    row = db.execute("SELECT status,updated FROM agents WHERE provider=? AND session=?", (task.get("provider"), task.get("session"))).fetchone()
    return {"objective": naming.objective(task), "agent": CLIENT.get(task.get("provider"), task.get("provider") or say("Nobody")),
            "seen": row["updated"] if row else None, "done": done, "left": left, "risks": risks}


def _workspace(db, ws):
    coverage = get(db, "coverage", {})
    files = {row[0]: row[1] for row in db.execute("SELECT repo, count(*) FROM files GROUP BY repo")}
    return {
        "repositories": [
            {
                "name": name,
                "files": files.get(name, 0),
                "knowledge": name == ws.config["knowledge"],
                **{k: v for k, v in info.items() if k != "conflicts"},
            }
            for name, info in coverage.items()
        ],
        "depends": [
            {"source": name, "target": dep}
            for name, spec in ws.repos.items()
            for dep in spec.get("depends", [])
        ],
    }


def query(root, path, params):
    ws = Workspace.load(root)
    if path == "/diagnostics":
        from .doctor import diagnose

        data = diagnose(root, read_only=True)
        return safe_metrics(
            {k: data.get(k) for k in ("version", "python", "sqlite", "ok", "healthy", "checks", "limitations",
                                      "effects", "dependencies")}
            | {
                "providers": {
                    name: {k: report.get(k) for k in ("available", "version", "configured", "states", "limitations",
                                                       "events", "conflicts")}
                    for name, report in data.get("providers", {}).items()
                },
                "configuration": {
                    field: ws.config.get(field, usual) for field, usual in (
                        ("rules", None), ("tokens", None), ("retention", 1000), ("idle_seconds", 120), ("budgets", {}), ("knowledge", None))
                },
            }
        )
    with connect(ws) as db, transaction(db):
        if path == "/events":
            view = read_view(db, after=_cursor(params.get("after", [None])[0]))
            if view is not None:
                view["name"] = ws.root.name
                # A task that is not finished is served however old: the limit only cuts finished ones.
                view["tasks"] += map(listed, db.execute("""SELECT * FROM (SELECT * FROM tasks ORDER BY updated
                    DESC LIMIT -1 OFFSET ?) WHERE status NOT IN ('completed','cancelled')""", (len(view["tasks"]),)))
                view["board"] = _board(db, ws, view)
                view["language"] = get(db, "language", "en")
                view["words"] = words.of(view["language"])
                view["domains"] = records(
                    db, "SELECT id,title FROM nodes WHERE kind='domain' AND state='current' ORDER BY title LIMIT 200")
            return view
        if path == "/search":
            hits = _search(db, params)
            mark_drafts(db, ws, hits)
            return safe_metrics(hits)
        if path == "/task":
            # Task objectives are bounded and redacted when recorded; event metrics were filtered on emit.
            return _task(db, ws, _param(params, "id"))
        if path == "/workspace":
            return safe_metrics(_workspace(db, ws))
        if path == "/graph":
            key = _param(params, "id", "repo:root")
            depth = _param(params, "depth", "1")
            require(depth in ("1", "2", "3"), "Invalid depth")
            result = around(db, key, direction=_param(params, "direction", "both"), depth=int(depth))
            row = db.execute(
                """SELECT id,title,state,scope,owner,kind,substr(body,1,1600) AS excerpt
                              FROM nodes WHERE id=?""",
                (key,),
            ).fetchone()
            focus = dict(row) if row else next((node for node in result["nodes"] if node["id"] == key and node["kind"] == "library"), None)
            mark_drafts(db, ws, [*result["nodes"], *([focus] if focus else [])])
            result["focus"] = safe_metrics(focus) if focus else None
            return result
        if path == "/evidence":
            record = unseal(ws, "evidence", _param(params, "id"))
            result = {k: record[k] for k in ("at", "result", "failures", "limits", "assurance", "checks")}
            result["quality"] = record.get("quality", [])
            result["current"] = record["snapshot"] == get(db, "snapshot")
            result["execution"] = {
                k: (record.get("execution") or {}).get(k) for k in ("task_id", "changed", "risk", "scope_violations")
            }
            result["imported_junit"] = [
                {
                    "path": report["path"],
                    "count": len(report["cases"]),
                    "cases": sorted(report["cases"], key=lambda c: c["status"] == "passed")[:50],
                }
                for report in record["imported_junit"]
            ]
            return safe_metrics(result)
        raise ValueError("Unknown route")


def headers(media, status="200 OK", cookie=None):
    session = f"Set-Cookie: {cookie}; HttpOnly; SameSite=Strict; Path=/\r\n" if cookie else ""
    return (
        f"HTTP/1.1 {status}\r\nContent-Type: {media}; charset=utf-8\r\n{session}"
        "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
        "Content-Security-Policy: default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'none'\r\n"
        "Referrer-Policy: no-referrer\r\nCross-Origin-Resource-Policy: same-origin\r\n"
        "X-Frame-Options: DENY\r\nConnection: close\r\n\r\n"
    ).encode()


async def _stream(root, reader, writer, cursor, cookie=None, again=False):
    writer.write(headers("text/event-stream", cookie=cookie) + b"retry: 1500\n\n")
    expires = None
    while not reader.at_eof():
        params = {} if cursor is None or expires and time.time() >= expires else {"after": [str(cursor)]}
        try:
            info = await asyncio.to_thread(query, root, "/events", params)
        except (CorruptIndex, CorruptState) as exc:  # the page says how to repair it, and goes on when it is
            info = {"stopped": str(exc), "sequence": None, "board": {"expires": None}}
        if info is None and again:  # a page that reconnects: what it shows as running may have stopped with no event
            info = await asyncio.to_thread(query, root, "/events", {})
        again = False
        if isinstance(info, dict):
            cursor, expires = info["sequence"], info["board"]["expires"]
            writer.write(f"id: {'' if cursor is None else cursor}\ndata: {json.dumps(info)}\n\n".encode())
        else:
            writer.write(b": heartbeat\n\n")
        await asyncio.wait_for(writer.drain(), timeout=10)
        await asyncio.sleep(0.5)


def allowed_origin(fields, port):
    hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
    host = fields.get("host")
    origin = fields.get("origin")
    return (
        host in hosts
        and (origin is None or origin == "http://" + host)
        and fields.get("sec-fetch-site", "none") in ("same-origin", "none")
    )


class Unauthorized(Exception):
    """A request without this server's access token."""


def _token(fields, params, token, port):
    """The access token from the query (first visit) or the cookie set then. Compared in constant time. Returns the cookie to set.

    The cookie has the name of the port: a browser sends those of one port to all the others of the machine."""
    cookie = f"atipspec-{port}"
    offered = params.get("token", [None])[0]
    if offered is None:
        for part in fields.get("cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == cookie:
                offered = value
    if not (isinstance(offered, str) and hmac.compare_digest(offered.encode(), token.encode())):
        raise Unauthorized
    return f"{cookie}={token}" if "token" in params else None


async def handle(root, reader, writer, token=None):
    """`token` is the access token printed with the address; without it, only in-process tests run."""
    streaming = False
    try:
        raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5)
        first, *lines = raw.decode("ascii").strip().split("\r\n")
        verb, target, _ = first.split(" ")
        fields = {k.lower(): v.strip() for k, v in (line.split(":", 1) for line in lines)}
        port = writer.get_extra_info("sockname")[1]
        require(verb == "GET" and allowed_origin(fields, port), "Invalid origin")
        url = urlsplit(target)
        params = parse_qs(url.query, max_num_fields=6)
        cookie = _token(fields, params, token, port) if token is not None else None
        params.pop("token", None)
        if url.path in ASSETS:
            name, media = ASSETS[url.path]
            writer.write(headers(media, cookie=cookie) + (resource_root() / "dashboard" / name).read_bytes())
        elif url.path == "/events":
            cursor = _cursor(fields.get("last-event-id", params.get("after", [None])[0]))
            streaming = True
            await _stream(root, reader, writer, cursor, cookie, "last-event-id" in fields)
        elif url.path in ROUTES:
            data = await asyncio.to_thread(query, root, url.path, params)
            writer.write(headers("application/json", cookie=cookie) + json.dumps(data).encode())
        else:
            raise ValueError("Unknown route")
        await writer.drain()
    except Unauthorized:
        writer.write(headers("text/plain", "403 Forbidden")
                     + b"Open the address printed by atipspec monitor --web (it carries an access token).")
    except (ValueError, AtipSpecError, asyncio.LimitOverrunError, KeyError):
        if not streaming:
            writer.write(headers("text/plain", "400 Bad Request"))
    except (ConnectionError, TimeoutError, asyncio.IncompleteReadError):
        pass
    except Exception:  # noqa: BLE001 - never leak paths or tracebacks to the browser
        if not streaming:
            writer.write(headers("text/plain", "500 Internal Server Error") + b"AtipSpec could not read the workspace.")
    finally:
        writer.close()


async def dashboard(root, port, *, open_browser=False, ready=None):
    await asyncio.to_thread(query, root, "/events", {})  # what stops every view is said here, not in the page
    # Loopback only, and a fresh token per start: other users or processes on this machine cannot
    # read the operational state by knowing the port.
    token = secrets.token_urlsafe(24)
    server = await asyncio.start_server(lambda r, w: handle(root, r, w, token), "127.0.0.1", port, limit=8192)
    async with server:
        url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/?token={token}"
        print(url, flush=True)
        if ready is not None:
            ready(url)
        if open_browser:
            await asyncio.to_thread(webbrowser.open, url)
        await server.serve_forever()


def serve_dashboard(root, port, *, open_browser=False):
    require(0 <= port <= 65535, "Invalid port")
    asyncio.run(dashboard(root, port, open_browser=open_browser))
