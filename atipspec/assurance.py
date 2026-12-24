"""Evidence validation: whether a verification record is intact and matches
the plan."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .errors import AtipSpecError
from .trust import date_time, unchanged


def evidence_problems(record, task, slug):
    data = record.data
    problems = []
    if data.get("schema") != 1 or data.get("delivery") != slug or data.get("task") != task.id:
        problems.append("invalid evidence schema or delivery/task identity")
    if [c.get("command") for c in record.commands] != task.verify or not record.commands:
        problems.append("evidence commands do not match the plan")
    for command in record.commands:
        try:
            relative = Path(command.get("output_path", ""))
            if relative.is_absolute() or ".." in relative.parts or len(relative.parts) != 2 or relative.parts[0] != "logs":
                raise AtipSpecError("invalid log path")
            if not unchanged(record.path.parent / relative, command.get("output_sha256")):
                raise AtipSpecError("output hash mismatch")
        except (OSError, AtipSpecError, TypeError):
            problems.append("command output log is missing or its hash does not match")
    for entry in data.get("reports") or []:
        try:
            if "error" in entry:
                raise AtipSpecError(entry["error"])
            if entry.get("path") != task.report:
                raise AtipSpecError(f"it was read from {entry.get('path')}, not the plan's Report {task.report}")
            relative = Path(str(entry.get("copy", "")))
            if relative.is_absolute() or ".." in relative.parts or len(relative.parts) != 2 or relative.parts[0] != "logs":
                raise AtipSpecError("invalid report copy path")
            if not unchanged(record.path.parent / relative, entry.get("sha256")):
                raise AtipSpecError("report hash mismatch")
            from .junit import read_report
            cases = read_report(record.path.parent / relative)
            recorded = [(case.get("id"), case.get("status")) for case in data.get("tests") or []]
            if recorded != [(case["id"], case["status"]) for case in cases]:
                raise AtipSpecError("recorded tests do not match the report")
        except (OSError, AtipSpecError, TypeError, ValueError, AttributeError) as exc:
            problems.append(f"test report is missing or altered: {exc}")
    if task.report and not (data.get("reports") or []):
        problems.append("the plan names a Report but the evidence has none; verify again")
    codes = [c.get("exit_code") for c in record.commands]
    if any(code is not None and (not isinstance(code, int) or isinstance(code, bool)) for code in codes):
        problems.append("invalid command exit code")
    computed = "pass" if codes and all(type(code) is int and code == 0 for code in codes) else "fail"
    if any(entry.get("error") or entry.get("failed", 0) for entry in data.get("reports") or []):
        computed = "fail"
    if record.result != computed:
        problems.append("evidence result contradicts command exit codes")
    if not record.tree or data.get("tree_after") != record.tree:
        problems.append("verification modified the tree or has no before/after hash")
    environment = data.get("environment")
    if not isinstance(environment, dict) or not all(environment.get(k) for k in ("python", "platform", "atipspec")):
        problems.append("evidence has no execution environment")
    try:
        start, end = date_time(data.get("started")), date_time(data.get("finished"))
        if start > end or end > datetime.now(timezone.utc):
            problems.append("invalid evidence time interval")
    except AtipSpecError:
        problems.append("invalid evidence timestamps")
    return problems
