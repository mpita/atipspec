"""An index is read again when this version reads files otherwise, never for anything else, and without stopping anybody."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec import __version__
from atipspec.harness import access, extract, graph, index, modules, openapi, policy, reading, render, service, store
from atipspec.harness.service import execute
from atipspec.harness.store import connect, get, transaction
from atipspec.harness.workspace import Workspace

ROOT = Path(__file__).resolve().parent.parent
API = 'openapi: 3.0.3\ninfo: {title: t, version: "1"}\npaths:\n  /loans:\n    get:\n      operationId: listLoans\n      responses: {"200": {description: ok}}\n'
FILES = {
    "auth/check.py": "import os\nfrom b import c\n\n\nclass A:\n    @only_admin\n    def f(self, user, *, n=1):\n        if not user.is_admin:\n"
                     "            raise PermissionError(f'no {n}')\n        return [c(x) for x in range(n)]\n",
    "b.mjs": "import { x } from './c.mjs'\nexport function b(user) { if (!user.isAdmin) throw 1; return x() }\n",
    "c.ts": "export const x = (a: number) => a\nexport class K { go() { return x(1) } }\n",
    "view.vue": "<template><a v-if=\"user.isAdmin\">x</a></template>\n",
    "main.go": "package p\n\nfunc F() bool { return user.IsAdmin }\n",
    "nginx.conf": "location /admin { deny all; }\n",
    "openapi.json": json.dumps({"openapi": "3.1.0", "info": {"title": "t", "version": "1"}, "paths": {"/a": {"post": {
        "parameters": [{"name": "q", "in": "query", "schema": {"$ref": "#/components/schemas/Q"}}],
        "responses": {"200": {"description": "ok", "content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}}}}}}},
        "components": {"schemas": {"Q": {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}}}}),
    "api.yaml": API,
    "policies/refund.py": "def refund(role):\n    return role == 'admin'\n",
    "broken.py": "def (:\n",
    ".atipspec/specs/loans.md": "---\ncapability: loans\n---\n\n# Loans\n\n## Requirements\n\n### REQ-001: Fee\n\n- AC-001: when a loan has 2 days, "
                                "the system shall charge 4\n  - Test: tests/test_loans.py::test_fee\n  - Code: c.ts#x\n",
    ".atipspec/decisions/one.md": "---\ntitle: One\nstatus: accepted\naffects: [loans]\n---\n\nWhy.\n",
    ".atipspec/memory/rule.json": json.dumps({"id": "rule", "kind": "policy", "state": "current", "text": "t", "scope": "workspace",
                                              "rules": [{"level": "HIGH", "path": "infra/**", "factor": "security"}]}),
    ".atipspec/memory/api.json": json.dumps({"id": "api", "kind": "contract", "state": "current", "text": "t", "scope": "workspace",
                                             "provider": "root", "exports": {"GET /loans": "x"}, "requires": {"root": {"GET /loans": "x"}},
                                             "source": "openapi.json", "links": [{"type": "about", "to": "file:root:c.ts"}]}),
}


class Reading(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.ws = Workspace.initialize(self.root)
        index.reads.cache_clear()
        self.addCleanup(index.reads.cache_clear)

    def write(self, files):
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def read(self):
        """How many files the next refresh reads, as another process would do it."""
        index.reads.cache_clear()
        with patch.object(index, "_enter", wraps=index._enter) as entered, patch.object(index, "reads", lambda of=self.mark(): of), \
                connect(self.ws) as db:
            index.refresh(db, self.ws)
        return entered.call_count

    @staticmethod
    def mark():
        return reading.mark(ENTER, index._content, graph.Graph)


ENTER, REST = index._enter, index.REST


class WhenItIsReadAgain(Reading):
    def setUp(self):
        super().setUp()
        self.write(FILES)
        self.assertEqual(self.read(), len(FILES))

    def test_nothing_changed(self):
        self.assertEqual(self.read(), 0)

    def test_another_version_that_reads_the_same_reads_nothing(self):
        with patch.object(index, "__version__", "99.0"), patch.object(render, "VIEWS", {}, create=True), \
                patch.object(graph, "search", lambda *_: "other words"), patch.object(policy, "GOAL_HINTS", {}):
            self.assertEqual(self.read(), 0)

    def test_a_program_with_other_texts_and_another_number_has_the_same_mark(self):
        """The whole program is copied and changed, as an update does, so that nothing in it is left out by how it is tried."""
        def of(changes):
            with tempfile.TemporaryDirectory() as folder:
                shutil.copytree(ROOT / "atipspec", Path(folder) / "atipspec", ignore=shutil.ignore_patterns("__pycache__"))
                for name, old, new in changes:
                    path = Path(folder) / "atipspec" / name
                    text = path.read_text(encoding="utf-8")
                    self.assertIn(old, text)
                    path.write_text(text.replace(old, new), encoding="utf-8")
                return subprocess.run([sys.executable, "-P", "-c", "from atipspec.harness import index; print(index.reads())"], cwd=folder,
                                      env={**os.environ, "PYTHONPATH": folder, "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True,
                                      encoding="utf-8", check=True).stdout

        now = of([])
        self.assertEqual(of([("__init__.py", __version__, "99.0.0"), ("harness/render.py", "left to verify", "to do"),
                             ("harness/approvals.py", "Do you allow it?", "May it?"), ("harness/index.py", '"""Incremental,', '"""New,'),
                             ("harness/extract.py", '"""Static extraction only.', '"""Only static.')]), now)
        self.assertNotEqual(of([("harness/graph.py", '".mjs", ', "")]), now)

    def test_what_says_the_index_is_worked_out_again_by_another_version(self):
        with patch.object(index, "__version__", "99.0"), patch.object(index, "diagnostics", return_value=["something new"]):
            self.assertEqual(self.read(), 0)
            with connect(self.ws) as db:
                self.assertEqual(get(db, "issues"), ["something new"])

    def test_each_way_of_reading_otherwise(self):
        def other(*_):
            return None

        less = {suffix: read for suffix, read in extract.EXTRACTORS.items() if suffix != ".mjs"}
        for name, change in {
            "one more suffix": patch.dict(index.EXTRACTORS, {".kt": extract.python}),
            "one less": patch.dict(index.EXTRACTORS, less, clear=True),
            "a function deep inside": patch.object(extract, "_closes", other),
            "a pattern": patch.object(access, "HINT", access.PLACES and __import__("re").compile("x")),
            "a limit": patch.object(openapi, "MAX_DEPTH", 1),
            "how large a file can be": patch.object(index, "MAX_PARSE", 3_000_000),
            "what a rule can say": patch.dict(policy.FACTORS, {"new": "HIGH"}),
            "how it is written": patch.object(graph.Graph, "node", other),
            "what an import can name": patch.object(modules, "SUFFIXES", (".ts",)),
            "where it is looked for": patch.object(modules.Files, "_first", other),
        }.items():
            with self.subTest(name):
                before = self.mark()
                with change:
                    self.assertNotEqual(self.mark(), before)
                self.assertEqual(self.mark(), before)

    def test_python_or_the_reader_of_yaml_change(self):
        there = importlib.util.find_spec("yaml")  # it is optional: whether it is installed here or not, the other way is another mark
        for change in (patch.object(sys, "version_info", (3, 99)), patch("importlib.util.find_spec", return_value=None if there else object())):
            with change:
                other = reading.mark(ENTER, index._content, graph.Graph)
            self.assertNotEqual(other, self.mark())

    def test_it_is_the_same_in_every_process(self):
        line = ("from atipspec.harness import index; print(index.reads())")
        said = {subprocess.run([sys.executable, "-c", line], cwd=ROOT, env={**os.environ, "PYTHONHASHSEED": seed}, capture_output=True,
                               text=True, encoding="utf-8", check=True).stdout for seed in ("0", "1", "2")}
        self.assertEqual(len(said), 1)

    def test_the_mark_leaves_out_nothing_that_runs_when_a_file_is_read(self):
        """Whoever writes a new way of reading does not have to remember it: what runs and is not in the mark is told here."""
        ran, package = set(), str(ROOT / "atipspec")

        def seen(frame, event, _):
            code = frame.f_code
            if event == "call" and code.co_filename.startswith(package) and "<" not in code.co_qualname:
                ran.add(f"{frame.f_globals['__name__']}:{code.co_qualname}")

        def traced(*args):
            sys.setprofile(seen)
            try:
                return ENTER(*args)
            finally:
                sys.setprofile(None)

        with patch.object(index, "_enter", traced), connect(self.ws) as db:
            index.refresh(db, self.ws, rebuild=True)
        self.assertGreater(len(ran), 60)
        settings = {"atipspec.harness.workspace:Workspace.repos"}  # what the configuration says, and it has a digest of its own
        self.assertEqual(sorted(ran - reading.reached(ENTER, graph.Graph).keys() - settings), [])


class UpdatedMeanwhile(Reading):
    def test_a_server_of_the_version_before_does_not_read_it_all_again(self):
        """It would be read by one and by the other each time, while the session is open."""
        self.write(FILES)
        self.read()
        with patch.object(reading, "STARTED", []), connect(self.ws) as db:
            index.refresh(db, self.ws)  # what this one knows how to read is all right
            with transaction(db, write=True):
                store.put(db, "format", "of the new version")
            with self.assertRaisesRegex(store.Told, "updated while this was running"):
                index.refresh(db, self.ws)
            self.assertEqual(get(db, "format"), "of the new version")


class WhatCouldNotBeRead(Reading):
    def said(self, *line):
        with connect(self.ws) as db:
            return dict(store.unread(db)), get(db, "issues")

    def test_a_contract_in_yaml_is_read_once_its_reader_is_installed(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("PyYAML is not here")
        self.write({"api.yaml": API})
        with patch.dict(sys.modules, {"yaml": None}), patch("importlib.util.find_spec", return_value=None):
            self.read()
        with connect(self.ws) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM nodes WHERE kind='operation'").fetchone())
        self.assertGreater(self.read(), 0)
        with connect(self.ws) as db:
            self.assertEqual(db.execute("SELECT title FROM nodes WHERE kind='operation'").fetchone()[0], "listLoans")

    def test_a_record_that_named_a_repository_nobody_had_registered(self):
        self.write({".atipspec/memory/rule.json": json.dumps({"id": "rule", "kind": "constraint", "state": "current", "text": "t", "scope": "repo:api"})})
        self.read()
        self.assertIn("Scope must be", str(self.said()))
        (self.root / "api").mkdir()
        self.ws = self.ws.register("api", "api", [], [], False, False)
        self.read()
        self.assertNotIn("Scope must be", str(self.said()))


class ALargeProject(Reading):
    MANY = {f"src/m{n}.py": f"def f{n}():\n    return {n}\n" for n in range(60)}

    def setUp(self):
        super().setUp()
        self.write(self.MANY)
        turns = patch.multiple(index, AT_ONCE=10, TURN=0, REST=0)
        turns.start()
        self.addCleanup(turns.stop)

    def test_it_is_as_if_it_was_read_at_once(self):
        def all_of_it():
            with connect(self.ws) as db:
                return [[tuple(row) for row in db.execute(f"SELECT {what} FROM {table} ORDER BY 1,2,3")] for table, what in (
                    ("nodes", "id,kind,payload"), ("edges", "source,target,type"), ("files", "id,sha,issue"))] + [get(db, "snapshot")]

        self.assertEqual(execute(self.ws, "index")["added"], sorted(f"file:root:{name}" for name in self.MANY))
        in_turns = all_of_it()
        with patch.object(index, "AT_ONCE", 1000):
            execute(self.ws, "index", rebuild=True)
        self.assertEqual(all_of_it(), in_turns)

    def test_a_process_that_dies_half_way_loses_only_its_turn(self):
        with connect(self.ws) as db:
            _, left = index.catch_up(db, self.ws, 0)
            self.assertTrue(0 < left < len(self.MANY))  # one file, or some more where the clock is coarse
            self.assertFalse(index.complete(db))
        with connect(self.ws) as db:
            self.assertLess(index.catch_up(db, self.ws, 0)[1], left)  # it goes on from there
            index.refresh(db, self.ws)
            self.assertTrue(index.complete(db))

    def test_what_changes_or_goes_meanwhile_is_as_it_is_at_the_end(self):
        with connect(self.ws) as db:
            index.catch_up(db, self.ws, 0)
        self.write({"src/m59.py": "def other():\n    return 1\n", "src/new.py": "def new():\n    return 1\n"})
        (self.root / "src/m58.py").unlink()
        execute(self.ws, "index")
        with connect(self.ws) as db:
            names = {row[0] for row in db.execute("SELECT title FROM nodes WHERE kind='function'")}
        self.assertTrue({"other", "new"} <= names and not {"f58", "f59"} & names, names)

    def test_another_session_works_between_two_turns(self):
        """SQLite looks again every tenth of a second: a shorter rest passed by, and the other sessions were refused."""
        waited, stop = [], threading.Event()

        def other():
            while not stop.wait(0.3):
                began = time.monotonic()
                with connect(self.ws) as db, transaction(db, write=True):
                    store.emit(db, "test.beat")
                waited.append(time.monotonic() - began)

        def slow(*args):
            time.sleep(0.05)
            return ENTER(*args)

        execute(self.ws, "index")
        thread = threading.Thread(target=other)
        with patch.multiple(index, _enter=slow, TURN=0.6, REST=REST):
            began = time.monotonic()
            thread.start()
            try:
                execute(self.ws, "index", rebuild=True)
            finally:
                took = time.monotonic() - began
                stop.set()
                thread.join()
        self.assertGreater(len(waited), 3)
        self.assertLess(max(waited), took * 0.6)  # it waits for a turn, and not for all of it

    def test_two_installations_that_read_otherwise_do_not_undo_each_other(self):
        """Such as two versions of Python: each one forgot what the other was reading."""
        with connect(self.ws) as db:
            index.catch_up(db, self.ws, 0)
        with patch.object(index, "reads", lambda: "another"), connect(self.ws) as db:
            with self.assertRaisesRegex(store.Busy, "Another installation"):
                index.refresh(db, self.ws)
            self.assertGreater(db.execute("SELECT count(*) FROM files").fetchone()[0], 0)  # what the other one read is there
            with transaction(db, write=True):
                store.put(db, "filling", time.time() - 60)  # that one stopped
            index.refresh(db, self.ws)
            self.assertTrue(index.complete(db))

    def test_nobody_answers_from_what_another_session_began_to_read_again(self):
        self.write({f"m{n}.py": f"def common_{n}():\n    pass\n" for n in range(12)})
        whole = execute(self.ws, "search", query="common", limit=100)
        real = service.refresh

        def and_then(db, ws, **options):
            done = real(db, ws, **options)
            if not db.in_transaction:
                with connect(ws) as other:  # `index --rebuild` in another session
                    with transaction(other, write=True):
                        index._forget(other)
                    index.catch_up(other, ws, 0)
            return done

        with patch.object(service, "refresh", and_then):
            self.assertEqual(execute(self.ws, "search", query="common", limit=100), whole)


if __name__ == "__main__":
    unittest.main()
