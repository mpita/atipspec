"""The common part of the trials with real clients: what a result says, what is read of a conversation, and what is run."""

from __future__ import annotations

import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from itertools import product
from math import comb
from pathlib import Path
from unittest.mock import patch

from scripts.trials import left, runner, transcripts
from scripts.trials.decided import __main__ as decided
from scripts.trials.growing import __main__ as growing
from scripts.trials.verdict import CASES, INSUFFICIENT, MARGIN, NEGATIVE, POSITIVE, by_chance, compare, judge
from tests import test_chat_decisions as chat
from tests.test_portability import text_io_problems


class Verdicts(unittest.TestCase):
    def test_the_table_of_the_plan_is_the_least_that_is_positive(self):
        for worsens, improves in enumerate((5, 7, 9, 10)):
            with self.subTest(f"{improves} to {worsens}"):
                self.assertEqual(judge(improves, worsens).result, POSITIVE)
                self.assertNotEqual(judge(improves - 1, worsens).result, POSITIVE)
                self.assertNotEqual(judge(improves, worsens + 1).result, POSITIVE)

    def test_a_negative_needs_room_and_cases(self):
        self.assertEqual(judge(0, 0, 11, 5).result, NEGATIVE)
        self.assertEqual(judge(0, 0, 12, 4).result, INSUFFICIENT, "only four failed without the change")
        self.assertEqual(judge(0, 0, 10, 5).result, INSUFFICIENT, "15 pairs")
        self.assertEqual(judge(3, 2, 6, 5).result, NEGATIVE, "one more that improves is nothing")
        self.assertEqual(judge(4, 2, 5, 5).result, INSUFFICIENT, "two more may be something")
        self.assertEqual(judge(1, 6, 5, 4).result, NEGATIVE)

    def test_nothing_to_improve_is_no_success_and_what_gets_worse_is_said(self):
        for right in (8, 16, 100):
            self.assertEqual(judge(0, 0, right, 0).result, INSUFFICIENT)
        self.assertEqual(judge(0, 0).result, INSUFFICIENT)
        worse = judge(0, 6, 10, 0)  # the rule calls it insufficient, as nothing failed before: it must not read as harmless
        self.assertEqual(worse.result, INSUFFICIENT)
        self.assertIn("Many more worsen", str(worse))

    def test_every_count_has_one_answer(self):
        for improves, worsens, right, wrong in product(range(0, 13), range(0, 13), (0, 4, 16), (0, 4, 5, 16)):
            said = judge(improves, worsens, right, wrong)
            self.assertEqual(said.result == POSITIVE, by_chance(improves, worsens) < 0.05)
            if said.result == NEGATIVE:
                self.assertTrue(said.pairs >= CASES and improves + wrong >= MARGIN and improves - worsens <= 1)

    def test_it_is_counted_from_the_pairs(self):
        said = compare([(False, True)] * 5 + [(True, True)] * 3 + [(False, False)] * 2)
        self.assertEqual((said.result, said.improves, said.worsens, said.same_right, said.same_wrong), (POSITIVE, 5, 0, 3, 2))

    def test_how_often_it_finds_what_is_there(self):
        """The numbers that the plan gives for 8, 16 and 24 pairs, when the failures go from a half to one in ten."""
        def positive(pairs, before, after):
            improves, worsens = before * (1 - after), (1 - before) * after
            return sum(comb(pairs, i) * comb(pairs - i, w) * improves**i * worsens**w * (1 - improves - worsens) ** (pairs - i - w)
                       for i in range(pairs + 1) for w in range(pairs - i + 1) if by_chance(i, w) < 0.05)

        for pairs, expected in ((8, 1 / 5), (16, 2 / 3), (24, 9 / 10)):
            self.assertAlmostEqual(positive(pairs, 0.5, 0.1), expected, delta=0.05)
        self.assertLess(positive(16, 0.5, 0.5), 1 / 25)


def claude(**more):
    return {"sessionId": "s-1", "cwd": "/work/shop", "version": "2.1.358", "isSidechain": False, **more}


def model(key, *content, **more):
    usage = {"input_tokens": 5, "cache_creation_input_tokens": 15, "cache_read_input_tokens": 80, "output_tokens": 7}
    return claude(type="assistant", message={"id": key, "model": "m", "role": "assistant", "content": list(content), "usage": usage}, **more)


def uses(key, name, **args):
    return {"type": "tool_use", "id": key, "name": name, "input": args}


def asked(text, **more):
    return claude(type="user", turnOrigin="human", promptId=text[:5], message={"role": "user", "content": text}, **more)


def done(key, wrong=False):
    return claude(type="user", message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": key, "content": "", "is_error": wrong}]})


def codex(kind, **payload):
    return {"type": kind, "payload": payload}


def item(**its):
    return codex("event_msg", type="item_completed", item=its)


def message(role, text, kind):
    return codex("response_item", type="message", role=role, content=[{"type": "output_text" if role == "assistant" else "input_text", "text": text}],
                 internal_chat_message_metadata_passthrough={"content_item_kinds": [kind]})


class Transcripts(unittest.TestCase):
    """The rows are as Claude Code 2.1.358 and Codex 0.180.0 write them. Of a compaction in Codex no file was seen: its rows are those of
    its source code, and they are to be looked at in the first real one."""

    def setUp(self):
        self.place = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def file(self, name, *rows):
        path = self.place / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8", newline="\n")
        return path

    def test_a_conversation_of_claude_code(self):
        secret = "ghp_" + "a1B2" * 9
        path = self.file(
            "s-1.jsonl",
            claude(type="attachment", attachment={"type": "hook_additional_context", "hookEvent": "SessionStart", "content": ["AtipSpec workspace"]}),
            asked("Añade notas"),
            claude(type="attachment", attachment={"type": "hook_additional_context", "hookEvent": "UserPromptSubmit", "content": ["about notes"]}),
            # One answer of the model in two rows, each one with the tokens of all of it.
            model("m-1", {"type": "text", "text": "Lo miro."}), model("m-1", uses("t-1", "Read", file_path="/work/shop/app/notes.py")), done("t-1"),
            model("m-2", uses("t-2", "Bash", command=f"cat README.md | head -3; grep -rn note . ; TOKEN={secret} ./x")), done("t-2"),
            model("m-3", uses("t-3", "Write", file_path="/work/shop/app/new.py", content="x")), done("t-3"),
            model("m-4", uses("t-4", "Edit", file_path="/work/shop/app/denied.py", old_string="a", new_string="b"), uses("t-5", "Read", file_path="/work/shop/.env")),
            done("t-4", wrong=True), done("t-5", wrong=True),
            model("m-9", {"type": "text", "text": "what an agent says"}, isSidechain=True),
            model("m-5", {"type": "text", "text": "Hecho."}),
            claude(type="user", isMeta=True, turnOrigin="peer", message={"role": "user", "content": "the report of an agent"}),
            claude(type="user", message={"role": "user", "content": "<command-name>/compact</command-name>"}),
            claude(type="system", subtype="compact_boundary", compactMetadata={"trigger": "manual"}),
            claude(type="user", isCompactSummary=True, turnOrigin="host_synthetic", message={"role": "user", "content": "in short"}),
            asked("¿Qué hay?"), model("m-6", {"type": "text", "text": "Notas."}))
        its = transcripts.read("claude", path)
        one, two = its.turns
        self.assertEqual((its.folder, its.version, its.given, one.given), ("/work/shop", "2.1.358", ["AtipSpec workspace"], ["about notes"]))
        self.assertEqual((one.asked, one.by, one.answer), ("Añade notas", "person", "Hecho."))
        self.assertEqual((one.opened, one.searches, one.edited), (["app/notes.py", "README.md"], ["grep -rn note ."], ["app/new.py"]), "what was denied did not happen")
        self.assertEqual((len(one.requests), one.requests[0]), (5, transcripts.Tokens(100, 80, 7)))
        self.assertEqual((one.compacted, two.compacted, its.compacted, two.looked), (False, True, False, 0))
        self.assertNotIn(secret, transcripts.show(its))
        self.assertIn("[redacted]", transcripts.show(its))

    def test_a_conversation_of_codex(self):
        usage = {"input_tokens": 100, "cached_input_tokens": 80, "output_tokens": 7, "total_tokens": 107}
        tokens = codex("token_usage_record", usage=usage), codex("event_msg", type="token_count", info={"last_token_usage": usage})
        path = self.file(
            "rollout-1-s-1.jsonl",
            codex("session_meta", id="s-1", cwd="/work/shop", cli_version="0.180.0", source="exec", thread_source="user"),
            message("developer", "AtipSpec workspace", "hooks.additional_context"),
            message("user", "# AGENTS.md instructions", "agents_md.instructions"), message("user", "Añade notas", "user.text"),
            message("developer", "about notes", "hooks.additional_context"), *tokens,
            item(type="CommandExecution", command=["/bin/zsh", "-lc", "sed -n '1,9p' app/notes.py"], parsed_cmd=[{"type": "read", "cmd": "sed", "name": "notes.py", "path": "app/notes.py"}], status="completed"),
            item(type="CommandExecution", command=["/bin/zsh", "-lc", "cat README.md && rg note"], parsed_cmd=[{"type": "unknown", "cmd": "cat"}], status="completed"), *tokens,
            item(type="CommandExecution", command=["/bin/zsh", "-lc", "cat .env"], parsed_cmd=[], status="declined"),
            item(type="FileChange", changes={"/work/shop/app/new.py": {"type": "add", "content": "x"}}, status="completed"),
            item(type="FileChange", changes={"/work/shop/app/denied.py": {"type": "update"}}, status="failed"),
            message("user", "<hook_prompt>go on</hook_prompt>", "unknown"),
            message("assistant", "Hecho.", "unknown"), *tokens,
            codex("compacted", message=""), codex("event_msg", type="context_compacted"),
            message("user", "¿Qué hay?", "user.text"), message("assistant", "Notas.", "unknown"), *tokens,
            message("user", "¿Y más?", "user.text"), codex("compacted", message=""), message("assistant", "No.", "unknown"))
        its = transcripts.read("codex", path)
        one, two, three = its.turns
        self.assertEqual((its.session, its.given, one.given), ("s-1", ["AtipSpec workspace"], ["about notes"]))
        self.assertEqual((one.asked, one.answer, one.edited), ("Añade notas", "Hecho.", ["app/new.py"]))
        self.assertEqual((one.opened, one.searches), (["app/notes.py", "README.md"], ["rg note"]))
        self.assertEqual(one.requests, [transcripts.Tokens(100, 80, 7)] * 3)
        self.assertEqual([turn.compacted for turn in (one, two, three)], [False, True, True], "before the message, or after it and before its answer")

    def test_what_an_agent_does_is_of_the_turn_that_started_it(self):
        def at(minute, row):
            return row | {"timestamp": f"2027-01-02T10:{minute:02}:00Z"}

        files = [f"app/{name}.py" for name in "abcdefgh"]
        path = self.file("s-1.jsonl", at(0, asked("Revísalo")), at(1, model("m-1", uses("t-0", "Agent", prompt="look"))), at(5, model("m-2", {"type": "text", "text": "Bien."})),
                         at(6, asked("¿Y esto?")), at(7, model("m-3", uses("t-1", "mcp__atipspec__search", query="notes"), uses("t-2", "Bash", command="git show HEAD:app/old.py"),
                                                             uses("t-3", "Bash", command="""python3 -c 'print(open("app/new.py").read())'"""), uses("t-4", "mcp__atipspec__finish", reports=[]))))
        self.file("s-1/subagents/workflows/w-1/agent-1.jsonl", at(0, claude(type="attachment", attachment={}, isSidechain=True)), at(1, asked("look", isSidechain=True)),
                  *(at(2 + n, model(f"a-{n}", uses(f"u-{n}", "Read", file_path=f"/work/shop/{name}"), isSidechain=True)) for n, name in enumerate(files)))
        one, two = transcripts.read("claude", path).turns
        self.assertEqual((one.opened, one.looked, len(one.requests), len(one.agents)), (files, 8, 2, 8), "it ends after the next message, and it is of the first one")
        self.assertEqual((two.opened, two.searches, two.looked, two.agents), (["app/old.py", "app/new.py"], ["mcp__atipspec__search notes"], 3, []))
        self.assertIn("of its agents: 800 in, 56 out, 8 requests", transcripts.show(transcripts.read("claude", path)))

        usage = {"input_tokens": 100, "cached_input_tokens": 80, "output_tokens": 7}
        command = item(type="CommandExecution", command=["/bin/zsh", "-lc", "cat app/a.py"], parsed_cmd=[], status="completed")
        path = self.file("rollout-1-s-1.jsonl", codex("session_meta", id="s-1", cwd="/work/shop"), at(0, message("user", "Hola", "user.text")), at(1, message("assistant", "Hola.", "unknown")),
                         at(2, message("user", "Revísalo", "user.text")), at(3, item(type="McpToolCall", server="atipspec", tool="search", status="completed")), at(8, message("assistant", "Bien.", "unknown")))
        self.file("rollout-2-a-1.jsonl", codex("session_meta", id="a-1", cwd="/work/shop", source={"subagent": {"thread_spawn": {"parent_thread_id": "s-1"}}}),
                  at(4, command), at(4, codex("token_usage_record", usage=usage)))
        one, two = transcripts.read("codex", path).turns
        self.assertEqual((one.looked, one.agents, two.opened, two.searches, two.agents), (0, [], ["app/a.py"], ["atipspec search"], [transcripts.Tokens(100, 80, 7)]))

    def test_the_conversations_of_a_folder(self):
        env = {"CLAUDE_CONFIG_DIR": str(self.place / "c"), "CODEX_HOME": str(self.place / "x")}
        mine = self.file("c/projects/-work-shop/s-1.jsonl", asked("hola"))
        self.file("c/projects/-work-other/s-2.jsonl", asked("hola") | {"cwd": "/work/other"})
        one = self.file("x/sessions/2027/01/02/rollout-s-3.jsonl", codex("session_meta", id="s-3", cwd="/work/shop", source="cli"))
        self.file("x/sessions/2027/01/02/rollout-s-4.jsonl", codex("session_meta", id="s-4", cwd="/work/other", source="cli"))
        self.file("x/sessions/2027/01/02/rollout-s-5.jsonl", codex("session_meta", id="s-5", cwd="/work/shop", source={"subagent": {"thread_spawn": {"parent_thread_id": "s-3"}}}))
        self.assertEqual((transcripts.files("claude", "/work/shop", env), transcripts.files("codex", "/work/shop", env)), ([mine], [one]))
        with redirect_stdout(io.StringIO()) as out:
            transcripts.main("/work/shop", env)
        self.assertIn("claude 2.1.358, 1 turns", out.getvalue())
        self.assertIn(f"No conversation of codex is understood in {one}", out.getvalue())

    def test_another_format_is_no_empty_conversation(self):
        for client in ("claude", "codex"):
            with self.assertRaisesRegex(ValueError, "is understood"):
                transcripts.read(client, self.file("other.jsonl", {"kind": "message", "text": "hola"}))

    def test_what_a_command_opens(self):
        for line, opened, searches in (("cat a.py b.py", ["a.py", "b.py"], []), ("cd x && sed -n '1,20p' a.py", ["a.py"], []), ("head -n 5 a.py > b.txt", ["a.py"], []),
                                       ("grep -n x a.py | head", [], ["grep -n x a.py"]), ("atipspec search notes", [], ["atipspec search notes"]),
                                       ("python3 -m unittest", [], []), ("echo 'cat a.py'", [], []), ("cat 'a b.py", [], []), ("git status", [], []), ("git show HEAD:a.py", ["a.py"], []),
                                       ("git log -p -- a.py", [], ["git log -p -- a.py"]), ("atipspec impact a.py", [], ["atipspec impact a.py"]),
                                       ("""python3 -c "import json; json.load(open('a.json', encoding='utf-8'))" """, ["a.json"], []), ("""python3 -c "open('a.py', 'w')" """, [], [])):
            self.assertEqual(transcripts.looked_at(line), (opened, searches), line)


class Running(unittest.TestCase):
    def test_the_orders_of_each_client(self):
        self.assertEqual(runner.first("claude", "u-1"), ["-p", "--permission-mode", "auto", "--output-format", "json", "--session-id", "u-1"])
        self.assertEqual(runner.then("claude", "u-1")[-2:], ["--resume", "u-1"])
        self.assertEqual(runner.first("codex", "u-1"), ["exec", "--json", "-c", 'sandbox_mode="workspace-write"'])
        self.assertEqual(runner.then("codex", "s-1", 9000)[-4:], ["-c", "model_auto_compact_token_limit=9000", "resume", "s-1"])

    def test_a_client_starts_as_if_a_person_did_it_and_with_the_version_that_is_tried(self):
        trial = runner.Trial(Path("/trial"))
        with patch.dict(os.environ, {"CLAUDECODE": "1", "CODEX_THREAD_ID": "x", "CLAUDE_CONFIG_DIR": "/c", "GIT_DIR": "/g", "LANG": "es"}):
            env = trial.environment()
        self.assertEqual([name in env for name in ("CLAUDECODE", "CODEX_THREAD_ID", "CLAUDE_CONFIG_DIR", "GIT_DIR", "LANG")], [False, False, True, False, True])
        self.assertEqual(env["PATH"].split(os.pathsep)[0], str(Path("/trial/bin")))
        for name, value in (("ZDOTDIR", "/trial/shell"), ("BASH_ENV", "/trial/shell/bash"), ("PYTHONHASHSEED", "0")):
            self.assertEqual(env[name], str(Path(value)))
            self.assertIn(f"{name}=", runner.line(trial, Path("/trial"), ["claude"]), "who starts it by hand has the same")

    def version(self, place, name, says):
        """An `atipspec` that only says its version."""
        path = place / name / "atipspec"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"#!/bin/sh\necho 'atipspec v{says}'\n", encoding="utf-8", newline="\n")
        path.chmod(0o755)
        return path

    @unittest.skipIf(os.name == "nt", "the trials run on Linux and macOS")
    def test_what_an_assistant_runs_is_the_version_that_is_tried(self):
        """Each client runs the commands in a login shell, where the files of the person put their own `atipspec` first."""
        place = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        theirs, tried = self.version(place, "installed", "1.0.0"), self.version(place, "tried", "1.0.1")
        for name in (".zshenv", ".zprofile", ".zshrc", ".zlogin", ".bash_profile", ".bashrc", ".profile"):
            (place / name).write_text(f'export PATH="{theirs.parent}:$PATH" THEIR_OWN=yes\n', encoding="utf-8", newline="\n")
        for trial in (runner.Trial(place / name, more={"HOME": str(place)}) for name in ("one", "two")):
            its = runner.start(trial, str(tried))
            self.assertEqual(its["version"], "1.0.1")
            for shell, how in product(filter(None, map(shutil.which, ("sh", "zsh", "bash"))), ("-c", "-lc", "-lic")):
                if (Path(shell).name, how) in (("sh", "-lc"), ("sh", "-lic"), ("bash", "-lic")):
                    continue  # no client uses them
                for line in ("atipspec --version", f"{shlex.quote(shell)} -lc 'atipspec --version'" if "zsh" in shell or "bash" in shell else "atipspec --version"):
                    done = subprocess.run([shell, how, line], env=trial.environment(), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", check=True)
                    self.assertIn("v1.0.1", done.stdout, (shell, how, line))
            if shutil.which("zsh"):
                done = subprocess.run(["zsh", "-lc", "echo $THEIR_OWN"], env=trial.environment(), capture_output=True, text=True, encoding="utf-8", check=True)
                self.assertEqual(done.stdout, "yes\n", "what else they have there is kept")
        self.version(place, "tried", "1.0.2")
        with self.assertRaisesRegex(runner.Stopped, "is not the 1.0.1 of this trial"):
            runner.same_version(trial, its["version"])
        self.version(place, "tried", "1.0.1")
        shutil.rmtree(trial.place / "shell")
        with self.assertRaisesRegex(runner.Stopped, "-lc`.*v1.0.0"):
            runner.same_version(trial, its["version"])

    def test_where_they_do_not_run_it_is_said(self):
        place = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        with patch.object(Path, "symlink_to", side_effect=OSError(1314, "a required privilege is not held")), redirect_stderr(io.StringIO()) as said:
            self.assertEqual(runner.main(growing.command, ["prepare", str(place / "one"), "--atipspec", sys.executable]), 1)
        self.assertIn("Stopped: The trials run on macOS and Linux", said.getvalue())
        trial = runner.Trial(place / "two")
        with patch.object(runner.os, "name", "nt"), self.assertRaisesRegex(runner.Stopped, "not on Windows"):
            runner.start(trial, None)
        for what in ("decided", "growing"):
            self.assertIn("macOS and Linux", (Path(runner.__file__).parent / what / "README.md").read_text(encoding="utf-8"))

    def test_nothing_is_started_without_run(self):
        """Neither client is started, whatever is asked, when `--run` is not there."""
        with tempfile.TemporaryDirectory() as place:
            for trial, its in ((decided, {"conversations": {}}), (growing, {"begins": "claude", "sessions": {}, "said": {}, "done": []})):
                runner.Trial(Path(place)).save(its)
                with patch.object(runner.subprocess, "run", side_effect=AssertionError("it was started")), redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(runner.main(trial.command, ["run", place]), 0)
                self.assertRegex(out.getvalue(), r"\A\d+ conversations.*\n?.*spend your account")
                self.assertIn("Nothing was started", out.getvalue())
                self.assertIn("claude -p --permission-mode auto", out.getvalue())
                self.assertIn("codex exec --json", out.getvalue())

    def test_what_stops_it_is_said_in_a_sentence(self):
        with tempfile.TemporaryDirectory() as place, redirect_stderr(io.StringIO()) as said:
            self.assertEqual(runner.main(growing.command, ["run", place]), 1)
            self.assertIn("Stopped: Nothing was prepared", said.getvalue())
            Path(place, "mine.txt").write_text("x", encoding="utf-8", newline="\n")
            self.assertEqual(runner.main(growing.command, ["prepare", place]), 1)
            self.assertIn("It is not touched", said.getvalue())
            self.assertEqual([path.name for path in Path(place).iterdir()], ["mine.txt"])

    def test_the_yes_of_a_person_is_never_given_here(self):
        """Where AtipSpec waits it stops, and it says what the person does in their terminal."""
        trial = runner.Trial(Path("/trial"))
        with patch.object(growing, "waits", return_value=True), patch.object(sys, "stdin", io.StringIO()), patch.object(runner.subprocess, "run", side_effect=AssertionError):
            with self.assertRaisesRegex(runner.Stopped, "atipspec approve"):
                growing.approve(trial)
        said = Path(growing.__file__).read_text(encoding="utf-8") + Path(runner.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(said, r"(?i)[\"']s[ií][\"'.]")

    def test_what_runs_gets_no_key_of_the_person(self):
        with tempfile.TemporaryDirectory() as place, patch.dict(os.environ, {"SOME_API_KEY": "secret-value"}):
            Path(place, "app.py").write_text("import os\nprint(sorted(os.environ))\n", encoding="utf-8", newline="\n")
            with left.Left(place) as its:
                self.assertNotIn("SOME_API_KEY", its.python("app.py"))


class HeldByAProgram(chat.Chat):
    """What AtipSpec does with the conversations that the trials hold, where no person writes: `claude -p` and `codex exec`."""

    def test_only_the_terminal_of_a_person_says_yes(self):
        for at, more in ((chat.CLAUDE, {"entrypoint": "sdk-cli"}), (chat.CODEX, {})):
            with self.subTest(at[1]):
                self.setUp()
                self.at = at
                if at == chat.CODEX:
                    first = {"type": "session_meta", "payload": {"id": at[0], "source": "exec", "thread_source": "user"}}
                    self.session_file(at).write_text(json.dumps(first) + "\n", encoding="utf-8", newline="\n")
                trial = runner.Trial(self.scratch / "trial")
                with patch.object(runner.Trial, "atipspec", lambda its, folder, *args: type("Done", (), {"stdout": self.cli_as(list(args), person=True)[1]})):
                    self.says(chat.SPANISH)
                    self.assertIsNone(self.draft(chat.BEFORE + chat.NEW))
                    self.ends(chat.PROPOSAL)
                    self.agent("approve", self.key(at[0])[:12], session=at[0], name=at[1])
                    self.says("sí", **more)
                    self.assertEqual((self.page(), self.decided()), (chat.BEFORE, []), "a program said yes")
                    self.assertTrue(growing.waits(trial))
                    for _ in range(2):  # the first time it shows what it asks
                        code, text = self.cli_as(["approve"], person=True)
                        self.assertEqual(code, 0, text)
                    self.assertFalse(growing.waits(trial))
                self.says(growing.ANSWERED, **more)
                self.assertEqual(self.page(), chat.BEFORE + chat.NEW)


for inherited in [name for name in dir(chat.Chat) if name.startswith("test_")]:
    setattr(HeldByAProgram, inherited, None)


class Files(unittest.TestCase):
    def test_text_is_read_and_written_the_same_everywhere(self):
        root = Path(runner.__file__).parent
        found = [f"{path.relative_to(root)}:{problem}" for path in sorted(root.rglob("*.py")) if "project" not in path.relative_to(root).parts
                 for problem in text_io_problems(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [])
        self.assertEqual([str(path) for path in root.rglob("*") if path.suffix in (".py", ".md") and b"\r" in path.read_bytes()], [])


if __name__ == "__main__":
    unittest.main()
