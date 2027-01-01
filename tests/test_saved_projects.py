"""Projects as earlier versions left them, opened with the code of now: nothing that people wrote or decided is lost, what is read
otherwise is read again, and the work goes on. scripts/save_project.py makes them; one is saved for each version that is published."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from atipspec import __version__
from atipspec.cli import main
from atipspec.harness import clients, integrations, pieces, store
from atipspec.harness.hooks import handle_hook
from atipspec.harness.integrations import setup_project
from atipspec.harness.records import unseal
from atipspec.harness.service import execute
from atipspec.harness.workspace import Workspace
from tests.helpers import passing
from tests.test_state_copy import rows

SAVED = Path(__file__).resolve().parent / "projects"
DAILY = sorted(path.name.removesuffix(".tar.gz") for path in SAVED.glob("*.tar.gz") if not path.name.endswith("-guided.tar.gz"))
MARKERS = ("CLAUDECODE", "AI_AGENT", "CODEX_THREAD_ID", "CODEX_SANDBOX", "CLAUDE_CODE_SESSION_ID")


class Saved(unittest.TestCase):
    def open(self, name):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        place = Path(folder.name).resolve()
        with tarfile.open(SAVED / f"{name}.tar.gz") as tar:
            tar.extractall(place, filter="data")
        self.root = place / "shop"
        detected = clients.Detection(True, "9.9.9", clients.State.SUPPORTED)
        for change in (patch.object(integrations, "detect", return_value=detected), patch.object(shutil, "which", side_effect=self.which),
                       patch.object(integrations, "portable_executable", return_value="atipspec"), patch.object(integrations, "executable", return_value="atipspec")):
            change.start()
            self.addCleanup(change.stop)
        self.ws = Workspace.load(self.root)
        return self.root

    real = staticmethod(shutil.which)

    def which(self, name, *args, **kwargs):
        return f"/opt/bin/{name}" if name in ("claude", "codex") else self.real(name, *args, **kwargs)

    def cli(self, *argv):
        out = io.StringIO()
        with patch.object(Path, "cwd", return_value=self.root), patch.dict(os.environ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            for marker in MARKERS:
                os.environ.pop(marker, None)
            code = main(list(argv))
        return code, out.getvalue()

    def init(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(setup_project(self.root), 0, out.getvalue())
        return out.getvalue()

    def hook(self, event, session, **fields):
        return handle_hook(self.ws, "claude", {"session_id": session, "hook_event_name": event, "cwd": str(self.root),
                                               "permission_mode": "default", **fields})

    def text(self, name):
        return (self.root / name).read_text(encoding="utf-8")


class EachDailyProject(Saved):
    def each(self):
        self.assertTrue(DAILY)
        for name in DAILY:
            with self.subTest(name):
                yield self.open(name)
            self.doCleanups()

    def test_nothing_that_was_decided_or_recorded_is_lost(self):
        for root in self.each():
            before = rows(root / store.STATE)
            sealed = {path.name: path.read_bytes() for path in (root / ".atipspec/state/records").rglob("*.json")}
            with closing(sqlite3.connect(f"file:{root / store.INDEX}?mode=ro&immutable=1", uri=True)) as db:
                loose = dict(db.execute(f"SELECT key,value FROM meta WHERE {store.OTHERS}")) or dict(rows_kept(root))
            tasks = {task["id"]: (task["status"], task["goal"]) for task in execute(self.ws, "tasks")}
            self.assertEqual(sorted(status for status, _ in tasks.values()), ["completed", "in_progress", "interrupted"])
            self.assertEqual(rows(root / store.STATE), before)
            self.assertEqual({path.name: path.read_bytes() for path in (root / ".atipspec/state/records").rglob("*.json")}, sealed)
            with store.connect(self.ws) as db:
                self.assertEqual(dict(tuple(row) for row in db.execute("SELECT key,value FROM state.kept")), loose)
                self.assertIn("loose_calls", loose)
                evidence, = [key for key, (status, _) in tasks.items() if status == "completed"]
                record = unseal(self.ws, "evidence", execute(self.ws, "show", key=evidence)["evidence"])
            self.assertEqual(record["result"], "passed")
            decision, = execute(self.ws, "approvals")
            self.assertEqual(decision["decision"], "approved")
            with closing(sqlite3.connect(root / store.STATE)) as db:
                schema = db.execute("PRAGMA user_version").fetchone()[0]
            self.assertEqual((schema, len(store.copies(self.ws)) <= 1), (len(store.STATE_MIGRATIONS), True))

    def test_what_this_version_reads_otherwise_is_read_again_and_by_itself(self):
        for _ in self.each():
            text = self.cli("search", "serve")[1]
            self.assertIn("web/queue.mjs:1", text)  # 0.5.0rc1 and rc2 did not read .mjs, and rc3 not in a project like this one
            self.assertIn("web/page.mjs", text)
            index = execute(self.ws, "index")
            self.assertEqual((index["issues"], index["added"]), ([], []))
            with store.connect(self.ws) as db:
                kinds = {row[0] for row in db.execute("SELECT id FROM nodes WHERE id GLOB 'mem:*'")}
            self.assertEqual(kinds, {f"mem:{path.stem}" for path in (self.root / ".atipspec/memory").glob("*.json")})
            self.assertLessEqual({"mem:identity", "mem:guarded"}, kinds)

    def test_one_command_brings_its_files_up_to_date_and_keeps_those_of_people(self):
        for recorded in (True, False):  # and in the clone of a teammate, that has no record of who wrote them
            for root in self.each():
                if not recorded:
                    for name in ("state", "state.db", "index.db"):
                        path = root / ".atipspec" / name
                        shutil.rmtree(path) if path.is_dir() else path.unlink()
                settings = json.loads(self.text(".claude/settings.json"))
                said = self.hook("SessionStart", "new", source="startup")["hookSpecificOutput"]["additionalContext"]
                current = pieces.found(integrations.INSTRUCTIONS, "workspace")[0][2]
                behind = pieces.found(self.text("CLAUDE.md"), "workspace")[0][2] != current
                self.assertEqual("instructions of an earlier AtipSpec" in said, bool(integrations.behind(self.ws, "claude")[0]))
                self.assertTrue(not behind or "CLAUDE.md" in said)
                said = self.init()
                page = self.text("CLAUDE.md")
                self.assertTrue(page.startswith("# Our rules\n\nSpeak plainly.\n") and page.endswith("\nAnd be brief.\n"), page)
                self.assertEqual(pieces.found(page, "workspace")[0][2], current)
                self.assertEqual(pieces.found(self.text(".claude/skills/atipspec-work/SKILL.md"), "skill")[0][2],
                                 pieces.found(integrations.daily_skill(), "skill")[0][2])
                self.assertIn("One more rule of ours", self.text(".agents/skills/atipspec-work/SKILL.md"))
                self.assertIn(".agents/skills/atipspec-work/SKILL.md is not as AtipSpec writes it: kept", said)
                now = json.loads(self.text(".claude/settings.json"))
                self.assertEqual((now["model"], now["permissions"]["allow"]), ("opus", settings["permissions"]["allow"]))
                self.assertIn("Read(private/**)", now["permissions"]["deny"])
                self.assertEqual(set(now["hooks"]), set(integrations.EVENTS["claude"]))
                self.assertEqual(integrations.behind(self.ws, "claude"), ([], None))
                self.assertNotIn("earlier AtipSpec", str(self.hook("SessionStart", "newer", source="startup")))
                self.assertIn("Nothing changed", self.init())

    def test_the_work_that_was_half_done_goes_on_and_ends(self):
        for root in self.each():
            self.init()
            paused, = [t for t in execute(self.ws, "tasks") if t["status"] == "interrupted"]
            self.hook("SessionStart", "later", source="startup")
            text = str(self.cli("resume", paused["id"], "--client", "claude", "--session", "later"))
            self.assertIn("The fee is of three a day", text)
            self.assertIn("change the test", text)
            self.edit("later", "tests/test_fees.py", "from fees import fee\n\n\ndef test_fee():\n    assert fee(2) == 6\n")
            code, text = self.cli("finish", paused["id"], "--report", passing(root))
            task = execute(self.ws, "show", key=paused["id"])
            names = {check["name"]: check["status"] for check in task["checks"]}
            self.assertNotIn("FAILED", names.values(), text)
            self.assertIn("change the test", text if code == 0 else str(task["pending"]))

    def edit(self, session, path, text):
        call = {"tool_name": "Edit", "tool_input": {"file_path": path, "new_string": text}, "tool_use_id": f"toolu_{session}_{path}"}
        reply = self.hook("PreToolUse", session, **call)
        self.assertNotIn("permissionDecision", reply.get("hookSpecificOutput", {}), reply)
        (self.root / path).write_text(text, encoding="utf-8")
        self.hook("PostToolUse", session, **call)

    def test_no_schema_of_the_state_changes_without_a_saved_project_of_the_one_before(self):
        """The next change of what is kept has to be tried on a project that has it: this fails until somebody saves one."""
        schemas = set()
        for root in self.each():
            with closing(sqlite3.connect(f"file:{root / store.STATE}?mode=ro&immutable=1", uri=True)) as db:
                schemas.add(db.execute("PRAGMA user_version").fetchone()[0])
        published = set(range(2, len(store.STATE_MIGRATIONS)))
        self.assertLessEqual(published, schemas)
        self.assertLess(max(map(pieces.order, DAILY)), pieces.order(__version__) if __version__ not in DAILY else (99,))


def rows_kept(root):
    with closing(sqlite3.connect(f"file:{root / store.STATE}?mode=ro&immutable=1", uri=True)) as db, contextlib.suppress(sqlite3.Error):
        return db.execute("SELECT key,value FROM kept").fetchall()
    return []


class TheGuidedProject(Saved):
    def test_one_of_0_3_1_opens_says_what_to_do_and_loses_nothing(self):
        root = self.open_guided()
        before = {p: (root / p).read_bytes() for p in (".atipspec/config.yaml", ".atipspec/deliveries/fees-one/spec.md")}
        code, text = self.cli("status")
        self.assertEqual(code, 0, text)
        self.assertIn("fees-one", text)
        code, text = self.cli("audit")
        self.assertIn("atipspec install --update", text)
        self.assertEqual(self.cli("install", "--update")[0], 0)
        self.assertNotIn("install --update", self.cli("audit")[1])
        self.assertEqual({p: (root / p).read_bytes() for p in before}, before)

    def test_a_guarantee_that_is_gone_is_never_dropped_in_silence(self):
        root = self.open_guided()
        config = root / ".atipspec/config.yaml"
        config.write_text(config.read_text(encoding="utf-8") + "trust: required\n", encoding="utf-8")
        code, text = self.cli("deliver", "fees-one")
        self.assertNotEqual(code, 0)
        self.assertIn("trust", text)

    def open_guided(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with tarfile.open(SAVED / "0.3.1-guided.tar.gz") as tar:
            tar.extractall(folder.name, filter="data")
        self.root = Path(folder.name).resolve() / "shop"
        return self.root


class WhatIsSaved(unittest.TestCase):
    def test_it_names_nobody(self):
        """They are published with the code: the only person in them is invented."""
        for path in SAVED.glob("*.tar.gz"):
            with tarfile.open(path) as tar:
                for member in tar:
                    self.assertEqual((member.uid, member.gid, member.uname, member.gname), (0, 0, "", ""))
                    data = tar.extractfile(member).read() if member.isfile() else b""
                    self.assertNotRegex(data, rb"/(?:Users|home|private|var/folders)/|[\w.]+@(?!example\.com)[\w-]+\.(?:com|es|org)\b", f"{path.name}: {member.name}")


if __name__ == "__main__":
    unittest.main()
