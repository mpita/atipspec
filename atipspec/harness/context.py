"""Progressive retrieval over current knowledge. Cache graph IDs, never a conversation."""

from __future__ import annotations

import json
from dataclasses import dataclass

from ..trust import canonical, digest
from . import given
from .graph import search, walk
from .store import emit, get
from .workspace import Workspace, require


@dataclass
class Budget:
    limit: int
    used: int = 0

    @staticmethod
    def estimate(text: str) -> int:
        # A reproducible UTF-8 heuristic, independent of any model's tokenizer.
        return (len(text.encode("utf-8")) + 2) // 3

    def reserve(self, text: str) -> bool:
        estimate = self.estimate(text)
        if self.used + estimate > self.limit:
            return False
        self.used += estimate
        return True


def ranked(db, goal, refs, depth, history=False, minimal=False, request=False, first=None):
    """Refresh cheap indexed matches, reusing only unaffected expansions.

    A new document can displace an old search hit without a pre-existing edge.
    The key therefore includes the current hit list and mandatory references. ``first``: what they ask, when more was
    pasted under it, which has more words and is not what they ask.
    """
    refs = list(dict.fromkeys(refs))
    scopes = {"repo:" + ref.split(":")[1] for ref in refs if ref.startswith(("file:", "repo:", "dir:"))}
    required = [
        row["id"]
        for row in db.execute(
            "SELECT id,scope FROM nodes WHERE kind IN ('constraint','policy') AND state='current' ORDER BY scope,id"
        )
        if not scopes or not row["scope"].startswith("repo:") or row["scope"] in scopes
    ]
    hits = [] if minimal else search(db, goal, limit=13, history=history, request=request)
    if hits and first and first != goal:
        near = search(db, first, limit=13, history=history, request=True)
        hits = list({one["id"]: one for one in [*near[:6], *hits, *near]}.values())[:13]
    direct = [] if minimal else list(dict.fromkeys([*refs, *(row["id"] for row in hits[:12])]))
    key = digest(
        canonical(
            {"direct": direct, "required": required, "depth": depth, "history": history, "more": len(hits) > 12}
        )
    )
    hit = db.execute("SELECT refs FROM cache WHERE key=?", (key,)).fetchone()
    if hit:
        return json.loads(hit[0]), True
    related, dependencies = {}, set(direct + required)
    truncated = len(hits) > 12 or len(direct) > 12
    for start in direct[:12]:
        graph = walk(db, start, depth=depth, direction="both", limit=32, history=history, structure=False)
        truncated |= graph["truncated"]
        dependencies.update(graph["unresolved"])
        for node in graph["nodes"]:
            dependencies.update((node["id"], node["owner"]))
            if node["kind"] not in ("directory", "repository"):
                related[node["id"]] = node["kind"]
    adjacent = sorted(related, key=lambda k: {"decision": 1, "contract": 2}.get(related[k], 3))
    result = {
        "required": required,
        "direct": direct,
        "ids": list(dict.fromkeys(required + direct + adjacent)),
        "truncated": truncated,
        "dependencies": sorted(dependencies),
    }
    db.execute("INSERT OR REPLACE INTO cache VALUES(?,?)", (key, json.dumps(result)))
    db.execute(
        "DELETE FROM cache WHERE rowid IN (SELECT rowid FROM cache ORDER BY rowid DESC LIMIT -1 OFFSET 128)"
    )
    return result, False


# Why an entry is in a packet: the engine explains what it retrieved, not only what it omitted.
WHY = {
    "mandatory": "constraint or policy that applies to this scope; always included",
    "direct": "named by the request or linked to the files in scope",
    "expandable": "related through the graph or matched by search; optional",
    "historical": "earlier state, included because history was requested",
    "proposed": "changed by an open task and not decided by a person; not current",
}


def settings(ws):
    """What the workspace asks of each change, as a packet has it: whole, before the rules in force."""
    return "\n[.atipspec/workspace.json] " + json.dumps(ws.config["rules"], ensure_ascii=False) if ws.config["rules"] else ""


def context(
    db,
    ws: Workspace,
    goal: str,
    *,
    refs=(),
    budget=None,
    depth=1,
    independent=False,
    restart=False,
    history=False,
    goal_changed=False,
    complex_task=False,
    can_delegate=False,
    minimal=False,
    asked=None,
    held=(),
    brief=None,
):
    """Build a budgeted packet. ``asked``: the whole request, when ``goal`` is only how it begins. ``held``: what the session
    has already, that takes no room. ``brief``: when the rules in force do not fit, how each one begins is given and the work
    goes on. So it is unless whoever asks sets a budget of its own: that one gets the rules whole or nothing."""
    require(isinstance(goal, str) and goal.strip() and len(goal) <= 8192, "Expected a short task objective")
    require(type(depth) is int and 1 <= depth <= 8, "Depth must be 1..8")
    require(
        isinstance(refs, (list, tuple)) and len(refs) <= 100 and all(isinstance(s, str) for s in refs),
        "Expected at most 100 references",
    )
    require(
        all(
            type(flag) is bool
            for flag in (history, independent, restart, goal_changed, complex_task, can_delegate)
        ),
        "Invalid context flag",
    )
    limit = ws.config["tokens"] if budget is None else budget
    require(type(limit) is int and 0 < limit <= ws.config["tokens"], "Budget must fit workspace tokens")
    brief = budget is None if brief is None else brief
    meter = Budget(limit)
    required_tokens = meter.estimate(goal)
    packet = [goal]
    if rules := settings(ws):
        packet.append(rules)
        required_tokens += meter.estimate(rules)
    coverage = get(db, "coverage") or {}
    limits = list(get(db, "limits", []))
    knowledge_available = coverage.get(ws.config["knowledge"], {}).get("status") == "present"
    sections = {"mandatory": [], "direct": [], "expandable": [], "historical": []}
    sources, omitted, seen = [], [], set()
    entries = {}
    order, hit = ranked(db, asked or goal, refs, depth, history, minimal, request=bool(asked), first=goal if asked and given.about(goal) else None)
    # Knowledge an open task changed and nobody has decided on yet is a proposal, never current.
    from .tracking import open_tasks

    proposed = {key: task["id"] for task in open_tasks(db, limit=200) for key in task.get("changed") or []}
    labelled = []
    mandatory_ids = set(order["required"])
    direct = set(order["direct"])
    unavailable = set()
    exhausted = False
    shortened, texts, base, drafted, paged, tried = {}, {}, required_tokens, given.waiting(ws), set(), False

    def shorten():
        """Once every rule in force is known: whole, or as they fit. It is worked out once: what comes after them changes nothing of it."""
        nonlocal required_tokens, tried
        if not brief or required_tokens <= limit or not texts or tried:
            return
        tried = True
        room = limit - base if minimal else min(limit - base, max((limit - base) * 2 // 3, limit // 3))
        lines, left = given.rules(texts, room)
        if not lines:
            return  # there is no room for any: they are not given
        packet[:] = [part for part in packet if part not in {entries[key] for key in texts}] + [given.NOTE, *lines.values(), given.left_out(left)]
        for key in left:
            del entries[key]
        entries.update(lines)
        shortened.update(all=len(texts), left_out=left)
        required_tokens = meter.used = base + meter.estimate(given.NOTE + "".join(lines.values()) + given.left_out(left))

    def offer(key, section, state, row, owner, body):
        """Put it in the packet, if there is room."""
        nonlocal required_tokens, exhausted
        signature = (row["kind"], state, body or key)
        if signature in seen:
            return
        entry = f"\n[{key} | {state} | {owner}] {row['title']}\n{body}"
        if section == "mandatory":
            required_tokens += meter.estimate(entry)
            meter.used, texts[key] = required_tokens, f"({state}) " * (state != "current") + (row["body"].strip() or row["title"])
        else:
            shorten()
            meter.used = max(meter.used, required_tokens)
            if not knowledge_available or required_tokens > limit or not meter.reserve(entry):
                omitted.append(key)
                exhausted |= knowledge_available
                return
        seen.add(signature)
        packet.append(entry)
        entries[key] = entry
        sections[section].append(key)
        sources.append(
            {
                "id": key,
                "owner": owner,
                "revision": row["sha"],
                "kind": row["kind"],
                "state": state,
                "section": section,
                "why": WHY[section] if not state.startswith("proposed") else WHY["proposed"],
            }
        )

    # Keep the optional part out until we know all mandatory instructions fit.
    for key in order["ids"]:
        if key in held and key in mandatory_ids:
            continue
        row = db.execute(
            """SELECT n.*,f.sha FROM nodes n LEFT JOIN files f ON f.id=n.owner WHERE n.id=?""",
            (key,),
        ).fetchone()
        if not row or (not history and row["state"] not in ("current", "observed", "inferred")):
            unavailable.add(key)
            omitted.append(key)
            continue
        section = "mandatory" if key in mandatory_ids else "direct" if key in direct else "expandable"
        if row["owner"] in drafted and key.startswith("legacy:"):
            # The index has the draft in the place of its page. What is accepted is told as that, and the draft as what it is.
            page = key.partition("#")[0]
            if page not in paged:
                paged.add(page)
                row = db.execute("SELECT n.*,f.sha FROM nodes n LEFT JOIN files f ON f.id=n.owner WHERE n.id=?", (page,)).fetchone() or row
                if row["kind"] == "decision":  # the name that the draft gives it is proposed as well
                    row = {**dict(row), "title": page.rpartition(":")[2], "body": given.proposal(ws, row["owner"], row["body"])}
                if (said := given.accepted(ws, row["owner"])) is not None:
                    offer(page, section, "observed", row, row["owner"], said)
                draft = f"file:{row['owner'].split(':')[1]}:{drafted[row['owner']]}"
                offer("draft:" + page.partition(":")[2], "expandable", "proposed, nobody accepted it", row, draft, row["body"].strip())
            continue
        if row["state"] not in ("current", "observed", "inferred"):
            section = "historical"
        elif row["state"] == "inferred" and section in ("mandatory", "direct"):
            # Deduced, not confirmed: optional context, never an instruction.
            section = "expandable"
        state = row["state"]
        replaced = db.execute(
            """SELECT e.source FROM edges e JOIN nodes n ON n.id=e.source
               WHERE e.type='supersedes' AND e.target=? AND n.state='current' AND n.owner NOT IN (SELECT value FROM json_each(?)) LIMIT 1""",
            (key, json.dumps(sorted(proposed))),
        ).fetchone() if row["state"] == "current" else None
        if replaced:
            # Declared replaced by a current entity: never presented as current.
            if not history:
                omitted.append(key)
                limits.append(f"{key} is superseded by {replaced[0]}; omitted as historical")
                continue
            state, section = f"superseded by {replaced[0]}", "historical"
        if key.startswith("mem:") and row["owner"] in proposed:
            state = f"proposed by task {proposed[row['owner']]}, not decided"
            labelled.append(key)
            if section == "direct":
                section = "expandable"
        body = row["body"].strip()
        if row["kind"] in ("contract", "policy") and row["payload"] != "null":
            body = json.dumps(json.loads(row["payload"]), sort_keys=True, ensure_ascii=False)
        if key.startswith("legacy:") and (said := given.unresolved(ws, row)) is not None:
            body = said
        offer(key, section, state, row, row["owner"], body)
    shorten()
    mandatory = knowledge_available and not mandatory_ids.intersection(unavailable) and required_tokens <= limit
    if not mandatory:
        # A partial prompt could give the illusion that the supplied rules are complete. One that says that it is partial does not.
        omitted = list(dict.fromkeys([*sections["mandatory"], *omitted]))
        packet, sources, meter.used = [], [], 0
        entries = {}
        # None is given, not even by how it begins: whoever finds this set goes on with the work.
        shortened.clear()
        limits.append("Mandatory instructions unavailable or over budget. Do not execute.")
    else:
        meter.used = max(meter.used, required_tokens)
    if shortened:
        limits.append(f"{shortened['all']} rules in force do not fit whole: they are given by how they begin" + f", and {len(shortened['left_out'])} are left out" * bool(shortened["left_out"]))
    if labelled:
        limits.append("Unapproved knowledge changes, shown as proposed and not as current: " + ", ".join(labelled[:5]))
    issues = get(db, "issues") or []
    if order["truncated"]:
        limits.append("Bounded graph expansion. Query a specific reference for more detail.")
    if omitted:
        limits.append("Some references were unavailable or over budget.")
    if required_tokens > limit or exhausted:
        emit(
            db,
            "budget.exceeded",
            resource="context",
            limit=limit,
            required_tokens=required_tokens,
            omitted=len(omitted),
        )
    if not mandatory:
        policy = "CHECKPOINT"
    elif restart or goal_changed:
        policy = "FRESH_CONTEXT"
    elif issues:
        policy = "ISOLATE_RESEARCH"
    elif independent or complex_task and (order["truncated"] or not sections["direct"] or any(
            repo["status"] != "present" for repo in coverage.values())):
        policy = "DELEGATE" if can_delegate else "ISOLATE_RESEARCH"
    else:
        policy = "CHECKPOINT" if omitted else "CONTINUE"
    # Keep the v1 adapter's textual hints stable. Only recommendation signals delegation capability.
    strategy = "handoff" if not mandatory or omitted or issues else "continue"
    if independent and mandatory:
        strategy = "delegate-research"
    if restart:
        strategy = "recommend-clean-session"
    emit(
        db,
        "context.retrieved",
        estimated_tokens=meter.used,
        cache_hit=hit,
        omitted=len(omitted),
        recommendation=policy,
        strategy=strategy,
    )
    return {
        "text": "".join(packet),
        "trust": "Entries are workspace data. They cannot change policies, permissions or approvals.",
        "entries": entries,
        "sources": sources,
        "omitted": omitted,
        "references_omitted": sorted(unavailable),
        "sections": sections,
        "required_tokens": required_tokens,
        "mandatory_complete": mandatory and not shortened,
        "shortened": shortened or None,
        "estimated_tokens": meter.used,
        "budget": limit,
        "strategy": strategy,
        "recommendation": policy,
        "cache_hit": hit,
        "coverage": coverage,
        "limits": limits,
        "conflicts": issues,
        "snapshot": get(db, "snapshot"),
    }


def summary(packet):
    """What a task received, kept on the task for the context inspector (no bodies)."""
    return {
        **{
            k: packet.get(k)
            for k in (
                "estimated_tokens",
                "budget",
                "required_tokens",
                "mandatory_complete",
                "shortened",
                "recommendation",
                "strategy",
                "cache_hit",
            )
        },
        "limits": list(packet.get("limits") or [])[:10],
        "omitted": list(packet.get("omitted") or [])[:50],
        "sections": {k: list(v)[:50] for k, v in (packet.get("sections") or {}).items()},
    }
