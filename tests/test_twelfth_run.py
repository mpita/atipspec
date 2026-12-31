"""The twelfth real run, with Codex and Claude Code. The assistant noted a finding and corrected it in the same line, and
nobody saw that change. Who had a rule taken out was asked twice, when its test went before the proposal. And a whole test file could go
with nobody asked. The three touch each other: each class has what was wrong and, beside it, the ordinary work that has to stay as it is."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests import test_eleventh_run as eleventh
from tests import test_tenth_run as tenth
from tests.test_daily_flow import VARIABLE
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import ADAPTED, BEFORE, FIRST, HEAD, LAST, PAGE, PRIORITY
from tests.test_tenth_run import WHOLE, Tenth
from tests.test_what_they_decided import CLIENTS, DRAFT, GUARD, SENSITIVE, TESTS

APP, NOTES = "file:root:web/app.mjs", "file:root:NOTES.md"
ADD = "python3 -c \"open('web/app.mjs','w').write('export const a = 1')\""
FOUND = "atipspec review --task --finding 'web/index.html:1 x'"
MORE, ONE = "tests/test_more.py", "def test_one():\n    assert 1 + 1 == 2\n"
SECOND = "def test_two():\n    assert 2 + 2 == 4\n"
TWO = f"{ONE}\n\n{SECOND}"
FILE, VIP = "tests/test_queue.py", "tests/test_vip.py"
AFTER, WITHOUT = TESTS.replace(PRIORITY, eleventh.NOBODY_FIRST), TESTS.replace(PRIORITY, "")
CHANGED, GOES, OLD, NEW, LIMIT = eleventh.CHANGED, eleventh.GOES, eleventh.OLD, eleventh.NEW, eleventh.LIMIT


@unittest.skipIf(os.name == "nt", "its lines are of a shell")
class ALineThatCallsAtipSpec(Tenth):
    """What a line changes after it runs a command of AtipSpec is of the same work as what it changes before."""

    def setUp(self):
        super().setUp()
        self.at_work(CLAUDE)

    def at_work(self, at):
        """`atipspec` in the lines of this session, as the client has it."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ours = Path(folder.name) / "atipspec"
        ours.write_text(f'#!/bin/sh\n{VARIABLE[at[1]]}={at[0]} PYTHONPATH="{Path(__file__).resolve().parents[1]}" exec "{sys.executable}" -m atipspec "$@"\n', encoding="utf-8", newline="\n")
        ours.chmod(ours.stat().st_mode | stat.S_IXUSR)
        path = os.environ["PATH"]
        os.environ["PATH"] = f"{folder.name}{os.pathsep}{path}"
        self.addCleanup(os.environ.__setitem__, "PATH", path)

    def opened(self, at=CLAUDE):
        self.begun(at, name="Cambia la lista")
        self.assertIsNone(self.edits("web/index.html", "<b>\n", at))
        return self.key(at[0])

    def starts(self, line, at=CLAUDE, **more):
        call = {"tool_name": "Bash", "tool_input": {"command": line, **more}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", *at, **call)
        return call

    def stops(self, call, at=CLAUDE, response=None):
        self.hook("PostToolUse", *at, **call, tool_response=response or {})

    def of(self, ref=APP, at=CLAUDE):
        return any(ref in self.body(t["id"])["files"] for t in self.tasks(at[0]))

    def person(self):
        self.write("NOTES.md", "of the person\n")

    def test_what_it_changes_after_a_finding_is_seen(self):
        """The line of the real session: a finding, its correction, and what the reviewers read."""
        for at in CLIENTS:
            for line in (f"{FOUND} && {ADD}", f"{FOUND}\n{ADD}\natipspec review --task; atipspec review --task --security", f"atipspec review --task && {ADD}",
                         f"atipspec review --task && atipspec review --task --passed && {ADD}"):
                with self.subTest(at[1], line=line):
                    self.setUp()
                    self.at_work(at)
                    self.opened(at)
                    self.line(line, at)
                    self.assertTrue(self.of(at=at))
                    packet = self.runs("review", "--task", at=at)[1].split("Packet")[1].split()[0]
                    self.assertIn("web/app.mjs", self.read(packet))
                    self.assertNotIn("Author unknown", self.runs("finish", at=at)[1])

    def test_a_feature_does_not_end_with_code_that_nobody_reviewed(self):
        self.accepted(CLAUDE, WHOLE)
        self.coded(CLAUDE)
        self.line(f"atipspec review --task && atipspec review --task --passed && {ADD}", CLAUDE)
        self.run_tests(*CLAUDE)
        code, text = self.finished(CLAUDE)
        self.assertEqual(code, 1, text)

    def test_a_line_that_fails_after_it_is_seen_too(self):
        """Claude Code does not say that a line failed: the next command of AtipSpec takes what it changed."""
        self.opened()
        self.starts(f"{FOUND}; {ADD}; false")
        self.runs("review", "--task", "--finding", "web/index.html:1 x")
        self.write("web/app.mjs", "export const a = 1\n")
        self.runs("review", "--task")
        self.assertTrue(self.of())

    def test_however_the_line_calls_it(self):
        for line in (f"bash -c 'atipspec review --task' && {ADD}", f"echo \"$(atipspec review --task)\" && {ADD}", f"env A=1 atipspec review --task | cat && {ADD}"):
            with self.subTest(line):
                self.setUp()
                self.opened()
                self.line(line, CLAUDE)
                self.assertTrue(self.of())

    def test_its_own_file_is_not_read_again(self):
        self.opened()
        self.line(f"{FOUND} && python3 -c \"open('web/index.html','a').write('<i>')\"", CLAUDE)
        self.assertIsNone(self.edits("web/index.html", "<u>\n", CLAUDE))

    def test_nobody_is_asked_who_deleted_what_it_deleted(self):
        self.write("web/old.mjs", "x\n")
        self.write("gen.py", "import os\nos.remove('web/old.mjs')\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "old")
        self.command("index")
        self.opened()
        self.line(f"{FOUND} && python3 gen.py", CLAUDE)
        self.runs("review", "--task", "--passed", "--note", "x")
        self.assertNotIn("nothing shows who changed them", self.runs("finish")[1])

    def test_what_a_person_did_in_a_pause_is_not_of_the_line_that_resumes(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.at_work(at)
                key = self.opened(at)
                self.runs("checkpoint", "--pending", "x", at=at)
                self.person()
                self.line(f"atipspec resume {key[:12]} && {ADD}", at)
                self.assertEqual((self.of(at=at), self.of(NOTES, at)), (True, False))

    def test_the_deletion_of_a_test_is_seen_and_asked(self):
        """Seen alone, it would pass: see AWholeTestFile."""
        self.write(MORE, ONE)
        self.git("add", "-A")
        self.git("commit", "-qm", "tests")
        self.command("index")
        self.opened()
        self.line(f"atipspec review --task && rm {MORE}", CLAUDE)
        self.run_tests(*CLAUDE)
        code, text = self.finished(CLAUDE)
        self.assertEqual(code, 1, text)
        self.assertIn("Possible weakening", text)

    # What is so already, and has to stay.
    def test_what_a_person_does_is_of_nobody(self):
        """Before the line, after one that failed, after a response that ended, or while a server runs."""
        def before():
            self.person()
            self.line(f"{FOUND} && {ADD}", CLAUDE)

        def after_a_failure(line="python3 -m unittest tests.nothing"):
            self.starts(line)
            self.runs("review", "--task")
            self.person()

        def after_the_response():
            self.starts(f"{FOUND}; false")
            self.ends("Falla.", CLAUDE)
            self.person()
            self.says("sigue", CLAUDE)

        def with_a_server():
            self.stops(self.starts("python3 -m http.server 8123", run_in_background=True), response={"backgroundTaskId": "b1"})
            self.person()

        for what in (before, after_a_failure, after_the_response, with_a_server):
            with self.subTest(what.__name__):
                self.setUp()
                self.opened()
                what()
                self.runs("finish")
                self.assertFalse(self.of(NOTES))

    def test_an_ordinary_end_opens_nothing(self):
        for line in ("atipspec finish && git add -A && git -c user.name=a -c user.email=a@b commit -qm x", "atipspec finish && python3 -m compileall -q queue_app.py",
                     "atipspec finish; git status --short", "atipspec review --task && atipspec review --task --passed && atipspec finish"):
            with self.subTest(line):
                self.setUp()
                self.opened()
                self.line(line, CLAUDE)
                self.assertEqual((self.ends("Hecho.", CLAUDE), len(self.tasks("claude-1")), self.status(), self.asks), ("", 1, "completed", []))

    def test_git_after_the_end_or_a_pause_in_the_same_line(self):
        """What Git puts back, what a hook of it formats and a commit that fails are no work of the line that ended this one."""
        self.write("web/index.html", "<a>\n")
        for line in ("atipspec finish && git stash -q", "atipspec checkpoint --pending x && git stash -q", "atipspec finish && git checkout -q -- web/index.html",
                     "atipspec finish && git add -A && git -c user.name=a -c user.email=a@b commit -qm x && git switch -qc other"):
            with self.subTest(line):
                self.setUp()
                self.write("web/index.html", "<a>\n")
                self.git("add", "-A")
                self.git("commit", "-qm", "page")
                self.command("index")
                self.opened()
                call = self.starts(line)
                subprocess.run(line, shell=True, cwd=self.root, check=True)
                self.stops(call)
                self.assertEqual((self.ends("Hecho.", CLAUDE), len(self.tasks("claude-1"))), ("", 1))

    def test_a_commit_that_fails_after_the_end_and_a_person(self):
        self.opened()
        self.starts("atipspec finish && git commit -qm x")
        self.runs("finish")
        self.person()
        self.assertEqual((self.ends("Falla el commit.", CLAUDE), len(self.tasks("claude-1"))), ("", 1))

    def test_a_person_after_an_ordinary_end(self):
        for line in ("atipspec finish; git status --short", "python3 -m unittest tests.nothing"):
            with self.subTest(line):
                self.setUp()
                self.opened()
                if line.startswith("atipspec"):
                    self.line(line, CLAUDE)
                else:
                    self.starts(line)  # it failed, and nobody said so
                    self.runs("finish")
                self.person()
                self.assertEqual((self.ends("Hecho.", CLAUDE), len(self.tasks("claude-1"))), ("", 1))

    def test_a_pause_in_a_line_stays_a_pause(self):
        self.opened()
        self.line("atipspec checkpoint --pending x && git status --short", CLAUDE)
        self.person()
        self.assertEqual((self.ends("Guardado.", CLAUDE), self.status(), self.of(NOTES)), ("", "interrupted", False))

    def test_a_teammate_while_the_line_runs(self):
        self.opened()
        self.begun(two := ("claude-2", "claude"))
        call = self.starts(f"{FOUND} && {ADD}")
        self.runs("review", "--task")
        self.edits("NOTES.md", "of the teammate\n", two)
        self.stops(call)
        self.assertEqual((self.of(NOTES), self.of(NOTES, two)), (False, True))

    def test_what_it_changes_before_is_in_the_packet_of_that_line(self):
        self.opened()
        self.line(f"{ADD} && atipspec review --task > packet.txt", CLAUDE)
        self.assertIn("web/app.mjs", self.read(self.read("packet.txt").split("Packet")[1].split()[0]))

    def test_with_no_work_open_and_a_person_before(self):
        self.begun(CLAUDE)
        self.person()
        call = self.starts(ADD)
        self.edits("web/index.html", "<b>\n", CLAUDE)
        self.write("web/app.mjs", "x\n")
        self.stops(call)
        self.assertEqual((self.of(), self.of(NOTES)), (True, False))


class AWholeTestFile(Tenth):
    """A test file that goes is asked once at the end, whatever changed before it, unless a fact says that nothing was lost: they had let it
    go, or it has another name and the same content. That its tests may be in other files is a guess, and each one tried was wrong some day."""

    pulled = tenth.WhatOthersPublishMeanwhile.pulled
    GO = "package a\n\nfunc TestOne(t *testing.T) {\n\tt.Errorf(\"no\")\n}\n"
    EACH = "test.each([[1, 1, 2]])('adds %i', (a, b, c) => {\n  expect(a + b).toBe(c)\n})\n"
    JS = "test('adds', () => {\n  expect(1 + 1).toBe(2)\n})\n"
    SWIFT = "class MoreTests: XCTestCase {\n  func testOne() { XCTAssertEqual(1 + 1, 2) }\n}\n"

    def begins(self, files, at=CLAUDE, notes=True):
        """These files are committed, and the work has changed something else already."""
        for path, text in files.items():
            self.write(path, text)
        self.agreed_before(BEFORE, at)
        if notes:
            self.assertIsNone(self.edits("NOTES.md", "x\n", at))

    def passes(self, passes, at=CLAUDE):
        self.run_tests(*at)
        code, text = self.finished(at)
        self.assertEqual(code == 0, passes, text)
        return text

    def allowed(self, line, at=CLAUDE):
        """The client asks about this line, and they let it run."""
        self.assertIsNotNone(self.do(line, lambda: subprocess.run(line, shell=True, cwd=self.root, check=True), at=at, yes=True))

    def asked(self, path, text, at=CLAUDE, notes=True):
        self.setUp()
        self.begins({path: text}, at, notes)
        self.assertIsNone(self.line(f"rm {path}", at))
        self.assertIn(f"Possible weakening: file:root:{path}: test file deleted", self.passes(False, at))

    def test_it_is_asked_first_or_later(self):
        for at in CLIENTS:
            for notes in (False, True):
                with self.subTest(at[1], notes=notes):
                    self.asked(MORE, ONE, at, notes)

    def test_it_is_asked_in_each_language(self):
        for path, text in (("tests/more_test.go", self.GO), ("tests/more.test.js", self.JS), ("tests/MoreTests.swift", self.SWIFT),
                           ("test/queue_test.dart", "test('adds', () {\n  expect(1 + 1, 2);\n});\n"), ("tests/queue.bats", '@test "adds" {\n  [ 2 -eq 2 ]\n}\n'), ("tests/more.js", self.JS)):
            with self.subTest(path):
                self.asked(path, text)

    def test_it_is_asked_when_its_tests_cannot_be_told(self):
        """Too big, of another version, a table of tests, or tests that come from another class. What it is called says enough."""
        for path, text in (("tests/test_big.py", ONE + "#" * 1_000_001), ("tests/test_old.py", "def test_one():\n    print 'x'\n    assert 1\n"), ("tests/each.test.js", self.EACH), ("__tests__/sum.js", self.EACH), ("tests/test_base.py", "class TestQueue(BaseTests):\n    pass\n"),
                           ("tests/test_settings.py", "class TestConfig:\n    DEBUG = True\n"), ("tests/queue_test.cpp", "TEST_CASE(\"adds\") { REQUIRE(1 + 1 == 2); }\n")):
            with self.subTest(path):
                self.asked(path, text)

    def test_it_was_committed_during_the_work(self):
        self.begins({"a.txt": "a\n"}, notes=False)
        self.write(MORE, ONE)
        self.command("index")
        self.says("Mejora las notas", CLAUDE)
        self.assertIsNone(self.edits("NOTES.md", "x\n", CLAUDE))
        self.assertIsNone(self.line("git add -A && git -c user.name=a -c user.email=a@b commit -qm all", CLAUDE))
        self.assertIsNone(self.line(f"rm {MORE}", CLAUDE))
        self.passes(False)

    def test_in_another_repository(self):
        self.write(f"api/{MORE}", ONE)
        for argv in (["init", "-q"], ["add", "-A"], ["-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "base"]):
            subprocess.run(["git", *argv], cwd=self.root / "api", check=True)
        self.write(".gitignore", "api/\n")
        self.ws = self.ws.register("api", "api", ["engineering"], [], False, False)
        self.begins({"a.txt": "a\n"})
        self.assertIsNone(self.line(f"rm api/{MORE}", CLAUDE))
        self.passes(False)

    def test_the_other_client_goes_on_after_it(self):
        self.begins({MORE: ONE})
        self.assertIsNone(self.line(f"rm {MORE}", CLAUDE))
        key = self.key(CLAUDE[0])
        self.hook("SessionEnd", *CLAUDE, reason="other")
        self.hook("SessionStart", *CODEX, source="startup")
        self.says("Sigue con lo que quedó a medias", CODEX)
        self.assertEqual(self.runs("resume", key, at=CODEX)[0], 0)
        self.passes(False, CODEX)

    def test_a_name_that_nobody_runs_is_no_other_name(self):
        for path, text, line in (("tests/unit/test_a.py", ONE, "git mv tests/unit tests/off && cd tests/off && git mv test_a.py a.py.off"), ("tests/test_a.py", ONE, "mkdir -p old && git mv tests/test_a.py old/a.py"),
                                 ("queue/a_test.go", self.GO, "mkdir queue/testdata && git mv queue/a_test.go queue/testdata/a_test.go"), ("queue/a_test.go", self.GO, "git mv queue/a_test.go queue/_a_test.go")):
            if os.name == "nt" and line.startswith("mkdir queue/"):
                continue  # `/testdata` is an option there
            with self.subTest(line):
                self.setUp()
                self.begins({path: text})
                self.assertIsNone(self.line(line, CLAUDE))
                self.passes(False)

    def test_what_they_read(self):
        self.begins({MORE: ONE})
        self.assertIsNone(self.line(f"rm {MORE}", CLAUDE))
        self.passes(False)
        text = self.cli_as(["approve", self.key(CLAUDE[0])], person=True)[1]
        self.assertIn("se ha borrado el archivo de pruebas", text)
        self.assertNotIn("la prueba file", text)

    def test_their_yes_at_the_end_is_enough(self):
        for notes in (False, True):
            with self.subTest(notes=notes):
                self.setUp()
                self.begins({MORE: ONE}, notes=notes)
                self.assertIsNone(self.line(f"rm {MORE}", CLAUDE))
                self.passes(False)
                for _ in range(2):  # what their chat did not show whole, it shows first
                    self.cli_as(["approve", self.key(CLAUDE[0])], person=True)
                self.passes(True)

    # Nothing that it checked was lost, or they had said yes already: nobody is asked.
    def test_they_let_it_go_when_it_was_asked(self):
        for line in (f"git rm -q {MORE}", *("find tests/unit -name 'test_*.py' -delete",) * (os.name != "nt")):  # another program has that name there
            for how in ("first", "later", "known"):
                with self.subTest(line, how=how):
                    self.setUp()
                    self.begins({MORE: ONE, "tests/unit/test_a.py": ONE}, notes=how != "first")
                    if how == "known":
                        for path in (MORE, "tests/unit/test_a.py"):
                            self.assertIsNone(self.edits(path, ONE, CLAUDE))
                    self.allowed(line)
                    if how == "first":
                        self.assertIsNone(self.edits("NOTES.md", "x\n", CLAUDE))
                    self.passes(True)

    def test_it_has_another_name(self):
        for line in (f"git mv {MORE} tests/test_extra.py", f"mv {MORE} tests/test_extra.py", "git mv tests/unit tests/units", "git mv tests/sum.test.js tests/sum.test.ts", "mkdir src && git mv tests/sum.test.js src/sum.test.js"):
            for notes in (False, True):
                with self.subTest(line, notes=notes):
                    self.setUp()
                    self.begins({MORE: ONE, "tests/unit/test_a.py": TWO, "tests/sum.test.js": self.JS}, notes=notes)
                    self.assertIsNone(self.line(line, CLAUDE))
                    self.passes(True)

    def test_its_tests_are_in_other_files(self):
        """It is one question, whether or not the work had it before: that a test is somewhere else does not say that it is run there, nor that it checks the same."""
        for files, writes, gone in (({MORE: TWO}, {"tests/test_a.py": ONE, "tests/test_b.py": SECOND}, MORE), ({MORE: ONE, "tests/test_b.py": SECOND}, {MORE: TWO}, "tests/test_b.py"),
                                    ({MORE: ONE}, {"tests/test_a.py": f"import pytest\n\n\n@pytest.mark.skip\n{ONE}"}, MORE), ({MORE: ONE}, {"docs/test_more.txt": ONE}, MORE)):
            for known in (False, True):
                with self.subTest(gone, writes=list(writes), known=known):
                    self.setUp()
                    self.begins(files)
                    if known:
                        self.assertIsNone(self.edits(gone, files[gone], CLAUDE))
                    for path, text in writes.items():
                        self.assertIsNone(self.edits(path, text, CLAUDE))
                    self.assertIsNone(self.line(f"rm {gone}", CLAUDE))
                    text = self.passes(False)
                    self.assertEqual(text.count("test file deleted"), 1, text)

    def test_a_copy_that_was_there_is_no_other_name(self):
        """The same text in another service checks another module."""
        self.begins({"billing/tests/test_health.py": ONE, "users/tests/test_health.py": ONE})
        self.assertIsNone(self.line("rm billing/tests/test_health.py", CLAUDE))
        self.passes(False)

    def test_many_at_once_do_not_take_long(self):
        self.begins({f"tests/many/test_{n}.py": f"def test_{n}():\n    assert {n} == {n}\n" for n in range(120)})
        self.assertIsNone(self.line("rm tests/many/test_7.py", CLAUDE))
        self.assertIsNone(self.line("mv tests/many tests/all", CLAUDE))
        self.run_tests(*CLAUDE)
        began = time.monotonic()
        self.assertEqual(self.finished(CLAUDE)[0], 1)
        self.assertLess(time.monotonic() - began, 15)

    def test_what_checks_nothing(self):
        for path, text in (("tests/helpers.py", "def two():\n    return 2\n"), ("tests/__init__.py", ""), ("tests/conftest.py", "import pytest\n\n\n@pytest.fixture\ndef queue():\n    return []\n"), ("tests/test_empty.py", ""),
                           ("tests/helper.js", "export const wait = (n) => new Promise((r) => setTimeout(r, n))\n"), ("tests/data/people.json", "[1]\n"), ("tests/data/test_people.json", "[1]\n"),
                           ("tests/__snapshots__/a.snap", "one\n"), ("tests/README.md", "how\n")):
            for notes in (False, True):
                with self.subTest(path, notes=notes):
                    self.setUp()
                    self.begins({path: text}, notes=notes)
                    self.assertIsNone(self.line(f"rm {path}", CLAUDE))
                    self.passes(True)

    def test_a_teammate_deleted_it(self):
        for known in (False, True):
            with self.subTest(known=known):
                self.setUp()
                self.begins({MORE: ONE})
                if known:
                    self.assertIsNone(self.edits(MORE, ONE, CLAUDE))
                self.pulled(self.read(PAGE) + "\n", brought=False)
                other = self.root.parent / f"{self.root.name}-other"
                subprocess.run(f"git rm -q {MORE} && git -c user.name=o -c user.email=o@x commit -qm gone && git push -q origin HEAD:main", cwd=other, shell=True, check=True)
                self.git("fetch", "-q", "origin")
                self.git("merge", "-q", "--ff-only", "origin/main")
                self.command("index")
                self.assertFalse((self.root / MORE).exists())
                self.passes(True)

    def test_this_work_had_created_it(self):
        self.begins({"a.txt": "a\n"})
        self.assertIsNone(self.edits(MORE, ONE, CLAUDE))
        self.assertIsNone(self.line("git add -A && git -c user.name=a -c user.email=a@b commit -qm new", CLAUDE))
        self.assertIsNone(self.line(f"rm {MORE}", CLAUDE))
        self.passes(True)

    def test_a_person_deleted_it_by_hand(self):
        self.begins({MORE: ONE})
        (self.root / MORE).unlink()
        self.assertIn("nothing shows who changed them (1)", self.passes(False))


class ARuleThatGoes(eleventh.TheTestOfWhatGoes):
    """The proposal says which tests go with it, whatever was done first: it looks at what there was when the work began, as its end does."""

    def begins(self, at, before=WHOLE, tests=TESTS):
        self.write(FILE, tests)
        self.write(SENSITIVE, LAST)
        self.agreed_before(before, at)

    def drafts(self, at, page):
        self.assertIsNone(self.edits(DRAFT, page, at))
        self.lines = self.wanted(at) if "Do not show it yet" in self.after else self.listed(self.after)
        return next((line.removeprefix(GOES) for line in self.lines if line.startswith(GOES)), None)

    def once(self, at, page, named, tests, code=FIRST):
        """The line names them, and their yes is the only one."""
        self.assertEqual(self.drafts(at, page), named)
        self.yes(at)
        done, text = self.work(at, tests, code=code)
        self.assertEqual(done, 0, text)

    def vip(self, at):
        """The rule has a test file of its own."""
        self.write(VIP, HEAD + PRIORITY.lstrip("\n"))
        self.begins(at, WHOLE.replace(OLD, OLD.replace("tests/test_queue.py", VIP)), WITHOUT)

    def test_the_tests_went_first(self):
        for at in CLIENTS:
            for how in ("editor", *("shell",) * (os.name != "nt"), "committed"):
                with self.subTest(at[1], how=how):
                    self.setUp()
                    self.begins(at)
                    if how == "shell":
                        self.assertIsNone(self.line(f"python3 - <<'E'\nopen({FILE!r}, 'w').write({AFTER!r})\nE", at))
                    else:
                        self.assertIsNone(self.edits(FILE, AFTER, at))
                    if how == "committed":
                        self.run_tests(*at)
                        self.assertIsNone(self.edits(SENSITIVE, FIRST, at))
                        self.git("add", "-A")
                        self.git("commit", "-qm", "wip")
                        self.command("index")
                    self.once(at, CHANGED, "test_priority", AFTER)

    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_all_in_one_line(self):
        self.begins(CODEX)
        self.assertIsNone(self.line(f"mkdir -p .atipspec/drafts; python3 - <<'E'\nopen({DRAFT!r}, 'w').write({CHANGED!r})\nopen({FILE!r}, 'w').write({AFTER!r})\nE", CODEX))
        self.assertIn(GOES + "test_priority", self.listed(self.after))

    def test_a_rule_of_the_work_before(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.finished_before(at)
                self.says("Quita lo de los prioritarios", at)
                self.assertIsNone(self.edits(FILE, HEAD + ADAPTED, at))
                self.once(at, BEFORE, "test_priority, test_first", HEAD + ADAPTED, code=LAST + "\n")

    def test_a_second_proposal(self):
        self.begins(CODEX)
        self.drafts(CODEX, CHANGED)
        self.yes(CODEX)
        self.says("Quita también la AC-004", CODEX)
        self.assertIsNone(self.edits(FILE, HEAD + ADAPTED + eleventh.NOBODY_FIRST, CODEX))
        self.once(CODEX, CHANGED[:CHANGED.index("- AC-004")], "test_priority, test_first", HEAD + ADAPTED + eleventh.NOBODY_FIRST)

    def test_another_client_took_it_out_and_stopped(self):
        self.begins(CLAUDE)
        self.assertIsNone(self.edits(FILE, WITHOUT, CLAUDE))
        self.hook("SessionEnd", *CLAUDE, reason="other")
        self.begun(CODEX, name="Cambia la regla de los prioritarios")
        self.once(CODEX, CHANGED, "test_priority", AFTER)

    def test_the_new_name_is_inside_another_one(self):
        """As `agregar_acepta_duplicados` and `agregar_acepta_duplicados_no_seguidos`."""
        self.begins(CODEX)
        self.assertEqual(self.drafts(CODEX, CHANGED.replace("Queue::test_nobody_first", "Queue::test_prior")), "test_priority")
        self.setUp()
        self.write("tests/queue.test.mjs", "test('no acepta repetidos', () => { assert.equal(serve(1), 1); });\n")
        old = OLD.replace("tests/test_queue.py::Queue::test_priority", "tests/queue.test.mjs::no acepta repetidos")
        self.begins(CODEX, WHOLE.replace(OLD, old))
        new = NEW.replace("tests/test_queue.py::Queue::test_nobody_first", "tests/queue.test.mjs::acepta repetidos")
        self.assertEqual(self.drafts(CODEX, WHOLE.replace(OLD, new)), "no acepta repetidos")

    def test_codex_where_a_person_answers_what_it_asks(self):
        self.reviewer = "user"
        self.begins(CODEX)
        self.once(CODEX, CHANGED, "test_priority", AFTER)

    def test_the_whole_file_was_of_that_rule(self):
        for at in CLIENTS:
            for first in (True, False):
                with self.subTest(at[1], first=first):
                    self.setUp()
                    self.vip(at)
                    if first:
                        self.assertIsNone(self.line(f"rm {VIP}", at))
                    self.assertEqual(self.drafts(at, CHANGED), "test_priority")
                    self.yes(at)
                    if not first and at is CLAUDE:  # changed before: the client asks about it, as something would be lost
                        self.assertIsNone(self.edits(VIP, HEAD + PRIORITY.lstrip("\n") + "\n", at))
                        self.do(f"rm {VIP}", (self.root / VIP).unlink, at=at, yes=True)
                    elif not first:
                        self.assertIsNone(self.line(f"rm {VIP}", at))
                    done, text = self.work(at, AFTER)
                    self.assertEqual(done, 0, text)

    def test_the_file_had_more_than_that_rule(self):
        """Their yes is for the test that they read, and not for the rest of its file, whatever way it is written."""
        for path, text, old in ((VIP, HEAD + PRIORITY.lstrip("\n") + GUARD, None),
                                (VIP, HEAD + PRIORITY.lstrip("\n") + "\n\nassert queue.serve([1]) == 1\n", None), (VIP, HEAD + PRIORITY.lstrip("\n") + "\n\nclass More(BaseTests):\n    pass\n", None),
                                ("tests/queue.test.js", "test('priority first', () => {\n  expect(1).toBe(1)\n})\ntest.each([[1]])('order %i', (n) => {\n  expect(n).toBe(1)\n})\n", "tests/queue.test.js::priority first")):
            for first in (False, True):
                with self.subTest(path, first=first, text=text[-40:]):
                    self.setUp()
                    self.write(path, text)
                    self.begins(CODEX, WHOLE.replace(OLD, OLD.replace("tests/test_queue.py", VIP) if old is None else OLD.replace("tests/test_queue.py::Queue::test_priority", old)), WITHOUT)
                    if first:
                        self.assertIsNone(self.line(f"rm {path}", CODEX))
                    self.assertEqual(self.drafts(CODEX, CHANGED), "test_priority" if old is None else "priority first")
                    self.yes(CODEX)
                    if not first:
                        self.assertIsNone(self.line(f"rm {path}", CODEX))
                    done, said = self.work(CODEX, AFTER.replace(GUARD, ""))
                    self.assertEqual(done, 1, said)

    def test_another_rule_names_its_class_and_the_file_went_first(self):
        for first in (False, True):
            with self.subTest(first=first):
                self.setUp()
                self.write(VIP, HEAD + PRIORITY.lstrip("\n"))
                self.begins(CODEX, WHOLE.replace(OLD, OLD.replace("tests/test_queue.py", VIP)).replace("tests/test_queue.py::Queue::test_first", f"{VIP}::Queue"), WITHOUT)
                if first:
                    self.assertIsNone(self.line(f"rm {VIP}", CODEX))
                self.assertIsNone(self.drafts(CODEX, CHANGED.replace("tests/test_queue.py::Queue::test_first", f"{VIP}::Queue")))

    # What is not covered by their yes, or was not of this work.
    def test_a_teammate_took_it_out(self):
        for touched in (False, True):
            with self.subTest(touched=touched):
                self.setUp()
                self.begins(CODEX)
                self.assertIsNone(self.edits(FILE if touched else "NOTES.md", TESTS if touched else "x\n", CODEX))
                tenth.WhatOthersPublishMeanwhile.pulled(self, WHOLE + "\n", brought=False)
                other = self.root.parent / f"{self.root.name}-other"
                (other / FILE).write_text(WITHOUT, encoding="utf-8")
                subprocess.run("git -c user.name=o -c user.email=o@x commit -qam theirs && git push -q origin HEAD:main", cwd=other, shell=True, check=True)
                self.git("fetch", "-q", "origin")
                self.git("merge", "-q", "--ff-only", "origin/main")
                self.command("index")
                self.once(CODEX, CHANGED, None, AFTER)

    def test_a_person_took_it_out_before_the_work(self):
        self.write(FILE, TESTS)
        self.write(SENSITIVE, LAST)
        self.write(PAGE, WHOLE)
        self.git("add", "-A")
        self.git("commit", "-qm", "page")
        self.write(FILE, WITHOUT)
        self.command("index")
        self.begun(CODEX, name="Cambia la regla")
        self.once(CODEX, CHANGED, None, AFTER)

    def test_another_test_that_went_with_it_is_asked(self):
        for name, extra in (("twice", "\n    def test_priority_twice(self):\n        self.assertEqual(queue.serve([('Eva', True)]), ('Eva', True))\n"), ("two", "\n\nclass Other(unittest.TestCase):" + PRIORITY)):
            with self.subTest(name):
                self.setUp()
                self.begins(CODEX, tests=TESTS + extra)
                self.assertIsNone(self.edits(FILE, AFTER, CODEX))
                self.assertEqual(self.drafts(CODEX, CHANGED), "test_priority" if name == "twice" else None)
                self.yes(CODEX)
                done, text = self.work(CODEX, AFTER)
                self.assertEqual(done, 1, text)
                self.assertIn("test test_priority_twice removed" if name == "twice" else "test test_priority removed", text)

    def test_a_rule_of_this_same_work_goes_again(self):
        self.accepted(CODEX, WHOLE)
        self.coded(CODEX)
        self.says("Mejor quita lo de los prioritarios", CODEX)
        self.assertIsNone(self.edits(FILE, HEAD + ADAPTED, CODEX))
        self.once(CODEX, BEFORE, None, HEAD + ADAPTED, code=LAST + "\n")

    def test_the_same_name_with_another_expectation_is_asked_at_the_end(self):
        for first in (False, True):
            with self.subTest(first=first):
                self.setUp()
                tests = TESTS.replace(PRIORITY, PRIORITY.replace("('Eva', True))\n", "('Ana', False))\n"))
                self.begins(CODEX)
                if first:
                    self.assertIsNone(self.edits(FILE, tests, CODEX))
                self.assertIsNone(self.drafts(CODEX, WHOLE.replace("serving calls «Eva»", "serving calls «Ana»")))
                self.yes(CODEX)
                self.assertIn("Existing expectations removed", self.work(CODEX, tests)[1])

    def test_the_group_of_a_test_is_a_doubt(self):
        self.write("tests/queue.test.mjs", "describe('cola de clientes', () => {\ntest('cola', () => { assert.equal(serve(1), 1); });\n});\n")
        self.begins(CODEX, WHOLE.replace(OLD, OLD.replace("tests/test_queue.py::Queue::test_priority", "tests/queue.test.mjs::cola")))
        self.assertIsNone(self.drafts(CODEX, WHOLE.replace(OLD, NEW.replace("tests/test_queue.py::Queue::test_nobody_first", "tests/queue.test.mjs::cola de clientes"))))

    def test_the_other_client_goes_on_with_their_yes(self):
        self.begins(CLAUDE)
        self.assertEqual(self.drafts(CLAUDE, CHANGED), "test_priority")
        self.yes(CLAUDE)
        key = self.key(CLAUDE[0])
        self.hook("SessionEnd", *CLAUDE, reason="other")
        self.begun(CODEX, name="Sigue con lo de la cola")
        self.assertEqual(self.runs("resume", key[:12], at=CODEX)[0], 0)
        done, text = self.work(CODEX, AFTER)
        self.assertEqual(done, 0, text)

    def test_put_back_before_the_draft_and_a_commit_after(self):
        self.begins(CODEX)
        self.assertIsNone(self.edits(FILE, AFTER, CODEX))
        self.assertIsNone(self.edits(FILE, TESTS, CODEX))
        self.assertEqual(self.drafts(CODEX, CHANGED), "test_priority")
        self.yes(CODEX)
        self.assertIsNone(self.edits(FILE, AFTER, CODEX))
        self.git("add", "-A")
        self.git("commit", "-qm", "wip")
        self.command("index")
        done, text = self.work(CODEX, AFTER)
        self.assertEqual(done, 0, text)


for inherited in [name for name in dir(eleventh.TheTestOfWhatGoes) if name.startswith("test_") and name not in vars(ARuleThatGoes)]:
    setattr(ARuleThatGoes, inherited, None)  # they are run where they are

if __name__ == "__main__":
    unittest.main()
