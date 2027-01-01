"""The thirteenth real run, with Codex and Claude Code. Who let a file go in the chat of Codex was asked for it again at
the end: Codex asked with a patch and deleted it with `rm`, and a patch was no better, because it leaves nothing to compare with what
they read. And a window opened for `node --check`, that only reads. Beside each one, what has to be asked as before."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from atipspec.harness import effects
from tests import test_twelfth_run as twelfth
from tests.test_authorized_before import Before
from tests.test_chat_decisions import ASK
from tests.test_codex_conversation import Codex
from tests.test_daily_flow import REPORT
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_real_conversation import PAGE
from tests.test_tenth_run import Tenth
from tests.test_what_they_decided import CLIENTS

MORE, ONE, SECOND, TWO = twelfth.MORE, twelfth.ONE, twelfth.SECOND, twelfth.TWO
LONELY, STYLE = "web/old.css", "web/style.css"
AGAIN = "Deleted without a person's authorization"


class AFileThatTheyLetGo(Tenth):
    at = CODEX
    patch, begins = Codex.patch, twelfth.AWholeTestFile.begins

    def starts(self, *paths, notes=True):
        self.setUp()
        self.begins({path: ONE if path.endswith(".py") else f"/* {path} */\n" for path in paths}, CODEX, notes)

    def away(self, *paths, only=None):
        """The patch that deletes these files. ``only``: those that go in truth."""
        def act():
            for path in paths if only is None else only:
                (self.root / path).unlink()
        return self.patch("\n".join(f"*** Delete File: {path}" for path in paths), act)

    def yes(self, *paths):
        """It is asked, they read what goes and they say yes."""
        said = self.patch("\n".join(f"*** Delete File: {path}" for path in paths), lambda: self.fail("it ran"))
        if "Update File" in str(said):  # the first time it is told that it may only change it
            said = self.patch("\n".join(f"*** Delete File: {path}" for path in paths), lambda: self.fail("it ran"))
        self.assertIn(ASK["action"], str(said))
        self.assertEqual(self.ends("Hay que borrar esto:\n\n" + "\n".join(f"- `{path}`" for path in paths) + f"\n\n{ASK['action']}", CODEX), "")
        self.assertIn("They accepted it", self.says("sí", CODEX))

    def let(self):
        return self.body(self.key(CODEX[0])).get("authorized_deletions") or []

    def closes(self, passes=True):
        self.run_tests(*CODEX)
        code, text = self.finished(CODEX)
        self.assertEqual(code == 0, passes, text)
        if passes:
            self.assertNotIn(ASK["action"], text)
        return text

    def test_one_yes_is_enough(self):
        for paths in ((MORE,), (LONELY,), (MORE, LONELY)):
            for notes in (False, True):
                with self.subTest(paths, notes=notes):
                    self.starts(*paths, notes=notes)
                    self.yes(*paths)
                    self.assertIsNone(self.away(*paths))
                    self.assertEqual(self.let(), sorted(f"file:root:{path}" for path in paths))
                    self.closes()

    def test_a_test_file_is_split_in_two(self):
        self.setUp()
        self.begins({MORE: TWO}, CODEX, notes=False)
        for path, text in (("tests/test_a.py", ONE), ("tests/test_b.py", SECOND)):
            self.assertIsNone(self.edits(path, text, CODEX))
        self.yes(MORE)
        self.assertIsNone(self.away(MORE))
        self.closes()

        self.assertEqual(self.let(), [f"file:root:{MORE}"])

    def test_however_it_is_deleted(self):
        """What Codex did: it asks with a patch, and deletes it with a line."""
        for line in ("rm {}", "rm -f {}", "git rm {}", "git rm -q {}", "rm ./{} && ls"):
            for path in (MORE, LONELY):
                with self.subTest(line, path=path):
                    self.starts(path)
                    self.yes(path)
                    self.assertIsNone(self.do(line.format(path), (self.root / path).unlink, at=CODEX))
                    self.assertEqual(self.let(), [f"file:root:{path}"])
                    self.closes()

    @unittest.skipIf(os.name == "nt", "its line is of a shell")
    def test_it_goes_in_the_line_that_ends_the_work(self):
        self.starts(MORE)
        self.yes(MORE)
        self.run_tests(*CODEX)

        def act():
            (self.root / MORE).unlink()
            code, text = self.finished(CODEX)
            self.assertEqual(code, 0, text)
        self.assertIsNone(self.do(f"rm {MORE} && atipspec finish", act, at=CODEX))

    def test_the_tests_that_are_left_are_run(self):
        """That they let the old file go says nothing of the new ones."""
        self.setUp()
        self.begins({MORE: TWO}, CODEX, notes=False)
        self.assertIsNone(self.edits("tests/test_a.py", TWO + "\n", CODEX))
        self.yes(MORE)
        self.assertIsNone(self.do(f"rm {MORE}", (self.root / MORE).unlink, at=CODEX))
        code, text = self.runs("finish", at=CODEX)
        self.assertEqual(code, 1)
        self.assertIn("JUnit report", text)
        self.assertNotIn("test file deleted", text)
        self.closes()

    def test_two_that_they_let_go_go_one_by_one(self):
        self.starts(MORE, LONELY)
        self.yes(MORE, LONELY)
        for path in (MORE, LONELY):
            self.assertIsNone(self.away(path))
        self.closes()

    def test_the_other_client_goes_on_after_it(self):
        self.starts(MORE)
        self.yes(MORE)
        self.assertIsNone(self.away(MORE))
        key = self.key(CODEX[0])
        self.hook("SessionEnd", *CODEX, reason="other")
        self.hook("SessionStart", *CLAUDE, source="startup")
        self.says("Sigue con lo que quedó a medias", CLAUDE)
        self.assertEqual(self.runs("resume", key, at=CLAUDE)[0], 0)
        self.run_tests(*CLAUDE)
        code, text = self.finished(CLAUDE)
        self.assertEqual(code, 0, text)

    # What their yes does not say is asked as before.
    def test_it_is_once_and_another_yes_is_another_time(self):
        self.starts(LONELY)
        for _ in range(3):
            self.yes(LONELY)
            self.assertIsNone(self.away(LONELY))
            self.write(LONELY, f"/* {LONELY} */\n")
        self.assertIsNotNone(self.patch(f"*** Delete File: {LONELY}", lambda: self.fail("it ran")))

    def test_a_patch_that_failed_let_nothing_go(self):
        self.starts(MORE)
        self.yes(MORE)
        self.assertIsNone(self.away(MORE, only=()))
        self.assertEqual(self.let(), [])
        self.assertIsNone(self.away(MORE))  # it is still theirs to be done, once
        self.closes()

    def test_what_went_beside_it_was_not_let_go(self):
        self.starts(MORE, LONELY)
        self.yes(LONELY)
        self.assertIsNone(self.away(LONELY, only=(LONELY, MORE)))
        self.assertEqual(self.let(), [f"file:root:{LONELY}"])
        self.run_tests(*CODEX)
        self.assertEqual(self.finished(CODEX)[0], 1)

    def test_with_a_line_it_was_as_they_read_it(self):
        """It was written again after their yes, and committed: Git keeps it, so nobody stops the line. It is not what they let go."""
        self.starts(MORE)
        self.yes(MORE)
        self.write(MORE, TWO)
        self.git("add", "-A")
        self.git("commit", "-qm", "two")
        self.assertIsNone(self.do(f"rm {MORE}", (self.root / MORE).unlink, at=CODEX))
        self.assertEqual(self.let(), [])
        self.closes(False)

    def test_a_line_that_does_more_is_asked(self):
        """Their yes was to those files, and to nothing else that the line may do."""
        for line in (f"git rm -q {LONELY} {STYLE}", f"git rm -q {LONELY} && git push --force", "git rm -rf web", f"python3 -c \"import os; os.remove('{LONELY}')\"", f"cd web && git rm -q {LONELY}"):
            with self.subTest(line):
                self.starts(LONELY, STYLE)
                self.yes(LONELY)
                self.assertIsNotNone(self.do(line, lambda: self.fail("it ran"), at=CODEX))

    def test_what_git_does_not_keep_is_not_asked_again(self):
        self.starts(LONELY)
        self.write(LONELY, "/* not committed */\n")
        self.yes(LONELY)
        self.assertIsNone(self.do(f"rm {LONELY}", (self.root / LONELY).unlink, at=CODEX))
        self.assertEqual(self.let(), [f"file:root:{LONELY}"])
        self.write(LONELY, "/* another, not committed */\n")
        self.assertIsNotNone(self.do(f"rm {LONELY}", lambda: self.fail("it ran"), at=CODEX))

    def test_a_file_that_git_ignores(self):
        """No index has it: that it is not there says nothing, and it did not go because something else ran."""
        self.setUp()
        self.begins({".gitignore": "*.log\n"}, CODEX)
        self.write("web/old.log", "x\n")
        self.assertIn("atipspec approve", self.patch("*** Delete File: web/old.log", lambda: self.fail("it ran")))
        self.terminal(CODEX)  # Git does not keep it: that one is said in their terminal
        self.assertIsNone(self.edits("NOTES.md", "y\n", CODEX))
        self.assertEqual(self.let(), [])
        self.assertIsNone(self.do("rm web/old.log", (self.root / "web/old.log").unlink, at=CODEX))
        self.assertEqual(self.let(), ["file:root:web/old.log"])
        self.closes()

    def test_who_said_no_let_nothing_go(self):
        self.starts(MORE)
        said = self.patch(f"*** Delete File: {MORE}", lambda: self.fail("it ran"))
        self.assertIn(ASK["action"], said)
        self.ends(f"Hay que borrar esto:\n\n- `{MORE}`\n\n{ASK['action']}", CODEX)
        self.says("no, déjalo", CODEX)
        self.assertIsNone(self.do(f"rm {MORE}", (self.root / MORE).unlink, at=CODEX))
        self.assertEqual(self.let(), [])
        self.closes(False)

    def test_a_no_after_the_yes_is_heard(self):
        """Whoever changes their mind before it goes keeps the file, however they say it: in doubt it is asked again."""
        for no in ("no, déjalo", "espera, no lo borres todavía", "mejor no", "para", "wait"):
            for way in ("patch", "rm", "git rm"):
                with self.subTest(no, way=way):
                    self.starts(LONELY)
                    self.write(LONELY, "/* not committed */\n")
                    self.yes(LONELY)
                    self.says(no, CODEX)
                    said = self.patch(f"*** Delete File: {LONELY}") if way == "patch" else self.do(f"{way} {LONELY}", at=CODEX)
                    self.assertIsNotNone(said)

    def test_another_message_takes_nothing_back(self):
        self.starts(LONELY)
        self.write(LONELY, "/* not committed */\n")
        self.yes(LONELY)
        self.says("sigue, y haz un resumen para el equipo", CODEX)
        self.assertIsNone(self.do(f"rm {LONELY}", (self.root / LONELY).unlink, at=CODEX))
        self.says("no hace falta nada más", CODEX)  # it went already, with their yes
        self.closes()

    def test_it_came_back_with_something_else(self):
        for committed in (False, True):
            with self.subTest(committed=committed):
                self.starts(MORE)
                self.yes(MORE)
                self.assertIsNone(self.away(MORE))
                self.assertIsNone(self.edits(MORE, TWO, CODEX))
                self.assertEqual(self.let(), [])
                if committed:
                    self.git("add", "-A")
                    self.git("commit", "-qm", "two")
                self.assertIsNone(self.do("make tidy" if not committed else f"rm {MORE}", (self.root / MORE).unlink, at=CODEX))
                self.closes(False)

    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_it_came_back_as_it_was(self):
        """Their yes was for once. A person puts it back, and another deletion is another question; what Git puts aside and back in one line is none."""
        for how in ("a person", "two lines", "one line"):
            with self.subTest(how):
                self.starts(MORE)
                self.yes(MORE)
                self.assertIsNone(self.away(MORE))
                if how == "a person":
                    self.git("checkout", "--", MORE)
                    self.says("la he vuelto a poner, mejora las notas", CODEX)
                    self.assertIsNone(self.edits("NOTES.md", "y\n", CODEX))
                    self.assertIsNone(self.do(f"rm {MORE}", (self.root / MORE).unlink, at=CODEX))
                for line in {"two lines": ("git stash", "git stash pop"), "one line": ("git stash && ls && git stash pop",)}.get(how, ()):
                    self.assertIsNone(self.line(line, CODEX))
                self.assertFalse((self.root / MORE).exists())
                self.closes(how == "one line")

    def test_a_yes_that_was_used_is_not_there_for_a_deletion_that_was_refused(self):
        self.starts(MORE)
        self.yes(MORE)
        self.assertIsNone(self.away(MORE))
        self.write(MORE, ONE)
        call = {"tool_name": "apply_patch", "tool_input": {"command": f"*** Begin Patch\n*** Delete File: {MORE}\n*** End Patch"}, "tool_use_id": self.call_id()}
        self.assertTrue(self.hook("PreToolUse", *CODEX, **call).get("hookSpecificOutput", {}).get("permissionDecision"))
        (self.root / MORE).unlink()  # the client ran it all the same
        self.hook("PostToolUse", *CODEX, **call, tool_response={})
        self.assertEqual(self.let(), [])
        self.closes(False)

    def test_a_page_that_comes_back_is_the_agreed_one(self):
        self.setUp()
        self.begins({"a.txt": "a\n"}, CODEX)
        self.assertIsNotNone(self.patch(f"*** Delete File: {PAGE}", lambda: self.fail("it ran")))
        self.terminal(CODEX)
        self.assertIsNone(self.away(PAGE))
        self.git("checkout", "--", PAGE)
        self.says("La he vuelto a poner", CODEX)
        for _ in range(2):  # the first time it is told that the page changed
            said = self.edits("NOTES.md", "y\n", CODEX)
        self.assertIsNone(said)
        self.assertNotIn("has to agree", self.closes())

    def test_it_changed_while_the_patch_waited(self):
        self.starts(MORE)
        self.yes(MORE)

        def act():
            self.assertIsNone(self.edits(MORE, TWO, CODEX))
            (self.root / MORE).unlink()
        self.assertIsNone(self.patch(f"*** Delete File: {MORE}", act))
        self.assertEqual(self.let(), [])
        self.closes(False)

    def test_what_is_no_test_needs_none(self):
        for gone, stays in (("tests/README.md", "tests/NOTES.md"), ("tests/data/a.json", "tests/data/b.json"), ("tests/helpers.py", "tests/README.md")):
            with self.subTest(gone):
                self.setUp()
                self.begins({gone: "{}\n", stays: "{}\n"}, CODEX, notes=False)
                self.yes(gone)
                self.assertIsNone(self.away(gone))
                self.assertIsNone(self.edits(stays, "[]\n", CODEX))
                code, text = self.runs("finish", at=CODEX)
                self.assertEqual(code, 0, text)

    def test_another_client_goes_on_and_deletes_it(self):
        """The yes was to the first one: nothing says that this deletion is that one."""
        self.starts(MORE)
        self.yes(MORE)
        self.assertIsNone(self.edits("NOTES.md", "y\n", CODEX))
        key = self.key(CODEX[0])
        self.hook("SessionEnd", *CODEX, reason="other")
        self.hook("SessionStart", *CLAUDE, source="startup")
        self.says("Sigue con lo que quedó a medias", CLAUDE)
        self.assertEqual(self.runs("resume", key, at=CLAUDE)[0], 0)
        self.assertIsNone(self.do(f"rm {MORE}", (self.root / MORE).unlink, at=CLAUDE))
        self.run_tests(*CLAUDE)
        self.assertEqual(self.finished(CLAUDE)[0], 1)

    def test_a_patch_that_nobody_saw_begin_is_asked(self):
        """The client says that it ended, and AtipSpec did not let it through: nothing says that what went is what they read."""
        self.starts(MORE)
        self.yes(MORE)
        self.write(MORE, f"{ONE}\n\n{SECOND}")
        (self.root / MORE).unlink()
        call = {"tool_name": "apply_patch", "tool_input": {"command": f"*** Begin Patch\n*** Delete File: {MORE}\n*** End Patch"}, "tool_use_id": self.call_id()}
        self.hook("PostToolUse", *CODEX, **call, tool_response={})
        self.assertEqual(self.let(), [])
        self.closes(False)

    def test_a_no_after_the_yes(self):
        """The patch was let through before, for what the file held then. It is refused now, whatever is said of it later."""
        self.starts(LONELY)
        self.yes(LONELY)
        self.assertIsNone(self.away(LONELY, only=()))
        self.write(LONELY, "/* another */\n")
        self.assertIsNotNone(self.away(LONELY, only=()))
        (self.root / LONELY).unlink()
        call = {"tool_name": "apply_patch", "tool_input": {"command": f"*** Begin Patch\n*** Delete File: {LONELY}\n*** End Patch"}, "tool_use_id": self.call_id()}
        self.hook("PostToolUse", *CODEX, **call, tool_response={})
        self.assertEqual(self.let(), [])

    def test_a_specification_that_goes(self):
        self.begins({"a.txt": "a\n"}, CODEX)
        self.assertIn("atipspec approve", self.patch(f"*** Delete File: {PAGE}", lambda: self.fail("it ran")))
        self.terminal(CODEX)  # that one is said in their terminal
        self.assertIsNone(self.away(PAGE))
        self.assertEqual(self.let(), [f"file:root:{PAGE}"])
        self.run_tests(*CODEX)
        text = self.finished(CODEX)[1]
        self.assertNotIn(AGAIN, text)
        self.assertNotIn("has to agree", text)


# As agents write them. None of them runs what it reads: seen with the real node.
READS = ("node --check web/app.mjs", "node -c web/app.mjs", "node --check web/app.mjs web/queue.mjs", 'for f in web/*.mjs; do node --check "$f"; done', "node --check ./web/app.mjs && echo ok",
         "find web -name '*.mjs' -exec node --check {} \\;", "cd web && node --check app.mjs", "node --check web/app.mjs 2>&1 | head -5", "FORCE_COLOR=0 node --check 'web/a page.mjs'",
         'for f in web/app.mjs web/queue.mjs; do node --check "$f" || exit 1; done', "for f in web/*.mjs tests/*.mjs; do node --check $f; done", "/opt/homebrew/bin/node --check web/app.mjs",
         "timeout 10 node --check web/app.mjs", "node --check *.mjs", "for f in *.mjs; do node --check \"$f\"; done",
         "NODE_ENV=test node --check web/app.mjs", "if node --check web/app.mjs; then echo ok; fi", "bash -lc 'node --check web/app.mjs'")
# These may run something, write it, or nobody knows what they read.
RUNS = ("node web/app.mjs", "node web/app.mjs --check", "node -- web/app.mjs --check", "node --check", "node --check -", "node -r ./x.js --check web/app.mjs", "node --check -r ./x.js web/app.mjs",
        "node --check --import ./x.mjs web/app.mjs", "node --check --import=./x.mjs web/app.mjs", "node --check --run build", "node --check --cpu-prof web/app.mjs", "node --check $X web/app.mjs",
        "node --check $(cat list)", "node --check `cat list`", "node --check {--import=./x.mjs,web/app.mjs}", "NODE_OPTIONS='--import ./x.mjs' node --check web/app.mjs",
        "export NODE_OPTIONS='--import ./x.mjs'; node --check web/app.mjs", "env NODE_OPTIONS=--import=./x.mjs node --check web/app.mjs", "X='--import ./x.mjs web/app.mjs'; node --check $X",
        "ls web | xargs node --check", "npx node --check web/app.mjs", "./node --check web/app.mjs", "node --check web/app.mjs > web/queue.mjs", "node --check web/app.mjs && node web/app.mjs",
        "node --check web/app.mjs; python3 make.py", "node --check inspect web/app.mjs", "NODE_V8_COVERAGE=web node --check web/app.mjs", "N=OPTIONS; export NODE_$N=--import=./x.mjs; node --check web/app.mjs",
        "export NODE_OPT''IONS=--import=./x.mjs; node --check web/app.mjs", "NODE_OPTIONS=--import=./x.mjs sh -c 'node --check web/app.mjs'", "/usr/bin/time -o web/q.mjs node --check web/app.mjs",
        "export NODE_OPTIONS=--import=./x.mjs; find web -name '*.mjs' -exec node --check {} \\;", "./env node --check web/app.mjs", "/usr/local/bin/npx node --check web/app.mjs", "cat list | parallel node --check {}",
        "for f in --import=./x.mjs web/app.mjs; do node --check $f; done", "node --check {--import=./x.mjs,web/app.mjs}{,}{,}{,}{,}{,}",
        f"for f in {'web/app.mjs ' * 16}--import=./x.mjs; do node --check $f web/app.mjs; done", "NODE_OPTIONS=--import=./x.mjs bash -c \"node --check web/app.mjs\"")


class OnlyTheSyntax(Before):
    def test_reading_the_syntax_is_reading(self):
        for line in READS:
            with self.subTest(line):
                found = effects.classify_tool("claude", "Bash", {"command": line})
                self.assertEqual((found.action, found.effect, found.writes), ("inspect", "read", False))

    def test_what_may_run_or_write_is_as_before(self):
        for line in RUNS:
            with self.subTest(line):
                found = effects.classify_tool("claude", "Bash", {"command": line})
                self.assertNotEqual(found.action, "inspect")
                self.assertTrue(found.writes)

    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_a_line_that_only_names_it_is_as_before(self):
        """A review found them asked: what is written in a file or in a message sets no variable and runs no node."""
        for line in ("cat > web/n.mjs <<'EOF'\nconst dev = process.env.NODE_OPTIONS || process.env.NODE_ENV\nEOF\nnode --check web/n.mjs",
                     "cat > package.json <<'EOF'\n{\"scripts\": {\"check\": \"node --check web/app.mjs\", \"start\": \"NODE_OPTIONS=--inspect node web/app.mjs\"}}\nEOF",
                     "git commit -m 'Use node --check, without NODE_OPTIONS=x'", "git add -A && git commit -m \"$(cat <<'EOF'\nnode --check and NODE_OPTIONS=x\nEOF\n)\"",
                     "cat > docs/check.md <<'EOF'\nRun `node --check web/app.mjs` with NODE_OPTIONS=x\nEOF", "atipspec note 'node --check runs with NODE_OPTIONS=x'",
                     "NODE_ENV=test grep -rn 'node --check' docs"):
            for at in CLIENTS:
                with self.subTest(line, at=at[1]):
                    self.setUp()
                    self.says("Genera el cliente", at)
                    self.assertIsNone(self.do(line, at=at))

    def test_a_secret_and_another_command_beside_it_are_judged_as_before(self):
        self.assertIn("credentials", effects.classify_tool("claude", "Bash", {"command": "node --check .env"}).factors)
        self.assertEqual(effects.classify_tool("claude", "Bash", {"command": "node --check web/app.mjs && rm -rf web"}).action, "delete")

    @unittest.skipIf(os.name == "nt", "its lines are of a shell")
    def test_nobody_is_asked_in_a_work_with_sensitive_code(self):
        line = (f"node --check scripts/make.mjs && node --test --test-reporter=junit --test-reporter-destination={REPORT} tests/app.test.mjs; "
                f"grep -E '<!-- (pass|fail)' {REPORT}")
        for at in CLIENTS:
            with self.subTest(at[1]):
                self.setUp()
                self.says("Genera el cliente", at)
                for one in READS:
                    self.assertIsNone(self.do(one, at=at), one)
                for each in (line, "NODE_ENV=test npm test; grep -rn 'node --check' docs", *(f"{one} && node --test tests/" for one in READS)):
                    self.assertIsNotNone(self.do(each, lambda: self.fail("tests ran"), at=at), each)
                self.assertEqual(self.authorized(), [])
        for more in RUNS:
            if re.search(r"-- web| -r |list|ls web|\$X|>", more):
                continue  # those are answered in another way, as before
            with self.subTest(more):
                self.setUp()
                self.says("Genera el cliente")
                self.assertIsNotNone(self.do(f"{more} && node --test tests/", lambda: self.fail("it ran")))


@unittest.skipUnless(shutil.which("node"), "there is no node here")
class TheRealNode(unittest.TestCase):
    """What the rule above believes of node, asked to the one that is installed."""

    def test_it_runs_nothing_of_what_it_checks(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "a.js").write_text("require('fs').writeFileSync('ran', 'x')\n", encoding="utf-8")
            (root / "b.mjs").write_text("import fs from 'node:fs'; fs.writeFileSync('ran', 'x')\n", encoding="utf-8")
            for argv in (["--check", "a.js"], ["-c", "b.mjs"], ["--check", "a.js", "b.mjs"], ["--check", "a.js", "--import", "./b.mjs"]):
                with self.subTest(argv):
                    subprocess.run(["node", *argv], cwd=root, capture_output=True, check=True, timeout=60)
                    self.assertFalse((root / "ran").exists())


if __name__ == "__main__":
    unittest.main()
