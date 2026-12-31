"""The eleventh real run, with Codex and Claude Code. A no was kept, and Claude Code never heard what was left to undo:
there it is known who wrote it only when the response ends. And who accepted that a rule goes was asked again, at the end, for its test."""

from __future__ import annotations

import os
import unittest

from atipspec.harness import chat
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_ninth_run import LIMIT
from tests.test_real_conversation import ADAPTED, BEFORE, FIRST, HEAD, LAST, PAGE, PRIORITY
from tests.test_tenth_run import WHOLE, Tenth
from tests.test_what_they_decided import CLIENTS, DRAFT, RULE, SENSITIVE, TESTS

GOES = "Al aceptarla autorizas quitar las pruebas de lo que cambia: "
OLD = "with «Ana» and «Eva» with priority, serving calls «Eva»\n  - Test: tests/test_queue.py::Queue::test_priority\n"
NEW = "with «Ana» and «Eva» with priority, serving calls «Ana»\n  - Test: tests/test_queue.py::Queue::test_nobody_first\n"
CHANGED = WHOLE.replace(OLD, NEW)
NOBODY_FIRST = "\n    def test_nobody_first(self):\n        self.assertEqual(queue.serve([('Ana', False), ('Eva', True)]), ('Ana', False))\n"


class ANoThatIsKnownLater(Tenth):
    """Claude Code writes who sent a message after its hook runs, so the answer to a no comes when the response ends."""

    TEST = "\n    def test_limit(self):\n        self.assertEqual(len('x' * 21), 20)\n"

    def refused(self, *first):
        self.agreed_before(WHOLE, CLAUDE)
        for path, text in first:
            self.assertIsNone(self.edits(path, text, CLAUDE))
        self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, CLAUDE))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CLAUDE), "")
        said = self.says("no, déjalo", CLAUDE, late=True)
        self.assertIn("Write nothing of it, ask nothing about it, and end", said)
        self.write_later()

    def test_it_goes_on_to_undo_its_test_and_only_once(self):
        tests = self.read("tests/test_queue.py")
        self.refused(("tests/test_queue.py", tests + self.TEST))
        said = self.ends("De acuerdo, lo dejo.", CLAUDE)
        self.assertIn("Lo que ya habías cambiado para eso sigue ahí: tests/test_queue.py. Deshaz ahí lo que cambiaste para eso, y nada más.", said)
        self.assertFalse((self.root / DRAFT).exists())
        self.assertIsNone(self.edits("tests/test_queue.py", tests, CLAUDE))
        code, text = self.runs("finish", at=CLAUDE)
        self.assertEqual(code, 0, text)
        self.assertIn("discarded", text)
        self.assertEqual(self.ends("Queda fuera, y he quitado su prueba.", CLAUDE, again=True), "")

    def test_what_is_left_there_still_does_not_let_it_end(self):
        self.refused(("tests/test_queue.py", self.read("tests/test_queue.py") + self.TEST))
        self.assertNotEqual(self.ends("De acuerdo, lo dejo.", CLAUDE), "")
        self.ends("Ya está.", CLAUDE, again=True)
        code, text = self.runs("finish", at=CLAUDE)
        self.assertEqual(code, 1, text)
        self.assertIn("They did not want what this was changed for, and it is still there: tests/test_queue.py", text)

    def test_the_rest_of_the_work_goes_on_as_before(self):
        self.refused(("NOTES.md", "x\n"))
        said = self.ends("De acuerdo, lo dejo.", CLAUDE)
        self.assertIn("lo que ha cambiado aún no está comprobado", said)
        self.assertNotIn("Deshaz", said)
        self.assertFalse((self.root / DRAFT).exists())
        self.assertEqual(self.runs("finish", at=CLAUDE)[0], 0)

    def test_with_nothing_else_it_is_closed_as_before(self):
        self.refused()
        reply = self.stop("De acuerdo, lo dejo.", CLAUDE)
        self.assertIn("ese trabajo está cerrado", reply.get("systemMessage", ""))
        self.assertNotIn("decision", reply)


class TheTestOfWhatGoes(Tenth):
    """Their yes says which tests go with what they no longer ask for, and is not asked twice. It is for those, and for nothing else."""

    def proposes(self, at, page, tests=TESTS, before=WHOLE, rules=()):
        self.write("tests/test_queue.py", tests)
        self.write(SENSITIVE, LAST)
        if rules:
            self.ruled(list(rules))
        self.agreed_before(before, at)
        self.assertIsNone(self.edits(DRAFT, page, at))
        self.lines = self.wanted(at) if "Do not show it yet" in self.after else self.listed(self.after)
        return next((line.removeprefix(GOES) for line in self.lines if line.startswith(GOES)), None)

    def yes(self, at):
        self.assertEqual(self.ends(self.proposal(self.lines), at), "")
        self.assertIn("They accepted it", self.says("sí", at))

    def work(self, at, tests, code=FIRST, security=False):
        self.assertIsNone(self.edits("tests/test_queue.py", tests, at))
        self.run_tests(*at)
        self.assertIsNone(self.edits(SENSITIVE, code, at))
        self.assertTrue(self.run_tests(*at))
        self.review(*at)
        if security:
            self.review(*at, security=True)
        return self.finished(at)

    def test_a_rule_that_goes_takes_its_test_with_one_yes(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.assertEqual(self.proposes(at, BEFORE), "test_priority, test_first")
                self.yes(at)
                code, text = self.work(at, HEAD + ADAPTED)
                self.assertEqual(code, 0, text)
                self.assertNotIn("Possible weakening", text)
                its = next(c for c in self.command("show", key=self.key(at[0]))["checks"] if c["name"] == "test strength")
                self.assertEqual(its["status"], "ACCEPTED")
                self.assertIn("test test_priority removed", its["detail"])
                self.assertIn("before it was written", its["detail"])

    def test_a_rule_that_changes_takes_the_test_that_it_had(self):
        for at in CLIENTS:
            for rules in ((), (RULE,)):
                with self.subTest(at[1], rules=rules):
                    self.setUp()
                    self.assertEqual(self.proposes(at, CHANGED, rules=rules), "test_priority")
                    self.yes(at)
                    code, text = self.work(at, TESTS.replace(PRIORITY, NOBODY_FIRST), security=bool(rules))
                    self.assertEqual(code, 0, text)

    def test_any_other_test_that_goes_is_still_asked(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.proposes(at, CHANGED)
                self.yes(at)
                code, text = self.work(at, HEAD + ADAPTED + NOBODY_FIRST)
                self.assertEqual(code, 1, text)
                self.assertIn("Possible weakening: file:root:tests/test_queue.py: test test_first removed", text)
                self.assertNotIn("test_priority removed", text)

    def test_nor_is_one_that_stays_and_checks_less(self):
        self.proposes(CODEX, CHANGED)
        self.yes(CODEX)
        weaker = PRIORITY.replace("self.assertEqual(queue.serve([('Ana', False), ('Eva', True)]), ('Eva', True))", "queue.serve([('Ana', False)])")
        code, text = self.work(CODEX, TESTS.replace(PRIORITY, weaker + NOBODY_FIRST))
        self.assertEqual(code, 1, text)
        self.assertIn("test_priority fewer assertions", text)

    def test_what_is_not_offered(self):
        """In doubt it is not said here, and it is asked at the end as before."""
        shared = WHOLE.replace("Queue::test_first", "Queue::test_priority")
        only_the_link = WHOLE.replace("Queue::test_priority", "Queue::test_other")
        again = "\n\nclass Other(unittest.TestCase):" + PRIORITY
        classed = WHOLE.replace("Queue::test_priority", "test_priority").replace("Queue::test_first", "Queue")
        others = {f"another criterion names {link}": (page := WHOLE.replace("tests/test_queue.py::Queue::test_first", link)) and (page.replace(OLD, NEW), {"before": page})
                  for link in ("tests/test_queue.py#Queue.test_priority", "tests/test_queue.py::test_priority", "tests/test_queue.py::Queue", "tests/test_queue.py",
                               "./tests/test_queue.py::Queue::test_priority", "tests/test_queue.py::test_priority[a[1]]", "tests/test_queue.py::Queue::test_priority()")}
        for name, (page, more) in {
                **others,
                "another criterion has the same test": (shared.replace(OLD, NEW), {"before": shared}),
                "what it asks for is the same": (only_the_link + LIMIT, {}),
                "another number, and the same words": (WHOLE.replace("AC-002: " + OLD, "AC-007: " + OLD.replace("test_priority", "test_other")) + LIMIT, {}),
                "the class, and a link without it": (classed.replace(OLD.replace("Queue::", ""), NEW), {"before": classed}),
                "two tests with that name": (CHANGED, {"tests": TESTS + again}),
                "a test that is not there": (CHANGED, {"tests": TESTS.replace(PRIORITY, "")}),
                "the criterion keeps it": (WHOLE.replace("serving calls «Eva»", "serving calls «Eva» first"), {})}.items():
            with self.subTest(name):
                self.setUp()
                self.assertIsNone(self.proposes(CODEX, page, **more), self.lines)

    def test_one_of_two_with_that_name_is_asked_though_the_other_went_before(self):
        self.write("tests/test_queue.py", TESTS + "\n\nclass Other(unittest.TestCase):" + PRIORITY)
        self.write(SENSITIVE, LAST)
        self.agreed_before(WHOLE, CODEX)
        self.assertIsNone(self.edits("tests/test_queue.py", TESTS, CODEX))
        self.assertIsNone(self.edits(DRAFT, CHANGED, CODEX))
        self.lines = self.listed(self.after)
        self.yes(CODEX)
        code, text = self.work(CODEX, TESTS.replace(PRIORITY, NOBODY_FIRST))
        self.assertEqual(code, 1, text)
        self.assertIn("test test_priority removed", text)

    def test_the_name_is_the_one_that_is_written_there(self):
        """In JavaScript a name can have anything in it, and the end of one can be another one."""
        page = WHOLE.replace("tests/test_queue.py::Queue::test_priority", "tests/queue.test.js::cola:sirve a Eva")
        plain = "test('sirve a Eva', () => { expect(serve(2)).toBe(2); });\ntest('b', () => { expect(serve(3)).toBe(3); });\n"
        whole = "test('cola:sirve a Eva', () => { expect(serve(1)).toBe(1); });\n"
        changed = page.replace(OLD.replace("tests/test_queue.py::Queue::test_priority", "tests/queue.test.js::cola:sirve a Eva"), NEW)
        nested = page.replace("tests/test_queue.py::Queue::test_first", "tests/queue.test.js::prioritarios")
        for name, text, before, new, said in (("its whole name", whole + plain, page, changed, "cola:sirve a Eva"), ("only the end of it is there", plain, page, changed, None),
                                              ("another criterion names its group", f"describe('prioritarios', () => {{\n{whole}}});\n", nested,
                                               nested.replace(OLD.replace("tests/test_queue.py::Queue::test_priority", "tests/queue.test.js::cola:sirve a Eva"), NEW), None)):
            with self.subTest(name):
                self.setUp()
                self.write("tests/queue.test.js", text)
                self.assertEqual(self.proposes(CODEX, new, before=before), said)

    def test_two_links_to_one_test_are_one(self):
        page = WHOLE.replace(OLD, OLD + "  - Test: tests/test_queue.py::test_priority\n")
        self.assertEqual(self.proposes(CODEX, CHANGED, before=page), "test_priority")

    def test_the_record_says_which_ones_and_where(self):
        self.write("tests/test_more.py", HEAD + PRIORITY)
        page = WHOLE.replace(OLD, OLD + "  - Test: tests/test_more.py::Queue::test_priority\n")
        self.assertEqual(self.proposes(CODEX, CHANGED, before=page), "test_priority (tests/test_queue.py), test_priority (tests/test_more.py)")
        self.yes(CODEX)
        self.assertEqual([a["about"] for a in self.command("approvals")],
                         [f"agree {PAGE}, and take out the tests of what changes: test_priority (tests/test_queue.py), test_priority (tests/test_more.py)"])

    def test_without_their_yes_nothing_of_it_is_accepted(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.proposes(at, CHANGED)
                self.assertEqual(self.ends(self.proposal(self.lines), at), "")
                self.says("no, déjalo", at)
                self.ends("Lo dejo.", at)
                self.says("Arregla el saludo", at)
                code, text = self.work(at, TESTS.replace(PRIORITY, ""), code=LAST + "\n")
                self.assertEqual(code, 1, text)
                self.assertIn("test test_priority removed", text)

    def test_nor_when_the_line_was_not_shown(self):
        self.proposes(CODEX, CHANGED)
        said = self.ends(self.proposal([line for line in self.lines if not line.startswith(GOES)]), CODEX)
        self.assertIn(GOES + "test_priority", said)
        self.assertNotIn("They accepted it", self.says("sí", CODEX))

    def test_if_they_want_the_rule_again_its_test_stays(self):
        self.proposes(CODEX, CHANGED)
        self.yes(CODEX)
        self.says("Mejor no: deja esa regla como estaba, y que un nombre no pase de 20 letras", CODEX)
        self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, CODEX))
        self.lines = self.wanted(CODEX) if "Do not show it yet" in self.after else self.listed(self.after)
        self.yes(CODEX)
        limit = "\n    def test_limit(self):\n        self.assertFalse(queue.fits('x' * 21))\n"
        code, text = self.work(CODEX, TESTS.replace(PRIORITY, limit), code=LAST + "\n\ndef fits(name):\n    return len(name) <= 20\n")
        self.assertEqual(code, 1, text)
        self.assertIn("test test_priority removed", text)

    def test_an_earlier_yes_is_not_for_the_page_that_came_after(self):
        """The rule is back with another test: what they read then does not say that this one goes."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.assertEqual(self.proposes(at, CHANGED), "test_priority")
                self.yes(at)
                self.says("Vuelve a poner esa regla como estaba", at)
                self.assertIsNone(self.edits(DRAFT, WHOLE.replace("Queue::test_priority", "Queue::test_first") + LIMIT, at))
                self.lines = self.wanted(at) if "Do not show it yet" in self.after else self.listed(self.after)
                self.assertFalse([line for line in self.lines if line.startswith(GOES)], self.lines)
                self.yes(at)
                limit = "\n    def test_limit(self):\n        self.assertFalse(queue.fits('x' * 21))\n"
                code, text = self.work(at, TESTS.replace(PRIORITY, limit), code=LAST + "\n\ndef fits(name):\n    return len(name) <= 20\n")
                self.assertEqual(code, 1, text)
                self.assertIn("test test_priority removed", text)

    def test_nor_for_the_rule_that_is_back_in_another_page(self):
        turns = WHOLE.replace("capability: queue", "capability: turns").replace("# Queue", "# Turns").replace("Queue::test_priority", "Queue::test_first")
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.proposes(at, CHANGED)
                self.yes(at)
                self.says("Vuelve a poner esa regla, en una especificación aparte", at)
                self.assertIsNone(self.edits(".atipspec/drafts/turns.md", turns, at))
                self.lines = self.listed(self.after)
                self.assertFalse([line for line in self.lines if line.startswith(GOES)], self.lines)
                self.yes(at)
                code, text = self.work(at, TESTS.replace(PRIORITY, NOBODY_FIRST))
                self.assertEqual(code, 1, text)
                self.assertIn("test test_priority removed", text)

    def test_nor_when_somebody_else_brings_the_rule_back(self):
        turns = WHOLE.replace("capability: queue", "capability: turns").replace("# Queue", "# Turns").replace("Queue::test_priority", "Queue::test_first")
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.proposes(at, CHANGED)
                self.yes(at)
                self.write(".atipspec/specs/turns.md", turns)
                self.git("add", ".atipspec/specs/turns.md")
                self.git("commit", "-qm", "of a teammate", "--author", "Eva <eva@example.com>", "--", ".atipspec/specs/turns.md")
                self.command("index")
                code, text = self.work(at, TESTS.replace(PRIORITY, NOBODY_FIRST))
                self.assertEqual(code, 1, text)
                self.assertIn("test test_priority removed", text)

    def test_a_test_that_cannot_be_opened_stops_nothing(self):
        """Its link goes nowhere that can be read: nothing is said of it, and the proposal, the yes and the rest of the work go on."""
        for at in CLIENTS:
            for link in ("api:tests/test_a.py::A::test_x", "../other/tests/test_a.py::A::test_x", "/tmp/tests/test_a.py::A::test_x", "https://ci.example/tests/test_a.py", "tests/test_link.py::A::test_x"):
                with self.subTest(at[1], link=link):
                    self.setUp()
                    if hasattr(os, "symlink") and os.name != "nt":
                        os.symlink("test_queue.py", self.root / "tests/test_link.py")
                    page = WHOLE.replace("tests/test_queue.py::Queue::test_priority", link)
                    self.assertIsNone(self.proposes(at, page.replace(f"serving calls «Eva»\n  - Test: {link}\n", "serving calls «Ana»\n  - Test: tests/test_queue.py::Queue::test_nobody_first\n"), before=page))
                    self.assertTrue(self.lines)
                    self.yes(at)
                    self.assertIsNone(self.edits("NOTES.md", "x\n", at))
                    self.assertNotIn("error:", self.runs("finish", at=at)[1])

    def test_the_last_yes_is_the_one_that_counts(self):
        """The rule goes, comes back with another test, and goes again. Each time their yes is for what that proposal said."""
        for last in (False, True):
            with self.subTest(last=last):
                self.setUp()
                self.assertEqual(self.proposes(CODEX, CHANGED), "test_priority")
                self.yes(CODEX)
                self.assertIsNone(self.edits("tests/test_queue.py", TESTS.replace(PRIORITY, ""), CODEX))
                for page, named in ((WHOLE.replace("Queue::test_priority", "Queue::test_first"), []), (CHANGED, [f"{GOES}test_priority"]))[:1 + last]:
                    self.says("Mejor de la otra manera", CODEX)
                    self.assertIsNone(self.edits(DRAFT, page, CODEX))
                    self.lines = self.wanted(CODEX) if "Do not show it yet" in self.after else self.listed(self.after)
                    self.assertEqual([line for line in self.lines if line.startswith(GOES)], named)
                    self.yes(CODEX)
                code, text = self.work(CODEX, TESTS.replace(PRIORITY, NOBODY_FIRST) if last else TESTS.replace(PRIORITY, ""), code=FIRST if last else LAST + "\n")
                self.assertEqual(code, 0 if last else 1, text)
                self.assertEqual("test test_priority removed" in text, not last)

    def test_one_that_went_already_is_not_asked_after_another_yes(self):
        self.proposes(CODEX, CHANGED)
        self.yes(CODEX)
        self.assertIsNone(self.edits("tests/test_queue.py", TESTS.replace(PRIORITY, NOBODY_FIRST), CODEX))
        self.says("Y que un nombre no pase de 20 letras", CODEX)
        self.assertIsNone(self.edits(DRAFT, CHANGED + LIMIT, CODEX))
        self.lines = self.listed(self.after)
        self.assertIn(GOES + "test_priority", self.lines)
        self.yes(CODEX)
        limit = "\n    def test_limit(self):\n        self.assertFalse(queue.fits('x' * 21))\n"
        code, text = self.work(CODEX, TESTS.replace(PRIORITY, NOBODY_FIRST + limit), code=FIRST + "\n\ndef fits(name):\n    return len(name) <= 20\n")
        self.assertEqual(code, 0, text)

    def test_another_change_of_the_page_does_not_ask_it_again(self):
        self.proposes(CODEX, CHANGED)
        self.yes(CODEX)
        self.says("Y que un nombre no pase de 20 letras", CODEX)
        self.assertIsNone(self.edits(DRAFT, CHANGED + LIMIT, CODEX))
        self.lines = self.listed(self.after)
        self.yes(CODEX)
        limit = "\n    def test_limit(self):\n        self.assertFalse(queue.fits('x' * 21))\n"
        code, text = self.work(CODEX, TESTS.replace(PRIORITY, NOBODY_FIRST + limit), code=FIRST + "\n\ndef fits(name):\n    return len(name) <= 20\n")
        self.assertEqual(code, 0, text)

    def test_in_their_terminal_they_read_it_before_their_yes(self):
        for shown in (False, True):
            with self.subTest(shown=shown):
                self.setUp()
                self.proposes(CODEX, CHANGED)
                if shown:
                    self.assertEqual(self.ends(self.proposal(self.lines), CODEX), "")
                else:
                    self.assertIn(GOES + "test_priority", self.terminal(CODEX)[1])
                    self.assertEqual(self.read(PAGE), WHOLE)
                self.assertEqual(self.terminal(CODEX)[0], 0)
                self.assertEqual(self.work(CODEX, TESTS.replace(PRIORITY, NOBODY_FIRST))[0], 0)

    def test_a_client_without_the_chat_asks_at_the_end_as_before(self):
        self.tells = False
        self.write("tests/test_queue.py", TESTS)
        self.write(SENSITIVE, LAST)
        self.agreed_before(WHOLE, CLAUDE)
        self.assertIsNone(self.edits(PAGE, CHANGED, CLAUDE))
        self.assertNotIn(GOES, self.after)
        self.terminal(CLAUDE)
        self.terminal(CLAUDE)
        code, text = self.work(CLAUDE, TESTS.replace(PRIORITY, NOBODY_FIRST))
        self.assertEqual(code, 1, text)
        self.assertIn("test test_priority removed", text)


if __name__ == "__main__":
    unittest.main()
