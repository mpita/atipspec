"""The made-up projects with which scripts/scale.py measures AtipSpec at each size."""

from __future__ import annotations

import contextlib
import hashlib
import io
import itertools
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import scale

TINY = (60, 6, 6, 9)  # files, specifications, decisions and yeses
# An AtipSpec that answers each event with an error, but for those before an edit, and one that fails at whatever else it is asked.
BUSY = """
import json, sys
from atipspec.cli import main
from atipspec.harness import hooks, store
works = hooks._forward
def busy(ws, name, event, payload):
    if event == "PreToolUse":
        return works(ws, name, event, payload)
    raise store.Busy("AtipSpec is busy with another command, try again.")
hooks._forward = busy
sys.exit(main())
"""
BROKEN = """
import sys
from atipspec.cli import main
if sys.argv[1] in %r:
    sys.exit("AtipSpec: error: database disk image is malformed")
sys.exit(main())
"""


def written(folder, seed=7):
    """What a made-up project has: {the name of a file: what it says}."""
    root = Path(folder) / str(seed)
    scale.make(root, *TINY[:3], seed)
    scale.agree(root, TINY[3], seed)
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


class MadeUpProjects(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())

    def test_the_same_seed_gives_the_same_files_in_any_machine(self):
        files = written(self.folder)
        said = b"".join(name.encode() + b"\n" + files[name] for name in sorted(files))
        # It is another one only when the generator changes: then what was measured before cannot be compared.
        self.assertEqual(hashlib.sha256(said).hexdigest()[:16], "1ec198286bf6a09c")
        self.assertNotEqual(files["app/billing/rules/account.py"], written(self.folder, 8)["app/billing/rules/account.py"])

    def test_it_has_what_a_project_has(self):
        files = {name: content.decode() for name, content in written(self.folder).items()}
        self.assertEqual([sum(name.startswith(folder) for name in files) for folder in (".atipspec/specs/", ".atipspec/decisions/", ".atipspec/agreed/")],
                         list(TINY[1:]))
        self.assertEqual(len(files), sum(TINY) + 1)
        modules = {name: text for name, text in files.items() if name.startswith("app/")}
        for name, text in modules.items():
            compile(text, name, "exec")
        self.assertGreater(sum(text.count("\n") for text in modules.values()) / len(modules), 80)
        # What a page or an import names is there, and some imports are of another folder.
        for name, text in files.items():
            for word in re.findall(r"(?:app|tests)/[\w/]+\.py", text):
                self.assertIn(word, files, name)
            for word in re.findall(r"(?m)^from (app[\w.]+) import", text):
                self.assertIn(word.replace(".", "/") + ".py", files, name)
        self.assertRegex(files["app/orders/rules/box.py"], r"(?m)^from app\.billing\.rules")

    def test_a_decision_does_not_discard_what_it_chooses(self):
        for number in range(50):
            text = "\n".join(scale.decision(scale.random.Random(number), number, [0, 1, 2]))
            self.assertNotEqual(*re.search(r"are kept in (.*)\n[^\n]*\nInstead of: (.*), which", text).groups())

    def test_so_many_drafts_wait(self):
        root = Path(self.folder)
        scale.make(root, *TINY[:3])
        scale.propose(root, 8)
        self.assertEqual(len(list((root / ".atipspec/drafts").glob("*.md"))), 8)  # of the 6 pages that there are, and 2 new ones
        self.assertEqual(len(list((root / ".atipspec/drafts").glob("new-*.md"))), 2)


class Limits(unittest.TestCase):
    def row(self, **fields):
        return {"size": "medium", "part": "events", "what": "request", "with": "", "event": True, "times": 20, "p95": 0.9, "worst": 1.2, "late": 0,
                "refused": [], **fields}

    def test_each_limit_that_is_not_met_is_named(self):
        self.assertEqual(scale.over([self.row()]), [])
        self.assertEqual(scale.over([self.row(), self.row(p95=1.4)]), ["medium, request: 95 of 100 take up to 1.4 s, and the limit is 1 s"])
        self.assertEqual(scale.over([self.row(size="large", p95=1.4)]), [])
        self.assertEqual(scale.over([self.row(worst=6.0, late=1)]), ["medium, request: 1 of 20 took more than 5 s, up to 6.0 s, and none may"])

    def test_with_the_yeses_the_limits_are_the_same(self):
        self.assertEqual(scale.over([self.row(part="agreed", p95=4.8, worst=4.9, **{"with": "1000 yeses"})]),
                         ["medium, request, 1000 yeses: 95 of 100 take up to 4.8 s, and the limit is 1 s"])

    def test_what_is_refused_is_no_answer(self):
        self.assertEqual(scale.over([self.row(refused=["It is busy."])]), ["medium, request: 1 of 20 refused, such as: It is busy."])

    def test_with_drafts_or_more_sessions_only_the_longest_counts(self):
        self.assertEqual(scale.over([self.row(part="drafts-20", p95=4.0, worst=4.0, **{"with": "20 drafts"})]), [])
        self.assertEqual(len(scale.over([self.row(part="together", p95=4.0, worst=5.1, late=1, **{"with": "8 at once"})])), 1)

    def test_what_the_assistant_runs_has_no_limit(self):
        self.assertEqual(scale.over([self.row(), self.row(part="commands", what="verify", event=False, p95=9.0, worst=9.0, late=20)]), [])

    def test_too_few_times_is_no_success(self):
        self.assertEqual(scale.few([self.row(), self.row(part="commands", event=False, times=1), self.row(part="drafts-20", times=1)]), [])
        self.assertEqual(scale.few([self.row(), self.row(what="end of a response", times=3)]),
                         ["medium, events: something was done only 3 times, and it takes 20 to say how long 95 of 100 take"])
        self.assertEqual(scale.few([self.row(part="together", times=400), self.row(part="together", times=600)]), [])
        self.assertEqual(scale.few([self.row(part="together", times=100), self.row(part="together", times=19)]),
                         ["medium, together: 119 events, and with fewer than 1000 the next time may find one that goes wrong"])

    def test_what_is_not_known_is_not_a_0(self):
        sample = {"ended": 0, "seconds": 0.5, "characters": 9, "refused": None, "gave_up": False, "processor": None, "mib": None}
        row, = scale.rows_of("medium", "events", {("request", ""): [sample]})
        self.assertEqual((row["processor"], row["mib"], row["characters"]), (None, None, 9))
        self.assertEqual(scale.table([row]).split("\n")[1].split()[-3:], ["-", "-", "9"])


class Measured(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(scale.SIZES, tiny=TINY))

    def instead(self, program):
        """What is measured is ``program``, in place of AtipSpec."""
        file = self.folder / "program.py"
        file.write_text(program, encoding="utf-8", newline="\n")
        return patch.object(scale, "ATIPSPEC", (sys.executable, "-P", str(file)))

    def main(self, *args):
        """How it ends, its record and what else it says."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = scale.main(["tiny", "--times", "1", "--json", "--keep", str(self.folder / "keep"), *args])
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_a_small_project_from_end_to_end(self):
        with patch.dict(scale.LIMITS, tiny=0.001):
            code, record, said = self.main("--limits", "--part", "reading", "--part", "events", "--part", "agreed")
        rows = {(row["part"], row["what"], row["with"]): row for row in record["rows"]}
        self.assertEqual([row for row in record["rows"] if row["gave_up"] or row["refused"]], [])
        for what in ("start of a session", "request", "before the first edit", "after an edit", "before the next edit", "end of a response"):
            row = rows["events", what, ""]
            self.assertTrue(row["event"] and 0 < row["p50"] <= row["p95"] <= row["worst"], row)
        self.assertGreater(rows["events", "start of a session", ""]["characters"], 100)
        self.assertGreater(rows["events", "request", ""]["characters"], 100)  # it is about something that was decided
        self.assertFalse(rows["reading", "first reading", ""]["event"])
        for what in ("git status", "reading again, nothing changed", "request", "before the first edit"):  # with the yeses, and without them
            self.assertEqual([rows["agreed", what, f"{yeses} yeses"]["times"] for yeses in (0, 9)], [1, 1])
        # Nothing takes so little: each one is named, and it ends with 1.
        self.assertEqual(code, 1)
        self.assertIn("tiny, request: 95 of 100 take up to", said)
        self.assertIn("There is no limit for this: tiny, reading", said)

    def test_an_error_is_no_answer(self):
        with self.instead(BUSY):
            rows = {row["what"]: row for row in scale.measure("tiny", "events", 1, 1, self.folder / "keep")["rows"]}
        named = " ".join(scale.over(rows.values()))
        for what in ("start of a session", "request", "after an edit"):
            self.assertIn("is busy", rows[what]["refused"][0])
            self.assertIn(f"tiny, {what}: ", named)
        self.assertEqual(len(rows["end of a response"]["refused"]), 1)  # it answers the same as when there is nothing to say
        self.assertEqual(rows["before the first edit"]["refused"], [])

    def test_a_command_that_fails_is_not_measured(self):
        with self.instead(BROKEN % (["verify"],)):
            code, record, said = self.main("--part", "reading", "--part", "commands")
        self.assertEqual((code, {row["part"] for row in record["rows"]}), (1, {"reading"}))  # what was measured before is there
        self.assertIn("database disk image is malformed", record["failed"][0])
        self.assertIn("Failed: tiny, commands: ", said)

    def test_a_project_that_could_not_be_read_is_not_kept(self):
        with self.instead(BROKEN % (["index"],)), self.assertRaises(scale.Failed):
            scale.made("tiny", self.folder / "keep")
        self.assertEqual([*(self.folder / "keep").iterdir()], [])

    def test_there_are_modules_for_any_number_of_times(self):
        project = Mock(root=self.folder, modules=[self.folder / f"{name}.py" for name in "abc"])
        for path in project.modules:
            path.write_bytes(b"")
        (self.folder / ".atipspec").mkdir()
        project.run.side_effect = lambda what, *_, **__: (self.folder / ".atipspec/index.db").write_bytes(b"")
        scale.commands(project, 50, 60)
        scale.reading(project, 50, 60)
        self.assertEqual(project.run.call_count, 5 * 50)

    def test_an_assistant_thinks_for_as_long_each_time_that_it_is_measured(self):
        def waits():
            project = scale.Project(Path(tempfile.mkdtemp(dir=self.folder)))
            project.thinks = scale.THINKS
            answer = ("{}", {"gave_up": False, "ended": 0, "refused": None})
            with patch.object(project, "run", return_value=answer), patch.object(project, "done", side_effect=itertools.count()), patch.object(scale.time, "sleep") as sleep:
                for session in ("session-1", "session-2"):
                    project.event("request", "UserPromptSubmit", session)
            return [call.args[0] for call in sleep.call_args_list]

        self.assertEqual(waits(), waits())
        self.assertEqual(len({*waits()}), 2)

    def test_what_arrives_of_what_matters_among_other_decisions(self):
        for decisions, form in ((48, "memory"), (150, "pages")):
            found = scale.quality(decisions, form)
            self.assertEqual(found["decisions"], decisions)
            self.assertTrue(30 <= found["arrives, of 100"] <= 100, found)
            self.assertGreater(found["characters"], found["characters of no use"])

    def test_all_that_is_not_about_the_request_is_of_no_use(self):
        found, answers = scale.quality(48), scale.handle_hook
        noise = " nothing" * 100

        def noisy(ws, name, event):
            reply = answers(ws, name, event)
            if event["hook_event_name"] == "UserPromptSubmit":
                own = reply.setdefault("hookSpecificOutput", {"additionalContext": ""})
                own["additionalContext"] += noise
            return reply

        with patch.object(scale, "handle_hook", noisy):
            more = scale.quality(48)
        self.assertEqual(more["arrives, of 100"], found["arrives, of 100"])
        for name in ("characters of no use", "characters when nothing is about it"):
            self.assertAlmostEqual(more[name] - found[name], len(noise), delta=1)
        self.assertEqual(more["quiet when nothing is about it"][:5], "0 of ")
