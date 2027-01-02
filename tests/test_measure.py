"""scripts/measure.py: when a question to the person was needless, when a version is over a limit, and that the same code gives the same record."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import measure
from scripts.measure import ANSWERED, NOTHING, TOGETHER
from tests import everyday
from tests.everyday import BEFORE, DRAFT, FIRST_PAGE, PAGE, Everyday

DATA = Path(__file__).resolve().parent / "data"
LINE = "- AC-009: nobody waits more than an hour\n"


def kept(version):
    return json.loads((DATA / f"measures-{version}.json").read_text(encoding="utf-8"))


class Asked(Everyday):
    """The person and what they are asked, without AtipSpec: each test says what waits for them."""

    def __init__(self, root):
        super().__init__()
        self.root, self.head, self.waits = root, "1", {}

    def waiting(self):
        return self.waits

    def says(self, *_):
        return ""

    def git(self, *_):
        return self.head

    def ask(self, waits, answer="yes"):
        """Why this question is needless, or None."""
        self.waits, self.answers = waits, [answer]
        self.reaches_them("chat")
        return measure.needless(self.reached[-1], self.reached[:-1])


SPEC = {"action": "edit", "level": "LOW", "files": [f"file:root:{PAGE}"], "spec": {f"file:root:{PAGE}": "mark"}}
PUSH = {"action": "integrate", "level": "CRITICAL", "files": [], "command": "git push origin main"}


def deletes(path):
    return {"action": "delete", "level": "HIGH", "files": [f"file:root:{path}"]}


def ends(**files):
    return {"action": "edit", "level": "HIGH", "files": [], "accepts": {f"file:root:{name}.py": sha for name, sha in files.items()}}


class Needless(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.them = Asked(Path(folder.name).resolve())
        self.write("a.py", "1")
        self.write(PAGE, BEFORE)
        self.them.allowed = everyday.things(BEFORE)

    def write(self, path, text):
        file = self.them.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")

    def says(self, waits, why, answer="yes"):
        self.assertEqual(self.them.ask(waits, answer), why)

    def asks_for_another_thing(self):
        self.them.asks_for("Another thing")


class AlreadyAnswered(Needless):
    def test_the_same_after_a_yes_or_a_no(self):
        for answer in ("yes", "no"):
            with self.subTest(answer):
                self.setUp()
                self.says(PUSH, None, answer)
                self.asks_for_another_thing()
                self.says(PUSH, ANSWERED)

    def test_another_thing_is_no_answer(self):
        self.says(PUSH, None, "and what does it do?")
        self.says(PUSH, None)

    def test_the_same_line_with_another_content_is_another_question(self):
        self.says(PUSH, None)
        self.them.head = "2"
        self.asks_for_another_thing()
        self.says(PUSH, None)
        self.write("a.py", "2")
        self.says(PUSH, None)
        self.write("a.py", "1")
        self.says(PUSH, ANSWERED)  # what they answered is there again

    def test_a_file_to_delete_is_the_one_that_it_was(self):
        self.write("b.py", "1")
        self.says(deletes("a.py"), None)
        self.write("c.py", "1")
        self.says(deletes("b.py"), None)
        self.says(deletes("a.py"), ANSWERED)  # whatever else changed
        self.write("a.py", "2")
        self.says(deletes("a.py"), None)

    def test_a_page_is_what_it_asks_for(self):
        self.write(DRAFT, FIRST_PAGE)
        self.says(SPEC, None, "no")
        self.write(DRAFT, FIRST_PAGE.replace("test_priority", "test_first"))  # it names another test, and asks for the same
        self.says({**SPEC, "spec": {f"file:root:{PAGE}": "another mark"}}, ANSWERED)
        self.write(DRAFT, FIRST_PAGE.replace("calls «Eva»", "calls «Ana»"))
        self.says(SPEC, None)


class NothingNew(Needless):
    def test_what_they_accepted_in_two_questions(self):
        self.says(ends(a="1"), None)
        self.write("c.py", "1")
        self.says(ends(b="1"), None)
        self.says(ends(a="1", b="1"), NOTHING)
        self.write("c.py", "2")
        self.says(ends(a="1", b="2"), None)

    def test_what_they_refused_is_still_new(self):
        self.says(ends(a="1"), None, "no")
        self.write("c.py", "1")
        self.says(ends(b="1"), None, "no")
        self.write("c.py", "2")
        self.says(ends(a="1", b="1"), None)

    def test_a_line_of_a_teammate_and_one_of_their_own(self):
        self.write(DRAFT, FIRST_PAGE)
        self.says(SPEC, None)
        self.write(PAGE, BEFORE + LINE)
        self.them.allowed |= everyday.things(BEFORE + LINE)  # somebody else published it
        self.write(DRAFT, FIRST_PAGE + LINE)
        self.says(SPEC, NOTHING)

    def test_a_page_that_loses_what_was_accepted(self):
        self.write(PAGE, BEFORE + LINE)
        self.them.allowed |= everyday.things(BEFORE + LINE)
        self.write(DRAFT, BEFORE)
        self.says(SPEC, None)

    def test_the_sensitive_code_that_goes_with_a_page_is_new(self):
        self.write(DRAFT, BEFORE)
        self.says({**SPEC, "authorizes": {"file:root:a.py": "a rule"}}, None)

    def test_a_question_that_nothing_waits_for(self):
        self.says({}, NOTHING)

    def test_to_publish_what_they_accepted_is_another_thing(self):
        self.says(ends(a="1"), None)
        self.asks_for_another_thing()
        self.says({**PUSH, "content": {"file:root:a.py": "1"}}, None)

    def test_an_action_is_always_new(self):
        self.says(deletes("a.py"), None)
        self.write("a.py", "2")
        self.says(deletes("a.py"), None)


class WithTheOneBefore(Needless):
    def test_nothing_happened_in_between(self):
        self.says(ends(a="1"), None)
        self.says(PUSH, TOGETHER)

    def test_the_first_one_is_with_no_other(self):
        self.them.settled = self.them.content()
        self.says(PUSH, None)

    def test_what_their_yes_let_run_is_no_work(self):
        self.says(deletes("a.py"), None)
        self.them.running = True
        (self.them.root / "a.py").unlink()
        self.them.ran()
        self.says(PUSH, TOGETHER)

    def test_how_a_work_ends_is_not_known_before_it_is_written(self):
        code = {"action": "edit", "level": "CRITICAL", "files": ["file:root:a.py"], "authorizes": {"file:root:a.py": "a rule"}, "verified": True}
        self.says(code, None)
        self.them.running = True
        self.write("a.py", "2")
        self.them.ran()
        self.says(ends(a="2"), None)
        self.says({**ends(a="2"), "untested": {"reason": "Nothing to test it with"}}, TOGETHER)  # and that one, with the one of how it ends

    def test_work_in_between(self):
        self.says(ends(a="1"), None)
        self.write("b.py", "1")
        self.says(PUSH, None)

    def test_they_wrote_something_else_in_between(self):
        self.says(ends(a="1"), None)
        self.asks_for_another_thing()
        self.says(PUSH, None)
        self.says(deletes("a.py"), TOGETHER, "first tell me who uses it")
        self.says(ends(b="1"), None)


class Limits(unittest.TestCase):
    def setUp(self):
        self.was = kept("1.0.1")
        self.now = copy.deepcopy(self.was)

    def said(self, what):
        return next(its["said"] for its in measure.compare(self.was, self.now) if its["what"].startswith(what))

    def test_the_same_record_is_the_same(self):
        said = {its["what"]: its["said"] for its in measure.compare(self.was, self.now)}
        self.assertEqual({what: its for what, its in said.items() if its not in ("the same", "not measured")},
                         {"of what matters, there, %": "over the limit, as it was", "needless: nothing new": "over the limit, as it was"})

    def test_tokens(self):
        self.now["fixed_tokens"] += 1
        self.assertEqual(self.said("text that is always there"), "over the limit")
        for more, said in ((3000, "worse"), (3001, "over the limit")):
            self.now["conversations"][0]["start_characters"] = self.was["conversations"][0]["start_characters"] + more
            self.now["quality"]["start_characters"] = self.was["quality"]["start_characters"] + more
            self.assertEqual((self.said("start of a session"), self.said("the same, with 48")), (said, said))

    def test_what_costs_more_has_to_give_a_better_context(self):
        for talk in self.now["conversations"]:
            talk["tokens"] *= 2
        self.assertEqual(self.said("told in each session"), "over the limit")
        self.now["quality"]["languages"]["en"]["either"] += 1
        self.assertEqual(self.said("told in each session"), "worse")

    def test_a_real_figure_is_only_compared_when_there_are_two(self):
        self.now["real_tokens"] = {"tokens": 2200, "conversations": 2}
        self.assertEqual(self.said("used by the client"), "inside the limit")
        for was, said in ((1000, "worse"), (999, "over the limit"), (1200, "better")):
            self.was["real_tokens"] = {"tokens": was, "conversations": 1}
            self.assertEqual(self.said("used by the client"), said)

    def test_quality(self):
        both = self.now["quality"]["languages"]
        both["es"]["useful"] -= 1
        self.assertEqual(self.said("of what arrives"), "over the limit")
        for found in both.values():
            found["either"] = found["matters"]
        self.assertEqual(self.said("of what matters"), "better")

    def test_times_need_no_kept_one(self):
        took = {"p50": .1, "p95": .6, "worst": 4.5, "hooks": 9}
        self.now["times"] = {"launch": .4, "all": took}
        self.assertEqual((self.said("95 of"), self.said("the slowest")), ("inside the limit", "inside the limit"))
        took.update(p95=.7, worst=4.7)
        self.assertEqual((self.said("95 of"), self.said("the slowest")), ("over the limit", "over the limit"))

    def test_one_more_question_is_not_made_up_for_by_one_less(self):
        one, other = (next(talk for talk in self.now["conversations"] if (talk["name"], talk["client"]) == (name, "codex")) for name in ("deletion", "small_change"))
        other["questions"].append(one["questions"].pop())
        its = next(its for its in measure.compare(self.was, self.now) if its["what"] == "questions to the person")
        self.assertEqual((its["was"], its["now"], its["said"], its["where"]), (27, 27, "over the limit", ["small change, codex"]))

    def test_to_end_without_tests_has_its_own_count(self):
        self.now["conversations"][0]["questions"].append({"cause": measure.ALONE, "how": "chat", "answer": "yes", "needless": None})
        self.assertEqual((self.said("questions to the person"), self.said("questions to end")), ("the same", "worse"))

    def test_an_assistant_that_cannot_go_on_is_no_better(self):
        self.now["conversations"][2].update(questions=[], stuck="It was stopped")
        self.assertEqual((self.said("questions to the person"), self.said("conversations that did not end")), ("better", "over the limit"))

    def test_the_command_ends_with_1_when_something_is_over(self):
        for stuck, ends in ((None, 0), ("It was stopped", 1)):
            now = copy.deepcopy(self.was)
            for record in (self.was, now):  # what this version does not reach yet
                record["quality"]["languages"]["en"]["either"] = 60
                for talk in record["conversations"]:
                    talk["questions"] = [its for its in talk["questions"] if not its["needless"]]
            now["conversations"][0]["stuck"] = stuck
            with tempfile.TemporaryDirectory() as folder, patch.object(measure, "measure", return_value=now), contextlib.redirect_stdout(io.StringIO()) as out:
                file = Path(folder) / "was.json"
                file.write_text(json.dumps(self.was), encoding="utf-8")
                self.assertEqual(measure.main(["--against", str(file)]), ends, out.getvalue())


class LargeProjects(unittest.TestCase):
    def test_their_own_command_says_whether_they_are_inside(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(measure, "ROOT", Path(folder)):
            script, said = Path(folder) / "scripts/scale.py", Path(folder) / "said"
            with said.open("w", encoding="utf-8", newline="\n") as out:
                self.assertTrue(measure.sizes(Path(folder), out))
            self.assertIn("not measured", said.read_text(encoding="utf-8"))
            script.parent.mkdir()
            for ends in (0, 1):
                script.write_text(f"import os, sys\nprint(sys.argv[1:], os.environ['PYTHONPATH'])\nsys.exit({ends})\n", encoding="utf-8")
                with said.open("w", encoding="utf-8", newline="\n") as out:
                    self.assertEqual(measure.sizes(Path(folder), out), not ends)
                self.assertIn("--limits", said.read_text(encoding="utf-8"))


class TheRecord(unittest.TestCase):
    def test_those_kept_hold_every_conversation_and_no_time(self):
        for version in ("1.0.0", "1.0.1"):
            its = kept(version)
            self.assertEqual((its["version"], "times" in its), (version, False))
            self.assertEqual([(talk["name"], talk["client"]) for talk in its["conversations"]], [(name, client) for name in everyday.CONVERSATIONS for client in measure.CLIENTS])
            self.assertEqual([talk["name"] for talk in its["conversations"] if talk["stuck"] or talk["left_open"]], [])

    def test_twice_is_the_same_and_says_nothing_of_the_machine(self):
        have, had = Everyday.have, []
        with patch.object(Everyday, "have", lambda *given: had.append(have(*given)) or had[-1]):
            for given in (("feature_changed_once", "claude"), ("commit_and_push", "codex")):
                with self.subTest(given):
                    one, other = measure.conversation(given), measure.conversation(given)
                    self.assertEqual(len(one.pop("times")), len(other.pop("times")))
                    self.assertEqual(one, other)
                    self.assertEqual([text for _, text in had[-1].texts if had[-1].root.name in text], [])

    def test_each_question_has_its_cause(self):
        causes = lambda *given: [(its["cause"], its["how"]) for its in measure.conversation(given)["questions"]]
        self.assertEqual(causes("sensitive_file", "claude"), [("sensitive code, before it is written", "chat")])
        self.assertEqual(causes("deletion", "codex"), [("deletes files or unsaved work", "chat")])

    def test_a_title_at_the_start_is_in_sight_and_what_arrives_is_counted_apart(self):
        given = json.loads(measure.REQUESTS.read_text(encoding="utf-8"))
        first = next(its for its in given["requests"] if its["must"])
        title = next(its for its in given["records"] if its["id"] == first["must"][0])["text"]

        def told(ws, name, payload):
            start = payload["hook_event_name"] == "SessionStart"
            return {"hookSpecificOutput": {"additionalContext": f"Decisions:\n- {title[:50]}…" if start else f"[mem:{given['records'][-1]['id']} | current]"}}

        with patch("atipspec.harness.hooks.handle_hook", told):
            its = measure.quality(None)
        total = {key: sum(found[key] for found in its["languages"].values()) for key in ("matters", "in_sight", "arrived")}
        self.assertEqual(total, {"matters": 69, "in_sight": sum(first["must"][0] in asked["must"] for asked in given["requests"]), "arrived": 72})


if __name__ == "__main__":
    unittest.main()
