"""Small ways past a check: an envelope that cannot be read, a task of somebody who is still there, a key that is not hidden,
text that does not say what it seems, a state that is not of AtipSpec and a link that nothing follows."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.errors import AtipSpecError
from atipspec.harness import clients, integrations
from atipspec.harness.integrations import setup_project
from atipspec.harness.store import clean_command, clean_text
from tests.test_everyday_projects import APP, Projects

ROOT = Path(__file__).resolve().parents[1]
# It turns the line around, has no width, and moves the cursor of a terminal.
ODD = "a\u202eb\u200bc\x1b[2Jd"


class Doors(Projects):
    def process(self, *argv, given=b"", **env):
        return subprocess.run([sys.executable, "-P", "-m", "atipspec", *argv], cwd=self.root, input=given, capture_output=True, timeout=60,
                              check=False, env={**{k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}, "PYTHONPATH": str(ROOT),
                                   "LC_ALL": "en_US.UTF-8", "PYTHONUTF8": "0", **env})

    def test_an_envelope_that_is_not_utf8_is_judged(self):
        self.start("plain", "claude")
        call = json.dumps({"session_id": "claude-1", "hook_event_name": "PreToolUse", "cwd": str(self.root), "tool_name": "Bash",
                           "tool_input": {"command": "rm -rf docs # XX"}, "permission_mode": "bypassPermissions", "tool_use_id": "t"})
        done = self.process("hook", "claude", given=call.encode().replace(b"XX", b"\xff\xfe"))
        self.assertEqual((done.returncode, "deny" in done.stdout.decode()), (0, True), done.stderr)
        done = self.process("hook", "claude", given=b'{"hook_event_name": "PreToolUse", \xff')
        self.assertEqual((done.returncode, done.stdout), (2, b""))

    def test_a_task_that_stopped_in_a_live_session_is_listed_and_not_taken(self):
        self.start("plain", "claude")
        self.prompt("Correct the title", *self.at)
        self.change("README.md", "# Mine\n")
        self.hook("Interrupt", *self.at)
        key = self.tasks()[0]["id"][:12]
        self.assertEqual(self.tasks()[0]["status"], "interrupted")
        self.hook("SessionStart", "codex-1", "codex", source="startup")
        self.prompt("Go on", "codex-1", "codex")
        code, text = self.agent("resume", session="codex-1", name="codex")
        self.assertEqual(code, 1)
        self.assertIn(f"atipspec resume {key}", text)
        self.assertIn("Correct the title", text)
        self.hook("SessionEnd", *self.at)  # nobody is there any more
        self.assertEqual(self.agent("resume", session="codex-1", name="codex")[0], 0)

    def test_a_paused_one_is_taken_although_its_session_is_there(self):
        self.start("plain", "claude")
        self.prompt("Correct the title", *self.at)
        self.change("README.md", "# Mine\n")
        self.command("checkpoint", key=self.tasks()[0]["id"])
        self.prompt("Go on", "codex-1", "codex")
        self.assertEqual(self.agent("resume", session="codex-1", name="codex")[0], 0)

    def test_a_key_of_google_is_hidden(self):
        key = "AIza" + "SyD-1234567890abcdefghijklmnopqrstu"
        for said in (clean_text(f"use {key} for the map"), clean_command(f"curl 'https://x.example/?key={key}'")):
            self.assertNotIn(key[4:], said)

    def test_what_is_not_seen_is_written_as_its_code(self):
        self.start("plain", "claude")
        self.write("odd.py", f"def find():\n    '''{ODD}'''\n    return 1\n")
        self.command("index")
        self.prompt(f"Correct {ODD}", *self.at)
        self.change("odd.py", f"def find():\n    '''{ODD} and more'''\n    return 2\n")
        key = self.tasks()[0]["id"]
        for argv in (("context", "find"), ("workspace", "search", "find"), ("search", "find", "--json"), ("task", "show", key, "--json")):
            with self.subTest(argv):
                code, text = self.cli_as(argv)
                self.assertEqual(code, 0, text)
                self.assertNotRegex(text, "[\u202e\u200b\x1b]")
                found = json.loads(text)
        self.assertEqual(found["goal"], self.tasks()[0]["goal"])  # and a program reads the same
        code, text = self.cli_as(("workspace", "search", "find"))
        self.assertTrue(any(ODD in str(hit) or "\u202e" in hit["excerpt"] for hit in json.loads(text)), text)
        code, text = self.agent("review", "--task")
        packet = (self.root / re.search(r"\.atipspec/tmp/\S+\.md", text)[0]).read_text(encoding="utf-8")
        self.assertNotRegex(packet, "[\u202e\u200b\x1b]")
        self.assertIn(r"\u202e", packet)

    def test_init_does_not_say_that_it_is_ready_when_it_cannot_work(self):
        found = clients.Detection(True, "9.9.9", clients.State.SUPPORTED)
        for name, makes in (("a link", lambda path: path.symlink_to(self.root / "elsewhere.db")), ("of another program", self.foreign),
                            ("no database", lambda path: path.write_text("text " * 1000, encoding="utf-8"))):
            with self.subTest(name), patch.object(integrations, "detect", return_value=found), patch("shutil.which", return_value="/bin/claude"):
                self.start("plain", "claude")
                state = self.root / ".atipspec/state.db"
                for file in self.root.glob(".atipspec/state.db*"):
                    file.unlink()
                makes(state)
                with patch("builtins.print") as said, self.assertRaisesRegex(AtipSpecError, "cannot work here yet"):
                    setup_project(self.root)
                self.assertNotIn("ready", str(said.mock_calls))

    def foreign(self, path):
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE theirs(x)")
        db.commit()
        db.close()

    def test_a_new_link_is_said_at_the_end(self):
        self.start("link", "claude")
        for made in (False, True):
            with self.subTest(made=made):
                self.prompt("Correct the title", *self.at)
                self.change("README.md", f"# Mine {made}\n")
                if made:
                    self.line("ln -s app.py api.py", lambda: (self.root / "api.py").symlink_to("app.py"))
                receipt = self.command("finish", key=self.tasks()[0]["id"])
                self.assertEqual(receipt["result"], "passed", receipt["failures"])
                self.assertEqual("api.py" in str(receipt["execution"].get("consumers")), made)
                self.assertNotIn("CLAUDE.md", str(receipt["execution"].get("consumers")))
        self.prompt("Correct the title", *self.at)
        self.change("README.md", "# Mine\n")
        (self.root / "other.py").symlink_to("app.py")
        self.assertIn("other.py", self.agent("finish")[1])
        self.assertTrue(APP)


for _name in [n for n in dir(Projects) if n.startswith("test_")]:  # those of the daily flow are not repeated here
    setattr(Doors, _name, None)

if __name__ == "__main__":
    unittest.main()
