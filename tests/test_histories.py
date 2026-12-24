"""Histories of Git with a real remote, and whether each one asks a person when a test is weaker in the end.

Each way is tried with four works: only somebody else weakened the test, only the work here did, both changed that file
and theirs is the weaker part, and both changed it and the weaker part is the one of here. What several of them have in
common is done once, and each one goes on from a copy of it in the same place.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from atipspec import gitrepo
from atipspec.harness.workspace import Workspace
from tests.helpers import remove_tree
from tests.test_risk_and_approval import PLAIN, git_in
from tests.test_whose_change import APP, ROOT, TEST, Shared

GOOD = "def test_a():\n    assert f() == 1\n    assert g() == 2\n" + "\n" * 9 + "def test_b():\n    assert h() == 3\n    assert k() == 4\n"
OLD = GOOD.replace("    assert k() == 4\n", "")  # what there was before the last one, and what the work here leaves when it weakens it
THEIRS = GOOD.replace("    assert g() == 2\n", "")
WORKS = {"of others": (None, THEIRS), "of here": (OLD, None), "both, theirs is weaker": ("import os\n" + GOOD, THEIRS),
         "both, mine is weaker": (OLD, GOOD.replace("g() == 2\n", "g() == 2\n    assert m() == 5\n"))}


class Histories(Shared):
    def once(self, *steps):
        """Everything as these steps, each with its name, leave it: from a copy of the longest part done before."""
        self.assertFalse(self.root.is_relative_to(ROOT))
        names = tuple(name for name, _ in steps)
        done = next((n for n in range(len(steps), 0, -1) if names[:n] in self.kept), 0)
        if done:
            copy, self.root, self.ws, self.path = self.kept[names[:done]]
            remove_tree(self.place)
            shutil.copytree(copy, self.place, symlinks=True)
            for question in vars(gitrepo).values():  # it was asked of another history in the same place
                if hasattr(question, "cache_clear"):
                    question.cache_clear()
        for number, (_, make) in enumerate(steps[done:], done + 1):
            make()
            copy = Path(self.copies) / str(len(self.kept))
            shutil.copytree(self.place, copy, symlinks=True)
            self.kept[names[:number]] = copy, self.root, self.ws, self.path

    def start(self, folder=""):
        """``OLD`` is in the history, and everybody has ``GOOD``."""
        def make():
            self.path = folder + TEST
            self.write(self.path, OLD)
            if folder:
                self.register(folder.strip("/"))
            self.commit("old")
            self.write(self.path, GOOD)
            self.commit("good")
            git_in(self.root, "push", "-q", "origin", "HEAD:refs/heads/x")
            git_in(self.other, "reset", "-q", "--hard", "x")
            git_in(self.root, "fetch", "-q", "origin")
            for repository in (self.root, self.other):
                git_in(repository, "repack", "-adq")  # fewer files to copy
            self.command("index")

        return [("nothing", lambda: None), (f"start {folder}", make)]

    def work(self, mine):
        def make():
            self.prompt("Change x")
            self.edit_file(self.path.replace(TEST, APP), "x = 2\n")
            self.commit()
            if mine:
                self.run_shell("./tidy", self.path, mine)
                self.commit()

        return f"work {mine}", make

    def others(self, text):
        """Somebody else always does something."""
        return f"others {text}", lambda: self.theirs(text)

    def theirs(self, text):
        for name, content in {"theirs.py": "y = 1\n", **({self.path: text} if text else {})}.items():
            (self.other / name).write_text(content, encoding="utf-8", newline="\n")
            self.git("add", "-A", at=self.other)
            self.git("commit", "-qm", "theirs", at=self.other)

    def apart(self, mine, theirs, folder=""):
        """The work of here and what somebody else did, before any of it arrives anywhere."""
        self.once(*self.start(folder), self.others(theirs), self.work(mine))

    def git(self, *line, at=None):
        """Git in one of the two repositories. That it is that one is looked at once for each copy."""
        at = at or self.root
        if (known := (at, (at / ".git").stat().st_ino)) not in self.looked:
            self.looked.add(known)
            return git_in(at, *line)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env["GIT_CEILING_DIRECTORIES"] = str(at.parent)
        who = ("-c", "user.name=lab", "-c", "user.email=lab@example.invalid", *PLAIN)
        return subprocess.run(["git", *who, *line], cwd=at, env=env, check=True, capture_output=True, text=True,
                              encoding="utf-8").stdout

    def commit(self, message="mine"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def bring(self, *line):
        self.git("fetch", "-q", "origin")
        self.git(*line)

    # Each way: the work of here, what somebody else does, and how it arrives.
    def pull_merge(self, mine, theirs):
        self.apart(mine, theirs)
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")

    def pull_rebase(self, mine, theirs):
        self.apart(mine, theirs)
        self.git("pull", "-q", "--rebase", "origin", "main")

    def old_branch(self, mine, theirs):
        """It left before the last test was added, and it comes after."""
        self.once(*self.start(), self.work(mine))
        self.git("switch", "-qc", "old", "x~1", at=self.other)
        self.theirs(theirs and theirs.replace("    assert k() == 4\n", ""))
        self.bring("merge", "-q", "--no-edit", "origin/old")

    def pull_request(self, mine, theirs, *how):
        """The branch of here is integrated in the remote, after what somebody else did there."""
        self.once(*self.start(), ("feature", lambda: self.git("switch", "-qc", "feature")), self.work(mine),
                  ("pushed", lambda: self.git("push", "-q", "origin", "feature")), self.others(theirs))
        for line in how:
            self.git(*line, at=self.other)
        self.git("switch", "-q", "main")
        self.git("pull", "-q", "--ff-only", "origin", "main")
        self.edit_file("more.py", "z = 1\n")  # a request that was integrated leaves nothing else to verify

    def request_merge(self, mine, theirs):
        self.pull_request(mine, theirs, ["merge", "-q", "--no-ff", "--no-edit", "feature"])

    def request_squash(self, mine, theirs):
        self.pull_request(mine, theirs, ["merge", "-q", "--squash", "feature"], ["commit", "-qm", "request"])

    def request_rebase(self, mine, theirs):
        self.pull_request(mine, theirs, ["cherry-pick", "x..feature"])

    def new_clone_push(self, mine, theirs):
        """What was in a branch of the remote when it was cloned. Git writes in no log where that came from."""
        def clone():
            self.git("switch", "-qc", "develop", at=self.other)
            self.theirs(theirs)
            self.git("switch", "-q", "main", at=self.other)
            self.root = self.place / "clone"
            subprocess.run(["git", "clone", "-q", *PLAIN, str(self.other), str(self.root)], check=True, capture_output=True)
            self.ws = Workspace.load(self.root)
            self.command("index")

        self.once(*self.start(), (f"clone with {theirs}", clone), self.work(mine))
        self.git("merge", "-q", "--no-edit", "origin/develop")
        self.git("push", "-q", "origin", "HEAD:develop")

    def worktree(self, mine, theirs, *, push=False):
        """The change of here is made in another worktree that is gone, with its branch."""
        self.apart(None, theirs)
        side = self.place / "side"
        self.git("worktree", "add", "-q", "-b", "side", str(side))
        (side / self.path).write_text(mine, encoding="utf-8", newline="\n")
        git_in(side, "commit", "-qam", "side")
        self.git(*(["push", "-q", "origin", "side:back"] if push else ["merge", "-q", "--no-ff", "--no-edit", "side"]))
        self.git("worktree", "remove", "--force", str(side))
        self.git("branch", "-qD", "side")
        if push:
            self.bring("merge", "-q", "--no-ff", "--no-edit", "origin/back")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")

    def worktree_pushed(self, mine, theirs):
        self.worktree(mine, theirs, push=True)

    def folder_of_the_repository(self, mine, theirs):
        self.apart(mine, theirs, "pkg/")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")

    def revert(self, mine, theirs):
        """What takes the last test out is a `git revert` of the commit that added it."""
        self.assertEqual(mine, OLD)
        self.apart(None, theirs)
        self.git("revert", "--no-edit", "HEAD~1")
        self.git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")

    def cherry_pick(self, mine, theirs):
        """A commit of others that is copied here. Git says that it was made here."""
        self.apart(mine, theirs)
        self.bring("cherry-pick", "origin/main")

    # Each way, and whether each of the four works passes (+) or stops until somebody answers (-). A space: that history
    # has the same commits, made by the same commands, as the one of ``pull_merge``. So has `git fetch` and then
    # `git merge`, that ``old_branch`` runs: neither Git nor what is read of its logs tells it from a pull.
    WAYS = {
        "pull_merge": "+---", "pull_rebase": "+-+-", "old_branch": "----", "new_clone_push": "+---",
        "worktree": " ---", "folder_of_the_repository": "+---", "revert": " - -", "cherry_pick": "----",
        "request_merge": "----",
        # What the documentation tells as a limit: it comes back from the remote as a commit that was not made here.
        "request_squash": "++++", "request_rebase": "++++", "worktree_pushed": " +-+",
    }

    def test_what_each_history_asks(self):
        copies, place = tempfile.TemporaryDirectory(), tempfile.TemporaryDirectory()
        self.addCleanup(copies.cleanup)
        self.addCleanup(place.cleanup)
        self.copies, self.place, self.kept, self.looked = copies.name, Path(place.name).resolve() / "all", {}, set()
        # Both repositories in one folder, that is copied whole.
        self.place.mkdir()
        self.root = Path(shutil.move(self.root, self.place / "root"))
        self.other = Path(shutil.move(self.other, self.place / "other"))
        self.git("remote", "set-url", "origin", str(self.other))
        for sample in self.place.glob("*/.git/hooks/*.sample"):  # half of what there is to copy
            sample.unlink()
        self.ws, self.path = Workspace.load(self.root), TEST
        for way, expected in self.WAYS.items():
            found = ""
            for (mine, theirs), answer in zip(WORKS.values(), expected, strict=True):
                if answer == " ":
                    found += " "
                    continue
                getattr(self, way)(mine, theirs)
                result, failures = self.end()
                found += "+" if result == "passed" else "-"
                if len(found) == 2 and found[1] == "-":
                    self.assertIn("weakening", failures, way)
            with self.subTest(way):
                self.assertEqual(found, expected)


if __name__ == "__main__":
    unittest.main()
