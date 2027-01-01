"""What a session is told of what the project knows: again when it lost it, about what is asked now, as what it is, and in the room there is."""

from __future__ import annotations

import json
import unittest

from atipspec.harness import given, lifecycle
from atipspec.harness.context import context
from atipspec.harness.memory import remember
from atipspec.harness.store import connect, transaction
from atipspec.harness.workspace import Workspace
from tests.helpers import ProjectCase, passing
from tests.test_daily_flow import NOTES, SPEC, TESTS
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_natural_work import Counted

MONGO = "All the data lives in MongoDB. No other database, cache or queue."
DECISION = """---
id: DEC-001
title: "Queues use Redis"
status: accepted
affects: []
---

# DEC-001: Queues use Redis

## Decision

The queue of reminders lives in Redis.
"""


SPEC_WITH = """---
capability: orders
---

# Orders

## Goal

Whoever orders gets it.

## Requirements

### REQ-001: {}

{}
"""


def told(reply):
    return reply.get("hookSpecificOutput", {}).get("additionalContext", "")


class Told(Counted):
    def rule(self, key="data", text=MONGO, kind="constraint", **more):
        remember(self.ws, {"id": key, "kind": kind, "state": "current", "scope": "workspace", "text": text, "links": [], **more})
        self.command("index")

    def start(self, at=CLAUDE, source="startup"):
        return told(self.hook("SessionStart", *at, source=source))

    def ask(self, text, at=CLAUDE):
        return told(self.hook("UserPromptSubmit", *at, prompt=text, turn_id=f"t-{self.turn()}"))

    def writes(self, path, text, at=CLAUDE):
        """The assistant writes a file, and nobody is asked. Returns what it is told before and after."""
        call = {"tool_name": "Write", "tool_input": {"file_path": path, "content": text}, "tool_use_id": self.call_id()}
        if at[1] == "codex":
            call |= {"tool_name": "apply_patch", "tool_input": {"command": f"*** Begin Patch\n*** Add File: {path}\n+" + text.rstrip("\n").replace("\n", "\n+") + "\n*** End Patch"}}
        before = self.hook("PreToolUse", *at, **call)
        self.assertNotIn("permissionDecision", str(before))
        self.write(path, text)
        return told(before) + told(self.hook("PostToolUse", *at, **call))

    def turn(self):
        self.turns = getattr(self, "turns", 0) + 1
        return self.turns


class AfterACompaction(Told):
    def test_the_rules_are_told_again_in_both_clients(self):
        self.rule()
        for name in ("claude", "codex"):
            for source in ("compact", "clear"):
                at = (f"s-{name}-{source}", name)
                with self.subTest(at[0]):
                    self.assertIn("MongoDB", self.start(at))
                    self.assertNotIn("MongoDB", self.start(at, "resume"))  # the conversation is there
                    self.assertIn("MongoDB", self.start(at, source))

    def test_what_a_request_brought_can_be_brought_again(self):
        self.rule("rounding", "Money is rounded once, when the invoice is issued.", "decision", reason="Two roundings lost cents.")
        at = ("s-2", "claude")
        self.start(at)
        self.assertIn("lost cents", self.ask("Round the money of each line", at))
        self.assertNotIn("lost cents", self.ask("Round the money of the totals", at))
        self.start(at, "compact")
        self.assertIn("lost cents", self.ask("Round the money of each line", at))

    def test_the_open_work_goes_on_with_what_was_agreed(self):
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        self.edit("tests/test_notes.py", "import notes\n", yes=True)
        self.assertNotIn("AC-001", self.start(source="resume"))
        text = self.start(source="compact")
        for said in ("The same work goes on", "Let people search their notes", "AC-001: search returns the notes that contain the text", "AC-002"):
            self.assertIn(said, text)
        self.assertNotIn("Approvals did not carry over", text)
        self.assertLessEqual(given.size(text), given.TAKEN)
        self.assertNotIn("The same work goes on", self.start(source="clear"))  # they wanted to begin again

    def test_what_was_decided_about_the_open_work_comes_back_too(self):
        self.rule("queue", "The queue of reminders lives in MongoDB.", "decision", reason="Redis was one more thing to run.")
        self.prompt("Hola\n\nSend the reminders through a Redis queue")
        self.assertIsNone(self.edit("queue.py", "x = 1\n"))
        text = self.start(source="compact")
        self.assertIn("one more thing to run", text)
        self.assertNotIn("Open tasks", text)  # it is not another one to go on with

    def test_nothing_goes_on_without_a_work(self):
        self.assertNotIn("goes on", self.start(source="compact"))


class WithWorkOpen(Told):
    def setUp(self):
        super().setUp()
        self.rule("queue", "The queue of reminders lives in MongoDB.", "decision", reason="Redis was one more thing to run.")
        self.prompt("Correct the title")
        self.assertIsNone(self.edit("README.md", "# My notes\n"))

    def test_another_request_brings_what_was_decided_about_it(self):
        text = self.ask("Send the reminders with a Redis queue")
        self.assertIn("one more thing to run", text)
        self.assertIn("mem:queue", text)

    def test_an_answer_or_a_go_on_brings_nothing(self):
        for said in ("yes", "sí, adelante", "ok", "go on", "Hola", "gracias"):
            self.assertNotIn("mem:queue", self.ask(said), said)


    def test_what_they_changed_meanwhile_is_told_as_it_is_now(self):
        """A person edits a record, or a pull brings it, between two messages: with work open nothing had read it again."""
        path = self.root / ".atipspec/memory/queue.json"
        for name, change in (("changed", lambda one: {**one, "text": "The queue of reminders lives in Redis."}), ("retired", lambda one: {**one, "state": "superseded"})):
            with self.subTest(name):
                self.rule("queue", "The queue of reminders lives in MongoDB.", "decision")
                at = (f"s-{name}", "claude")
                self.start(at)
                self.ask("Correct the title", at)
                self.writes(f"{name}.md", f"# {name}\n", at)
                path.write_text(json.dumps(change(json.loads(path.read_text(encoding="utf-8")))), encoding="utf-8")
                text = self.ask("Send the reminders through the queue", at)
                self.assertNotIn("lives in MongoDB", text)
                self.assertEqual("lives in Redis" in text, name == "changed")


    def test_what_they_ask_is_kept_when_the_project_cannot_be_read(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.rule("queue", "The queue of reminders lives in MongoDB.", "decision")
                self.start(at)
                self.ask("Correct the title", at)
                self.writes(f"{at[1]}.md", "# x\n", at)
                ignored = self.root / ".gitignore"
                before = ignored.read_text(encoding="utf-8") if ignored.exists() else ""
                ignored.write_text(before + "\n*.json\n", encoding="utf-8")
                self.ask("Send the reminders by mail and not by phone", at)
                ignored.write_text(before, encoding="utf-8")
                self.assertIn("by mail and not by phone", self.start(at, "compact"))


class AboutWhatIsAsked(Told):
    def setUp(self):
        super().setUp()
        self.rule("queue", "The queue of reminders lives in MongoDB.", "decision", reason="Redis was one more thing to run.")
        self.rule("dates", "Dates are kept in UTC and shown in the hour of the library.", "decision", reason="Two servers disagreed.")
        self.rule("reservas", "Una reserva se guarda tres días en el mostrador.", "business_rule")

    def at(self):
        return (f"s-{self.turn()}", "claude")

    def test_a_greeting_first_does_not_hide_the_request(self):
        self.assertIn("mem:queue", self.ask("Hola\n\nQuiero una cola de Redis para los avisos", self.at()))

    def test_common_words_bring_nothing(self):
        for said in ("Make the button blue", "Pon el botón azul", "Fix the typo in the readme", "Muda a cor do botão"):
            self.assertEqual(self.ask(said, self.at()), "", said)

    def test_a_word_is_found_in_its_other_forms(self):
        self.assertIn("mem:reservas", self.ask("Que las reservas caduquen antes", self.at()))

    def test_a_request_brings_a_few_things_and_each_one_with_its_beginning(self):
        for n in range(20):
            self.rule(f"invoice-{n}", f"Invoice rule number {n}. " + "It says a lot about invoices. " * 40, "decision")
        text = self.ask("Change how invoices are numbered", self.at())
        self.assertLessEqual(text.count("[mem:invoice-"), 8)
        self.assertLessEqual(given.size(text), 5000)  # they share the room


    def test_what_was_cut_is_told_whole_with_the_first_edit(self):
        """A small text that a request cuts is not told as whole: its end may be the exception."""
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.rule("loans", "The loans of books are for three weeks. " + "They are counted from the day that the book leaves. " * 78
                          + "Except the loans between libraries: they have no end.", "decision")
                self.start(at)
                text = self.ask("Send a notice when the loans end", at)
                self.assertIn("three weeks", text)
                self.assertIn("(whole: .atipspec/memory/loans.json)", text)
                self.assertNotIn("three weeks", self.ask("Send a notice when the loans begin", at))  # not twice by how it begins
                self.assertIn("Except the loans between libraries", self.writes(f"loans_{at[1]}.py", "x = 1\n", at))

    def test_one_thing_is_told_whole_and_several_share_the_room(self):
        self.rule("loans", "The loans of books are for three weeks. " + "They are counted from the day that the book leaves. " * 20 + "Except between libraries.", "decision")
        self.assertIn("Except between libraries", self.ask("Send a notice when the loans end"))

    def test_a_page_that_never_fits_is_told_by_how_it_begins(self):
        self.write(".atipspec/specs/loans.md", "---\ncapability: loans\n---\n\n# Loans of books\n\n## Goal\n\nReaders take books home.\n\n## Requirements\n\n### REQ-001: Loans\n\n"
                   + "\n".join(f"- AC-{n:03} [manual]: the loan number {n} of a reader ends when the reader takes it back to the desk, and it is told by mail" for n in range(1, 73)) + "\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "page")
        self.command("index")
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.start(at)
                self.ask("hola", at)
                self.ask("Change how long the loans of books last", at)
                with connect(self.ws) as db, transaction(db, write=True):
                    lifecycle.tracking.known(db, at[1], at[0], "x")
                    db.execute("UPDATE agents SET delivered=NULL WHERE session=?", (at[0],))
                text = self.writes(f"loans_{at[1]}.py", "x = 1\n", at)
                self.assertIn("Readers take books home", text)
                self.assertIn("(whole: .atipspec/specs/loans.md)", text)
                self.assertLessEqual(given.size(text), given.TAKEN)

    def test_a_short_plural_finds_its_singular(self):
        self.rule("roles", "A role is never changed by the one who has it.", "decision")
        self.rule("dates", "Una cita se avisa el día antes por correo.", "decision")
        self.assertIn("never changed", self.ask("Change the roles of the staff"))
        self.assertIn("se avisa", self.ask("Quiero que las citas se avisen por teléfono"))

    def test_a_paste_does_not_hide_what_they_ask(self):
        self.rule("rounding", "Money is rounded once, when the invoice is issued.", "decision")
        for n in range(16):
            self.rule(f"mail-{n}", f"The office mail {n} about parcels and couriers goes to the warehouse.", "decision")
        text = self.ask("Round the money of each line\n\n> " + "The office mail about parcels and couriers did not reach the warehouse. " * 6)
        self.assertIn("rounded once", text)


class WhoDecided(Told):
    def write_decision(self):
        path = self.root / ".atipspec/decisions/DEC-001-redis.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DECISION, encoding="utf-8", newline="\n")
        self.command("index")

    def test_a_page_that_says_accepted_is_no_yes_of_a_person(self):
        self.write_decision()
        text = self.ask("Send the reminders through a queue", ("s-9", "claude"))
        self.assertIn("lives in Redis", text)
        self.assertIn("no yes of a person to it is on record", text)
        self.assertNotIn("approved by a person", text)

    def test_what_is_in_force_in_the_memory_still_needs_one(self):
        self.rule("queue", "The queue of reminders lives in MongoDB.", "decision")
        text = self.ask("Send the reminders through a queue", ("s-9", "claude"))
        self.assertIn("Current decisions apply", text)
        self.assertIn("approved by a person", text)
        self.assertNotIn("no yes of a person", text)


class GuidedDecisions(ProjectCase):
    def test_one_accepted_with_the_contract_has_the_yes_of_a_person_and_loses_it_when_it_changes(self):
        ws = Workspace.initialize(self.root)
        key = "legacy:root:decisions:DEC-001-stack"
        path = self.root / ".atipspec/decisions/DEC-001-stack.md"
        path.write_text(DECISION.replace("affects: []", "affects: [contract]").replace("Queues use Redis", "Stack"), encoding="utf-8", newline="\n")
        self.assertFalse(given.decided(ws, key, "observed"))
        code, out, err = self.accept_contract()
        self.assertEqual(code, 0, out + err)
        self.assertTrue(given.decided(ws, key, "observed"))
        self.assertFalse(given.decided(ws, "legacy:root:decisions:DEC-002-other", "observed"))
        path.write_text(path.read_text(encoding="utf-8").replace("lives in Redis", "lives in Kafka"), encoding="utf-8", newline="\n")
        self.assertFalse(given.decided(ws, key, "observed"))


class ADraftIsAProposal(Told):
    DRAFT = NOTES.replace("- AC-002: an empty text returns nothing", "- AC-002: an empty text returns every note")

    def draft(self, text):
        path = self.root / ".atipspec/drafts/notes.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        self.command("index")

    def test_nobody_is_told_that_it_is_the_specification(self):
        self.draft(NOTES)
        text = self.ask("Search the notes by text", ("other", "codex"))
        self.assertIn("Proposed in .atipspec/drafts/notes.md by another work. Nobody accepted it", text)
        self.assertNotIn("Specification .atipspec/specs/notes.md", text)

    def test_what_was_accepted_is_still_told(self):
        self.committed(SPEC, NOTES)
        self.draft(self.DRAFT)
        text = self.ask("Search the notes by text", ("other", "codex"))
        accepted, _, proposed = text.partition("Proposed in .atipspec/drafts/notes.md")
        self.assertIn("Specification .atipspec/specs/notes.md:", accepted)
        self.assertIn("an empty text returns nothing", accepted)
        self.assertNotIn("returns every note", accepted)
        self.assertTrue(proposed)

    def test_a_search_says_it_too(self):
        self.draft(NOTES)
        code, text = self.agent("search", "contain the text")
        self.assertEqual(code, 0)
        self.assertIn("(a draft: nobody accepted it)", text)
        (self.root / ".atipspec/drafts/notes.md").unlink()
        self.committed(SPEC, NOTES)
        self.assertNotIn("a draft", self.agent("search", "contain the text")[1])

    def test_a_search_says_what_was_accepted_as_that(self):
        """A draft of the page waits, and most of what it says is in force: only what is not so is said to be a draft."""
        page = SPEC_WITH.format("The pharmacist collects it", "- AC-001: it is signed\n- AC-002: a receipt is given")
        self.write(".atipspec/specs/orders.md", page)
        self.git("add", "-A")
        self.git("commit", "-qm", "page")
        for name, draft, only in (("one more", page + "\n### REQ-002: The courier collects it\n\n- AC-003: they show a card\n", ("REQ-002",)),
                                  ("a criterion less", page.replace("\n- AC-002: a receipt is given", ""), ("REQ-001",)), ("a shorter one", page.replace("a receipt is given", "a receipt"), ("REQ-001",))):
            with self.subTest(name):
                self.write(".atipspec/drafts/orders.md", draft)
                self.command("index")
                code, text = self.cli_as(("search", "collects"), person=True)
                self.assertEqual(code, 0, text)
                found = {line.split("#")[1][:7]: "nobody accepted it" in line for line in text.splitlines() if "#REQ-" in line}
                self.assertEqual({key for key, draft in found.items() if draft}, set(only), text)
                self.assertIn("REQ-001", found)

    def test_the_check_of_a_pipeline_reads_what_was_accepted(self):
        """On the machine of who writes it, a draft that takes out what nobody proved turned the answer from 2 to 0."""
        self.committed(SPEC, NOTES)
        self.committed("tests/test_notes.py", TESTS)
        report = ".atipspec/tmp/junit.xml"
        (self.root / report).parent.mkdir(parents=True, exist_ok=True)
        (self.root / report).write_text("<testsuite><testcase classname='tests.test_notes.Notes' name='test_finds'/></testsuite>", encoding="utf-8")
        without = self.agent("verify", "--report", report)
        self.assertEqual(without[0], 2)
        self.draft("".join(line for line in NOTES.splitlines(True) if "AC-002" not in line and "test_empty" not in line))
        with_it = self.agent("verify", "--report", report)
        self.assertEqual(with_it[0], 2)
        self.assertIn("1 of 2 criteria proven", with_it[1])

    def test_a_page_that_is_only_a_draft_is_no_specification_to_prove(self):
        self.draft(NOTES)
        report = passing(self.root)
        self.assertIn("there are no specifications here to prove", self.agent("verify", "--report", report)[1])

    def test_context_says_the_same(self):
        self.committed(SPEC, NOTES)
        self.draft(self.DRAFT)
        packet = self.command("context", goal="search notes")
        states = {s["owner"]: s["state"] for s in packet["sources"]}
        self.assertEqual(states["file:root:.atipspec/drafts/notes.md"], "proposed, nobody accepted it")
        self.assertIn("file:root:.atipspec/specs/notes.md", states)


class ManyRules(Told):
    LONG = "Money is kept in whole cents and never as decimals, in every table of the system, and it is shown with two decimals. Rule {0}. " + "It holds for all. " * 5

    def many(self, count):
        for n in range(count):
            remember(self.ws, {"id": f"r{n:02}", "kind": "constraint", "state": "current", "scope": "workspace", "text": self.LONG.format(n), "links": []})
        self.command("index")

    def test_the_work_goes_on_and_each_rule_is_said_by_how_it_begins(self):
        self.many(60)
        for at in (("m-1", "claude"), ("m-2", "codex")):
            with self.subTest(at[1]):
                text = self.start(at)
                self.assertLessEqual(given.size(text), given.TAKEN)
                self.assertEqual(sum(f"- mem:r{n:02}:" in text for n in range(60)), 60)
                self.assertIn("Too many rules to say each one whole", text)
                self.ask("Correct the title", at)
                self.assertIsNone(self.edit("README.md", f"# Notes of {at[1]}\n", *at))
                self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)

    def test_those_that_do_not_fit_are_counted_and_not_taken_as_told(self):
        self.many(300)
        text = self.start(("m-3", "claude"))
        said = sum(f"- mem:r{n:02}:" in text for n in range(300))
        self.assertIn(f"+{300 - said} more are not said here", text)
        self.assertLessEqual(given.size(text), given.TAKEN)
        with connect(self.ws) as db:
            kept = json.loads(db.execute("SELECT delivered FROM agents WHERE session='m-3'").fetchone()[0])
        self.assertEqual(len(kept), said)

    def test_a_rule_left_out_for_want_of_room_is_counted_too(self):
        self.many(6)
        with connect(self.ws) as db, transaction(db, write=True):
            packet = context(db, self.ws, "Workspace constraints", minimal=True)
            self.assertTrue(packet["mandatory_complete"])
            keys, text = lifecycle._fresh(db, "claude", "m-5", packet, kinds=None, room=1200)
        self.assertTrue(0 < len(keys) < 6)
        self.assertIn(f"+{6 - len(keys)} more are not said here", text)
        self.assertLessEqual(given.size(text), 1200)

    def test_a_budget_of_ones_own_still_gets_them_whole_or_nothing(self):
        self.many(3)
        packet = self.command("context", goal="money", budget=20)
        self.assertEqual((packet["mandatory_complete"], packet["text"], packet["shortened"]), (False, "", None))

    def test_a_higher_limit_never_goes_over_what_a_client_takes(self):
        config = json.loads((self.root / ".atipspec/workspace.json").read_text(encoding="utf-8"))
        (self.root / ".atipspec/workspace.json").write_text(json.dumps({**config, "tokens": 50000}), encoding="utf-8")
        self.many(60)
        self.assertLessEqual(given.size(self.start(("m-4", "claude"))), given.TAKEN)


    def test_the_end_of_a_rule_goes_only_when_there_is_no_room_for_it(self):
        for n in range(17):
            self.rule(f"r-{n:02}", f"Rule {n}. " + "Each amount is kept in cents and shown with two decimals. " * 7 + f"Except in report {n}.")
        text = self.start(("m-5", "claude"))
        self.assertEqual([n for n in range(17) if f"Except in report {n}." not in text], [])

    def test_one_that_is_only_proposed_says_it_when_it_is_shortened(self):
        for n in range(45):
            self.rule(f"r-{n:02}", f"Rule {n}. " + "Each amount is kept in cents and shown with two decimals. " * 4)
        self.prompt("Correct the title")
        self.edit("README.md", "# y\n")
        self.writes(".atipspec/memory/cache.json", json.dumps({"id": "cache", "kind": "constraint", "state": "current", "scope": "workspace", "text": "Redis keeps the queue.", "links": []}))
        self.assertRegex(self.start(("m-6", "claude")), r"cache: \(proposed by task \w+, not decided\) Redis keeps")


class TheReviewerKnowsWhatWasDecided(Told):
    def packet(self, security=False):
        code, text = self.agent("review", "--task", *(["--security"] if security else []))
        self.assertEqual(code, 0, text)
        return max((self.root / ".atipspec/tmp").glob("review*.md"), key=lambda path: path.stat().st_mtime_ns).read_text(encoding="utf-8")

    def test_the_rules_and_the_decisions_are_in_its_packet(self):
        self.rule()
        self.rule("queue", "The queue of reminders lives in MongoDB.", "decision", reason="Redis was one more thing to run.")
        WhoDecided.write_decision(self)
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        self.edit("notes.py", "import redis\n", yes=True)
        text = self.packet()
        self.assertIn("## What is decided in this project", text)
        self.assertIn("Report as a finding whatever the change does against one of these", text)
        self.assertIn("No other database, cache or queue. (.atipspec/memory/data.json)", text)
        self.assertIn("one more thing to run", text)
        self.assertRegex(text, r"lives in Redis\. \(\.atipspec/decisions/DEC-001-redis\.md; no yes of a person is on record\)")

    def test_only_what_is_decided_and_in_force_here(self):
        self.rule("store", "The queue of reminders lives in a file.", "decision")
        self.rule("queue", "The queue of reminders lives in MongoDB.", "decision", links=[{"type": "supersedes", "to": "mem:store"}])
        for name in ("shop", "bank"):
            (self.root / name / ".atipspec/decisions").mkdir(parents=True)
            self.ws = self.ws.register(name, name, [], [], False, False)
            (self.root / name / ".atipspec/decisions/DEC-001-redis.md").write_text(DECISION.replace("Redis", f"Redis of the {name}"), encoding="utf-8")
        self.command("index")
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        self.edit("shop/notes.py", "import redis\n", yes=True)
        self.writes(".atipspec/memory/cache.json", json.dumps({"id": "cache", "kind": "decision", "state": "current", "scope": "workspace", "text": "Redis keeps the queue.", "links": []}))
        text = self.packet()
        text = text[text.index("## What is decided"):]
        self.assertIn("lives in MongoDB. (root:.atipspec/memory/queue.json)", text)
        self.assertNotIn("lives in a file", text)  # another one took its place
        self.assertIn("Redis of the shop. (shop:.atipspec/decisions/DEC-001-redis.md; no yes of a person is on record)", text)
        self.assertNotIn("Redis of the bank", text)
        self.assertIn("Redis keeps the queue. (root:.atipspec/memory/cache.json; written by a work that is still open)", text)

    def test_a_proposal_takes_the_place_of_nothing(self):
        self.rule("queue", "The queue of reminders lives in MongoDB.", "decision")
        self.ask("Send the reminders faster")
        self.writes("queue.py", "import redis\n")
        self.writes(".atipspec/memory/cache.json", json.dumps({"id": "cache", "kind": "decision", "state": "current", "scope": "workspace", "text": "Redis keeps the queue.",
                                                              "links": [{"type": "supersedes", "to": "mem:queue"}]}))
        text = self.packet()
        self.assertIn("lives in MongoDB. (.atipspec/memory/queue.json)", text)
        self.assertIn("written by a work that is still open", text)
        self.assertIn("lives in MongoDB", self.ask("Make the queue of reminders faster", ("s-other", "claude")))

    def test_a_rule_that_they_allowed_is_told_as_what_this_work_wrote(self):
        """It may say something else now, so nobody is told that it is decided, nor that it is not."""
        self.rule()
        self.prompt("From now on the queue can live in Redis")
        path = ".atipspec/memory/data.json"
        self.edit(path, json.dumps({**json.loads((self.root / path).read_text(encoding="utf-8")), "text": MONGO + " The queue lives in Redis."}), yes=True)
        self.assertIn("The queue lives in Redis. (.atipspec/memory/data.json; written by a work that is still open)", self.packet())

    def test_a_project_without_decisions_says_nothing(self):
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        self.edit("notes.py", "x = 1\n", yes=True)
        self.assertNotIn("What is decided", self.packet())


class Words(unittest.TestCase):
    def test_a_cut_text_says_so_and_ends_at_a_line(self):
        text = "\n".join(f"línea {n}" for n in range(4000))
        for client, counts in (("codex", given.size), ("claude", len)):
            with self.subTest(client):
                cut = given.fit(text, client)
                self.assertLessEqual(counts(cut), given.TAKEN)
                self.assertGreater(counts(cut), given.TAKEN - 200)
                *_, last, note, end = cut.split("\n")
                self.assertIn("[CUT", note)
                self.assertRegex(last, r"^línea \d+$")
                self.assertEqual(end, "línea 3999")  # what is asked at the end is still there
                self.assertEqual(given.fit("short", client), "short")
        self.assertEqual(given.fit("字" * 5000, "claude"), "字" * 5000)  # it counts characters, and there they fit
        self.assertIn("[CUT", given.fit("字" * 5000, "codex"))

    def test_what_says_something(self):
        self.assertFalse(given.about("Hola, buenos días. ¿Puedes cambiar esto?"))
        self.assertTrue(given.about("Hola\nuna cola de Redis"))
        self.assertEqual(given.telling("Las reservas de la Reserva"), ["reserv", "reser"])


if __name__ == "__main__":
    unittest.main()
