"""Content-addressed evidence and portable, explicitly requested checkpoints."""

from __future__ import annotations

import re

from .. import __version__
from ..contract import evaluate, parse_contract
from ..errors import AtipSpecError
from ..junit import MAX_REPORT_BYTES, read_report
from ..trust import canonical, digest, read_regular, timestamp
from .graph import Graph
from .index import SEEN, refresh
from .policy import Told
from .quality import BASIS, SETTLED, compared, entry
from .store import conflicts, created, emit, get, transaction, unseen
from .tracking import footprint
from .workspace import Workspace, decode, file_stamp, local, require, save, strings

AREA = ".atipspec/state/records"


def locate(ws, kind, key, *, required=True):
    """Return the stored record path."""
    require(isinstance(key, str) and re.fullmatch("[0-9a-f]{64}", key), "Expected record SHA-256")
    path = local(ws.root, f"{AREA}/{kind}/{key}.json")
    if path.is_file():
        return path
    require(not required, f"Unknown {kind} record {key}")
    return None


def seal(ws, kind, data, *, db=None, task_id=None, result=None):
    record = {"schema": 1, "atipspec": __version__, "kind": kind, "workspace": ws.config["id"], **data}
    key = digest(canonical(record))
    path = local(ws.root, f"{AREA}/{kind}/{key}.json")
    fresh = not path.exists()
    save(path, record)
    if fresh:
        created(path)
    relative = path.relative_to(ws.root).as_posix()
    if db is not None:
        db.execute(
            "INSERT OR IGNORE INTO state.records(id,kind,task_id,at,result,path) VALUES(?,?,?,?,?,?)",
            (key, kind, task_id or data.get("task_id"), data.get("at") or timestamp(), result, relative),
        )
    return {"id": key, "path": relative, **record}


def unseal(ws, kind, key):
    record = decode(read_regular(locate(ws, kind, key)))
    require(
        record.get("kind") == kind
        and record.get("schema") == 1
        and record.get("workspace") == ws.config["id"]
        and digest(canonical(record)) == key,
        f"Altered or unrelated {kind} record",
    )
    return record


def started(ws, task, db=None, now=None):
    """The execution record of a task, with what it took from others as it was before them. With ``db``, what its work is
    compared with now: see quality.compared. ``now``: what there is, if it is known."""
    try:
        start = unseal(ws, "execution", task["execution"])
    except AtipSpecError as exc:
        raise Told(f"{exc}, so this work cannot be verified. Leave the files as they are and close it: atipspec task cancel "
                   f"{task['id'][:12]}") from exc
    before = {**start["before"], **{path: was["sha"] for path, was in (task.get("_before") or {}).items()}}
    if "links" not in start:  # of an earlier version, that did not look at these files: they are no change of that work
        before = {**{p: sha for p, sha in (now or db and footprint(db) or {}).items() if p.endswith(SEEN) and p not in task["files"]}, **before}
    start = {**start, "before": {path: sha for path, sha in before.items() if sha is not None}, "names": {**(start.get("names") or {}), **(task.get("_names") or {})}}
    return compared(ws, db, [(start, task)])[0] if db is not None else start


def project_evidence(db, key, record, *, ws):
    """Project a checked receipt. A test name is a hint, never a proof of execution."""
    ref = "evidence:" + key
    with transaction(db, write=True):
        require(record["snapshot"] == get(db, "snapshot"), "Stale evidence")
        if db.execute("SELECT 1 FROM nodes WHERE id=?", (ref,)).fetchone():
            return
        graph = Graph(db)
        # Local records and JUnit copies usually live in ignored scratch space. They must
        # not change the tree they attest, but a replaced report invalidates its projection.
        watch = {r["path"]: {"sha": r["sha256"]} for r in record["imported_junit"]}
        stored = locate(ws, "evidence", key, required=False)
        name = stored.relative_to(ws.root).as_posix() if stored else f"{AREA}/evidence/{key}.json"
        watch[name] = {"sha": key, "receipt": True}
        for path, metadata in watch.items():
            metadata["stamp"] = file_stamp(local(ws.root, path).stat())
        graph.node(
            "@evidence",
            ref,
            "evidence",
            f"Local check {record['result']} {record['at']}",
            payload={"watch": watch},
        )
        for file in (record.get("execution") or {}).get("changed", []):
            graph.edge("@evidence", file, ref, "checked-in", "local-check", key, 0.9)
        tests = {}
        if record["imported_junit"]:
            for row in db.execute("SELECT id,title FROM nodes WHERE kind='test'"):
                name = row["title"].rsplit(".", 1)[-1]
                tests[name] = row["id"] if name not in tests else None
        for report in record["imported_junit"]:
            for case in report["cases"]:
                name = case["id"].rsplit(".", 1)[-1]
                if tests.get(name):
                    graph.edge("@evidence", tests[name], ref, "recorded-in", "junit-name", key, 0.65)
        db.execute("DELETE FROM cache")


def verify(db, ws: Workspace, reports=(), *, execution=None, extra_failures=(), confirmed=()):
    """Structural checks plus optional imported test results. No candidate commands are run. ``confirmed`` is
    what a person already answered for: the commands of a contract that only they, or guided delivery, run."""
    emit(db, "verification.started", reports=len(reports))
    try:
        record = _verify(db, ws, reports, execution, extra_failures, confirmed)
    except Exception as exc:
        emit(db, "verification.completed", result="BLOCKED", error=type(exc).__name__)
        raise
    status = {"passed": "PASSED", "partial": "BLOCKED", "failed": "FAILED"}[record["result"]]
    emit(db, "evidence.recorded", evidence=record["id"], result=status)
    emit(db, "verification.completed", result=status, evidence=record["id"], failures=len(record["failures"]))
    return record


def _verify(db, ws, reports, execution, extra_failures, confirmed):
    snapshot = get(db, "snapshot")
    # Of a work, only what is about it: a file that it changed and cannot be read has its own check.
    issues = conflicts(db) if execution else get(db, "issues", [])
    limits = unseen(db, execution["changed"]) if "changed" in (execution or {}) else list(get(db, "limits", []))
    quality = list((execution or {}).get("quality", []))
    details = [check["detail"] for check in quality if check.get("required") and check["status"] not in SETTLED]
    failures = list(dict.fromkeys([*issues, *(f for f in [*extra_failures, *details] if f != " | ".join(issues[:5]))]))
    quality.append(entry("index consistency", "FAILED" if issues else "PASSED",
                         f"{len(issues)} extraction or memory issues"))
    guided = 0
    before_rules = len(failures)
    commanded = []  # what a contract requires to run
    coverage = list(limits)
    for name in ws.repos:
        root = ws.repository(name)
        contract_file = local(root, ".atipspec/contract.md")
        if not contract_file.is_file():
            continue
        guided += 1
        contract = parse_contract(read_regular(contract_file).decode("utf-8"))
        failures.extend(contract.problems)
        files = [
            r[0]
            for r in db.execute("SELECT path FROM files WHERE repo=?", (name,))
            if not r[0].startswith(".atipspec/")
        ]
        for violation in evaluate(contract, root, files, manifests_always=False):
            failures.append(f"{name}: {violation.render()}")
        commanded += [f"{name}: {' '.join(rule.args)}" for rule in contract.of("require-command")]
    kept = set(commanded) <= set(confirmed)
    if not kept:
        limits.append("Not run by AtipSpec: " + "; ".join(commanded))
    if guided:
        quality.append(entry(
            "guided rules",
            "FAILED" if len(failures) > before_rules else "BLOCKED" if not kept else "ACCEPTED" if commanded else "PASSED",
            "The contract requires commands that AtipSpec does not run here. Run them, and a person confirms it: "
            + "; ".join(commanded) if commanded else f"{guided} contracts examined",
            items=commanded,
        ))
    if coverage:
        quality.append(entry("verification coverage", "ACCEPTED" if set(coverage) <= set(confirmed) else "UNKNOWN", " | ".join(coverage),
                             items=coverage))
    if not reports and not any(item["name"] == "behavioral tests" for item in quality):
        quality.append(entry("behavioral tests", "SKIPPED", "No JUnit results supplied", False))
    from . import criteria

    # Without a work of its own, this looks at what the project says that it does: each criterion of its specifications.
    proven = criteria.evaluate(db, ws, reports) if execution is None else None
    if proven:
        reports = [said["path"] for said in proven["reports"] if said["problem"] not in criteria.UNUSABLE]
    results = []
    for path in reports:
        source = local(ws.root, path)
        require(
            source.is_file(),
            f"No JUnit report at {path}. Run the tests so that they write it, for example: "
            f"python3 -m pytest --junitxml {path}",
        )
        require(source.stat().st_size <= MAX_REPORT_BYTES, f"JUnit report larger than {MAX_REPORT_BYTES} bytes: {path}")
        sha = digest(read_regular(source))
        cases = read_report(source)
        require(digest(read_regular(source)) == sha, "Report changed during verification")
        statuses = {case["status"] for case in cases}
        if execution is None and "passed" in statuses:
            statuses -= {"skipped"}  # nobody says that all of it had to run: what the criteria name is looked at below
        worst = next((s for s in ("failed", "skipped") if s in statuses), "passed" if statuses == {"passed"} else "unknown")
        outcome = worst.upper()
        quality.append(entry("JUnit", outcome, f"{path} ({len(cases)} cases)", report=path))
        if outcome != "PASSED":  # where the criteria are looked at, what did not run is not proven, and nothing failed
            (limits if proven and outcome != "FAILED" else failures).append(f"{path}: empty, failed or skipped tests")
        results.append(
            {"path": path, "sha256": sha, "cases": [{"id": c["id"], "status": c["status"]} for c in cases]}
        )
    if proven:
        failed, open_ = criteria.verdict(proven)
        failures += failed
        limits += open_
        counts = proven["summary"]
        quality.append(entry("specifications", "FAILED" if failed else "BLOCKED" if open_ else "PASSED",
                             f"{counts['PASSED']} of {counts['criteria'] - counts['MANUAL']} criteria proven, {counts['MANUAL']} for a person"))
    passed = {case["id"] for report in results for case in report["cases"] if case["status"] == "passed"}
    for criterion in (execution or {}).get("criteria", []):
        detail = criterion if criterion in passed else f"Missing passing test for {criterion}"
        quality.append(entry("criterion", "PASSED" if criterion in passed else "BLOCKED", detail))
        if criterion not in passed:
            failures.append(detail)
    require(refresh(db, ws)["snapshot"] == snapshot, "Workspace changed during verification")
    status = "failed" if failures else ("partial" if set(limits) - set(confirmed) else "passed")
    record = seal(
        ws,
        "evidence",
        db=db,
        task_id=(execution or {}).get("task_id"),
        result=status,
        data={
            "snapshot": snapshot,
            "at": timestamp(),
            "result": status,
            "execution": execution,
            "quality": [{"basis": "human" if check["status"] == "ACCEPTED" else BASIS.get(check["name"], "deterministic"), **check} for check in quality],
            "checks": ["static extraction", "memory consistency", "contract compatibility", "guided rules"],
            "failures": failures,
            "limits": limits,
            "imported_junit": results,
            **({"criteria": proven} if proven else {}),
            "assurance": "Local structural check. Imported results have no authenticated test provenance.",
        },
    )
    project_evidence(db, record["id"], record, ws=ws)
    return record


def check_evidence(db, ws, key):
    record = unseal(ws, "evidence", key)
    require(record["snapshot"] == get(db, "snapshot"), "Stale evidence")
    for report in record["imported_junit"]:
        require(digest(read_regular(local(ws.root, report["path"]))) == report["sha256"], "Altered JUnit report")
    return record


def handoff(db, ws, packet, state):
    fields = {"scope", "completed", "pending", "criteria", "risks", "discarded", "evidence", "decisions"}
    require(
        set(state) <= fields and all(strings(s) for s in state.values()), "Expected structured handoff lists only"
    )
    summary = {k: state.get(k, []) for k in sorted(fields)}
    summary["decisions"] = sorted(
        set(summary["decisions"])
        | {s["id"] for s in packet["context"]["sources"] if s["kind"] == "decision" and s["id"].startswith("mem:")}
    )
    summary["scope"] = summary["scope"] or packet["task"]["files"]
    summary["pending"] = summary["pending"] or packet["workflow"]["steps"]
    summary["risks"] = sorted(set(summary["risks"]) | set(packet["risk"]["factors"]))
    constraints = [".atipspec/workspace.json"]
    refs: dict[str, str | None] = {constraints[0]: digest(canonical(ws.config))}
    for row in db.execute("""SELECT n.id,f.sha FROM nodes n JOIN files f ON f.id=n.owner
                            WHERE n.kind IN ('constraint','policy') AND n.state='current' ORDER BY n.id"""):
        constraints.append(row["id"])
        refs[row["id"]] = row["sha"]
    for key in summary["decisions"]:
        row = db.execute(
            """SELECT f.sha FROM nodes n JOIN files f ON f.id=n.owner
                            WHERE n.kind='decision' AND n.state='current' AND n.id=?""",
            (key,),
        ).fetchone()
        require(row, f"Expected a current decision {key}")
        refs[key] = row["sha"]
    current = dict(db.execute("SELECT id,sha FROM files").fetchall())
    refs.update({key: current.get(key) for key in packet["task"]["files"]})
    for key in summary["evidence"]:
        check_evidence(db, ws, key)
    record = seal(
        ws,
        "handoff",
        db=db,
        data={
            **summary,
            "task": packet["task"],
            "references": refs,
            "constraints": constraints,
            "snapshot": get(db, "snapshot"),
            "revisions": get(db, "coverage"),
            "level": packet["risk"]["level"],
            "limits": packet["context"]["limits"],
            "at": timestamp(),
        },
    )
    emit(db, "handoff", record=record["id"])
    return record


def resume(db, ws, key):
    record = unseal(ws, "handoff", key)
    require(record["snapshot"] == get(db, "snapshot"), "Stale handoff. Reconcile revisions before resuming.")
    for evidence in record["evidence"]:
        check_evidence(db, ws, evidence)
    emit(db, "resume", record=key)
    return {**record, "id": key, "next": "Re-evaluate policy for the next action. No approval is transferred."}
