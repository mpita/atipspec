"""What is decided in the daily work is proposed, shown and accepted as a specification is: in a draft of its own, in the same proposal when
there is one, and with one yes. The clients are simulated, as in test_chat_decisions."""

from __future__ import annotations

import functools
import json
import re
import subprocess
import time
import unittest

from atipspec.harness import approvals, chat, decisions, drafts, given, hooks, specs
from atipspec.harness.store import connect
from tests.test_chat_decisions import ASK, LOOK, PROPOSAL, SPANISH, Chat
from tests.test_copies_of_pages import MORE, page, place
from tests.test_daily_flow import REPORT
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, FIRST, LAST, NEW, PAGE

DECIDED, QUEUE, PRICES = ".atipspec/decisions", ".atipspec/decisions/queue.md", ".atipspec/decisions/prices.md"
DRAFT_Q, DRAFT_P = ".atipspec/drafts/decisions/queue.md", ".atipspec/drafts/decisions/prices.md"
VAT = "# Los precios se guardan sin IVA\n\nPor qué: cada país tiene el suyo.\n"
GROSS = "# Los precios se guardan con IVA\n\nPor qué: es lo que se cobra.\n"
SAID = ["Decisión: Los precios se guardan sin IVA", "Por qué: cada país tiene el suyo."]
MONGO = "---\naffects: [queue_app.py]\n---\n# La cola vive en MongoDB\n\nPor qué: un solo sistema que mantener.\nEn vez de: Redis, otro servicio más.\n"
LEFT = "Los precios, sin IVA a partir de ahora."
YES = ASK["decision"]


def shown(lines, ask=YES, before="Lo dejo escrito."):
    return before + "\n\n" + "\n".join(f"- {line}" for line in lines) + f"\n\n{ask}"


def in_both(test):
    """The same, in each client."""
    @functools.wraps(test)
    def run(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.begin(at)
                test(self, at)
    return run


class Decisions(Chat):
    def begin(self, at=CLAUDE):
        self.setUp()
        self.at = at
        self.hook("SessionStart", *at, source="startup")

    def there(self, path):
        return self.read(path) if (self.root / path).is_file() else None

    def writes(self, path, text, at=None):
        """The assistant writes a file with the editor of its client. Returns what it is told."""
        stopped, reply = self.edit_file(path, text, *(at or self.at))
        self.assertIsNone(stopped)
        return (reply.get("hookSpecificOutput") or {}).get("additionalContext", "")

    def decided_before(self, text=VAT, path=PRICES):
        """It was decided before, and Git has it."""
        self.write(path, text)
        self.git("add", path)
        self.git("commit", "-qm", "decided")
        self.command("index")

    def proposes(self, text=VAT, path=DRAFT_P, lines=SAID, at=None, asked=LEFT):
        self.says(asked, at)
        told = self.writes(path, text, at)
        self.assertEqual(self.ends(shown(lines), at), "")
        return told

    def status(self, at=None):
        return [task["status"] for task in self.tasks((at or self.at)[0])]


for inherited in [name for name in dir(Chat) if name.startswith("test_")]:
    setattr(Decisions, inherited, None)


class Alone(Decisions):
    @in_both
    def test_it_is_proposed_and_one_yes_ends_it(self, at):
        self.says(LEFT)
        told = self.writes(DRAFT_P, VAT)
        self.assertIn("Nobody accepted it yet: until they do it is a proposal", told)
        for line in (*SAID, YES):
            self.assertIn(line, told)
        self.assertIsNone(self.there(PRICES))
        self.assertEqual(self.ends(shown(SAID)), "")
        said = self.says("sí")
        self.assertIn(f"They accepted it, and it is recorded with their words. What is decided is saved: {PRICES}. Nothing else is needed for it", said)
        self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (VAT, None))
        self.assertEqual(self.status(), ["completed"])
        self.assertEqual(self.decided(), [("approved", approvals.BY_WORD if at is CLAUDE else approvals.UNSIGNED, "«sí»")])
        self.assertEqual(self.ends("Anotado: los precios, sin IVA."), "")
        self.no_window()
        self.assertEqual(self.denials, [])
        (task,) = self.tasks(at[0])
        self.assertEqual((task["title"], task["changed"]), ("Los precios se guardan sin IVA", [f"file:root:{PRICES}"]))
        code, text = self.agent("task", "show", task["id"], session=at[0], name=at[1])
        self.assertEqual(code, 0)
        self.assertIn("Accepted by a person  decision", text)

    @in_both
    def test_it_counts_only_when_they_read_all_of_it(self, at):
        self.says(LEFT)
        self.writes(DRAFT_P, VAT)
        self.assertIn(SAID[1], self.ends(shown(SAID[:1])))
        self.assertIn("nothing was approved", self.says("sí"))
        self.assertEqual((self.there(PRICES), self.decided()), (None, []))

    @in_both
    def test_the_question_of_a_specification_is_another_one(self, at):
        self.says(LEFT)
        self.writes(DRAFT_P, VAT)
        self.assertIn(YES, self.ends(shown(SAID, ASK["spec"])))
        self.says("sí")
        self.assertEqual((self.there(PRICES), self.decided()), (None, []))

    @in_both
    def test_a_no_leaves_what_was_decided(self, at):
        for before in (None, GROSS):
            self.begin(at)
            if before:
                self.decided_before(before)
            self.proposes(lines=[*SAID, *(["Hasta ahora estaba decidido: Los precios se guardan con IVA", "Deja de decir: Por qué: es lo que se cobra."] if before else [])])
            said = self.says("no, déjalo")
            self.assertIn("What was proposed is out, what was decided before stays as it was and that work is closed.", said)
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (before, None))
            self.assertEqual(self.there(".atipspec/tmp/decision-prices.cancelled-draft.md"), VAT)
            self.assertEqual((self.status(), self.decided()), (["cancelled"], []))

    def test_a_yes_that_the_client_writes_down_later(self):
        """Nothing else is done after it, so the end of the response is where it is known who wrote it."""
        self.begin()
        self.proposes()
        self.assertIn("It is recorded with the next thing that you do", self.says("sí", late=True))
        self.write_later()
        self.assertEqual(self.ends("Anotado."), "")
        self.assertEqual((self.there(PRICES), self.status(), len(self.decided())), (VAT, ["completed"], 1))

    def test_it_is_not_asked_with_the_tool_of_the_client(self):
        """What they choose there is kept nowhere."""
        self.begin()
        WithASmallChange.small(self)
        call = {"questions": [{"question": YES, "options": [{"label": "Sí"}, {"label": "No"}]}]}
        self.assertIn(YES, self.tool("AskUserQuestion", call)[0])

    @in_both
    def test_a_question_about_nothing_is_sent_back(self, at):
        self.says(LEFT)
        for again in (False, True):
            self.assertIn("Escríbelo antes en .atipspec/drafts/decisions/NAME.md", self.ends(shown(SAID), again=again))
        self.assertEqual(self.ends(shown(SAID, before="Ya está."), again=True), "")  # nobody is sent back for ever
        self.assertIn("none waited for them", self.says("sí"))

    @in_both
    def test_what_is_changed_after_they_read_it_is_not_accepted(self, at):
        self.proposes()
        self.writes(DRAFT_P, VAT + "\nTambién en dólares.\n")
        self.assertNotIn("They accepted it", self.says("sí"))
        self.assertEqual((self.there(PRICES), self.decided()), (None, []))
        self.begin(at)  # nor when somebody changes meanwhile what it takes the place of
        self.decided_before(GROSS)
        self.proposes(lines=[*SAID, "Hasta ahora estaba decidido: Los precios se guardan con IVA", "Deja de decir: Por qué: es lo que se cobra."])
        self.write(PRICES, f"{GROSS}\nSalvo en Canarias.\n")
        self.assertIn("nothing was approved: what they were shown is not what there is now", self.says("sí"))
        self.assertIn("Deja de decir: Salvo en Canarias.", self.ends(shown(SAID)))
        self.assertEqual((self.there(PRICES), self.decided()), (f"{GROSS}\nSalvo en Canarias.\n", []))

    @in_both
    def test_one_without_a_title_is_completed_first(self, at):
        self.says(LEFT)
        told = self.writes(DRAFT_P, "Los precios, sin IVA.\n")
        self.assertIn("a title that says what is decided (`# ...`)", told)
        self.assertIn("un título que diga qué se decide", self.ends(shown(["Los precios, sin IVA."])))
        self.says("sí")
        self.assertEqual((self.there(PRICES), self.decided()), (None, []))

    def test_what_says_that_it_is_proposed_is_decided_with_their_yes(self):
        """Who knows other formats writes its state in it. After their yes that would hide it from everybody."""
        for state in ("proposed", '"draft"  # to be seen'):
            self.begin()
            self.proposes(f"---\nstatus: {state}\naffects: [notes]\n---\n{VAT}")
            self.says("sí")
            self.assertEqual(self.there(PRICES), f"---\naffects: [notes]\n---\n{VAT}")
            self.assertIn("sin IVA", self.says("Calcula los precios del pedido", ("other", "claude")))

    @in_both
    def test_where_the_client_does_not_say_who_writes_it_asks_them_itself(self, at):
        self.tells = False
        self.session_file(self.at).write_text(json.dumps({"type": "session_meta", "payload": {"id": "x", "source": "exec", "thread_source": "user"}}) + "\n", encoding="utf-8")
        self.says(LEFT)
        told = self.writes(DRAFT_P, VAT)
        self.assertRegex(told, r"run alone: atipspec approve \w+")
        code, text = self.agent("approve", session=at[0], name=at[1], yes=at is CLAUDE)
        if at is CODEX:  # there nobody knows who answers: it is said in their terminal
            self.assertEqual(code, "deny")
            code, text = self.cli_as(["approve"], person=True)
            self.assertEqual(code, 0, text)
            code, text = self.cli_as(["approve"], person=True)
        self.assertEqual(code, 0, text)
        self.assertEqual((self.there(PRICES), self.status()), (VAT, ["completed"]))
        self.assertEqual(len(self.decided()), 1)

    def test_a_person_says_it_in_their_terminal(self):
        self.begin()
        self.says(LEFT)
        self.writes(DRAFT_P, VAT)
        self.ends("Lo dejo escrito.")
        self.ends("Lo dejo escrito.", again=True)
        _, text = self.cli_as(["approve"], person=True)
        self.assertIn("¿Queda decidido esto?", text)
        self.assertIn("Los precios se guardan sin IVA", text)
        code, text = self.cli_as(["approve"], person=True)
        self.assertEqual(code, 0, text)
        self.assertEqual((self.there(PRICES), self.status()), (VAT, ["completed"]))


class TheSameName(Decisions):
    """A specification and a decision with the same name are two pages, wherever something of one is kept or said."""

    @in_both
    def test_each_one_is_saved_in_its_place(self, at):
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says(SPANISH)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.writes(DRAFT_Q, MONGO)
        lines = ["Decisión: La cola vive en MongoDB", "Por qué: un solo sistema que mantener.", "En vez de: Redis, otro servicio más."]
        self.assertEqual(self.ends(PROPOSAL.replace(LOOK, "\n".join(f"- {line}" for line in lines) + f"\n\n{LOOK}")), "")
        said = self.says("sí")
        self.assertIn(f"The specification is saved: {PAGE}. What is decided is saved: {QUEUE}.", said)
        self.assertEqual((self.page(), self.there(QUEUE)), (BEFORE + NEW, MONGO))
        self.assertEqual(len(self.decided()), 1)
        # A link that changes asks nobody: what it was before is that of the specification, and not of the decision.
        linked = (BEFORE + NEW).replace("  - Code: queue_app.py\n- AC-003", "  - Code: queue_app.py#serve\n- AC-003")
        self.writes(PAGE, linked)
        self.assertEqual((self.page(), self.there(QUEUE)), (linked, MONGO))
        self.writes(".atipspec/drafts/queue.md", linked.replace("queue_app.py#serve", "queue_app.py"))
        self.agent("finish", session=at[0], name=at[1])
        self.assertEqual(self.there(QUEUE), MONGO)
        self.assertIn("capability: queue", self.page())

    @in_both
    def test_what_is_kept_of_each_one(self, at):
        self.decided_before(MONGO, QUEUE)
        self.says(SPANISH)
        self.assertIsNone(self.do("python3 build.py", lambda: (self.write(PAGE, BEFORE + NEW), self.write(QUEUE, MONGO.replace("MongoDB", "Redis"))), at=at))
        self.assertEqual((self.page(), self.there(QUEUE)), (BEFORE, MONGO))
        self.assertEqual((self.there(".atipspec/drafts/queue.md"), self.there(DRAFT_Q)), (BEFORE + NEW, MONGO.replace("MongoDB", "Redis")))
        self.assertEqual((self.there(".atipspec/tmp/queue.written.md"), self.there(".atipspec/tmp/decision-queue.written.md")),
                         (BEFORE + NEW, MONGO.replace("MongoDB", "Redis")))
        self.assertEqual((self.there(".atipspec/state/pages/root/queue.md"), self.there(".atipspec/state/decisions/root/queue.md")), (BEFORE, MONGO))

    @in_both
    def test_a_yes_to_one_says_nothing_of_the_other(self, at):
        self.proposes(MONGO, DRAFT_Q, ["Decisión: La cola vive en MongoDB", "Por qué: un solo sistema que mantener.", "En vez de: Redis, otro servicio más."])
        self.says("sí")
        self.says(SPANISH)
        self.agent("looks", "assistant", "--with", "Chrome", session=self.at[0], name=self.at[1])
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.assertIn("lo decides tú", self.decides_first(self.edit("queue_app.py", LAST, *self.at)))
        self.assertEqual(self.page(), BEFORE)

    def decides_first(self, stopped):
        self.assertIsNotNone(stopped)
        self.assertIn(ASK["spec"], stopped)
        self.assertNotIn("MongoDB", stopped)
        return "lo decides tú"


class WithAFeature(Decisions):
    LINES = ["Decisión: La cola vive en MongoDB", "Por qué: un solo sistema que mantener.", "En vez de: Redis, otro servicio más."]

    def proposal(self, *more):
        return PROPOSAL.replace(LOOK, "\n".join(f"- {line}" for line in [*self.LINES, *more]) + f"\n\n{LOOK}")

    @in_both
    def test_one_question_for_the_feature_and_what_is_decided_with_it(self, at):
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says(SPANISH)
        self.writes(DRAFT_Q, MONGO)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.assertIn("La cola vive en MongoDB", self.after)
        self.assertIn(self.LINES[2], self.ends(PROPOSAL))  # without the decision, a yes would be to something that they did not read
        self.assertEqual(self.ends(self.proposal()), "")
        self.says("sí")
        self.assertEqual((self.page(), self.there(QUEUE), len(self.decided())), (BEFORE + NEW, MONGO, 1))
        self.built()
        (self.root / ".atipspec/tmp/phone.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 400)
        code, text = self.agent("finish", "--report", REPORT, "--checked", "Chrome at 360 px: each row fits", "--evidence", ".atipspec/tmp/phone.png", session=at[0], name=at[1])
        self.assertEqual(code, 0, text)
        self.assertEqual((self.status(), len(self.decided())), (["completed"], 1))
        self.no_window()

    @in_both
    def test_what_they_did_not_answer_is_asked_with_the_next_proposal(self, at):
        self.proposes(MONGO, DRAFT_Q, self.LINES, asked="La cola, en MongoDB")
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says(SPANISH)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.assertIn("La cola vive en MongoDB", self.after)
        self.assertEqual(self.ends(self.proposal()), "")
        self.says("sí")
        self.assertEqual((self.page(), self.there(QUEUE), len(self.decided())), (BEFORE + NEW, MONGO, 1))

    @in_both
    def test_nor_when_another_work_came_in_between(self, at):
        """It waits by itself, and goes on with the work that proposes something."""
        self.proposes()
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says("Pon el pie en minúscula")
        self.assertIsNone(self.edit("web/foot.html", "<p>b\n", *at))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.ends("El pie está en minúscula."), "")
        self.assertEqual(sorted(self.status()), ["completed", "implemented"])
        self.says(SPANISH)
        told = self.writes(".atipspec/drafts/queue.md", BEFORE + NEW)
        self.assertIn(SAID[0], told)
        self.assertIn(SAID[0], self.ends(PROPOSAL))
        self.assertEqual(self.ends(PROPOSAL.replace(LOOK, "\n".join(f"- {line}" for line in SAID) + f"\n\n{LOOK}")), "")
        self.says("sí")
        self.assertEqual((self.page(), self.there(PRICES), len(self.decided())), (BEFORE + NEW, VAT, 1))
        self.assertEqual(sorted(self.status()), ["cancelled", "completed", "ready"])

    @in_both
    def test_a_no_takes_both_out(self, at):
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says(SPANISH)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.writes(DRAFT_Q, MONGO)
        self.assertEqual(self.ends(self.proposal()), "")
        self.says("no, déjalo")
        self.assertEqual((self.page(), self.there(QUEUE), self.there(DRAFT_Q), self.status(), self.decided()), (BEFORE, None, None, ["cancelled"], []))


class WithASmallChange(Decisions):
    def small(self):
        self.says("Pon el título en mayúscula. Y los precios, sin IVA a partir de ahora.")
        self.assertIn("It holds nothing back", self.writes(DRAFT_P, VAT))
        self.assertIsNone(self.edit("web/index.html", "<p>A\n", *self.at))

    @in_both
    def test_it_holds_nothing_back_and_is_asked_at_the_end(self, at):
        self.small()
        code, text = self.agent("finish", session=at[0], name=at[1])
        self.assertEqual(code, 0, text)
        self.assertIn(f"Proposed    {PRICES}: nobody said yet whether it is decided.", text)
        for line in (*SAID, YES):
            self.assertIn(line, text)
        self.assertEqual(sorted(self.status()), ["completed", "in_progress"])
        self.assertEqual(self.ends(shown(SAID, before="El título está en mayúscula.")), "")
        self.assertIn("Nothing else is needed for it", self.says("vale"))
        self.assertEqual((self.there(PRICES), self.status()), (VAT, ["completed", "completed"]))
        self.assertEqual(len(self.decided()), 1)
        self.no_window()

    @in_both
    def test_it_is_told_once_while_the_work_goes_on(self, at):
        self.small()
        self.assertNotIn("IVA", str(self.edit_file("web/foot.html", "<p>b\n", *at)))
        self.assertIn("aún no está comprobado", self.ends("El título está en mayúscula."))  # first what was done, and then what is decided

    @in_both
    def test_what_was_done_is_checked_before_they_are_asked(self, at):
        self.small()
        self.assertIn("lo que ha cambiado aún no está comprobado", self.ends(shown(SAID)).lower())
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.ends(shown(SAID), again=True), "")
        self.says("sí")
        self.assertEqual((self.there(PRICES), set(self.status())), (VAT, {"completed"}))

    @in_both
    def test_what_they_say_of_it_says_nothing_of_the_rest(self, at):
        for answer, page in (("sí", VAT), ("no, déjalo", None)):
            self.begin(at)
            self.small()
            self.assertIn("aún no está comprobado", self.ends(shown(SAID)))
            self.assertEqual(self.ends(shown(SAID), again=True), "")  # it ends all the same: they are asked
            said = self.says(answer)
            self.assertIn("atipspec finish" if page else "the rest of that work stays as it is", said)
            self.assertEqual((self.there(PRICES), self.there(DRAFT_P), self.there("web/index.html")), (page, None, "<p>A\n"))
            self.assertNotIn("completed", self.status())
            code, text = self.agent("finish", session=at[0], name=at[1])
            self.assertEqual(code, 0, text)
            self.assertNotIn("Proposed", text)
            self.assertEqual(self.status(), ["completed"])

    @in_both
    def test_a_work_that_ends_while_the_session_has_another_one(self, at):
        self.small()
        self.assertIn("aún no está comprobado", self.ends("El título está en mayúscula."))
        self.assertEqual(self.ends("El título está en mayúscula.", again=True), "")
        first = self.tasks(at[0])[0]["id"]
        self.says("Ahora quiero otra cosa: añade un aviso en la cola")
        self.assertIsNone(self.edit("notice.txt", "x\n", *at))
        self.assertEqual(len(self.tasks(at[0])), 2)
        code, text = self.agent("finish", first[:12], session=at[0], name=at[1])
        self.assertEqual(code, 0, text)
        self.assertIn(YES, text)
        self.assertEqual(sorted(self.status()), ["completed", "in_progress"])
        self.assertEqual(self.ends(shown(SAID), again=True), "")
        self.says("sí")
        self.assertEqual(self.there(PRICES), VAT)

    @in_both
    def test_nobody_insists_when_they_do_not_answer(self, at):
        self.small()
        self.agent("finish", session=at[0], name=at[1])
        self.assertEqual(self.ends(shown(SAID)), "")
        told = self.says("Pon también el pie en minúscula")
        self.assertNotIn(YES, told)
        self.assertNotIn("Not finished in this chat", told)
        self.assertIsNone(self.edit("web/foot.html", "<p>b\n", *at))
        code, text = self.agent("finish", session=at[0], name=at[1])
        self.assertEqual(code, 0, text)
        self.assertNotIn(YES, text)
        self.assertEqual(self.ends("El pie está en minúscula."), "")
        self.assertEqual((self.there(PRICES), self.there(DRAFT_P), self.decided()), (None, VAT, []))
        self.assertEqual(sorted(self.status()), ["completed", "completed", "implemented"])
        # It still waits, and when they come back to it their yes is taken.
        self.says("¿Y lo del IVA?")
        self.assertEqual(self.ends(shown(SAID)), "")
        self.says("sí")
        self.assertEqual((self.there(PRICES), set(self.status())), (VAT, {"completed"}))


class TwoThatWait(Decisions):
    @in_both
    def test_the_one_that_is_shown_is_the_one_that_they_answer(self, at):
        self.proposes()
        self.says("Pon el título en mayúscula")
        self.assertIsNone(self.edit("web/index.html", "<p>A\n", *at))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.ends("Está en mayúscula."), "")
        self.proposes(MONGO, DRAFT_Q, [*WithAFeature.LINES, *SAID], asked="Y la cola, en MongoDB")  # both, as nobody answered the first one
        self.says("sí")
        self.assertEqual((self.there(PRICES), self.there(QUEUE), len(self.decided())), (VAT, MONGO, 1))
        self.assertEqual({*self.status()}, {"completed", "cancelled"})


class AnotherAssistantGoesOn(Decisions):
    def test_what_waits_goes_with_the_work(self):
        for at, other in ((CLAUDE, CODEX), (CODEX, CLAUDE)):
            with self.subTest(other[1]):
                self.begin(at)
                WithASmallChange.small(self)
                self.assertEqual(self.agent("checkpoint", "--pending", "el pie", session=at[0], name=at[1])[0], 0)
                self.hook("SessionStart", *other, source="startup")
                self.says("Sigue con lo que había", other)
                code, text = self.agent("resume", session=other[0], name=other[1])
                self.assertEqual(code, 0, text)
                self.assertIn(f"Decisions: {PRICES} (proposed, and nobody accepted it yet)", text)
                self.assertEqual(self.agent("finish", session=other[0], name=other[1])[0], 0)
                self.assertEqual(self.ends(shown(SAID), other), "")
                self.says("sí", other)
                self.assertEqual((self.there(PRICES), {*self.status(other)}), (VAT, {"completed"}))


class WhatIsInForce(Decisions):
    WAS = ["Hasta ahora estaba decidido: Los precios se guardan sin IVA", "Deja de decir: Por qué: cada país tiene el suyo."]
    NOW = ["Decisión: Los precios se guardan con IVA", "Por qué: es lo que se cobra."]

    @in_both
    def test_to_change_it_needs_their_yes_and_holds_the_code(self, at):
        self.decided_before()
        self.says("Guarda los precios con IVA")
        told = self.writes(DRAFT_P, GROSS)
        for line in (*self.NOW, *self.WAS, "Write no code before"):
            self.assertIn(line, told)
        stopped = self.edit("queue_app.py", LAST, *self.at)
        self.assertIn(YES, stopped)
        self.assertEqual((self.there(PRICES), self.read("queue_app.py")), (VAT, FIRST))
        self.assertIn(self.WAS[0], self.ends(shown(self.NOW)))
        self.assertEqual(self.ends(shown([*self.NOW, *self.WAS])), "")
        self.says("sí")
        self.assertEqual((self.there(PRICES), self.status()), (GROSS, ["completed"]))
        self.assertIsNone(self.edit("queue_app.py", LAST, *self.at))

    def test_only_what_changes_is_said_with_its_title(self):
        self.begin()
        self.decided_before(VAT + "\n- En todos los países\n- También en las ofertas\n")
        self.proposes(VAT + "\n- En todos los países\n- Salvo en las ofertas\n",
                      lines=["Decisión: Los precios se guardan sin IVA", "Salvo en las ofertas", "Deja de decir: También en las ofertas"])
        self.says("sí")
        self.assertIn("Salvo en las ofertas", self.there(PRICES))

    @in_both
    def test_to_take_it_out_needs_their_yes(self, at):
        self.decided_before()
        out = f"---\nstatus: retired\n---\n{VAT}"
        self.proposes(out, lines=["Deja de estar decidido: Los precios se guardan sin IVA", self.WAS[1]], asked="Lo del IVA ya no vale")
        self.assertEqual(self.there(PRICES), VAT)
        other = self.says("Calcula los precios del pedido", ("other", "claude"))
        self.assertIn("cada país tiene el suyo", other.partition("Proposed in")[0])
        self.assertIn("It proposes that this is no longer decided", other.partition("Proposed in")[2])
        self.says("sí")
        self.assertEqual((self.there(PRICES), self.status()), (out, ["completed"]))
        self.assertNotIn("cada país", self.says("Calcula los precios del pedido", ("another", "claude")))

    @in_both
    def test_one_that_takes_the_place_of_another_is_one_question(self, at):
        """Two pages change, and neither does without the other."""
        self.decided_before()
        self.says("Los precios, con IVA a partir de ahora")
        self.writes(DRAFT_P, f"---\nstatus: superseded\n---\n{VAT}")
        self.writes(".atipspec/drafts/decisions/gross.md", GROSS)
        self.assertIn(YES, self.edit("queue_app.py", LAST, *at))
        lines = [*self.NOW, "Deja de estar decidido: Los precios se guardan sin IVA", self.WAS[1]]
        self.assertIn(lines[2], self.ends(shown(self.NOW)))
        self.assertEqual(self.ends(shown(lines)), "")
        self.says("sí")
        self.assertEqual((self.there(f"{DECIDED}/gross.md"), self.there(PRICES), self.status()), (GROSS, f"---\nstatus: superseded\n---\n{VAT}", ["completed"]))
        self.assertEqual(len(self.decided()), 1)
        told = self.says("Calcula los precios del pedido", ("another", "claude"))
        self.assertIn("es lo que se cobra", told)
        self.assertNotIn("cada país", told)

    @in_both
    def test_to_say_in_its_page_that_it_is_only_proposed_is_to_take_it_out(self, at):
        """Nobody would be told of it any more, and no line of what it says would have changed."""
        self.decided_before()
        self.says("Ordena los precios")
        self.writes(PRICES, f"---\nstatus: proposed\n---\n{VAT}")
        self.assertEqual(self.there(PRICES), VAT)
        self.agent("finish", session=at[0], name=at[1])
        self.assertEqual((self.there(PRICES), self.decided()), (VAT, []))

    @in_both
    def test_with_another_name_it_says_the_same_or_it_waits(self, at):
        other, draft = f"{DECIDED}/vat.md", ".atipspec/drafts/decisions/vat.md"
        for before, text, now in ((VAT, VAT, (VAT, None)), (VAT, GROSS, (None, GROSS)), (f"---\nstatus: retired\n---\n{VAT}", GROSS, (None, GROSS))):
            self.begin(at)
            self.decided_before(before)
            self.says("Ordena los archivos")

            def act(text=text):
                (self.root / PRICES).unlink()
                self.write(other, text)
            self.do("python3 tools/tidy.py", act, at=at)
            self.assertEqual((self.there(other), self.there(draft)), now)

    @in_both
    def test_to_delete_its_file_is_to_propose_that_it_is_out(self, at):
        """A file that goes takes what it said with it, and the client would ask for it in its own way."""
        self.decided_before()
        self.says("Borra lo del IVA, que ya no vale")
        lines = [lambda: self.do(f"rm {PRICES}", at=at), lambda: self.do(f"git rm -q {PRICES}", at=at)]
        if at is CODEX:
            lines.append(lambda: self.tool("apply_patch", {"command": f"*** Begin Patch\n*** Delete File: {PRICES}\n*** End Patch"}, *at)[0])
        for line in lines:
            self.assertIn(f"Propónlo: el mismo texto en {DRAFT_P}, con `status: retired`", line())
        self.assertEqual(self.there(PRICES), VAT)
        self.proposes(f"---\nstatus: retired\n---\n{VAT}", lines=["Deja de estar decidido: Los precios se guardan sin IVA", self.WAS[1]], asked="sí, bórralo")
        self.says("sí")
        self.assertEqual(self.status()[0], "completed")
        self.assertNotIn("Propónlo", self.do(f"rm {PRICES}", at=at) or "")  # it says nothing that is in force now: it is a file as any other

    def test_where_the_client_asks_them_it_asks_about_that_file(self):
        self.begin()
        self.tells = False
        self.decided_before()
        self.says("Borra lo del IVA, que ya no vale")
        self.assertIn("borra archivos", self.do(f"rm {PRICES}", (self.root / PRICES).unlink, yes=True))
        self.assertEqual(self.agent("finish")[0], 0)
        self.assertEqual((self.there(PRICES), self.there(DRAFT_P), len(self.decided())), (None, None, 1))

    @in_both
    def test_one_that_a_program_takes_away_is_in_force_until_their_yes(self, at):
        for answer in ("no, déjalo", "sí"):
            self.begin(at)
            self.decided_before(f"---\naffects: [notes]\n---\n{VAT}")
            self.says("Limpia lo que sobra")
            self.assertIsNone(self.do("python3 tools/clean.py", (self.root / PRICES).unlink, at=at))
            self.assertIn("Deja de estar decidido: Los precios se guardan sin IVA", self.after)
            self.assertEqual(self.there(PRICES), f"---\naffects: [notes]\n---\n{VAT}")
            self.assertEqual(self.ends(shown(["Deja de estar decidido: Los precios se guardan sin IVA", self.WAS[1]])), "")
            self.says(answer)
            out = "status: retired\n" * (answer == "sí")
            self.assertEqual(self.there(PRICES), f"---\n{out}affects: [notes]\n---\n{VAT}")

    def test_what_git_takes_away_is_not_put_back(self):
        self.begin()
        self.git("branch", "before")
        self.decided_before()
        self.says("Ve a la otra rama")
        self.do("git switch before", lambda: self.git("switch", "-q", "before"))
        self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (None, None))

    def test_what_a_person_changes_by_hand_is_theirs(self):
        self.begin()
        self.decided_before()
        self.write(PRICES, GROSS)
        self.says("Pon el título en mayúscula")
        self.assertIsNone(self.edit("web/index.html", "<p>A\n", *self.at))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertEqual((self.there(PRICES), self.there(DRAFT_P), self.decided()), (GROSS, None, []))


class OnlyWhatThisSessionProposed(Decisions):
    OTHER = ("claude-2", "claude")

    @in_both
    def test_each_yes_is_for_what_that_session_showed(self, at):
        other = self.OTHER if at is CODEX else CODEX
        self.says("La cola, en MongoDB", other)
        self.writes(DRAFT_Q, MONGO, other)
        self.proposes()
        self.says("sí")
        self.assertEqual((self.there(PRICES), self.there(QUEUE), self.there(DRAFT_Q)), (VAT, None, MONGO))
        self.assertEqual(self.ends(shown(WithAFeature.LINES), other), "")
        self.says("sí", other)
        self.assertEqual((self.there(QUEUE), self.there(DRAFT_Q), len(self.decided())), (MONGO, None, 2))

    @in_both
    def test_nor_is_it_asked_with_a_feature_of_this_one(self, at):
        other = self.OTHER if at is CODEX else CODEX
        self.says(LEFT, other)
        self.writes(DRAFT_P, VAT, other)
        self.proposed()
        self.says("sí")
        self.assertEqual((self.page(), self.there(PRICES), self.there(DRAFT_P)), (BEFORE + NEW, None, VAT))
        self.assertIn("es de otra tarea sin terminar", self.edit_file(DRAFT_P, GROSS, *at)[0])


class WrittenInItsPlace(Decisions):
    @in_both
    def test_it_goes_to_its_draft_whatever_writes_it(self, at):
        for how in ("the editor", "a line", "a script"):
            for before in (None, GROSS):
                with self.subTest(how, before=bool(before)):
                    self.begin(at)
                    if before:
                        self.decided_before(before)
                    self.says(LEFT)
                    if how == "the editor":
                        told = self.writes(PRICES, VAT)
                    else:
                        line = "python3 tools/note.py" if how == "a script" else f"mkdir -p {DECIDED} && cat > {PRICES} <<'E'\n{VAT}E"
                        self.assertIsNone(self.do(line, lambda: self.write(PRICES, VAT), at=at))
                        told = self.after
                    self.assertEqual((self.there(PRICES), self.there(DRAFT_P)), (before, VAT))
                    self.assertIn(f"What is decided is what they last accepted, so what you wrote there is a draft now: {DRAFT_P}", told)
                    self.assertEqual(self.ends(shown([*SAID, *(["Hasta ahora estaba decidido: Los precios se guardan con IVA", "Deja de decir: Por qué: es lo que se cobra."] if before else [])])), "")
                    self.says("sí")
                    self.assertEqual((self.there(PRICES), self.status()), (VAT, ["completed"]))
                    self.no_window()

    @in_both
    def test_it_is_not_committed_before_their_yes(self, at):
        self.says(LEFT)
        line = f"mkdir -p {DECIDED} && cat > {PRICES} <<'E'\n{VAT}E\ngit add -A && git commit -m x"
        self.assertIn("Lo que se decide no se escribe y se confirma en Git en la misma orden", self.do(line, at=at))
        self.writes(PRICES, VAT)
        self.assertIsNone(self.do("git add -A", lambda: self.git("add", "-A"), at=at))
        self.assertIsNone(self.do("git commit -qm x", lambda: self.git("commit", "-qm", "x"), at=at))
        self.assertNotIn("prices", self.git("ls-files"))

    def test_in_codex_it_goes_in_a_patch_of_its_own(self):
        self.begin(CODEX)
        self.says(LEFT)
        for name in (DRAFT_P, PRICES):
            patch = f"*** Begin Patch\n*** Add File: {name}\n+x\n*** Update File: queue_app.py\n*** End Patch"
            self.assertIn("en un parche aparte", self.tool("apply_patch", {"command": patch}, *CODEX)[0])

    @in_both
    def test_one_file_for_each_one(self, at):
        self.says(LEFT)
        self.assertIn("sin carpetas dentro", self.edit_file(f"{DECIDED}/shop/prices.md", VAT, *self.at)[0])


class WhileItWaits(Decisions):
    @in_both
    def test_it_is_told_as_a_proposal_with_what_is_decided_beside_it(self, at):
        self.decided_before(GROSS)
        self.says(LEFT)
        self.writes(DRAFT_P, VAT)
        told = self.says("Calcula los precios del pedido", ("other", "claude"))
        force, _, proposed = told.partition(f"Proposed in {DRAFT_P} by another work. Nobody accepted it")
        self.assertIn("es lo que se cobra", force)
        self.assertNotIn("cada país tiene el suyo", force)
        self.assertIn("cada país tiene el suyo", proposed)
        self.assertNotIn("draft:root:decisions:prices", told.partition("\n")[2].partition("\n")[0])

    @in_both
    def test_one_that_is_new_is_never_told_as_decided(self, at):
        self.says(LEFT)
        self.writes(DRAFT_P, VAT)
        told = self.says("Calcula los precios del pedido", ("other", "claude"))
        self.assertIn(f"Proposed in {DRAFT_P} by another work. Nobody accepted it", told)
        self.assertNotIn("Written in this project as decided", told)
        self.assertNotIn("Current decisions apply", told)
        self.ends(shown(SAID))
        self.says("sí")
        told = self.says("Calcula los precios del pedido", ("another", "claude"))
        self.assertIn("Current decisions apply, if they are about this: legacy:root:decisions:prices", told)
        self.assertNotIn("no yes of a person", told)

    @in_both
    def test_the_reviewer_is_given_what_is_decided(self, at):
        self.decided_before(GROSS)
        self.says(LEFT, ("other", "claude"))
        self.writes(DRAFT_P, VAT, ("other", "claude"))
        self.says(SPANISH)
        self.writes(DRAFT_Q, MONGO)
        self.assertIsNone(self.edit("web/index.html", "<p>A\n", *at))
        with connect(self.ws) as db:
            text = given.decisions(db, self.ws, ["file:root:web/index.html"], "")
        self.assertRegex(text, r"es lo que se cobra\. \(\.atipspec/decisions/prices\.md; a change of it is proposed, and nobody accepted it yet\)")
        self.assertNotIn("cada país", text)
        self.assertRegex(text, r"otro servicio más\. \(\.atipspec/drafts/decisions/queue\.md; proposed, and nobody accepted it yet\)")

    def test_search_says_which_is_which(self):
        self.begin()
        self.decided_before(GROSS)
        self.says(LEFT)
        self.writes(DRAFT_P, VAT)
        text = self.cli_as(["search", "precios"], person=True)[1]
        for line in text.split("\n"):
            self.assertFalse("cada país" in line and "nobody accepted it" not in line, line)
        self.assertRegex(text, r"es lo que se cobra")


class AConflictOfGit(Decisions):
    """What resolves it is in the page itself, as Git needs it there, and waits for their yes all the same."""

    OURS, THEIRS, BOTH = (VAT.replace("cada país tiene el suyo", why) for why in ("lo pide la ley", "lo pide el contable", "lo piden la ley y el contable"))

    def sides(self):
        self.decided_before()
        self.says("Junta las dos ramas")
        for branch, text in (("theirs", self.THEIRS), ("main", self.OURS)):
            self.git("switch", "-q", *(["-c"] if branch == "theirs" else []), branch)
            self.write(PRICES, text)
            self.git("commit", "-qam", branch)
        done = subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "merge", "theirs"], cwd=self.root, capture_output=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("<<<<<<<", self.there(PRICES))

    def commits(self, at):
        def act():
            self.git("add", "-A")
            self.git("commit", "-q", "--allow-empty", "-m", "merge")
        return self.do("git add -A && git commit -qm merge", act, at=at)

    @in_both
    def test_what_resolves_it_waits_for_their_yes(self, at):
        self.sides()
        self.assertIn("conflicto de Git", self.commits(at))  # nobody commits the marks
        self.assertIsNone(self.do("python3 tools/join.py", lambda: self.write(PRICES, self.BOTH), at=at))
        self.assertIn("resuelve un conflicto de Git y nadie lo ha aceptado todavía", self.commits(at))
        other = self.says("Calcula los precios del pedido", ("other", "claude"))
        self.assertIn("lo pide la ley", other.partition("Proposed in")[0])
        self.assertEqual(self.ends(shown(["Decisión: Los precios se guardan sin IVA", "Por qué: lo piden la ley y el contable.", "Deja de decir: Por qué: lo pide la ley."])), "")
        self.says("sí")
        self.assertIsNone(self.commits(at))
        self.assertEqual(self.git("show", f"HEAD:{PRICES}"), self.BOTH)


class ALineOfAShell(Decisions):
    """What a line does with what was decided is judged as with a specification; in a guided project, as it always was."""

    LINES = ("cat P", "git diff P", "git add P", "git checkout HEAD -- P", "git rm P", "git rm --cached P", "rm P", "rm -rf F", "mv P F/other.md", "mv D P", "cp D P", "cp P D", "mkdir -p F",
             "mkdir -p T", "touch P", "echo x > P", "cat > D <<'E'\nx\nE", "python3 - <<'E'\nopen('P','w').write('x')\nE", "python3 - <<'E'\nimport os\nos.remove('P')\nE", "sed -i '' 's/a/b/' P",
             "rm D", "mv D T/q.md", "ln -s a.txt P", "chmod +x P", "git show HEAD:P > D", "ls F", "find F -delete")

    def judged(self, line, folder, waits):
        names = {"P": f"{folder}/p.md", "D": f"{waits}/p.md", "F": folder, "T": waits}
        action, _, factors, effect = hooks._action(self.ws, "claude", "Bash", {"command": re.sub(r"\b[PDFT]\b", lambda name: names[name[0]], line)}, self.root, "claude-1")
        return action, sorted(factors), effect.effect

    def test_it_is_judged_as_one_that_touches_a_specification(self):
        self.begin()
        for folder in (".atipspec/specs", DECIDED, ".atipspec/drafts", ".atipspec/drafts/decisions"):
            self.write(f"{folder}/p.md", "# One\n")
        specified = (".atipspec/specs", ".atipspec/drafts")
        for line in self.LINES:
            with self.subTest(line):
                self.assertEqual(self.judged(line, DECIDED, ".atipspec/drafts/decisions"), self.judged(line, *specified))
        self.write(".atipspec/config.yaml", "schema: 1\nname: shop\n")
        for line in ("echo x > P", "cp D P", "rm P", "echo x > D", "mkdir -p T"):
            with self.subTest(line, guided=True):
                self.assertIn("irreversible", self.judged(line, DECIDED, ".atipspec/drafts/decisions")[1])


class InAGuidedProject(Decisions):
    """There a decision has another form, and is accepted with the contract."""

    @in_both
    def test_nothing_of_this_is_done(self, at):
        self.write(".atipspec/config.yaml", "schema: 1\nname: shop\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "guided")
        self.command("index")
        self.says(LEFT)
        path = f"{DECIDED}/DEC-001-prices.md"
        text = f"---\nid: DEC-001\nstatus: proposed\naffects: [contract]\n---\n{VAT}"
        told = self.writes(path, text)
        self.assertNotIn("draft", told)
        self.assertNotIn(YES, told)
        self.assertEqual(self.there(path), text)
        self.assertFalse((self.root / ".atipspec/drafts/decisions").exists())
        self.assertFalse(drafts.is_page(self.ws, f"file:root:{path}"))
        self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
        self.assertEqual(self.decided(), [])
        self.assertIsNotNone(self.do(f"echo x >> {path}", at=at))  # a line that writes there is asked before, as always


class ManyThatWait(Decisions):
    """What a client waits for is thirty seconds: an event takes less than three, whatever waits."""

    def takes(self, **events):
        took = {}
        for what, act in events.items():
            began = time.perf_counter()
            act()
            took[what] = time.perf_counter() - began
        self.assertLess(max(took.values()), 6, took)  # each one is two events, before and after

    def page(self, number, more=""):
        return f"# What the area {number} does is decided\n\nWhy: it is {more}number {number}.\n"

    def test_sixty_of_each_kind_that_other_works_proposed(self):
        for number in range(60):
            self.write(place(number), page(number))
            self.write(f"{DECIDED}/d{number}.md", self.page(number))
        self.git("add", ".atipspec/specs", DECIDED)
        self.git("commit", "-qm", "pages")
        for number in range(60):
            self.write(place(number, "drafts"), page(number, MORE))
            self.write(f".atipspec/drafts/decisions/d{number}.md", self.page(number, "the "))
        self.command("index")
        self.says(LEFT)
        self.takes(draft=lambda: self.writes(DRAFT_P, VAT), file=lambda: self.writes("web/index.html", "<p>A\n"), line=lambda: self.do("python3 look.py"),
                   end=lambda: self.agent("finish"), question=lambda: self.ends(shown(SAID)), yes=lambda: self.says("sí"))
        self.assertEqual((self.there(PRICES), self.there(f"{DECIDED}/d7.md")), (VAT, self.page(7)))

    def test_sixty_of_its_own(self):
        self.says("Apunta todo esto")

        def writes():
            for number in range(60):
                self.write(f".atipspec/drafts/decisions/d{number}.md", self.page(number))
        self.takes(draft=lambda: self.do("python3 write.py", writes), file=lambda: self.writes("web/index.html", "<p>A\n"), line=lambda: self.do("python3 look.py"),
                   end=lambda: self.agent("finish"), question=lambda: self.ends("Hecho."))
        self.assertEqual(len(self.tasks()[0]["changed"]), 60)
        lines = [line for number in range(60) for line in (f"Decisión: What the area {number} does is decided", f"Why: it is number {number}.")]
        self.takes(question=lambda: self.assertEqual(self.ends(shown(lines)), ""), yes=lambda: self.says("sí"))
        self.assertEqual(len([*(self.root / DECIDED).glob("*.md")]), 60)


class WhatAPageSays(unittest.TestCase):
    def test_each_thing_that_it_says_is_a_line(self):
        said = decisions.read("""---
status: accepted
affects: [a]
---
# Everything lives in MongoDB

Why: one system
to keep.
Instead of: Redis.

## Limits
- up to 3 < 4
  of them
1. in order
### Later
| a | b |
|---|---|
```
x = 1
```
<!-- not seen -->
## Nothing under it
""")
        self.assertEqual(said["rest"], ["# Everything lives in MongoDB", "Why: one system to keep.", "Instead of: Redis.", "Limits: up to 3 < 4 of them", "Limits: in order",
                                        "Limits: Later: | a | b |", "Limits: Later: x = 1", "Limits: Later: <!-- not seen -->", "Nothing under it"])

    def test_the_form_that_guided_delivery_gives_them_is_read_too(self):
        said = decisions.read('---\nid: DEC-001\ntitle: "Use httpx"\nstatus: accepted\naffects: [notes]\nsupersedes: null\n---\n\n## Context\n\nTwo clients.\n\n## Decision\n\nhttpx, and no other.\n\n## Revisit when\n')
        self.assertEqual((said["rest"], said["problems"], decisions.in_force(said)), (["# Use httpx", "Context: Two clients.", "Decision: httpx, and no other.", "Revisit when"], [], True))
        for state, holds in (("proposed", False), ("rejected", False), ("superseded", False), ("retired", False), ("accepted", True), ("whatever", True)):
            self.assertEqual(decisions.in_force(decisions.read(f"---\nstatus: {state}\n---\n# One\n")), holds, state)

    def test_what_takes_a_file_away_says_the_same_of_it(self):
        for text in (VAT, f"---\naffects: [a]\nstatus: accepted\n---\n{VAT}", f"---\r\nstatus: accepted\r\n---\r\n{VAT}"):
            out = decisions.taken_out(text.encode()).decode()
            self.assertTrue(decisions.read(out)["retired"])
            self.assertEqual((decisions.read(out)["said"], out.count("status:")), (decisions.read(text)["said"], 1))

    def test_what_is_another_text_for_a_person(self):
        mark = lambda text: specs.mark_of(f"file:root:{PRICES}", text)  # noqa: E731
        base = "# Retries stay < 3\n\n## Why\n\nIt is enough.\n"
        for same in (base.replace("\n", "\r\n"), base + "\n\n", "---\naffects: [x]\n---\n" + base, base.replace("It is enough", "It  is\nenough")):
            self.assertEqual(mark(base), mark(same), same)
        for other in (base.replace("<", ">"), base.replace("Why", "Instead of"), base + "\nBut in the shop.\n", "---\ntitle: Retries stay > 3\n---\n" + base, base.replace("# Retries", "## Retries")):
            self.assertNotEqual(mark(base), mark(other), other)

    def test_every_language_has_its_question(self):
        self.assertEqual({*chat.QUESTIONS["decision"]}, {*chat.LANGUAGES})
        for how in ("new", "was", "out", "gone"):
            self.assertEqual(len({chat.decides(how, "x", lang) for lang in chat.LANGUAGES}), 3)
        self.assertEqual(chat.kind({"spec": {f"file:root:{PRICES}": "a", f"file:root:{PAGE}": "b"}}), "spec")
        self.assertEqual(chat.kind({"spec": {f"file:root:{PRICES}": "a"}}), "decision")
        self.assertIsNone(re.search(r"[<>]", chat.QUESTIONS["decision"]["es"]))


if __name__ == "__main__":
    unittest.main()
