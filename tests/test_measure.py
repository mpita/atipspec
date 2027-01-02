"""scripts/measure.py: when a question to the person was needless, when a version is over a limit, and that the same code gives the same record."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.harness.context import Budget
from scripts import measure
from scripts.measure import ANSWERED, NOTHING, TOGETHER
from tests import everyday, test_acceptance
from tests.everyday import BEFORE, DRAFT, FIRST_PAGE, PAGE, WHO_LOOKS, Everyday, to_ask

DATA = Path(__file__).resolve().parent / "data"
LINE = "- AC-009: nobody waits more than an hour\n"


SPECIFICATION = "what a specification asks for"
SHOWS = "Nobody accepted it yet"  # with this begins what the assistant is told of a proposal


def another(changes):
    """Another version of the hooks: ``changes`` has each event, and what is told in it, and returns what it tells."""
    handle = test_acceptance.handle_hook

    def told(ws, name, payload):
        reply = handle(ws, name, payload)
        said = reply.get("hookSpecificOutput", {})
        text = changes(payload, said.get("additionalContext", ""))
        return reply if text == said.get("additionalContext", "") else {"hookSpecificOutput": {"hookEventName": payload["hook_event_name"], "additionalContext": text}} if text else {}
    return patch.object(test_acceptance, "handle_hook", told)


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
        self.reaches_them("its own words" if waits.get("words") else "chat", waits)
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

    def test_what_the_assistant_asks_in_its_own_words(self):
        self.says({"words": WHO_LOOKS}, None)
        self.asks_for_another_thing()
        self.says({"words": "Ask them how urgent it is"}, None)
        self.says({"words": WHO_LOOKS}, ANSWERED)
        self.write("a.py", "2")
        self.says({"words": WHO_LOOKS}, None)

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

    def row(self, what):
        return next(its for its in measure.compare(self.was, self.now) if its["what"].startswith(what))

    def said(self, what):
        return self.row(what)["said"]

    def talk(self, name, client="codex"):
        return next(talk for talk in self.now["conversations"] if (talk["name"], talk["client"]) == (name, client))

    def runs(self, *more):
        """The command with both records: what it says, and how it ends."""
        with tempfile.TemporaryDirectory() as folder, patch.object(measure, "measure", side_effect=AssertionError("it measured")), contextlib.redirect_stdout(io.StringIO()) as out:
            files = [Path(folder) / name for name in ("now.json", "was.json")]
            for file, record in zip(files, (self.now, self.was)):
                file.write_text(json.dumps(record), encoding="utf-8")
            code = measure.main(["--record", str(files[0]), "--against", str(files[1]), *more])
        return out.getvalue(), code

    def test_the_same_record_is_the_same(self):
        said = {its["what"]: its["said"] for its in measure.compare(self.was, self.now)}
        self.assertEqual({what: its for what, its in said.items() if its not in ("the same", "not measured")},
                         {"of what matters, there, %": "over the limit, as it was", "needless: nothing new": "over the limit, as it was"})
        said, code = self.runs()
        self.assertEqual((said.splitlines()[-3:], code), (["Over the limit, new or worse: none", "Over the limit already, and no worse: of what matters, there, %; needless: nothing new", "Questions that are gone: none"], 1))

    def test_what_was_over_the_limit_says_whether_it_is_worse(self):
        both = self.now["quality"]["languages"].values()
        for to, said in ((.26, "over the limit, and worse"), (1.5, "over the limit, and better")):
            for found, was in zip(both, self.was["quality"]["languages"].values()):
                found["either"] = int(was["either"] * to)
            self.assertEqual(self.said("of what matters"), said)
        questions = [its for talk in self.now["conversations"] for its in talk["questions"]]
        for its in questions:
            its["needless"] = NOTHING
        self.assertEqual((self.row("needless: nothing")["now"], self.said("needless: nothing")), (len(questions), "over the limit, and worse"))
        self.assertIn("now in: new feature, claude", self.row("needless: nothing")["where"])
        said, _ = self.runs()
        self.assertEqual(said.splitlines()[-3:-1], ["Over the limit, new or worse: needless: nothing new", "Over the limit already, and no worse: of what matters, there, %"])
        for its in questions[1:]:
            its["needless"] = None
        questions[0]["needless"] = NOTHING
        self.assertEqual(self.said("needless: nothing"), "over the limit, and better")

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
        for found in both.values():
            found.update(arrived=0, useful=0)
        self.assertEqual((self.row("of what arrives")["now"], self.said("of what arrives")), (None, "nothing arrives"))

    def test_times_need_no_kept_one(self):
        took = {"p50": .1, "p95": .6, "worst": 4.5, "hooks": 9}
        self.now["times"] = {"launch": .4, "all": took}
        self.assertEqual((self.said("95 of"), self.said("the slowest")), ("inside the limit", "inside the limit"))
        took.update(p95=.7, worst=4.7)
        self.assertEqual((self.said("95 of"), self.said("the slowest")), ("over the limit", "over the limit"))

    def test_one_more_question_is_not_made_up_for_by_one_less(self):
        self.talk("small_change")["questions"].append(self.talk("deletion")["questions"].pop())
        its = self.row("questions to the person")
        self.assertEqual((its["was"] - its["now"], its["said"], its["where"]),
                         (0, "over the limit", ["more in: small change, codex", "no longer asked: deletes files or unsaved work, in deletion, codex"]))

    def test_fewer_questions_are_better_only_if_they_were_needless(self):
        self.talk("change_of_a_teammate")["questions"].pop()
        its = self.row("questions to the person")
        self.assertEqual((its["said"], its["where"]), ("better", [f"no longer asked: {SPECIFICATION}, in change of a teammate, codex. It was needless"]))
        self.talk("commit_and_push")["questions"].clear()
        its = self.row("questions to the person")
        self.assertEqual((its["said"], its["where"][1]), ("fewer: look at which", "no longer asked: publishes or merges work, in commit and push, codex"))
        self.talk("without_tests")["questions"].clear()
        self.assertEqual((self.said("questions to end"), self.row("questions to end")["where"]), ("fewer: look at which", ["no longer asked: to end without tests, in without tests, codex"]))
        self.assertEqual(self.runs()[0].splitlines()[-1], "Questions that are gone: questions to the person; questions to end without tests")

    def test_the_needed_one_of_two_with_the_same_cause_is_gone(self):
        del self.talk("change_of_a_teammate")["questions"][0]
        self.assertEqual(self.row("questions to the person")["where"], [f"no longer asked: {SPECIFICATION}, in change of a teammate, codex"])

    def test_a_question_in_the_place_of_another(self):
        self.talk("commit_and_push")["questions"][0]["cause"] = "deletes files or unsaved work"
        self.assertEqual(self.said("questions to the person"), "not the same: look at which")

    def test_conversations_that_are_in_one_record(self):
        gone = self.now["conversations"].pop(0)
        its = measure.compare(self.was, self.now)[-1]
        self.assertEqual((its["said"], its["where"], self.runs()[1]), ("over the limit", ["not in the new record: small change, claude"], 1))
        needless = {"cause": SPECIFICATION, "how": "chat", "answer": "yes", "needless": ANSWERED}
        self.now["conversations"] += [gone, {**copy.deepcopy(gone), "name": "a_new_one", "questions": [needless] * 5, "stuck": "It was stopped"}]
        its = measure.compare(self.was, self.now)[-1]
        self.assertEqual((its["said"], its["where"]), ("better", ["only in the new record: a new one, claude"]))
        self.assertEqual((self.said("questions to the person"), self.said("conversations that did not")), ("the same", "over the limit"))
        its = self.row("needless: already")
        self.assertEqual((its["now"], its["said"], its["where"]), (5, "over the limit", ["now in: a new one, claude"] * 5))

    def test_to_end_without_tests_has_its_own_count(self):
        self.now["conversations"][0]["questions"].append({"cause": measure.ALONE, "how": "chat", "answer": "yes", "needless": None})
        self.assertEqual((self.said("questions to the person"), self.said("questions to end")), ("the same", "worse"))

    def test_an_assistant_that_cannot_go_on_is_no_better(self):
        self.now["conversations"][2].update(questions=[], stuck="It was stopped")
        self.assertEqual((self.said("questions to the person"), self.said("conversations that did not end")), ("fewer: look at which", "over the limit"))

    def test_two_kept_records_are_compared_and_nothing_is_measured(self):
        self.was["real_tokens"], self.now["real_tokens"] = {"tokens": 1000, "conversations": 1}, {"tokens": 2300, "conversations": 2}
        said, _ = self.runs()
        self.assertRegex(said, r"used by the client, tokens +1000 +1150 +over the limit +10 % more")
        self.assertRegex(said, r"2\. Real tokens +1150 ")
        self.assertNotIn("Measured in", said)
        for more in (["--sizes"], ["--keep", "x"], ["--code", "x"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                measure.main(["--record", "x", *more])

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

    def test_nothing_is_written_in_the_checkout_that_is_measured(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(measure, "ROOT", Path(folder)), patch.dict(os.environ):
            os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
            code, script = Path(folder) / "code", Path(folder) / "scripts/scale.py"
            for file, text in ((code / "its_module.py", ""), (script, "import its_module\n")):
                file.parent.mkdir()
                file.write_text(text, encoding="utf-8")
            with (Path(folder) / "said").open("w", encoding="utf-8") as out:
                self.assertTrue(measure.sizes(code, out))
            self.assertEqual([path.name for path in code.iterdir()], ["its_module.py"])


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

    def test_a_proposal_shows_what_it_was_told_to_show(self):
        its = measure.conversation(("new_feature", "claude"))
        self.assertEqual((its["tokens_when_stopped"], its["stuck"]), (0, None))
        less = measure.conversation(("proposal_that_says_less", "claude"))
        self.assertGreater(less["tokens_when_stopped"], 0)
        with another(lambda payload, text: "" if SHOWS in text else text):  # a version that does not tell it is no better for it
            silent = measure.conversation(("new_feature", "claude"))
        self.assertGreater(silent["tokens_when_stopped"], 0)
        self.assertEqual(silent["questions"], its["questions"])

    def test_what_stopped_it_is_what_is_counted_as_that(self):
        self.assertEqual(measure.conversation(("deletion", "claude"))["tokens_when_stopped"], 0)  # the task is told before the call, and the call runs
        have, had = Everyday.have, []
        with patch.object(Everyday, "have", lambda *given: had.append(have(*given)) or had[-1]):
            its = measure.conversation(("without_tests", "claude"))
        before = [text for event, text in had[0].texts if event == "PreToolUse"]
        self.assertEqual(had[0].stops, before[1:])  # the first one only tells it the task
        self.assertIn("Do you accept that it ends without tests?", before[1])
        self.assertEqual(its["tokens_when_stopped"], Budget.estimate(before[1]))

    def test_a_session_that_is_told_nothing_is_one(self):
        for silent in (("startup", "compact"), ("compact",)):
            with self.subTest(silent), another(lambda payload, text: "" if payload.get("source") in silent else text):
                its = measure.conversation(("after_a_compaction", "claude"))
                self.assertEqual((its["sessions"], its["start_characters"] == 0), (2, "startup" in silent))

    def test_a_question_in_the_words_of_the_assistant(self):
        causes = lambda: [(its["cause"], its["how"], its["needless"]) for its in measure.conversation(("nobody_said_who_looks", "codex"))["questions"]]
        words = "its own words"
        self.assertEqual(causes(), [(WHO_LOOKS, words, None), (SPECIFICATION, "chat", TOGETHER)])
        urgent = "Ask them first how urgent this is, and wait for their answer"
        with another(lambda payload, text: f"{text}\n{urgent}." if SHOWS in text else text):
            self.assertEqual(causes()[:2], [(WHO_LOOKS, words, None), (urgent, words, TOGETHER)])

    def test_what_is_no_question_for_the_person(self):
        for told in ("Run nothing to ask them, and use no other tool.", "Not theirs  never ask the person to review it", "Do not ask them before in the chat.",
                     "Is it apart? If you cannot tell, ask them which.", 'Or          no test can be run? Ask them why: atipspec approve --no-tests "WHY"'):
            self.assertEqual(to_ask(told), [], told)
        self.assertEqual(to_ask("The request is ambiguous. Ask the person what exactly has to change.\nAsk them: 1. one"), ["Ask the person what exactly has to change", "Ask them"])


class InSight(unittest.TestCase):
    """What counts as known by the assistant, in versions made up for it."""

    def setUp(self):
        given = json.loads(measure.REQUESTS.read_text(encoding="utf-8"))
        self.records, self.requests = given["records"], given["requests"]

    def total(self, start="", asked=""):
        with patch("atipspec.harness.hooks.handle_hook", lambda ws, name, payload: {"hookSpecificOutput": {"additionalContext": start if payload["hook_event_name"] == "SessionStart" else asked}}):
            its = measure.quality(None)
        return {key: sum(found[key] for found in its["languages"].values()) for key in ("arrives", "in_sight", "either", "arrived", "useful")}

    def test_a_title_at_the_start_is_in_sight_and_what_arrives_is_counted_apart(self):
        first = next(its for its in self.requests if its["must"])["must"][0]
        text = next(its for its in self.records if its["id"] == first)["text"]
        seen = sum(first in asked["must"] for asked in self.requests)
        self.assertEqual(self.total(f"Decisions:\n- {text[:50]}…", f"[mem:{self.records[-1]['id']} | current]"), {"arrives": 0, "in_sight": seen, "either": seen, "arrived": 72, "useful": 0})

    def test_a_list_with_no_text_says_nothing(self):
        nothing = dict.fromkeys(("arrives", "in_sight", "either", "arrived", "useful"), 0)
        names = "\n".join(its["id"] for its in self.records)
        for start in (names, "\n".join(its["text"][:30] for its in self.records)):
            self.assertEqual(self.total(start), nothing)
        its = self.total("", " ".join(f"mem:{its['id']}" for its in self.records))
        self.assertEqual(its, {**nothing, "arrived": 72 * 48})
        self.assertEqual(self.total("", "\n".join(its["text"] for its in self.records))["arrives"], 69)


if __name__ == "__main__":
    unittest.main()
