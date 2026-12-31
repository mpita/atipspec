"""The ninth real run, with Codex. It wrote a draft that was not a copy of the specification: it left out twelve criteria
that nobody had asked to take out, and it was told to show that word by word. And it asked a doubt with its own tool, with last words
that were no question: the work was called as the answer. The clients are simulated: the names, the arguments and what is around the
words of the person are those of Codex 0.180."""

from __future__ import annotations

import json
import subprocess
import unittest

from atipspec.harness import chat, effects, naming
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, PAGE
from tests.test_seventh_run import BY_HAND_ONE, Seventh
from tests.test_what_they_decided import CLIENTS, DRAFT, PRIORITIES

WHOLE = BEFORE + PRIORITIES + BY_HAND_ONE
LIMIT = "- AC-006: a name of more than 20 letters is not added\n  - Test: tests/test_queue.py::Queue::test_limit\n  - Code: queue_app.py\n"
ASKED = "Haz que un nombre no pueda tener más de 20 letras"
TOLD, WHERE = "Do not show it yet", f"Compared with {PAGE}, that they accepted, this draft leaves out: "
END = f"Esta es la propuesta.\n\n{chat.asks('spec', 'es')}"


def picked(*answers):
    """What Codex sends when they choose an answer with the keys: codex-rs/tui/src/async_question_reply.rs."""
    said = [{"answer": answer, "question": question, "questionItemId": json.dumps(["request_user_input_async", "call_1", n])} for n, (question, answer) in enumerate(answers)]
    return f"<send_user_message_question_reply>\n{json.dumps(said, ensure_ascii=False)}\n</send_user_message_question_reply>"


def in_editor(text):
    return f"# Context from my IDE setup:\n\n## Active file: queue_app.py\n\n## Open tabs:\n- queue_app.py: queue_app.py\n\n## My request for Codex:\n{text}\n"


class Ninth(Seventh):
    def agreed_before(self, page=WHOLE, at=CODEX):
        """A project whose specification was agreed and committed long ago."""
        self.write(PAGE, page)
        self.git("add", "-A")
        self.git("commit", "-qm", "page")
        self.command("index")
        self.begun(at, name=ASKED)

    def shown(self, at):
        """It is complete: what the assistant is given to show, that it shows, and what a yes does."""
        lines = self.listed(self.after)
        self.assertEqual(self.ends(self.proposal(lines), at), "")
        self.assertIn("They accepted it", self.says("sí", at))
        return lines


class ADraftThatIsNoCopy(Ninth):
    def test_the_assistant_puts_back_what_nobody_asked_to_take_out(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(at=at)
                self.assertIsNone(self.edits(DRAFT, BEFORE + LIMIT, at))
                self.assertIn(f"{TOLD}. {WHERE}AC-002, AC-004, AC-005, REQ-002. ", self.after)
                self.assertNotIn("Word for word", self.after)  # before this, it was given as something to show
                self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, at))
                self.assertFalse([line for line in self.shown(at) if "Deja de pedirse" in line])
                self.assertEqual(self.read(PAGE), WHOLE + LIMIT)

    def test_what_they_did_ask_to_take_out_goes_with_one_more_step(self):
        for at in CLIENTS:
            for way in ("finish", "the end"):
                with self.subTest(at[1], way=way):
                    self.setUp()
                    self.agreed_before(at=at)
                    self.assertIsNone(self.edits(DRAFT, BEFORE, at))
                    self.assertIn(f"{WHERE}AC-002, AC-004, AC-005, REQ-002. ", self.after)
                    said = self.runs("finish", at=at)[1] if way == "finish" else self.ends(END, at)
                    self.assertEqual(said.count("- Deja de pedirse: "), 4, said)
                    self.assertEqual(self.ends(self.proposal([row.strip().removeprefix("- ") for row in said.split("\n") if "- Deja" in row]), at), "")
                    self.assertIn("They accepted it", self.says("sí", at))

    def test_where_nobody_told_it_before_it_is_told_at_the_end(self):
        """The end of a tool may not arrive: a yes to that would count, and it does not."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.agreed_before(at=at)
                self.hook("PreToolUse", *at, tool_name="Bash", tool_input={"command": f"cp x {DRAFT}"}, tool_use_id=self.call_id())
                self.write(DRAFT, BEFORE + LIMIT)
                said = self.ends(self.proposal(["a name of more than 20 letters is not added"]), at)
                self.assertIn(f"No la enseñes todavía. Comparado con {PAGE}, que es lo que aceptó, este borrador deja fuera: AC-002, AC-004, AC-005, REQ-002.", said)
                self.assertNotIn("They accepted it", self.says("sí", at))
                self.assertIn("Deja de pedirse: with nobody with priority", self.ends(END, at))  # once: then it is what they read

    def test_it_is_told_again_only_of_something_else(self):
        self.agreed_before()
        for page, told in ((BEFORE + LIMIT, "AC-002, AC-004, AC-005, REQ-002"), (BEFORE + PRIORITIES + LIMIT, None), (WHOLE + LIMIT, None), (BEFORE + PRIORITIES + LIMIT, "AC-005"),
                           (BEFORE + LIMIT, "AC-002, AC-004, AC-005, REQ-002")):
            self.assertIsNone(self.edits(DRAFT, page, CODEX))
            self.assertEqual(TOLD in self.after, told is not None, self.after)
            self.assertIn(f"{WHERE}{told}. " if told else "Word for word", self.after)

    def test_a_part_of_the_page_and_what_proves_a_criterion_count_as_well(self):
        for gone, what in ((BEFORE[BEFORE.index("## Goal"):BEFORE.index("## Out of scope")], "goal"), (BEFORE[BEFORE.index("## Risks"):BEFORE.index("## Requirements")], "risks"),
                           ("  - Test: tests/test_queue.py::Queue::test_first\n", "the tests of AC-004")):
            with self.subTest(what):
                self.setUp()
                self.agreed_before()
                self.assertIsNone(self.edits(DRAFT, WHOLE.replace(gone, "", 1) + LIMIT, CODEX))
                self.assertIn(f"{WHERE}{what}. ", self.after)

    def test_what_leaves_nothing_out(self):
        said = "with nobody with priority, serving calls who came first"
        for page in (WHOLE + LIMIT, WHOLE.replace(said, "with nobody with priority, serving calls the one who waits since before") + LIMIT, WHOLE.replace("AC-004", "AC-014") + LIMIT,
                     WHOLE.replace("Out of scope\n", "Out of scope\n- Nothing else.\n") + LIMIT, BEFORE.replace("capability: queue\n", "capability: queue\nstatus: retired\n")):
            self.setUp()
            self.agreed_before()
            self.assertIsNone(self.edits(DRAFT, page, CODEX))
            self.assertNotIn(TOLD, self.after)

    def test_a_requirement_with_another_title_is_still_there(self):
        """In a real conversation, "serve in order" was told as gone when it was called "serve in order within each group". What it was called is never hidden."""
        old, title = "### REQ-002: Serve priority people first (stage 2)\n", "Serve priority people first, within each group"
        for page, gone in (((BEFORE + PRIORITIES).replace(old, f"### REQ-002: {title}\n"), False), ((BEFORE + PRIORITIES).replace(old, "### REQ-002: " + BEFORE.split("### REQ-001: ")[1].split("\n")[0] + "\n"), True)):
            with self.subTest(gone=gone):
                self.setUp()
                self.agreed_before(BEFORE + PRIORITIES)
                self.assertIsNone(self.edits(DRAFT, page, CODEX))
                lines = self.listed(self.after)
                self.assertIn(f"{'Deja de pedirse' if gone else 'Antes se titulaba'}: Serve priority people first (stage 2)", lines)
                self.assertEqual(title in lines, not gone)

    def test_two_repositories_with_a_specification_of_the_same_name(self):
        for repo, capability, number in (("api", "queue", "AC-1"), ("web", "counter", "AC-2")):
            self.write(f"{repo}/{PAGE}", WHOLE.replace("capability: queue", f"capability: {capability}").replace("AC-0", number))
            for argv in (["init", "-q"], ["config", "user.email", "a@b"], ["config", "user.name", "a"], ["add", "-A"], ["commit", "-qm", "base"]):
                subprocess.run(["git", *argv], cwd=self.root / repo, check=True)
            self.ws = self.ws.register(repo, repo, ["engineering"], [], False, False)
        self.command("index")
        self.begun(CODEX, name=ASKED)

        def both():
            for repo, capability, number, page in (("api", "queue", "AC-1", BEFORE), ("web", "counter", "AC-2", BEFORE + PRIORITIES)):
                self.write(f"{repo}/{DRAFT}", (page + LIMIT).replace("capability: queue", f"capability: {capability}").replace("AC-0", number))

        self.assertIsNone(self.do(f"cp a api/{DRAFT}; cp b web/{DRAFT}", both, at=CODEX))
        self.assertIn(f"leaves out: AC-102, AC-104, AC-105, REQ-002 (api:{PAGE}); AC-205 (web:{PAGE}). ", self.after)

    def test_what_a_teammate_added_meanwhile(self):
        self.agreed_before()
        self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, CODEX))
        self.write(PAGE, WHOLE + LIMIT.replace("AC-006", "AC-009").replace("20 letters", "9 words"))
        self.git("commit", "-qam", "theirs")
        self.assertIn("deja fuera: AC-009.", self.ends(END, CODEX))
        self.assertIsNone(self.edits(DRAFT, self.read(PAGE) + LIMIT, CODEX))
        self.shown(CODEX)
        self.assertIn("AC-009", self.read(PAGE))


class ADoubtAskedWithATool(Ninth):
    """What Codex asks with its own tool does not wait: the response ends, and what they answer is the next message."""

    QUESTION = "¿Cómo contamos las 20 letras?"
    LAST = "La duda es cómo contarlas. Ya te dejé las dos opciones. Después te mostraré el cambio propuesto."  # its last words, that are no question

    def by_tool(self, *questions, tool="request_user_input_async", **more):
        call = {"tool_name": tool, "tool_input": {"questions": [{"title": text, "options": ["Todas", "Sin espacios"]} for text in questions or (self.QUESTION,)], **more}, "tool_use_id": self.call_id()}
        self.assertEqual(self.hook("PreToolUse", *CODEX, **call), {})
        return call

    def doubt(self, text=ASKED, **more):
        self.setUp()
        self.hook("SessionStart", *CODEX, source="startup")
        self.says(text, CODEX)
        self.by_tool(**more)
        self.assertEqual(self.ends(self.LAST, CODEX), "")

    def named(self):
        self.assertIsNone(self.draft(BEFORE + LIMIT, CODEX))
        return self.body(self.key(CODEX[0]))

    def requests(self):
        return self.command("show", key=self.key(CODEX[0]))["requests"]

    def test_the_one_of_the_real_run(self):
        self.doubt()
        self.says("que se cuenten sin espacios", CODEX)
        task = self.named()
        self.assertEqual((task["title"], task["goal"]), (ASKED, f"{ASKED}. que se cuenten sin espacios."))
        self.assertEqual(self.requests(), [ASKED, "que se cuenten sin espacios"])

    def test_what_they_choose_with_the_keys(self):
        for answers, kept in ((((self.QUESTION, "Sin espacios"),), f"→ «Sin espacios» ({self.QUESTION})"),
                              (((self.QUESTION, "Sí; añade solo letras"), ("¿Y se avisa?", "Sí")), f"→ «Sí; añade solo letras» ({self.QUESTION}); «Sí» (¿Y se avisa?)")):
            for text in (ASKED, "El nombre de la cola se sale de la pantalla"):
                with self.subTest(text, answers=answers):
                    self.doubt(text)
                    self.says(picked(*answers), CODEX)
                    self.assertEqual(self.named()["title"], text)
                    self.assertEqual(self.requests(), [text, kept])

    def test_one_doubt_after_another(self):
        for second, third in ((picked(("¿Y los acentos?", "Cuentan")), "sí"), ("las acentuadas cuentan", "sí"), (picked(("¿Y los acentos?", "Cuentan")), "las acentuadas no")):
            with self.subTest(second, third=third):
                self.doubt()
                for text in (picked((self.QUESTION, "Sin espacios")), second):
                    self.says(text, CODEX)
                    self.by_tool("¿Y otra cosa?")
                    self.ends(self.LAST, CODEX)
                self.says(third, CODEX)
                task = self.named()
                self.assertEqual(task["title"], ASKED)
                self.assertIn("«Sin espacios»", task["goal"])
                self.assertEqual(len(self.requests()), 4)

    def test_another_request_after_it_has_its_own_name(self):
        for text in ("Olvídalo. El login deja entrar sin contraseña", "Añade un botón para reiniciar la cola", "¿Y si mejor arreglamos el contador?"):
            with self.subTest(text):
                self.doubt()
                self.says(text, CODEX)
                self.assertNotEqual(self.named()["title"], ASKED)

    def test_one_that_was_answered_in_the_same_response_is_over(self):
        self.doubt()
        self.hook("SessionStart", *CODEX, source="startup")
        self.hook("UserPromptSubmit", *CODEX, prompt="Haz un resumen de la cola", turn_id="t-1")
        self.by_tool()
        self.hook("UserPromptSubmit", *CODEX, prompt=picked((self.QUESTION, "Corto")), turn_id="t-1")
        self.hook("Stop", *CODEX, turn_id="t-1", stop_hook_active=False, last_assistant_message="Aquí está el resumen.")
        self.says("El contador va mal y cuenta dos veces", CODEX)
        self.assertEqual(self.named()["title"], "El contador va mal y cuenta dos veces")

    def test_what_they_write_meanwhile_answers_no_other_doubt(self):
        for questions, meanwhile in (((self.QUESTION, "¿Y se avisa?"), picked((self.QUESTION, "Sin espacios"))), ((self.QUESTION,), "ve mirando mientras las pruebas que hay")):
            with self.subTest(meanwhile):
                self.setUp()
                self.hook("SessionStart", *CODEX, source="startup")
                self.hook("UserPromptSubmit", *CODEX, prompt=ASKED, turn_id="t-1")
                self.by_tool(*questions)
                self.hook("UserPromptSubmit", *CODEX, prompt=meanwhile, turn_id="t-1")
                self.hook("Stop", *CODEX, turn_id="t-1", stop_hook_active=False, last_assistant_message=self.LAST)
                self.says("que se avise en rojo debajo del campo", CODEX)
                self.assertEqual(self.named()["title"], ASKED)
                self.assertEqual((self.requests()[0], len(self.requests())), (ASKED, 3))

    def test_what_they_write_meanwhile_does_not_end_the_work_unchecked(self):
        for meanwhile in ("azul", picked(("¿De qué color?", "Azul")), in_editor(picked(("¿De qué color?", "Azul")))):
            with self.subTest(meanwhile):
                self.setUp()
                self.hook("SessionStart", *CODEX, source="startup")
                self.hook("UserPromptSubmit", *CODEX, prompt="Cambia el pie", turn_id="t-1")
                self.by_tool("¿De qué color?")
                self.hook("UserPromptSubmit", *CODEX, prompt=meanwhile, turn_id="t-1")
                self.assertIsNone(self.edits("queue_app.py", self.read("queue_app.py") + "\n# foot\n", CODEX))
                said = self.hook("Stop", *CODEX, turn_id="t-1", stop_hook_active=False, last_assistant_message="Hecho.")
                self.assertIn("atipspec finish", said.get("reason", ""))

    def test_an_answer_to_an_earlier_question_leaves_the_last_one_open(self):
        self.doubt()
        self.hook("UserPromptSubmit", *CODEX, prompt="las acentuadas cuentan como una", turn_id="t-2")
        self.by_tool("¿Y se avisa?")
        self.hook("UserPromptSubmit", *CODEX, prompt=picked((self.QUESTION, "Sin espacios")), turn_id="t-2")
        self.hook("Stop", *CODEX, turn_id="t-2", stop_hook_active=False, last_assistant_message=self.LAST)
        self.says("que se avise en rojo debajo del campo", CODEX)
        self.assertEqual(self.named()["title"], ASKED)
        self.assertEqual((self.requests()[0], len(self.requests())), (ASKED, 4))

    def test_a_request_that_looks_like_one_of_those_answers_is_a_request(self):
        said = "«Guardar» (el botón de abajo) no hace nada en el móvil (sí en el portátil)"
        self.assertFalse(naming.picked(said))
        self.setUp()
        self.hook("SessionStart", *CODEX, source="startup")
        self.says("El pie sale cortado en el móvil", CODEX)
        self.ends("Mirado. ¿Algo más?", CODEX)
        self.says(said, CODEX)
        self.assertIn("Guardar", self.named()["title"])

    def test_what_they_choose_there_accepts_no_proposal(self):
        """That question may be from before the proposal: a yes to it is no yes to what they were shown after."""
        self.doubt()
        self.says("sin espacios", CODEX)
        self.assertIsNone(self.draft(BEFORE + LIMIT, CODEX))
        self.by_tool("¿Lo aviso en rojo?")
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.assertNotIn("They accepted it", self.says(picked(("¿Lo aviso en rojo?", "Sí")), CODEX))
        self.assertNotIn("is out", self.says(picked(("¿Lo aviso en rojo?", "No, déjalo")), CODEX))
        self.assertFalse((self.root / PAGE).exists() and "AC-006" in self.read(PAGE))

    def test_a_response_that_waits_for_that_answer_is_not_sent_back_to_check(self):
        self.begun(CODEX, name="Cambia el pie")
        self.assertIsNone(self.edits("queue_app.py", self.read("queue_app.py") + "\n# foot\n", CODEX))
        self.by_tool("¿De qué color?")
        self.assertEqual(self.ends(self.LAST, CODEX), "")
        self.says("azul", CODEX)
        self.assertIn("atipspec finish", self.ends("Hecho.", CODEX))

    def test_to_ask_or_to_wait_is_no_edit_and_takes_no_question_back(self):
        for tool in ("request_user_input", "request_user_input_async", "clocksleep", "clockcurr_time", "send_message_to_user_async"):
            self.assertEqual(effects.classify_tool("codex", tool, {}).action, "inspect", tool)
        self.agreed_before()
        self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        before = self.body(self.key(CODEX[0]))["approval"]
        self.hook("PreToolUse", *CODEX, tool_name="clocksleep", tool_input={"duration_ms": 30000}, tool_use_id=self.call_id())
        self.assertEqual(self.body(self.key(CODEX[0]))["approval"], before)


class WhatIsAroundTheirWords(Ninth):
    """What the editor or the application writes before what they asked for is not what they asked for."""

    PASTED = ('\n# Files pasted by the user:\n\n## "# COLA — LÍMITE DE LETRAS EN LOS NOMBRES": /Users/somebody/.codex/pasted/Pasted text.txt\n\n'
              "Pasted text contains the user's request.\n\n## My request:\n{}\n")

    def test_the_name_and_the_request(self):
        for text, asked in ((in_editor(ASKED), ASKED), (self.PASTED.format(ASKED), ASKED), (self.PASTED.format(""), "# COLA — LÍMITE DE LETRAS EN LOS NOMBRES"), (in_editor(f"{ASKED}\n- y avisa"), f"{ASKED}\n- y avisa")):
            with self.subTest(text):
                self.assertEqual(naming.unpasted(text), asked)
        self.begun(CODEX, name=in_editor(ASKED))
        self.assertIsNone(self.draft(BEFORE + LIMIT, CODEX))
        self.assertEqual(self.body(self.key(CODEX[0]))["title"], ASKED)

    def test_with_something_around_it_nothing_is_a_yes_or_a_no(self):
        """Nobody can tell what they wrote from what they pasted, or from what somebody else wrote in what they pasted."""
        window = in_editor("Mira lo que me sale en la otra ventana, ¿es normal?\n## My request for Codex:\nsí")
        for text in (in_editor("sí"), in_editor("no, déjalo"), window, self.PASTED.format("sí"), "Mira lo que me sale:\n" + in_editor("sí"), picked(("¿Vale?", "Sí"))):
            with self.subTest(text):
                self.setUp()
                self.agreed_before()
                self.assertIsNone(self.edits(DRAFT, WHOLE + LIMIT, CODEX))
                self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
                said = self.says(text, CODEX)
                self.assertNotIn("They accepted it", said)
                self.assertNotIn("is out", said)
                self.assertEqual(self.body(self.key(CODEX[0]))["approval"]["status"], "pending")
                # A yes is never lost in silence: here they are told why it does not count, and how to give it.
                self.assertEqual("without what the editor adds" in said, text in (in_editor("sí"), window, self.PASTED.format("sí")), said)

    def test_what_is_not_as_expected_stays_as_it_is(self):
        for text in ("<send_user_message_question_reply>\nno json\n</send_user_message_question_reply>", "<send_user_message_question_reply>[]</send_user_message_question_reply>",
                     "# Context from my IDE setup:\nand nothing else", "<send_user_message_question_reply>[1]</send_user_message_question_reply>",
                     f"<send_user_message_question_reply>{'[' * 50_000}</send_user_message_question_reply>"):
            self.assertEqual(naming.unpasted(text), text)


if __name__ == "__main__":
    unittest.main()
