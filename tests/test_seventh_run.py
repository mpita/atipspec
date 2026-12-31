"""The seventh real run, with Codex. Its yes in the chat worked. What was around it did not: a reviewer that was not
seen because of the name of the tool that starts it, a draft with the name of an example, a page that nobody looked at and nobody
said so, and a "no" after a yes that led nowhere. The clients are simulated: the names and the arguments are those of Codex 0.180."""

from __future__ import annotations

import json
import subprocess
import unittest
from unittest import mock

from atipspec.harness import approvals, chat, drafts, effects, naming, specs, store, tracking
from tests.test_codex_conversation import LONELY
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, PAGE
from tests.test_what_they_decided import CLIENTS, PRIORITIES, RULE, SENSITIVE, Fifth

WISH = "Haz que no se pueda añadir un nombre que solo tenga números"
OF_A_PAGE = PRIORITIES.replace("- AC-004", "- AC-003: there is a box that marks who has priority\n  - Test: tests/test_queue.py::Queue::test_first\n  - Code: queue_app.py, web/index.html\n- AC-004", 1)
BY_HAND_ONE = "- AC-005 [manual]: it reads well on a phone\n"
DONE = "is as it was before their yes"


class Seventh(Fifth):
    def begun(self, at, rules=(), name=WISH):
        if rules:
            self.ruled(list(rules))
            self.command("index")
        self.hook("SessionStart", *at, source="startup")
        self.says(name, at)

    def line(self, text, at, run=True):
        call = {"tool_name": "Bash", "tool_input": {"command": text}, "tool_use_id": self.call_id()}
        said = self.hook("PreToolUse", *at, **call).get("hookSpecificOutput", {})
        if said.get("permissionDecision"):
            return said["permissionDecisionReason"]
        subprocess.run(text, shell=True, cwd=self.root, check=True)
        self.after = str(self.hook("PostToolUse", *at, **call, tool_response={}))
        return None

    def wanted(self, at):
        """They did ask to take that out: the assistant was told what it left out, and this is what it is given to show then."""
        self.assertIn("Do not show it yet", self.after)
        said = self.runs("finish", at=at)[1]
        return [row.strip().removeprefix("- ") for row in said.split("Show them")[1].split("\n") if row.strip().startswith("- ")]

    def reader(self, at, tool, **given):
        self.assertEqual(self.runs("review", "--task", at=at)[0], 0)
        call = {"tool_name": tool, "tool_input": {"message": "Lee solo ese archivo", **given}, "tool_use_id": self.call_id()}
        self.hook("PreToolUse", *at, **call)
        self.hook("PostToolUse", *at, **call, tool_response={})
        return self.runs("review", "--task", "--passed", at=at)[1]


class TheReviewer(Seventh):
    def test_a_new_agent_is_seen_by_the_name_that_each_client_gives(self):
        for at, tool, given, new in ((CODEX, "collaborationspawn_agent", {"fork_turns": "none"}, True), (CODEX, "collaborationspawn_agent", {}, False),
                                     (CODEX, "collaborationspawn_agent", {"fork_turns": "all"}, False), (CODEX, "spawn_agent", {}, True),
                                     (CLAUDE, "Agent", {"subagent_type": "general-purpose"}, True), (CLAUDE, "Agent", {"subagent_type": "fork"}, False)):
            with self.subTest(tool=tool, given=given):
                self.setUp()
                self.accepted(at, BEFORE + PRIORITIES)
                self.coded(at, reviews=())
                said = self.reader(at, tool, **given)
                self.assertEqual("kept as reviewed by you" in said, not new, said)
                self.assertEqual("had this whole conversation" in said, not new, said)
                code, text = self.finished(at)
                self.assertEqual(code, 0, text)
                self.assertEqual(f"Without     {specs.ALONE}. Tell them" in text, not new, text)

    def test_to_start_one_or_wait_for_it_is_no_edit(self):
        for tool in ("spawn_agent", "wait_agent", "list_agents", "send_message", "followup_task", "interrupt_agent"):
            self.assertEqual(effects.classify_tool("codex", "collaboration" + tool, {}).action, "inspect", tool)
        self.assertEqual(effects.classify_tool("codex", "collaborationother", {}).action, "edit")

    def test_the_packet_says_how(self):
        for at in CLIENTS:
            self.setUp()
            self.accepted(at, BEFORE + PRIORITIES)
            self.coded(at, reviews=())
            self.assertEqual('fork_turns "none"' in self.runs("review", "--task", at=at)[1], at is CODEX)


class ADraftWithAnotherName(Seventh):
    def test_it_says_where_it_goes_and_that_is_enough(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.begun(at)
                self.assertIsNone(self.edits(".atipspec/drafts/search.md", BEFORE + PRIORITIES, at))
                self.assertIn(f"If it is that one, move this draft to .atipspec/drafts/{PAGE.rpartition('/')[2]}", self.after)
                self.assertIsNone(self.line(f"mv .atipspec/drafts/search.md .atipspec/drafts/{PAGE.rpartition('/')[2]}", at))
                lines = self.listed(self.after) if "Word for word" in self.after else [r.removeprefix("- ") for r in self.ends(f"Esta es.\n\n{chat.asks('spec', 'es')}", at).split("\n") if r.startswith("- ")]
                self.assertEqual(self.ends(self.proposal(lines), at), "")
                self.assertIn("They accepted it", self.says("sí", at))

    def test_with_the_right_one_there_the_other_goes(self):
        self.begun(CODEX)
        self.assertIsNone(self.edits(".atipspec/drafts/search.md", BEFORE + PRIORITIES, CODEX))
        self.assertIsNone(self.draft(BEFORE + PRIORITIES, CODEX))
        self.assertIn("If it is that one, delete this draft and go on in .atipspec/drafts/", self.after)
        self.assertIn("borra este borrador y sigue en .atipspec/drafts/", self.ends(f"Esta es.\n\n{chat.asks('spec', 'es')}", CODEX))
        self.assertIsNone(self.line("rm .atipspec/drafts/search.md", CODEX))


class APageThatNobodyLooksAt(Seventh):
    def test_the_proposal_says_it_and_so_does_the_end(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                lines = self.drafted(at, BEFORE + OF_A_PAGE)
                self.assertIn(chat.NOBODY["es"], lines)
                self.assertEqual(self.ends(self.proposal(lines), at), "")
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertIsNone(self.edits("web/index.html", "<label><input type=checkbox> Prioritario</label>\n", at))
                self.coded(at)
                code, text = self.finished(at)
                self.assertEqual(code, 0, text)
                self.assertIn(f"Without     {specs.UNLOOKED}. Tell them", text)
                self.assertIn("Nadie miró la página que cambió", self.detail(self.key(at[0]))["summary"]["left"])

    def test_what_is_no_page_that_somebody_can_look_at(self):
        for path in ("tests/Queue.test.jsx", "tests/fixtures/sample.html"):
            with self.subTest(path):
                self.setUp()
                self.accepted(CODEX, BEFORE + PRIORITIES)
                self.assertIsNone(self.edits(path, "<p>x</p>\n", CODEX))
                self.coded(CODEX)
                self.assertNotIn(specs.UNLOOKED, self.finished(CODEX)[1])

    def test_what_it_did_without_is_said_once(self):
        self.accepted(CODEX, BEFORE + PRIORITIES)
        self.coded(CODEX, reviews=())
        for security in (False, True):
            self.review(*CODEX, security=security, other=False)
        code, text = self.finished(CODEX)
        self.assertEqual((code, text.count(f"Without     {specs.ALONE}. Tell them")), (0, 1), text)

    def test_a_work_that_is_only_its_specification_is_still_checked(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.accepted(at, BEFORE.replace("capability: queue\n", "capability: queue\nstatus: retired\n"), asked="Retira la especificación de la cola")
                self.says("gracias", at)
                self.assertIn("atipspec finish", self.ends("Listo, está retirada.", at))
                self.assertNotIn("Accepted, and nothing written yet", self.board(self.key(at[0])))

    def test_where_no_page_changes_nothing_is_said(self):
        lines = self.drafted(CODEX, BEFORE + PRIORITIES)
        self.assertNotIn(chat.NOBODY["es"], lines)


class ANoAfterAYes(Seventh):
    """They accepted a specification and, before anything of it was written, they wrote that they no longer want it. This program puts it
    back, as it saves it with their yes: only with their words, and only when it is plain what goes back."""

    def yes(self, at, page=BEFORE + PRIORITIES, rules=()):
        if rules:
            self.ruled(list(rules))
            self.command("index")
        self.accepted(at, page)
        self.assertEqual(self.read(PAGE), page)
        return self.key(at[0])

    def stays(self, at, page=BEFORE + PRIORITIES):
        """Nothing went back, and the work is open."""
        self.assertEqual(self.read(PAGE), page)
        self.assertNotIn("cancelled", [t["status"] for t in self.command("tasks")])

    def test_it_goes_back_as_it_was_and_nobody_is_asked(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.yes(at, rules=[RULE])
                self.hook("Interrupt", *at)
                said = self.says("ººno, déjalo", at)
                self.assertIn(DONE, said)
                self.assertEqual(self.read(PAGE), BEFORE)
                self.assertEqual(self.ends("De acuerdo. La especificación queda como estaba.", at), "")
                self.assertEqual([t["status"] for t in self.command("tasks")], ["cancelled"])
                self.assertEqual({(a["status"], "→ «ººno, déjalo»" in a["note"]) for a in self.rows()}, {("revoked", True)})  # no decision stands, and the record says why
                self.assertIsNotNone(self.edits(SENSITIVE, "x = 1\n", at))  # what they authorized with it is authorized no more
                self.assertTrue(list((self.root / ".atipspec/tmp").glob("queue.given-up*.md")))  # and what they had accepted is not lost

    def rows(self):
        with store.connect(self.ws) as db:
            return [dict(row) for row in db.execute("SELECT status,note FROM approvals WHERE decision='approved'")]

    def test_the_client_writes_down_later_who_wrote_it(self):
        self.yes(CLAUDE)
        said = self.says("no, déjalo", CLAUDE, late=True)
        self.assertIn("once it is known who wrote that, it is taken out and they are told", said)
        self.assertEqual(self.read(PAGE), BEFORE + PRIORITIES)
        self.write_later()
        end = self.hook("Stop", *CLAUDE, stop_hook_active=False, last_assistant_message="De acuerdo, lo dejo.")
        self.assertIn(f"AtipSpec: {PAGE} vuelve a decir lo que decía antes del sí", end["systemMessage"])  # and they read it, whatever the assistant said
        self.assertNotIn("Díselo", end["systemMessage"])
        self.assertNotIn("decision", end)
        self.assertEqual(self.read(PAGE), BEFORE)

    def test_what_they_write_after_a_late_no_is_what_counts(self):
        for words in ("perdona, sí lo quiero, sigue", "sí"):
            with self.subTest(words):
                self.setUp()
                self.yes(CLAUDE)
                self.says("no, déjalo", CLAUDE, late=True)
                self.write_later()
                self.assertIn("stays as it is", self.says(words, CLAUDE))
                self.assertIsNone(self.edits("tests/test_queue.py", self.read("tests/test_queue.py") + "\n", CLAUDE))
                self.ends("Sigo.", CLAUDE)
                self.stays(CLAUDE)

    def test_a_late_no_that_is_not_theirs_or_comes_with_a_change_is_told(self):
        for spoil in (lambda: self.write(SENSITIVE, self.read(SENSITIVE) + "\n# by hand\n"), None):
            with self.subTest(changed=bool(spoil)):
                self.setUp()
                self.yes(CLAUDE)
                self.says("no, déjalo", CLAUDE, late=True, origin="human" if spoil else "peer")
                self.write_later()
                if spoil:
                    spoil()
                end = self.hook("Stop", *CLAUDE, stop_hook_active=False, last_assistant_message="De acuerdo, lo dejo.")
                self.assertEqual(end.get("systemMessage"), "AtipSpec: La especificación aceptada sigue como está: no se ha deshecho.")
                self.stays(CLAUDE)

    def test_a_repeated_late_no_is_still_a_no(self):
        self.yes(CLAUDE)
        self.says("no, déjalo", CLAUDE, late=True)
        self.write_later()
        self.assertIn(DONE, self.says("no, déjalo", CLAUDE))
        self.assertEqual(self.read(PAGE), BEFORE)

    def test_nor_after_a_yes_in_their_terminal(self):
        """No response begins with that yes: what they write next in the chat may be about what was said there before."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.assertEqual(self.ends(self.proposal(self.drafted(at, BEFORE + PRIORITIES)), at), "")
                self.says("¿De qué color es el pie?", at)
                self.ends("Gris. ¿Lo cambio también a azul?", at)
                self.terminal(at)  # the last response ended with something else: it shows the page there first
                if self.read(PAGE) == BEFORE:
                    self.assertEqual(self.terminal(at)[0], 0)
                self.assertEqual(self.read(PAGE), BEFORE + PRIORITIES)
                self.assertNotIn(DONE, self.says("no, déjalo", at))
                self.stays(at)

    def test_what_is_no_plain_no_changes_nothing(self):
        for at in CLIENTS:
            for words in ("no", "sí", "gracias", "vale", "perfecto, sigue", "espera un momento", "déjalo así", "no, déjalo como está", "no, mejor con otro límite",
                          "¿y si lo dejamos?", "déjalo para el final y sigue", "leave it as it is"):
                with self.subTest(at=at[1], words=words):
                    self.setUp()
                    self.yes(at)
                    self.assertNotIn(DONE, self.says(words, at))
                    self.stays(at)

    def test_nor_what_no_person_wrote(self):
        self.yes(CODEX)
        self.assertNotIn(DONE, str(self.hook("UserPromptSubmit", *CODEX, prompt="no, déjalo", agent_id="a-1", agent_type="worker")))
        self.stays(CODEX)
        for origin in ("cron", "peer", "agent"):
            self.setUp()
            self.yes(CLAUDE)
            self.assertNotIn(DONE, self.says("no, déjalo", CLAUDE, origin=origin))
            self.stays(CLAUDE)

    def test_nor_an_answer_to_something_else(self):
        """Only what they write before the response to their yes ends, asks them something or gets another message: from then on, a no
        may be about anything that it said."""
        def asks_with_its_tool():
            self.hook("PreToolUse", *CLAUDE, tool_name="AskUserQuestion", tool_input={"questions": [{"question": "¿Arreglo también el pie?", "options": []}]}, tool_use_id=self.call_id())

        def asks_a_permission(tool, given):
            return lambda: self.hook("PreToolUse", *CLAUDE, tool_name=tool, tool_input=given, tool_use_id=self.call_id())

        for at, before in ((CODEX, lambda: self.ends("Guardada. ¿Añado también un límite?", CODEX)), (CODEX, lambda: self.ends("He visto que el pie está roto.", CODEX)),
                           (CLAUDE, lambda: (self.ends("He visto que el pie está roto.", CLAUDE), self.ends("¿Lo arreglo? Si no dices nada, lo dejo.", CLAUDE, again=True))),
                           (CLAUDE, asks_with_its_tool), (CLAUDE, asks_a_permission("ExitPlanMode", {"plan": "x"})),
                           (CLAUDE, asks_a_permission("WebFetch", {"url": "https://example.org", "prompt": "x"})), (CODEX, lambda: self.says("¿y si lo hacemos con otro límite?", CODEX))):
            with self.subTest(at=at[1]):
                self.setUp()
                self.yes(at)
                before()
                self.assertNotIn(DONE, self.says("no, déjalo", at))
                self.stays(at)

    def test_if_something_fails_nothing_goes_back(self):
        self.yes(CODEX, rules=[RULE])
        for place, name in ((approvals, "taken_back"), (tracking, "set_status"), (drafts, "back")):
            with self.subTest(name), mock.patch.object(place, name, side_effect=OSError("no space")):
                self.says("no, déjalo", CODEX)
            self.stays(CODEX)
            self.assertEqual({row["status"] for row in self.rows()} & {"revoked"}, set())

    def test_the_assistant_has_no_way_to_do_it(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                key = self.yes(at)
                self.says("gracias", at)
                self.assertNotEqual(self.runs("task", "withdraw", key[:12], at=at)[0], 0)
                self.stays(at)

    def test_with_anything_else_changed_nothing_goes_back_alone(self):
        code = self.read(SENSITIVE)
        for change in (lambda: self.edits(SENSITIVE, code + "\n# half\n", CODEX), lambda: self.write(SENSITIVE, code + "\n# by hand\n"),
                       lambda: self.write(PAGE, BEFORE + PRIORITIES.replace("priority people", "people with priority")),
                       lambda: self.write(PAGE, BEFORE.replace("## ", "By hand.\n\n## ", 1) + PRIORITIES), lambda: self.git("add", PAGE),
                       lambda: self.write(".atipspec/drafts/other.md", BEFORE.replace("capability: queue", "capability: other"))):
            self.setUp()
            self.yes(CODEX)
            change()
            page = self.read(PAGE)
            self.assertNotIn(DONE, self.says("no, déjalo", CODEX))
            self.stays(CODEX, page)

    def test_nor_after_a_second_yes_in_the_same_work(self):
        self.yes(CODEX)
        self.says("Añade otra cosa", CODEX)
        more = BEFORE + PRIORITIES + "- AC-009: serving nobody calls nobody\n  - Test: tests/test_queue.py::Queue::test_first\n  - Code: queue_app.py\n"
        self.assertIsNone(self.draft(more, CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.assertIn("They accepted it", self.says("sí", CODEX))
        self.assertNotIn(DONE, self.says("no, déjalo", CODEX))
        self.stays(CODEX, more)

    def test_nor_while_something_else_of_it_is_there(self):
        """A command that still writes, an action that waits for them, another work that relies on what they accepted, and no place left
        where to keep it: in each one there is more than a page to put back."""
        def in_the_background():
            self.write("gen.py", "pass\n")
            call = {"tool_name": "Bash", "tool_input": {"command": "python3 gen.py --watch", "run_in_background": True}, "tool_use_id": self.call_id()}
            self.hook("PreToolUse", *CODEX, **call)
            self.hook("PostToolUse", *CODEX, **call, tool_response={"backgroundTaskId": "b1"})
            self.write(SENSITIVE, "x = 1\n")

        def an_action():
            self.assertIsNotNone(self.line(f"rm {LONELY}", CODEX))

        def another_work():
            with store.connect(self.ws) as db, store.transaction(db, write=True):
                body = self.body(self.key(CODEX[0]))
                other = ("c" if body["id"][0] == "b" else "b") + body["id"][1:]
                db.execute("INSERT INTO tasks(id,execution,session,provider,status,updated,version,body) VALUES(?,NULL,'other','codex','completed',?,1,?)",
                           (other, body["updated"], json.dumps({"id": other, "status": "completed", "files": [], "specified": body["specified"]})))

        def no_place():
            for n in range(1, 100):
                self.write(f".atipspec/tmp/queue.given-up{f'-{n}' if n > 1 else ''}.md", f"{n}\n")

        for case in (in_the_background, an_action, another_work, no_place):
            with self.subTest(case.__name__):
                self.setUp()
                self.yes(CODEX)
                case()
                self.assertNotIn(DONE, self.says("no, déjalo", CODEX))
                self.stays(CODEX)

    def test_the_same_text_written_again_is_asked_again(self):
        self.yes(CODEX)
        self.says("no, déjalo", CODEX)
        self.ends("Hecho.", CODEX)
        self.says("Hazlo otra vez", CODEX)
        self.assertIsNone(self.edits(PAGE, BEFORE + PRIORITIES, CODEX))
        self.assertEqual(self.read(PAGE), BEFORE)  # it is a draft: nobody accepted it now

    def test_a_draft_that_had_another_name_first_is_no_other_specification(self):
        self.begun(CODEX)
        self.assertIsNone(self.edits(".atipspec/drafts/search.md", BEFORE + PRIORITIES, CODEX))
        self.assertIsNone(self.line(f"mv .atipspec/drafts/search.md .atipspec/drafts/{PAGE.rpartition('/')[2]}", CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.says("sí", CODEX)
        self.assertEqual(self.read(PAGE), BEFORE + PRIORITIES)
        self.assertIn(DONE, self.says("no, déjalo", CODEX))
        self.assertEqual(self.read(PAGE), BEFORE)

    def test_the_words_of_a_no(self):
        for text in ("no, déjalo", "ººno, déjalo", "no déjalo", "déjalo", "ya no lo quiero", "cancela", "no, cancela", "olvídalo", "no, leave it", "I don't want it any more", "não, deixa", "já não quero"):
            self.assertTrue(chat.no(text) and not chat.yes(text), text)
        for text in ("no", "no cancela", "no  cancela", "no no  cancela", "déjalo así", "déjalo como está", "déjalo para luego", "no lo dejes", "sí, déjalo", "cancela el botón", "no lo hagas sin pruebas", "leave it as it is"):
            self.assertIsNone(chat.no(text), text)

    def test_a_new_specification_goes(self):
        self.begun(CODEX)
        self.assertIsNone(self.edits(".atipspec/drafts/notes.md", BEFORE.replace("capability: queue", "capability: notes"), CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.says("sí", CODEX)
        self.assertTrue((self.root / ".atipspec/specs/notes.md").exists())
        self.assertIn(DONE, self.says("no, déjalo", CODEX))
        self.assertFalse((self.root / ".atipspec/specs/notes.md").exists())
        self.assertTrue(list((self.root / ".atipspec/tmp").glob("notes.given-up*.md")))

    def test_in_any_other_case_they_read_what_goes(self):
        """The assistant takes it out as a change, and it says that it goes: before, they read the same lines as when they accepted it."""
        self.yes(CODEX)
        self.git("add", PAGE)
        self.says("no, déjalo", CODEX)
        self.assertIsNone(self.edits(PAGE, BEFORE, CODEX))
        lines = self.wanted(CODEX)
        self.assertTrue(lines and all(line.startswith("Deja de pedirse: ") for line in lines), lines)
        self.assertEqual(self.ends(self.proposal(lines), CODEX), "")
        self.assertIn("They accepted it", self.says("sí", CODEX))
        self.assertEqual(self.read(PAGE), BEFORE)

    def test_what_is_still_there_is_not_told_as_gone(self):
        """A criterion or a requirement with another number is still asked for, and what was left out and is not any more is the opposite."""
        out = "\n## Out of scope\n"
        self.assertIn(out, BEFORE)
        line = next(row for row in BEFORE.split(out)[1].split("\n") if row.strip())
        for page, there, gone in ((PRIORITIES.replace("AC-004", "AC-007").replace("REQ-002", "REQ-005"), (), ("Deja de pedirse",)),
                                  (PRIORITIES.split("- AC-004")[0], ("Deja de pedirse: with nobody with priority, serving calls who came first",), ())):
            self.setUp()
            self.yes(CODEX)
            self.says("Cámbialo", CODEX)
            self.assertIsNone(self.draft(BEFORE + page, CODEX))
            read = self.wanted(CODEX) if there else []
            for text in there:
                self.assertIn(text, read)
            for text in gone:
                self.assertNotIn(text, self.after)
        # One goes and the next one takes its number; and one of two with the same words goes.
        first, second = (part.split("\n", 1) for part in PRIORITIES.split("- AC-00")[1:])
        twice = PRIORITIES + "\n### REQ-003: Rename\n- AC-008: with nobody with priority, serving calls who came first\n  - Test: tests/test_queue.py::Queue::test_first\n  - Code: queue_app.py\n"
        for had, page, text in ((PRIORITIES, PRIORITIES.split("- AC-002")[0] + "- AC-002" + second[0][1:] + "\n" + second[1], first[0].partition(": ")[2]),
                                (twice, PRIORITIES, "with nobody with priority, serving calls who came first")):
            self.setUp()
            self.yes(CODEX, BEFORE + had)
            self.says("Cámbialo", CODEX)
            self.assertIsNone(self.draft(BEFORE + page, CODEX))
            self.assertIn(f"Deja de pedirse: {text}", self.wanted(CODEX))
        self.setUp()
        self.says("Ahora sí", CODEX)
        self.assertIsNone(self.draft(BEFORE.replace(line, "Nothing.") + PRIORITIES, CODEX))
        self.assertIn(f"Antes decía que quedaba fuera: {line.strip().removeprefix('- ')}", self.after)
        self.assertNotIn("Deja de pedirse", self.after)
        self.setUp()  # and what was left out, with the same words, is now a requirement
        self.says("Ahora sí", CODEX)
        said = line.strip().removeprefix("- ")
        self.assertIsNone(self.draft(BEFORE.replace(line, "Nothing.") + PRIORITIES.replace("Serve priority people first (stage 2)", said), CODEX))
        self.assertIn(f"Antes decía que quedaba fuera: {said}", self.after)

    def test_the_board_says_that_nothing_is_written(self):
        key = self.yes(CODEX)
        self.hook("Interrupt", *CODEX)
        self.says("espera un momento", CODEX)
        self.ends("De acuerdo.", CODEX)
        self.assertEqual(self.board(key)[0], "Accepted, and nothing written yet")
        self.assertEqual(specs.stage(self.body(key)), "implementation")


class ANoToAProposal(Seventh):
    """The eighth real run, in Codex: "no, déjalo" to a proposal changed no code, and the work stayed open. The assistant tried two
    commands that are not for that, and told them that it was theirs to close."""

    def waits(self, at, page=BEFORE + PRIORITIES, asked=WISH):
        self.assertEqual(self.ends(self.proposal(self.drafted(at, page, asked=asked)), at), "")
        return self.key(at[0])

    def drafts(self):
        return sorted(p.name for p in (self.root / ".atipspec/drafts").glob("*.md"))

    def test_it_is_out_and_the_work_is_closed(self):
        for at in CLIENTS:
            for new in (False, True):
                with self.subTest(at=at[1], new=new):
                    self.setUp()
                    if new:
                        self.begun(at)
                        self.assertIsNone(self.edits(".atipspec/drafts/notes.md", BEFORE.replace("capability: queue", "capability: notes"), at))
                        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), at), "")
                    else:
                        self.waits(at)
                    said = self.says("no, déjalo", at)
                    self.assertIn("What was proposed is out, no specification changed and that work is closed", said)
                    self.assertEqual((self.drafts(), self.read(PAGE), self.decided()), ([], BEFORE, []))
                    self.assertFalse((self.root / ".atipspec/specs/notes.md").exists())
                    self.assertTrue(list((self.root / ".atipspec/tmp").glob("*.cancelled-draft*.md")))  # nothing is lost
                    self.assertEqual(self.ends("De acuerdo, lo dejo.", at), "")
                    self.assertEqual([t["status"] for t in self.command("tasks")], ["cancelled"])

    def test_the_client_writes_down_later_who_wrote_it(self):
        for origin, status in (("human", "cancelled"), ("peer", "waiting_approval")):
            with self.subTest(origin):
                self.setUp()
                self.waits(CLAUDE)
                self.assertIn("they do not want what you proposed", self.says("no, déjalo", CLAUDE, late=True, origin=origin))
                self.write_later()
                end = self.hook("Stop", *CLAUDE, stop_hook_active=False, last_assistant_message="De acuerdo, lo dejo.")
                self.assertEqual("Lo propuesto queda fuera" in str(end.get("systemMessage")), origin == "human", end)
                self.assertEqual([t["status"] for t in self.command("tasks")], [status])

    def test_what_they_had_accepted_before_stays(self):
        self.accepted(CODEX, BEFORE + PRIORITIES)
        self.says("Añade otra cosa", CODEX)
        more = BEFORE + PRIORITIES + "- AC-009: serving nobody calls nobody\n  - Test: tests/test_queue.py::Queue::test_first\n  - Code: queue_app.py\n"
        self.assertIsNone(self.draft(more, CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.assertIn("the rest of that work stays as it is", self.says("no, déjalo", CODEX))
        self.assertEqual((self.drafts(), self.read(PAGE)), ([], BEFORE + PRIORITIES))
        self.assertNotIn("cancelled", [t["status"] for t in self.command("tasks")])
        self.coded(CODEX)  # and that goes on to its end
        code, text = self.finished(CODEX)
        self.assertEqual(code, 0, text)

    def test_what_is_written_already_keeps_the_work_open(self):
        self.begun(CODEX)
        self.assertIsNone(self.edits("web/index.html", "<p>x</p>\n", CODEX))
        self.assertIsNone(self.draft(BEFORE + PRIORITIES, CODEX))
        self.assertEqual(self.ends(self.proposal(self.listed(self.after)), CODEX), "")
        self.says("no, déjalo", CODEX)
        self.assertEqual(self.drafts(), [])
        self.assertNotIn("cancelled", [t["status"] for t in self.command("tasks")])

    def test_what_changed_meanwhile_and_is_not_of_it_does_not_keep_it_open(self):
        """They edit another file by hand, a server runs, or a command wrote code: the work is closed, what they ask next has its own,
        and what nobody answers for is named there."""
        def runs_apart():
            call = {"tool_name": "Bash", "tool_input": {"command": "python3 gen.py --watch", "run_in_background": True}, "tool_use_id": self.call_id()}
            self.hook("PreToolUse", *CODEX, **call)
            self.hook("PostToolUse", *CODEX, **call, tool_response={"backgroundTaskId": "b1"})

        for case in ("by hand", "a server", "a server that writes"):
            with self.subTest(case):
                self.setUp()
                self.write("gen.py", "pass\n")
                self.write("README.md", "Turno\n")
                self.command("index")
                self.begun(CODEX)
                self.assertIsNone(self.draft(BEFORE + PRIORITIES, CODEX))
                lines = self.listed(self.after)
                if case != "by hand":
                    runs_apart()
                self.assertEqual(self.ends(self.proposal(lines), CODEX), "")
                if case != "a server":
                    self.write("README.md" if case == "by hand" else SENSITIVE, "x = 2\n")
                self.assertIn("that work is closed", self.says("no, déjalo", CODEX))
                end = self.ends("De acuerdo.", CODEX)
                if case == "a server that writes":  # what it changed has a work of its own, and somebody checks it
                    self.assertIn("lo que ha cambiado aún no está comprobado", end)
                    self.assertEqual([self.body(t["id"])["changed"] for t in self.command("tasks") if t["status"] not in ("cancelled", "completed")], [[f"file:root:{SENSITIVE}"]])
                    continue
                self.assertEqual(end, "")
                self.says("Cambia el color de la hoja de estilos", CODEX)
                self.assertIsNone(self.edits("web/style.css", "a { color: blue }\n", CODEX))
                self.runs("finish", at=CODEX)
                self.assertEqual({t["title"]: t["status"] for t in self.command("tasks")}, {WISH: "cancelled", "Cambia el color de la hoja de estilos": "completed"})

    def test_a_draft_that_has_no_place_to_be_kept_still_waits(self):
        self.waits(CODEX)
        for n in range(1, 100):
            self.write(f".atipspec/tmp/queue.cancelled-draft{f'-{n}' if n > 1 else ''}.md", f"{n}\n")
        self.assertNotIn("is out", self.says("no, déjalo", CODEX))
        self.assertEqual(self.drafts(), [PAGE.rpartition("/")[2]])
        self.assertNotIn("cancelled", [t["status"] for t in self.command("tasks")])

    def test_after_a_resume_a_real_change_of_the_page_is_not_hidden(self):
        for goal in ("Whoever arrives is served in order.", "Whoever pays is served first."):
            with self.subTest(goal):
                self.setUp()
                self.accepted(CODEX, BEFORE + PRIORITIES)
                key = self.key(CODEX[0])
                self.assertEqual(self.runs("checkpoint", "--pending", "todo", at=CODEX)[0], 0)
                self.assertEqual(self.runs("resume", key[:12], at=CODEX)[0], 0)
                self.says("Quita eso de la especificación", CODEX)
                self.assertIsNone(self.draft(BEFORE.replace("Whoever arrives is served in order.", goal), CODEX))
                self.assertEqual(self.ends(self.proposal(self.wanted(CODEX)), CODEX), "")
                self.says("sí", CODEX)
                self.assertEqual("discarded" in self.runs("finish", at=CODEX)[1], "arrives" in goal)

    def test_after_a_commit_there_is_something_left(self):
        for commit in (False, True):
            with self.subTest(commit=commit):
                self.setUp()
                self.accepted(CODEX, BEFORE + PRIORITIES)
                self.git("add", PAGE)
                if commit:
                    self.git("commit", "-qm", "page")
                self.command("index")
                self.says("Quita eso de la especificación", CODEX)
                self.assertIsNone(self.edits(PAGE, BEFORE, CODEX))
                self.assertEqual(self.ends(self.proposal(self.wanted(CODEX)), CODEX), "")
                self.says("sí", CODEX)
                self.assertEqual("discarded" in self.runs("finish", at=CODEX)[1], not commit)

    def test_any_other_answer_is_still_a_change_or_a_yes(self):
        for words in ("no", "no, mejor con otro límite", "déjalo así", "gracias"):
            with self.subTest(words):
                self.setUp()
                self.waits(CODEX)
                self.assertNotIn("is out", self.says(words, CODEX))
                self.assertEqual(self.drafts(), [PAGE.rpartition("/")[2]])

    def test_only_a_person_and_only_to_that_question(self):
        self.waits(CODEX)
        self.assertNotIn("is out", str(self.hook("UserPromptSubmit", *CODEX, prompt="no, déjalo", agent_id="a-1", agent_type="worker")))
        self.assertEqual(self.drafts(), [PAGE.rpartition("/")[2]])
        self.setUp()
        self.waits(CODEX)
        self.says("¿De qué color es el pie?", CODEX)
        self.ends("Gris. ¿Lo cambio también a azul?", CODEX)
        self.assertNotIn("is out", self.says("no, déjalo", CODEX))
        self.assertEqual(self.drafts(), [PAGE.rpartition("/")[2]])

    def test_with_other_words_the_assistant_is_told_how_it_ends(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                key = self.waits(at)
                self.says("no me convence, prefiero que no se haga", at)
                code, text = self.runs("task", "withdraw", at=at)
                self.assertNotEqual(code, 0)
                self.assertIn(f"delete its draft and run: atipspec finish {key[:12]}", text)
                self.assertIsNone(self.line(f"rm .atipspec/drafts/{PAGE.rpartition('/')[2]}", at))
                self.assertIn("discarded", self.runs("finish", key[:12], at=at)[1])
                self.assertEqual([t["status"] for t in self.command("tasks")], ["cancelled"])


class TheNameOfAWork(Seventh):
    """A work is called as they asked for it, and not as they answered a doubt about it."""

    def named(self, *messages, ends="¿Cómo lo hacemos?"):
        """What they write, one after another: the assistant ends each response but the last one with a question, and then it begins."""
        self.setUp()
        self.hook("SessionStart", *CODEX, source="startup")
        for text in messages[:-1]:
            self.says(text, CODEX)
            self.ends(ends, CODEX)
        self.says(messages[-1], CODEX)
        self.assertIsNone(self.draft(BEFORE + BY_HAND_ONE, CODEX))
        task = self.body(self.key(CODEX[0]))
        return task["title"]

    def test_the_two_of_the_real_run_and_others(self):
        asked = "Haz que un nombre no pueda tener más de 20 letras"
        for messages in ((asked, "20 letras; espacios y signos no cuentan"), (asked, "Mismo texto exacto; solo con el último en espera"), (asked, "Si, la recomendada"),
                         (asked, "20 letras; espacios y signos no cuentan", "las acentuadas cuentan como letras"), (asked, "¿y los acentos qué?", "que cuenten como letras"),
                         (asked, "hazlo así, solo con las letras"), (asked, "change it to 20 letters, without spaces")):
            with self.subTest(messages[1:]):
                self.assertEqual(self.named(*messages), asked)
                if not naming.answers(messages[-1], asked=True):
                    self.assertIn(messages[-1], self.body(self.key(CODEX[0]))["goal"])  # what they answered is never lost

    def test_the_line_that_asks_names_it_and_each_answer_goes_with_it(self):
        for asked, name in (("Necesito lo siguiente:\n- Haz que un nombre no pase de 20 letras\n- Sin cambiar nada más", "Haz que un nombre no pase de 20 letras"),
                            ("Necesito lo siguiente:\n1. Un límite de 20 letras en el nombre\n2. Que se avise", "Un límite de 20 letras en el nombre"),
                            ("Ayer se colaron nombres enormes.\nHaz que un nombre no pase de 20 letras", "Haz que un nombre no pase de 20 letras")):
            self.assertEqual(self.named(asked, "20 letras; espacios y signos no cuentan", "las acentuadas cuentan como letras"), name)
            goal = self.body(self.key(CODEX[0]))["goal"]
            self.assertIn("20 letras; espacios y signos no cuentan. las acentuadas cuentan como letras", goal)

    def test_a_courtesy_or_something_to_read_is_no_doubt(self):
        bug = "El login deja entrar sin contraseña"
        for before in ("Quiero entender cómo funciona la cola", "I want to know how the queue works", "Quero entender como funciona a fila", "Prepara un resumen de lo que hace la cola"):
            self.assertEqual(self.named(before, bug), bug)
        self.assertEqual(self.named("Pon el nombre en la cabecera", bug, ends="Ya estaba. ¿Algo más?"), bug)
        asked = "Añade un botón de imprimir"
        for text in ("Sí, gracias. El contador va mal y cuenta dos veces", "Nada, da igual. El contador va mal", "¿Y si mejor arreglamos el contador?"):
            self.assertNotEqual(self.named(asked, text, ends="Ya hay uno. ¿Te sirve?"), asked)
            self.assertIn("contador", self.body(self.key(CODEX[0]))["goal"])

    def test_a_question_that_may_be_a_doubt_keeps_the_request_with_the_work(self):
        asked, said = "Haz un formulario de contacto con nombre y correo", "El teléfono, y que sea obligatorio"
        for ends in ("Pondré nombre y correo. ¿Quieres que lleve algo más?", "¿Algo más que deba tener en cuenta?", "Listo para empezar. ¿Algo más?", "Should it have anything else?"):
            with self.subTest(ends):
                self.named(asked, said, ends=ends)
                self.assertEqual(self.command("show", key=self.key(CODEX[0]))["requests"], [asked, said])  # whatever its name is, nothing that they asked for is lost

    def test_another_request_after_a_question_has_its_own_name(self):
        for before, text in (("Haz un informe de ventas en PDF", "Olvídalo. El login deja entrar sin contraseña"), ("Haz un informe de ventas en PDF", "Hay que cerrar la sesión al salir"),
                             ("Enséñame cómo va la cola", "El botón de guardar no funciona cuando no hay red"), ("Show me how the queue works", "There is a bug in the login page"),
                             ("¿Cómo va la cola?", "O botão de salvar não funciona no celular")):
            with self.subTest(text):
                self.assertNotEqual(self.named(before, text), before)
        for text in ("Añade un botón para reiniciar la cola", "Mejor cambia el color del pie", "Olvídalo. Cambia el título de la página", "Quiero ver el turno anterior", "Add a button to clear the list", "Cria um botão para limpar"):
            with self.subTest(text):
                self.assertNotEqual(self.named("Enséñame cómo va la cola", text), "Enséñame cómo va la cola")


if __name__ == "__main__":
    unittest.main()
