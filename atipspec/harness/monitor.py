"""Live activity over the workspace event cursor, with a plain terminal fallback."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from contextlib import nullcontext, suppress
from dataclasses import dataclass
from datetime import UTC, datetime

from .. import ui
from .service import execute
from .store import connect, events, monitor, records, transaction
from .workspace import Workspace, require

HISTORY = 200
# Untrusted text from a workspace must not reach the terminal as control sequences.
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def read_view(db, after=None):
    """Read one consistent window. Idle polls touch only the event sequence index."""
    with nullcontext() if db.in_transaction else transaction(db):
        seq = db.execute("SELECT coalesce(max(seq), 0) FROM events").fetchone()[0]
        if seq == after:
            return None
        view = monitor(db)
        view["sequence"] = seq
        start = after if after is not None and 0 <= after <= seq else 0
        view["history"] = events(db, after=max(start, seq - HISTORY), limit=HISTORY)
        first = view["history"][0]["seq"] if view["history"] else seq + 1
        view["gap"] = after is not None and (seq < after or first > after + 1)
        view["pending_decisions"] = records(
            db, "SELECT id, title, owner FROM nodes WHERE kind='decision' AND state='proposed' ORDER BY id LIMIT 100")
        view["receipts"] = records(
            db, "SELECT id, title FROM nodes WHERE kind='evidence' AND owner='@evidence' ORDER BY rowid DESC LIMIT 50")
        return view


def merge_history(old, update):
    if old and not update["gap"]:
        update["history"] = (old["history"] + update["history"])[-HISTORY:]
    return update


def _age(stamp, until=None):
    try:
        end = datetime.fromisoformat(until) if until else datetime.now(UTC)
        return max(0, int((end - datetime.fromisoformat(stamp)).total_seconds()))
    except (ValueError, TypeError):
        return None


def _elapsed(stamp, until=None):
    seconds = _age(stamp, until)
    if seconds is None:
        return "unknown"
    h, rem = divmod(seconds, 3600)
    return f"{h:02d}:{rem // 60:02d}:{rem % 60:02d}"


def agent_status(agent, view):
    status, age = agent.get("status", "unknown"), _age(agent.get("updated"))
    return "unknown" if status == "active" and (age is None or age >= view.get("idle_seconds", 120)) else status


def _list(items):
    return ", ".join(map(str, items or [])) or "—"


LABELS = {
    "in_progress": "in-progress",
    "waiting_input": "waiting-input",
    "waiting_approval": "needs-approval",
    "verification_pending": "verify-pending",
}
WORKING = ("created", "ready", "in_progress")


def _took(task):
    """How long it has been worked on: until now, or until it stopped."""
    return _elapsed(task.get("created"), None if task.get("status") in WORKING else task.get("updated"))


def _usage_line(view):
    usage = view.get("usage") or {}
    context = usage.get("context") or {}
    measured = context.get("measured", {})
    tokens = f"{measured.get('tokens')} measured" if measured.get("reports") else "not reported by providers"
    return (
        f"Usage  tools {usage.get('tools', 0)} · retries {usage.get('retries', 0)} · "
        f"context retrieved ~{context.get('retrieved', {}).get('estimated_tokens', 0)} / delivered "
        f"~{context.get('delivered', {}).get('estimated_tokens', 0)} tokens (estimated) · model tokens {tokens} · "
        f"cost unknown"
    )


SEARCHED = ("id", "title", "goal", "status", "provider", "risk", "phase", "files", "repositories", "session", "execution")


def filter_tasks(view, query):
    def text(task):
        return " ".join(str(task.get(key) or "") for key in SEARCHED).casefold()

    return [task for task in view.get("tasks", []) if (query or "").casefold() in text(task)]


def _event(entry):
    return (
        f"#{entry['seq']}  {entry['at']}  {entry['topic']}  {entry.get('source') or '—'}  "
        f"{entry.get('confidence') or 'UNKNOWN'}  {json.dumps(entry['metrics'], ensure_ascii=False)}"
    )


def _task_lines(task, tab, history):
    yield f"{task['id']}  {task.get('goal')}"
    yield f"Execution {task.get('execution') or '—'}  Session {task.get('session') or '—'}"
    yield f"Last update {task.get('updated')}   Turns {task.get('turns', 0)}   Reason {task.get('reason') or '—'}"
    approval = task.get("approval")
    approval = f"{approval.get('status')} ({approval.get('action')})" if isinstance(approval, dict) else approval
    if not tab:
        yield f"Approval  {approval or '—'}   Checks  {_list([c['status'] for c in task.get('checks', [])])}"
        yield "Usage  " + json.dumps(task.get("usage") or {}, ensure_ascii=False)
        return
    if tab == "e":
        selected = [e for e in reversed(history) if e.get("task_id") == task["id"]]
        yield from ([_event(e) for e in selected] or ["No events for this task in the retained window."])
        return
    if tab in ("f", "all"):
        for key in ("repositories", "files", "changed", "contracts", "dependencies"):
            yield f"{key.capitalize()}  {_list(task.get(key))}"
    if tab in ("v", "all"):
        yield f"Approval  {approval or '—'}   Evidence  {task.get('evidence') or '—'} ({task.get('assurance') or '—'})"
        for check in task.get("checks", []):
            yield f"{check.get('status') or 'UNKNOWN'}  {check.get('name')}  {check.get('detail') or ''}"
        if not task.get("checks"):
            yield "No verification reported."
        yield "Usage  " + json.dumps(task.get("usage") or {}, ensure_ascii=False)


@dataclass
class Screen:
    query: str = ""
    selected: str | None = None
    editing: bool = False
    tab: str = ""
    offset: int = 0

    def current(self, rows):
        if not rows:
            return None
        index = next((i for i, t in enumerate(rows) if t["id"] == self.selected), 0)
        self.selected = rows[index]["id"]
        return index

    def handle(self, key, view):
        if self.editing:
            if key in ("cancel", "enter"):
                self.editing = False
                if key == "cancel":
                    self.query = ""
            elif key in ("\b", "\x7f"):
                self.query = self.query[:-1]
            elif len(key) == 1 and key.isprintable():
                self.query += key
            self.offset = 0
        elif key in ("q", "cancel"):
            return False
        elif key == "/":
            self.editing = True
        elif key in ("up", "k", "down", "j"):
            if rows := filter_tasks(view, self.query):
                step = 1 if key in ("down", "j") else -1
                self.selected = rows[((self.current(rows) or 0) + step) % len(rows)]["id"]
                self.offset = 0
        elif key in ("e", "v", "f", "enter"):
            tab = "all" if key == "enter" else key
            self.tab = "" if self.tab == tab else tab
            self.offset = 0
        elif key in ("[", "]"):
            self.offset = max(0, self.offset + (1 if key == "]" else -1))
        return True

    def render(self, view, size=None):
        rows = filter_tasks(view, self.query)
        index = self.current(rows)
        heading = [
            f"AtipSpec  /  {view.get('workspace') or 'Local workspace'}   ·   event #{view['sequence']}",
            "Repositories  " + _list(f"{k} ({v['status']})" for k, v in view["repositories"].items()),
            "Agents  "
            + _list(
                f"{a['provider']} {a['session'][:16]} {agent_status(a, view)} (observed {str(a.get('updated'))[11:19]})"
                for a in view.get("agents", [])
            ),
            f"Attention  {sum(t['status'] in ('blocked', 'failed') for t in view.get('tasks', []))} blocked or failed · "
            f"{sum(t['status'] == 'waiting_approval' for t in view.get('tasks', []))} approvals pending · "
            f"{sum(t['status'] in ('implemented', 'verification_pending') for t in view.get('tasks', []))} awaiting verification",
            _usage_line(view),
            f"Filter  {self.query or 'all'}{'_' if self.editing else ''}   ·   {len(rows)} tasks",
            "   TASK          STATUS          RISK      PROVIDER  TURNS  PHASE         ELAPSED   LAST (UTC)  OBJECTIVE",
        ]
        compact = bool(size and size[0] < 100)
        if compact and size:
            heading[-1] = "   TASK     STATUS          RISK      PROVIDER  OBJECTIVE"
            for idx, key in [(1, "repositories"), (2, "agents")]:
                if len(heading[idx]) >= size[0]:
                    heading[idx] = heading[idx].replace("  ", f" ({len(view[key])})  ", 1)[: size[0] - 3] + " …"
        table = []
        for i, task in enumerate(rows):
            table.append(f"{'›' if index == i else ' '}  {task['id'][:7 if compact else 12]}  "
                         f"{LABELS.get(task['status'], task['status']):14}  {task['risk']:8}  "
                         f"{(task.get('provider') or '—'):8}  ")
            if not compact:
                table[-1] += (f"{task.get('turns', 0):>5}  {task['phase'][:12]:12}  {_took(task)}  "
                              f"{str(task.get('updated'))[11:19]:10}  ")
            table[-1] += task.get("title") or task["goal"]
        details = []
        if index is not None:
            task = rows[index]
            if compact and not self.tab:
                details.append(f"{task['phase']}  ·  {_took(task)} elapsed  ·  Last {task['updated']}")
            details.extend(_task_lines(task, self.tab, view["history"]))
        elif self.tab == "e":
            details.extend(_event(e) for e in reversed(view["history"]))
        attention = [*view["issues"], *view["limits"]]
        if not size:
            details = [line for task in rows for line in _task_lines(task, "all", view["history"])]
            details.extend(_event(e) for e in view["recent"])
            lines = [*heading, *(table or ["No matching tasks."]), *attention, *details]
        else:
            width, height = size
            width = max(20, width - 1)
            count = max(1, (height - len(heading) - 4) // (3 if self.tab else 2))
            start = max(0, (index or 0) + 1 - count)
            lines = [*heading, *(table[start : start + count] or ["No matching tasks."]), "─" * width]
            if not self.tab and attention:
                lines += [f"Attention ({len(attention)})  {attention[0]}"]
            # Wrap details and allow scrolling long digests, dependency lists and verification failures.
            wrapped = [line[i : i + width] for line in details for i in range(0, len(line), width)]
            available = max(1, height - len(lines) - 2)
            self.offset = min(self.offset, max(0, len(wrapped) - available))
            lines += wrapped[self.offset : self.offset + available]
            lines += ["q quit · j/k select · / filter · ↵ detail · e events · f files · v checks · [ ] scroll"]
            lines = [line[:width] for line in lines]
        return "\n".join(CONTROL.sub(" ", line) for line in lines)


def _key_ready():
    if os.name == "nt":
        import msvcrt

        time.sleep(0.06)
        return msvcrt.kbhit()
    import select

    return bool(select.select([sys.stdin], [], [], 0.3)[0])


def _interactive(db, view, screen):
    with ui.key_reader() as read:
        print("\x1b[?1049h\x1b[?25l", end="")
        try:
            frame = ""
            due = time.monotonic() + 1
            while True:
                updated = screen.render(view, shutil.get_terminal_size())
                if updated != frame:
                    print("\x1b[H\x1b[2J" + updated, end="", flush=True)
                    frame = updated
                if _key_ready() and not screen.handle(read(), view):
                    break
                if time.monotonic() >= due:
                    if update := read_view(db, view["sequence"]):
                        view = merge_history(view, update)
                    due = time.monotonic() + 1
        finally:
            print("\x1b[?25h\x1b[?1049l", end="", flush=True)


def run_monitor(
    ws: Workspace, *, web=False, port=8765, open_browser=False, as_json=False, once=False, task_filter=None
) -> int:
    require(not open_browser or web, "Use --open with --web")
    require(not web or not (as_json or once or task_filter), "Use --json, --once and --filter in terminal mode")
    if web:
        from .dashboard import serve_dashboard

        serve_dashboard(ws.root, port, open_browser=open_browser)
        return 0
    execute(ws, "status")
    with connect(ws) as db:
        view = read_view(db)
        assert view is not None
        screen = Screen(query=task_filter or "")
        if as_json:
            view["tasks"] = filter_tasks(view, task_filter)
            print(json.dumps(view, ensure_ascii=False))
            return 0
        if not once and ui.interactive() and os.environ.get("TERM") != "dumb":
            with suppress(ui.NoRawTerminal):
                _interactive(db, view, screen)
                return 0
        print(screen.render(view))
        return 0
