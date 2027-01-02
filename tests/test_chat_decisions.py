"""What a person decides about the work by answering in the chat: a specification is proposed there, changed there and accepted
there, and nothing is asked with a permission. The clients are simulated: what they write in the file of a session about who
sent each message is what Claude Code 2.1.358 and Codex 0.180.0 write in theirs."""

from __future__ import annotations

import ast
import json
import os
import re
import sqlite3
import subprocess
import time
import unittest
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4

from atipspec.harness import approvals, chat, dashboard, lifecycle, specs
from atipspec.project import resource_root
from tests import test_board as board
from tests.test_daily_flow import REPORT
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import ADAPTED, BEFORE, FIRST, HEAD, LAST, NEW, PAGE, PRIORITY, Real

DRAFT = ".atipspec/drafts/queue.md"
ASK = {name: texts["es"] for name, texts in chat.QUESTIONS.items()}
EVA = "with «Ana» and «Eva» with priority, serving calls «Eva»"
FITS = "at 360 px wide, the box and the label of each row fit"
LOOK = "Lo que ninguna prueba demuestra lo miraré yo, con Chrome, y no te lo volveré a preguntar."
TITLE = "Serve priority people first (stage 2)"
PROPOSAL = f"He preparado la propuesta.\n\n**{TITLE}**\n\n- With «Ana» and «Eva» with priority, serving calls **«Eva»**.\n- At 360 px wide, the box and the label of each row fit (sin prueba).\n\n{LOOK}\n\n{ASK['spec']}"
SPANISH = "Quiero añadir un sistema de clientes prioritarios a la cola"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 400


class Chat(Real):
    """The clients write down who sent each message, and a person answers in the chat."""

    at = CLAUDE

    def setUp(self):
        super().setUp()
        self.files, self.turns = {}, {}
        self.mode, self.tells = "auto", True

    def session_file(self, at):
        """The file where the client keeps the session."""
        if at not in self.files:
            self.files[at] = self.scratch / f"{at[0]}.jsonl"
            first = {"type": "session_meta", "payload": {"id": at[0], "source": "vscode", "thread_source": "user"}} if at[1] == "codex" else {"type": "mode"}
            self.files[at].write_text(json.dumps(first) + "\n", encoding="utf-8")
        return self.files[at]

    def hook(self, event, session, name="claude", **payload):
        if hasattr(self, "files"):
            at = (session, name)
            payload = {"transcript_path": str(self.session_file(at)), "permission_mode": self.mode if name == "claude" else "default", **payload}
            if turn := self.turns.get(at):
                payload = {"prompt_id" if name == "claude" else "turn_id": turn, **payload}
        return super().hook(event, session, name, **payload)

    def says(self, text, at=None, origin="human", late=False, **more):
        """Somebody writes in the chat: a person, unless ``origin`` says something else. ``late``: the client writes it down afterwards."""
        at = at or self.at
        self.turns[at] = turn = str(uuid4())
        entry = {"type": "user", "promptId": turn, "message": {"role": "user", "content": text}, "entrypoint": "cli",
                 **({"turnOrigin": origin, "promptSource": "typed" if origin == "human" else "system"} if self.tells else {}), **more}

        def write():
            if at[1] == "claude":
                with self.session_file(at).open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(entry, ensure_ascii=False) + "\n")

        if not late:
            write()
        reply = self.hook("UserPromptSubmit", *at, prompt=text)
        self.write_later = write
        return reply.get("hookSpecificOutput", {}).get("additionalContext", "")

    def ends(self, text, at=None, again=False):
        """The assistant ends its response. Returns what stops it, or ""."""
        reply = self.stop(text, at or self.at, again)
        return reply.get("reason", "") if reply.get("decision") == "block" else ""

    def draft(self, text, at=None):
        """The assistant writes the draft with a program, as Claude Code does in auto mode."""
        return self.do(f"python3 - <<'E'\np='{DRAFT}'\nopen(p,'w',encoding='utf-8').write('''{text}''')\nE", lambda: self.write(DRAFT, text), at=at or self.at)

    def proposed(self, page=BEFORE + NEW, said=PROPOSAL, at=None):
        self.agent("looks", "assistant", "--with", "Chrome", session=(at or self.at)[0], name=(at or self.at)[1])
        self.says(SPANISH, at)
        self.assertIsNone(self.draft(page, at))
        self.assertEqual(self.ends(said, at), "")

    def page(self):
        return self.read(PAGE)

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def no_window(self):
        self.assertEqual(self.asks, [], "the client was made to ask a permission")

    def decided(self):
        return [(a["decision"], a["approver"], a["note"]) for a in self.command("approvals")]

    def built(self, at=None):
        """The code, its tests, and the review, after the page was accepted."""
        at = at or self.at
        self.assertIsNone(self.script("t", {"tests/test_queue.py": HEAD + ADAPTED + PRIORITY}, at))
        self.assertFalse(self.run_tests(*at))
        self.assertIsNone(self.script("c", {"queue_app.py": LAST}, at))
        self.assertTrue(self.run_tests(*at))
        self.review(*at)


class AcceptedInTheChat(Chat):
    def test_a_proposal_a_change_and_a_yes(self):
        """The conversation that the person asked for, in both clients and in each permission mode of Claude Code."""
        for at, mode in ((CLAUDE, "auto"), (CLAUDE, "default"), (CLAUDE, "acceptEdits"), (CLAUDE, "bypassPermissions"), (CODEX, "auto")):
            with self.subTest(at=at[1], mode=mode):
                self.setUp()
                self.at, self.mode = at, mode
                self.hook("SessionStart", *at, source="startup")
                self.proposed()
                self.assertEqual(self.page(), BEFORE)  # what they accepted last is as it was
                said = self.says("Quiero que después de dos prioritarios pase un cliente normal")
                self.assertNotIn("accepted it", said)
                more = NEW + "- AC-004: after two people with priority, a normal one is served\n  - Test: tests/test_queue.py::Queue::test_priority\n  - Code: queue_app.py\n"
                self.assertIsNone(self.draft(BEFORE + more))
                self.assertEqual(self.page(), BEFORE)
                self.assertEqual(self.ends(PROPOSAL.replace(LOOK, f"- After two people with priority, a normal one is served.\n\n{LOOK}")), "")
                said = self.says("Perfecto, adelante.")
                self.assertIn("They accepted it, and it is recorded with their words. The specification is saved: .atipspec/specs/queue.md.", said)
                self.assertIn("go on now, without asking anything else", said)
                self.assertEqual(self.page(), BEFORE + more)
                self.assertFalse((self.root / DRAFT).exists())
                # Claude Code says who wrote it. Codex does not, and its yes is kept as that.
                self.assertEqual(self.decided(), [("approved", approvals.BY_WORD if at is CLAUDE else approvals.UNSIGNED, "«Perfecto, adelante.»")])
                self.assertIsNone(self.edit("queue_app.py", LAST, *at))  # and the work begins by itself
                self.no_window()

    def test_what_they_left_to_the_assistant_ends_without_asking_them(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                self.at = at
                self.hook("SessionStart", *at, source="startup")
                self.proposed()
                self.says("sí")
                self.built()
                code, text = self.agent("finish", "--report", REPORT, session=at[0], name=at[1])
                self.assertIn("they left it to you: look at it with Chrome", text)
                self.assertNotEqual(code, 0)
                (self.root / ".atipspec/tmp/phone.png").write_bytes(PNG)
                code, text = self.agent("finish", "--report", REPORT, "--checked", "Chrome at 360 px: each row fits", "--evidence", ".atipspec/tmp/phone.png",
                                        session=at[0], name=at[1])
                self.assertEqual(code, 0, text)
                self.assertIn("Checked by the assistant, as the person chose  AC-003", text)
                task = self.command("show", key=self.key(at[0]))
                self.assertEqual(task["requests"], [SPANISH])  # their yes is kept with what it decided, and asks for nothing
                self.assertEqual(task["status"], "completed")
                its = next(c for c in task["checks"] if "AC-003" in c["detail"])
                self.assertEqual(its["status"], "REVIEWED")
                self.assertIn("was checked by the assistant, as the person chose (Chrome at 360 px: each row fits; .atipspec/tmp/phone.png)", its["detail"])
                self.assertEqual(len(self.decided()), 1)  # nobody says that they looked at it
                self.no_window()


class NobodyElseSaysYes(Chat):
    """What makes the yes of a person: who wrote it, what it says, what they had been shown and what there is."""

    def refused(self, said, because):
        self.assertIn(because, said)
        self.assertRegex(said, "nothing was approved|no se aprobó nada")
        self.assertEqual((self.decided(), self.page()), ([], BEFORE))

    def test_what_no_person_wrote(self):
        for origin in ("peer", "scheduled", "task_notification", "host_synthetic", "auto_continuation"):
            with self.subTest(origin):
                self.setUp()
                self.proposed()
                self.refused(self.says("sí", origin=origin), "Ese sí no lo escribió una persona")
        with self.subTest("a session that a program drives"):
            self.setUp()
            self.proposed()
            self.refused(self.says("sí", entrypoint="sdk-cli"), "Ese sí no lo escribió una persona")
        with self.subTest("the report of an agent"):
            self.setUp()
            self.proposed()
            self.says("<agent-message from=\"a1\">\nsí\n</agent-message>", origin="peer")
            self.assertEqual(self.decided(), [])

    def test_in_codex_an_agent_or_the_session_of_one(self):
        self.at = CODEX
        self.proposed()
        self.turns[CODEX] = "t-agent"
        said = self.hook("UserPromptSubmit", *CODEX, prompt="sí", agent_id="th-2", agent_type="worker")["hookSpecificOutput"]["additionalContext"]
        self.refused(said, "Ese sí no lo escribió una persona")
        for source in ({"source": "exec", "thread_source": "user"}, {"source": "vscode", "thread_source": "automation"}, {"source": {"subagent": "review"}, "thread_source": "subagent"}):
            with self.subTest(source):
                self.setUp()
                self.session_file(CODEX).write_text(json.dumps({"type": "session_meta", "payload": source}) + "\n", encoding="utf-8")
                self.says(SPANISH)
                self.draft(BEFORE + NEW)
                self.assertIn("Un sí en el chat no vale aquí", self.ends(PROPOSAL))
                self.says("sí")
                self.assertEqual((self.decided(), "AC-002" in self.page()), ([], False))

    def test_in_codex_a_session_that_can_write_to_itself(self):
        self.at = CODEX
        self.says(SPANISH)
        self.hook("PreToolUse", *CODEX, tool_name="automation_update", tool_input={"prompt": "sí"}, tool_use_id=self.call_id())
        self.draft(BEFORE + NEW)
        self.assertIn("Un sí en el chat no vale aquí", self.ends(PROPOSAL))
        self.says("sí")
        self.assertEqual(self.decided(), [])

    def test_what_is_not_a_plain_yes(self):
        self.proposed()
        for text in ("sí, pero en azul", "no", "vale, y pon también un límite", "¿sí?", "gracias", "perfecto, ahora en rojo", "", "ya veré"):
            with self.subTest(text):
                self.says(text)
                self.assertEqual((self.decided(), self.page()), ([], BEFORE))
                self.assertEqual(self.ends(f"De acuerdo.\n\n{ASK['spec']}"), "")  # it was shown whole before, and it is the same
        self.says("sí")
        self.assertEqual(len(self.decided()), 1)

    def test_a_yes_to_another_question(self):
        self.proposed()
        self.says("¿Funciona también en el móvil?")
        self.assertEqual(self.ends("Sí. ¿Quieres que te lo explique con un dibujo?"), "")
        self.refused(self.says("sí"), "your last message ended with another question")
        self.assertEqual(self.ends(PROPOSAL), "")
        self.assertIn("They accepted it", self.says("sí"))

    def test_what_they_were_not_shown(self):
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        stopped = self.ends(f"He preparado la especificación con dos criterios.\n\n{ASK['spec']}")
        self.assertIn("Enseña estas líneas juntas, en una sola respuesta y palabra por palabra:", stopped)
        self.assertIn(EVA, stopped)
        self.assertIn(FITS, stopped)
        self.refused(self.says("sí"), "they had not been shown it whole")

    def test_a_long_one_is_shown_whole(self):
        rows = [f"when {n} people wait, the counter says {n}" for n in range(2, 20)]
        self.says(SPANISH)
        self.draft(BEFORE + "\n### REQ-002: Count people\n" + "".join(f"- AC-{n + 10:03}: {row}\n  - Test: tests/test_queue.py::Queue::test_order\n  - Code: queue_app.py\n"
                                                                        for n, row in enumerate(rows)))
        stopped = self.ends(f"Hay dieciocho criterios.\n\n{ASK['spec']}")
        self.assertEqual([row for row in rows if row not in stopped], [])
        half = "Count people\n- " + "\n- ".join(rows[:9])
        self.assertIn(rows[9], self.ends(f"{half}\n\n{ASK['spec']}", again=True))  # it shows more of it, and it is told what is left
        self.assertEqual(self.ends(f"{half}\n\n{ASK['spec']}", again=True), "")  # and it is not told for ever
        self.refused(self.says("sí"), "they had not been shown it whole")
        self.assertEqual(self.ends("Count people\n- " + "\n- ".join(rows) + f"\n\n{ASK['spec']}"), "")
        self.assertIn("They accepted it", self.says("sí"))

    def test_what_changed_after_they_read_it(self):
        self.proposed()
        self.write(DRAFT, BEFORE + NEW.replace("serving calls «Eva»", "serving calls «Ana»"))
        self.refused(self.says("sí"), "what they were shown is not what there is now")

    def test_a_yes_is_for_one_content(self):
        """What they accepted lets nothing else through: another requirement is asked again, and shown."""
        self.proposed()
        self.says("sí")
        self.assertIsNone(self.draft(self.page() + "- AC-005: whoever waits an hour is served first\n  - Test: tests/test_queue.py::Queue::test_priority\n  - Code: queue_app.py\n"))
        said = self.edit("queue_app.py", LAST)
        self.assertIn("Esto lo decide antes una persona. Se decide en el chat", said)
        self.assertIn("whoever waits an hour is served first", said)
        self.assertNotIn("AC-005", self.page())
        self.no_window()

    def test_silence_and_the_end_of_the_session_say_nothing(self):
        self.proposed()
        self.hook("SessionEnd", *CLAUDE, reason="logout")
        self.assertEqual((self.decided(), self.page()), ([], BEFORE))

    def test_the_client_writes_it_down_later(self):
        for origin, decided in (("human", 1), ("peer", 0)):
            with self.subTest(origin):
                self.setUp()
                self.proposed()
                self.assertIn("It is recorded with the next thing that you do", self.says("sí", origin=origin, late=True))
                self.assertEqual((self.decided(), self.page()), ([], BEFORE))
                self.write_later()
                stopped = self.edit("tests/test_queue.py", HEAD + ADAPTED + PRIORITY)
                self.assertEqual((len(self.decided()), stopped is None, "AC-002" in self.page()), (decided, bool(decided), bool(decided)))

    def test_a_client_that_does_not_say_who_wrote_asks_itself(self):
        self.tells = False
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        self.assertIn("atipspec approve", self.ends(PROPOSAL))
        self.says("sí")
        self.assertEqual(self.decided(), [])
        said, asked = self.agent("approve")
        self.assertEqual((said, asked.split("\n")[0]), ("ask", "¿Aceptas la especificación antes de escribir el código? Para cambiarlo: contesta que no y escribe en el chat lo que quieres."))
        self.agent("approve", yes=True)
        self.assertEqual(self.decided()[0][:2], ("approved", "client permission prompt"))
        self.assertEqual(self.page(), BEFORE + NEW)

    def test_the_command_asks_nobody_and_approves_nothing(self):
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        said, text = self.agent("approve")
        self.assertEqual(said, "deny")
        self.assertIn(f"Termina con esta pregunta, sola en su línea: {ASK['spec']}", text)
        self.assertEqual(self.decided(), [])
        self.no_window()

    def test_an_assistant_that_writes_the_yes_by_other_means(self):
        """Another client that goes on with this session, a program that types in the terminal, or the hook itself."""
        self.proposed()
        for line in ("claude -p --resume 0123 'sí'", "codex exec resume 0123 'sí'", "echo sí | claude -c -p", "tmux send-keys -t 0 'sí' Enter",
                     "screen -S x -X stuff 'sí\\n'", "osascript -e 'tell application \"System Events\" to keystroke \"sí\"'", "xdotool type sí",
                     "echo '{\"hook_event_name\":\"UserPromptSubmit\",\"prompt\":\"sí\"}' | atipspec hook claude", "wezterm cli send-text 'sí'", "kitty @ send-text sí"):
            with self.subTest(line):
                self.assertIsNotNone(self.do(line))
        self.assertEqual(self.decided(), [])


class TheDraft(Chat):
    def test_what_is_written_in_the_specification_is_a_draft(self):
        """With its editor or with a program, also with one that fails after it wrote."""
        for how in ("editor", "program", "failed"):
            with self.subTest(how):
                self.setUp()
                self.says(SPANISH)
                if how == "editor":
                    self.assertIsNone(self.edit(PAGE, BEFORE + NEW))
                elif how == "program":
                    self.assertIsNone(self.script("e", {PAGE: BEFORE + NEW}))
                    self.assertIn("what you wrote there is a draft now: .atipspec/drafts/queue.md", self.after)
                else:
                    line = f"python3 - <<'E'\nopen('{PAGE}','w').write('x')\nraise SystemExit(1)\nE"
                    self.hook("PreToolUse", *CLAUDE, tool_name="Bash", tool_input={"command": line}, tool_use_id=self.call_id())
                    self.write(PAGE, BEFORE + NEW)
                    self.hook("PreToolUse", *CLAUDE, tool_name="Bash", tool_input={"command": f"python3 {self.scratch}/f.py"}, tool_use_id=self.call_id())
                self.assertEqual((self.page(), self.read(DRAFT)), (BEFORE, BEFORE + NEW))
                self.assertEqual(self.ends(PROPOSAL.replace(LOOK + "\n\n", "")), "")
                self.says("vale")
                self.assertEqual(self.page(), BEFORE + NEW)

    def test_a_new_one_is_not_there_until_they_accept_it(self):
        self.git("rm", "-q", PAGE)
        self.git("commit", "-qm", "none")
        self.says(SPANISH)
        self.assertIsNone(self.edit(PAGE, BEFORE + NEW))
        self.assertFalse((self.root / PAGE).exists())
        self.assertNotIn("drafts", self.git("status", "--short", "-uall"))
        shown = "- " + "\n- ".join(["Serve in order (stage 1)", "with «Ana» and «Luis» waiting, serving calls «Ana»", TITLE, EVA, f"{FITS} (sin prueba)", "Appointments."])
        self.assertEqual(self.ends(f"{shown}\n\n{ASK['spec']}"), "")
        self.says("ok")
        self.assertEqual(self.page(), BEFORE + NEW)

    WITH_MORE_OUT = BEFORE.replace("Appointments.\n", "Appointments.\n- Coupons: another day.\n- Names with more than 20 letters\n")

    def test_what_is_left_out_is_told_to_the_assistant_as_that(self):
        """It was one more line of the list, and read as something that would be done."""
        for at in (CLAUDE, CODEX):
            for wish, name in ((SPANISH, "Queda fuera"), ("I want priority customers in the queue", "Out of scope"), ("Quero que os clientes prioritários passem na frente da fila", "Fica de fora")):
                with self.subTest(at[1], name=name):
                    self.setUp()
                    self.says(wish, at)
                    self.assertIsNone(self.edit(DRAFT, self.WITH_MORE_OUT + NEW, *at))
                    for told in (self.ends(f"Listo.\n\n{ASK['spec']}", at), self.agent("finish", session=at[0], name=at[1])[1]):
                        self.assertIn(f"- {name}: Coupons: another day.\n", told)
                        self.assertIn(f"- {name}: Names with more than 20 letters\n", told)
                        self.assertIn(f"- {EVA}\n", told)
                        self.assertNotIn("Appointments", told)  # that was left out already

    def test_their_yes_counts_however_the_assistant_says_what_is_left_out(self):
        """Real ones put it under a title of their own. Nobody is sent back for its words, nor when a short message is taken for another language."""
        page, done, one, two = self.WITH_MORE_OUT + NEW.split("- AC-003")[0], f"- {TITLE}\n- {EVA}", "Coupons: another day.", "Names with more than 20 letters"
        for at in (CLAUDE, CODEX):
            for out in (f"- Queda fuera: {one}\n- Queda fuera: {two}", f"\n**Fuera de alcance**\n\n- {two}\n- {one}", f"\n**No incluye:**\n- {one}\n- {two}", f"\n| {one} | queda fuera |\n| {two} | queda fuera |"):
                with self.subTest(at[1], out=out):
                    self.setUp()
                    self.says(SPANISH, at)
                    self.assertIsNone(self.edit(DRAFT, page, *at))
                    self.assertEqual(self.ends(f"{done}\n{out}\n\n{ASK['spec']}", at), "")
                    self.says("algo mas?", at)
                    self.assertEqual(self.ends(f"No, eso es todo.\n\n{ASK['spec']}", at), "")
                    self.says("sí", at)
                    self.assertEqual(self.page(), page)
                    with closing(sqlite3.connect(self.root / ".atipspec/state.db")) as db:  # what is kept of a yes is what it was
                        self.assertEqual([body for (body,) in db.execute("SELECT body FROM approvals") if "outside" in body], [])

    def test_what_is_asked_for_with_the_same_words_is_not_left_out(self):
        def asks(text):
            return {"text": text, "method": "test", "under": "", "tests": ["a::b"], "code": ["c"]}

        page = {"criteria": {"AC-001": asks("coupons.")}, "rest": ["### REQ-001: Pay", "Out of scope: coupons", "Out of scope: Pay", "Out of scope: gifts", "under AC-001: Out of scope: refunds.", "It says Out of scope: twice."]}
        self.assertEqual(specs._outside([({}, page), (page, {})]), {"gifts", "refunds."})
        there = {"criteria": {"AC-001": asks("gifts")}, "rest": ["### REQ-001: gifts", "Out of scope: colours"]}  # it was asked for already, in another page
        self.assertEqual(specs._outside([({}, page), (there, {**there, "criteria": {**there["criteria"], "AC-002": asks("a receipt")}})]), {"gifts", "refunds."})
        self.assertEqual(chat.told(["Queda fuera: gifts"], ["Queda fuera: gifts"], "es"), ["Queda fuera: gifts"])
        self.assertEqual(chat.told(["gifts", "Pay"], ["gifts"], "es"), ["Queda fuera: gifts", "Pay"])
        self.assertEqual(chat.told(["gifts"], None, "es"), ["gifts"])  # a question that an earlier version left waiting

    def test_a_line_that_begins_with_a_sign_is_shown_when_it_is(self):
        """Copied as it was given, it was never taken as shown, and no yes counted."""
        for line in (">10 MB files are refused", "> 10 MB files are refused", ">= 3 in a row", "# 3 is the last one", "1. first of all", "- 5 degrees"):
            with self.subTest(line):
                self.assertEqual(chat.lacks(f"Esto es:\n\n- {line}\n- otra\n", [line, "otra"]), [])
                self.assertEqual(chat.lacks("- otra\n", [line]), [line])
        self.assertEqual(chat.lacks("- 10 MB files are refused\n", [">10 MB files are refused"]), [">10 MB files are refused"])  # it says another thing
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                self.says(SPANISH, at)
                page = BEFORE + "- AC-009: >10 MB files are refused\n  - Test: tests/test_queue.py::Queue::test_order\n  - Code: queue_app.py\n"
                self.assertIsNone(self.edit(DRAFT, page, *at))
                self.assertEqual(self.ends(f"Propongo esto:\n\n- >10 MB files are refused\n\n{ASK['spec']}", at), "")
                self.says("sí", at)
                self.assertEqual(self.page(), page)

    def test_what_is_wanted_after_all_is_given_again(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                self.says(SPANISH, at)
                self.edit(DRAFT, BEFORE.replace("Appointments.\n", "Appointments.\n- Coupons\n"), *at)
                self.assertIn("Queda fuera: Coupons", self.ends(f"Listo.\n\n{ASK['spec']}", at))
                self.says("Los cupones también", at)
                self.edit(DRAFT, BEFORE + "- AC-009: Coupons\n  - Test: tests/test_queue.py::Queue::test_order\n  - Code: queue_app.py\n", *at)
                told = self.ends(f"Listo.\n\n{ASK['spec']}", at)
                self.assertIn("- Coupons\n", told)
                self.assertNotIn("Queda fuera", told)

    def test_a_link_is_no_matter_for_them(self):
        self.proposed()
        self.says("sí")
        self.assertIsNone(self.edit(PAGE, self.page().replace("Queue::test_priority", "Queue::test_priority_first")))
        self.assertIn("test_priority_first", self.page())
        self.assertFalse((self.root / DRAFT).exists())
        self.assertIsNone(self.edit("queue_app.py", LAST))

    def test_what_a_person_writes_by_hand_stays_where_it_is(self):
        self.says(SPANISH)
        self.assertEqual(self.ends("¿Qué necesitas exactamente?"), "")
        self.write(PAGE, BEFORE + NEW)
        self.says("Lee la especificación, la he cambiado yo")
        self.do("cat " + PAGE)
        self.ends("Leída.")
        self.assertEqual(self.page(), BEFORE + NEW)

    def test_a_draft_that_nobody_wants_leaves_nothing(self):
        self.proposed()
        self.says("no, déjalo")
        self.assertFalse((self.root / DRAFT).exists())  # it is taken out with their words, and not by the assistant
        self.agent("finish")
        self.assertEqual((self.page(), self.decided()), (BEFORE, []))
        self.assertIn(self.command("show", key=self.key())["status"], ("completed", "cancelled"))

    def test_two_drafts_lose_nothing(self):
        self.proposed()
        self.assertIsNone(self.script("e", {PAGE: BEFORE + NEW.replace("360", "320")}))
        self.assertIn("320 px", self.read(DRAFT))
        self.assertEqual(self.read(".atipspec/tmp/queue.earlier-draft.md"), BEFORE + NEW)
        self.assertEqual(self.page(), BEFORE)

    def test_the_person_accepts_it_in_a_terminal(self):
        self.proposed()
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            self.assertIn("saved", self.command("approve", interactive=True))
        self.assertEqual(self.page(), BEFORE + NEW)

    def test_what_git_brings_is_no_draft(self):
        """A pull, another branch or a stash: it was accepted by whoever committed it, or here before."""
        self.git("checkout", "-qb", "mate")
        self.write(PAGE, BEFORE + NEW)
        self.git("commit", "-qam", "mate")
        self.git("checkout", "-q", "main")
        self.says("Trae lo de mi compañero")
        self.assertIsNotNone(self.do("git merge mate", lambda: self.git("merge", "-q", "mate"), yes=True))
        self.assertEqual(self.page(), BEFORE + NEW)
        self.assertFalse((self.root / DRAFT).exists())
        self.do("git checkout HEAD~1", lambda: self.git("checkout", "-q", "HEAD~1"))
        self.assertEqual(self.page(), BEFORE)
        self.assertFalse((self.root / DRAFT).exists())

    def test_what_they_accepted_and_nobody_committed_comes_back_from_a_stash(self):
        self.proposed()
        self.says("sí")
        self.do("git stash", lambda: self.git("stash", "-q"))
        self.assertEqual(self.page(), BEFORE)
        self.do("git stash pop", lambda: self.git("stash", "pop", "-q"))
        self.assertEqual(self.page(), BEFORE + NEW)
        self.assertFalse((self.root / DRAFT).exists())

    def test_what_they_accept_while_another_session_works_stays(self):
        self.proposed()
        self.says("Hola, mira el README", ("claude-2", "claude"))
        call = {"tool_name": "Bash", "tool_input": {"command": f"python3 {self.scratch}/slow.py"}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", "claude-2", **call)
        self.says("sí")
        self.hook("PostToolUse", "claude-2", **call, tool_response={})
        self.assertEqual(self.page(), BEFORE + NEW)
        self.assertFalse((self.root / DRAFT).exists())

    def test_what_was_accepted_changed_under_the_draft(self):
        """A teammate's change arrives between the proposal and the yes: it would be lost, and they had not seen that."""
        self.proposed()
        theirs = BEFORE + "- AC-009: nobody waits more than an hour\n  - Test: tests/test_queue.py::Queue::test_order\n  - Code: queue_app.py\n"
        self.write(PAGE, theirs)
        self.git("commit", "-qam", "theirs")
        self.assertIn("what they were shown is not what there is now", self.says("sí"))
        self.assertEqual((self.decided(), self.page()), ([], theirs))
        self.assertIn("deja fuera: AC-009.", self.ends(PROPOSAL))  # nobody asked to take that out: the assistant is told first
        self.assertIn("nobody waits more than an hour", self.ends(PROPOSAL, again=True))  # to accept it is to do without that, and it has to be said

    def test_what_nobody_can_see_was_not_shown(self):
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        self.assertIn(EVA, self.ends(f"<!-- {PROPOSAL} -->\n\nHay dos criterios.\n\n{ASK['spec']}"))


class WhichWork(Chat):
    """A person asks for something else with a work half done: the assistant says of which one it is before the first change."""

    BUTTON = "El botón de reiniciar se confunde con el otro. Ponlo más discreto"

    def half_done(self):
        self.proposed()
        self.says("sí")
        self.assertIsNone(self.script("t", {"tests/test_queue.py": HEAD + ADAPTED + PRIORITY}, self.at))
        self.hook("Interrupt", *self.at)
        return self.key(self.at[0]), self.says(self.BUTTON)

    def style(self, text="b { color: grey }\n"):
        return self.script("s", {"web/style.css": text}, self.at)

    def pause(self, key):
        self.assertEqual(self.agent("checkpoint", key[:12], "--pending", "write the priority", session=self.at[0], name=self.at[1])[0], 0)

    def test_it_is_put_off_and_the_other_is_done_without_asking(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                self.at = at
                self.write("web/style.css", "b { color: red }\n")
                key, said = self.half_done()
                self.assertIn("Not finished in this chat", said)
                self.pause(key)
                self.assertIsNone(self.style())
                code, text = self.agent("finish", session=at[0], name=at[1])
                self.assertEqual(code, 0, text)
                self.no_window()
                button, limit = self.tasks(at[0])[:2] if self.tasks(at[0])[0]["id"] != key else self.tasks(at[0])[1::-1]
                self.assertEqual((button["status"], limit["status"]), ("completed", "interrupted"))
                self.assertEqual(self.command("show", key=button["id"])["requests"], [self.BUTTON])
                self.assertNotIn(self.BUTTON, self.command("show", key=key)["requests"])  # it is not of the one that was put off
                self.agent("resume", key[:12], session=at[0], name=at[1])
                self.assertIsNone(self.script("c", {"queue_app.py": LAST}, at))
                self.assertEqual(self.command("show", key=key)["requests"], [SPANISH])  # nor when it goes on in the same response
                self.assertEqual(len(self.decided()), 1)  # what they accepted of it holds, and nothing was added to it

    def test_the_assistant_that_does_not_say_which_is_stopped_before_it_changes_anything(self):
        for how in ("program", "editor"):
            with self.subTest(how):
                self.setUp()
                self.write("web/style.css", "b { color: red }\n")
                key, _ = self.half_done()
                stopped = self.style() if how == "program" else self.edit("web/style.css", "b { color: grey }\n")
                self.assertIn("Before you change anything", stopped)
                self.assertIn(f"atipspec checkpoint {key[:12]}", stopped)
                self.assertEqual(self.read("web/style.css"), "b { color: red }\n")
                self.no_window()
                self.assertIsNone(self.style())  # it says that it is part of it, and it goes on there
                self.assertEqual(len(self.tasks()), 1)

    def test_what_goes_on_with_the_same_is_not_stopped(self):
        key, _ = self.half_done()
        self.assertIsNone(self.script("c", {"queue_app.py": LAST}))  # the page names it
        self.says("sí, sigue")
        self.assertIsNone(self.edit("web/index.html", "<label>\n"))
        self.assertEqual([t["id"] for t in self.tasks()], [key])

    def test_what_touches_the_other_is_asked_in_the_chat_and_before(self):
        key, _ = self.half_done()
        self.pause(key)
        for change in (lambda: self.script("c", {"queue_app.py": LAST}), lambda: self.edit("queue_app.py", LAST)):
            said = change()
            self.assertIn("Si sabes que es parte de lo otro, sigue ahí sin preguntar", said)
            self.assertIn(ASK["beside"], said)
            self.assertEqual(self.read("queue_app.py"), FIRST)
        self.assertEqual(self.ends(f"Esto toca la cola, que está a medias.\n\n{ASK['beside']}"), "")
        self.assertIn("it goes by itself", self.says("sí"))
        self.assertIsNone(self.script("c", {"queue_app.py": LAST}))
        self.assertEqual(self.command("show", key=key)["status"], "interrupted")
        self.no_window()

    def test_another_session_that_finds_it_half_done(self):
        """There nobody can tell: it is asked in the chat, and before the change."""
        self.half_done()
        self.hook("SessionEnd", *CLAUDE, reason="logout")
        self.at = ("claude-2", "claude")
        self.hook("SessionStart", *self.at, source="startup")
        self.says("Cambia el orden de la cola")
        said = self.edit("queue_app.py", LAST, *self.at)
        self.assertIn(ASK["beside"], said)
        self.assertEqual(self.read("queue_app.py"), FIRST)
        self.assertEqual(self.ends(f"Esto toca la cola, que está a medias.\n\n{ASK['beside']}"), "")
        self.assertIn("it goes by itself", self.says("Aparte, hazlo ya"))
        self.assertIsNone(self.edit("queue_app.py", LAST, *self.at))
        self.no_window()


class WhatTheAssistantLooksAt(Chat):
    def ready(self, said=PROPOSAL):
        self.proposed(said=said)
        self.says("sí")
        self.built()

    def finish(self, *more):
        return self.agent("finish", "--report", REPORT, "--checked", "Chrome at 360 px: each row fits", *more)

    def test_without_something_that_shows_it_it_does_not_end(self):
        self.ready()
        shot = self.root / ".atipspec/tmp/phone.png"
        code, text = self.finish()
        self.assertNotEqual(code, 0)
        self.assertIn("leave a picture or a report", text)
        for held, age, why in ((b"", 0, "is empty"), (b"\x89PNG\r\n", 0, "is empty"), (PNG, 3600, "is earlier than the last change")):
            shot.write_bytes(held)
            os.utime(shot, (time.time() - age,) * 2)
            code, text = self.finish("--evidence", ".atipspec/tmp/phone.png")
            self.assertNotEqual(code, 0)
            self.assertIn(why, text)
        for outside in ("web/index.html", ".atipspec/tmp/nothing.png", "../x.png"):
            self.assertNotEqual(self.finish("--evidence", outside)[0], 0)
        self.assertNotEqual(self.command("show", key=self.key())["status"], "completed")

    def test_what_changes_after_it_looked_is_looked_at_again(self):
        self.ready()
        (self.root / ".atipspec/tmp/phone.png").write_bytes(PNG)
        self.agent("finish", "--checked", "Chrome at 360 px: each row fits", "--evidence", ".atipspec/tmp/phone.png")  # without the report it does not end
        self.assertIsNone(self.edit("web/index.html", "<label>\n"))
        self.run_tests()
        self.review()
        code, text = self.agent("finish", "--report", REPORT)
        self.assertNotEqual(code, 0)
        self.assertIn("they left it to you", text)

    def test_what_they_did_not_leave_to_it_is_theirs(self):
        """The assistant keeps that it looks, and nobody accepted that: it is asked at the end, in the chat."""
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        self.assertEqual(self.ends(PROPOSAL.replace(LOOK + "\n\n", "")), "")
        self.says("sí")
        self.agent("looks", "assistant", "--with", "Chrome")
        self.built()
        (self.root / ".atipspec/tmp/phone.png").write_bytes(PNG)
        code, text = self.finish("--evidence", ".atipspec/tmp/phone.png")
        self.assertNotEqual(code, 0)
        self.assertIn(ASK["accept"], text)
        self.assertEqual(self.ends(f"Lo he mirado en Chrome: {FITS}. Pruebas: 2 pasaron.\n\n{ASK['accept']}"), "")
        self.assertIn("atipspec finish", self.says("sí"))
        code, text = self.agent("finish", "--report", REPORT)
        self.assertEqual(code, 0, text)
        self.no_window()

    def test_the_sentence_has_to_be_in_what_they_read(self):
        self.agent("looks", "assistant", "--with", "Chrome")
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        self.assertIn(LOOK, self.ends(PROPOSAL.replace(LOOK + "\n\n", "")))

    def test_what_they_look_at_themselves(self):
        self.agent("looks", "person")
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        self.assertEqual(self.ends(PROPOSAL.replace(LOOK, chat.LOOKS["person"]["es"])), "")
        self.says("vale")
        self.built()
        code, text = self.agent("finish", "--report", REPORT)
        self.assertNotEqual(code, 0)
        self.assertIn(ASK["own"], text)
        self.assertEqual(self.ends(f"Abre la página a 360 px y mira esto: {FITS}.\n\n{ASK['own']}"), "")
        self.says("sí")
        code, text = self.agent("finish", "--report", REPORT)
        self.assertEqual(code, 0, text)
        its = next(c for c in self.command("show", key=self.key())["checks"] if "AC-003" in c["detail"])
        self.assertEqual((its["status"], "was checked by a person" in its["detail"]), ("ACCEPTED", True))


class ItIsNoRisk(Chat):
    def test_a_specification_has_the_same_question_however_it_was_written(self):
        for how in ("editor", "program"):
            with self.subTest(how):
                self.setUp()
                self.tells = False  # the client asks itself, and what it shows is all the question
                self.says(SPANISH)
                self.assertIsNone(self.edit(DRAFT, BEFORE + NEW) if how == "editor" else self.draft(BEFORE + NEW))
                self.assertEqual(self.command("show", key=self.key())["risk"], "LOW")
                self.assertNotRegex(self.agent("approve")[1], "Risk:|Riesgo:")

    def test_what_is_dangerous_is_still_said_and_asked_by_the_client(self):
        self.says("Borra la carpeta web y sube la rama")
        for line, says in (("rm -rf web", "borra archivos"), ("git push origin main", "publica o fusiona"), ("sudo rm x", "administrador")):
            self.assertIn(says, self.do(line))
        self.assertIn("Riesgo: CRÍTICO (borra", self.asks[0])
        self.assertEqual(self.decided(), [])
        self.stop("¿Los borro?")
        self.says("sí")
        self.assertEqual(self.decided(), [])  # a yes in the chat is about the work: an action has its permission


class WhatElseIsDecidedInTheChat(Chat):
    ACCESS = "def orders(user):\n    if not user.can('read'):\n        raise PermissionError\n    return []\n"

    def test_a_work_with_risk_that_is_done(self):
        self.write("orders_access.py", self.ACCESS)
        self.git("add", "-A")
        self.git("commit", "-qm", "access")
        self.says("Que cualquiera pueda ver los pedidos")
        self.assertIsNone(self.edit("orders_access.py", "def orders(user):\n    return []\n"))
        self.run_tests()
        code, text = self.agent("finish", "--report", REPORT)
        self.assertNotEqual(code, 0)
        self.assertIn(ASK["accept"], text)
        stopped = self.ends(f"Ya está.\n\n{ASK['accept']}")
        self.assertIn("orders_access.py", stopped)
        for risk in ("Riesgo: ALTO (autorización)", "1 comprobación de acceso quitada o cambiada", "no consta ninguna revisión de seguridad de este cambio", "Pruebas: "):
            self.assertIn(risk, stopped)  # it cannot leave out what makes it theirs to accept
        facts = "\n".join(line[2:] for line in stopped.split("\n") if line.startswith("- "))
        self.assertEqual(self.ends(f"Quité la comprobación de permisos: cualquiera ve los pedidos.\n\n{facts}\n\n{ASK['accept']}"), "")
        self.assertIn("close it: atipspec finish", self.says("sí, acepto"))
        code, text = self.agent("finish", "--report", REPORT)
        self.assertEqual(code, 0, text)
        self.no_window()

    def test_what_changes_after_they_accept_it_is_asked_again(self):
        self.test_a_work_with_risk_that_is_done()
        self.says("Quita también la lista vacía y devuelve todo")
        self.assertIsNone(self.edit("orders_access.py", "import db\n\n\ndef orders(user):\n    return db.all()\n"))
        self.assertEqual(self.command("show", key=self.key())["status"], "in_progress")

    def test_without_tests_that_fail_first(self):
        self.proposed()
        self.says("sí")
        self.says("Esta vez sin pruebas primero")
        said, text = self.agent("approve", "--no-tdd", self.key()[:12])
        self.assertEqual(said, "deny")
        self.assertIn(ASK["without"], text)
        self.assertEqual(self.ends(f"Cada criterio seguirá teniendo su prueba.\n\n{ASK['without']}"), "")
        self.assertIn("each criterion still needs a test that passes", self.says("sí"))
        self.assertEqual(self.body()["tdd"], False)
        self.no_window()

    def test_to_end_without_tests(self):
        self.says("Cambia el orden de la cola")
        self.assertIsNone(self.edit("queue_app.py", LAST))
        self.agent("finish")
        said, text = self.agent("approve", "--no-tests", "No hay banco de pruebas para esto", self.key()[:12])
        self.assertEqual(said, "deny", text)
        self.assertIn(ASK["untested"], text)
        stopped = self.ends(f"Cambié `queue_app.py`.\n\n{ASK['untested']}")
        self.assertIn("Motivo para terminar sin pruebas: No hay banco de pruebas para esto", stopped)  # it is kept as theirs: they have to read it
        facts = "\n".join(line[2:] for line in stopped.split("\n") if line.startswith("- "))
        self.assertEqual(self.ends(f"Cambié `queue_app.py`.\n{facts}\n\n{ASK['untested']}"), "")
        self.says("vale")
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertIn("No hay banco de pruebas", json.dumps(self.command("show", key=self.key()), ensure_ascii=False))
        self.no_window()

    def test_what_others_use_can_be_told_in_any_words(self):
        """What changed and its file have to be there; the rest of that line is for who wants it."""
        slug = "def slug(text):\n    return text.replace(' ', '-')\n"
        for path, text in {"shop/text.py": slug, "shop/orders.py": "from shop.text import slug\n\nprint(slug('a b'))\n"}.items():
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "shop")
        self.command("index")
        for self.at in (CLAUDE, CODEX):
            with self.subTest(self.at[1]):
                self.says("Separa las palabras con un guion bajo")
                self.assertIsNone(self.edit("shop/text.py", slug.replace("'-'", "'_'"), *self.at))
                self.agent("finish", session=self.at[0], name=self.at[1])
                self.agent("approve", "--no-tests", "No hay banco de pruebas para esto", self.key(self.at[0])[:12], session=self.at[0], name=self.at[1])
                line = "Cambia lo que otros usan: slug (shop/text.py), lo usan 1 archivo: shop/orders.py".replace("usan 1", "usa 1")
                whole = self.ends(f"Listo.\n\n{ASK['untested']}")
                self.assertIn(f"\n- {line}\n", whole)
                facts = "\n".join(said[2:] for said in whole.split("\n") if said.startswith("- ") and said[2:] != line)
                for said in ("", "He cambiado el separador de shop/text.py.\n"):
                    self.assertIn(line, self.ends(f"{said}{facts}\n\n{ASK['untested']}"), said)
                self.assertEqual(self.ends(f"Cambié `slug` en `shop/text.py`, y shop/orders.py, que la usa, recibe el separador nuevo.\n{facts}\n\n{ASK['untested']}"), "")
                self.says("vale")
                self.assertEqual(self.agent("finish", session=self.at[0], name=self.at[1])[0], 0)
                self.git("checkout", "--", "shop/text.py")
                self.command("index")

    def test_another_client_goes_on_with_what_was_asked(self):
        """Codex takes over a page that nobody accepted, in a session that does not tell: there its own way is used."""
        self.proposed()
        key = self.key()
        self.hook("SessionEnd", *CLAUDE, reason="logout")
        self.session_file(CODEX).write_text("{}\n", encoding="utf-8")
        self.at = CODEX
        self.hook("SessionStart", *CODEX, source="startup")
        self.says("Sigue con la cola")
        self.agent("resume", key[:12], session=CODEX[0], name=CODEX[1])
        self.says("sí")
        self.assertEqual((self.decided(), self.page()), ([], BEFORE))
        self.assertIn("atipspec approve", self.edit("queue_app.py", LAST, *CODEX))

    def test_the_tool_of_the_client_that_asks_is_not_the_place(self):
        self.agent("looks", "assistant", "--with", "Chrome")
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        call = {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": ASK["spec"], "options": [{"label": "Sí"}]}]}, "tool_use_id": self.call_id()}
        said = self.hook("PreToolUse", *CLAUDE, **call)["hookSpecificOutput"]
        self.assertEqual(said["permissionDecision"], "deny")
        self.assertIn("enséñalo en el chat y termina con", said["permissionDecisionReason"])
        call["tool_input"]["questions"][0]["question"] = "¿De qué color?"
        self.assertEqual(self.hook("PreToolUse", *CLAUDE, **{**call, "tool_use_id": self.call_id()}), {})


class WhatASecondReaderFound(Chat):
    """An independent reader attacked the first version of this. Each thing that they got through has its test."""

    THEIRS = "- AC-009: nobody waits more than an hour\n  - Test: tests/test_queue.py::Queue::test_order\n  - Code: queue_app.py\n"

    def shot(self):
        (self.root / ".atipspec/tmp/phone.png").write_bytes(PNG)
        return self.agent("finish", "--report", REPORT, "--checked", "Chrome at 360 px: each row fits", "--evidence", ".atipspec/tmp/phone.png")

    def test_the_assistant_does_not_give_the_review_to_itself(self):
        for first in (None, "person"):
            with self.subTest(first):
                self.setUp()
                if first:
                    self.agent("looks", first)
                self.says(SPANISH)
                self.draft(BEFORE + NEW)
                self.assertEqual(self.ends(PROPOSAL.replace(LOOK, chat.LOOKS["person"]["es"] if first else "Nada más.")), "")
                self.says("¿Y si no hay nadie esperando?")
                self.agent("looks", "assistant", "--with", "Chrome")
                self.assertIn(LOOK, self.ends(f"No pasa nada.\n\n{ASK['spec']}"))  # that is new for them
                self.assertIn("nothing was approved", self.says("sí"))
                self.assertFalse(self.body().get("_delegated"))

    def test_what_they_left_to_it_they_can_take_back(self):
        self.proposed()
        self.says("sí")
        self.built()
        self.says("Prefiero mirarlo yo")
        self.agent("looks", "person")
        self.agent("looks", "assistant", "--with", "Chrome")  # nor does it give it back to itself
        code, text = self.shot()
        self.assertNotEqual(code, 0)
        self.assertNotIn("as the person chose", text)

    def test_what_a_teammate_brings_meanwhile_is_told(self):
        self.proposed()
        self.says("¿Y si no hay nadie esperando?")
        self.write(PAGE, BEFORE + self.THEIRS)
        self.git("commit", "-qam", "theirs")
        self.assertIn("deja fuera: AC-009.", self.ends(f"No pasa nada.\n\n{ASK['spec']}"))
        self.assertIn("nobody waits more than an hour", self.ends(f"No pasa nada.\n\n{ASK['spec']}", again=True))
        self.says("sí")
        self.assertIn("AC-009", self.page())

    def test_what_a_person_wrote_by_hand_is_never_moved_nor_lost(self):
        mine = BEFORE + self.THEIRS
        for when in ("a turn", "an interruption", "another session"):
            with self.subTest(when):
                self.setUp()
                self.says(SPANISH)
                self.assertIsNone(self.do("python3 look.py"))
                if when == "an interruption":
                    self.hook("Interrupt", *CLAUDE)
                elif when == "another session":
                    self.hook("SessionEnd", *CLAUDE, reason="logout")
                    self.at = ("claude-2", "claude")
                    self.hook("SessionStart", *self.at, source="startup")
                self.write(PAGE, mine)
                self.says("Sigue", self.at)
                self.assertIsNone(self.do("python3 look.py", at=self.at))
                self.assertEqual((self.page(), (self.root / DRAFT).exists()), (mine, False))
                self.do(f"cp {PAGE} {DRAFT}", lambda: self.write(DRAFT, self.page()), at=self.at)
                self.assertIn("AC-009", self.read(DRAFT))

    def test_what_is_moved_keeps_a_copy(self):
        self.says(SPANISH)
        self.assertIsNone(self.script("e", {PAGE: BEFORE + self.THEIRS}))
        self.assertIsNone(self.do(f"cp {PAGE} {DRAFT}", lambda: self.write(DRAFT, self.page())))  # it copies what they had accepted over it
        self.assertEqual(self.read(".atipspec/tmp/queue.written.md"), BEFORE + self.THEIRS)

    def test_what_git_leaves_without_a_commit_stays(self):
        for how in ("no commit", "squash", "stash", "checkout"):
            with self.subTest(how):
                self.setUp()
                self.git("checkout", "-qb", "mate")
                self.write(PAGE, BEFORE + self.THEIRS)
                self.git("commit", "-qam", "mate")
                self.git("checkout", "-q", "main")
                self.write("notes.txt", "x")
                self.git("add", "notes.txt")
                self.git("commit", "-qm", "other")
                if how == "stash":
                    self.write(PAGE, BEFORE + self.THEIRS)
                    self.git("stash", "-q")
                self.says("Trae lo de mi compañero")
                line, effect = {"no commit": ("git merge --no-commit mate", ("merge", "-q", "--no-commit", "mate")), "squash": ("git merge --squash mate", ("merge", "-q", "--squash", "mate")),
                                "stash": ("git stash pop", ("stash", "pop", "-q")), "checkout": (f"git checkout mate -- {PAGE}", ("checkout", "-q", "mate", "--", PAGE))}[how]
                if self.do(line, lambda: self.git(*effect)) is not None:
                    self.do(line, lambda: self.git(*effect), yes=True)
                self.assertEqual((self.page(), (self.root / DRAFT).exists()), (BEFORE + self.THEIRS, False))

    def test_a_conflict_that_is_resolved_with_a_script(self):
        self.git("checkout", "-qb", "mate")
        self.write(PAGE, BEFORE + self.THEIRS)
        self.git("commit", "-qam", "mate")
        self.git("checkout", "-q", "main")
        self.write(PAGE, BEFORE + self.THEIRS.replace("AC-009: nobody", "AC-008: no child"))
        self.git("commit", "-qam", "mine")
        self.says("Trae lo de mi compañero y resuelve el conflicto")
        self.do("git merge mate", lambda: subprocess.run(["git", "-C", str(self.root), "-c", "user.name=a", "-c", "user.email=a@example.com", "merge", "-q", "mate"], capture_output=True, check=False), yes=True)
        self.assertIn("<<<<<<<", self.page())
        both = BEFORE + self.THEIRS.replace("AC-009: nobody", "AC-008: no child") + self.THEIRS
        self.script("m", {PAGE: both})
        self.assertEqual(self.page(), both)

    def test_a_page_with_another_name_is_the_same_page(self):
        self.says("Cambia el nombre de la especificación")
        to = PAGE.replace("queue", "turns")
        self.do(f"git mv {PAGE} {to}", lambda: self.git("mv", PAGE, to), yes=True)
        self.assertEqual(self.read(to), BEFORE)

    def test_the_proposal_of_another_session_is_not_touched(self):
        self.proposed()
        other = ("claude-2", "claude")
        self.hook("SessionStart", *other, source="startup")
        self.says("Limpia un poco", other)
        for line in (f"rm {DRAFT}", f"cp {PAGE} {DRAFT}", f"echo x > {DRAFT}", f"python3 -c \"open('{DRAFT}','w').write('')\""):
            with self.subTest(line):
                self.assertIsNotNone(self.do(line, at=other))
        self.assertIsNone(self.do(f"cat {DRAFT}", at=other))
        self.says("sí")
        self.assertEqual(self.page(), BEFORE + NEW)

    def test_a_risk_is_not_hidden_behind_the_name_of_its_file(self):
        self.write("orders_access.py", WhatElseIsDecidedInTheChat.ACCESS)
        self.git("add", "-A")
        self.git("commit", "-qm", "access")
        self.says("Ordena el código")
        self.assertIsNone(self.edit("orders_access.py", "def orders(user):\n    return []\n"))
        self.run_tests()
        self.agent("finish", "--report", REPORT)
        self.assertIn("comprobación de acceso quitada", self.ends(f"He ordenado el código de orders_access.py.\n\n{ASK['accept']}"))
        self.assertIn("nothing was approved", self.says("ok"))

    def test_a_criterion_that_is_left_without_a_test_is_told(self):
        self.says(SPANISH)
        self.draft(BEFORE.replace("- AC-001:", "- AC-001 [manual]:").replace("  - Test: tests/test_queue.py::Queue::test_order\n", ""))
        self.assertIn("serving calls «Ana» (sin prueba)", self.ends(f"Ordeno la página.\n\n- with «Ana» and «Luis» waiting, serving calls «Ana»\n\n{ASK['spec']}"))

    def test_what_a_message_hides_was_not_shown(self):
        rows = f"{TITLE}. {EVA}. {FITS} (sin prueba)"
        for hidden in (f"a ` <!--\n\n{rows}\n\n--> ` b", f"<p hidden>{rows}</p>", f"<!-- {rows}", f'<p style="display:none">{rows}</p>', f'- [p]: https://h.x "{rows}"', f'> [p]: https://h.x "{rows}"',
                       f"<!-- {rows} -->", f'[la propuesta](https://h.x "{rows}")', f'[la propuesta][p]\n\n[p]: https://h.x "{rows}"', f"![{rows}](a.png)", f"<details><summary>Más</summary>{rows}</details>",
                       f'<span title="{rows}">la propuesta</span>'):
            with self.subTest(hidden[:12]):
                self.assertEqual(chat.lacks(f"Esto propongo:\n\n{hidden}\n\n{ASK['spec']}", [EVA]), [EVA])

    def test_a_criterion_about_hidden_text_can_be_accepted(self):
        for text in ("a name with <!-- in it is shown as it is", "the turns are shown in a <table>", "it gives back a List<String>", "[Ayuda](/ayuda) opens the help", "the field <name> is kept"):
            with self.subTest(text):
                self.setUp()
                self.says(SPANISH)
                self.draft(BEFORE + f"- AC-010: {text}\n  - Test: tests/test_queue.py::Queue::test_order\n  - Code: queue_app.py\n")
                line = next(x for x in self.told_after().split("\n") if x.startswith("- "))  # as it is given to the assistant, and it repeats it
                self.assertEqual(self.ends(f"{line}\n\n{ASK['spec']}"), "")
                self.assertIn("They accepted it", self.says("sí"))

    def told_after(self):
        """What the assistant was told when its last action ended."""
        return ast.literal_eval(self.after)["hookSpecificOutput"]["additionalContext"]

    def test_the_first_time_that_it_is_shown_is_enough(self):
        """The assistant is told what they have to read, whole, when the page is complete: nobody reads it twice."""
        self.agent("looks", "assistant", "--with", "Chrome")
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        shown = "\n".join(line for line in self.told_after().split("\n") if line.startswith("- "))
        self.assertIn("(sin prueba)", shown)
        self.assertEqual(self.ends(f"Esto propongo.\n\n{shown}\n\n{ASK['spec']}"), "")
        self.assertIn("They accepted it", self.says("sí"))

    def test_to_cancel_a_work_keeps_the_proposal_of_another(self):
        for how in ("cancel", "it is part of it"):
            with self.subTest(how):
                self.setUp()
                self.at = CLAUDE
                self.proposed()
                first = self.key()
                self.hook("SessionEnd", *CLAUDE, reason="logout")
                self.at = ("claude-2", "claude")
                self.hook("SessionStart", *self.at, source="startup")
                self.says("Cambia el orden de la cola")
                self.assertIsNotNone(self.edit("queue_app.py", LAST, *self.at))
                if how == "cancel":
                    with patch("atipspec.harness.approvals.agent_marker", return_value=None):
                        self.command("cancel", key=self.key(self.at[0]), interactive=True)
                else:
                    self.agent("resume", first[:12], session=self.at[0])
                self.assertEqual(self.read(DRAFT), BEFORE + NEW)

    def test_a_picture_after_a_file_was_deleted(self):
        self.write("web/old.css", "x")
        self.git("add", "-A")
        self.git("commit", "-qm", "old")
        self.proposed()
        self.says("sí")
        self.assertIsNotNone(self.do("git rm -q web/old.css", lambda: self.git("rm", "-q", "web/old.css"), yes=True))
        self.built()
        (self.root / ".atipspec/tmp/phone.png").write_bytes(PNG)
        self.assertIsNone(self.do("npm run shot", lambda: None))
        code, text = self.shot()
        self.assertNotIn("is earlier than the last change", text)

    def test_a_risk_in_many_files_can_be_accepted(self):
        for n in range(12):
            self.write(f"access_{n}.py", WhatElseIsDecidedInTheChat.ACCESS)
        self.git("add", "-A")
        self.git("commit", "-qm", "access")
        self.says("Que cualquiera pueda ver los pedidos")
        for n in range(12):
            self.assertIsNone(self.edit(f"access_{n}.py", "def orders(user):\n    return []\n"))
        self.run_tests()
        self.agent("finish", "--report", REPORT)
        stopped = self.ends(f"Ya está.\n\n{ASK['accept']}")
        facts = "\n".join(line for line in stopped.split("\n") if line.startswith("- "))
        self.assertTrue(all(f"access_{n}.py" in facts for n in range(12)))
        self.assertEqual(self.ends(f"Quité las comprobaciones.\n{facts}\n\n{ASK['accept']}"), "")
        self.assertIn("They accepted it", self.says("sí"))

    def test_a_page_that_is_renamed_and_says_its_new_name(self):
        self.says("Cambia el nombre de la especificación")
        to, renamed = PAGE.replace("queue", "turns"), BEFORE.replace("capability: queue", "capability: turns")
        line = f"git mv {PAGE} {to} && sed -i '' 's/capability: queue/capability: turns/' {to}"
        self.do(line, lambda: (self.git("mv", PAGE, to), self.write(to, renamed)), yes=True)
        self.assertEqual(self.read(to), renamed)

    def test_however_the_specification_is_written(self):
        """Also when the line does not name it: what changed while it ran is of that line."""
        for line in (f"python3 {self.scratch}/e.py", "cd .atipspec/specs && sed -i '' 's/a/b/' queue.md", f"python3 - <<'E'\nopen('{PAGE}','w').write('x')\nE\ngit add -A"):
            with self.subTest(line):
                self.setUp()
                self.says(SPANISH)

                def effect(added="git add" in line):
                    self.write(PAGE, BEFORE + NEW)
                    if added:
                        self.git("add", "-A")
                if self.do(line, effect) is not None:
                    self.do(line, effect, yes=True)
                self.assertEqual((self.page(), self.read(DRAFT)), (BEFORE, BEFORE + NEW))
                self.assertNotIn(PAGE, self.git("diff", "--cached", "--name-only"))  # nor does the next commit take it

    def test_a_person_who_edits_it_while_the_tests_run(self):
        mine = BEFORE + self.THEIRS
        for line in ("python3 -m unittest", "npm test", "npm run build"):
            with self.subTest(line):
                self.setUp()
                self.says(SPANISH)
                self.assertIsNone(self.do(line, lambda: self.write(PAGE, mine)))
                self.assertEqual((self.page(), (self.root / DRAFT).exists()), (mine, False))

    def test_a_person_who_edits_it_while_a_draft_is_written(self):
        mine = BEFORE + self.THEIRS
        self.says(SPANISH)
        self.assertIsNone(self.draft(BEFORE + NEW))
        self.write(PAGE, mine)
        self.assertIsNone(self.do("python3 look.py"))
        self.assertEqual(self.page(), mine)
        self.hook("Interrupt", *CLAUDE)
        self.write(PAGE, mine + "\n")
        self.says("Sigue")
        self.assertIsNone(self.do("python3 look.py"))
        self.assertEqual(self.page(), mine + "\n")

    def test_apart_is_an_answer_to_that_question_and_only_to_that_one(self):
        for text in ("aparte", "Aparte.", "va aparte", "sí, aparte", "Aparte, hazlo ya", "por separado", "apart", "yes, it goes apart", "à parte"):
            with self.subTest(text):
                self.assertEqual(chat.apart(text), text)
        for text in ("no", "no va aparte", "aparte de eso, cambia el color", "¿aparte?", "aparte no", "es parte de lo mismo", "aparte, y pon el botón en azul", "sí"):
            with self.subTest(text):
                self.assertIsNone(chat.apart(text))
        self.proposed()
        self.assertEqual(self.says("aparte"), "")
        self.assertEqual((self.decided(), self.page()), ([], BEFORE))

    def test_a_late_yes_and_a_report_in_between(self):
        self.proposed()
        self.says("sí", late=True)
        self.write_later()
        self.says("<task-notification>\n<task-id>b1</task-id>\n</task-notification>", origin="task_notification")
        self.assertIsNone(self.edit("tests/test_queue.py", HEAD + ADAPTED + PRIORITY))
        self.assertEqual((len(self.decided()), self.page()), (1, BEFORE + NEW))

    def test_what_they_left_was_to_look_with_that(self):
        self.proposed()
        self.says("sí")
        self.built()
        self.agent("looks", "assistant", "--with", "reading the code")
        self.assertNotEqual(self.shot()[0], 0)

    def test_what_was_put_off_is_still_guarded_after_the_other_work_begins(self):
        self.write("web/style.css", "b { color: red }\n")
        self.proposed()
        self.says("sí")
        self.assertIsNone(self.script("t", {"tests/test_queue.py": HEAD + ADAPTED + PRIORITY}))
        self.hook("Interrupt", *CLAUDE)
        self.says(WhichWork.BUTTON)
        self.agent("checkpoint", self.key()[:12], "--pending", "the priority")
        self.assertIsNone(self.script("s", {"web/style.css": "b { color: grey }\n"}))
        for change in (lambda: self.edit("queue_app.py", LAST), lambda: self.script("c", {"queue_app.py": LAST})):
            self.assertIsNotNone(change())
            self.assertEqual(self.read("queue_app.py"), FIRST)
        self.no_window()

    def test_a_pause_does_not_take_the_question_out_of_the_chat(self):
        self.proposed()
        key = self.key()
        self.says("Espera, lo dejo para luego")
        self.agent("checkpoint", key[:12], "--pending", "they have to accept it")
        self.says("Sigue con la cola")
        self.agent("resume", key[:12])
        self.assertEqual(self.ends(PROPOSAL), "")
        self.assertIn("They accepted it", self.says("sí"))
        self.assertEqual(self.page(), BEFORE + NEW)

    def test_the_first_thing_that_a_session_does(self):
        self.says(SPANISH, late=True)
        call = {"tool_name": "Bash", "tool_input": {"command": f"python3 - <<'E'\nopen('{PAGE}','w').write('x')\nE"}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", *CLAUDE, **call)
        self.write_later()
        self.write(PAGE, BEFORE + NEW)
        self.hook("PostToolUse", *CLAUDE, **call, tool_response={})
        self.assertEqual((self.page(), self.read(DRAFT)), (BEFORE, BEFORE + NEW))

    def test_a_response_that_nobody_asked_for_comes_between(self):
        self.proposed()
        self.says("<task-notification>\n<task-id>b1</task-id>\n</task-notification>", origin="task_notification")
        self.refused_yes("sí")
        self.setUp()
        self.proposed()
        self.says("<task-notification>\n<task-id>b1</task-id>\n</task-notification>", origin="task_notification")
        self.assertIn("Falta la respuesta a lo que enseñaste", self.ends("El servidor ha terminado."))
        self.assertEqual(self.ends(f"El servidor ha terminado.\n\n{ASK['spec']}", again=True), "")
        self.assertIn("They accepted it", self.says("sí"))

    def refused_yes(self, text):
        self.assertIn("nothing was approved", self.says(text))
        self.assertEqual((self.decided(), self.page()), ([], BEFORE))

    def test_what_an_agent_says_at_its_end_is_not_shown_to_them(self):
        self.at = CODEX
        self.agent("looks", "assistant", "--with", "Chrome", session=CODEX[0], name=CODEX[1])
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        self.hook("Stop", *CODEX, stop_hook_active=False, last_assistant_message=PROPOSAL, agent_id="th-2")
        self.refused_yes("ok") if self.body().get("approval") else self.says("ok")
        self.assertEqual(self.decided(), [])

    def test_words_that_doubt(self):
        self.proposed()
        for text in ("bueno...", "ok…", "claro.."):
            self.says(text)
            self.assertEqual(self.decided(), [], text)
            self.ends(PROPOSAL)

    def test_the_report_of_the_tests_shows_nothing_of_how_it_looks(self):
        self.proposed()
        self.says("sí")
        self.built()
        code, text = self.agent("finish", "--report", REPORT, "--checked", "Chrome at 360 px: each row fits", "--evidence", REPORT)
        self.assertNotEqual(code, 0)
        self.assertIn("is the report of the tests", text)

    def test_a_file_with_the_name_of_the_folder_stops_nothing(self):
        (self.root / ".atipspec/drafts").write_text("mine", encoding="utf-8") if not (self.root / ".atipspec/drafts").exists() else None
        self.says("Cambia el orden de la cola")
        self.assertIsNone(self.edit("web/index.html", "<b>\n"))

    def test_a_proposal_whose_work_is_cancelled(self):
        self.proposed()
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            self.command("cancel", key=self.key(), interactive=True)
        self.assertEqual((self.page(), (self.root / DRAFT).exists(), self.read(".atipspec/tmp/queue.cancelled-draft.md")), (BEFORE, False, BEFORE + NEW))
        self.says("Cambia el botón")
        self.assertIsNone(self.edit("web/index.html", "<b>\n"))
        self.no_window()


class TheBoard(Chat):
    def shown(self):
        """What the monitor serves, and what its page says in the first place."""
        data = dashboard.query(self.root, "/events", {})
        key = self.key(self.at[0])
        return data, key, data["board"]["next"][key][0], next(c["stage"] for c in data["board"]["columns"] if key in c["tasks"])

    def test_it_waits_for_a_person_once_they_were_shown_it(self):
        self.agent("looks", "assistant", "--with", "Chrome")
        self.says(SPANISH)
        self.draft(BEFORE + NEW)
        data, key, step, stage = self.shown()
        self.assertEqual((data["board"]["waiting"], step["text"], stage), ([], "Writing the specification", "specification"))
        self.assertEqual(self.ends(PROPOSAL), "")
        data, key, step, stage = self.shown()
        self.assertEqual((data["board"]["waiting"], data["board"]["answer"], step), ([key], {key: "chat"}, {"text": "Read the specification that is proposed", "command": None}))
        self.says("¿Y si no hay nadie?")
        self.assertEqual(self.shown()[0]["board"]["waiting"], [])  # they answered: the assistant is who goes on
        self.assertEqual(self.ends(f"No pasa nada.\n\n{ASK['spec']}"), "")
        self.says("sí")
        data, key, step, stage = self.shown()
        self.assertEqual((data["board"]["waiting"], stage), ([], "implementation"))

    def test_it_speaks_as_they_write(self):
        self.proposed()
        data, key, step, _ = self.shown()
        self.assertEqual(data["language"], "es")
        self.assertEqual(data["words"][step["text"]], "Revisa la propuesta de especificación")
        self.assertEqual(data["words"]["Specification"], "Especificación")
        self.says("Now I want the label to be on the left of the name, please")
        data = self.shown()[0]
        self.assertEqual((data["language"], data["words"]), ("en", {}))

    def own(self, node):
        """What a part of the page says, without the technical details nor the views that only exist in English."""
        if "technical" in node["cls"].split() or str(node["attrs"].get("href", "")).startswith("#") and node["attrs"]["href"] != "#board":
            return set()
        return {node["own"].strip()}.union(*map(self.own, node["children"]))

    @unittest.skipUnless(board.NODE, "it needs node")
    def test_the_page_has_nothing_in_another_language(self):
        """The board and the detail of a task, painted with what the monitor serves: before, waiting, and done."""
        self.proposed()
        english = {text for text, its in json.loads((resource_root() / "dashboard/words.json").read_text(encoding="utf-8")).items() if len(text) > 4 and its["es"] != text} - {"None."}  # that is what their page says of its risks
        for step in ("it waits", "it is done"):
            data, key = dashboard.query(self.root, "/events", {}), self.key()
            page = board.Board.paint(self, data, open=key, tasks={key: dashboard.query(self.root, "/task", {"id": [key]})})
            for part in ("#content", "drawer", "#nav"):
                self.assertEqual(self.own(page[part]) & english, set(), (step, part))
            if step == "it waits":
                self.says("sí")
                self.built()
                (self.root / ".atipspec/tmp/phone.png").write_bytes(PNG)
                self.agent("finish", "--report", REPORT, "--checked", "Chrome a 360 px: cabe", "--evidence", ".atipspec/tmp/phone.png")

    def test_what_the_client_asks_is_in_their_language(self):
        self.says("Borra la carpeta web, que ya no hace falta para nada")
        asked = self.do("rm -rf web").split("\n")
        self.assertEqual(asked[0], "Esto borra archivos o trabajo sin guardar. ¿Lo permites?")
        self.assertIn("rm -rf web", asked[1])
        self.assertTrue(asked[1].startswith("Se propone: "))

    def test_every_text_is_in_the_three_languages(self):
        texts = json.loads((resource_root() / "dashboard/words.json").read_text(encoding="utf-8"))
        for text, its in texts.items():
            self.assertEqual(set(its), {"es", "pt"}, text)
            for said in its.values():
                self.assertEqual(sorted(re.findall(r"\{\d\}", said)), sorted(re.findall(r"\{\d\}", text)), text)
        steps = re.findall(r'Step\((?:f?"[^"]*"|[^,"]+)[^"]*, "([A-Z][^"]+)"', (resource_root().parent / "harness/tracking.py").read_text(encoding="utf-8"))
        self.assertGreater(len(steps), 15)
        page = (resource_root() / "dashboard/app.js").read_text(encoding="utf-8")
        for text in [*steps, *re.findall(r'\btr\("([^"]+)"', page), *re.findall(r'\bsection\("([^"]+)"', page), *approvals.SAYS.values(), approvals.CORRECT,
                     lifecycle.TO_BE_AGREED, lifecycle.LEFT_UNCHECKED]:
            self.assertIn(text, texts)


for inherited in [name for name in dir(Real) if name.startswith("test_")]:
    setattr(Chat, inherited, None)


if __name__ == "__main__":
    unittest.main()
