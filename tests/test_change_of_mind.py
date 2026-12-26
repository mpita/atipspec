"""What a simulation of daily use found in 0.5.0rc2: a person who says no, changes their mind or asks for something small, and an
assistant that asked too much or said too little. One class for each fault. The clients are simulated."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.harness import hooks, integrations
from atipspec.harness.effects import classify_shell
from tests.test_daily_flow import CODE, NOTES, SPEC, TESTS
from tests.test_first_real_run import CLAUDE, CODEX, ROOT, Run

COLUMN = "migrations/002.sql"
EMAIL, CORREO = ("ALTER TABLE loans ADD COLUMN email TEXT;\n", "ALTER TABLE loans ADD COLUMN correo TEXT;\n")
LOANS = """export function lend(book, reader) {
  return { book, reader };
}
"""


class Conversation(Run):
    def committed(self, path, text):
        self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-qm", path)
        self.command("index")

    def do(self, line, act=lambda: None, at=CLAUDE, yes=False):
        """A command that runs, if nothing stops it. Returns what a person is asked, or why it is refused."""
        call = {"tool_name": "Bash", "tool_input": {"command": line}, "tool_use_id": self.call_id()}
        decision = self.hook("PreToolUse", *at, **call).get("hookSpecificOutput", {})
        asked = decision.get("permissionDecision")
        self.assertTrue(asked == "ask" or not yes, decision)
        if asked is None or yes:
            act()
            self.after = str(self.hook("PostToolUse", *at, **call))
        return decision.get("permissionDecisionReason")

    def delete(self, path, **more):
        return self.do(f"rm {path}", (self.root / path).unlink, **more)

    def asked_at_the_end(self):
        """A change of the database waits for a yes, and the person has not answered."""
        self.prompt("Add the column email to the loans")
        self.assertIsNone(self.edit(COLUMN, EMAIL))
        self.assertNotEqual(self.agent("finish")[0], 0)
        self.assertEqual(self.agent("approve")[0], "ask")  # and they say no

    def status(self, at=CLAUDE):
        return self.tasks(at[0])[0]["status"]


class SayingNo(Conversation):
    def test_a_change_of_what_waits_is_made_and_asked_again(self):
        self.asked_at_the_end()
        self.assertIn("waits for a person", self.edit(COLUMN, CORREO))  # they have said nothing yet
        self.hook("Stop", *CLAUDE, stop_hook_active=False)
        self.prompt("No, call it correo")
        self.assertIsNone(self.edit(COLUMN, CORREO))
        self.assertEqual((self.status(), self.command("approvals")), ("in_progress", []))
        code, text = self.agent("finish")
        self.assertNotEqual(code, 0)  # to ask for a change was no yes
        self.assertIn("a person must review and approve it", text)
        self.assertEqual(self.agent("approve", yes=True)[0], 0)
        self.assertEqual(self.agent("finish")[0], 0)
        self.assertEqual([a["decision"] for a in self.command("approvals")], ["approved"])

    def test_a_command_that_names_the_file_changes_it_too(self):
        self.asked_at_the_end()
        self.prompt("No, take it out")
        self.assertIn("waits for a person", self.do("rm other.txt"))
        self.assertIn("deletes files", self.do(f"rm {COLUMN}"))  # it is a question of its own, and no longer the other one

    def test_to_talk_about_it_changes_nothing(self):
        self.asked_at_the_end()
        self.prompt("What is it for?")
        self.do(f"cat {COLUMN}")
        self.assertIn("waits for a person", self.edit("notes.py", CODE))
        self.hook("Stop", *CLAUDE, stop_hook_active=False)
        self.assertEqual(self.status(), "waiting_approval")

    def test_whoever_goes_on_with_it_can_change_it(self):
        self.asked_at_the_end()
        self.said("checkpoint", "--pending", "the name of the column")
        self.hook("SessionStart", *CODEX, source="startup")
        self.prompt("Go on with what was left, and call it correo", *CODEX)
        self.said("resume", at=CODEX)
        self.assertEqual(self.status(CODEX), "waiting_approval")
        self.assertIsNone(self.edit(COLUMN, CORREO, *CODEX))
        self.assertNotEqual(self.agent("finish", session=CODEX[0], name=CODEX[1])[0], 0)
        self.assertEqual(self.command("approvals"), [])

    def test_a_rejection_still_stands(self):
        self.asked_at_the_end()
        self.assertEqual(self.cli_as(["task", "reject", self.key()], person=True)[0], 0)
        self.prompt("And now?")
        self.assertIn("rejected", self.edit(COLUMN, CORREO))

    def test_the_refusal_says_so(self):
        self.asked_at_the_end()
        said = self.edit(COLUMN, CORREO)
        self.assertIn("If they ask for a change, make it in the same files", said)
        self.hook("SessionStart", *CODEX, source="startup")
        self.prompt("Let people search their notes", *CODEX)
        self.edit(SPEC, NOTES, *CODEX)
        self.assertIn("If they ask for a change, edit the page: it is asked again.", self.edit("notes.py", CODE, *CODEX))


class WhoAnswersInCodex(Conversation):
    def approved(self):
        self.write("infra/main.tf", "a = 1\n")
        self.command("index")
        self.prompt("Resize it", *CODEX)
        self.edit("infra/main.tf", "a = 2\n", *CODEX)
        self.agent("finish", session=CODEX[0], name=CODEX[1])
        self.answer = self.agent("approve", session=CODEX[0], name=CODEX[1])
        return self.command("approvals")

    def setUp(self):
        super().setUp()
        self.hook("SessionStart", *CODEX, source="startup")

    def test_a_person_can(self):
        self.assertEqual([a["decision"] for a in self.approved()], ["approved"])

    def test_another_ai_cannot(self):
        self.reviewer = "auto_review"
        self.assertEqual(self.approved(), [])
        self.assertEqual(self.answer[0], "deny")
        for said in ("another AI answers", "only a person can approve", "in their terminal", "Ask for approval"):
            self.assertIn(said, self.answer[1])

    def test_nor_somebody_unknown(self):
        self.reviewer = None
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"CODEX_HOME": home}):
            self.assertEqual(self.approved(), [])
        self.assertIn("It is not certain that a person answers", self.answer[1])

    def test_where_it_is_said(self):
        def said(line, setting, folder=".codex"):
            with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"CODEX_HOME": home}):
                file = Path(home) / "rollout.jsonl"
                file.write_text(line + "\n", encoding="utf-8")
                (Path(home) / "config.toml").write_text(setting, encoding="utf-8")
                return hooks.reviewer(self.ws, {"transcript_path": str(file)}), hooks.reviewer(self.ws, {})

        turn = '{"timestamp":"t","type":"turn_context","payload":{"approval_policy":"on-request"%s}}'
        ai, person = 'approvals_reviewer = "auto_review"\n', 'approvals_reviewer = "user"\n'
        self.assertEqual(said(turn % ',"approvals_reviewer":"user"', ai), ("user", "auto_review"))  # what the turn says is what there is
        self.assertEqual(said(turn % ',"approvals_reviewer":"auto_review"', person), ("auto_review", "user"))
        self.assertEqual(said(turn % "", ""), ("user", None))  # a version that has no other
        self.assertEqual(said(turn % "", ai), ("auto_review", "auto_review"))
        self.assertEqual(said('{"type":"response_item","payload":"\\"type\\":\\"turn_context\\""}', ""), (None, None))
        self.assertEqual(said("{", 'profile = "x"\n[profiles.x]\n' + ai), ("auto_review", "auto_review"))
        self.assertEqual(said("{", "not toml ="), (None, None))

    def test_its_own_rule_does_not_count_either(self):
        # The settings of the project are read as well, and an AI in any of them is enough to doubt.
        (self.root / ".codex/config.toml").write_text('approvals_reviewer = "auto_review"\n', encoding="utf-8")
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"CODEX_HOME": home}):
            (Path(home) / "config.toml").write_text('approvals_reviewer = "user"\n', encoding="utf-8")
            self.assertEqual(integrations.codex_reviewer(self.root), "auto_review")


class WhatAFeatureLacks(Conversation):
    LACKS = "Without specification, new test, review"

    def ended(self, request="Do it", *files):
        self.prompt(request)
        for path, text in files:
            self.assertIsNone(self.edit(path, text))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        return text

    def test_a_feature_with_nothing_says_so(self):
        text = self.ended("Let people book", ("booking.py", "def book(day):\n    return day\n"))
        self.assertIn(f"{self.LACKS}. It adds booking.py. If this is a new feature, tell the person", text)
        self.assertNotIn("nothing left to verify", text)
        self.assertIn("SKIPPED  feature: Without", self.said("task", "show", self.key()))

    def test_so_does_one_inside_a_file_that_was_there(self):
        self.assertIn(f"{self.LACKS}. It adds search", self.ended("Search", ("notes.py", CODE)))

    def test_a_small_change_says_nothing(self):
        self.committed("server.py", "PORT = 3000\n\n\ndef port():\n    return PORT\n")
        for files in ((("README.md", "# My notes\n"),), (("server.py", "PORT = 8080\n\n\ndef port():\n    return PORT\n"),),
                      (("tests/test_more.py", "def test_more():\n    assert 1 + 1 == 2\n"),), (("docs/use.md", "# Use\n"),)):
            with self.subTest(files[0][0]):
                text = self.ended("Tidy it", *files)
                self.assertNotIn("Without", text)
                self.assertIn("nothing left to verify", text)

    def test_what_it_has_is_not_missing(self):
        self.prompt("Search")
        self.edit("notes.py", CODE)
        self.edit("tests/test_notes.py", TESTS)
        self.assertTrue(self.run_tests())
        self.assertNotIn("Without", self.finish()[1])
        self.prompt("Export")
        self.edit("export.py", "def export():\n    return 1\n")
        self.review()
        self.assertIn("Without specification, new test. It adds export.py", self.agent("finish")[1])

    def test_a_feature_with_its_specification_has_its_own_checks(self):
        self.delivered()
        self.assertNotIn("feature", str([c["name"] for c in self.current()["checks"]]))


class WorkThatIsDropped(Conversation):
    def changed(self):
        self.prompt("Translate the errors")
        self.assertIsNone(self.edit("README.md", "# Notas\n"))
        self.hook("Stop", *CLAUDE, stop_hook_active=False)
        self.prompt("Forget it, I do not want it")
        self.assertIsNone(self.edit("README.md", "# Notes\n"))

    def next_request(self):
        self.prompt("Change the port to 8080")
        self.assertIsNone(self.edit("README.md", "# Notes, in 8080\n"))
        self.assertEqual([(t["title"], t["status"]) for t in self.tasks("claude-1")],
                         [("Change the port to 8080", "in_progress"), ("Translate the errors", "cancelled")])

    def test_finish_closes_it_and_what_follows_has_its_own_name(self):
        self.changed()
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r"^discarded  task \w{12}: nothing is left of it")
        self.assertNotIn("cancel", text)
        self.assertEqual(self.command("show", key=self.key())["reason"], "nothing is left of it")
        self.next_request()

    def test_so_does_the_end_of_the_answer(self):
        self.changed()
        self.hook("Stop", *CLAUDE, stop_hook_active=False)
        self.next_request()

    def test_a_question_about_it_goes_with_it(self):
        self.committed(COLUMN, "SELECT 1;\n")
        self.prompt("Add the column email")
        self.edit(COLUMN, EMAIL)
        self.assertNotEqual(self.agent("finish")[0], 0)
        self.prompt("No, leave it as it was")
        self.assertIsNone(self.edit(COLUMN, "SELECT 1;\n"))
        self.assertTrue(self.agent("finish")[1].startswith("discarded"))
        self.assertEqual(self.command("approvals"), [])

    def test_what_never_changed_anything_is_not_dropped(self):
        packet = self.command("begin", goal="Tidy", files=["file:root:notes.py"])
        self.assertIn("No indexed implementation change", str(self.command("finish", key=packet["execution"])["failures"]))

    def test_nor_what_somebody_has_to_answer_for(self):
        self.prompt("Tidy it")
        self.edit("README.md", "# Notas\n")
        self.write("auth/access.py", "def may(user):\n    return user.role == 'admin'\n")  # nobody knows who
        self.edit("README.md", "# Notes\n")
        self.hook("Stop", *CLAUDE, stop_hook_active=False)
        self.assertEqual(self.status(), "waiting_input")
        self.assertIn("nothing shows who changed them", self.agent("finish")[1])

    def test_a_feature_that_may_come_back_waits(self):
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        (self.root / SPEC).unlink()  # it is in a stash
        self.hook("Stop", *CLAUDE, stop_hook_active=False)
        self.assertEqual(self.status(), "waiting_input")
        self.assertTrue(self.agent("finish")[1].startswith("discarded"))


class EveryKindOfModule(Conversation):
    def test_its_functions_are_found(self):
        for n, kind in enumerate(("js", "mjs", "cjs", "mts", "cts", "ts")):
            with self.subTest(kind):
                self.committed(f"src/loans{n}.{kind}", LOANS.replace("lend", f"lend{n}"))
                self.committed(f"src/desk{n}.{kind}", f'import {{ lend{n} }} from "./loans{n}.{kind}";\nexport const one = lend{n}("a", "b");\n')
                found = self.said("search", f"lend{n}")
                self.assertRegex(found, rf"lend{n}  function  src/loans{n}\.{kind}:1")
                self.assertIn(f"src/desk{n}.{kind}:2", found)
                self.assertIn(f"src/desk{n}.{kind}", self.said("impact", f"src/loans{n}.{kind}"))


class OneDeletionOneQuestion(Conversation):
    def setUp(self):
        super().setUp()
        self.committed("migrations/001.sql", "CREATE TABLE loans (book TEXT);\n")
        self.prompt("Delete that migration")

    def test_the_yes_to_delete_it_is_enough(self):
        self.assertIn("deletes files", self.delete("migrations/001.sql", yes=True))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertIn("Accepted by a person  risk", text)
        self.assertEqual(len(self.command("approvals")), 1)

    def test_anything_else_is_another_question(self):
        self.delete("migrations/001.sql", yes=True)
        self.edit(COLUMN, EMAIL)
        self.assertIn("a person must review and approve it", self.agent("finish")[1])

    def test_so_is_one_that_nobody_was_asked(self):
        self.edit("README.md", "# Notas\n")
        self.do("./tidy", (self.root / "migrations/001.sql").unlink)
        self.assertIn("without a person's authorization", self.agent("finish")[1])


class WhatIsNoQuestion(Conversation):
    def test_commands_that_only_look_or_only_leave_out(self):
        def asks(line):
            effect = classify_shell(line, exists=lambda path: False)
            return effect.action not in ("inspect", "edit") or bool({"irreversible", "sensitive", "credentials"} & {*effect.factors})

        python = "python3 -I - <<'EOF'\nimport sqlite3\nc = sqlite3.connect('file:.atipspec/index.db?%s', uri=True)\n%s\nEOF"
        for line in ("echo .env >> .gitignore", "printf '.env\\n' >> .dockerignore", "make -n deploy", "make --dry-run deploy", "make -sn deploy",
                     "sqlite3 'file:.atipspec/state.db?mode=ro' .tables", python % ("mode=ro", "print(c)")):
            self.assertFalse(asks(line), line)
        for line in ("echo .env >> notes.txt", "cat .env >> .gitignore", 'echo "$(cat .env)" >> .gitignore', "make deploy", "make -Cinfra deploy",
                     "make deploy NAME=n", "sqlite3 .atipspec/state.db .tables", "sqlite3 'file:.atipspec/state.db?mode=rw' .tables",
                     "sqlite3 'file:.atipspec/state.db?mode=ro&mode=rwc' .tables", python % ("mode=rwc", "print(c)"),
                     python % ("mode=ro", "open('.atipspec/workspace.json', 'w')")):
            self.assertTrue(asks(line), line)

    def test_in_auto_mode_a_file_that_git_gives_back_is_deleted_and_said(self):
        self.permission_mode = "auto"
        self.prompt("Take the readme out")
        self.assertIsNone(self.delete("README.md"))
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertIn("Deleted     README.md. Tell them: Git keeps it", text)
        self.assertEqual(self.command("approvals"), [])

    def test_so_it_is_in_codex_when_an_ai_answers(self):
        self.reviewer = "auto_review"
        self.prompt("Take the readme out", *CODEX)
        self.assertIsNone(self.delete("README.md", at=CODEX))
        self.assertEqual(self.agent("finish", session=CODEX[0], name=CODEX[1])[0], 0)

    def test_what_git_does_not_give_back_is_asked(self):
        self.permission_mode = "auto"
        self.write("mine.txt", "only here\n")
        self.write("README.md", "# Changed and not kept\n")
        self.command("index")
        self.prompt("Tidy it")
        for line in ("rm mine.txt", "rm README.md", "rm notes.py mine.txt", "rm -rf tests", "rm *.py", "rm CLAUDE.md"):
            self.assertIsNotNone(self.do(line), line)
        self.permission_mode = "default"
        self.assertIn("deletes files", self.do("rm notes.py"))

    def test_and_what_has_risk_is_asked_at_the_end(self):
        self.committed("migrations/001.sql", "CREATE TABLE loans (book TEXT);\n")
        self.permission_mode = "auto"
        self.prompt("Delete that migration")
        self.assertIsNone(self.delete("migrations/001.sql"))
        self.assertIn("a person must review and approve it", self.agent("finish")[1])

    def test_one_that_another_command_deleted_is_not_excused(self):
        self.permission_mode = "auto"
        self.prompt("Tidy it")
        self.edit("notes.py", CODE)
        self.do("./tidy", (self.root / "README.md").unlink)
        self.assertIn("without a person's authorization", self.agent("finish")[1])


class AnActionThatIsNotNeeded(Conversation):
    def refused(self):
        self.hook("SessionStart", *CODEX, source="startup")
        self.prompt("Tidy it", *CODEX)
        self.assertIsNone(self.edit("notes.py", CODE, *CODEX))
        self.assertIn("atipspec task withdraw", self.do("rm README.md", at=CODEX))
        self.assertIn("waits for a person", self.edit("notes.py", CODE + "\n", *CODEX))

    def test_the_assistant_does_without_it_and_goes_on(self):
        self.refused()
        self.assertIn("nothing was approved", self.said("task", "withdraw", at=CODEX))
        self.assertIsNone(self.edit("notes.py", CODE + "\n", *CODEX))
        self.assertEqual(self.command("approvals"), [])
        self.assertIsNotNone(self.do("rm README.md", at=CODEX))  # the same action is asked again
        self.assertTrue((self.root / "README.md").exists())

    def test_nobody_else_does_it(self):
        self.refused()
        code, text = self.agent("task", "withdraw", self.key("codex-1"))
        self.assertNotEqual(code, 0)
        self.assertIn("Another session", text)

    def test_what_is_done_keeps_its_question(self):
        self.asked_at_the_end()
        code, text = self.agent("task", "withdraw")
        self.assertNotEqual(code, 0)
        self.assertIn("only a person answers it", text)
        self.assertEqual(self.status(), "waiting_approval")
        self.begun(session="claude-2")
        self.edit("notes.py", CODE, "claude-2")
        self.assertNotEqual(self.agent("task", "withdraw", session="claude-2")[0], 0)  # nor to agree a page


class WhatIsSaid(Conversation):
    def test_the_change_of_a_command_is_its_own(self):
        self.prompt("Rename it")
        self.do("sed -i '' 's/Notes/Notas/' README.md", lambda: self.write("README.md", "# Notas\n"))
        self.assertIn("this command changed file:root:README.md. When done", self.after)
        self.assertNotIn("not certain", self.after)
        self.agent("finish")
        self.prompt("Look at it")
        self.do("python3 -m pytest", lambda: self.write("README.md", "# Notes of a person\n"))
        self.assertIn("It is not certain who changed them", self.after)

    def test_a_page_that_nobody_agreed_is_nothing_implemented(self):
        self.prompt("Let people search their notes")
        self.edit(SPEC, NOTES)
        self.hook("Stop", *CLAUDE, stop_hook_active=False)
        for argv in (("tasks",), ("task", "show", self.key())):
            text = self.said(*argv)
            self.assertIn("to be agreed", text)
            self.assertNotIn("implemented", text)
        self.assertIn(f"Not agreed  {SPEC}: a person has to agree it", text)
        self.edit("tests/test_notes.py", TESTS, yes=True)
        self.assertNotIn("Not agreed", self.said("task", "show", self.key()))

    def test_no_command_is_given_to_the_person(self):
        self.prompt("Tidy it")
        self.edit("README.md", "# Notas\n")
        self.assertEqual(self.hook("Stop", *CLAUDE, stop_hook_active=False)["decision"], "block")  # first it is told to the assistant
        said = self.hook("Stop", *CLAUDE, stop_hook_active=True)["systemMessage"]
        self.assertEqual(said, "AtipSpec: this work is not checked yet. Ask your assistant to finish it.")

    def test_the_specification_is_defined_with_the_person(self):
        skill = (ROOT / "atipspec/resources/daily/SKILL.md").read_text(encoding="utf-8")
        before, _, page = skill.partition("Define it with them")
        self.assertIn("## Specification or not", before)
        for said in ("ask, all at once, only what changes the result", "options and your suggestion", "No doubts, no questions", "asks once"):
            self.assertIn(said, page)
        for said in ("They no longer want it: undo it, then `atipspec finish`", "change it, and it is asked again", "`atipspec task withdraw`"):
            self.assertIn(said, skill)


for inherited in [name for name in dir(Run) if name.startswith("test_")]:
    setattr(Conversation, inherited, None)
del Run  # its own tests are in their module


if __name__ == "__main__":
    unittest.main()
