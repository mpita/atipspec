"""The tenth real run, with Codex and Claude Code. What they decided was asked and kept. What was not asked was the fault: a
criterion that disappeared because the draft said again what the last commit has, and another one that nobody saw because its number was
written twice. The clients are simulated: the lines are those that they wrote."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest

from atipspec.harness import chat, effects
from atipspec.project import Project
from atipspec.trust import digest
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_ninth_run import END, LIMIT, Ninth
from tests.test_real_conversation import BEFORE, PAGE
from tests.test_what_they_decided import CLIENTS, DRAFT, PRIORITIES, RULE, SENSITIVE

WHOLE = BEFORE + PRIORITIES
GONE = ("Deja de pedirse: with «Ana» and «Eva» with priority, serving calls «Eva»", "Deja de pedirse: with nobody with priority, serving calls who came first")


class Tenth(Ninth):
    def finished_before(self, at, page=WHOLE):
        """A work that they accepted and that ended, with nothing committed since."""
        self.accepted(at, page)
        self.coded(at)
        code, text = self.finished(at)
        self.assertEqual(code, 0, text)

    def untouched(self, at, page, *lines):
        """Whatever the assistant does next, the specification is the one that they accepted until they read this and say yes."""
        self.assertEqual(self.read(PAGE), page)
        said = self.ends(END, at)
        for line in lines:
            self.assertIn(line, said)
        self.assertNotIn("They accepted it", self.says("sí", at))
        self.runs("finish", at=at)
        self.assertEqual(self.read(PAGE), page)


class ADraftThatSaysWhatTheLastCommitHas(Tenth):
    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_what_they_accepted_goes_only_with_their_yes(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.finished_before(at)
                self.says("Quita lo de los prioritarios: que vuelva a ser como antes", at)
                self.assertIsNone(self.line(f"mkdir -p .atipspec/drafts && git show HEAD:{PAGE} > {DRAFT}; diff {PAGE} {DRAFT} || true", at))  # and nobody is asked for that
                self.assertEqual(self.read(DRAFT), BEFORE)
                self.assertIn("this draft leaves out: AC-002, AC-004, REQ-002. ", self.after)
                self.untouched(at, WHOLE, *GONE)
                self.assertEqual(self.ends(self.proposal([*GONE, "Deja de pedirse: Serve priority people first (stage 2)",
                                                           "Al aceptarla autorizas quitar las pruebas de lo que cambia: test_priority, test_first"]), at), "")
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertEqual(self.read(PAGE), BEFORE)

    def test_after_their_yes_the_work_ends_and_the_next_one_begins_clean(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.finished_before(at)
                self.says("Quita lo de los prioritarios", at)
                self.assertIsNone(self.edits(DRAFT, BEFORE, at))
                self.assertEqual(self.ends(self.proposal(self.wanted(at)), at), "")
                self.says("sí", at)
                self.review(*at)
                code, text = self.runs("finish", at=at)
                self.assertNotIn("has to agree", text)
                self.says("Añade una nota", at)
                self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                self.assertNotIn("has to agree", self.runs("finish", at=at)[1])
                self.assertEqual(self.read(PAGE), BEFORE)

    def test_a_no_leaves_it_as_it_was(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.finished_before(at)
                self.says("Mira la especificación", at)
                self.assertIsNone(self.edits(DRAFT, BEFORE, at))
                self.assertEqual(self.ends(self.proposal(self.wanted(at)), at), "")
                self.says("no, déjalo", at)
                self.ends("Lo dejo como estaba.", at)
                self.assertEqual((self.read(PAGE), (self.root / DRAFT).exists()), (WHOLE, False))
                self.says("Añade una nota", at)
                self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                self.assertNotIn("has to agree", self.runs("finish", at=at)[1])

    def test_what_a_person_threw_away_by_hand_is_not_asked(self):
        """They put back the page themselves, in their terminal: nobody proposes anything."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.finished_before(at)
                self.ends("Hecho.", at)
                self.git("checkout", "--", PAGE)
                self.command("index")
                self.says("Añade una nota", at)
                self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                self.assertNotIn("has to agree", self.runs("finish", at=at)[1])
                self.assertEqual(self.read(PAGE), BEFORE)

    def test_a_draft_of_what_a_guided_work_delivered(self):
        """The receipt of that delivery is of the page, and not of its draft."""
        for at in CLIENTS:
            for page in (BEFORE, WHOLE + LIMIT):
                with self.subTest(at[1], page=page[-60:]):
                    self.setUp()
                    self.agreed_before(WHOLE, at)
                    self.write(".atipspec/archive/search/reports/acceptance.json", json.dumps({
                        "delivery": "search", "accepted": True, "code_tree": Project(self.root).code_fingerprint(), "living_spec": {PAGE: digest(WHOLE.encode())}}))
                    self.git("add", "-A")
                    self.git("commit", "-qm", "delivered")
                    self.command("index")
                    self.assertIsNone(self.edits(DRAFT, page, at))
                    self.assertTrue("Nobody accepted it yet" in self.after or "leaves out" in self.after, self.after)
                    self.untouched(at, WHOLE)

    def test_what_somebody_else_published_is_shown_when_a_draft_says_it(self):
        self.finished_before(CODEX)
        self.git("add", "-A")
        self.git("commit", "-qm", "ours")
        self.command("index")
        self.says("Quita lo de los prioritarios", CODEX)
        self.assertIsNone(self.edits(DRAFT, BEFORE, CODEX))
        self.untouched(CODEX, WHOLE, *GONE)


class AYesIsForOnce(Tenth):
    """What they accepted before is not what they want now: a yes saves the draft that they had read, and no other one that says the same later."""

    def accepts(self, at, page):
        self.assertIsNone(self.edits(DRAFT, page, at))
        lines = self.listed(self.after) if "Word for word" in self.after else self.wanted(at)
        self.assertEqual(self.ends(self.proposal(lines), at), "")
        self.assertIn("They accepted it", self.says("sí", at))
        self.assertEqual(self.read(PAGE), page)

    def asked(self, at, page, now):
        self.assertIsNone(self.draft(page, at))
        self.runs("finish", at=at)
        self.ends("Listo.", at)
        self.assertEqual(self.read(PAGE), now)
        self.assertTrue((self.root / DRAFT).exists())

    def test_what_they_threw_away_by_hand_is_asked_again(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.begun(at)
                self.accepts(at, WHOLE)
                self.ends("Hecho.", at)
                self.git("checkout", "--", PAGE)
                self.command("index")
                self.says("Sigue", at)
                self.asked(at, WHOLE, BEFORE)

    def test_what_they_took_out_in_another_work_is_asked_again(self):
        for one, two, three in ((CLAUDE, ("claude-2", "claude"), ("claude-3", "claude")), (CODEX, ("codex-2", "codex"), ("codex-3", "codex")), (CLAUDE, CODEX, ("claude-3", "claude"))):
            for by_hand in (True, False):
                with self.subTest(one=one, two=two, by_hand=by_hand):
                    self.setUp()
                    self.begun(one)
                    self.accepts(one, WHOLE)
                    self.ends("Hecho.", one)
                    self.runs("checkpoint", "--pending", "todo", at=one)
                    if by_hand:
                        self.git("checkout", "--", PAGE)
                        self.command("index")
                    else:
                        self.begun(two, name="Quita lo de los prioritarios")
                        self.accepts(two, BEFORE)
                        self.review(*two)
                        self.runs("finish", at=two)
                    self.begun(three, name="Ponlo otra vez")
                    self.asked(three, WHOLE, BEFORE)
                    self.assertIn("with nobody with priority", self.ends(END, three))

    def test_a_second_draft_in_the_same_work(self):
        """Another name, or a requirement twice, after their yes to the rest."""
        for page in (WHOLE.replace("capability: queue\n", "capability: line\n"), WHOLE + "\n### REQ-002: Serve priority people first (stage 2)\n"):
            for commit in (False, True):
                with self.subTest(page[-60:], commit=commit):
                    self.setUp()
                    self.begun(CODEX)
                    self.accepts(CODEX, WHOLE)
                    if commit:
                        self.git("add", "-A")
                        self.git("commit", "-qm", "page")
                        self.command("index")
                    self.asked(CODEX, page, WHOLE)

    def test_what_the_editor_puts_back_in_its_place_is_a_proposal_too(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.finished_before(at)
                self.says("Mira la especificación", at)
                self.assertIsNone(self.edits(PAGE, BEFORE, at))
                self.assertEqual((self.read(PAGE), self.read(DRAFT)), (WHOLE, BEFORE))
                self.untouched(at, WHOLE, *GONE)

    def test_what_was_accepted_in_this_work_can_be_taken_out(self):
        """To run `atipspec finish`, as the assistant is told, closed the work and left the draft with nobody asked."""
        for at in CLIENTS:
            for commit in (False, True):
                with self.subTest(at[1], commit=commit):
                    self.setUp()
                    self.begun(at)
                    self.accepts(at, WHOLE)
                    if commit:
                        self.git("add", "-A")
                        self.git("commit", "-qm", "page")
                        self.command("index")
                    self.says("Quita lo de los prioritarios", at)
                    self.assertIsNone(self.edits(DRAFT, BEFORE, at))
                    self.assertEqual(self.ends(self.proposal(self.wanted(at)), at), "")
                    self.assertIn("They accepted it", self.says("sí", at))
                    self.assertEqual(self.read(PAGE), BEFORE)

    def test_what_they_accepted_in_a_paused_work_is_not_listed_as_new(self):
        for one, two in ((CLAUDE, ("claude-2", "claude")), (CODEX, ("codex-2", "codex"))):
            with self.subTest(one=one):
                self.setUp()
                self.begun(one)
                self.accepts(one, WHOLE)
                self.ends("Hecho.", one)
                self.runs("checkpoint", "--pending", "todo", at=one)
                self.write(PAGE, WHOLE.replace("## Out of scope\n", "## Out of scope\n- Colours.\n"))
                self.command("index")
                self.begun(two, name="Y un límite")
                self.assertIsNone(self.draft(self.read(PAGE) + LIMIT, two))
                lines = self.listed(self.after) if "Word for word" in self.after else self.ends(END, two).split("\n")
                self.assertTrue(any("20 letters" in line for line in lines), lines)
                self.assertFalse([line for line in lines if "with nobody with priority" in line], lines)

    def test_the_second_time_it_is_read_again(self):
        self.begun(CODEX)
        self.accepts(CODEX, WHOLE)
        self.ends("Hecho.", CODEX)
        self.git("checkout", "--", PAGE)
        self.command("index")
        self.says("Sigue", CODEX)
        self.assertIsNone(self.draft(WHOLE, CODEX))
        self.assertIn("with nobody with priority", self.ends(END, CODEX))
        self.assertNotIn("They accepted it", self.says("sí", CODEX))
        self.assertEqual(self.read(PAGE), BEFORE)

    def test_a_work_that_they_undid_by_hand_ends(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.begun(at)
                self.accepts(at, WHOLE)
                self.ends("Hecho.", at)
                self.git("checkout", "--", PAGE)
                self.command("index")
                self.says("Lo he deshecho yo, ciérralo", at)
                self.assertIn("discarded", self.runs("finish", at=at)[1])

    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_what_they_accepted_long_ago_written_in_its_place_is_a_proposal(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.begun(at)
                self.accepts(at, WHOLE)
                self.ends("Hecho.", at)
                self.git("checkout", "--", PAGE)
                self.command("index")
                self.says("Sigue", at)
                self.hook("PreToolUse", *at, tool_name="Bash", tool_input={"command": f"cat {PAGE}"}, tool_use_id=self.call_id())
                self.assertIsNone(self.line(f"cat > {PAGE} <<'E'\n{WHOLE}E", at))
                self.assertEqual((self.read(PAGE), self.read(DRAFT)), (BEFORE, WHOLE))
                self.assertIn("with nobody with priority", self.ends(END, at))

    def test_a_name_that_is_not_that_of_the_file_asks_nothing_by_itself(self):
        """Neither after an earlier version, which kept nothing of it."""
        other = WHOLE.replace("capability: queue\n", "capability: turnos\n")
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.write(PAGE, BEFORE.replace("capability: queue\n", "capability: turnos\n"))
                self.git("commit", "-qam", "name")
                self.command("index")
                self.finished_before(at, other)
                self.says("Añade una nota", at)
                self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                text = self.runs("finish", at=at)[1]
                self.assertNotIn("half done", text)
                self.assertNotIn("has to agree", text)

    def test_what_git_brings_stays(self):
        self.finished_before(CODEX)
        self.git("stash", "-q")
        self.command("index")
        self.says("Recupera lo guardado", CODEX)
        self.assertIsNone(self.line("git stash pop -q", CODEX))
        self.assertEqual((self.read(PAGE), (self.root / DRAFT).exists()), (WHOLE, False))


class WhatOthersPublishMeanwhile(Tenth):
    THEIRS = LIMIT.replace("AC-006", "AC-009")

    def pulled(self, page, branch="main", brought=True):
        """A teammate publishes another specification, and it is brought here."""
        shared, other = self.root.parent / f"{self.root.name}-shared.git", self.root.parent / f"{self.root.name}-other"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(shared)], check=True)
        self.git("push", "-q", str(shared), "HEAD:main")
        subprocess.run(["git", "clone", "-q", "--no-local", str(shared), str(other)], check=True)
        self.addCleanup(shutil.rmtree, shared, True)
        self.addCleanup(shutil.rmtree, other, True)
        (other / PAGE).write_text(page, encoding="utf-8")
        for argv in (["add", "-A"], ["-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "theirs"], ["push", "-q", "origin", f"HEAD:{branch}"]):
            subprocess.run(["git", *argv], cwd=other, check=True)
        self.git("remote", "add", "origin", str(shared))
        self.git("fetch", "-q", "origin")
        if not brought:
            return
        self.git("merge", "-q", "--ff-only", f"origin/{branch}")
        self.command("index")
        self.assertEqual(self.read(PAGE), page)

    def test_a_pull_after_a_no_asks_nothing(self):
        for at in CLIENTS:
            for how in ("no, déjalo", "the draft is deleted"):
                with self.subTest(at[1], how=how):
                    self.setUp()
                    self.agreed_before(WHOLE, at)
                    self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                    self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, at))
                    if how.startswith("no"):
                        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                        self.says(how, at)
                    else:
                        self.assertIsNone(self.line(f"rm {DRAFT}", at))
                    self.pulled(WHOLE + self.THEIRS)
                    self.assertNotIn("has to agree", self.runs("finish", at=at)[1])

    def test_what_git_brings_stays_whatever_the_line_and_the_branch_are_called(self):
        """One of these lines put back what a teammate had published, and left it so for the next commit."""
        theirs = WHOLE + self.THEIRS
        for at in CLIENTS:
            for line in ("git merge -q --ff-only origin/patch-1", "git checkout -q -b ana origin/patch-1 && cat .atipspec/specs/*.md", f"git switch -q -c ana origin/patch-1 && cat {PAGE}",
                         f"git merge -q --ff-only origin/patch-1 && ls .atipspec/specs/ && cat {PAGE} > copy.txt"):
                with self.subTest(at[1], line=line):
                    self.setUp()
                    self.agreed_before(WHOLE, at)
                    self.pulled(theirs, "patch-1", brought=False)
                    if self.line(line, at) is None:  # or they are asked before
                        self.assertEqual((self.read(PAGE), (self.root / DRAFT).exists()), (theirs, False))
                        self.assertEqual(self.git("diff", "--cached", "--name-only", "--", PAGE).strip(), "")

    def test_theirs_is_not_asked_when_the_explanation_is_edited_after(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(WHOLE, at)
                self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                self.pulled(WHOLE + self.THEIRS)
                self.assertIsNone(self.edits(PAGE, (WHOLE + self.THEIRS).replace("## Risks\n", "## Risks\nOne more.\n"), at))
                self.assertNotIn("has to agree", self.runs("finish", at=at)[1])

    def test_after_a_no_the_next_draft_is_not_stopped(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(WHOLE, at)
                self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, at))
                self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                self.says("no, déjalo", at)
                self.ends("Vale.", at)
                self.says("Mejor con 30 letras", at)
                self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT.replace("20", "30"), at))


class ANumberWrittenTwice(Tenth):
    def test_it_is_told_and_nothing_is_saved(self):
        new = LIMIT.replace("AC-006", "AC-004")
        for at in CLIENTS:
            for page in (WHOLE.replace("- AC-002:", new + "- AC-002:", 1), WHOLE + new):
                with self.subTest(at[1], first=page.index(new) < page.index("- AC-002:")):
                    self.setUp()
                    self.agreed_before(WHOLE, at)
                    self.assertIsNone(self.edits(DRAFT, page, at))
                    self.assertIn("AC-004 is written twice", self.after)
                    self.untouched(at, WHOLE, "AC-004 está escrito dos veces: dale otro número")
                    self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, at))
                    self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                    self.assertIn("They accepted it", self.says("sí", at))

    def test_the_same_criterion_twice(self):
        self.agreed_before(WHOLE)
        self.assertIsNone(self.edits(DRAFT, WHOLE + "- AC-004: with nobody with priority, serving calls who came first\n", CODEX))
        self.untouched(CODEX, WHOLE, "AC-004 está escrito dos veces")


class EveryWayToChangeIt(Tenth):
    """Whatever a draft does with what they accepted, nothing of it is saved before they read it and say yes."""

    WAYS = {
        "a criterion goes": WHOLE.replace("- AC-004: with nobody with priority, serving calls who came first\n  - Test: tests/test_queue.py::Queue::test_first\n  - Code: queue_app.py\n", ""),
        "a requirement goes": BEFORE,
        "all of them go": BEFORE[:BEFORE.index("### REQ-001")],
        "the page is empty": "",
        "it says the opposite": WHOLE.replace("serving calls who came first", "serving calls nobody"),
        "another number": WHOLE.replace("AC-004", "AC-014"),
        "two change their numbers": WHOLE.replace("AC-002", "AC-0x").replace("AC-004", "AC-002").replace("AC-0x", "AC-004"),
        "a number twice": WHOLE + LIMIT.replace("AC-006", "AC-002"),
        "one that nobody can read": WHOLE + "- AC-6 names are short\n",
        "no test proves it now": WHOLE.replace("- AC-004:", "- AC-004 [manual]:"),
        "another title": WHOLE.replace("Serve priority people first (stage 2)", "Serve who pays first"),
        "another place": WHOLE.replace("### REQ-002: Serve priority people first (stage 2)\n", ""),
        "nothing is left out": WHOLE.replace("## Out of scope\n", "## Out of scope\n- Priorities by age.\n"),
        "it is retired": WHOLE.replace("capability: queue\n", "capability: queue\nstatus: retired\n"),
        "it has another name inside": WHOLE.replace("capability: queue\n", "capability: line\n"),
        "it has no name inside": WHOLE.replace("capability: queue\n", ""),
        "a conflict": WHOLE + "<<<<<<< ours\n- AC-007: a\n=======\n- AC-007: b\n>>>>>>> theirs\n",
        "a line of its own": WHOLE.replace("### REQ-002: Serve priority people first (stage 2)\n", "### REQ-002: Serve priority people first (stage 2)\nThe order is never shown to anybody.\n"),
    }

    def test_a_new_one_is_a_proposal_as_before(self):
        for at in CLIENTS:
            for page in ("---\ncapability: desk\n---\n" + BEFORE.split("---\n", 2)[2], "---\ncapability: front\n---\n" + BEFORE.split("---\n", 2)[2]):
                with self.subTest(at[1], page=page[:24]):
                    self.setUp()
                    self.begun(at)
                    self.assertIsNone(self.edits(".atipspec/drafts/desk.md", page, at))
                    self.assertFalse((self.root / ".atipspec/specs/desk.md").exists())
                    self.assertIn("Nobody accepted it yet", self.after)

    def test_their_yes_to_another_name_is_asked_once(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(WHOLE, at)
                self.assertIsNone(self.edits(DRAFT, WHOLE.replace("capability: queue\n", "capability: line\n") + LIMIT, at))
                self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertIsNone(self.edits("tests/test_queue.py", self.read("tests/test_queue.py") + "\n", at))
                self.assertIsNone(self.edits(SENSITIVE, self.read(SENSITIVE) + "\n", at))

    def test_the_name_of_the_specification_is_read_before(self):
        self.agreed_before(WHOLE)
        self.assertIsNone(self.edits(DRAFT, self.WAYS["it has another name inside"], CODEX))
        lines = self.listed(self.after)
        self.assertEqual(lines, ["La especificación cambia de nombre: queue → line"])
        self.assertEqual(self.ends(self.proposal(lines), CODEX), "")
        self.assertIn("They accepted it", self.says("sí", CODEX))
        self.assertIn("capability: line", self.read(PAGE))

    def test_written_in_its_place_it_goes_to_the_draft(self):
        for at in CLIENTS:
            for way in ("it has another name inside", "it has no name inside", "a number twice", "a criterion goes"):
                with self.subTest(at[1], way=way):
                    self.setUp()
                    self.agreed_before(WHOLE, at)
                    self.assertIsNone(self.edits(PAGE, self.WAYS[way], at))
                    self.assertEqual((self.read(PAGE), self.read(DRAFT)), (WHOLE, self.WAYS[way]))

    def test_what_could_not_be_read_before_stops_nothing_new(self):
        """The line of that fault is another one now, and it is the same fault."""
        old = WHOLE + "- AC-006 names are short\n"
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(old, at)
                self.assertIsNone(self.edits(DRAFT, old.replace("## Risks\n", "## Risks\nOne more.\n"), at))
                self.assertNotIn("not ready", self.after + self.runs("finish", at=at)[1])
                self.assertIn("One more.", self.read(PAGE))

    def each(self, at, committed):
        for way, page in self.WAYS.items():
            with self.subTest(way, client=at[1], committed=committed):
                self.setUp()
                if committed:
                    self.agreed_before(WHOLE, at)
                else:
                    self.finished_before(at)
                    self.says("Mira la especificación", at)
                self.assertIsNone(self.edits(DRAFT, page, at))
                self.ends("Listo.", at)
                self.runs("finish", at=at)
                self.assertEqual(self.read(PAGE), WHOLE)
                self.ends("Listo de verdad.", at)
                self.assertNotIn("They accepted it", self.says("sí", at))
                self.assertEqual(self.read(PAGE), WHOLE)

    def test_with_claude_code(self):
        self.each(CLAUDE, True)

    def test_with_claude_code_and_nothing_committed(self):
        self.each(CLAUDE, False)

    def test_with_codex(self):
        self.each(CODEX, True)

    def test_with_codex_and_nothing_committed(self):
        self.each(CODEX, False)


class WhatWasWrittenForWhatTheyDoNotWant(Tenth):
    TEST = "\n    def test_limit(self):\n        self.assertEqual(len('x' * 21), 20)\n"

    def refused(self, at):
        self.agreed_before(WHOLE, at)
        self.tests = self.read("tests/test_queue.py")
        self.assertIsNone(self.edits("tests/test_queue.py", self.tests + self.TEST, at))
        self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, at))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
        return self.says("no, déjalo", at)

    def test_it_is_undone_and_nothing_is_left(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                said = self.refused(at)
                self.assertIn("What you had already changed for it is still there: tests/test_queue.py. Undo there what you changed for it, and nothing else.", said)
                self.assertNotIn("do nothing else for it", said)
                code, text = self.runs("finish", at=at)
                self.assertEqual(code, 1, text)
                self.assertIn("They did not want what this was changed for, and it is still there: tests/test_queue.py", text)
                self.assertIsNone(self.edits("tests/test_queue.py", self.tests, at))
                code, text = self.runs("finish", at=at)
                self.assertEqual(code, 0, text)
                self.assertIn("discarded", text)

    def test_with_a_change_of_the_proposal_in_the_middle(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(WHOLE, at)
                self.assertIsNone(self.edits("tests/test_queue.py", self.read("tests/test_queue.py") + self.TEST, at))
                self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, at))
                self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                self.says("Mejor con 30 letras", at)
                self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT.replace("20", "30"), at))
                self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                self.assertIn("is still there: tests/test_queue.py", self.says("no, déjalo", at))

    def test_they_can_keep_it(self):
        self.refused(CODEX)
        self.assertIn(f"in the chat, ending with: {chat.asks('accept', 'es')}", self.runs("finish", at=CODEX)[1])
        said = self.ends(f"Sigue ahí.\n\n{chat.asks('accept', 'es')}", CODEX)
        self.assertIn("No quisiste aquello para lo que se cambió esto, y sigue ahí: tests/test_queue.py", said)
        lines = [row.removeprefix("- ") for row in said.split("\n") if row.startswith("- ")]
        self.assertEqual(self.ends(self.proposal(lines, "accept"), CODEX), "")
        self.assertIn("They accepted it", self.says("sí", CODEX))
        self.assertEqual(self.runs("finish", at=CODEX)[0], 0)

    def test_a_fix_that_they_had_asked_for_before_is_not_told(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(WHOLE, at)
                self.assertIsNone(self.edits(SENSITIVE, self.read(SENSITIVE) + "\n# greeting\n", at))
                self.ends("Arreglado.", at)
                self.says("Y que un nombre no pase de 20 letras", at)
                self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, at))
                self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                self.assertIn("the rest of that work stays as it is", self.says("no, déjalo", at))
                self.assertNotIn("They did not want", self.runs("finish", at=at)[1])

    def test_nor_one_that_they_asked_for_with_it(self):
        self.agreed_before(WHOLE)
        self.assertIsNone(self.edits(SENSITIVE, self.read(SENSITIVE) + "\n# greeting\n", CODEX))
        self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.assertIn("the rest of that work stays as it is", self.says("no, déjalo", CODEX))
        self.assertNotIn("They did not want", self.runs("finish", at=CODEX)[1])

    def test_what_is_of_something_else_is_not_told(self):
        self.agreed_before(WHOLE)
        self.assertIsNone(self.edits("NOTES.md", "x\n", CODEX))
        self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.assertIn("the rest of that work stays as it is", self.says("no, déjalo", CODEX))
        self.assertNotIn("They did not want", self.runs("finish", at=CODEX)[1])


class AQuestionThatWaits(Tenth):
    SHOWN = f"Hace falta tu permiso.\n\n- Cambia código sensible: {SENSITIVE} (una regla de este proyecto: {SENSITIVE})\n\n{chat.asks('risk', 'es')}"
    TEST_COMMAND = ("node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=junit --test-reporter-destination=.atipspec/tmp/junit.xml tests/cola.test.mjs "
                 "| grep -E '^(✔|✖|ℹ (pass|fail))'; git diff --stat; ls .atipspec/drafts")
    MEANWHILE = ("mkdir -p reports; node --check tests/cola.test.mjs; git diff --stat; ls .atipspec/drafts", "mkdir -p notes")

    def test_running_tests_requires_its_own_decision(self):
        for at in CLIENTS:
            with self.subTest(at=at):
                self.setUp()
                self.stopped(at)
                self.assertIsNotNone(self.do(self.TEST_COMMAND, lambda: self.fail("tests ran"), at=at))
                self.assertEqual(self.authorized(), [])

    def stopped(self, at):
        self.begun(at, rules=[RULE], name="Cambia el saludo de la cola")
        self.changed = self.read(SENSITIVE) + "\n# x\n"
        self.assertIn("¿Autorizas este cambio?", self.edits(SENSITIVE, self.changed, at))

    def meanwhile(self, at, line):
        call = {"tool_name": "Bash", "tool_input": {"command": line}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", *at, **call), {})
        self.hook("PostToolUse", *at, **call, tool_response={})
        self.assertEqual(self.body(self.key(at[0]))["approval"]["status"], "unanswered")

    def test_something_done_meanwhile_does_not_take_it_back(self):
        """The two notices of the real session said the opposite: ask them this, and nothing waits for them."""
        for at in CLIENTS:
            for line in self.MEANWHILE:
                with self.subTest(at[1], line=line):
                    self.setUp()
                    self.stopped(at)
                    self.meanwhile(at, line)
                    self.assertEqual(self.ends(self.SHOWN, at), "")
                    self.assertIn("They accepted it", self.says("sí", at))
                    self.assertIsNone(self.edits(SENSITIVE, self.changed, at))

    def test_it_still_has_to_be_shown_whole_and_answered(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.stopped(at)
                self.meanwhile(at, self.MEANWHILE[0])
                self.assertIn(f"Cambia código sensible: {SENSITIVE}", self.ends(f"¿Sigo?\n\n{chat.asks('risk', 'es')}", at))
                self.assertNotIn("They accepted it", self.says("sí", at))
                self.assertIsNotNone(self.edits(SENSITIVE, self.changed, at))

    def test_where_nothing_was_stopped_nothing_waits(self):
        self.begun(CODEX, rules=[RULE], name="Cambia el saludo de la cola")
        self.assertIn("ninguna decisión pendiente", self.ends(self.SHOWN, CODEX))
        self.assertNotIn("They accepted it", self.says("sí", CODEX))
        self.assertIsNotNone(self.edits(SENSITIVE, self.read(SENSITIVE) + "\n# x\n", CODEX))

    def test_a_no_is_a_no(self):
        for at in CLIENTS:
            for words in ("no", "no, no toques ese archivo"):
                with self.subTest(at[1], words=words):
                    self.setUp()
                    self.stopped(at)
                    self.assertEqual(self.ends(self.SHOWN, at), "")
                    self.says(words, at)
                    self.meanwhile(at, self.MEANWHILE[0])
                    self.assertNotEqual(self.ends(self.SHOWN, at), "")
                    self.assertNotIn("They accepted it", self.says("sí", at))
                    self.assertIsNotNone(self.edits(SENSITIVE, self.changed, at))

    def test_nor_in_another_session_nor_when_the_file_is_another(self):
        for one, two in ((CLAUDE, ("claude-2", "claude")), (CODEX, ("codex-2", "codex"))):
            with self.subTest(one=one):
                self.setUp()
                self.stopped(one)
                self.meanwhile(one, self.MEANWHILE[0])
                self.runs("checkpoint", "--pending", "todo", at=one)
                self.begun(two, name="Sigue con lo de antes")
                self.runs("resume", self.key(one[0])[:12], at=two)
                self.assertNotEqual(self.ends(self.SHOWN, two), "")
                self.assertNotIn("They accepted it", self.says("sí", two))
        self.setUp()
        self.stopped(CODEX)
        self.meanwhile(CODEX, self.MEANWHILE[0])
        self.write(SENSITIVE, self.read(SENSITIVE) + "\n# somebody else\n")
        self.command("index")
        self.assertNotEqual(self.ends(self.SHOWN, CODEX), "")

    def test_one_that_they_answered_already_is_not_asked_again(self):
        self.stopped(CODEX)
        self.assertEqual(self.ends(self.SHOWN, CODEX), "")
        self.says("sí", CODEX)
        self.assertIsNone(self.edits(SENSITIVE, self.changed, CODEX))
        self.assertNotEqual(self.ends(self.SHOWN, CODEX), "")


class HowItIsAuthorized(Tenth):
    def test_the_assistant_is_told_where_it_goes(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.begun(at, rules=[RULE])
                self.assertIn("Do not ask for it yourself, nor look for how", self.runs("impact", SENSITIVE, at=at)[1])
                for line in ("atipspec task assess --help && atipspec approve --help", f'atipspec task assess "Reject a name with more than 20 letters" --file file:root:{SENSITIVE}', "atipspec approve -h"):
                    said = self.line(line, at, run=False)
                    self.assertIn("Lo que autoriza una persona va en la propuesta: escribe el borrador", said)
                self.assertIn("Desde aquí solo vale `atipspec approve`", self.line("atipspec approve --note x abc && ls", at, run=False))


class ToLookAtAPageInGit(unittest.TestCase):
    def test_it_asks_nobody_wherever_it_leaves_it(self):
        def judged(line):
            return effects.classify_tool("claude", "Bash", {"command": line}, "", lambda path: True)

        for line in (f"git show HEAD:{PAGE} > {DRAFT}", f"git show HEAD:{PAGE} > .atipspec/tmp/a.md", f"mkdir -p .atipspec/drafts && git show main:{PAGE} > {DRAFT}; diff {PAGE} {DRAFT}"):
            self.assertFalse({"irreversible", "credentials"} & {*judged(line).factors}, line)
        for line in (f"git show HEAD:{PAGE} > {PAGE}", "git show HEAD:.claude/settings.json > x", "git show HEAD:x > .claude/settings.json", "git show HEAD:.atipspec/state.db > x",
                     f"git -c core.pager=x show HEAD:{PAGE} > {DRAFT}", f"GIT_PAGER=x git show HEAD:{PAGE} > {DRAFT}", f"git diff --output={PAGE} HEAD", f"git show HEAD:{PAGE} > .atipspec/workspace.json",
                     f"git show HEAD:{PAGE} | tee {PAGE}", f"git diff {PAGE} | patch -R -p1", f"git diff {PAGE} > a.patch; git apply -R a.patch", f"git show HEAD:{PAGE} > $(echo {PAGE})", f"git log -p {PAGE} > x; git stash"):
            self.assertIn("irreversible", judged(line).factors, line)
        self.assertIn("credentials", judged("git show HEAD:.env > x").factors)


if __name__ == "__main__":
    unittest.main()
