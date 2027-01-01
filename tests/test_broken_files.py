"""What a file of a person holds never stops the index, nor what is done in the others. It is said of that file, and the
work that changes it does not count as checked until it can be read."""

import contextlib
import io
import json
import os
import random
import shutil
import subprocess
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.cli import main
from atipspec.delivery import living
from atipspec.gitrepo import conflict, git
from atipspec.harness.store import UNKNOWN, connect, get
from atipspec.harness.workspace import Workspace
from tests.helpers import remove_tree
from tests.test_risk_and_approval import PLAIN, git_in
from tests.test_stabilization import Clients

ROOT = Path(__file__).resolve().parents[1]
SPEC = ".atipspec/specs/notes.md"
PAGE = """---
capability: notes
---

# Notes

## Goal

People find a note by its text.

## Out of scope

Fuzzy search.

## Where it fits

`notes.py`, used by the command line.

## Risks

Slow with many notes.

## Requirements

### REQ-001: Search

- AC-001: search returns the notes that contain the text
"""
MINE = "\n### REQ-002: Order\n\n- AC-002: the newest note goes first\n"
THEIRS = "\n### REQ-002: Share\n\n- AC-002: a note can be shared\n"
TWICE = PAGE + "\n### REQ-001: Search again\n\n- AC-002: an empty text returns nothing\n"
POLICY = {"id": "pay", "kind": "policy", "state": "current", "scope": "workspace", "text": "A person decides on payments",
          "rules": [{"path": "pay.py", "level": "CRITICAL"}]}
RULES = ".atipspec/memory/pay.json"


class Broken(Clients):
    def setUp(self):
        super().setUp()
        self.assertFalse(self.root.is_relative_to(ROOT))
        self.git("init", "-q", "-b", "main")
        self.write("notes.py", "def add(notes, text):\n    return [*notes, text]\n")
        self.write("pay.py", "RATE = 1\n")
        self.save()

    def git(self, *args):
        return git_in(self.root, *args)

    def save(self, message="base"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def merged(self, path, base, mine, theirs):
        """What a merge that nobody resolved leaves in this file, done by Git."""
        self.write(path, base)
        self.save()
        self.git("switch", "-qc", "theirs")
        self.write(path, theirs)
        self.save("theirs")
        self.git("switch", "-q", "main")
        self.write(path, mine)
        self.save("mine")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "-q", "theirs")
        text = (self.root / path).read_text(encoding="utf-8")
        for mark in ("<<<<<<< HEAD", "=======", ">>>>>>> theirs"):
            self.assertIn(f"{mark}\n", text)
        return text

    def said(self, path):
        """What the index says of a file."""
        self.command("status")
        with connect(self.ws) as db:
            row = db.execute("SELECT issue FROM files WHERE id=?", (f"file:root:{path}",)).fetchone()
            self.assertIsNotNone(row, path)
            if row[0]:
                self.assertIn(f"file:root:{path}: {row[0]}", get(db, "issues"))
        return row[0]

    def cancel(self):
        for task in self.tasks():
            if task["status"] not in ("completed", "cancelled"):
                self.person("cancel", key=task["id"])

    def edits(self, path, content, name="claude"):
        """A new session changes a file. Why it could not, or None."""
        self.cancel()
        session = f"{name}-{self.call_id()}"
        self.hook("SessionStart", session, name, source="startup")
        self.prompt("Change it", session, name)
        return self.edit_file(path, content, session, name)[0]

    def finish(self, path):
        """What finish says of the work that is open, which changed this file."""
        (task,) = [t for t in self.tasks() if t["status"] not in ("completed", "cancelled") and f"file:root:{path}" in t["files"]]
        done = self.command("finish", key=task["id"])
        return done["result"], "\n".join(done["failures"])

    # Specifications.

    def test_a_requirement_written_twice_is_said_and_stops_nothing_else(self):
        self.write(SPEC, TWICE)
        self.assertEqual(self.said(SPEC), "REQ-001 is written twice")
        for name in ("claude", "codex"):
            with self.subTest(name):
                self.assertIsNone(self.edits("pay.py", f"RATE = '{name}'\n", name))
                self.assertIsNone(self.edits(SPEC, TWICE + f"\nSeen by {name}.\n", name))
                self.assertEqual(self.said(SPEC), "REQ-001 is written twice")
                result, failures = self.finish(SPEC)
                self.assertNotEqual(result, "passed")
                self.assertIn("REQ-001 is written twice", failures)
                self.assertIsNone(self.edits(SPEC, PAGE, name))
                self.assertIsNone(self.said(SPEC))
                result, failures = self.finish(SPEC)  # it can be read: nobody has agreed it, nor checked it
                self.assertNotEqual(result, "passed")
                self.assertIn("A person has to agree what it asks for", failures)
                for task in self.tasks():
                    self.assertFalse(task.get("specified"))
                self.write(SPEC, TWICE)

    def test_a_criterion_written_twice_is_said_of_its_file_and_of_no_other(self):
        self.write(SPEC, PAGE + "- AC-001: an empty text returns nothing\n")
        after = self.write(".atipspec/specs/notes_too.md", PAGE).relative_to(self.root).as_posix()  # read next, and has no issue
        self.write(".atipspec/specs/other.py", "x = 1\n")
        self.assertEqual(self.said(SPEC), "AC-001 is written twice")
        self.assertIsNone(self.said(after))
        self.assertIsNone(self.said("notes.py"))

    def test_the_work_that_leaves_it_so_is_not_checked_nor_agreed(self):
        self.assertIsNone(self.edits(SPEC, TWICE))
        denied = self.edit_file("notes.py", "x = 1\n", self.tasks()[0]["session"])[0]
        self.assertIn("REQ-001 is written twice", denied)
        self.assertIn("not ready for a person to agree", denied)

    def test_a_merge_that_nobody_resolved_is_named_in_a_specification(self):
        text = self.merged(SPEC, PAGE, PAGE + MINE, PAGE + THEIRS)
        self.assertEqual(text.count("### REQ-002"), 2)
        line = text.splitlines().index("<<<<<<< HEAD") + 1
        for state in ("in the middle of the merge", "committed with its marks"):
            with self.subTest(state):
                self.assertEqual(self.said(SPEC), f"unresolved Git conflict, line {line}")
                for name in ("claude", "codex"):
                    self.assertIsNone(self.edits("pay.py", f"RATE = '{name} {state}'\n", name))
                self.save("with its marks")
        for name in ("claude", "codex"):
            self.assertIsNone(self.edits(SPEC, PAGE + MINE, name))
            self.assertIsNone(self.said(SPEC))
            self.write(SPEC, text)
        self.assertIsNone(self.edits(SPEC, text + "\nMore.\n"))
        result, failures = self.finish(SPEC)
        self.assertNotEqual(result, "passed")
        self.assertIn(f"unresolved Git conflict, line {line}", failures)

    def test_a_conflict_in_the_first_lines_or_in_the_prose_is_one_too(self):
        for base, mine, theirs in (
            (PAGE, PAGE.replace("capability: notes", "capability: mine"), PAGE.replace("capability: notes", "capability: theirs")),
            (PAGE, PAGE.replace("Slow with many", "Slow with all the"), PAGE.replace("Slow with many", "Fast with few")),
        ):
            with self.subTest(mine):
                self.merged(SPEC, base, mine, theirs)
                self.assertRegex(self.said(SPEC), r"^unresolved Git conflict, line \d+$")
                self.assertIsNone(self.edits("pay.py", mine[:40].replace("-", "#")))
                self.git("reset", "-q", "--hard")
                self.git("branch", "-qD", "theirs")

    def test_what_a_conflict_is(self):
        marks = "a\n<<<<<<< HEAD\nb\n=======\nc\n>>>>>>> theirs\n"
        self.assertEqual(conflict(marks), 2)
        self.assertEqual(conflict(marks.replace("\n", "\r\n")), 2)
        self.assertEqual(conflict(marks.replace("=======", "||||||| base\nz\n=======")), 2)
        for text in ("", "Title\n=======\n", ">>>>>>> x\n=======\n<<<<<<< y\n", f"To solve it:\n\n```\n{marks}```\n", "<<<<<<<<< a\n=======\n>>>>>>>>> b\n"):
            with self.subTest(text):
                self.assertIsNone(conflict(text))
        for text in (f"~~~\n{marks}~~~\n", f"````md\n```\n{marks}```\n````\n", f"~~~\n```\n{marks}~~~\n", f"```a`b\n~~~\n{marks}~~~\n"):
            with self.subTest(text):  # an example, whatever its fence is
                self.assertIsNone(conflict(text))
        sides = "<<<<<<< HEAD\n```py\n=======\n```python\n>>>>>>> theirs\nx = 1\n```\n"
        for text, line in ((sides, 1), ("```\nx\n```\n" + sides, 4), (f"```\n{marks}", 3), (f"~~~\n{marks}```\n", 3),
                           ("```\nx\n<<<<<<< HEAD\n```\n=======\ny\n```\n>>>>>>> theirs\n```\nz\n```\n", 3),
                           (f"```\n{marks}```\n{marks}", 10), (f"```\nx\n~~~\n```\n{marks}", 6)):
            with self.subTest(text):  # a side opens or closes the fence, or nobody closed it
                self.assertEqual(conflict(text), line)
        self.assertIn("unresolved Git conflict, line", " ".join(living(PAGE + marks, "notes.md")["problems"]))
        self.assertEqual(living(PAGE, "notes.md")["problems"], [])
        self.assertEqual(living(PAGE + f"\n```\n{marks}```\n", "notes.md")["problems"], [])

    # Memory: until it can be read again, what it said last still holds.

    def test_rules_in_conflict_stop_nothing_else_and_still_hold(self):
        def said(text):
            return json.dumps({**POLICY, "text": text}, indent=2) + "\n"

        self.write(RULES, said("one"))
        self.save()
        self.assertIsNone(self.said(RULES))
        self.assertIn("CRITICAL risk. Do you allow it?", self.edits("pay.py", "RATE = 2\n"))
        self.merged(RULES, said("one"), said("two"), said("three"))
        self.assertRegex(self.said(RULES), r"^unresolved Git conflict, line \d+$")
        for name in ("claude", "codex"):
            with self.subTest(name):
                self.assertIsNone(self.edits("notes.py", f"x = '{name}'\n", name))
                self.assertIn("CRITICAL risk. Do you allow it?", self.edits("pay.py", f"RATE = '{name}'\n", name))
        self.assertIsNone(self.edits("notes.py", "x = 1\n"))
        result, failures = self.finish("notes.py")  # its rules cannot be known: nothing is declared checked
        self.assertNotEqual(result, "passed")
        self.assertIn(f"{RULES}: unresolved Git conflict", failures)
        self.write(RULES, json.dumps({**POLICY, "state": "discarded"}))
        self.assertIsNone(self.said(RULES))
        self.assertIsNone(self.edits("pay.py", "RATE = 3\n"))

    def new_index(self):
        for file in (self.root / ".atipspec").glob("index.db*"):
            file.unlink()

    def test_rules_that_cannot_be_read_hold_without_the_index_that_had_them(self):
        """After a rebuild, in a branch that had none, in a new index and in a new clone."""
        self.git("branch", "before")
        self.write(RULES, json.dumps(POLICY))
        self.save()
        self.command("index")
        self.write(RULES, "{")

        def holds():
            self.assertIn("CRITICAL risk. Do you allow it?", self.edits("pay.py", "RATE = 2\n"))
            self.assertIsNone(self.edits("notes.py", "x = 1\n"))
            self.assertIn("parse error", self.said(RULES))
            self.assertNotIn(UNKNOWN, self.said(RULES))
            with connect(self.ws) as db:  # and the file is still in the map
                self.assertTrue(db.execute("SELECT 1 FROM nodes WHERE id=?", (f"file:root:{RULES}",)).fetchone())
            self.assertIn("mem:pay", [hit["id"] for hit in self.command("search", query="payments")])

        self.assertIn(f"{RULES}: parse error: ", str(self.command("index", rebuild=True)["issues"]))
        holds()
        self.save("broken")
        self.git("switch", "-q", "before")
        self.command("index")
        self.git("switch", "-q", "main")
        holds()
        for number in range(1, 6):  # nor if several commits have it broken
            self.write(RULES, "{" + " " * number)
            self.save(str(number))
        self.new_index()
        holds()

    def asks_of_everything(self, path=RULES):
        for text in ("", " "):  # also after another change that does not correct it
            (self.root / path).write_text((self.root / path).read_text() + text)
            said = self.edits("notes.py", f"x = {self.call_id()!r}\n")
            self.assertIsNotNone(said)
            self.assertIn("CRITICAL risk. Do you allow it?", said)
            self.assertRegex(said, f"Why: {path}: .*{UNKNOWN}")
        self.write(path, json.dumps({**POLICY, "id": Path(path).stem}))  # corrected by a person
        self.assertIsNone(self.edits("notes.py", f"x = {self.call_id()!r}\n"))
        self.assertIn("CRITICAL risk. Do you allow it?", self.edits("pay.py", f"x = {self.call_id()!r}\n"))

    def test_rules_that_nobody_can_know_are_asked_about_and_named(self):
        """Neither the index nor the commits say what they were: more questions than needed, never fewer."""
        moved = ".atipspec/memory/pay2.json"

        def broken(path=RULES, text="{"):
            self.write(path, text)

        def renamed(text, *, save):
            (self.root / RULES).unlink()
            broken(moved, text)
            if save:
                self.save("renamed")

        def many():
            for number in range(21):
                broken(text="{" + " " * number)
                self.save(str(number))
            self.new_index()

        def no_git():
            remove_tree(self.root / ".git")
            broken()
            self.new_index()

        def shallow():
            broken()
            self.save("broken")
            there = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "clone"
            subprocess.run(["git", "clone", "-q", "--depth", "1", *PLAIN, self.root.as_uri(), str(there)], check=True, capture_output=True)
            self.root, self.ws = there, Workspace.load(there)

        cases = {
            "renamed and broken": (moved, lambda: renamed("{", save=False)),
            "renamed, with the ID it had": (moved, lambda: renamed(json.dumps(POLICY), save=False)),
            "renamed in a commit": (moved, lambda: renamed("{", save=True)),
            "renamed in a commit, new index": (moved, lambda: (renamed("{", save=True), self.new_index())),
            "broken since the commit that brings it": (moved, lambda: (broken(moved), self.save("brought"))),
            "never in a commit, new index": (RULES, lambda: (self.git("rm", "-q", "--cached", RULES), self.save("out"), broken(),
                                                             self.git("update-ref", "refs/heads/main", first), self.new_index())),
            "never in a commit, rebuilt": (RULES, lambda: (self.git("update-ref", "refs/heads/main", first), broken(),
                                                           self.command("index", rebuild=True))),
            "more broken commits than are read": (RULES, many),
            "without Git": (RULES, no_git),
            "a clone of one commit": (RULES, shallow),
        }
        first = self.git("rev-parse", "HEAD").strip()
        for case, (path, happens) in cases.items():
            with self.subTest(case):
                (self.root / moved).unlink(missing_ok=True)
                if not (self.root / ".git").exists():
                    self.git("init", "-q", "-b", "main")
                self.write(RULES, json.dumps(POLICY))
                self.save()
                self.command("index")
                happens()
                self.asks_of_everything(path)

    def test_a_copy_that_was_seen_before_the_original_went_is_the_same_rule(self):
        """Renamed in two steps, with the index in the middle."""
        moved = ".atipspec/memory/pay2.json"
        for text in (json.dumps(POLICY), "{"):
            with self.subTest(text):
                self.write(RULES, json.dumps(POLICY))
                (self.root / moved).unlink(missing_ok=True)
                self.command("index")
                self.write(moved, text)
                self.assertNotIn(UNKNOWN, self.said(moved))
                (self.root / RULES).unlink()
                self.asks_of_everything(moved)

    def test_what_git_does_not_answer_is_not_taken_for_no_rules(self):
        self.command("index")
        for number, answer in enumerate((subprocess.TimeoutExpired("git", 30), subprocess.CompletedProcess([], 128, b"", b""))):
            path = f".atipspec/memory/rule{number}.json"
            self.write(path, "{")

            def asked(root, *words, answer=answer, **data):
                if words[0] != "rev-list":
                    return git(root, *words, **data)
                if isinstance(answer, Exception):
                    raise answer
                return answer

            with self.subTest(answer=answer), patch("atipspec.gitrepo.git", side_effect=asked):
                self.assertIn(UNKNOWN, self.said(path))

    def test_a_new_file_that_was_never_a_rule_asks_nothing(self):
        self.command("index")
        self.write(RULES, "{")
        self.assertIsNone(self.edits("notes.py", "x = 1\n"))
        self.write(RULES, "{ ")  # again, and it is still the same new file
        self.assertIsNone(self.edits("notes.py", "x = 2\n"))
        self.assertNotIn(UNKNOWN, self.said(RULES))
        remove_tree(self.root / ".git")
        (self.root / RULES).unlink()
        self.command("index")
        self.write(RULES, "{")
        self.assertIsNone(self.edits("notes.py", "x = 3\n"))

    def test_who_asks_for_the_index_in_the_middle_of_a_merge_gets_it(self):
        self.write(RULES, json.dumps(POLICY))
        self.command("index")
        self.merged(RULES, *(json.dumps({**POLICY, "text": text}, indent=2) + "\n" for text in ("one", "two", "three")))
        self.assertRegex(str(self.command("index")["issues"]), f"{RULES}: unresolved Git conflict, line [0-9]+")

    def test_a_conflict_that_was_corrected_still_needs_git_add(self):
        self.merged("notes.py", "a = 1\n", "a = 2\n", "a = 3\n")
        self.assertIsNone(self.edits("notes.py", "a = 4\n"))
        said = "root: unresolved Git conflict notes.py: correct it and git add it"
        self.assertIn(said, self.finish("notes.py")[1])
        self.git("add", "notes.py")
        self.assertNotIn("unresolved Git conflict", self.finish("notes.py")[1])

    @unittest.skipUnless(os.name == "posix" and os.geteuid(), "Windows, and who runs everything, can read any file")
    def test_a_file_that_cannot_be_opened_or_named_stops_nothing_else(self):
        self.write("a\\b.py", "x = 1\n")
        self.write("c\\d/e.py", "x = 1\n")
        for number, path in enumerate(("dump.sql", "tests/test_notes.py", SPEC, RULES)):
            with self.subTest(path):
                target = self.write(path, json.dumps(POLICY) if path == RULES else "x\n")
                target.chmod(0)
                self.addCleanup(target.chmod, 0o600)
                self.assertIsNone(self.edits("notes.py", f"x = {number}\n"))
                self.assertIn("cannot be opened", self.said(path))
        with connect(self.ws) as db:
            self.assertEqual([row[0] for row in db.execute("SELECT id FROM files") if "\\" in row[0]], [])
        self.assertIsNone(self.edits("notes.py", "x = 'done'\n"))
        failures = self.finish("notes.py")[1]  # of what others hold only the rules matter to this work
        self.assertIn(f"{RULES}: it cannot be opened", failures)
        self.assertNotIn(SPEC, failures)

    @unittest.skipUnless(os.name == "posix" and os.geteuid(), "Windows, and who runs everything, can read any file")
    def test_a_folder_that_cannot_be_opened_stops_nothing_else_but_the_one_with_the_rules(self):
        self.write("data/x.py", "x = 1\n")
        self.write("data/deep/x.py", "x = 1\n")
        self.write(RULES, json.dumps(POLICY))
        self.save()
        for with_git in (True, False):
            if not with_git:
                remove_tree(self.root / ".git")
            self.command("index")
            for mode in (0, 0o400, 0o100):
                for folder in ("data", ".atipspec/memory"):
                    with self.subTest(folder, git=with_git, mode=oct(mode)):
                        self.cancel()
                        (self.root / folder).chmod(mode)
                        try:
                            said = self.edits("notes.py", f"x = '{with_git} {mode}'\n")
                            if folder == "data" and not (with_git and mode == 0o100):  # and it is named, if nobody can read what is in it
                                with connect(self.ws) as db:
                                    told = " ".join([*get(db, "issues"), *get(db, "limits")])
                                for name in ("data/x.py", "data/deep/x.py") if with_git else ("data/",):
                                    self.assertRegex(told, f"file:root:{name}.*(cannot be opened|closed folder)")
                        finally:
                            (self.root / folder).chmod(0o700)
                        self.assertEqual(said, None if folder == "data" else "The folder .atipspec/memory cannot be opened: no permission")
            self.assertIsNone(self.edits("notes.py", f"x = '{with_git}'\n"))
            self.assertIn("CRITICAL risk. Do you allow it?", self.edits("pay.py", f"RATE = '{with_git}'\n"))

    def test_a_file_that_was_busy_is_read_again(self):
        """In Windows a program that has a file open may keep the others out, and nothing in its stat says that it ended."""
        self.command("index")
        self.write("notes.py", "x = 1\n")
        with patch("atipspec.harness.index.fingerprint", side_effect=PermissionError):
            self.command("status")
        self.assertIsNone(self.said("notes.py"))

    def test_the_configuration_says_which_file_it_is(self):
        """What the client is told: to the hook, and nothing runs."""
        shared, own = (self.root / f".atipspec/{name}.json" for name in ("workspace", "local"))
        good = shared.read_bytes()
        for path, text, why in (
            (shared, b"{\n<<<<<<< HEAD\n=======\n>>>>>>> theirs\n}\n", "unresolved Git conflict, line 2"),
            (shared, b"{", "Expecting property name"), (shared, b"[" * 200_000, "(?:recursion|Stack overflow)"), (shared, b"\xff", "decode"),
            (shared, b'{"\\u001b[2J": 1, "\\u001b[2J": 2}', r"Duplicate JSON key \\u001b\[2J"),
            (shared, good.replace(b'"rules": []', b'"rules": [1]'), "Invalid policy rule 1"),
            (own, b"{", "Expecting property name"), (own, b'{"paths": {"api": "api"}}', "unknown repository api"),
        ):
            with self.subTest(path.name, why=why):
                shared.write_bytes(good)
                path.write_bytes(text)
                for event, code in (("PreToolUse", 2), ("Stop", 0)):  # a turn is not held for it
                    asked = {"hook_event_name": event, "session_id": "s", "cwd": str(self.root), "tool_name": "Read", "tool_input": {}}
                    with (patch("sys.stdin", io.StringIO(json.dumps(asked))), contextlib.redirect_stderr(io.StringIO()) as said,
                          contextlib.redirect_stdout(io.StringIO())):
                        self.assertEqual(main(["hook", "claude"]), code)
                    self.assertRegex(said.getvalue(), rf"^AtipSpec: \.atipspec/{path.name}: .*{why}.*\. A person corrects it by hand: "
                                                      r"nothing runs until then\n$")

    def test_who_asks_for_the_index_is_told_which_rules_cannot_be_read(self):
        self.write(RULES, json.dumps(POLICY))
        before = self.command("index")["snapshot"]
        self.write(RULES, "{")
        with self.assertRaisesRegex(ValueError, rf"^file:root:{RULES}: parse error: "):
            self.command("index")
        with connect(self.ws) as db:
            self.assertEqual(get(db, "snapshot"), before)
        self.assertIsNone(self.edits("notes.py", "x = 1\n"))
        self.assertIn("CRITICAL risk. Do you allow it?", self.edits("pay.py", "RATE = 2\n"))
        self.assertTrue(self.said(RULES))

    # Anything else.

    BROKEN = {
        ".atipspec/specs/open.md": "---\ncapability: x\n# never closed\n",
        ".atipspec/specs/title.md": '---\ntitle: "\\ud800"\n---\n# T\n',
        ".atipspec/decisions/latin.md": b"---\nstatus: accepted\n---\n# Decisi\xf3n\n",
        ".atipspec/glossary.md": b"\xff\xfe\x00",
        ".atipspec/memory/list.json": "[]",
        ".atipspec/memory/types.json": '{"id": "types", "kind": [], "state": {}, "scope": [], "text": 1}',
        ".atipspec/memory/other.json": json.dumps({**POLICY, "id": "another"}),
        ".atipspec/memory/twice.json": '{"id": "twice", "id": "twice"}',
        ".atipspec/memory/half.json": json.dumps({"id": "half", "kind": "decision", "state": "current", "scope": "workspace", "text": "\ud800"}),
        ".atipspec/memory/deep.json": "[" * 200_000,
        ".atipspec/memory/large.json": " " * 1_000_001,
        "api/twice.json": '{"openapi": "3.0.0", "openapi": "3.0.0"}',
        "api/types.json": '{"openapi": "3.0.0", "paths": {"/a": {"get": {"responses": [1], "parameters": {"a": 1}}}}}',
        "api/names.json": '{"openapi": "3.0.0", "paths": {"/a": {"get": {"operationId": "\\ud800"}}}}',
        "api/deep.json": '{"openapi": ' + "[" * 200_000,
        "deep.py": "x = " + "-" * 200_000 + "1\n",
        "nested.py": "x = " + "(" * 5_000 + ")" * 5_000 + "\n",
        "zero.py": b"x = 1\x00\n",
        "auth/login.py": b"\xff\xfe\x00def login():",
    }

    def test_nothing_that_a_file_holds_stops_the_others(self):
        self.command("index")
        for number, (path, content) in enumerate(self.BROKEN.items()):
            with self.subTest(path):
                target = self.root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content if isinstance(content, bytes) else content.encode())
                self.assertIsNone(self.edits("pay.py", f"RATE = {number}\n"))
                self.command("index")
                if path.startswith(".atipspec/"):
                    self.assertTrue(self.said(path))
                target.unlink()
                self.command("index")

    def test_a_contract_whose_source_cannot_be_read_stops_nothing_else(self):
        contract = {"id": "api", "kind": "contract", "state": "current", "scope": "workspace", "text": "The API", "provider": "root",
                    "exports": {"list": "GET /a"}, "requires": {}, "source": "api/signatures.json"}
        self.write(".atipspec/memory/api.json", json.dumps(contract))
        for number, source in enumerate(('{"list": "GET /a"', "[]", '{"list": 1}', '{"openapi": "3.0.0", "paths": {"/a": {"get": {"responses": [1]}}}}',
                                         " " * 1_000_001)):
            with self.subTest(source[:60]):
                self.write("api/signatures.json", source)
                self.assertIsNone(self.said(".atipspec/memory/api.json"))
                self.assertIn("mem:api: api/signatures.json cannot be read", str(self.command("index")["issues"]))
                self.assertIsNone(self.edits("pay.py", f"RATE = {number}\n"))

    def test_names_that_differ_only_in_case_or_in_how_they_are_written(self):
        for number, name in enumerate(("Pay.json", unicodedata.normalize("NFD", "decisión.json"), unicodedata.normalize("NFC", "decisión.json"))):
            with self.subTest(name):
                self.write(RULES, json.dumps(POLICY))
                self.save()
                self.write(f".atipspec/memory/{name}", json.dumps(POLICY))
                if name == "Pay.json":  # as a clone of a project where both are kept, in a disk that takes them for one
                    held = self.git("hash-object", "-w", RULES).strip()
                    self.git("update-index", "--add", "--cacheinfo", f"100644,{held},.atipspec/memory/{name}")
                self.command("index")
                self.assertIsNone(self.edits("notes.py", f"x = {number}\n"))
        for name in ("Notes.md", "notes.md", unicodedata.normalize("NFD", "nótes.md"), unicodedata.normalize("NFC", "nótes.md")):
            self.write(f".atipspec/specs/{name}", PAGE)
        self.command("index")
        self.assertIsNone(self.edits("notes.py", "x = 9\n"))

    def test_rules_that_git_names_in_another_way_are_not_missing(self):
        """Git keeps the name that a commit gave the file, and some disks take it for the one that is there."""
        for there, known in (("Pay.json", "pay.json"), ("pay.json", "Pay.json"),
                             *(tuple(unicodedata.normalize(form, "decisión.json") for form in forms) for forms in (("NFC", "NFD"), ("NFD", "NFC")))):
            with self.subTest(there=there, known=known):
                shutil.rmtree(self.root / ".atipspec/memory", ignore_errors=True)
                self.write(f".atipspec/memory/{there}", json.dumps(POLICY))
                if not (self.root / f".atipspec/memory/{known}").exists():
                    continue  # another file, in this disk
                with patch("atipspec.harness.index.inventory", side_effect=lambda *_, known=known: iter([f".atipspec/memory/{known}"])):
                    self.command("index")

    def test_files_at_random_never_stop_the_others(self):
        chance = random.Random(8)
        good = json.dumps({"openapi": "3.0.0", "paths": {"/a": {"get": {"operationId": "a", "parameters": [{"name": "q", "in": "query",
                           "schema": {"type": "object", "required": ["b"], "properties": {"b": {"enum": [1]}}}}], "responses": {"200": {"content": {}}}}}}})
        kinds = {SPEC: PAGE + MINE, ".atipspec/decisions/one.md": "---\nstatus: accepted\naffects: [notes]\n---\n# One\n", ".atipspec/contract.md": "# C\n",
                 RULES: json.dumps(POLICY, indent=1), "api/openapi.json": good, "view.ts": "import { a } from './b'\nexport function f() { return a() }\n",
                 "work.py": "import notes\n\n\ndef f(a):\n    '''Doc'''\n    return notes.add(a, [1])\n"}
        pieces = ["<<<<<<< HEAD\n", "=======\n", ">>>>>>> theirs\n", "---\n", "### REQ-001: X\n", "- AC-001: x\n", "\0", "\ud800", "\\ud800", "\u2028", "\r",
                  "{", "}", "[", "]", '"', "null", "[]", "{}", "1e999", "NaN", "```\n", "<!--", "-->", "def f(): pass\n", "é", "e\u0301", ":", "#", "\t"]
        self.command("index")  # it sees that there are no rules yet: of those that it cannot know, it asks
        for turn in range(60):
            for path, text in kinds.items():
                for _ in range(chance.randrange(1, 5)):
                    start = chance.randrange(len(text) + 1)
                    text = text[:start] + chance.choice(pieces) * chance.choice((1, 1, 2)) + text[min(len(text), start + chance.choice((0, 0, 1, 9))):]
                target = self.root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(text.encode("utf-8", "surrogatepass"))
            with self.subTest(turn=turn):
                self.command("status")
                if not turn % 10:
                    self.assertIsNone(self.edits("notes.py", f"x = {turn}\n"))


if __name__ == "__main__":
    unittest.main()
