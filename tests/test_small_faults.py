"""What 1.0.0 leaves in a project, opened with the code of now, and four small faults of it: a note that went to the criterion of
another page, a check that did not say why it was partial, a file of AtipSpec taken for a contract, and prose taken for a secret."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from atipspec import delivery
from atipspec.cli import main
from atipspec.harness import dashboard, looked, specs, store, tracking, words
from atipspec.harness.service import execute
from tests import test_criteria_in_ci, test_daily_flow
from tests.helpers import passing
from tests.test_chat_decisions import PNG
from tests.test_criteria_in_ci import case, page
from tests.test_saved_projects import DAILY, Saved

RESERVE = "file:root:.atipspec/specs/reserve.md"
API = 'openapi: 3.0.3\ninfo: {title: Fees, version: "1"}\npaths:\n  /fees:\n    get:\n      operationId: listFees\n      responses: {"200": {description: ok}}\n'
WITHOUT_YAML = {"yaml": None}  # as where PyYAML is not installed
SEEN = """---
capability: {capability}
---
# {name}
## Goal
People see their {name}.
## Out of scope
Nothing else.
## Where it fits
`{name}.py`.
## Risks
None.
## Requirements
### REQ-001: See it
{criteria}
"""
PICTURE = ".atipspec/tmp/phone.png"


class WhatPeopleOfTheStableOneHave(Saved):
    """A decision in its own page, a constraint and a draft that nobody answered yet: scripts/save_project.py leaves them since 1.0.0."""

    def each(self):
        found = 0
        for name in DAILY:
            root = self.open(name)
            if (root / ".atipspec/drafts/reserve.md").is_file():  # the ones that were saved before have none of this
                found += 1
                yield root
            self.doCleanups()
        self.assertTrue(found)

    def agent(self, session, *argv, yes=False):
        """The assistant runs a command of AtipSpec. ``yes``: the client asks the person, and they let it run."""
        self.calls = getattr(self, "calls", 0) + 1
        call = {"tool_name": "Bash", "tool_input": {"command": " ".join(["atipspec", *argv])}, "tool_use_id": f"toolu_mine_{self.calls}"}
        decision = self.hook("PreToolUse", session, **call).get("hookSpecificOutput", {})
        self.assertEqual(decision.get("permissionDecision"), "ask" if yes else None, decision)
        out = io.StringIO()
        with contextlib.chdir(self.root), patch.dict(os.environ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            for name in [name for name in os.environ if name.startswith(("CLAUDE", "CODEX", "AI_AGENT"))]:
                del os.environ[name]
            os.environ["CLAUDE_CODE_SESSION_ID"] = session
            code = main(list(argv))
        self.hook("PostToolUse", session, **call, tool_response=out.getvalue())
        return decision.get("permissionDecisionReason", ""), code, out.getvalue()

    def test_they_are_as_they_were_and_are_read(self):
        for root in self.each():
            theirs = [path for folder in ("decisions", "memory", "drafts", "specs") for path in sorted((root / ".atipspec" / folder).iterdir())]
            before = {path: path.read_bytes() for path in theirs}
            self.init()
            self.assertEqual(execute(self.ws, "index")["issues"], [])
            self.assertIn("decision  .atipspec/decisions/DEC-001-whole-euros.md  Whole euros", self.cli("search", "Whole euros")[1])
            packet = execute(self.ws, "context", goal="Write the log of payments")
            self.assertIn("No name of a person goes into a log.", packet["text"])
            self.assertIn("mem:names", packet["sections"]["mandatory"])
            self.assertIn("whole number of euros", execute(self.ws, "context", goal="The whole euros of a fee")["text"])
            self.assertEqual({path: path.read_bytes() for path in theirs}, before)

    def test_the_draft_still_waits_and_their_yes_saves_it(self):
        for root in self.each():
            draft, page = root / ".atipspec/drafts/reserve.md", root / ".atipspec/specs/reserve.md"
            said = draft.read_bytes()
            self.init()
            task, = [t for t in execute(self.ws, "tasks") if RESERVE in execute(self.ws, "show", key=t["id"])["files"]]
            self.assertIn("agree", self.cli("task", "show", task["id"])[1])
            self.assertFalse(page.exists())
            asked, code, text = self.agent("two", "approve", task["id"], yes=True)
            self.assertIn("keep it for the first one", asked)  # they read what it says before they answer
            self.assertEqual(code, 0, text)
            self.assertEqual((page.read_bytes(), draft.exists()), (said, False))
            decision = next(d for d in execute(self.ws, "approvals") if d["task_id"] == task["id"])
            self.assertEqual(decision["decision"], "approved")


class Works(test_daily_flow.Daily):
    """The daily work, without its own tests."""


for inherited in [name for name in dir(test_daily_flow.Daily) if name.startswith("test_")]:
    setattr(Works, inherited, None)


class TheCriterionThatANoteNames(Works):
    """`atipspec finish --checked`: what the assistant says that it saw is kept for the criterion that it names, and for no other."""

    def pages(self, fees=("AC-001",), queue=("AC-001",), proven=(), capability="fees"):
        """One work with two pages, that a person agreed. ``proven``: the criteria of the queue that a test proves."""
        self.prompt("Let people see their fees and the queue")
        for name, ids in (("fees", fees), ("queue", queue)):
            criteria = "\n".join(f"- {ac}{'' if name == 'queue' and ac in proven else ' [manual]'}: at 360 px wide, each row of {name} fits\n  - Code: {name}.py"
                                 + f"\n  - Test: tests/test_{name}.py::test_it" * (name == "queue" and ac in proven) for ac in ids)
            self.assertIsNone(self.edit(f".atipspec/specs/{name}.md", SEEN.format(name=name, criteria=criteria, capability=capability if name == "fees" else name)))
        self.edit("fees.py", "A = 1\n", yes=True)
        self.assertIsNone(self.edit("queue.py", "A = 1\n"))

    def kept(self, note):
        """What is kept of each page once the work is checked with this note, and what is said."""
        text, note = self.agent("finish", "--checked", note)[1], " ".join(note.split())
        with store.connect(self.ws) as db:
            body = json.loads(db.execute("SELECT body FROM tasks ORDER BY rowid DESC").fetchone()[0])
        return {ref.rpartition("/")[2]: sorted(ac for ac, one in its.items() if " ".join(one["how"].split()) == note) for ref, its in (body.get("_looked") or {}).items()
                if any(" ".join(one["how"].split()) == note for one in its.values())}, text

    def test_the_same_one_in_two_pages_is_of_the_page_that_it_says(self):
        self.pages(fees=("AC-001", "AC-002"), capability="money")
        for note, kept in (
            ("AC-001 of fees: each row fits", {"fees.md": ["AC-001"]}),
            ("I opened fees.md at 360 px. AC-001 fits", {"fees.md": ["AC-001"]}),  # by its file, in another sentence
            ("AC-001 of money: each row fits", {"fees.md": ["AC-001"]}),  # by its capability
            ("AC-001 of fees.md: each row fits, with the queue below", {"fees.md": ["AC-001"]}),  # the file goes before a common word
            ("AC-001 (fees.md) and AC-001 (queue.md) fit at 360 px", {"fees.md": ["AC-001"], "queue.md": ["AC-001"]}),
            ("fees.md: AC-001 fits\nqueue.md: it is not there yet", {"fees.md": ["AC-001"]}),
            ("ac-001 of .atipspec/specs/queue.md fits", {"queue.md": ["AC-001"]}),
            ("AC-001 of fees fits; AC-001 of queue fits too", {"fees.md": ["AC-001"], "queue.md": ["AC-001"]}),
            ("AC-002 fits at 360 px in the queue", {"fees.md": ["AC-002"]}),  # only one page has it
            ("Chrome at 360 px: each row of fees fits", {"fees.md": ["AC-001", "AC-002"], "queue.md": ["AC-001"]}),  # it names none
        ):
            with self.subTest(note):
                self.assertEqual(self.kept(note)[0], kept)

    def test_two_of_them_in_a_sentence_each_with_its_page(self):
        self.pages(fees=("AC-001", "AC-002"), queue=("AC-001", "AC-002"))
        both = {"fees.md": ["AC-001"], "queue.md": ["AC-001"]}
        for note, kept in (
            ("AC-001 of fees.md fits, AC-002 of queue.md fits", {"fees.md": ["AC-001"], "queue.md": ["AC-002"]}),
            ("AC-001 de fees.md cabe y AC-002 de queue.md cabe", {"fees.md": ["AC-001"], "queue.md": ["AC-002"]}),
            ("AC-001 and AC-002 of fees.md fit", {"fees.md": ["AC-001", "AC-002"]}),
            ("AC-001 and AC-002 of fees.md fit, and AC-002 of queue.md shows the turn", {"fees.md": ["AC-001", "AC-002"], "queue.md": ["AC-002"]}),
            ("AC-001, AC-002 (fees.md), AC-002 (queue.md): caben a 360 px", {"fees.md": ["AC-001", "AC-002"], "queue.md": ["AC-002"]}),
            ("AC-001 fits in both pages", both), ("AC-001 cabe en ambas", both), ("AC-001 cabe nas duas páginas", both),
            ("AC-001 fits in both widths", {}), ("AC-001 em ambas as páginas: cada linha cabe", both),
            ("queue.md\nAC-001: fits\nAC-002: fits\n\nfees.md\nAC-001: the total is right", {"fees.md": ["AC-001"], "queue.md": ["AC-001", "AC-002"]}),
            ("queue.md: AC-001 fits at 360 px. AC-002 fits too. fees.md: AC-001 shows the total.", {"fees.md": ["AC-001"], "queue.md": ["AC-001", "AC-002"]}),
            ("queue.md: AC-001 and AC-002 fit at 360 px, fees.md: AC-001 shows the total", {"fees.md": ["AC-001"], "queue.md": ["AC-001", "AC-002"]}),
        ):
            with self.subTest(note):
                self.assertEqual(self.kept(note)[0], kept)

    def test_when_it_does_not_say_of_which_page_nothing_is_kept_and_it_says_how(self):
        self.pages(fees=("AC-001", "AC-002"))
        for note in ("AC-001 fits at 360 px", "AC-001 and AC-002 fit at 360 px", "AC-001 of fees and of queue fits", "AC-001 as in fees.py fits",
                     "AC-001 fits at 360 px. I waited for the queue to load"):  # a common word in another sentence says nothing of it
            with self.subTest(note):
                kept, text = self.kept(note)
                self.assertEqual(kept, {})
                self.assertIn("AC-001 is in fees.md and in queue.md", text)
                self.assertIn('AC-001 of fees.md: what you saw', text)

    def test_the_one_that_a_test_proves_takes_no_note_and_gives_it_to_no_other(self):
        self.pages(proven=("AC-001",))
        self.assertEqual(self.kept("AC-001 fits at 360 px")[0], {"fees.md": ["AC-001"]})  # nobody has to look at the other one
        for note in ("AC-001: Chrome at 360 px, each row fits, also with the queue full", "AC-001 con la queue llena: cada fila cabe",  # a common word
                     "AC-001 fits at 360 px. queue.md needs no look: its tests pass", "AC-001 cabe a 360 px. Lo de queue.md lo demuestra una prueba"):
            with self.subTest(note):
                self.assertEqual(self.kept(note)[0], {"fees.md": ["AC-001"]})
        for note in ("AC-001 of queue fits at 360 px", "AC-001 de la queue cabe", "AC-001 of queue.md fits"):
            self.assertEqual(self.kept(note)[0], {})

    def test_an_id_with_the_name_of_its_capability(self):
        self.pages(fees=("AC-SHOP-001", "AC-SHOP-002"), queue=("AC-QUEUE-7KQ2M-001",))
        self.assertEqual(self.kept("AC-SHOP-001 fits at 360 px")[0], {"fees.md": ["AC-SHOP-001"]})
        self.assertEqual(self.kept("AC-QUEUE-7KQ2M-001 fits at 360 px")[0], {"queue.md": ["AC-QUEUE-7KQ2M-001"]})

    def test_what_else_it_names_does_not_stop_it(self):
        """A picture with the ID in its name, a criterion that is gone or the number of a ticket: the end of a work is not for that."""
        self.pages(fees=("AC-001",), queue=("AC-002",))
        for note in ("AC-001-360.png: at 360 px each row fits", "AC-001 fits, and what AC-009 asked for is not there any more", "AC-001 fits, as AC-3 of the ticket says",
                     "AC-001 fits, the same list as in late.md"):
            with self.subTest(note):
                kept, text = self.kept(note)
                self.assertEqual(kept, {"fees.md": ["AC-001"]}, text)
        kept, text = self.kept("AC-009 fits at 360 px")
        self.assertEqual(kept, {})
        self.assertIn("AC-001", text)  # what is still to be looked at is told, as always

    def look(self, *note, key=()):
        path = self.root / PICTURE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(PNG)
        os.utime(path, (time.time() + 1, time.time() + 1))
        return self.agent("finish", *key, "--report", passing(self.root), *(("--checked", *note, "--evidence", PICTURE) if note else ()))

    def test_what_is_looked_at_again_is_of_the_page_that_it_says(self):
        """A later work changes what both pages show, and the assistant, that they left it to, looks at one of them."""
        self.assertEqual(self.cli_as(("looks", "assistant", "--with", "Chrome"), person=True)[0], 0)
        self.pages()
        self.review()
        code, text = self.look("AC-001 of fees fits. AC-001 of queue fits")
        self.assertEqual(code, 0, text)
        first = self.current()["id"]
        self.prompt("Change the colour of both")
        for name in ("fees", "queue"):
            self.assertIsNone(self.edit(f"{name}.py", "A = 2\n"))
        self.review()
        code, text = self.look("AC-001 fits")
        self.assertNotEqual(code, 0)
        self.assertIn("AC-001 is in fees.md and in queue.md", text)
        code, text = self.look("AC-001 of fees.md fits")
        self.assertEqual(code, 0, text)
        self.assertIn("Looked at before this change  AC-001", text)  # that of the queue
        with store.connect(self.ws) as db:
            its = {ref.rpartition("/")[2]: one["AC-001"]["how"] for ref, one in store.get(db, looked.KEY).items()}
        self.assertEqual(its, {"fees.md": "AC-001 of fees.md fits", "queue.md": "AC-001 of fees fits. AC-001 of queue fits"})
        # And of a work that ended.
        code, text = self.look("AC-001 fits", key=(first,))
        self.assertIn("AC-001 is in fees.md and in queue.md", text)
        code, text = self.look("AC-001 of queue fits", key=(first,))
        self.assertEqual(code, 0, text)
        with store.connect(self.ws) as db:
            self.assertEqual(looked.outdated(db, self.ws, tracking.footprint(db), ["file:root:fees.py", "file:root:queue.py"]), ([], []))

    def test_a_note_about_one_thing_does_not_stop_the_end_for_another(self):
        """What it says of its own page says nothing of an earlier look that this change made old: that is told, and not lost."""
        self.assertEqual(self.cli_as(("looks", "assistant", "--with", "Chrome"), person=True)[0], 0)
        self.pages(fees=("AC-001", "AC-002"), queue=("AC-001",))
        self.review()
        self.assertEqual(self.look("Chrome at 360 px: each row fits")[0], 0)
        self.prompt("Change the colour of the fees")
        self.assertIsNone(self.edit("fees.py", "A = 2\n"))
        self.review()
        code, text = self.look("AC-002 fits")
        self.assertEqual(code, 0, text)
        self.assertIn("Looked at before this change  AC-001", text)
        self.prompt("Let people see the late things")
        late = SEEN.format(name="late", capability="late", criteria="- AC-009 [manual]: at 360 px wide, each row fits\n  - Code: late.py")
        self.assertIsNone(self.edit(".atipspec/specs/late.md", late))
        self.edit("late.py", "A = 1\n", yes=True)
        self.assertIsNone(self.edit("fees.py", "A = 3\n"))
        self.review()
        code, text = self.look("AC-009 fits")
        self.assertEqual(code, 0, text)
        self.assertIn("Looked at before this change  AC-001, AC-002", text)

    def test_one_that_names_no_page_is_of_the_page_of_the_work(self):
        """Almost every page has an AC-001. A work with its own one also changes what two earlier pages show."""
        self.assertEqual(self.cli_as(("looks", "assistant", "--with", "Chrome"), person=True)[0], 0)
        self.pages()
        self.review()
        self.assertEqual(self.look("Chrome at 360 px: each row fits")[0], 0)
        self.prompt("Let people see the late things")
        late = SEEN.format(name="late", capability="late", criteria="- AC-001 [manual]: at 360 px wide, each row fits\n  - Code: late.py")
        self.assertIsNone(self.edit(".atipspec/specs/late.md", late))
        self.edit("late.py", "A = 1\n", yes=True)
        for name in ("fees", "queue"):
            self.assertIsNone(self.edit(f"{name}.py", "A = 2\n"))
        self.review()
        code, text = self.look("AC-001 fits")
        self.assertEqual(code, 0, text)
        self.assertIn("Looked at before this change  AC-001", text)
        with store.connect(self.ws) as db:
            its = {ref.rpartition("/")[2]: one["AC-001"]["how"] for ref, one in store.get(db, looked.KEY).items()}
        self.assertEqual({name: how for name, how in its.items() if how == "AC-001 fits"}, {"late.md": "AC-001 fits"})

    def test_two_repositories_with_a_page_of_the_same_name(self):
        for repo in ("api", "web"):
            self.write(f"{repo}/README.md", "x\n")
            for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
                subprocess.run(["git", "-c", "user.email=a@example.com", "-c", "user.name=a", *argv], cwd=self.root / repo, check=True)
            self.ws = self.ws.register(repo, repo, ["engineering"], [], False, False)
        self.command("index")
        self.prompt("Let people see their fees")
        for repo, capability in (("api", "fees"), ("web", "charges")):
            criteria = f"- AC-001 [manual]: at 360 px wide, each row of {repo} fits\n  - Code: fees.py"
            self.assertIsNone(self.edit(f"{repo}/.atipspec/specs/fees.md", SEEN.format(name=repo, capability=capability, criteria=criteria)))
        self.edit("api/fees.py", "A = 1\n", yes=True)
        self.assertIsNone(self.edit("web/fees.py", "A = 1\n"))
        self.assertIn("AC-001 is in api:fees.md and in web:fees.md", self.kept("AC-001 of fees fits at 360 px")[1])
        for named, repo in (("web:fees.md", "web"), ("api:fees.md", "api"), ("the charges", "web"), ("api/.atipspec/specs/fees.md", "api")):
            note = f"AC-001 of {named} fits at 360 px"
            self.kept(note)
            with store.connect(self.ws) as db:
                body = json.loads(db.execute("SELECT body FROM tasks").fetchone()[0])
            self.assertEqual([ref for ref, its in body["_looked"].items() if its["AC-001"]["how"] == note], [f"file:{repo}:.atipspec/specs/fees.md"])


class AnIdWithTheNameOfItsCapability(unittest.TestCase):
    def test_a_requirement_that_a_draft_leaves_out_is_told(self):
        links = "\n  - Test: tests/test_shop.py::test_it\n  - Code: shop.py"
        page = SEEN.format(name="shop", capability="shop", criteria=f"- AC-SHOP-001: a shop opens{links}").replace("REQ-001", "REQ-SHOP-001")
        more = f"### REQ-SHOP-002: Close it\n- AC-SHOP-002: a shop closes{links}\n"
        old, new = (delivery.living(text, "shop.md") for text in (page + more, page))
        self.assertEqual(specs._left_out(old, new), ["AC-SHOP-002", "REQ-SHOP-002"])
        moved = delivery.living(page + more.replace("REQ-SHOP-002", "REQ-SHOP-003").replace("AC-SHOP-002", "AC-SHOP-003"), "shop.md")
        self.assertEqual(specs._left_out(old, moved), [])  # only its number is another
        self.assertEqual(specs._plain("### REQ-SHOP-002: Close it"), "Close it")
        for lang, said in (("es", "REQ-SHOP-002 está escrito dos veces: dale otro número"), ("pt", "REQ-SHOP-002 está escrito duas vezes: dê outro número")):
            self.assertEqual(words.lacking("REQ-SHOP-002 is written twice", lang), said)


class WhyItIsPartial(test_criteria_in_ci.Pipeline):
    """`atipspec verify` in the log of a pipeline, that nobody reads with --json."""

    def verified(self, **files):
        self.commit({".atipspec/specs/fees.md": page(("AC-001", "tests/test_fees.py::test_fee")), **files})
        report = self.report(case())
        code, text = self.cli("--report", report)
        again, said = self.cli("--report", report, "--json")
        self.assertEqual(again, code)
        return code, text, json.loads(said)

    def test_a_contract_that_cannot_be_read_is_said(self):
        with patch.dict(sys.modules, WITHOUT_YAML):
            code, text, record = self.verified(**{"openapi.yaml": API})
        self.assertEqual((code, record["result"], record["failures"]), (2, "partial", []))
        reason, = record["limits"]
        self.assertIn("PyYAML", reason)
        self.assertEqual(text.splitlines(), ["partial  1 of 1 criteria proven by 1 reports, in 1 specifications", "Not checked (1)", f"  - {reason}"])

    def test_what_is_not_proven_is_said_once(self):
        with patch.dict(sys.modules, WITHOUT_YAML):
            self.commit({"openapi.yaml": API, ".atipspec/specs/late.md": page(("AC-001", "tests/test_fees.py::test_zero"), name="late")})
            code, text, _ = self.verified()
        self.assertEqual(code, 2)
        self.assertEqual((text.count("AC-001 NOT_RUN"), text.count("PyYAML"), text.count("Not proven (1)")), (1, 1, 1), text)

    def test_the_settings_of_a_guided_project_are_no_contract(self):
        for modules in (WITHOUT_YAML, {}):
            with self.subTest(modules), patch.dict(sys.modules, modules):
                code, text, record = self.verified(**{".atipspec/config.yaml": f"language: es\nname: {len(modules)}\n"})
                self.assertEqual((code, record["limits"]), (0, []), text)
                with store.connect(self.workspace()) as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM nodes WHERE kind='contract-document'").fetchone()[0], 0)
                    self.assertEqual(db.execute("SELECT count(*) FROM files WHERE path='.atipspec/config.yaml'").fetchone()[0], 1)

    def workspace(self):
        return test_criteria_in_ci.Workspace.load(self.root)


class ProseIsNoSecret(Saved):
    """A title and what follows it, that only together look like the name of a secret and its value."""

    def test_a_decision_about_tokens_is_read_whole(self):
        root = self.open("1.0.0")
        (root / ".atipspec/decisions/DEC-002-sessions.md").write_text(
            "---\nid: DEC-002\ntitle: Sessions not tokens\nstatus: accepted\n---\n\n## Context\n\nThe key was api_key: abcdefgh12345 before.\n", encoding="utf-8")
        text = self.cli("search", "sessions")[1]
        self.assertIn("Sessions not tokens. ## Context The key was [redacted] before.", text)  # and a secret in it is still hidden

    def test_a_value_alone_under_the_name_of_a_secret_is_still_hidden(self):
        root = self.open("1.0.0")
        (root / ".atipspec/memory/bank-token.json").write_text(json.dumps(
            {"id": "bank-token", "kind": "decision", "state": "current", "scope": "workspace", "text": "abcd1234efgh"}), encoding="utf-8")
        self.assertNotIn("abcd1234efgh", self.cli("search", "bank")[1])

    def test_nor_is_one_that_other_words_follow(self):
        root = self.open("1.0.0")
        for key, text in (("mail-token", "abcd1234efgh (expires in May)"), ("desk-password", "hunter2hunter2 opens the desk")):
            (root / f".atipspec/memory/{key}.json").write_text(json.dumps(
                {"id": key, "kind": "decision", "state": "current", "scope": "workspace", "text": text}), encoding="utf-8")
        said = self.cli("search", "mail desk")[1]
        self.assertNotIn("abcd1234efgh", said)
        self.assertNotIn("hunter2hunter2", said)

    def test_the_page_names_what_waits_for_a_decision(self):
        root = self.open("1.0.0")
        (root / ".atipspec/memory/short-tokens.json").write_text(json.dumps(
            {"id": "short-tokens", "kind": "decision", "state": "proposed", "scope": "workspace", "text": "They last an hour."}), encoding="utf-8")
        execute(self.ws, "index")
        notes = dashboard.query(root, "/events", {})["board"]["notes"]
        self.assertIn("mem:short-tokens: short-tokens. ", " ".join(note["text"] for note in notes))


if __name__ == "__main__":
    unittest.main()
