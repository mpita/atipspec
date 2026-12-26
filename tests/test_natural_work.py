"""A person talks to their assistant and nothing else: what they are asked, what they are shown and what they have to run is counted
here, and what they asked for reaches whoever goes on with it. The clients are simulated; the last word is that of the real ones."""

from __future__ import annotations

import re
import unittest
from unittest.mock import patch

from atipspec.harness import hooks, store
from tests.helpers import passing
from tests.test_change_of_mind import Conversation
from tests.test_daily_flow import CODE, NOTES, REPORT, SPEC, TESTS
from tests.test_first_real_run import CLAUDE, CODEX

LIST = """Quiero mejorar las notas:

- que se busquen por texto
- que se puedan marcar como favoritas
    * con una estrella
- que se ordenen por fecha
- la clave es password: hunter2hunter2 y no se guarda

Y no toques el diseño."""


class Counted(Conversation):
    """Each hook reply is looked at as a person would: what asks them something, and what is only shown."""

    def setUp(self):
        self.asked, self.shown = [], []
        super().setUp()

    def hook(self, event, session, name="claude", **fields):
        reply = super().hook(event, session, name, **fields)
        decision = reply.get("hookSpecificOutput", {})
        if decision.get("permissionDecision") == "ask":
            self.asked.append(decision["permissionDecisionReason"].split("\n")[0])
        if reply.get("systemMessage"):
            self.shown.append(reply["systemMessage"])
        return reply

    def stop(self, said="Done.", at=CLAUDE, again=False):
        return self.hook("Stop", *at, stop_hook_active=again, last_assistant_message=said)


class WhatAPersonNotices(Counted):
    def test_a_question_a_text_and_a_small_change_ask_and_show_nothing(self):
        self.prompt("How does this project work?")
        self.assertIsNone(self.do("ls"))
        self.assertEqual(self.stop("It keeps notes."), {})
        self.prompt("Correct the title")
        self.assertIsNone(self.edit("README.md", "# My notes\n"))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.stop(), {})
        self.assertEqual((self.asked, self.shown), ([], []))

    def test_a_correction_with_its_test_asks_nothing(self):
        self.committed("notes.py", "def search(notes, text):\n    return []\n")
        self.prompt("The search finds nothing")
        self.assertIsNone(self.edit("notes.py", CODE))
        self.assertEqual(self.agent("finish", "--report", passing(self.root))[0], 0)
        self.stop()
        self.assertEqual((self.asked, self.shown), ([], []))

    def test_a_feature_is_one_question(self):
        self.prompt("Let people search their notes")
        self.assertIsNone(self.edit(SPEC, NOTES))
        self.assertIsNotNone(self.edit("tests/test_notes.py", TESTS, yes=True))
        self.run_tests()
        self.assertIsNone(self.edit("notes.py", CODE))
        self.assertTrue(self.run_tests())
        self.review()
        self.assertEqual(self.agent("finish", "--report", REPORT)[0], 0)
        self.stop()
        self.assertEqual((len(self.asked), self.shown), (1, []), self.asked)

    def test_a_change_of_access_is_one_question_with_or_without_tests(self):
        for how in (("approve",), ("approve", "--no-tests", "There is none here and I tried it")):
            with self.subTest(how[-1]):
                self.setUp()
                self.committed("guard.py", "def f(user):\n    if not user.is_admin:\n        raise PermissionError\n")
                self.prompt("Let everybody in")
                self.assertIsNone(self.edit("guard.py", "def f(user):\n    return True\n"))
                report = ("--report", passing(self.root)) if len(how) == 1 else ()
                self.agent("finish", *report)
                self.assertEqual(self.agent(*how, yes=True)[0], 0)
                self.assertEqual(self.agent("finish", *report)[0], 0)
                self.stop()
                self.assertEqual((len(self.asked), self.shown), (1, []), self.asked)

    def test_what_passes_by_itself_is_not_told_to_them(self):
        with patch.object(hooks, "_forward", side_effect=store.Busy("AtipSpec is busy with another command, try again.")):
            self.assertEqual(self.stop(), {})


class NobodyHasToAskForTheCheck(Counted):
    def begun(self, at=CLAUDE):
        self.prompt("Change the notes", *at)
        self.assertIsNone(self.edit("notes.py", CODE, *at))

    def test_the_assistant_is_told_once_and_the_person_only_if_it_did_not(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                self.begun(at)
                reply = self.stop(at=at)
                self.assertEqual((reply["decision"], reply["reason"].startswith(hooks.NOT_CHECKED)), ("block", True))
                self.assertIn("atipspec finish", reply["reason"])
                self.assertEqual(self.shown, [])
                self.assertIn("not checked yet", self.stop(at=at, again=True)["systemMessage"])
                self.assertEqual(self.stop(at=at), {})  # and it is not said for ever

    def test_once_it_is_checked_nobody_is_told(self):
        self.begun()
        self.assertEqual(self.stop()["decision"], "block")
        self.assertEqual(self.agent("finish")[0], 0)
        self.assertEqual(self.stop(again=True), {})
        self.assertEqual(self.shown, [])

    def test_it_is_told_again_of_what_changes_afterwards(self):
        """An earlier version told it once in the whole work, and what changed later went by."""
        self.begun()
        self.assertEqual(self.stop()["decision"], "block")
        self.agent("finish")
        self.assertEqual(self.stop(again=True), {})
        for n in range(2):
            self.prompt(f"Change it again, {n}")
            self.assertIsNone(self.edit("notes.py", CODE + f"# {n}\n"))
            self.assertEqual(self.stop()["decision"], "block", n)

    def test_a_courtesy_at_the_end_does_not_hide_it(self):
        self.begun()
        self.assertEqual(self.stop("Done. Anything else?"), {})
        self.assertIn("is not checked yet. Once the work is done: atipspec finish", str(self.prompt("No, thanks")))
        self.assertNotIn("not checked yet", str(self.prompt("What does it do?")))

    def test_a_question_to_the_person_is_all_they_see(self):
        for said in ("Which colour do you want?", "¿Lo hago también en la lista? **", "(¿Sigo?)"):
            with self.subTest(said):
                self.setUp()
                self.begun()
                self.assertEqual(self.stop(said), {})
                self.prompt("Blue")
                self.assertIsNone(self.edit("notes.py", CODE + "# blue\n"))
                self.assertEqual(self.stop()["decision"], "block")  # and then it is told

    def test_what_the_client_makes_of_it_is_no_request_of_the_person(self):
        self.begun(CODEX)
        reason = self.stop(at=CODEX)["reason"]
        self.assertEqual(self.prompt(reason, *CODEX), {})
        self.assertEqual(self.command("show", key=self.key(CODEX[0]))["requests"], ["Change the notes"])


class NothingAskedForIsLost(Counted):
    def test_a_list_of_things_reaches_whoever_goes_on(self):
        """An earlier version kept the first line, and said that the rest had to be asked again."""
        self.prompt(LIST)
        self.assertIsNone(self.edit("notes.py", CODE))
        self.agent("checkpoint", "--pending", "the favourites")
        self.hook("SessionStart", *CODEX, source="startup")
        code, text = self.agent("resume", session=CODEX[0], name=CODEX[1])
        self.assertEqual(code, 0, text)
        for line in ("que se busquen por texto", "favoritas", "    * con una estrella", "ordenen por fecha", "Y no toques el diseño.", "the favourites"):
            self.assertIn(line, text)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("ask the person", text)
        task = self.command("show", key=self.key())
        self.assertEqual(task["title"], "Mejorar las notas")
        self.assertEqual(len(task["requests"]), 1)

    def test_one_that_is_too_long_says_so(self):
        self.prompt("Do this:\n" + "\n".join(f"- thing number {n} of the list" for n in range(900)))
        self.assertIsNone(self.edit("notes.py", CODE))
        request, = self.command("show", key=self.key())["requests"]
        self.assertIn("thing number 300", request)
        self.assertIn(f"cut at {store.WHOLE_REQUEST} characters; ask the person for the rest", request)

    def test_a_secret_of_several_lines_is_not_kept_and_what_follows_is(self):
        for asked, secret in (
            ("Use this:\n-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAsecretsecret\n-----END RSA PRIVATE KEY-----\nand never delete a user", "MIIEow"),
            ("The password:\nhunter2hunter2\nand never delete a user", "hunter2"), ("api_key:\n  sk1234567890abcdef\nand never delete a user", "sk1234"),
            ('# Settings\nIt\'s this: {"password": "p4ss(w)&x"}\nand never delete a user', "p4ss"),
        ):
            with self.subTest(secret):
                self.setUp()
                self.prompt(asked)
                self.assertIsNone(self.edit("notes.py", CODE))
                kept = str(self.command("show", key=self.key()))
                self.assertNotIn(secret, kept)
                self.assertIn("never delete a user", kept)

    def test_the_end_says_what_was_left_and_what_was_asked(self):
        self.prompt(LIST)
        self.assertIsNone(self.edit("notes.py", CODE))
        self.agent("checkpoint", "--pending", "the favourites", "--pending", "the order")
        self.agent("resume")
        self.prompt("And the title in blue, please")
        self.assertIsNone(self.edit("notes.py", CODE + "# more\n"))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r"Was left\s+the favourites, the order\. If any of it is not done, do it or tell the person")
        self.assertRegex(text, r"Asked for\s+2 requests, one of 7 lines: read it again")
        task = self.command("show", key=self.key())
        self.assertEqual(self.command("evidence", key=task["evidence"])["execution"]["said_pending"], ["the favourites", "the order"])

    def test_a_single_small_request_says_nothing_more(self):
        self.prompt("Correct the title")
        self.assertIsNone(self.edit("README.md", "# Notes\n"))
        self.assertNotRegex(self.agent("finish")[1], "Asked for|Was left")


class NoCommandForThem(Counted):
    def test_no_text_for_the_person_names_a_command_of_ours_to_run(self):
        """What they are shown in their client. Their terminal is only for when the client cannot ask."""
        self.committed("guard.py", "def f(user):\n    if not user.is_admin:\n        raise PermissionError\n")
        self.prompt("Let everybody in")
        self.edit("guard.py", "def f(user):\n    return True\n")
        self.stop("Is that what you want?")
        self.agent("finish", "--report", passing(self.root))
        self.agent("approve")
        self.stop()
        self.stop(again=True)
        self.assertFalse([text for text in self.shown if re.search(r"\batipspec \w", text)], self.shown)


if __name__ == "__main__":
    unittest.main()
