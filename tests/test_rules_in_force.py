"""A rule of the project changes with a yes of a person, whatever way the assistant takes to write it."""

import json
import unittest

from atipspec.harness.memory import remember
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_natural_work import Counted

RULE = {"id": "data", "kind": "constraint", "state": "current", "scope": "workspace", "text": "All the data lives in MongoDB.", "links": []}
FILE = ".atipspec/memory/data.json"


class RulesInForce(Counted):
    def setUp(self):
        super().setUp()
        remember(self.ws, RULE)
        self.git("add", "-A")
        self.git("commit", "-qm", "rules")
        self.command("index")

    def held(self):
        return json.loads((self.root / FILE).read_text(encoding="utf-8"))

    def given(self, **changes):
        path = self.root / ".atipspec/tmp/entity.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**RULE, **changes}), encoding="utf-8")
        return ".atipspec/tmp/entity.json"

    def test_an_assistant_does_not_change_or_retire_one_with_a_command(self):
        for session, name in (CLAUDE, CODEX):
            for changes in ({"text": "The data lives anywhere."}, {"state": "discarded"}, {"scope": "repo:root"}):
                with self.subTest(name, **changes):
                    code, text = self.agent("workspace", "remember", self.given(**changes), session=session, name=name)
                    self.assertEqual((code, self.held()), (1, RULE))
                    self.assertIn("a person decides before it changes", text)
                    self.assertIn(FILE, text)

    def test_nor_puts_another_one_in_its_place(self):
        code, text = self.agent("workspace", "remember", self.given(id="anywhere", text="The data lives anywhere.", links=[{"type": "supersedes", "to": "mem:data"}]))
        self.assertEqual((code, (self.root / ".atipspec/memory/anywhere.json").exists()), (1, False))
        self.assertIn(FILE, text)

    def test_what_changes_no_rule_goes_on_as_before(self):
        """It is looked at when the work ends, as in 1.0.0."""
        for changes in ({}, {"id": "maybe", "state": "proposed", "links": [{"type": "supersedes", "to": "mem:data"}]}, {"id": "names", "text": "Names are never logged."}, {"id": "queue", "kind": "decision", "text": "The queue lives in MongoDB."}):
            with self.subTest(**changes):
                self.setUp()
                code, text = self.agent("workspace", "remember", self.given(**changes))
                self.assertEqual(code, 0, text)
                self.assertTrue((self.root / f".atipspec/memory/{changes.get('id', 'data')}.json").is_file())
                self.assertEqual(self.held(), RULE)

    def test_a_person_changes_it_in_their_terminal(self):
        code, text = self.cli_as(["workspace", "remember", self.given(text="The data lives in PostgreSQL.")], person=True)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.held()["text"], "The data lives in PostgreSQL.")

    def test_with_the_editor_they_are_asked_before(self):
        for changes in ({"text": "The data lives anywhere."}, {"state": "discarded"}):
            with self.subTest(**changes):
                self.setUp()
                self.prompt("Tidy the rules")
                self.assertIsNotNone(self.edit(FILE, json.dumps({**RULE, **changes})))
                self.assertEqual((len(self.asked), self.held()), (1, RULE), self.asked)


if __name__ == "__main__":
    unittest.main()
