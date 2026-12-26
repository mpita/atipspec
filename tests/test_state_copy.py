"""What cannot be made again is kept apart from the index, copied before it is updated, and can be put back."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from atipspec.errors import AtipSpecError
from atipspec.harness import cli, store
from atipspec.harness.store import INDEX, STATE, connect, copies, get, restore_state
from tests.test_change_of_mind import Conversation

ROOT = Path(__file__).resolve().parent.parent


def rows(path):
    """Everything a state holds, but what this version added empty."""
    with closing(sqlite3.connect(path)) as db:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*' AND name!='kept'")]
        return {name: sorted(map(repr, db.execute(f"SELECT * FROM {name}"))) for name in names}


def as_before(root):
    """The databases as 0.5.0rc3 left them: its schema, and what only happened here inside the index."""
    with closing(sqlite3.connect(root / STATE)) as state, closing(sqlite3.connect(root / INDEX)) as index:
        kept = state.execute("SELECT key,value FROM kept").fetchall()
        with state, index:
            index.executemany("INSERT INTO meta VALUES(?,?)", kept)
            state.execute("DROP TABLE kept")
            state.execute("PRAGMA user_version=2")
    return dict(kept)


class Work(Conversation):
    def lived(self):
        """A project with tasks, decisions, evidence, memory and a command without a task."""
        self.write("guard.py", "def f(user):\n    return user.is_admin\n")
        self.committed("migrations/001.sql", "SELECT 1;\n")
        self.write(".atipspec/memory/rule.json", json.dumps({"id": "rule", "kind": "decision", "state": "current", "text": "Why", "scope": "workspace"}))
        self.prompt("Change the database")
        self.assertIsNone(self.edit("migrations/001.sql", "SELECT 2;\n"))
        self.agent("finish")
        self.assertEqual(self.agent("approve", yes=True)[0], 0)
        self.assertEqual(self.agent("finish")[0], 0)
        self.prompt("And something else")
        self.assertIsNone(self.edit("notes.txt", "one\n"))
        self.agent("checkpoint", "--pending", "the rest")


class Update(Work):
    def test_nothing_is_lost_and_a_copy_stays(self):
        self.lived()
        with connect(self.ws) as db, store.transaction(db, write=True):
            store.put(db, "downloads", [["claude", "s", "r", "x.sh"]])
        kept = as_before(self.root)
        before, sealed = rows(self.root / STATE), {p.name: p.read_bytes() for p in (self.root / ".atipspec/state/records").rglob("*.json")}
        self.assertGreater(len(before["tasks"]), 1)
        self.assertGreater(len(before["approvals"]), 0)
        self.assertEqual(copies(self.ws), [])
        with connect(self.ws) as db:
            self.assertEqual(get(db, "downloads"), [["claude", "s", "r", "x.sh"]])
            self.assertEqual(db.execute(f"SELECT count(*) FROM main.meta WHERE {store.OTHERS}").fetchone()[0], 0)
            self.assertEqual({r[0]: r[1] for r in db.execute("SELECT key,value FROM state.kept")}, kept)
        self.assertEqual(rows(self.root / STATE), before)
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / ".atipspec/state/records").rglob("*.json")}, sealed)
        copy, = copies(self.ws)
        self.assertEqual((copy["schema"], copy["tasks"]), (2, len(before["tasks"])))
        path = self.root / store.COPIES / copy["copy"]
        self.assertEqual(rows(path), before)
        if os.name == "posix":
            self.assertEqual(path.stat().st_mode & 0o77, 0)
        self.assertEqual(self.git("status", "--porcelain", "--", ".atipspec/state").strip(), "")
        with connect(self.ws):
            self.assertEqual(len(copies(self.ws)), 1)  # once

    def test_a_process_killed_at_any_step_leaves_a_project_that_works(self):
        self.lived()
        as_before(self.root)
        before = rows(self.root / STATE)
        script = ("import os,signal,sys\nfrom pathlib import Path\nfrom atipspec.harness import store\nfrom atipspec.harness.workspace import Workspace\n"
                  "real=getattr(store, sys.argv[2])\n"
                  "def stop(*a,**k):\n    done=real(*a,**k) if sys.argv[3]=='after' else None\n    os.kill(os.getpid(), signal.SIGKILL if hasattr(signal,'SIGKILL') else signal.SIGTERM)\n"
                  "setattr(store, sys.argv[2], stop)\n"
                  "with store.connect(Workspace.load(Path(sys.argv[1]))) as db: pass\n")
        for step in ("copy_state", "migrate_state", "migrate", "_counts"):
            for when in ("before", "after"):
                with self.subTest(step, when=when):
                    done = subprocess.run([sys.executable, "-c", script, str(self.root), step, when], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
                    self.assertNotEqual(done.returncode, 0)
                    self.assertEqual(rows(self.root / STATE), before)
        with connect(self.ws) as db:
            self.assertEqual(db.execute("PRAGMA state.user_version").fetchone()[0], len(store.STATE_MIGRATIONS))
        self.assertEqual(rows(self.root / STATE), before)
        self.assertEqual(self.said("tasks").count("\n") > 0, True)

    def test_without_room_for_a_copy_nothing_is_touched(self):
        self.lived()
        as_before(self.root)
        before = rows(self.root / STATE)
        with patch.object(store, "_counts", side_effect=sqlite3.OperationalError("disk full")), self.assertRaisesRegex(AtipSpecError, "Nothing was changed"):
            self.command("tasks")
        self.assertEqual((rows(self.root / STATE), copies(self.ws)), (before, []))
        with closing(sqlite3.connect(self.root / STATE)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)

    def test_several_sessions_at_once_update_it_once(self):
        self.lived()
        as_before(self.root)
        before = rows(self.root / STATE)
        line = "import sys\nfrom pathlib import Path\nfrom atipspec.harness.service import execute\nfrom atipspec.harness.workspace import Workspace\nprint(len(execute(Workspace.load(Path(sys.argv[1])), 'tasks')))"
        running = [subprocess.Popen([sys.executable, "-c", line, str(self.root)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8") for _ in range(6)]
        said = [process.communicate(timeout=60) for process in running]
        self.assertEqual({out.strip() for out, _ in said}, {str(len(before["tasks"]))}, said)
        self.assertEqual(len(copies(self.ws)), 1)
        self.assertEqual(rows(self.root / STATE), before)


class Restore(Work):
    def restore(self, *name, person=True):
        out = io.StringIO()
        with patch.object(cli, "agent_marker", return_value=None if person else "CLAUDECODE"), patch("sys.stdin.isatty", return_value=person, create=True), \
                contextlib.redirect_stdout(out):
            from atipspec.cli import main

            code = main(["workspace", "--root", str(self.root), "restore", *name])
        return code, out.getvalue()

    def test_a_copy_goes_back_and_an_earlier_version_can_read_it(self):
        self.lived()
        as_before(self.root)
        before = rows(self.root / STATE)
        self.command("tasks")
        self.prompt("One more")
        self.assertIsNone(self.edit("later.txt", "x\n", "claude-2"))
        copy, = copies(self.ws)
        self.assertIn(copy["copy"], self.restore()[1])
        done = restore_state(self.ws, copy["copy"])
        self.assertEqual(rows(self.root / STATE), before)
        with closing(sqlite3.connect(self.root / STATE)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
        self.assertTrue(done["before"])  # and what there was is not lost either
        restore_state(self.ws, Path(done["before"]).name)
        self.assertIn("later.txt", json.dumps(self.command("tasks")))

    def test_what_was_in_the_index_goes_back_with_it(self):
        """The earlier version looks for it there, and so does this one when it updates again."""
        self.lived()
        with connect(self.ws) as db, store.transaction(db, write=True):
            store.put(db, "downloads", [["claude", "s", "r", "x.sh"]])
        kept = as_before(self.root)
        self.command("tasks")
        copy, = copies(self.ws)
        restore_state(self.ws, copy["copy"])
        with closing(sqlite3.connect(self.root / INDEX)) as db:
            self.assertEqual(dict(db.execute(f"SELECT key,value FROM meta WHERE {store.OTHERS}")), kept)
        with connect(self.ws) as db:
            self.assertEqual(get(db, "downloads"), [["claude", "s", "r", "x.sh"]])
            self.assertEqual({r[0]: r[1] for r in db.execute("SELECT key,value FROM state.kept")}, kept)

    def test_while_another_session_works_it_says_so_and_changes_nothing(self):
        """It waited for ever."""
        self.lived()
        copy, before = store.copy_state(self.ws), rows(self.root / STATE)
        with closing(sqlite3.connect(self.root / STATE, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            with patch.object(store, "RESTORING", 0.2), self.assertRaisesRegex(AtipSpecError, "Another session.*Nothing was changed"):
                restore_state(self.ws, copy.name)
            other.execute("ROLLBACK")
        self.assertEqual(rows(self.root / STATE), before)
        self.assertEqual(restore_state(self.ws, copy.name)["restored"], copy.name)

    def test_what_is_written_while_it_is_copied_is_in_the_copy(self):
        self.lived()
        copy, real, wrote = store.copy_state(self.ws), store.copy_state, []

        def and_then(ws, why="before-update"):
            done = real(ws, why)
            if not wrote:  # another session, just after
                wrote.append(True)
                with connect(ws) as db, store.transaction(db, write=True):
                    store.emit(db, "decision.made", event_id="meanwhile")
            return done

        with patch.object(store, "copy_state", and_then):
            before = restore_state(self.ws, copy.name)["before"]
        with closing(sqlite3.connect(self.root / before)) as db:
            self.assertTrue(db.execute("SELECT 1 FROM events WHERE id='meanwhile'").fetchone())

    def test_a_damaged_state_is_set_aside(self):
        self.lived()
        as_before(self.root)
        tasks = self.command("tasks")
        copy, = copies(self.ws)
        for sidecar in (STATE + "-wal", STATE + "-shm"):
            (self.root / sidecar).unlink(missing_ok=True)
        (self.root / STATE).write_bytes(b"this is no database any more" * 1000)
        with self.assertRaisesRegex(AtipSpecError, "atipspec workspace restore"):
            self.command("tasks")
        restore_state(self.ws, copy["copy"])
        self.assertEqual([t["id"] for t in self.command("tasks")], [t["id"] for t in tasks])
        self.assertTrue(list((self.root / ".atipspec/tmp").glob("damaged-state-*/state.db")))

    def test_only_a_person_and_only_a_good_copy(self):
        self.lived()
        with self.assertRaisesRegex(AtipSpecError, "no copy|lists them"):
            restore_state(self.ws, "../state.db")
        folder = self.root / store.COPIES
        folder.mkdir(parents=True)
        (folder / "bad.db").write_bytes(b"not a database, but long enough to look like one")
        before = rows(self.root / STATE)
        with self.assertRaisesRegex(AtipSpecError, "cannot be used"):
            restore_state(self.ws, "bad.db")
        self.assertIn("bad.db", self.restore()[1])
        with self.assertRaises((AtipSpecError, SystemExit)):
            if self.restore("bad.db", person=False)[0]:
                raise SystemExit(1)
        self.assertEqual(rows(self.root / STATE), before)
        self.assertIsNotNone(self.do("atipspec workspace restore bad.db"))  # the assistant is stopped before


class TheIndexCanGo(Work):
    def test_a_weakened_test_is_told_although_the_index_was_deleted_meanwhile(self):
        """The reference says that it can be deleted at any time."""
        said = {}
        for deleted in (False, True):
            self.setUp()
            strong = "def test_fee():\n    assert fee(2) == 4\n    assert fee(5) == 10\n"
            self.write("tests/test_fees.py", strong)
            self.committed("fees.py", "def fee(n):\n    return n * 2\n")
            self.write("tests/test_fees.py", strong + "    assert fee(7) == 14\n")  # the person adds one, without a commit
            self.command("index")
            self.prompt("Adjust the fee")

            def weaken(gone=deleted):
                self.write("tests/test_fees.py", strong)
                for name in (INDEX, INDEX + "-wal", INDEX + "-shm") if gone else ():
                    (self.root / name).unlink(missing_ok=True)

            self.do("python3 clean.py", weaken)
            self.edit("fees.py", "def fee(n):\n    return n + n\n")
            self.agent("finish")
            said[deleted] = sorted((c["name"], c["status"]) for c in self.current()["checks"] if c.get("required") and c["status"] != "PASSED")
        self.assertIn(("test strength", "BLOCKED"), said[False])
        self.assertEqual(said[True], said[False])

    def test_one_of_another_version_is_made_again_and_what_may_hold_tasks_is_kept(self):
        self.lived()
        tasks = [t["id"] for t in self.command("tasks")]
        for version, kept in ((99, 0), (3, 1)):  # a later one, and one of a development build that was never published
            with closing(sqlite3.connect(self.root / INDEX)) as db:
                db.execute(f"PRAGMA user_version={version}")
            self.assertEqual([t["id"] for t in self.command("tasks")], tasks)
            self.command("index")
            self.assertEqual(len(list((self.root / ".atipspec/tmp").glob("earlier-index-*/index.db"))), kept)

    def test_a_state_of_a_later_version_says_what_to_do(self):
        self.lived()
        with closing(sqlite3.connect(self.root / STATE)) as db:
            db.execute("PRAGMA user_version=99")
        with self.assertRaisesRegex(AtipSpecError, "later AtipSpec already worked here.*uv tool install --upgrade.*workspace restore"):
            self.command("tasks")
        self.assertIn("later AtipSpec already worked here", self.do("npm test"))

    def test_who_adds_something_to_keep_loses_nothing(self):
        with connect(self.ws) as db, store.transaction(db, write=True):
            store.put(db, "something nobody declared", 1)
        for name in (INDEX, INDEX + "-wal", INDEX + "-shm"):
            (self.root / name).unlink(missing_ok=True)
        with connect(self.ws) as db:
            self.assertEqual(get(db, "something nobody declared"), 1)


if __name__ == "__main__":
    unittest.main()
