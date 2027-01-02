"""What is checked depends on what changes, and who decides on the risk. Only a person accepts that a work ends without tests, for a
reason that is kept, and that is never a test that passed. The clients are simulated."""

from __future__ import annotations

import itertools
import json
import unittest
from unittest.mock import patch

from atipspec.errors import AtipSpecError
from atipspec.harness import approvals, store
from atipspec.harness.policy import FACTORS, needs_tests
from atipspec.harness.workspace import RANKS
from tests.test_change_of_mind import Conversation
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_daily_flow import REPORT

GUARD = "def erase(user):\n    if not user.is_admin:\n        raise PermissionError('no')\n    return True\n"
OPEN = "def erase(user):\n    return True\n"
FEE = "def fee(days):\n    return days * 2\n"
PAY = "from fees import fee\n\n\ndef pay(days):\n    return fee(days)\n"
TILL = "from pay import pay\n\nprint(pay(1))\n"  # somebody uses it
CI = ".github/workflows/ci.yml"
WHY = "It is an old project with no tests; Ana tried it by hand"
NO_TESTS = ("approve", "--no-tests", WHY)


class Work(Conversation):
    def setUp(self):
        super().setUp()
        for path, text in {"guard.py": GUARD, "fees.py": FEE, "pay.py": PAY, "leaf.py": "def one():\n    return 1\n", CI: "on: push\n",
                           "infra/main.tf": "size = 1\n", "README.md": "# Shop\n", "migrations/001.sql": "SELECT 1;\n"}.items():
            self.write(path, text)
        self.committed("requirements.txt", "requests\n")

    def ends(self, *edits, report=False):
        """What is open after these edits: {check: status}, and the state of the task."""
        self.prompt("Change this in the shop")
        for path, text in edits:
            self.assertIsNone(self.edit(path, text, yes=path.startswith("tests/")))
        if report:
            self.write(REPORT, self.report(failed=report == "failed"))
        self.agent("finish", *(("--report", REPORT) if report else ()))
        return self.open(), self.status()

    def report(self, failed=False):
        body = "<failure/>" if failed else ""
        return f'<testsuite tests="1"><testcase classname="test_shop" name="test_it">{body}</testcase></testsuite>'

    def configure(self, **values):
        path = self.root / ".atipspec/workspace.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **values}), encoding="utf-8")
        self.ws = type(self.ws).load(self.root)
        self.git("commit", "-qam", "settings")
        self.command("index")

    def open(self):
        return {c["name"]: c["status"] for c in self.current()["checks"] if c.get("required") and c["status"] not in ("PASSED", "ACCEPTED")}

    def check(self, name="behavioral tests"):
        return next(c for c in self.current()["checks"] if c["name"] == name)

    def asks(self, *argv, at=CLAUDE, yes=False):
        """What the client shows a person when the assistant runs this, or why it is refused."""
        line = " ".join(f'"{word}"' if n and argv[n - 1] == "--no-tests" else word for n, word in enumerate(argv))
        call = {"tool_name": "Bash", "tool_use_id": self.call_id(), "tool_input": {"command": f"atipspec {line}"}}
        reply = self.hook("PreToolUse", *at, **call)
        asked = reply.get("hookSpecificOutput", {})
        if yes:
            self.assertNotEqual(asked.get("permissionDecision"), "deny", reply)
            _, text = self.cli_as(list(argv), *at)
            self.hook("PostToolUse", *at, **call, tool_response=text)
        return asked.get("permissionDecision") or "asked by its rule", asked.get("permissionDecisionReason") or reply.get("systemMessage", "")


class WhatEachChangeNeeds(Work):
    def test_the_same_rule_for_every_risk(self):
        code = {"behavioral tests": "BLOCKED"}
        for edits, risk, tests in (
            ([("README.md", "# Our shop\n")], "LOW", {}),
            ([("leaf.py", "def one():\n    return 1.0\n")], "LOW", {}),
            ([("fees.py", FEE.replace("2", "3"))], "MODERATE", code),
            ([("requirements.txt", "requests\nflask\n")], "MODERATE", code),
            ([("guard.py", OPEN)], "HIGH", code),
            ([(CI, "on: pull_request\n")], "HIGH", {}),
            ([("infra/main.tf", "size = 2\n")], "HIGH", {}),
            ([("migrations/001.sql", "SELECT 2;\n")], "HIGH", {}),
        ):
            with self.subTest(edits[0][0]):
                self.setUp()
                open_, _ = self.ends(*edits)
                self.assertEqual(self.current()["risk"], risk)
                self.assertEqual({k: v for k, v in open_.items() if k == "behavioral tests"}, tests)

    def test_code_is_code_in_whatever_folder_and_a_pipeline_is_none_whatever_its_name(self):
        for path, old, new, needs in (
            ("src/infra/payments.py", "def charge(x):\n    return x\n", "def charge(x):\n    return x * 100\n", True),
            ("Jenkinsfile", "pipeline {}\n", "pipeline { agent any }\n", False), ("docker-compose.yml", "services: {}\n", "services: {a: {image: b}}\n", False),
            ("notes.txt", "one\n", "two\n", False),
            ("migrations/0002_add.py", "x = 1\n", "x = 2\n", True),
        ):
            with self.subTest(path):
                self.setUp()
                self.committed(path, old)
                self.assertEqual("behavioral tests" in self.ends((path, new), (CI, "on: pull_request\n"))[0], needs)
                self.assertIn("behavioral tests" if needs else "a person must review", self.said("finish") if not needs else str(self.open()))

    def test_more_risk_never_takes_a_check_away(self):
        """Of any two changes, the one that also has the other needs at least what that one needs."""
        paths = ["fees.py", "README.md", CI, "infra/main.tf", "db/1.sql", "requirements.txt", "auth/roles.yaml", "CLAUDE.md", "web/a.css"]
        for size in (1, 2):
            for some in itertools.combinations(paths, size):
                for more in paths:
                    for factors in itertools.combinations([f for f in FACTORS if FACTORS[f] != "FORBIDDEN"], size):
                        for extra in ("dependencies", "authorization", "infrastructure", "destructive"):
                            needs = []
                            for names, signs in ((some, factors), ({*some, more}, {*factors, extra})):
                                level = max((FACTORS[f] for f in signs), key=RANKS.index)
                                refs = [f"file:root:{name}" for name in names]
                                needs.append(set(needs_tests({"level": level, "factors": signs}, refs, dict.fromkeys(refs, "x"))))
                            self.assertLessEqual(needs[0], needs[1], (some, more, factors, extra))

    def test_a_riskier_file_in_the_same_work_still_asks_for_the_tests(self):
        self.assertEqual(self.ends(("fees.py", FEE.replace("2", "3")))[0], {"behavioral tests": "BLOCKED"})
        self.assertIsNone(self.edit(CI, "on: pull_request\n"))
        self.agent("finish")
        self.assertEqual(self.open(), {"behavioral tests": "BLOCKED", "risk": "BLOCKED"})
        self.assertEqual(self.agent("approve")[0], "deny")  # nobody is asked twice: first the tests

    def test_with_its_tests_a_person_is_asked_once_and_told_what_passed(self):
        open_, state = self.ends((CI, "on: pull_request\n"), ("fees.py", FEE.replace("2", "3")), report=True)
        self.assertEqual((open_, state), ({"risk": "BLOCKED"}, "waiting_approval"))
        said, text = self.asks("approve", yes=True)
        self.assertEqual(said, "ask")
        self.assertIn("Tests: 1 passed", text.split("\n")[1])
        self.assertEqual(self.agent("finish", "--report", REPORT)[0], 0)
        self.assertEqual(len(self.command("approvals")), 1)

    def test_a_question_of_what_no_test_covers_says_so(self):
        self.ends((CI, "on: pull_request\n"))
        self.assertIn("Tests: none were run, and no test covers this kind of file", self.asks("approve")[1])


class WithoutThem(Work):
    def test_one_question_for_the_risk_and_for_the_tests(self):
        for at in (CLAUDE, CODEX):
            with self.subTest(at[1]):
                self.setUp()
                self.prompt("Change this in the shop", at[0], at[1])
                self.assertIsNone(self.edit("guard.py", OPEN, at[0], at[1]))
                text = self.said("finish", at=at)
                self.assertIn(f'atipspec approve --no-tests "WHY" {self.key(at[0])[:12]}', text)
                said, text = self.asks(*NO_TESTS, at=at, yes=True)
                lines = text.split("\n")
                self.assertEqual(lines[0], "This change has HIGH risk and no test was run. Do you accept that it ends as it is, without tests?")
                self.assertIn(f"Why without tests: {WHY}", lines[:5])
                self.assertIn("Tests: none were run", lines[:5])
                self.assertIn("1 access check removed or changed", text)
                self.assertEqual(self.agent("finish", session=at[0], name=at[1])[0], 0)
                self.assertEqual([a["decision"] for a in self.command("approvals")], ["approved"])

    def test_it_is_kept_and_it_is_never_a_test_that_passed(self):
        self.ends(("fees.py", FEE.replace("2", "3")))
        self.asks(*NO_TESTS, yes=True)
        code, text = self.agent("finish")
        self.assertEqual(code, 0, text)
        self.assertIn("Accepted by a person without a test  behavioral tests", text)
        self.assertEqual((self.check()["status"], self.check()["basis"]), ("ACCEPTED", "human"))
        self.assertIn(WHY, self.check()["detail"])
        task = self.command("show", key=self.key())
        self.assertEqual(task["assurance"], "structural")
        receipt = self.command("evidence", key=task["evidence"])
        exception, = receipt["execution"]["exceptions"]
        self.assertEqual((exception["check"], exception["reason"], exception["by"]), ("behavioral tests", WHY, approvals.CLIENT_PROMPT))
        self.assertNotIn("PASSED", [c["status"] for c in receipt["quality"] if c["name"] in ("JUnit", "behavioral tests", "criterion")])
        decision, = self.command("approvals")
        self.assertEqual((decision["note"], decision["about"]), (WHY, f"to end without tests: {WHY}"))

    def test_another_content_is_another_question(self):
        self.ends(("fees.py", FEE.replace("2", "3")))
        self.asks(*NO_TESTS, yes=True)
        self.assertIsNone(self.edit("fees.py", FEE.replace("2", "4")))
        self.assertNotEqual(self.agent("finish")[0], 0)
        self.assertEqual(self.open(), {"behavioral tests": "BLOCKED"})

    def test_a_test_that_fails_is_never_accepted(self):
        self.ends(("fees.py", FEE.replace("2", "3")), report="failed")
        for again in (False, True):  # neither leaving the report out makes it good
            said, text = self.asks(*NO_TESTS)
            self.assertEqual(said, "deny")
            self.assertIn("Tests failed in", text)
            if not again:
                self.agent("finish")
        self.assertEqual(self.command("approvals"), [])

    def test_one_that_failed_and_nobody_gave_is_not_hidden(self):
        """The person was told that no test was run, and AtipSpec had read that it failed."""
        self.write("till.py", TILL)
        self.committed("tests/test_fees.py", "import sys, unittest\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n"
                       "import fees\n\n\nclass F(unittest.TestCase):\n    def test_fee(self):\n        self.assertEqual(fees.fee(1), 2)\n")
        self.prompt("Change this in the shop")
        self.assertIsNone(self.edit("fees.py", FEE.replace("2", "4")))
        self.assertFalse(self.run_tests())
        for there in (True, False):  # nor when its report is taken away
            if not there:
                self.do(f"rm {REPORT}", (self.root / REPORT).unlink)
            said, text = self.asks(*NO_TESTS)
            self.assertEqual(said, "deny", text)
            self.assertIn("Seen failing after the last change", text)
            self.assertNotIn("--no-tests", self.said("finish"))
        self.assertIsNone(self.edit("fees.py", FEE))  # and once it is corrected, that failure says nothing of it
        self.assertIsNone(self.edit("pay.py", PAY.replace("fee(days)", "fee(days) + 1")))
        self.assertEqual(self.asks(*NO_TESTS)[0], "ask")

    def test_after_a_no_the_test_can_be_written(self):
        for words in ("No. Write a test for it", None):  # said to the assistant, or only in the dialog
            with self.subTest(words):
                self.setUp()
                self.ends(("fees.py", FEE.replace("2", "3")))
                self.assertEqual(self.asks(*NO_TESTS)[0], "ask")
                if words:
                    self.prompt(words)
                self.assertIsNone(self.edit("tests/test_fees.py", "def test_fee():\n    assert True\n"))
                self.assertEqual(self.command("approvals"), [])

    def test_a_file_that_goes_away_after_the_yes_is_another_content(self):
        self.committed("till.py", TILL)
        self.prompt("Change this in the shop")
        for path, text in (("pay.py", PAY.replace("fee(days)", "fee(days) + 1")), ("fees.py", FEE.replace("2", "3")), ("fees.py", FEE)):
            self.assertIsNone(self.edit(path, text))
        self.agent("finish")
        self.asks(*NO_TESTS, yes=True)
        self.delete("fees.py", yes=True)
        self.assertNotEqual(self.agent("finish")[0], 0)
        self.assertIn("behavioral tests", self.open())

    def test_a_no_is_not_recorded_with_the_words_of_the_assistant(self):
        self.ends(("fees.py", FEE.replace("2", "3")))
        self.asks(*NO_TESTS)
        self.assertEqual(self.cli_as(["task", "reject", self.key()], person=True)[0], 0)
        decision, = self.command("approvals")
        self.assertEqual((decision["decision"], decision["note"]), ("rejected", None))

    def test_a_question_that_an_earlier_version_left_waiting_is_asked_again_with_what_was_tested(self):
        self.ends((CI, "on: pull_request\n"))
        with store.connect(self.ws) as db, store.transaction(db, write=True):
            row = db.execute("SELECT id,body FROM tasks WHERE id=?", (self.key(),)).fetchone()
            body = json.loads(row["body"])
            for field in ("brief", "question"):
                body["approval"][field] = "\n".join(line for line in body["approval"][field].split("\n") if not line.startswith("Tests: "))
            db.execute("UPDATE tasks SET body=? WHERE id=?", (json.dumps(body), row["id"]))
        self.assertEqual(self.asks("approve")[0], "deny")
        self.agent("finish")
        self.assertIn("Tests: ", self.asks("approve")[1])

    def test_in_codex_the_same_words_can_be_asked_again_and_are_not_stored(self):
        self.prompt("Change this in the shop", *CODEX)
        self.assertIsNone(self.edit("guard.py", OPEN, *CODEX))
        self.agent("finish", session=CODEX[0], name=CODEX[1])
        line = f"""atipspec approve --no-tests 'they said "no" to that' {self.key(CODEX[0])[:12]}"""

        def ask(command):
            return str(self.hook("PreToolUse", *CODEX, tool_name="Bash", tool_use_id=self.call_id(), tool_input={"command": command}))

        self.assertNotIn("deny", ask(line))
        said = ask(line)
        again = next(part for part in said.replace("\\n", "\n").replace("\\'", "'").split("\n") if "Run exactly: " in part).split("Run exactly: ")[1]
        self.assertTrue(again.startswith("""atipspec approve --no-tests 'they said "no" to that' """), again)
        self.assertNotIn("deny", ask(again))
        self.assertIn("without that", ask(line.replace("to that", "password: hunter2hunter2")))
        self.assertNotIn(b"hunter2", (self.root / ".atipspec/state.db").read_bytes())

    def test_a_no_leaves_it_as_it_was(self):
        self.ends(("fees.py", FEE.replace("2", "3")))
        self.assertEqual(self.asks(*NO_TESTS)[0], "ask")  # and they say no
        self.assertNotEqual(self.agent("finish")[0], 0)
        self.assertEqual((self.open(), self.command("approvals")), ({"behavioral tests": "BLOCKED"}, []))
        self.write(REPORT, self.report())
        self.assertEqual(self.agent("finish", "--report", REPORT)[0], 0)

    def test_the_reason_has_to_say_something_and_the_line_nothing_else(self):
        self.ends(("fees.py", FEE.replace("2", "3")))
        key = self.key()[:12]
        self.assertIn("Say why", self.asks("approve", "--no-tests", "WHY", key)[1])
        said, text = self.asks("approve", "--no-tests", "the `fees` have no tests", key)
        self.assertEqual(said, "deny")
        self.assertIn("without quotes, `$`, backticks", text)
        for line in (f'atipspec approve --no-tests "$(rm -rf x) because" {key}', f'atipspec approve --no-tests "it is `x` fine" {key}',
                     f'atipspec approve --no-tests "it is fine here"; ls', 'atipspec approve --no-tests it-is-fine-here',
                     f'atipspec approve --no-tests "it is fine here" --as ana {key}'):
            self.assertIsNone(approvals.approving(line), line)
        for line in (f'atipspec approve --no-tests "it says --seen; and more" {key}', f"atipspec approve --no-tests 'no hay pruebas aquí'"):
            self.assertEqual(approvals.approving(line)["option"], "--no-tests", line)

    def test_what_a_page_asks_for_keeps_its_own_tests(self):
        """A criterion names its test, or says that only a person can see it: there it is not enough to accept that there is none."""
        self.built()
        self.assertIsNone(self.edit("fees.py", FEE.replace("2", "3")))
        said, text = self.asks(*NO_TESTS)
        self.assertEqual(said, "deny")
        self.assertIn("AC-001", text)

    def test_the_project_or_a_rule_of_the_company_forbids_it(self):
        rule = {"id": "tests", "kind": "policy", "state": "current", "text": "Payments are tested", "scope": "workspace",
                "rules": [{"level": "LOW", "path": "fees.py", "allow_untested": False}]}
        for where in (".atipspec/workspace.json", "mem:tests"):
            with self.subTest(where):
                self.setUp()
                if where == "mem:tests":
                    self.committed(".atipspec/memory/tests.json", json.dumps(rule))
                else:
                    self.configure(allow_untested=False)
                self.ends(("fees.py", FEE.replace("2", "3")))
                self.assertIn(f"whoever accepts it: {where}", self.check()["detail"])
                self.assertNotIn("--no-tests", self.said("finish"))
                said, text = self.asks(*NO_TESTS)
                self.assertEqual(said, "deny")
                self.assertIn(where, text)

    def test_a_rule_holds_for_a_file_that_nobody_knows_who_changed(self):
        self.configure(rules=[{"level": "LOW", "path": "fees.py", "allow_untested": False}])
        self.prompt("Change this in the shop")
        self.assertIsNone(self.edit("pay.py", PAY.replace("fee(days)", "fee(days) + 1")))
        self.write("fees.py", FEE.replace("2", "300"))
        self.agent("finish")
        self.assertEqual(self.current()["unattributed_changes"], ["file:root:fees.py"])
        self.assertEqual(self.asks(*NO_TESTS)[0], "deny")
        self.configure(rules=[])

    def test_what_nobody_knows_who_changed_is_named_in_the_question(self):
        self.prompt("Change this in the shop")
        self.assertIsNone(self.edit("pay.py", PAY.replace("fee(days)", "fee(days) + 1")))
        self.write("fees.py", FEE.replace("2", "300"))
        self.agent("finish")
        self.assertIn("nobody knows who did: fees.py", self.asks(*NO_TESTS)[1])

    def test_settings_that_changed_meanwhile_are_decided_first_and_apart(self):
        """To undo with Git the commit that forbade it asks nobody: then it is no quiet way around it."""
        self.configure(allow_untested=False)
        self.prompt("Change this in the shop")
        self.assertIsNone(self.edit("fees.py", FEE.replace("2", "3")))
        path = self.root / ".atipspec/workspace.json"
        self.write(".atipspec/workspace.json", json.dumps({**json.loads(path.read_text(encoding="utf-8")), "allow_untested": True}))
        self.ws = type(self.ws).load(self.root)
        self.agent("finish")
        said, text = self.asks(*NO_TESTS)
        self.assertEqual(said, "deny")
        self.assertIn("Workspace policy or registry changed", text)
        self.assertIn("Workspace policy or registry changed", self.asks("approve", yes=True)[1])
        self.agent("finish")
        self.assertEqual(self.open(), {"behavioral tests": "BLOCKED"})  # to accept the settings was not to do without tests
        self.assertEqual(self.asks(*NO_TESTS, yes=True)[0], "ask")
        self.assertEqual(self.agent("finish")[0], 0)

    def test_it_is_forbidden_from_then_on_for_what_was_accepted(self):
        self.ends(("fees.py", FEE.replace("2", "3")))
        self.asks(*NO_TESTS, yes=True)
        self.configure(allow_untested=False)
        self.agent("finish")
        self.assertEqual(self.open()["behavioral tests"], "BLOCKED")

    def test_a_rule_never_loosens_it(self):
        from atipspec.harness.workspace import check_rule

        with self.assertRaises(AtipSpecError):
            check_rule({"level": "LOW", "allow_untested": True})
        with self.assertRaises(AtipSpecError):  # it is about how a work ends, so it would never apply
            check_rule({"level": "LOW", "action": "deploy", "allow_untested": False})

    def test_the_assistant_does_not_decide_and_the_person_can_in_their_terminal(self):
        self.ends(("fees.py", FEE.replace("2", "3")))
        key = self.key()
        with patch.object(approvals, "agent_marker", return_value="CLAUDECODE is set"), self.assertRaisesRegex(AtipSpecError, "agent session"):
            self.command("approve", key=key, no_tests=WHY, interactive=True)
        with patch.object(approvals, "agent_marker", return_value=None):
            with self.assertRaisesRegex(AtipSpecError, "Say why"):
                self.command("approve", key=key, no_tests="ok", interactive=True, approver="ana")
            self.assertEqual(self.command("approve", key=key, no_tests=WHY, interactive=True, approver="ana")["approver"], "ana")
        self.assertEqual(self.agent("finish")[0], 0)
        self.assertIn("ana accepted it", self.check()["detail"])


if __name__ == "__main__":
    unittest.main()
