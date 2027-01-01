"""Synthetic, local-only terminal and HTTP transport exercises."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.errors import AtipSpecError
from atipspec.harness import dashboard
from atipspec.harness.memory import remember
from atipspec.harness.monitor import (
    Screen,
    agent_status,
    merge_history,
    read_view,
    run_monitor,
)
from atipspec.harness.service import execute
from atipspec.harness.store import connect, emit
from atipspec.harness.workspace import Workspace
from tests.enterprise_workspace import workspace_temp


class MonitorFixture(unittest.TestCase):
    def setUp(self):
        tmp = workspace_temp()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.ws = Workspace.initialize(self.root)
        (self.root / "component.py").write_text("def calculate(): return 1\n", encoding="utf-8", newline="\n")
        execute(self.ws, "index")

    def snapshot(self):
        with connect(self.ws) as db:
            view = read_view(db)
            assert view is not None
            return view

    def start(self):
        started = execute(
            self.ws, "begin", goal="Edit calculation", files=["file:root:component.py"], client="codex"
        )
        assert isinstance(started, dict)
        return started


class TerminalTests(MonitorFixture):
    def test_idle_uses_only_sequence_and_work_updates(self):
        with connect(self.ws) as db:
            before = read_view(db)
            assert before is not None
            self.assertFalse(before["agents"])
            self.assertFalse(before["tasks"])
            statements = []
            db.set_trace_callback(statements.append)
            self.assertIsNone(read_view(db, after=before["sequence"]))
            self.assertEqual(len([s for s in statements if s.startswith("SELECT")]), 1)
            self.assertTrue(any("max(seq)" in s for s in statements))
            self.start()
            update = read_view(db, after=before["sequence"])
            assert update is not None
            self.assertIn("task.started", [e["topic"] for e in update["history"]])
            self.assertTrue(all(e["seq"] > before["sequence"] for e in update["history"]))
            combined = merge_history(before, update)
            self.assertEqual(combined["history"][0]["id"], before["history"][0]["id"])
            self.assertEqual(combined["tasks"][0]["goal"], "Edit calculation")

    def test_interactive_selection_events_details_keyboard_and_sanitized_output(self):
        self.start()
        execute(self.ws, "begin", goal="Inspect scope", files=["file:root:other.py"])
        view = self.snapshot()
        screen = Screen()
        output = screen.render(view, (140, 30))
        self.assertIn("2 tasks", output)
        narrow = screen.render(view, (80, 24))
        self.assertIn("Edit calculation", narrow)
        self.assertIn("q quit", narrow)
        initial = screen.selected
        self.assertTrue(screen.handle("j", view))
        self.assertNotEqual(initial, screen.selected)
        self.assertTrue(screen.handle("k", view))
        self.assertEqual(initial, screen.selected)
        for key in ["/", *"calculatioq", "\b", "n", "enter"]:
            screen.handle(key, view)
        self.assertEqual(screen.query, "calculation")
        for key, expected in [
            ("f", "component.py"),
            ("e", "task.started"),
            ("v", "No verification"),
            ("enter", "Evidence"),
        ]:
            screen.handle(key, view)
            self.assertIn(expected, screen.render(view, (130, 50)))
        view["tasks"][0]["goal"] = "calculation\x1b[2J"
        self.assertNotIn("\x1b", screen.render(view))
        self.assertFalse(screen.handle("q", view))

    def test_stale_agent_unknown_and_disconnection_persists(self):
        past = {"status": "active", "updated": "2000-01-01T00:00:00Z"}
        self.assertEqual(agent_status(past, {"idle_seconds": 30}), "unknown")
        self.assertEqual(agent_status({**past, "status": "disconnected"}, {}), "disconnected")

    def test_once_json_and_noninteractive_fallback(self):
        started = self.start()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(run_monitor(self.ws, as_json=True, task_filter="codex"), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["tasks"][0]["execution"], started["execution"])
        self.assertIsNone(data["usage"]["tokens"])
        with (
            contextlib.redirect_stdout(io.StringIO()) as text,
            patch("atipspec.ui.interactive", return_value=False),
        ):
            run_monitor(self.ws)
        self.assertIn("Edit calculation", text.getvalue())
        with self.assertRaises(AtipSpecError):
            run_monitor(self.ws, open_browser=True)


class DashboardTests(MonitorFixture):
    def http(self, path, *, method="GET", headers=(), token=None):
        async def receive():
            stream = io.BytesIO()
            reader = asyncio.StreamReader()
            head = [f"{method} {path} HTTP/1.1", "Host: 127.0.0.1:8765", *headers, "", ""]
            reader.feed_data("\r\n".join(head).encode())

            class Writer:
                write = stream.write

                def get_extra_info(self, name):
                    return ("127.0.0.1", 8765)

                async def drain(self):
                    reader.feed_eof()

                def close(self):
                    pass

            async def no_wait(*args):
                pass

            with patch("atipspec.harness.dashboard.asyncio.sleep", new=no_wait):
                await dashboard.handle(self.root, reader, Writer(), token)
            return stream.getvalue().decode()

        return asyncio.run(receive())

    def test_dashboard_requires_the_access_token_printed_with_its_address(self):
        """EP-16 access control: other users and processes of this machine cannot read the state."""
        self.assertTrue(self.http("/events", token="s3cret").startswith("HTTP/1.1 403"))
        self.assertTrue(self.http("/task?id=x", token="s3cret").startswith("HTTP/1.1 403"))
        self.assertTrue(self.http("/?token=wrong", token="s3cret").startswith("HTTP/1.1 403"))
        first = self.http("/?token=s3cret", token="s3cret")
        self.assertTrue(first.startswith("HTTP/1.1 200"))
        self.assertIn("Set-Cookie: atipspec-8765=s3cret; HttpOnly; SameSite=Strict; Path=/", first)
        later = self.http("/app.js", headers=["Cookie: theme=dark; atipspec-8765=s3cret"], token="s3cret")
        self.assertTrue(later.startswith("HTTP/1.1 200"))
        self.assertNotIn("Set-Cookie", later)

    def stream(self, after=None):
        response = self.http("/events", headers=[f"Last-Event-ID: {after}"] if after is not None else [])
        self.assertIn("text/event-stream", response)
        body = json.loads(response.split("data: ")[1].split("\n\n")[0])
        self.assertIn(f"id: {body['sequence']}\n", response)
        return body

    def test_event_replay_same_state_no_duplicate_and_eviction(self):
        first = self.stream()
        cursor = first["sequence"]
        self.assertIn(": heartbeat", self.http(f"/events?after={cursor}"))
        with connect(self.ws) as db:
            emit(db, "task.updated", event_id="pulse", source="fixture", confidence="OBSERVED")
            emit(db, "task.updated", event_id="pulse", source="fixture", confidence="OBSERVED")
            emit(db, "task.updated", event_id="late", at="2000-01-01T00:00:00Z", source="fixture")
        view = self.stream(cursor)
        self.assertEqual([e["id"] for e in view["history"]], ["pulse", "late"])
        self.assertTrue(view["history"][-1]["metrics"]["late"])
        self.assertFalse(view["gap"])
        self.assertTrue(self.stream(view["sequence"] + 1)["gap"])
        with patch("atipspec.harness.monitor.HISTORY", 1):
            self.assertTrue(self.stream(cursor)["gap"])

    def test_graph_filters_and_local_check_receipt(self):
        remember(
            self.ws,
            {
                "id": "orders",
                "state": "current",
                "scope": "workspace",
                "kind": "domain",
                "text": "Orders",
                "links": [{"type": "uses", "to": "file:root:component.py"}],
            },
        )
        execute(self.ws, "index")
        query = {"domain": ["mem:orders"], "repo": ["root"]}
        matches = dashboard.query(self.root, "/search", query)
        assert isinstance(matches, list)
        hit = matches[0]
        assert isinstance(hit, dict)
        self.assertEqual(hit["id"], "file:root:component.py")
        graph = dashboard.query(self.root, "/graph", {"id": ["file:root:component.py"], "direction": ["in"]})
        assert isinstance(graph, dict)
        self.assertIn("mem:orders", {e["source"] for e in graph["edges"] if isinstance(e, dict)})
        proof = execute(self.ws, "verify")
        assert isinstance(proof, dict)
        view = self.stream()
        self.assertEqual(view["domains"][0]["id"], "mem:orders")
        self.assertIn("evidence:" + proof["id"], {row["id"] for row in view["receipts"]})
        self.assertIn("SKIPPED", self.http("/evidence?id=" + proof["id"]))
        self.assertIn("400 Bad Request", self.http("/evidence?id=../x"))

    def test_transport_boundaries_and_offline_assets(self):
        self.assertIn("400 Bad Request", self.http("/events?after=-1"))
        self.assertIn("400 Bad Request", self.http("/events", headers=["Origin: https://example.invalid"]))
        self.assertIn("400 Bad Request", self.http("/events", headers=["Sec-Fetch-Site: cross-site"]))
        self.assertIn("400 Bad Request", self.http("/events", method="POST"))
        self.assertIn("400 Bad Request", self.http("/../pyproject.toml"))
        self.assertIn("Content-Security-Policy: default-src 'self'", self.http("/"))
        self.assertNotIn("https://", self.http("/"))
        js = self.http("/app.js")
        for name in (
            "Overview",
            "Live activity",
            "Execution flow",
            "Knowledge explorer",
            "Reviews",
            "Quality",
            "Usage",
        ):
            self.assertIn(name, js)
        self.assertNotIn(".innerHTML", js)

    def test_web_mode_uses_loopback_and_optional_open_flag(self):
        with patch("atipspec.harness.dashboard.serve_dashboard") as server:
            run_monitor(self.ws, web=True, port=9022)
            server.assert_called_once_with(self.root, 9022, open_browser=False)
            run_monitor(self.ws, web=True, port=9022, open_browser=True)
            server.assert_called_with(self.root, 9022, open_browser=True)


@unittest.skipUnless(os.name == "posix", "a pseudo-terminal is POSIX only")
class RealTerminalTests(unittest.TestCase):
    """AT-47 and AT-48 through the real `atipspec monitor` process, not internal render calls."""

    def setUp(self):
        import tempfile

        from atipspec.harness.workspace import Workspace

        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        Workspace.initialize(self.root)
        self.env = {**os.environ, "TERM": "xterm-256color", "COLUMNS": "120", "LINES": "40"}

    def tearDown(self):
        self.folder.cleanup()

    def monitor(self, *args, keys=b"", env=None, tty=True):
        import pty
        import select
        import subprocess
        import sys
        import time

        command = [sys.executable, "-B", "-m", "atipspec", "monitor", "--root", str(self.root), *args]
        if not tty:
            done = subprocess.run(command, env=env or self.env, capture_output=True, timeout=30, check=False)
            return done.returncode, done.stdout.decode("utf-8", "replace")
        leader, follower = pty.openpty()
        proc = subprocess.Popen(command, stdin=follower, stdout=follower, stderr=follower, env=env or self.env)
        os.close(follower)
        output = b""
        deadline = time.monotonic() + 20
        sent = False
        while time.monotonic() < deadline:
            ready, _, _ = select.select([leader], [], [], 0.2)
            if ready:
                try:
                    output += os.read(leader, 65536)
                except OSError:
                    break
            if not sent and b"\x1b[?1049h" in output:
                time.sleep(0.5)
                for key in keys:
                    os.write(leader, bytes([key]))
                    time.sleep(0.3)
                sent = True
            if proc.poll() is not None:
                break
        if proc.poll() is None:
            proc.kill()
        # What the monitor wrote just before exiting (its last frames and the screen restore) can
        # still be in the terminal: read it to the end. Linux returns it in parts of about 4 KB and
        # then EIO; stopping at the exit lost it there.
        while select.select([leader], [], [], 2)[0]:
            try:
                chunk = os.read(leader, 65536)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
        os.close(leader)
        return proc.wait(timeout=5), output.decode("utf-8", "replace")

    def test_interactive_monitor_runs_in_a_real_terminal_and_quits(self):
        from atipspec.harness.service import execute
        from atipspec.harness.workspace import Workspace

        (self.root / "notes.py").write_text("x = 1\n", encoding="utf-8")
        ws = Workspace.load(self.root)
        execute(ws, "index")
        execute(ws, "begin", goal="Tidy the notes", files=["file:root:notes.py"])
        code, output = self.monitor(keys=b"jeq")
        self.assertEqual(code, 0, output[-500:])
        self.assertIn("\x1b[?1049h", output)  # alternate screen opened
        self.assertIn("\x1b[?1049l", output)  # and restored on quit
        self.assertIn("Tidy the notes", output)

    def test_once_and_dumb_terminals_never_take_over_the_screen(self):
        for args, env in ((("--once",), None), ((), {**self.env, "TERM": "dumb"})):
            with self.subTest(args=args, term=(env or self.env)["TERM"]):
                code, output = self.monitor(*args, env=env, keys=b"q")
                self.assertEqual(code, 0, output[-300:])
                self.assertIn("AtipSpec  /", output)  # the screen was read, so the next line means something
                self.assertNotIn("\x1b[?1049h", output)
        code, output = self.monitor("--json", "--filter", "nothing-matches", tty=False)
        self.assertEqual(code, 0)
        data = json.loads(output)
        self.assertEqual(data["tasks"], [])
        self.assertIsNone(data["usage"]["tokens"])  # unknown, never zero
