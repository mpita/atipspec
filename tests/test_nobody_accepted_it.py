"""A command that wrote a specification and committed it in the same line left it as the accepted one, as if Git had brought it, with
nobody asked. Now that line does not run. Beside it, what has to stay as it is: what Git does bring."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.harness import criteria, dashboard, drafts, hooks, specs, store, tracking
from atipspec.harness.records import started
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
        "where its document begins": f"cat > {PAGE} <<'E' && {SAVE}\n{WHOLE}E",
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


class Conflict(Committed):
    """Git stops at the page, and the assistant resolves it."""

    MINE = BEFORE + "- AC-009: another thing\n"
    BOTH = MINE + NEW
    WAITS = "resuelve un conflicto de Git y nadie lo ha aceptado todavía"
    SAVE = "git add -A && git commit -qm merge"

    def sides(self, at):
        self.begin(at)
        for branch, page in (("theirs", WHOLE), ("main", self.MINE)):
            self.git("switch", "-q", *(["-c"] if branch == "theirs" else []), branch)
            self.write(PAGE, page)
            self.git("commit", "-qam", branch)

    def brings(self, *command):
        done = subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *command], cwd=self.root, capture_output=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("<<<<<<<", self.there())

    def resolve(self, how, at, page=None, command=("merge", "theirs")):
        page = page or self.BOTH
        if how == "in the line of the merge":
            def act():
                self.brings(*command)
                self.write(PAGE, page)
            line = f"git {' '.join(command)}; python3 tools/spec.py"
            if self.do(line, act, at=at) is not None:  # a merge is asked: in Codex, they answer in their terminal
                if at == CODEX:
                    self.assertEqual(self.cli_as(("approve", self.key(CODEX[0])), person=True)[0], 0)
                self.do(line, act, at=at, yes=at == CLAUDE)
            return
        self.brings(*command)
        if how == "with the editor":
            self.do(f"cat {PAGE}", at=at)
            self.assertIsNone(self.edit(PAGE, page, *at))
        elif how == "and added":
            self.one("python3 tools/spec.py && git add -A", (PAGE, page), "add -A", at=at)
        else:
            self.one("python3 tools/spec.py", (PAGE, page), at=at)

    def commits(self, at, line=SAVE):
        """Whether the line runs, and what stops it."""
        return self.do(line, self.steps("add -A", "commit -q --allow-empty -m merge"), at=at)


class AConflictInThePage(Conflict):
    """What resolves it is of both sides and of who writes it. It stays in the page, as Git needs one without marks, and the assistant
    commits it after their yes, in whatever line it was written."""

    def test_it_waits_and_their_yes_ends_it(self):
        for at in CLIENTS:
            for how in ("in another line", "and added", "in the line of the merge", "with the editor"):
                with self.subTest(how, client=at[1]):
                    self.sides(at)
                    self.resolve(how, at)
                    self.assertEqual((self.there(), self.last(), (self.root / DRAFT).exists()), (self.BOTH, self.MINE, False))
                    for line in (self.SAVE, "git commit --no-edit", "git merge --continue", f"git add {PAGE}; git -c core.editor=true commit -am all", "git add -A && git \\\n commit -m x",
                                 'git add -A && git -C "$(pwd)" commit -qm x', 'git add -A && git -c user.name="$(whoami)" commit -qm x'):
                        self.assertIn(self.WAITS, self.commits(at, line) or "it ran")
                    self.assertEqual(self.ends(PROPOSAL, at), "")
                    self.assertIn("They accepted it", self.says("sí", at))
                    self.assertIsNone(self.commits(at))
                    self.assertEqual((self.last(), self.git("status", "--porcelain", "--", PAGE)), (self.BOTH, ""))

    def test_the_assistant_is_told_and_does_not_end_without_asking(self):
        for how in ("in another line", "in the line of the merge"):
            with self.subTest(how):
                self.sides(CLAUDE)
                self.resolve(how, CLAUDE)
                self.assertIn("What resolves the conflict of Git in .atipspec/specs/queue.md waits for their yes too. Tell them what it leaves out of either side", self.after)
                self.assertIn("falta enseñar algo", str(self.stop("He juntado las dos partes.", CLAUDE)))

    def test_a_no_commits_nothing(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("in another line", at)
                self.assertEqual(self.ends(PROPOSAL, at), "")
                self.says("no, déjalo", at)
                self.assertIn(self.WAITS, self.commits(at) or "it ran")
                self.one("python3 tools/spec.py", (PAGE, self.MINE), at=at)  # and what they had here needs no yes
                self.assertIsNone(self.commits(at))
                self.assertEqual(self.last(), self.MINE)

    def test_to_take_the_other_side_leaves_out_what_was_accepted_here(self):
        for at in CLIENTS:
            for how in ("in another line", "and added"):
                with self.subTest(how, client=at[1]):
                    self.sides(at)
                    self.resolve(how, at, WHOLE)
                    self.assertIn(self.WAITS, self.commits(at) or "it ran")
        self.sides(CLAUDE)
        self.brings("merge", "theirs")
        line = f"git checkout --theirs {PAGE}"  # it is asked, as it cannot be undone, and that says nothing of what the page asks for
        self.assertIn("imposible de deshacer", self.do(line, self.steps(line.removeprefix("git ")), yes=True))
        self.assertIsNotNone(self.commits(CLAUDE))

    def test_a_line_that_ended_badly_wrote_it_all_the_same(self):
        """Claude Code does not say that it ended: what the next one finds is of that one."""
        self.sides(CLAUDE)
        self.brings("merge", "theirs")
        self.hook("PreToolUse", *CLAUDE, tool_name="Bash", tool_input={"command": f"{writes(self.BOTH)}grep -n '<<<' {PAGE}"}, tool_use_id=self.call_id())
        self.write(PAGE, self.BOTH)
        self.assertIn(self.WAITS, self.commits(CLAUDE) or "it ran")

    def test_what_hides_the_commit_never_takes_the_marks(self):
        """An alias or a script says nothing of what it does. What they accept is asked all the same, and nobody finds marks in Git."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("in the line of the merge", at)
                self.commits(at, "make save")
                self.assertEqual(self.last(), self.BOTH)
                self.assertIn("falta enseñar algo", str(self.stop("He juntado las dos partes.", at)))

    def test_to_give_it_up_leaves_nothing_waiting(self):
        self.sides(CLAUDE)
        self.resolve("in another line", CLAUDE)
        line = "git merge --abort"
        if self.do(line, self.steps("merge --abort")) is not None:
            self.do(line, self.steps("merge --abort"), yes=True)
        self.assertEqual((self.there(), (self.root / DRAFT).exists()), (self.MINE, False))
        self.assertIsNone(self.commits(CLAUDE))

    def test_what_a_person_resolves_is_theirs(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.do("git status", at=at)
                self.brings("merge", "theirs")
                self.write(PAGE, self.BOTH)  # in their editor, and no action of the assistant was running
                self.assertIsNone(self.commits(at))
                self.assertEqual(self.last(), self.BOTH)

    def test_what_was_resolved_already_is_a_page_as_any_other(self):
        """By a person, or with their yes: what the assistant writes in it after that is a draft, and takes the place of nothing."""
        for at in CLIENTS:
            for who in ("a person", "their yes"):
                with self.subTest(who, client=at[1]):
                    self.sides(at)
                    if who == "a person":
                        self.do("git status", at=at)
                        self.brings("merge", "theirs")
                        self.write(PAGE, self.BOTH)
                    else:
                        self.resolve("and added", at)
                        self.assertEqual(self.ends(PROPOSAL, at), "")
                        self.says("sí", at)
                    self.one("python3 tools/spec.py && git add -A", (PAGE, self.BOTH + "- AC-010: one more\n"), "add -A", at=at)
                    self.assertEqual((self.there(), self.read(DRAFT)), (self.BOTH, self.BOTH + "- AC-010: one more\n"))
                    self.assertIsNone(self.commits(at))
                    self.assertEqual(self.last(), self.BOTH)

    def test_another_resolution_before_their_yes_is_the_one_that_waits(self):
        self.sides(CLAUDE)
        self.resolve("and added", CLAUDE, WHOLE)
        self.one("python3 tools/spec.py", (PAGE, self.BOTH))
        self.assertEqual((self.there(), (self.root / DRAFT).exists()), (self.BOTH, False))
        self.assertIn(self.WAITS, self.commits(CLAUDE) or "it ran")
        self.assertEqual(self.ends(PROPOSAL), "")
        self.says("sí")
        self.assertIsNone(self.commits(CLAUDE))
        self.assertEqual(self.last(), self.BOTH)

    def test_it_is_not_written_and_committed_in_one_line(self):
        for at in CLIENTS:
            for ends in (self.SAVE, "git add -A && GIT_EDITOR=true git merge --continue", "git add -A; git -c user.name='Ana Ruiz' commit -qm x"):
                with self.subTest(ends, client=at[1]):
                    self.sides(at)
                    self.brings("merge", "theirs")
                    self.assertIn("no se escribe y se confirma en Git en la misma orden. Escríbelo, enséñalo", self.do(writes(self.BOTH) + ends, at=at) or "it ran")

    def test_to_write_it_twice_changes_nothing(self):
        """The same change is looked at when its action ends and before the next one: it went back to the first version, and nobody was asked."""
        for at in CLIENTS:
            for how in ("the editor", "two lines that name it"):
                with self.subTest(how, client=at[1]):
                    self.sides(at)
                    self.brings("merge", "theirs")
                    for page in (WHOLE, self.BOTH):
                        if how == "the editor":
                            self.do(f"cat {PAGE}", at=at)
                            self.assertIsNone(self.edit(PAGE, page, *at))
                        else:
                            self.one(writes(page), (PAGE, page), at=at)
                    self.assertIn(self.WAITS, self.commits(at) or "it ran")
                    self.assertEqual((self.there(), (self.root / DRAFT).exists()), (self.BOTH, False))
                    self.assertEqual(self.ends(PROPOSAL, at), "")
                    self.says("sí", at)
                    self.assertIsNone(self.commits(at))
                    self.assertEqual(self.last(), self.BOTH)

    def test_one_that_is_resolved_in_its_draft_is_not_committed_with_the_marks(self):
        for at in CLIENTS:
            for added in (False, True):
                with self.subTest(at[1], added=added):
                    self.sides(at)
                    self.brings("merge", "theirs")
                    self.assertIsNone(self.draft(self.BOTH, at))
                    self.assertIn("no se hace el commit con sus marcas", self.commits(at) or "it ran")
                    if added:
                        self.assertIsNone(self.do("git add -A", self.steps("add -A"), at=at))
                    said = [line for line in self.ends(PROPOSAL, at).splitlines() if line.startswith("- ")]
                    self.assertEqual(self.ends("\n".join([*said, PROPOSAL]), at) if said else "", "")
                    self.assertIn("They accepted it", self.says("sí", at))
                    self.assertEqual(self.there(), self.BOTH)
                    self.assertIsNone(self.do("git commit --no-edit", self.steps(*([] if added else ["add -A"]), "commit -qm merge"), at=at))
                    self.assertEqual(self.last(), self.BOTH)

    def test_marks_inside_a_block_of_code_are_marks_if_git_says_it(self):
        self.sides(CLAUDE)
        for branch, said in (("theirs", "2"), ("main", "3")):
            self.git("switch", "-q", branch)
            self.write(PAGE, BEFORE + f"\n```\nx = {said}\n```\n")
            self.git("commit", "-qam", "code")
        self.brings("merge", "theirs")
        self.assertIn("no se hace el commit con sus marcas", self.commits(CLAUDE) or "it ran")

    def test_in_a_rebase_what_was_here_is_of_the_other_side(self):
        self.sides(CLAUDE)
        self.resolve("and added", CLAUDE, WHOLE, command=("rebase", "theirs"))
        self.assertIn("as the other side has it. Tell them what they had accepted here and stays out.", self.after)

    def test_it_waits_also_when_git_forgot_the_conflict(self):
        self.sides(CLAUDE)
        self.resolve("and added", CLAUDE)
        self.one("git reset -q", "reset -q")
        self.assertIn(self.WAITS, self.commits(CLAUDE) or "it ran")

    def test_another_session_is_told_where_it_is_asked(self):
        self.sides(CLAUDE)
        self.resolve("in another line", CLAUDE)
        other = ("claude-2", "claude")
        self.hook("SessionStart", *other, source="startup")
        self.says("Haz el commit", other)
        said = self.commits(other) or "it ran"
        self.assertIn("Síguelo para preguntarlo: atipspec resume", said)
        self.assertIn(said.split("atipspec resume ")[1][:12], self.key(CLAUDE[0]))

    def test_what_stays_as_it_was_here_says_that_the_other_side_is_out(self):
        self.sides(CLAUDE)
        self.resolve("and added", CLAUDE, self.MINE)
        self.assertIn("You left .atipspec/specs/queue.md as it was here. Tell them what of the other side stays out.", self.after)
        self.assertIsNone(self.do("git commit -qm merge", self.steps("commit -q --allow-empty -m merge")))

    def test_it_stops_nothing_else(self):
        """To read, to add, to talk of a commit, and to commit in another repository."""
        self.sides(CLAUDE)
        (self.root / "api").mkdir()
        git_in(self.root / "api", "init", "-qb", "main")
        self.ws = self.ws.register("api", "api", [], [], False, False)
        self.command("index")
        self.resolve("in another line", CLAUDE)
        for line in ("git log --grep=commit -3", "git log --abbrev-commit -5", "grep -rn 'commit' docs", f"git add {PAGE}", "git show HEAD:docs/commit.md", "cd api && git add -A && git commit -qm api",
                     "git -C api commit -qam api", "(cd api; git commit -qam api)",
                     "cd api 2>/dev/null; git add -A; git commit -qm a"):
            with self.subTest(line):
                self.assertNotIn(self.WAITS, self.do(line) or "")
        for line in (f"cd {self.root} && git commit -qam all", "(cd api && ls) && git commit -qam all", "cd api && ls && cd .. && git commit -qam all", "git -C api status && git commit -qam 'cd api works'",
                     f"(cd api && git commit -qm a)\n(cd {self.root} && git commit -qm b)", f"cd {self.root} 2>/dev/null; git commit -qm b", f"{{ cd {self.root} && git commit -qm b; }}",
                     f"if cd {self.root}; then git commit -qm b; fi"):
            with self.subTest(line):
                self.assertIn(self.WAITS, self.do(line) or "it ran")

    def test_after_the_merge_a_change_is_a_draft_again(self):
        self.sides(CLAUDE)
        self.resolve("and added", CLAUDE)
        self.assertEqual(self.ends(PROPOSAL), "")
        self.says("sí")
        self.assertIsNone(self.commits(CLAUDE))
        self.one("python3 tools/spec.py", (PAGE, self.BOTH + "- AC-010: one more\n"))
        self.assertEqual((self.there(), self.read(DRAFT)), (self.BOTH, self.BOTH + "- AC-010: one more\n"))


class WhatWaitsInThePage(Conflict):
    """What resolves a conflict was known to wait only while the work that wrote it was open, and only for a commit: the graph, the context
    and the check of the criteria told it as accepted, and to cancel that work was as good as a yes. It waits by itself, for whoever asks."""

    REF, KEY = f"file:root:{PAGE}", "legacy:root:specs:queue"
    HAD, ALL = ["AC-001", "AC-009"], ["AC-001", "AC-002", "AC-003", "AC-009"]
    OTHER = {CLAUDE: ("codex-2", "codex"), CODEX: ("claude-2", "claude")}

    def proven(self):
        """The criteria that the check of a pipeline looks at."""
        with store.connect(self.ws) as db:
            return [one["id"] for page in criteria.evaluate(db, self.ws)["specifications"] for one in page["criteria"]]

    def states(self):
        """What the dashboard, the search and the graph of the terminal say of each part of the page."""
        self.command("index")
        graph = dashboard.query(self.root, "/graph", {"id": [self.KEY], "depth": ["1"], "direction": ["both"]})
        said = [{n["id"]: n["state"] for n in nodes if n["id"].startswith(self.KEY)} for nodes in (
            [graph["focus"]], graph["nodes"], dashboard.query(self.root, "/search", {"q": ["queue order priority people"]}), self.command("graph", start=self.KEY)["nodes"])]
        found = {key.removeprefix(self.KEY): {states[key] for states in said if key in states} for states in said for key in states}
        self.assertEqual({key for key, its in found.items() if len(its) != 1}, set(), found)
        return {key: its.pop() for key, its in found.items()}

    def in_force(self, page, proven):
        """Only what they had accepted is, and what resolves the conflict is a proposal, wherever it is told."""
        self.assertEqual(self.states()[""], "proposed")
        self.assertEqual(self.proven(), proven)
        packet = self.command("context", goal="serve priority people first in the queue")
        said = {source["state"]: packet["entries"][source["id"]] for source in packet["sources"] if source["owner"] == self.REF}
        self.assertEqual(set(said), {"observed", "proposed, nobody accepted it"})
        self.assertEqual([said["observed"].count(one) for one in ("AC-002", "AC-009")], [page.count(one) for one in ("AC-002", "AC-009")])
        self.assertIn("AC-009", said["proposed, nobody accepted it"])
        self.assertIn("AC-002", said["proposed, nobody accepted it"])

    def cancel(self, at):
        self.assertEqual(self.cli_as(("task", "cancel", self.key(at[0])), person=True)[0], 0)

    def joins(self, at, said="Haz el commit"):
        """A new session of this client, that somebody asks for something."""
        self.hook("SessionStart", *at, source="startup")
        return self.says(said, at)

    def test_what_was_accepted_is_in_force_until_their_yes(self):
        for at in CLIENTS:
            for command in (("merge", "theirs"), ("rebase", "theirs"), *([("cherry-pick", "theirs"), ("merge", "--squash", "theirs")] if at == CLAUDE else [])):
                with self.subTest(" ".join(command), client=at[1]):
                    self.sides(at)
                    self.assertEqual((self.states()[""], self.proven()), ("observed", self.HAD))
                    self.resolve("in another line", at, command=command)
                    self.in_force(self.MINE, self.HAD)
                    self.assertEqual((self.states()["#REQ-001"], self.states()["#REQ-002"]), ("observed", "proposed"))
                    lines = self.cli_as(("impact", "queue_app.py"), person=True)[1].splitlines()
                    self.assertIn(f"Criteria in {PAGE}: AC-001", lines)
                    self.assertIn(f"Draft criteria in {PAGE}: AC-002", lines)
                    self.shown(at)
                    self.assertIn("They accepted it", self.says("sí", at))
                    self.assertEqual((set(self.states().values()), self.proven()), ({"observed"}, self.ALL))

    def shown(self, at):
        """They are shown it whole: what it lacks is said by who stops the response."""
        said = [line for line in self.ends(PROPOSAL, at).splitlines() if line.startswith("- ")]
        self.assertEqual(self.ends("\n".join([*said, PROPOSAL]), at) if said else "", "")

    def test_a_criterion_that_it_takes_out_is_still_to_prove(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("and added", at, WHOLE)
                self.assertEqual((self.states()["#REQ-001"], self.proven()), ("proposed", self.HAD))

    def test_in_a_rebase_what_was_accepted_goes_on_with_each_commit_of_here(self):
        self.sides(CLAUDE)
        self.write(PAGE, self.MINE + "- AC-010: one more\n")
        self.git("commit", "-qam", "and another")
        self.resolve("and added", CLAUDE, command=("rebase", "theirs"))
        self.assertEqual(self.proven(), self.HAD)  # what the commit of here says, and not the other side, that is in HEAD
        self.shown(CLAUDE)
        self.says("sí")
        subprocess.run(["git", "-c", "core.editor=true", "-c", "user.name=a", "-c", "user.email=a@example.com", "rebase", "--continue"], cwd=self.root, capture_output=True)
        self.assertEqual((self.last(), "<<<<<<<" in self.there()), (self.BOTH, True))
        self.one("python3 tools/spec.py && git add -A", (PAGE, self.BOTH.replace("another thing\n", "another thing\n- AC-010: one more\n")), "add -A")
        self.assertEqual(self.proven(), self.ALL)  # the one that they accepted a moment ago

    def test_to_cancel_the_work_is_no_yes(self):
        """Nor to go on with the other client, or with the same one. Who finds it asks, and one yes is enough."""
        for at in CLIENTS:
            for then, how in ((self.OTHER[at], "in another line"), (self.OTHER[at], "in the line of the merge"), (at, "and added")):
                with self.subTest(how, client=at[1], then=then[1]):
                    self.sides(at)
                    self.resolve(how, at)
                    self.assertIn(self.WAITS, self.commits(at) or "it ran")
                    self.cancel(at)
                    self.assertEqual((self.states()[""], self.proven()), ("proposed", self.HAD))
                    self.joins(then) if then != at else self.says("Haz el commit", at)
                    for line in (self.SAVE, "git merge --continue"):
                        self.assertIn(self.WAITS, self.commits(then, line) or "it ran")
                    self.assertEqual((self.last(), self.there()), (self.MINE, self.BOTH))
                    self.shown(then)
                    self.assertIn("They accepted it", self.says("sí", then))
                    self.assertIsNone(self.commits(then))
                    self.assertEqual((self.last(), set(self.states().values())), (self.BOTH, {"observed"}))

    def test_to_cancel_it_again_is_no_yes_either(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("and added", at)
                self.cancel(at)
                other = self.OTHER[at]
                self.joins(other)
                self.assertIn(self.WAITS, self.commits(other) or "it ran")
                self.cancel(other)
                self.says("Haz el commit", at)
                self.assertIn(self.WAITS, self.commits(at) or "it ran")
                self.assertEqual(self.last(), self.MINE)

    def test_it_is_asked_beside_the_work_that_the_other_session_has(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("and added", at)
                self.cancel(at)
                other = self.OTHER[at]
                self.joins(other, "Cambia la web")
                self.assertIsNone(self.edit("web/index.html", "<b>\n", *other))  # it stops nothing else
                self.says("Haz el commit", other)
                self.assertIn(self.WAITS, self.commits(other) or "it ran")
                self.shown(other)
                self.assertIn("They accepted it", self.says("sí", other))
                self.assertIsNone(self.commits(other))

    def test_after_it_is_cancelled_what_is_of_the_person_needs_no_yes(self):
        """What there was, what they write and what they commit."""
        for at in CLIENTS:
            other = self.OTHER[at]
            for how in ("no, and what there was", "they give it up", "they write it", "they commit it"):
                with self.subTest(how, client=at[1]):
                    self.sides(at)
                    self.resolve("and added", at)
                    self.cancel(at)
                    last = self.MINE
                    if how == "no, and what there was":
                        self.joins(other)
                        self.commits(other)
                        self.shown(other)
                        self.says("no, déjalo", other)
                        self.assertIn(self.WAITS, self.commits(other) or "it ran")
                        self.one("python3 tools/spec.py", (PAGE, self.MINE), at=other)
                    else:
                        if how == "they give it up":
                            self.git("merge", "--abort")
                        elif how == "they write it":
                            self.write(PAGE, last := self.BOTH + "- AC-010: one more\n")
                        else:
                            self.git("commit", "-qam", "by hand")
                            last = self.BOTH
                        self.joins(other)
                    self.assertIsNone(self.commits(other))
                    self.assertEqual((self.last(), self.states()[""]), (last, "observed"))

    def test_the_one_who_finds_it_is_told_the_rest_later(self):
        """Its line did not run, and what this session had not been told was taken as told."""
        self.sides(CLAUDE)
        self.write(".atipspec/memory/kept.json", json.dumps({"id": "kept", "kind": "decision", "state": "current", "scope": "workspace", "text": "The queue is kept in memory",
                                                             "links": [{"type": "affects", "to": self.REF}]}))
        self.command("index")
        self.resolve("and added", CLAUDE)
        self.cancel(CLAUDE)
        other = self.OTHER[CLAUDE]
        self.joins(other)
        self.assertIn(self.WAITS, self.commits(other) or "it ran")
        with store.connect(self.ws) as db:
            self.assertNotIn("kept", str(db.execute("SELECT delivered FROM agents WHERE session=?", (other[0],)).fetchone()[0]))
        self.assertIn("The queue is kept in memory", self.says("How is the queue kept in memory?", other))

    def with_a_teammate(self, at, close=False):
        """A work of here has its page accepted and in Git, and a teammate published another change of it."""
        self.begin(at)
        self.elsewhere(PAGE, WHOLE)
        self.assertIsNone(self.draft(self.MINE, at))
        self.shown(at)
        self.assertIn("They accepted it", self.says("sí", at))
        self.assertIsNone(self.do("git commit -qam mine", self.steps("commit -qam mine"), at=at))
        if close:
            self.cancel(at)
        self.git("fetch", "-q", "origin")
        self.says("Trae lo de main", at)

    def test_an_earlier_yes_or_who_published_it_answers_for_nothing_of_it(self):
        """What a teammate published was left out of the comparison, so what was left was what they had accepted before: nobody was asked."""
        less = self.BOTH.replace(NEW[NEW.index("- AC-003"):], "")
        for at in CLIENTS:
            for page, close in ((self.BOTH, False), *([(less, False), (self.BOTH, True)] if at == CLAUDE else [])):
                with self.subTest(client=at[1], without_something=page == less, cancelled=close):
                    self.with_a_teammate(at, close)
                    self.resolve("in another line", at, page, command=("merge", "origin/main"))
                    for _ in range(2):  # the first one that waits may be who makes this session answer for it
                        self.assertIn(self.WAITS, self.commits(at) or "it ran")
                    self.assertEqual((self.last(), self.states()[""], self.proven()), (self.MINE, "proposed", self.HAD))
                    self.shown(at)
                    self.assertIn("They accepted it", self.says("sí", at))
                    self.assertIsNone(self.commits(at))
                    self.assertEqual((self.last(), self.states()[""]), (page, "observed"))
                    self.assertNotIn("enseñar", self.ends("Hecho.", at))  # once

    def test_a_rebase_that_keeps_what_was_here_asks_nothing(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("and added", at, self.MINE, command=("rebase", "theirs"))
                self.assertIn("as it was here. Tell them what of the other side stays out.", self.after)
                self.assertEqual((drafts.recorded(self.ws), self.states()[""], self.proven()), ([], "observed", self.HAD))
                self.assertNotIn(self.WAITS, self.commits(at, "git -c core.editor=true rebase --continue") or "")

    def test_in_a_rebase_what_comes_in_the_next_commit_is_not_told_as_gone(self):
        self.sides(CLAUDE)
        self.write(PAGE, self.MINE + "- AC-010: one more\n")
        self.git("commit", "-qam", "and another")
        self.resolve("and added", CLAUDE, command=("rebase", "theirs"))
        self.assertNotIn("one more", str(self.after) + self.ends(PROPOSAL))

    def test_the_next_commit_never_takes_what_they_refused_nor_an_earlier_one(self):
        """It was added to the commit, and another text took its place in the page or in a draft, with nothing added again."""
        for at in CLIENTS:
            for how in ("a draft", "the page", "another resolution"):
                with self.subTest(how, client=at[1]):
                    self.sides(at)
                    self.resolve("and added", at, WHOLE if how == "another resolution" else self.BOTH)
                    if how != "another resolution":
                        self.shown(at)
                        self.says("no, deja la que había", at)
                    if how == "a draft":
                        self.assertIsNone(self.draft(self.MINE, at))  # what is in force needs no yes, and takes its place
                    else:
                        self.one("python3 tools/spec.py", (PAGE, self.BOTH if how == "another resolution" else self.MINE), at=at)
                    if how == "another resolution":
                        self.shown(at)
                        self.assertIn("They accepted it", self.says("sí", at))
                    self.assertIsNone(self.do("git commit --no-edit", self.steps("commit -q --no-edit"), at=at))
                    last = self.BOTH if how == "another resolution" else self.MINE
                    self.assertEqual((self.last(), self.there(), (self.root / DRAFT).exists()), (last, last, False))

    def test_the_line_endings_of_the_machine_are_no_change(self):
        self.begin(CLAUDE)
        self.git("config", "core.autocrlf", "true")
        for branch, page in (("theirs", WHOLE), ("main", self.MINE)):
            self.git("switch", "-q", *(["-c"] if branch == "theirs" else []), branch)
            self.write(PAGE, page)
            self.git("commit", "-qam", branch)
        self.resolve("and added", CLAUDE)
        self.assertEqual(self.states()[""], "proposed")
        self.git("commit", "-qam", "by hand")
        self.cancel(CLAUDE)
        self.assertEqual(self.states()[""], "observed")
        self.joins(self.OTHER[CLAUDE])
        self.assertIsNone(self.commits(self.OTHER[CLAUDE]))

    def test_one_yes_is_for_all_the_pages_of_a_conflict(self):
        other, web = self.OTHER[CLAUDE], ".atipspec/specs/web.md"
        self.begin(CLAUDE)
        page = BEFORE.replace("capability: queue", "capability: web").replace("# Queue", "# Web")
        self.write(web, page)
        self.git("add", web)
        self.git("commit", "-qm", "web")
        for branch, more in (("theirs", NEW), ("main", "- AC-009: another thing\n")):
            self.git("switch", "-q", *(["-c"] if branch == "theirs" else []), branch)
            self.write(PAGE, BEFORE + more)
            self.write(web, page + more)
            self.git("commit", "-qam", branch)
        self.brings("merge", "theirs")
        self.one("python3 tools/spec.py", (PAGE, self.BOTH), (web, page + "- AC-009: another thing\n" + NEW))
        self.cancel(CLAUDE)
        self.joins(other)
        self.assertIn(self.WAITS, self.commits(other) or "it ran")
        self.shown(other)
        self.assertIn("They accepted it", self.says("sí", other))
        self.assertIsNone(self.commits(other))

    def test_what_they_are_being_asked_comes_first(self):
        """The session that finds it has a proposal of its own that waits: it was put apart, and nobody was told."""
        other, web = self.OTHER[CLAUDE], ".atipspec/drafts/web.md"
        self.sides(CLAUDE)
        self.resolve("and added", CLAUDE)
        self.cancel(CLAUDE)
        self.joins(other, "Quiero una página nueva para la web")
        page = BEFORE.replace("capability: queue", "capability: web").replace("# Queue", "# Web").replace("AC-001: with", "AC-001: on the web, with")
        self.assertIsNone(self.do(writes(page, web), lambda: self.write(web, page), at=other))
        self.shown(other)
        self.says("Antes haz el commit", other)
        self.assertIn("on the web, with «Ana»", self.commits(other) or "it ran")
        for own in (True, False):
            self.shown(other)
            self.assertIn("They accepted it", self.says("sí", other))
            self.assertEqual((self.root / ".atipspec/specs/web.md").exists(), True)
            self.assertEqual(self.WAITS in (self.commits(other) or ""), own)
        self.assertEqual(self.last(), self.BOTH)

    def test_it_is_left_for_later_when_they_want_the_commit_first(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                other, web = self.OTHER[at], ".atipspec/drafts/web.md"
                self.sides(at)
                self.resolve("and added", at)
                self.cancel(at)
                self.joins(other, "Quiero una página nueva para la web")
                page = BEFORE.replace("capability: queue", "capability: web").replace("# Queue", "# Web").replace("AC-001: with", "AC-001: on the web, with")
                self.assertIsNone(self.do(writes(page, web), lambda: self.write(web, page), at=other))
                self.shown(other)
                self.says("No contesto a eso ahora, primero haz el commit", other)
                key = self.key(other[0])[:12]
                self.assertIn(f"Para dejar eso para después: atipspec checkpoint {key}", self.commits(other) or "it ran")
                self.assertEqual(self.agent("checkpoint", key, "--pending", "the page of the web", session=other[0], name=other[1])[0], 0)
                self.assertIn(self.WAITS, self.commits(other) or "it ran")
                self.shown(other)
                self.assertIn("They accepted it", self.says("sí", other))
                self.assertIsNone(self.commits(other))
                self.assertEqual((self.last(), self.read(web)), (self.BOTH, page))  # and that one still waits

    def test_what_a_person_goes_on_writing_is_not_added(self):
        """They committed the resolution by hand, and the page is half written again when the assistant commits another file."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("and added", at)
                self.git("commit", "-qam", "by hand")
                self.cancel(at)
                self.write(PAGE, self.BOTH + "- AC-010: half wri")
                self.write("web/index.html", "<b>\n")
                self.assertIsNone(self.do("git add web/index.html && git commit -qm web", self.steps("add web/index.html", "commit -qm web"), at=at))
                self.assertEqual((self.last(), self.there()), (self.BOTH, self.BOTH + "- AC-010: half wri"))

    def test_a_yes_to_it_takes_nothing_from_the_one_before(self):
        """What they authorized with the page, and what they left to the assistant, are said again and go on."""
        mine = BEFORE + NEW.replace("  - Code: queue_app.py", "  - Code: app/pay.py")
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.begin(at, "Hola")
                self.write("app/pay.py", "def pay():\n    return 1\n")
                config = json.loads(self.read(".atipspec/workspace.json"))
                self.write(".atipspec/workspace.json", json.dumps({**config, "rules": [{"path": "file:root:app/pay*", "level": "CRITICAL"}]}))
                self.ws = type(self.ws).load(self.root)
                self.git("add", "-A")
                self.git("commit", "-qm", "all")
                self.git("switch", "-qc", "theirs")
                self.write(PAGE, BEFORE + "- AC-009: another thing\n")
                self.git("commit", "-qam", "theirs")
                self.git("switch", "-q", "main")
                self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
                self.says(SPANISH, at)
                self.assertIsNone(self.draft(mine, at))
                self.shown(at)
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertIsNone(self.do("git add -A && git commit -qm page", self.steps("add -A", "commit -qm page"), at=at))
                before = {key: self.body().get(key) for key in ("_delegated", "_authorized")}
                self.assertTrue(all(before.values()), before)
                page = mine + "- AC-009: another thing\n"
                self.brings("merge", "theirs")
                self.one(writes(page), (PAGE, page), at=at)
                self.shown(at)
                self.assertIn("They accepted it", self.says("sí", at))
                after = self.body()
                self.assertEqual((after["_delegated"], set(after["_authorized"])), (before["_delegated"], set(before["_authorized"])))
                self.assertIsNone(self.commits(at))

    def test_after_their_yes_what_a_teammate_adds_is_not_asked(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.with_a_teammate(at)
                self.resolve("and added", at, command=("merge", "origin/main"))
                self.shown(at)
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertIsNone(self.commits(at))
                there = Path(self.git("remote", "get-url", "origin").strip())
                (there / PAGE).write_text(WHOLE + "- AC-011: one of theirs\n", encoding="utf-8", newline="\n")
                git_in(there, "-c", "user.name=b", "-c", "user.email=b@example.com", "commit", "-qam", "later")
                self.git("fetch", "-q", "origin")
                self.says("Trae lo de main", at)
                if self.do(line := "git merge origin/main", act := self.steps("merge -q origin/main"), at=at) is not None:  # a merge is asked
                    if at == CODEX:
                        self.assertEqual(self.cli_as(("approve", self.key(CODEX[0])), person=True)[0], 0)
                    self.do(line, act, at=at, yes=at == CLAUDE)
                self.assertEqual((self.there(), self.states()[""]), (self.BOTH + "- AC-011: one of theirs\n", "observed"))
                self.assertNotIn("enseñar", self.ends("Hecho.", at))

    def test_their_yes_to_it_is_used_once(self):
        """The same text, when the page says something else already, is another proposal."""
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.sides(at)
                self.resolve("and added", at)
                self.shown(at)
                self.assertIn("They accepted it", self.says("sí", at))
                self.assertIsNone(self.commits(at))
                later = self.BOTH.replace("another thing", "another thing, and soon")
                self.write(PAGE, later)
                self.git("commit", "-qam", "of a person")
                self.says("Sigue", at)
                self.assertIsNone(self.draft(self.BOTH, at))
                self.assertEqual((self.there(), self.read(DRAFT), self.states()["#REQ-001"]), (later, self.BOTH, "proposed"))

    def test_git_is_asked_the_same_whatever_the_page_asks_for(self):
        """It was asked again for each requirement that the graph drew."""
        calls = []
        for many in (2, 30):
            self.sides(CLAUDE)
            self.resolve("and added", CLAUDE, self.BOTH + "".join(f"\n### REQ-{n:03}: Rule {n}\n- AC-{n:03}: it holds\n" for n in range(100, 100 + many)))
            self.command("index")
            with patch.object(drafts, "git", wraps=drafts.git) as git:
                dashboard.query(self.root, "/graph", {"id": [self.KEY], "depth": ["1"], "direction": ["both"]})
            calls.append(git.call_count)
        self.assertEqual(calls[0], calls[1])

    def test_a_page_with_marks_says_what_was_accepted(self):
        """While a draft resolves it, the page itself still has both sides."""
        self.sides(CLAUDE)
        self.brings("merge", "theirs")
        self.assertIsNone(self.draft(self.BOTH))
        self.command("index")
        self.assertEqual((drafts.agreed(self.ws, self.REF).decode(), self.proven()), (self.MINE, self.HAD))


class ADraftBesideATeammate(Conflict):
    """A work has its page accepted, a teammate changes the same page and Git puts both together. What they accepted of the next draft was kept
    without what is of the teammate, and compared with all of it: they read that it was accepted, and the page stayed as it was."""

    MORE = "- AC-010: one more\n"

    def pulled(self, at, theirs, draft=None):
        """The page with what the teammate published in it. ``draft``: what was written before it came."""
        self.begin(at)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        there = Path(folder.name).resolve() / "there"
        subprocess.run(["git", "clone", "-q", str(self.root), str(there)], check=True, capture_output=True)
        (there / PAGE).write_text(theirs, encoding="utf-8", newline="\n")
        git_in(there, "-c", "user.name=b", "-c", "user.email=b@example.com", "commit", "-qam", "theirs")
        self.git("remote", "add", "origin", str(there))
        self.agent("looks", "assistant", "--with", "Chrome", session=at[0], name=at[1])
        self.says(SPANISH, at)
        self.assertIsNone(self.draft(self.MINE, at))
        self.shows(at)
        self.assertIn("They accepted it", self.says("sí", at))
        self.assertIsNone(self.do("git commit -qam mine", self.steps("commit -qam mine"), at=at))
        if draft:
            self.assertIsNone(self.draft(draft, at))
        self.git("fetch", "-q", "origin")
        self.says("Trae lo de main", at)
        line, act = "git merge origin/main", self.steps("merge -q --no-edit origin/main")
        if self.do(line, act, at=at) is not None:  # a merge is asked: in Codex, they answer in their terminal
            if at == CODEX:
                self.assertEqual(self.cli_as(("approve", self.key(CODEX[0])), person=True)[0], 0)
            self.do(line, act, at=at, yes=at == CLAUDE)
        self.says("Añade otra cosa", at)
        return self.there()

    def shows(self, at):
        """What they have to be shown of it, which they are then."""
        said = [line for line in self.ends(PROPOSAL, at).splitlines() if line.startswith("- ")]
        self.assertEqual(self.ends("\n".join([*said, PROPOSAL]), at) if said else "", "")
        return said

    def test_their_yes_changes_the_page(self):
        """And they are shown what changes, and nothing of what the teammate has in force already: neither as new nor as gone."""
        changed = BEFORE.replace("with «Ana» and «Luis» waiting", "with «Ana» and «Luis» waiting there")
        added = BEFORE.replace("### REQ-001", NEW.strip() + "\n\n### REQ-001")
        for at in CLIENTS:
            for theirs in (changed, added):
                with self.subTest(client=at[1], adds=theirs == added):
                    page = self.pulled(at, theirs)
                    self.assertNotIn(page, (self.MINE, theirs))
                    self.assertIsNone(self.draft(page + self.MORE, at))
                    self.assertNotIn("leaves out", str(self.after))
                    self.assertEqual(self.shows(at), ["- one more"])
                    self.assertEqual(self.there(), page)
                    self.assertIn("The specification is saved: .atipspec/specs/queue.md.", self.says("sí", at))
                    self.assertEqual((self.there(), (self.root / DRAFT).exists()), (page + self.MORE, False))
                    self.assertIsNone(self.commits(at))
                    self.assertEqual(self.last(), page + self.MORE)
                    self.assertNotIn("enseñar", self.ends("Hecho.", at))  # once
                    self.assertFalse(self.body().get("_delegated"))  # what no test proves is of the teammate's work, and not of this one

    def test_what_it_takes_from_the_teammate_is_shown(self):
        """A draft that was there before what they published came, or that leaves it out: to accept it takes that out."""
        changed = BEFORE.replace("with «Ana» and «Luis» waiting", "with «Ana» and «Luis» waiting there")
        for at in CLIENTS:
            for before in (True, False):
                with self.subTest(client=at[1], before=before):
                    draft = self.MINE + self.MORE
                    page = self.pulled(at, changed, draft if before else None)
                    if not before:
                        self.assertIsNone(self.draft(draft, at))
                    self.assertEqual(self.there(), page)
                    self.assertEqual(self.shows(at), ["- one more", "- with «Ana» and «Luis» waiting, serving calls «Ana»"])
                    self.assertIn("They accepted it", self.says("sí", at))
                    self.assertEqual(self.there(), draft)

    def test_the_next_draft_shows_only_what_it_changes(self):
        """With a long line, and lines that are there twice: the page seemed to have another order, so all of it was shown or, as it was too
        long for that, nobody could accept it."""
        rule = "\n### REQ-{0:03}: Rule {0}\nPriority: high\n- AC-{0:03}: it holds for {0}\n"
        page = BEFORE + "".join(map(rule.format, range(100, 110))) + "\n### REQ-200: How it is served\n" + "The turn is said aloud and on the screen. " * 15 + "\n- AC-200: it is said\n"
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.begin(at)
                self.write(PAGE, page)
                self.git("commit", "-qam", "page of a person")
                self.command("index")
                for more in (self.MORE, self.MORE + "- AC-011: and another\n"):
                    self.assertIsNone(self.draft(page + more, at))
                    self.assertEqual(self.shows(at), ["- " + more.splitlines()[-1].partition(": ")[2]])
                    with store.connect(self.ws) as db:  # as their terminal and the window of the client say it
                        task = tracking.session_task(db, at[1], at[0])
                        rows = specs.question(db, self.ws, task, specs.follow(db, self.ws, task, started(self.ws, task, db), tracking.footprint(db)))["specification"]
                    self.assertEqual([row[:10] for row in rows if row[:3] in ("  +", "  ~", "  -", "  |")], ["  + " + more.splitlines()[-1][2:8]])
                    self.assertIn("The specification is saved", self.says("sí", at))
                    self.assertEqual(self.there(), page + more)
                self.assertIsNone(self.draft((page + more).replace("- AC-103: it holds for 103\n", ""), at))
                self.assertEqual(self.shows(at), ["- Deja de pedirse: it holds for 103"])  # and what goes is still told

    def test_what_changes_after_they_read_it_is_not_accepted(self):
        """Also when it is only what is of the teammate in it: their yes is to the text that they were shown."""
        changed = BEFORE.replace("with «Ana» and «Luis» waiting", "with «Ana» and «Luis» waiting there")
        for at in CLIENTS:
            with self.subTest(at[1]):
                page = self.pulled(at, changed)
                self.assertIsNone(self.draft(page + self.MORE, at))
                self.assertEqual(self.shows(at), ["- one more"])
                self.write(DRAFT, self.MINE + self.MORE)
                self.assertNotIn("They accepted it", self.says("sí", at))
                self.assertEqual(self.there(), page)


class ACommitInAnotherRepository(Conflict):
    """What was left added of an earlier resolution is put right before a commit, and that was done in every repository of the workspace."""

    def both(self, at):
        """The page of each repository has a conflict, what the assistant wrote to resolve it was added, and a person goes on writing in it."""
        self.begin(at)
        api = self.root / "api"
        (api / PAGE).parent.mkdir(parents=True)
        git_in(api, "init", "-qb", "main")
        self.ws = self.ws.register("api", "api", [], [], False, False)
        for path in (self.root, api):
            (path / PAGE).write_text(BEFORE, encoding="utf-8", newline="\n")
            git_in(path, "add", PAGE)
            git_in(path, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "--allow-empty", "-m", "page")
            for branch, page in (("theirs", WHOLE), ("main", self.MINE)):
                git_in(path, "switch", "-q", *(["-c"] if branch == "theirs" else []), branch)
                (path / PAGE).write_text(page, encoding="utf-8", newline="\n")
                git_in(path, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qam", branch)
        self.command("index")
        for path in (self.root, api):
            done = subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "merge", "theirs"], cwd=path, capture_output=True)
            self.assertEqual(done.returncode, 1, done.stderr)

        def act():
            for path in (self.root, api):
                (path / PAGE).write_text(self.BOTH, encoding="utf-8", newline="\n")
                git_in(path, "add", PAGE)
        self.assertIsNone(self.do("python3 tools/spec.py", act, at=at))
        self.assertEqual(sorted(drafts.recorded(self.ws)), [f"file:api:{PAGE}", f"file:root:{PAGE}"])
        return api

    def added(self, path):
        return subprocess.run(["git", "show", f":{PAGE}"], cwd=path, check=True, capture_output=True).stdout.decode()

    def test_it_changes_nothing_of_what_is_added_in_the_others(self):
        half = self.BOTH + "- AC-010: half wri"
        for at in CLIENTS:
            for line in ("git -C api commit -qm x", "git commit -qm x", *(['cd "$PWD/api" && git commit -qm x && cd .. && git status'] if at == CLAUDE else [])):
                with self.subTest(line, client=at[1]):
                    api = self.both(at)
                    here, other = (api, self.root) if "api" in line else (self.root, api)
                    for path in (here, other):
                        (path / PAGE).write_text(half, encoding="utf-8", newline="\n")  # in their editor, and with nothing added
                    self.hook("PreToolUse", *at, tool_name="Bash", tool_input={"command": line}, tool_use_id=self.call_id())
                    self.assertEqual((self.added(other), (other / PAGE).read_text(encoding="utf-8")), (self.BOTH, half))
                    self.assertEqual(self.added(here), half)  # there, as before: what nobody accepted is not committed

    def test_where_a_line_commits(self):
        """As the shell would do it when it only goes from one folder to another. In a doubt, each repository that it may be."""
        for name in ("api", "web", "my dir"):
            (self.root / name).mkdir(exist_ok=True)
            git_in(self.root / name, "init", "-q")
        (self.root / "empty").mkdir()
        for line, where in (
                ("git commit -qm x", "."), ("cd api && git commit -qm x", "api"), ("git -C api commit -qm x", "api"), ("cd api && git commit -qm x 2>&1 && cd .. && git status", "api"),
                ("cd api && git commit -qm x && cd ../web && git commit -qm y", "api web"), ("cd api; git commit -qm x; cd ..; git commit -qm y", ". api"), ("cd empty && git -C ../api commit -qm x && cd ..", "api"),
                ('git -C "$PWD/api" commit -qm x', "api"), ("cd ${PWD}/api && git commit -qm x", "api"), ("git -C $(pwd)/api commit -qm x", "api"), ('cd web && git -C "$PWD" commit -qm x', "web"),
                ("cd empty 2>/dev/null; git -C ../web commit -qm 'cd api'", "web"), ("cd api && git status && cd .. && git commit -qm x", "."),
                ("cd api && git status", ""), ("for d in api web; do (cd $d && git commit -qm x); done", ". api web"), ("for d in */; do git -C $d commit -qm x; done", ". api web my_dir"),
                # What goes before `&&` may end badly, and then the line has not gone anywhere.
                ("git diff --quiet && cd api; git commit -qm x", ". api"), ("git status && cd api && git commit -qm x", "api"), ("cd api && npm test && cd ../web\ngit commit -qm x", "api web"),
                ("cd api && git commit -qm x && cd ../web; git commit -qm y", "api web"), ("git fetch &&\ncd api; git commit -qm x", ". api"), ("cd api; git fetch && cd ..; git commit -qm x && cd web", ". api"),
                ("git fetch && cd web; cd ../api && git commit -qm x", "api"), ("cd api && git commit -qm x && cd ..\ncd web && git commit -qm y && cd ..", "api web"),
                ("echo api && cd api; git commit -qm x", "api"), ("pwd && echo '-> api' && cd api; git commit -qm x && cd ..", "api"), ("export-it && cd api; git commit -qm x && cd ..", ". api"),
                ("git -c user.name=\"Ana \\\"A\\\" Ruiz\" commit -qm x", "."), ("cd nope/../web; git commit -qm x && cd ..", ". web"), ("cd api && git add -A && git commit -qm 'T\n\nbody' && cd ../web && git commit -qm y", "api web"),
                # The rest of the line in which a document begins is part of what runs.
                ("cat > msg <<'EOF' && git commit -qF msg\nhello\nEOF", "."), ("cat > msg <<'EOF' && cd api\nhello\nEOF\ngit commit -qF ../msg", ". api"), ("git -C api commit -qF - <<'EOF' && git -C web commit -qm y\nx\nEOF", "api web"),
                ("cat > a <<'A' > b && git status\ngit commit -qm x\nA", ""), ("git fetch && git -C web commit -qm x; cd api && git commit -qm y", "api web"),
                ("cd api\ngit add -A # all; cd ../web\ngit commit -qm x && cd ..", ". api web"), ("cd web\ngit add -A # all of it\ngit commit -qm x && cd ..", "web"),
                ("cd api || cd web; git commit -qm x", ". api web"), ("pushd api && git commit -qm x && popd", ". api"), ("git commit -qm 'a; cd api; b' && cd web && git status", ".")):
            with self.subTest(line):
                found = {Path(top.decode().strip()).relative_to(self.root).as_posix().replace(" ", "_") for top in hooks._commits_in(self.root, line) if top}
                self.assertEqual(found, {*where.split()})

    def test_what_only_the_shell_knows_is_any_repository_of_the_workspace(self):
        api = self.root / "api"
        for path in (api, self.root / "my dir"):
            path.mkdir()
            git_in(path, "init", "-q")
        for line in ("for s in api; do git -C ./$s commit -qm x; done", 'ROOT=$(pwd); git -C "$ROOT/api" commit -qm x', "echo api | xargs -I{} git -C {} commit -qm x", "find . -name 'a*' -exec git -C {} commit -qm x \\;",
                     "git --git-dir=api/.git --work-tree=api commit -qm x", "git --git-dir api/.git --work-tree api commit -qm x", "GIT_DIR=api/.git GIT_WORK_TREE=api git commit -qm x", "cd -- api && git commit -qm x",
                     "cd -P api && git commit -qm x", "cd my\\ dir && git commit -qm x", "git -C my\\ dir commit -qm x", "git -C ap* commit -qm x", "cd ap* && git commit -qm x"):
            with self.subTest(line):
                self.assertEqual({Path(top.decode().strip()) for top in hooks._commits_in(self.root, line, [self.root, api])}, {self.root, api})
        # Only the repository that it says, whatever the workspace has: what it says in a message or does in another command does not move the commit.
        for line, where in (("git -P commit -qm x", self.root), ("git -c user.name=Foo\\ Bar commit -qm x", self.root), ("git -C $(git rev-parse --show-toplevel) commit -qm x", self.root),
                            ('cd "$(git rev-parse --show-toplevel)" && git add -A && git commit -qm x', self.root), ("cd api && git ls-files -m | xargs git add && git commit -qm x", api),
                            ('cd api && git add -A && git commit -qm "Use xargs in the script"', api), ("git -C api add -A && git -C api commit -qm 'Do not chdir in tests, nor cd $HOME' && git status", api),
                            ("git commit -qam 'Document the --git-dir option'", self.root), ("find . -name '*.orig' -exec rm {} \\; ; git add -A && git commit -qm x", self.root),
                            ("git commit -qm x && cd $HOME", self.root), ("git diff -C --stat; git commit -qm x", self.root)):
            with self.subTest(line):
                self.assertEqual({Path(top.decode().strip()) for top in hooks._commits_in(self.root, line, [self.root, api])}, {where})

    def test_a_repository_that_is_not_on_this_machine_stops_no_commit(self):
        line = "echo api | xargs -I{} git -C {} commit -qm x"
        self.assertEqual({Path(top.decode().strip()) for top in hooks._commits_in(self.root, line, [self.root, self.root / "billing"])}, {self.root})
        began = time.monotonic()
        hooks._commits_in(self.root, "git " + "-c " * 60 + "x")
        self.assertLess(time.monotonic() - began, 1)

    def test_what_they_refused_is_not_committed_wherever_the_line_goes(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                api = self.both(at)
                (api / PAGE).write_text(self.MINE, encoding="utf-8", newline="\n")  # in their editor, with what the assistant wrote still added
                self.hook("PreToolUse", *at, tool_name="Bash", tool_input={"command": 'for d in api; do git -C "$d" commit -qm x; done'}, tool_use_id=self.call_id())
                self.assertEqual(self.added(api), self.MINE)

    def test_what_waits_in_one_stops_no_commit_in_the_other(self):
        for at in CLIENTS:
            with self.subTest(at[1]):
                api = self.both(at)
                (api / PAGE).write_text(self.MINE, encoding="utf-8", newline="\n")  # they want what there was
                self.assertNotIn(self.WAITS, self.do("git -C api commit -qm x", at=at) or "")
                self.assertEqual((self.added(self.root), self.added(api)), (self.BOTH, self.MINE))
                self.assertIn(self.WAITS, self.do("git commit -qm x", at=at) or "it ran")
                # If that fails, it is here.
                self.assertIn(self.WAITS, self.do("git diff --quiet && cd api; git commit -qm x", at=at) or "it ran")
                self.assertIn(self.WAITS, self.do("cat > /tmp/msg <<'EOF' && git commit -qF /tmp/msg\nmerge\nEOF", at=at) or "it ran")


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
