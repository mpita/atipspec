"""A project with many specifications. A work keeps of them what nothing else will say later, and no more: what each one says is in the
commit where it began, and who reads one page does not read them all. What a person is asked, and what is refused, is as it was when
each work had a copy of every page: each conversation is had in both ways."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.delivery import capability, living
from atipspec.harness import criteria, specs, tracking
from atipspec.harness.records import started, unseal
from atipspec.harness.store import connect
from tests import test_daily_flow as daily
from tests.test_chat_decisions import PNG, Chat
from tests.test_copies_of_pages import MORE, Pages, code, page, place
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, NEW, PAGE
from tests.test_risk_and_approval import git_in

REAL_BEGINS = specs.begins


def as_earlier_versions(db, ws):
    """What AtipSpec 1.0 kept in each work: what every page says, and the whole digest of the code that it names."""
    return {"specs": {ref: (its := specs.shape(ws, ref)) and {**its, "held": specs._held(db, ref)} for ref in specs.every(db)}}


def plain(said):
    """An answer without what changes each time."""
    return re.sub(r"toolu_\d+|(?<![0-9a-f])[0-9a-f]{12,64}(?![0-9a-f])|\d{4}-\d\d-\d\dT[\d:.]+Z?", "-", json.dumps(said, sort_keys=True))


class Works(Pages):
    def record(self, session="claude-1"):
        """What the work of this session keeps of how it began, as it is stored."""
        return unseal(self.ws, "execution", self.tasks(session)[0]["execution"])

    def asked(self):
        """What a person is asked now about specifications, and what of it asks for something else."""
        with connect(self.ws) as db:
            task = tracking.load_task(db, self.tasks()[0]["id"])
            found = specs.changes(db, self.ws, task, started(self.ws, task, db))
            return {ref: sorted(specs._differ(old, new)) for ref, (old, new) in found.items()}


class WhatAWorkKeeps(Works):
    """With pages as long as those of a real project, and a link to code in each one of their criteria."""

    PAGES, CRITERIA = 160, 9

    def setUp(self):
        super().setUp()
        for number in range(self.PAGES):
            self.write(f"area/a{number}.py", code(number) + "".join(f"\n\ndef rule_{n}(days):\n    return days + {n}\n" for n in range(3, self.CRITERIA + 1)))
            self.write(place(number), page(number, "".join(
                f"- AC-{n:03}: who closes the month sees what changed since the day {n}, who changed it and when, also if nobody had looked at it before, and can go back to it "
                f"without asking anybody, in the shop where they are and in no other\n  - Test: tests/test_a{number}.py::test_kept\n  - Code: area/a{number}.py#rule_{n}\n"
                for n in range(3, self.CRITERIA + 1))))
        self.git("commit", "-qam", "as those of a real project")
        self.command("index")

    def test_a_small_work_takes_little_whatever_the_number_of_pages(self):
        self.prompt("Keep the prices for a hundred days")
        self.assertIsNone(self.shell("python3 tools/look.py")[0])  # it names no file: what there was is kept too
        with connect(self.ws) as db:
            self.assertLess(sum(len(value) for key, value in db.execute("SELECT key,value FROM state.kept")), 100_000)
        self.assertIsNone(self.edit("area/a0.py", code(0, 100)))
        self.hook("Stop", "claude-1", stop_hook_active=False)
        self.agent("finish")
        records = sum(path.stat().st_size for path in (self.root / ".atipspec/state/records").rglob("*.json"))
        with connect(self.ws) as db:
            bodies = sum(len(body) for body, in db.execute("SELECT body FROM tasks"))
        self.assertLess(records + bodies, 100_000)
        self.assertGreater(sum(path.stat().st_size for path in (self.root / ".atipspec/specs").glob("*.md")), 400_000)
        self.assertEqual(self.record()["specs"], {})
        self.assertEqual(len(self.record()["before"]), self.command("index")["files"])  # what an earlier version compares with is all there


class Both(Works):
    """Each conversation with what a work keeps now, and with what it kept before."""

    def ways(self, conversation, **more):
        answers = {}
        for way, begins in (("now", REAL_BEGINS), ("before", as_earlier_versions)):
            with self.subTest(way, **more):
                self.setUp()
                with patch.object(specs, "begins", begins):
                    answers[way] = plain(conversation())
        self.assertEqual(answers.get("now"), answers.get("before"), more)
        return answers["now"]

    def small(self, number=0, days=100):
        """A work that begins with something else."""
        self.prompt("Keep the prices for a hundred days")
        self.assertIsNone(self.edit(f"area/a{number}.py", code(number, days)))

    def allowed(self, line, act):
        """The client asks before this line, and a person lets it run."""
        call = {"tool_name": "Bash", "tool_input": {"command": line}, "tool_use_id": self.call_id()}
        said = self.hook("PreToolUse", "claude-1", **call)["hookSpecificOutput"]
        self.assertEqual(said["permissionDecision"], "ask", said)
        act()
        return said, self.hook("PostToolUse", "claude-1", **call)

    def teammate(self):
        """A clone of this repository, that is its remote."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        there = Path(folder.name).resolve() / "there"
        self.git("clone", "-q", ".", str(there))
        self.git("remote", "add", "origin", str(there))
        self.git("fetch", "-q", "origin")

        def theirs(path, text):
            target = there / path
            target.unlink() if text is None else target.write_text(text, encoding="utf-8", newline="\n")
            git_in(there, "add", "-A")
            git_in(there, "commit", "-qm", "theirs")
            self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
            self.command("index")
        return theirs

    def go_on(self, number=3):
        """What the client shows before the next change, and how the work ends."""
        said = self.edit(f"area/a{number}.py", code(number, 30))
        return said, self.asked(), self.agent("finish")


class TheSameAnswers(Both):
    def test_a_page_that_the_work_touches_later(self):
        def conversation():
            self.small()
            self.edit(place(3, "drafts"), page(3, MORE))
            said = self.go_on()
            self.assertIn("AC-003", said[0])
            self.assertNotIn("AC-001", said[0])  # only what it adds
            self.assertEqual(said[1], {f"file:root:{place(3)}": ["AC-003"]})
            return said
        self.ways(conversation)

    def test_one_that_changes_what_another_work_left_waiting(self):
        """The draft was there when the work began: what is in it is asked whole, whoever wrote each part."""
        def conversation():
            self.write(place(3, "drafts"), page(3, MORE))
            self.command("index")
            self.small()
            self.edit(place(3, "drafts"), page(3, MORE + "- AC-004: nor above a thousand\n"))
            said = self.go_on()
            self.assertEqual(said[1], {f"file:root:{place(3)}": ["AC-003", "AC-004"]})
            return said
        self.ways(conversation)

    def test_one_that_a_teammate_changes(self):
        for mine in (None, MORE):
            def conversation(mine=mine):
                theirs = self.teammate()
                self.small()
                self.git("commit", "-qam", "mine")
                theirs(place(3), page(3).replace("ninety days", "a hundred days"))
                if mine:
                    self.edit(place(3, "drafts"), page(3, mine).replace("ninety days", "a hundred days"))
                said = self.go_on()
                self.assertEqual(said[1], {f"file:root:{place(3)}": ["AC-003"]} if mine else {})
                return said
            self.ways(conversation, mine=mine)

    def test_one_that_is_deleted(self):
        for who in ("the assistant", "a teammate"):
            def conversation(who=who):
                theirs = self.teammate()
                self.small()
                self.git("commit", "-qam", "mine")
                if who == "a teammate":
                    theirs(place(3), None)
                else:
                    self.allowed(f"rm {place(3)}", (self.root / place(3)).unlink)
                said = self.go_on()
                self.assertEqual({ref: its[1:3] for ref, its in said[1].items()}, {f"file:root:{place(3)}": ["AC-001", "AC-002"]} if who == "the assistant" else {})
                return said
            self.ways(conversation, who=who)

    def test_another_branch(self):
        """Also one without a commit, and the folder of Git that goes away: Git has nothing to compare the pages with, and they are there."""
        for how in ("other", "new", "gone"):
            def conversation(how=how):
                if how == "other":
                    self.git("switch", "-qc", "other")
                    self.write(place(3), page(3).replace("ninety days", "forty days"))
                    self.git("commit", "-qam", "other")
                    self.git("switch", "-q", "main")
                    self.command("index")
                self.small()
                self.git("commit", "-qam", "mine")
                if how == "gone":
                    shutil.rmtree(self.root / ".git")
                else:
                    self.shell("git switch other", run=lambda: self.git("switch", "-q", *(["--orphan", "new"] if how == "new" else ["other"])))
                if how == "new":
                    self.git("checkout", "-q", "main", "--", ".")
                self.command("index")
                if how != "other":  # the work is stopped until a person looks at it
                    self.assertIn("the branch changed", self.edit(place(3, "drafts"), ""))
                    code_, text = self.cli_as(["resume", self.tasks()[0]["id"], "--reconcile", "--session", "claude-1", "--client", "claude"], person=True)
                    self.assertEqual(code_, 0, text)
                self.edit(place(3, "drafts"), (self.read(place(3)) or "") + MORE)
                said = self.go_on()
                # What the other branch has and this one did not is asked too, as nobody else made that commit.
                self.assertEqual(said[1].get(f"file:root:{place(3)}"), ["AC-001", "AC-003"] if how == "other" else ["AC-003"])
                return said
            self.ways(conversation, how=how)

    def test_without_a_commit_or_without_git(self):
        for git in ("no commit", "no Git"):
            def conversation(git=git):
                shutil.rmtree(self.root / ".git")
                if git == "no commit":
                    self.git("init", "-q", "-b", "main")
                self.command("index")
                self.small()
                self.assertEqual({*self.record()["specs"]}, {f"file:root:{place(n)}" for n in range(self.PAGES)})  # nothing else has them
                self.assertEqual(self.record().get("held", {}), {})  # and what each one names goes with it
                self.edit(place(3, "drafts"), page(3, MORE))
                said = self.go_on()
                self.assertEqual(said[1], {f"file:root:{place(3)}": ["AC-003"]})
                return said
            self.ways(conversation, git=git)

    def test_code_that_changes_while_its_page_does_not(self):
        for text, moved in ((code(3, 30), True), (code(3, note="    # as agreed in March\n"), False)):  # a comment changes nothing of it
            def conversation(text=text, moved=moved):
                self.prompt("Look at how long it is kept")
                self.edit("area/a3.py", text)
                _, said = self.agent("finish")
                self.assertEqual("area/a3.py changed and it did not" in said, moved, said)
                return said
            self.ways(conversation, moved=moved)

    def test_the_file_that_changed_among_those_that_a_page_names(self):
        def conversation():
            self.write(place(3), page(3, MORE + "  - Code: area/a5.py#kept\n  - Code: area/a6.py\n  - Code: area/later.py\n"))
            self.git("commit", "-qam", "three files")
            self.command("index")
            self.prompt("Look at how long it is kept")
            self.edit("area/a5.py", code(5, 30))
            self.edit("area/later.py", code(7))  # it was not there when the work began: nothing says that it changed
            _, said = self.agent("finish")
            self.assertIn("a3.md AC-003: area/a5.py changed and it did not", said)
            self.git("add", "-A")
            self.git("commit", "-qm", "mine")
            theirs = self.teammate()
            self.prompt("And how the others are seen")
            self.edit("area/a6.py", code(6, 30))
            theirs(place(3), page(3, MORE + "  - Code: area/a6.py\n  - Code: area/a7.py#seen\n"))  # meanwhile, it names others
            self.edit("area/a7.py", code(8))
            _, more = self.agent("finish")
            self.assertIn("a3.md AC-003: area/a6.py changed and it did not", more)
            return said, more
        self.ways(conversation)

    def test_what_a_command_with_no_work_changed(self):
        def conversation():
            self.prompt("Run the generator")
            self.shell("python3 tools/make.py", run=lambda: self.write("area/a3.py", code(3, 30)))
            _, said = self.agent("finish")
            self.assertIn("area/a3.py changed and it did not", said)
            self.edit(place(4, "drafts"), page(4, MORE))
            return said, self.edit("area/a4.py", code(4, 30)), self.asked()
        self.ways(conversation)


class AWorkOfAnotherVersion(Both):
    """It began with one version, and goes on with another."""

    def test_it_began_with_an_earlier_one(self):
        def conversation():
            with patch.object(specs, "begins", as_earlier_versions):
                self.small()
                self.assertEqual(len(self.record()["specs"]), self.PAGES)
            self.edit(place(3, "drafts"), page(3, MORE))
            return self.go_on()
        self.assertIn("AC-003", self.ways(conversation))

    def test_a_command_that_an_earlier_one_was_following(self):
        def conversation():
            self.prompt("Run the generator")
            call = {"tool_name": "Bash", "tool_input": {"command": "python3 tools/make.py"}, "tool_use_id": "1"}
            with patch.object(specs, "begins", as_earlier_versions):
                self.hook("PreToolUse", "claude-1", **call)
            self.write("area/a3.py", code(3, 30))
            self.hook("PostToolUse", "claude-1", **call)
            _, said = self.agent("finish")
            self.assertIn("area/a3.py changed and it did not", said)
            return said
        self.ways(conversation)


class TheEndOfAWork(Pages):
    """It says which specifications are half done, and to know it only reads those that may be."""

    def test_what_nobody_touched_is_not_read(self):
        self.old()
        self.prompt("Keep the prices for a hundred days")
        self.edit("area/a0.py", code(0, 100))
        self.assertEqual({*self.reads(lambda: self.agent("finish"))} - {"a0.md"}, set())  # the one that names what changed

    def finished(self, *refs, **note):
        """Works that ended and noted these pages as they are now, as each one that wrote them does: in all of them, without others."""
        with connect(self.ws) as db:
            task = json.loads(db.execute("SELECT body FROM tasks").fetchone()[0])
            left = {ref: {**specs.noted(db, ref, specs.shape(self.ws, ref)), **note} for ref in refs or specs.every(db)}
            db.execute("UPDATE tasks SET body=? WHERE id=?", (json.dumps({**task, "_left": {**(task.get("_left") or {}), **left}}), task["id"]))

    def test_what_other_works_finished_is_not_read_again(self):
        """In a project that grew with AtipSpec every page has such a note."""
        self.old()
        self.prompt("Keep the prices for a hundred days")
        self.edit("area/a0.py", code(0, 100))
        self.agent("finish")
        self.finished()
        self.git("commit", "-qam", "mine")
        self.command("index")
        self.prompt("And for a hundred and twenty")
        self.edit("area/a0.py", code(0, 120))
        self.assertEqual({*self.reads(lambda: self.agent("finish"))} - {"a0.md"}, set())
        # One that says another thing since then, one that was seen half done, one that is not there any more, and one that was not there when a
        # work took it and asks for nothing yet: it is as if all of them were read.
        self.write(place(3), page(3, MORE))
        (self.root / place(5)).unlink()
        self.write(place(6), "---\ncapability: later\n---\n\n# Later\n")
        self.git("commit", "-qam", "by hand")
        self.command("index")
        refs = [f"file:root:{place(number)}" for number in (3, 4, 5, 6)]
        self.finished(refs[1], half=[specs._mark(specs.shape(self.ws, refs[1]))])
        self.finished(refs[3], spec={})
        with connect(self.ws) as db:
            task = tracking.load_task(db, self.tasks()[0]["id"])
            self.assertEqual(specs._to_look_at(db, self.ws, task), {*refs})
            all_of_them = specs.half(db, self.ws, {**task}, {*specs.every(db), *refs} - specs._own(task)[0])
            self.assertEqual(specs.half(db, self.ws, {**task}, {*refs}), all_of_them)
            self.assertEqual({*all_of_them}, {refs[0], *refs[2:]})

    def test_the_folders_are_looked_at_once_for_all_of_them(self):
        """Where all of them have to be looked at, as with no Git."""
        self.prompt("Keep the prices for a hundred days")
        self.edit("area/a0.py", code(0, 100))
        self.agent("finish")
        self.finished()
        self.write(place(1, "drafts"), page(1, MORE))
        self.command("index")
        found, real = [], (os.listdir, os.scandir)
        with connect(self.ws) as db:
            task = tracking.load_task(db, self.tasks()[0]["id"])
            for refs in (sorted(specs.every(db))[1:3], specs.every(db)):
                looked = []
                with patch.object(os, "listdir", lambda path: looked.append(path) or real[0](path)), patch.object(
                        os, "scandir", lambda path: looked.append(path) or real[1](path)), patch.object(specs, "_notes", side_effect=specs._notes) as noted:
                    self.assertEqual([*specs.half(db, self.ws, {**task}, {*refs})], [f"file:root:{place(1)}"])
                found.append((len(looked), noted.call_count))  # nor is what every work noted gone through for each page
        self.assertEqual(found[0], found[1])

    def test_those_that_may_be_half_done(self):
        self.write(place(1), page(1, MORE))  # written by hand, and in no commit
        self.write(place(2, "drafts"), page(2, MORE))
        self.write(place(self.PAGES), page(self.PAGES))
        self.git("update-index", "--assume-unchanged", place(4))  # Git was told not to look at it
        self.write(place(4), page(4, MORE))
        self.command("index")
        self.prompt("Keep the prices for a hundred days")
        self.edit("area/a0.py", code(0, 100))
        with connect(self.ws) as db:
            task = tracking.load_task(db, self.tasks()[0]["id"])
            some = specs._to_look_at(db, self.ws, task)
            self.assertEqual(some, {f"file:root:{place(n)}" for n in (1, 2, 4, self.PAGES)})
            own = specs._own(task)[0]
            every = specs.half(db, self.ws, {**task}, {*specs.every(db)} - own)
            self.assertEqual(specs.half(db, self.ws, {**task}, some - own).keys(), every.keys())
        self.agent("finish")
        said = [check["detail"] for check in self.command("show", key=task["id"])["checks"] if "is half done" in check["detail"]]
        self.assertEqual([one.split()[0] for one in said], ["a1.md", f"a{self.PAGES}.md", "a2.md", "a4.md"])

    def test_all_of_them_when_git_cannot_say(self):
        self.prompt("Keep the prices for a hundred days")
        self.edit("area/a0.py", code(0, 100))
        for change in (patch.object(specs, "listed", side_effect=ValueError), patch.object(tracking, "commit_of", return_value=None)):
            with connect(self.ws) as db, change:
                task = tracking.load_task(db, self.tasks()[0]["id"])
                self.assertEqual(specs._to_look_at(db, self.ws, task), {*specs.every(db)})


class InBothClients(Chat):
    """A feature from the first word to its end, with a hundred pages and thirty drafts of other works in the project."""

    def test_a_feature_in_the_middle_of_many(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                self.at = at
                for number in range(100):
                    self.write(place(number), page(number))
                self.git("add", ".atipspec/specs")
                self.git("commit", "-qm", "pages")
                for number in range(30):
                    self.write(place(number, "drafts"), page(number, MORE))
                self.command("index")
                self.hook("SessionStart", *at, source="startup")
                self.proposed()
                self.assertIn("They accepted it, and it is recorded with their words. The specification is saved: .atipspec/specs/queue.md.", self.says("sí"))
                self.assertEqual(self.page(), BEFORE + NEW)
                self.built()
                (self.root / ".atipspec/tmp/phone.png").write_bytes(PNG)
                code, text = self.agent("finish", "--report", daily.REPORT, "--checked", "Chrome at 360 px: each row fits", "--evidence", ".atipspec/tmp/phone.png", session=at[0], name=at[1])
                self.assertEqual(code, 0, text)
                (task,) = self.tasks(at[0])
                self.assertEqual((task["status"], sorted(task["changed"])), ("completed", [f"file:root:{name}" for name in (PAGE, "queue_app.py", "tests/test_queue.py")]))
                self.assertEqual(len(self.command("approvals")), 1)
                self.no_window()
                for number in range(30):  # those of others wait as they were
                    self.assertEqual((self.read(place(number)), self.read(place(number, "drafts"))), (page(number), page(number, MORE)))
                self.assertLess(len(json.dumps(unseal(self.ws, "execution", task["execution"]))), 50_000)


class TheNameOfEachPage(unittest.TestCase):
    def test_its_first_lines_say_it_as_the_whole_page_does(self):
        """To know whether a new page is of something that has one already, the others are not read whole."""
        long = "x" * 6000
        for text in ("# One\n", "---\ncapability: notes\n---\n# One\n", "---\r\ncapability: 'the notes'\r\n---\r\n# One\r\n", "---\ncapability: 12\n---\n", "---\ncapability:\n---\n",
                     "---\ncapability: notes\nstatus: retired\n---\n", "---\ncapability: notes\nstatus: draft\n---\n", "---\ncapability: notes\n# One\n", "---\nnot a field\n---\n",
                     f"---\ncapability: notes\n---\n{long}\n", " ---\ncapability: notes\n---\n", ""):
            with self.subTest(text[:60]):
                self.assertEqual(capability(text), living(text, "notes.md")["capability"])


class EachFileOnce(Pages):
    """What the reports prove of every page is worked out with one reading of each file, and says the same."""

    def test_verify_reads_each_file_once(self):
        self.write("area/a1.py", code(1).replace("def seen", "def shown"))
        (self.root / "tests/test_a2.py").unlink()
        self.write("area/a3.py", "")
        (self.root / "area/a4.py").write_bytes(code(4).encode() + b"# \xff\n")  # no text: what it defines is not known
        self.write(place(5, "drafts"), page(5, MORE))
        self.command("index")
        seen, real = [], Path.read_bytes
        with connect(self.ws) as db, patch.object(Path, "read_bytes", lambda path: seen.append(path) or real(path)):
            found = criteria.evaluate(db, self.ws)
        self.assertEqual([path.name for path in {*seen} if seen.count(path) > 1 and path.suffix == ".py"], [])
        pages = {one["path"]: one for one in found["specifications"]}
        self.assertEqual({path: one["lost_code"] for path, one in pages.items() if one["lost_code"]}, {
            place(1): ["area/a1.py#seen"], place(3): ["area/a3.py#kept", "area/a3.py#seen"], place(4): ["area/a4.py#kept", "area/a4.py#seen"]})
        self.assertEqual({path for path, one in pages.items() if {c["state"] for c in one["criteria"]} != {"NOT_RUN"}}, {place(2)})
        self.assertEqual([c["state"] for c in pages[place(2)]["criteria"]], ["GONE", "GONE"])
        self.assertEqual(len(pages[place(5)]["criteria"]), 2)  # what waits says nothing here


if __name__ == "__main__":
    unittest.main()
