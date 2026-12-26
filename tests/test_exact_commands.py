"""A yes to a command is a yes to that command, as it was shown, on what there was then, in every client and in a terminal."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from tests.test_everyday_projects import APP, PUSH, Projects
from tests.helpers import passing

# What a yes to PUSH says nothing about.
OTHERS = ("git push --force origin main", "git push origin main --force-with-lease", "git push origin --delete main", "git push --mirror",
          "git push https://example.com/x.git main", "git push origin main:release", "gh pr merge 3 --admin", "git merge other",
          "git push origin main && git push --force")


class Exact(Projects):
    def opened(self, name="claude", finished=True):
        self.start("plain", name)
        self.asked, self.closed = [], []
        self.permission_mode = "default"
        self.prompt("Correct the title", *self.at)
        self.assertIsNone(self.change("README.md", "# Mine\n"))
        if finished:
            self.ends()
            self.assertEqual(self.closed, [])
        self.git("commit", "-qam", "title")
        self.prompt("Push it", *self.at)

    def answers(self, line, how):
        """The person says yes to this line: in the prompt of Claude Code, in the one that Codex shows, or in a terminal."""
        run = (lambda: self.git("push", "-q", "origin", "main")) if line == PUSH else None
        if how == "claude":
            self.assertIsNone(self.line(line, run))
            return
        self.assertIn("authorization-required", self.line(line))
        if how == "codex":
            self.assertEqual(self.agent("approve", session=self.at[0], name="codex", yes=False)[0], 0)
        else:
            code, text = self.cli_as(["approve", "--as", "alice"], person=True)
            self.assertEqual(code, 0, text)
            self.assertIn(line, text)
        self.assertIsNone(self.line(line, run))

    def test_a_yes_is_for_the_command_that_was_shown(self):
        for how in ("claude", "codex", "terminal"):
            for finished in (True, False):
                with self.subTest(how, finished=finished):
                    self.opened("claude" if how == "claude" else "codex", finished)
                    self.answers(PUSH, how)
                    self.assertEqual(len(self.asked), 1)
                    self.assertIn(f"Proposed: integrate by running: {PUSH}\n", self.asked[0])
                    self.asked = []
                    self.assertIsNone(self.line(PUSH))  # the same, and nothing changed
                    self.assertEqual(self.asked, [])
                    for line in OTHERS:
                        self.asked = []
                        self.line(line)
                        self.assertEqual(len(self.asked), 1, line)
                        self.assertIn(line, self.asked[0])
                        self.hook("Stop", *self.at, stop_hook_active=False)
                        self.prompt("No. Something else", *self.at)

    def test_and_for_what_there_was(self):
        for name in ("claude", "codex"):
            for what in ("another commit", "a change without one"):
                with self.subTest(what, client=name):
                    self.opened(name)
                    self.answers(PUSH, name)
                    self.assertIsNone(self.change("app.py", APP + "# more\n"))
                    if what == "another commit":
                        self.git("commit", "-qam", "more")
                    self.asked = []
                    self.line(PUSH)
                    self.assertEqual(len(self.asked), 1)

    def test_nor_does_what_was_agreed_of_some_files_cover_a_command(self):
        self.start("plain", "claude")
        key = self.command("begin", goal="Publish", files=["file:root:app.py"], factors=["security"], client="claude", session="claude-1")["task_id"]
        self.assertIsNone(self.change("app.py", APP + "# more\n"))
        self.command("finish", key=key, reports=[passing(self.root)])
        with patch("atipspec.harness.approvals.agent_marker", return_value=None):
            self.command("approve", key=key, interactive=True, approver="alice")
        self.asked = []
        self.line("git push --force")
        self.assertEqual(len(self.asked), 1)
        self.assertIn("git push --force", self.asked[0])


for _name in [n for n in dir(Projects) if n.startswith("test_")]:  # those of the daily flow are not repeated here
    setattr(Exact, _name, None)

if __name__ == "__main__":
    unittest.main()
