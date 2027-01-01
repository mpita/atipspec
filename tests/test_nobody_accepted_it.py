"""A command that wrote a specification and committed it in the same line left it as the accepted one, as if Git had brought it, with
nobody asked. Now that line does not run. Beside it, what has to stay as it is: what Git does bring."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_chat_decisions import DRAFT, PROPOSAL, SPANISH, Chat
from tests.test_daily_flow import git_in
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import BEFORE, NEW, PAGE

CLIENTS = (CLAUDE, CODEX)
WHOLE = BEFORE + NEW
SAVE = "git add -A && git commit -qm page"
MOVED = "what you wrote there is a draft now: .atipspec/drafts/queue.md"
NOT_YET = "Una especificación no se escribe y se confirma en Git en la misma orden. Escríbela en una y haz el commit en la siguiente"


def writes(page=WHOLE, path=PAGE):
    return f"cat > {path} <<'E'\n{page}E\n"


class Committed(Chat):
    def begin(self, at=CLAUDE, wish=SPANISH):
        self.setUp()
        self.at = at
        self.hook("SessionStart", *at, source="startup")
        self.says(wish, at)

    def steps(self, *steps):
        """What a line does: each step is what Git is told, or a file and what it says from then on."""
        def act():
            for step in steps:
                self.write(*step) if isinstance(step, tuple) else self.git(*step.split())
        return act

    def one(self, line, *steps, at=None):
        self.after = ""
        self.assertIsNone(self.do(line, self.steps(*steps), at=at or self.at))
        return self.after

    def elsewhere(self, path, text):
        """Somebody else changes a file in a clone of this repository, and it is the remote of this one."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        there = Path(folder.name).resolve() / "there"
        subprocess.run(["git", "clone", "-q", str(self.root), str(there)], check=True, capture_output=True)
        (there / path).write_text(text, encoding="utf-8", newline="\n")
        git_in(there, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qam", "theirs")
        self.git("remote", "add", "origin", str(there))

    def index(self, path=PAGE):
        return self.git("show", f":{path}") if self.git("ls-files", "--", path).strip() else None

    def last(self, path=PAGE):
        return self.git("show", f"HEAD:{path}")

    def there(self, path=PAGE):
        return self.read(path) if (self.root / path).exists() else None


class APageThatACommandCommits(Committed):
    LINES = {
        "cat": writes() + SAVE,
        "tee": f"printf x | tee {PAGE}; {SAVE}",
        "sed": f"sed -i '' 's/order/turn/' {PAGE} && git commit -qam page",
        "python": f"python3 - <<'E'\nfrom pathlib import Path\nroot = Path('.atipspec/specs')\n(root / 'queue.md').write_text('x')\nE\n{SAVE}",
        "its draft": f"cp {DRAFT} {PAGE} && {SAVE}",
        "moved": f"mv {DRAFT} .atipspec/specs/ && {SAVE}",
        "moved to its name": f"mv {DRAFT} {PAGE} && {SAVE}",
        "another folder": f"cd .atipspec/specs && {writes(path='queue.md')}git commit -qam page",
        "amended": writes() + "git add -A && git commit --amend --no-edit",
        "and more": writes() + SAVE + " && git push",
        "in a branch": "git switch -c work && " + writes() + SAVE + " && git switch main && git merge work",
    }

    def test_it_does_not_run_and_it_says_what_to_do(self):
        for at in CLIENTS:
            self.begin(at)
            self.write(DRAFT, WHOLE)
            for name, line in self.LINES.items():
                with self.subTest(name, client=at[1]):
                    reply = self.hook("PreToolUse", *at, tool_name="Bash", tool_input={"command": line}, tool_use_id=self.call_id())
                    self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")  # nobody is asked
                    self.assertIn(NOT_YET, reply["hookSpecificOutput"]["permissionDecisionReason"])
                    self.assertIn("espera en .atipspec/drafts/queue.md a que digan que sí", reply["hookSpecificOutput"]["permissionDecisionReason"])

    def test_one_that_only_names_it_runs(self):
        """What it says in a message, what it adds, what it looks at and what it takes away: none of them writes a page."""
        self.begin()
        for line in (
            f"git add {PAGE} && git commit -m page",
            f"git commit -qam \"$(cat <<'EOF'\nUpdate {PAGE}\n\nIt says > more of {PAGE}\nEOF\n)\"",
            f"git commit -qam 'cat > {PAGE}'",
            f"grep -n order {PAGE} && {SAVE}",
            f"echo 'see {PAGE}' >> NOTES.md && {SAVE}",
            f"git stash pop && sed -n '1,40p' {PAGE} && git commit -qam back",
            f"git checkout theirs -- {PAGE} && git commit -m one",
            writes(),
            writes(path="docs/specs/queue.md") + SAVE,
            writes(WHOLE + "- AC-009: a turn that git took in a commit is not served again\n") + "git status --short",
        ):
            with self.subTest(line):
                self.assertNotIn(NOT_YET, str(self.hook("PreToolUse", *CLAUDE, tool_name="Bash", tool_input={"command": line}, tool_use_id=self.call_id())))

    def test_one_that_resolves_a_conflict_of_the_page_runs(self):
        """What it writes is of both sides, and its commit ends the merge."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.begin(at)
                for branch, page in (("theirs", WHOLE), ("main", BEFORE + "- AC-009: another thing\n")):
                    self.git("switch", "-q", *(["-c"] if branch == "theirs" else []), branch)
                    self.write(PAGE, page)
                    self.git("commit", "-qam", branch)
                subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "merge", "theirs"], cwd=self.root, capture_output=True)
                self.assertIn("<<<<<<<", self.there())
                both = WHOLE + "- AC-009: another thing\n"
                self.one(writes(both) + "git add -A && git commit -qm merge", (PAGE, both), "add -A", "commit -qm merge")
                self.assertEqual((self.there(), self.last(), (self.root / DRAFT).exists()), (both, both, False))

    def test_in_two_lines_what_they_accepted_is_what_is_committed(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.begin(at)
                self.assertIn(MOVED, self.one(writes(), (PAGE, WHOLE)))
                self.one(SAVE, "add -A", "commit -q --allow-empty -m page")
                self.assertEqual((self.there(), self.last(), self.read(DRAFT)), (BEFORE, BEFORE, WHOLE))
                self.assertEqual(self.ends(PROPOSAL, at), "")
                self.assertIn("They accepted it", self.says("sí", at))
                self.one(SAVE, "add -A", "commit -qm page")
                self.assertEqual((self.there(), self.last()), (WHOLE, WHOLE))

    def test_each_repository_of_several(self):
        self.begin()
        (self.root / "api").mkdir()
        git_in(self.root / "api", "init", "-q", "-b", "main")
        self.ws = self.ws.register("api", "api", [], [], False, False)
        for line in (writes(path=f"api/{PAGE}") + f"cd api && {SAVE}", f"cd api && {writes()}{SAVE}"):
            with self.subTest(line):
                self.assertIn("espera en api/.atipspec/drafts/queue.md", str(self.hook("PreToolUse", *CLAUDE, tool_name="Bash", tool_input={"command": line}, tool_use_id=self.call_id())))


class WhatGitBrings(Committed):
    """What is there because of Git is of whoever committed it, whoever that was, and it stays where it is."""

    def branch(self, name="theirs", page=WHOLE, *more):
        """A branch of this machine whose page nobody accepted here."""
        self.git("switch", "-q", "-c", name)
        self.write(PAGE, page)
        self.git("add", PAGE)
        self.git("commit", "-qm", name)
        self.git("switch", "-q", "main")

    def stays(self, line, *steps, page=WHOLE):
        if self.do(line, self.steps(*steps)) is not None:  # a merge or a reset is asked first, and they say yes
            self.do(line, self.steps(*steps), yes=True)
        self.assertNotIn("draft now", self.after)
        self.assertEqual(self.there(), page)
        self.assertFalse((self.root / DRAFT).exists())
        self.assertNotIn(PAGE, self.git("diff", "--cached", "--name-only", "--diff-filter=D"))

    MINE, BOTH = BEFORE.replace("in order.", "in order of arrival."), WHOLE.replace("in order.", "in order of arrival.")
    # Each one: the line, and what Git is told.
    ONE_SIDE = {
        "switch": ("git switch theirs", ("switch -q theirs",)),
        "checkout": ("git checkout -q theirs", ("checkout -q theirs",)),
        "fast-forward": ("git merge theirs", ("merge -q theirs",)),
        "merge": ("git merge --no-ff --no-edit theirs", ("merge -q --no-ff --no-edit theirs",)),
        "merge, said again": ("git merge --no-ff --no-edit theirs && git commit --amend -m again", ("merge -q --no-ff --no-edit theirs", "commit -q --amend -m again")),
        "squash": ("git merge --squash theirs && git commit -m all", ("merge -q --squash theirs", "commit -qm all")),
        "rebase": ("git rebase theirs", ("rebase -q theirs",)),
        "cherry-pick": ("git cherry-pick theirs", ("cherry-pick theirs",)),
        "cherry-pick, committed apart": ("git cherry-pick -n theirs && git commit -m one", ("cherry-pick -n theirs", "commit -qm one")),
        "squash, not committed": ("git merge --squash theirs", ("merge -q --squash theirs",)),
        "cherry-pick, not committed": ("git cherry-pick -n theirs", ("cherry-pick -n theirs",)),
        "one file": (f"git checkout theirs -- {PAGE} && git commit -m one", (f"checkout -q theirs -- {PAGE}", "commit -qm one")),
        "one file, not committed": (f"git checkout theirs -- {PAGE}", (f"checkout -q theirs -- {PAGE}",)),
        "reset": ("git reset --hard theirs", ("reset -q --hard theirs",)),
        "reset, after a commit": ("git commit -qam wip; git reset --hard theirs", ("commit -q --allow-empty -m wip", "reset -q --hard theirs")),
    }

    def test_of_a_branch_that_was_here(self):
        for name, (line, steps) in self.ONE_SIDE.items():
            for gone in (False, True):
                if gone and "theirs" in line and "reset" not in name:
                    continue
                with self.subTest(name, gone=gone):
                    self.begin()
                    self.branch()
                    if gone:  # only the log of what happened here knows it
                        sha = self.git("rev-parse", "theirs").strip()
                        self.git("branch", "-qD", "theirs")
                        line, steps = line.replace("theirs", sha), [step.replace("theirs", sha) for step in steps]
                    self.stays(line, *steps)

    def test_what_a_merge_makes_of_both(self):
        """The page changed in both sides: what is there afterwards was in no commit before."""
        for name in ("merge", "merge, said again", "squash", "rebase", "cherry-pick", "cherry-pick, committed apart"):
            with self.subTest(name):
                self.begin()
                self.branch()
                self.write(PAGE, self.MINE)
                self.git("commit", "-qam", "mine")
                line, steps = self.ONE_SIDE[name]
                self.stays(line, *steps, page=self.BOTH)

    def test_when_it_stops_at_another_file(self):
        """The page is merged well, and the code has a conflict: what Git made of both sides is only in the next commit, and it stays."""
        for name, line, back in (("merge", "git merge theirs 2>&1 | tail -20", "commit -q --no-edit"), ("rebase", "git rebase theirs; git status", "-c core.editor=true rebase --continue"),
                                 ("cherry-pick", "git cherry-pick theirs || true", "commit -q --no-edit")):
            with self.subTest(name):
                self.begin()
                self.write("queue.py", "TURN = 0\n")
                self.git("add", "-A")
                self.git("commit", "-qm", "code")
                self.git("switch", "-q", "-c", "theirs")
                for path, text in ((PAGE, WHOLE), ("queue.py", "TURN = 1\n")):
                    self.write(path, text)
                self.git("commit", "-qam", "theirs")
                self.git("switch", "-q", "main")
                for path, text in ((PAGE, self.MINE), ("queue.py", "TURN = 2\n")):
                    self.write(path, text)
                self.git("commit", "-qam", "mine")

                def stops(name=name):
                    subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", name, "theirs"], cwd=self.root, capture_output=True)

                if self.do(line, stops) is not None:
                    self.do(line, stops, yes=True)
                self.assertNotIn("draft now", self.after)
                self.assertEqual((self.there(), self.index()), (self.BOTH, self.BOTH))
                self.steps(("queue.py", "TURN = 3\n"), "add -A", back)()
                self.assertEqual((self.there(), self.last()), (self.BOTH, self.BOTH))

    def test_a_conflict_elsewhere_does_not_vouch_for_a_newly_staged_page(self):
        from atipspec.harness.drafts import _of_git

        self.begin()
        self.steps(("queue.py", "base"), "add -A", "commit -qm base", "switch -qc theirs",
                   ("queue.py", "theirs"), "commit -qam theirs", "switch -q main",
                   ("queue.py", "ours"), "commit -qam ours")()
        result = subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "merge", "theirs"],
                                cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.steps((PAGE, WHOLE), f"add {PAGE}")()
        self.assertFalse(_of_git(self.root, PAGE, (self.root / PAGE).read_bytes()))

    def both(self, *settings, at=CLAUDE, mine=None):
        """The page changed in both sides, in other places, and the code too, in the same one: Git stops only at the code."""
        self.begin(at)
        for setting in settings:
            self.git("config", *setting.split())
        for path, text in ((PAGE, BEFORE), ("queue.py", "TURN = 0\n")):
            self.as_here(path, text)
        self.steps("add -A", "commit -q --allow-empty -m code", "switch -qc theirs")()
        self.as_here(PAGE, WHOLE)
        self.steps(("queue.py", "TURN = 1\n"), "commit -qam theirs", "switch -q main")()
        if mine:
            self.git("mv", PAGE, mine)
        self.as_here(mine or PAGE, self.MINE)
        self.steps(("queue.py", "TURN = 2\n"), "add -A", "commit -qm mine")()

    def as_here(self, path, text):
        """With the ends of line that Git leaves in the files of this repository."""
        crlf = self.git("config", "--default", "false", "core.autocrlf").strip() == "true"
        (self.root / path).write_bytes(text.replace("\n", "\r\n" if crlf else "\n").encode("utf-8"))

    def halts(self, *command, then=()):
        """Git stops, and what the same line does after it."""
        def act():
            done = subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *command], cwd=self.root, capture_output=True)
            self.assertEqual(done.returncode, 1, done.stderr)
            self.steps(*then)()
        line = f"git {' '.join(command)}; python3 tools/spec.py && git add -A"
        if self.do(line, act, at=self.at) is not None:  # a merge is asked: in Codex, they answer in their terminal
            if self.at == CODEX:
                code, text = self.cli_as(("approve", self.key(CODEX[0])), person=True)
                self.assertEqual(code, 0, text)
            self.do(line, act, at=self.at, yes=self.at == CLAUDE)

    def says_there(self, path=PAGE):
        return (self.root / path).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_it_stays_however_git_merges_it(self):
        """Ends of line of Windows, another name here and an option: to do the merge again by hand gave something else, the page went to
        the draft and the commit left out what the other person had written."""
        for at in CLIENTS:
            for name, settings, mine, command in (
                ("as it is", (), None, ("merge", "theirs")), ("ends of line of Windows", ("core.autocrlf true",), None, ("merge", "theirs")),
                ("picked, with them", ("core.autocrlf true",), None, ("cherry-pick", "theirs")), ("another name here", (), ".atipspec/specs/line.md", ("merge", "theirs")),
                ("an option", (), None, ("merge", "-X", "ignore-space-change", "theirs"))):
                with self.subTest(name, client=at[1]):
                    self.both(*settings, at=at, mine=mine)
                    self.halts(*command)
                    path = mine or PAGE
                    self.assertNotIn("draft now", self.after)
                    self.assertEqual((self.says_there(path), self.index(path)), (self.BOTH, self.BOTH))
                    self.steps(("queue.py", "TURN = 3\n"), "add -A", "commit -q --no-edit")()
                    self.assertEqual(self.last(path), self.BOTH)

    def test_it_is_known_in_a_folder_of_a_bigger_repository_and_with_an_older_git(self):
        """Git names a file from the top of the repository, and an older one does not keep what it merged."""
        from atipspec.harness.drafts import _of_git

        for folder in ("", "shop"):
            for older in (False, True):
                with self.subTest(folder=folder, older=older), tempfile.TemporaryDirectory() as top:
                    root = Path(top).resolve() / folder
                    (root / PAGE).parent.mkdir(parents=True)

                    def git(*args, top=top, **how):
                        return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *args], cwd=top, capture_output=True, **how)

                    def commit(page, turn, root=root, git=git):
                        (root / PAGE).write_text(page, encoding="utf-8", newline="\n")
                        (root / "queue.py").write_text(turn, encoding="utf-8", newline="\n")
                        git("add", "-A", check=True)
                        git("commit", "-qm", turn, check=True)

                    git("init", "-qb", "main", check=True)
                    git("config", "core.autocrlf", "false", check=True)
                    commit(BEFORE, "0")
                    git("switch", "-qc", "theirs", check=True)
                    commit(WHOLE, "1")
                    git("switch", "-q", "main", check=True)
                    commit(self.MINE, "2")
                    self.assertEqual(git("merge", "theirs").returncode, 1)
                    if older:
                        (Path(top) / ".git/AUTO_MERGE").unlink(missing_ok=True)
                    self.assertTrue(_of_git(root, PAGE, (root / PAGE).read_bytes()))
                    (root / PAGE).write_text(self.BOTH + "- AC-009: nobody accepted this\n", encoding="utf-8", newline="\n")
                    git("add", "-A", check=True)
                    self.assertFalse(_of_git(root, PAGE, (root / PAGE).read_bytes()))

    def test_what_the_same_line_writes_after_git_stops_is_a_draft(self):
        """Also in a page that they accepted and nobody committed: Git does not know it, and it stays as they accepted it."""
        more = "- AC-009: a turn that nobody accepted\n"
        for at in CLIENTS:
            for name, accepted in (("merged", None), ("accepted, not committed", self.MINE + "- AC-008: accepted today\n")):
                with self.subTest(name, client=at[1]):
                    self.both(at=at)
                    if accepted:
                        self.git("checkout", "-q", "theirs")
                        self.steps((PAGE, BEFORE), "commit -qam same", "switch -q main")()
                        self.write(PAGE, accepted)
                    there = accepted or self.BOTH
                    self.halts("merge", "theirs", then=((PAGE, there + more),))
                    self.assertIn(MOVED, self.after)
                    self.assertEqual((self.there(), self.read(DRAFT)), (there, there + more))
                    self.steps(("queue.py", "TURN = 3\n"), "add -A", "commit -q --no-edit")()
                    self.assertEqual(self.last(), there)

    def test_a_resolution_written_in_the_merge_command_keeps_both_sides_pending(self):
        self.both()
        self.steps("switch -q theirs", (PAGE, WHOLE.replace("in order.", "their order.")),
                   "commit -qam conflict", "switch -q main")()
        self.halts("merge", "theirs", then=((PAGE, self.BOTH), "add -A"))
        self.assertEqual(self.read(DRAFT), self.BOTH)
        self.assertIn("<<<<<<<", self.there())
        self.assertIn("their order.", self.there())
        self.assertIn("in order of arrival.", self.there())
        self.assertTrue(self.git("ls-files", "-u", "--", PAGE).strip())

    def test_an_accepted_new_page_survives_an_unrelated_merge(self):
        self.begin()
        self.steps(f"rm {PAGE}", ("queue.py", "base"), "add -A", "commit -qm base", "switch -qc theirs",
                   ("queue.py", "theirs"), "commit -qam theirs", "switch -q main",
                   ("queue.py", "ours"), "commit -qam ours", (PAGE, self.MINE))()
        self.halts("merge", "theirs", then=((PAGE, WHOLE),))
        self.assertEqual((self.there(), self.read(DRAFT)), (self.MINE, WHOLE))
        self.assertIsNone(self.index())

    def test_writing_the_same_draft_twice_does_not_accept_it(self):
        for at in CLIENTS:
            with self.subTest(client=at[1]):
                self.begin(at)
                self.one("python3 tools/spec.py && git add -A", (PAGE, WHOLE), "add -A")
                self.assertEqual((self.there(), self.index(), self.read(DRAFT)), (BEFORE, BEFORE, WHOLE))
                self.one("python3 tools/spec.py", (PAGE, WHOLE))
                self.assertEqual((self.there(), self.index(), self.read(DRAFT)), (BEFORE, BEFORE, WHOLE))
                self.steps("add -A", "commit --allow-empty -qm next")()
                self.assertEqual(self.last(), BEFORE)

    def test_a_completed_merge_is_the_baseline_for_the_rest_of_the_line(self):
        self.begin()
        self.branch()
        self.steps((PAGE, self.MINE), "commit -qam mine")()
        proposal = self.BOTH + "- AC-009: not agreed yet\n"
        line = "git merge --no-edit theirs; python3 tools/spec.py && git add -A"
        act = self.steps("merge -q --no-edit theirs", (PAGE, proposal), "add -A")
        if self.do(line, act) is not None:
            self.do(line, act, yes=True)
        self.assertEqual((self.there(), self.index(), self.read(DRAFT)), (self.BOTH, self.BOTH, proposal))
        self.steps("commit --allow-empty -qam next")()
        self.assertEqual(self.last(), self.BOTH)

    def test_a_tree_without_a_merge_head_needs_evidence_for_this_page(self):
        for command in (("merge", "--squash", "theirs"), ("cherry-pick", "-n", "theirs"), ("stash", "pop")):
            with self.subTest(command=command):
                self.both()
                if command[0] == "stash":
                    self.steps("switch -q theirs", "reset -q HEAD~1", "stash -q", "switch -q main")()
                self.halts(*command)
                self.assertEqual((self.there(), self.index()), (self.BOTH, self.BOTH))
                self.assertFalse((self.root / DRAFT).exists())
                self.steps(("queue.py", "TURN = 3\n"), "add -A", "commit -qm done")()
                self.assertEqual(self.last(), self.BOTH)

    def test_a_page_written_before_a_merge_is_still_a_draft(self):
        for staged, command in ((False, "merge theirs"), (True, "cherry-pick -n theirs")):
            with self.subTest(command=command):
                self.begin()
                self.steps(("queue.py", "base"), "add -A", "commit -qm base", "switch -qc theirs",
                           ("queue.py", "theirs"), "commit -qam theirs", "switch -q main",
                           ("queue.py", "ours"), "commit -qam ours")()

                def act():
                    self.write(PAGE, WHOLE)
                    if staged:
                        self.git("add", PAGE)
                    result = subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *command.split()],
                                            cwd=self.root, capture_output=True)
                    self.assertEqual(result.returncode, 1, result.stderr)

                line = "python3 tools/spec.py; " + "git add -A; " * staged + "git " + command
                if self.do(line, act) is not None:
                    self.do(line, act, yes=True)
                self.assertEqual((self.there(), self.index(), self.read(DRAFT)), (BEFORE, BEFORE, WHOLE))

    def test_what_was_added_before_a_revert_is_no_part_of_it(self):
        """`revert -n` begins from what was added, so what Git keeps of it has the page that the same line wrote."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.begin(at)
                self.steps(("queue.py", "TURN = 0\n"), "add -A", "commit -qm code", ("queue.py", "TURN = 1\n"), "commit -qam more")()
                line, steps = "python3 tools/spec.py && git add -A && git revert -n HEAD", ((PAGE, WHOLE), "add -A", "revert -n HEAD")
                self.one(line, *steps)
                self.assertIn(MOVED, self.after)
                self.assertEqual((self.there(), self.index(), self.read(DRAFT)), (BEFORE, BEFORE, WHOLE))

    def test_what_is_written_while_git_waits_is_no_part_of_it(self):
        """A script writes the page while a merge waits, or in a repository where a rebase that ended left its mark."""
        for name in ("merge", "rebase"):
            with self.subTest(name):
                self.begin()
                self.write("queue.py", "TURN = 0\n")
                self.git("add", "-A")
                self.git("commit", "-qm", "code")
                self.git("switch", "-q", "-c", "theirs")
                self.write("queue.py", "TURN = 1\n")
                self.git("commit", "-qam", "theirs")
                self.git("switch", "-q", "main")
                self.write("queue.py", "TURN = 2\n")
                self.git("commit", "-qam", "mine")
                subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", name, "theirs"], cwd=self.root, capture_output=True)
                if name == "rebase":
                    self.steps(("queue.py", "TURN = 3\n"), "add -A", "-c core.editor=true rebase --continue")()
                self.one("python3 tools/spec.py && git add -A", (PAGE, WHOLE), f"add {PAGE}")
                self.assertIn(MOVED, self.after)
                self.assertEqual((self.there(), self.index(), self.read(DRAFT)), (BEFORE, BEFORE, WHOLE))

    def test_what_was_put_away(self):
        for both in (False, True):
            for line, steps in ((
                    "git stash pop", ("stash pop -q",)), ("git stash pop && git commit -qam back", ("stash pop -q", "commit -qam back")),
                    (f"git stash pop && cat {PAGE} && git add {PAGE} && git commit -qm back", ("stash pop -q", f"add {PAGE}", "commit -qm back")),
                    (f"git stash pop && sed -n '1,40p' {PAGE} && git commit -qam back", ("stash pop -q", "commit -qam back"))):
                with self.subTest(line, both=both):
                    self.begin()
                    self.write(PAGE, WHOLE)
                    self.git("stash", "-q")
                    if both:
                        self.write(PAGE, self.MINE)
                        self.git("commit", "-qam", "mine")
                    self.stays(line, *steps, page=self.BOTH if both else WHOLE)

    def test_a_new_one_that_was_put_away(self):
        for added, line, steps in ((False, "git stash pop", ("stash pop -q",)), *((added, f"git stash pop && {SAVE}", ("stash pop -q", "add -A", "commit -qm page")) for added in (False, True))):
            with self.subTest(line, added=added):
                self.begin()
                self.git("rm", "-q", PAGE)
                self.git("commit", "-qm", "none")
                self.write(PAGE, WHOLE)
                self.git("add", *([PAGE] if added else ["-N", PAGE]))
                self.git("stash", "-q") if added else (self.git("reset", "-q"), self.git("stash", "-q", "-u"))
                self.stays(line, *steps)

    def test_what_a_line_writes_between_two_of_them_is_its_own(self):
        for line in ("git stash && python3 write.py && git stash pop", "git stash && " + writes() + "git stash pop"):
            with self.subTest(line):
                self.begin()
                self.write("README.md", "# Mine\n")
                self.one(line, "stash -q", (PAGE, WHOLE), "stash pop -q")
                self.assertIn(MOVED, self.after)
                self.assertEqual((self.there(), self.read(DRAFT), self.read("README.md")), (BEFORE, WHOLE, "# Mine\n"))

    def test_what_goes_back(self):
        for name, line, steps in (("revert", "git revert --no-edit HEAD~1", ("revert --no-edit HEAD~1",)),
                                  ("apart", "git revert -n HEAD~1 && git commit -m back", ("revert -n HEAD~1", "commit -qm back")),
                                  ("not committed", "git revert -n HEAD~1", ("revert -n HEAD~1",))):
            for later in (WHOLE, self.BOTH):  # as it was before, or with what came after it
                with self.subTest(name, both=later == self.BOTH):
                    self.begin()
                    for page in (WHOLE, BEFORE, *([self.MINE] if later == self.BOTH else [])):
                        self.write(PAGE, page)
                        self.git("commit", "-qam", "page")
                    if later == WHOLE:
                        self.git("commit", "-q", "--allow-empty", "-m", "more")
                    self.stays(line, *steps, page=later)

    def test_of_somebody_else(self):
        for name, line, steps in (("pull", "git pull", ("pull -q --no-rebase --no-edit origin main",)), ("rebase", "git pull --rebase", ("pull -q --rebase origin main",)),
                                  ("with its own commit", "git commit -qam wip; git pull --rebase", ("commit -q --allow-empty -m wip", "pull -q --rebase origin main"))):
            for both in (False, True):
                with self.subTest(name, both=both):
                    self.begin()
                    self.elsewhere(PAGE, WHOLE)
                    if both:
                        self.write(PAGE, self.MINE)
                        self.git("commit", "-qam", "mine")
                    self.stays(line, *steps, page=self.BOTH if both else WHOLE)

    def test_a_pull_does_not_make_their_draft_of_another_work(self):
        """A teammate changed the page while its draft waits: this work lets go of the file, and the draft is still its own."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.begin(at, "Serve priority people first in the queue")
                with patch.object(self, "hook", side_effect=self.hook) as hook:
                    told = []
                    hook.side_effect = lambda *args, real=hook.side_effect, **fields: (told.append(reply := real(*args, **fields)), reply)[1]
                    self.edit_file(DRAFT, WHOLE, *at)
                    self.ends(PROPOSAL, at)
                    self.elsewhere(PAGE, BEFORE + "- AC-009: another thing\n")
                    self.steps("pull -q --no-rebase --no-edit origin main")()  # by them, in their terminal
                    self.says("What Luis did in the queue has to stay too", at)
                    both = self.there()
                    self.assertIn("AC-009", both)
                    self.edit_file(DRAFT, both + NEW, *at)
                self.assertGreater(len(told), 4)
                self.assertNotIn("by another work", str(told))

    def test_of_an_earlier_line_of_the_same_response(self):
        """They accepted a page, or wrote it, and nobody committed it yet: the assistant saves it in a branch, and brings it."""
        line = "git switch -c feature && git add -A && git commit -m queue"
        for name, *then in (
            ("merge", ("git switch main", "switch -q main"), ("git merge feature", "merge -q feature")),
            ("and back", ("git switch main", "switch -q main"), ("git switch feature", "switch -q feature")),
            ("squash", ("git switch main", "switch -q main"), ("git merge --squash feature && git commit -m all", "merge -q --squash feature", "commit -qm all")),
            ("picked", ("git switch main", "switch -q main"), ("git cherry-pick feature", "cherry-pick feature")),
        ):
            with self.subTest(name):
                self.begin()
                self.write(PAGE, WHOLE)
                self.stays(line, "switch -q -c feature", "add -A", "commit -qm queue")
                for said, *steps in then[:-1]:
                    self.one(said, *steps)
                self.stays(then[-1][0], *then[-1][1:])
                self.assertEqual(self.git("status", "--porcelain", "--", ".atipspec/specs").strip(), "")

    def test_what_a_person_goes_on_editing_is_not_added(self):
        self.begin()
        self.write(PAGE, WHOLE)
        self.stays(SAVE, "add -A", "commit -qm page")
        mine = WHOLE.replace("in order.", "in order of arrival.")
        self.write(PAGE, mine)
        self.one(writes(WHOLE + "- AC-009: a third thing\n"), (PAGE, WHOLE + "- AC-009: a third thing\n"))
        self.assertEqual((self.there(), self.index()), (mine, WHOLE))

    def test_what_a_person_commits_after_the_line(self):
        """In their terminal, before the response ends: it is theirs, and what the assistant brings later has it."""
        self.begin()
        self.write(PAGE, WHOLE)
        self.stays(f"git add {PAGE} && git commit -m page", f"add {PAGE}", "commit -qm page")
        mine = WHOLE.replace("in order.", "in order of arrival.")
        self.steps("switch -q -c mine", (PAGE, mine), "commit -qam mine", "switch -q main")()
        self.stays("git merge mine", "merge -q mine", page=mine)

    def test_what_a_person_commits_outside(self):
        """Between two actions, or while something runs that says nothing of a commit."""
        self.begin()
        self.one("mkdir -p out")
        self.steps((PAGE, WHOLE), "commit -qam mine")()
        self.stays("git add -A && git commit -qm x", "commit -q --allow-empty -m x")
        self.begin()
        self.stays("npm install", (PAGE, WHOLE), "commit -qam mine")
        self.begin()
        self.ends("¿Qué necesitas exactamente?")
        self.write(PAGE, WHOLE)
        self.says("La he cambiado yo, guárdala")
        self.stays(SAVE, "add -A", "commit -qm mine")

    def test_git_is_asked_the_same_for_one_page_and_for_many(self):
        """Before an action that commits, and after one that changed none."""
        asked = []
        for count in (1, 12):
            self.begin()
            for n in range(count):
                self.write(f".atipspec/specs/cap{n}.md", BEFORE.replace("capability: queue", f"capability: cap{n}"))
            self.git("add", "-A")
            self.git("commit", "-qm", "pages")
            with patch("atipspec.gitrepo.subprocess.run", side_effect=subprocess.run) as run:
                self.one(SAVE, "commit -q --allow-empty -m x")
            asked.append(run.call_count)
        self.assertEqual(*asked)


if __name__ == "__main__":
    unittest.main()
