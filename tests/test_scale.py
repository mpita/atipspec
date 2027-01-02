"""The made-up projects with which scripts/scale.py measures AtipSpec at each size."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import scale

TINY = (60, 6, 6, 9)  # files, specifications, decisions and yeses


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


    def test_so_many_drafts_wait(self):
        root = Path(self.folder)
        scale.make(root, *TINY[:3])
        scale.propose(root, 8)
        self.assertEqual(len(list((root / ".atipspec/drafts").glob("*.md"))), 8)  # of the 6 pages that there are, and 2 new ones
        self.assertEqual(len(list((root / ".atipspec/drafts").glob("new-*.md"))), 2)


class Limits(unittest.TestCase):
    def row(self, **fields):
        return {"size": "medium", "part": "events", "what": "request", "with": "", "event": True, "times": 20, "p95": 0.9, "worst": 1.2, "refused": [],
                **fields}

    def test_each_limit_that_is_not_met_is_named(self):
        self.assertEqual(scale.over([self.row()]), [])
        self.assertEqual(scale.over([self.row(), self.row(p95=1.4)]), ["medium, request: 95 of 100 take up to 1.4 s, and the limit is 1 s"])
        self.assertEqual(scale.over([self.row(size="large", p95=1.4)]), [])
        self.assertEqual(scale.over([self.row(worst=6.0)]), ["medium, request: one took 6.0 s, and none may take more than 5 s"])

    def test_what_is_refused_is_no_answer(self):
        self.assertEqual(scale.over([self.row(refused=["It is busy."])]), ["medium, request: 1 of 20 refused, such as: It is busy."])
    def test_a_decision_does_not_discard_what_it_chooses(self):
        for number in range(50):
            text = "\n".join(scale.decision(scale.random.Random(number), number, [0, 1, 2]))
            self.assertNotEqual(*re.search(r"are kept in (.*)\n[^\n]*\nInstead of: (.*), which", text).groups())

    def test_with_drafts_or_more_sessions_only_the_longest_counts(self):
        self.assertEqual(scale.over([self.row(part="drafts-20", p95=4.0, worst=4.0, **{"with": "20 drafts"})]), [])
        self.assertEqual(len(scale.over([self.row(part="together", p95=4.0, worst=5.1, **{"with": "8 at once"})])), 1)

    def test_what_the_assistant_runs_has_no_limit_and_nothing_measured_is_no_success(self):
        slow = self.row(part="commands", what="verify", event=False, p95=9.0, worst=9.0)
        self.assertEqual(scale.over([self.row(), slow]), [])
        self.assertEqual(scale.over([slow]), ["nothing that a client sends was measured"])


class Measured(unittest.TestCase):
    def test_a_small_project_from_end_to_end(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.dict(scale.SIZES, tiny=TINY), patch.dict(scale.LIMITS, tiny=0.001), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = scale.main(["tiny", "--times", "1", "--json", "--limits", "--part", "reading", "--part", "events", "--part", "agreed"])
        record = json.loads(out.getvalue())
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
        self.assertIn("tiny, request: 95 of 100 take up to", err.getvalue())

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
