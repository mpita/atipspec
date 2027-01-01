"""`atipspec init` alone: one install for daily work. The clients are fake scripts that only report a version."""

from __future__ import annotations

import contextlib
import errno
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec.accept import AGENT_MARKERS
from atipspec.cli import main
from atipspec.harness import integrations, pieces
from atipspec.harness.effects import classify_shell
from atipspec.project import resource_root
from tests.helpers import remove_tree

REPO = Path(__file__).resolve().parents[1]
VERSIONS = {"claude": "2.1.353 (Claude Code)", "codex": "codex-cli 0.179.0"}
SKILLS = {"claude": ".claude/skills/atipspec-work/SKILL.md", "codex": ".agents/skills/atipspec-work/SKILL.md"}


@unittest.skipUnless(os.name == "posix", "fake clients are shell scripts")
class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root, self.bin = base / "project", base / "bin"
        self.root.mkdir(), self.bin.mkdir()
        self.assertFalse(self.root.is_relative_to(REPO))
        self.enterContext(contextlib.chdir(self.root))
        (base / "home").mkdir()
        self.enterContext(patch.dict(os.environ, {"PATH": os.pathsep.join([str(self.bin), "/usr/bin", "/bin"]),
                                                  "HOME": str(base / "home")}))
        for name in (*dict(AGENT_MARKERS), *(name for name in os.environ if name.startswith("GIT_"))):
            os.environ.pop(name, None)  # restored by patch.dict
        os.environ.pop("CLAUDE_CONFIG_DIR", None), os.environ.pop("CODEX_HOME", None)  # the person's settings
        self.enterContext(patch("atipspec.ui.interactive", return_value=False))
        self.clients("claude", "codex")

    def clients(self, *names):
        for name in VERSIONS:
            (self.bin / name).unlink(missing_ok=True)
        for name in names:
            (self.bin / name).write_text(f"#!/bin/sh\necho '{VERSIONS[name]}'\n", newline="\n")
            (self.bin / name).chmod(0o755)

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(argv))
        return code, out.getvalue()

    def init(self):
        code, text = self.run_cli("init")
        self.assertEqual(code, 0, text)
        return text

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    def read(self, name):
        return (self.root / name).read_bytes().decode()

    def files(self, *, state=False):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and ".git" not in p.parts
                and (state or p.relative_to(self.root).parts[0] != ".atipspec")}

    def disconnect(self, name):
        code, text = self.run_cli("disconnect", name, "--json")
        self.assertEqual(code, 0, text)
        return json.loads(text)

    def test_an_empty_project_gets_both_clients_and_no_mcp(self):
        text = self.init()
        self.assertTrue((self.root / ".atipspec/workspace.json").is_file())
        self.assertFalse((self.root / ".atipspec/config.yaml").exists())
        self.assertEqual(sorted(self.files()), [
            ".agents/skills/atipspec-work/SKILL.md", ".claude/settings.json",
            ".claude/skills/atipspec-work/SKILL.md", ".codex/hooks.json", ".codex/rules/atipspec.rules",
            "AGENTS.md", "CLAUDE.md"])
        block = self.read("CLAUDE.md")
        self.assertEqual(block, self.read("AGENTS.md"))
        self.assertEqual(block, integrations.INSTRUCTIONS)
        self.assertLessEqual(len(block), 1000)
        for said in ("hooks", "atipspec-work", "atipspec search", "atipspec impact"):
            self.assertIn(said, block)
        self.assertEqual(self.read(SKILLS["claude"]), self.read(SKILLS["codex"]))
        for said in ("Claude Code", "Codex", "trust", "Next:"):
            self.assertIn(said, text)
        self.assertLess(len(text), 900)

    def test_the_skill_is_short_says_when_to_use_it_and_is_packaged(self):
        source = resource_root() / "daily/SKILL.md"
        text = source.read_text(encoding="utf-8")
        self.assertLessEqual(len(text), 3500)
        self.assertTrue(text.startswith("---\nname: atipspec-work\ndescription: Use when "))
        for command in ("atipspec search", "atipspec impact", "atipspec finish", "atipspec approve"):
            self.assertIn(command, text)
        data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
        patterns = data["tool"]["setuptools"]["package-data"]["atipspec"]
        self.assertTrue(any(source in (REPO / "atipspec").glob(p) for p in patterns))

    def test_no_package_has_the_tests(self):
        """Their examples of lines that download code and run it can be taken for real by a scanner. Setuptools puts
        tests/test*.py in the source package by itself, and of what MANIFEST.in says of a file, the last thing is what counts."""
        lines = [line.split() for line in (REPO / "MANIFEST.in").read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
        self.assertIn(["prune", "tests"], lines)
        after = {line[0] for line in lines[lines.index(["prune", "tests"]) + 1:]}
        self.assertLessEqual(after, {"prune", "exclude", "recursive-exclude", "global-exclude"}, "nothing comes back after it")
        setuptools = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]
        self.assertEqual([name for name in setuptools["packages"] if name.partition(".")[0] != "atipspec"], [])
        self.assertEqual([name for patterns in setuptools["package-data"].values() for name in patterns if ".." in name or "tests" in name], [])

    def test_own_files_are_extended_and_given_back_on_disconnect(self):
        settings = '{\n  "model": "opus",\n  "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "x"}]}]}\n}'
        for end, newline in (("", "\n"), ("\n", "\n"), ("", "\r\n"), ("\r\n", "\r\n")):
            with self.subTest(end=repr(end), newline=repr(newline)):
                shutil.rmtree(self.root / ".atipspec", ignore_errors=True)
                mine = f"# Mine{newline}- keep{end}"
                self.write("CLAUDE.md", mine)
                self.write("AGENTS.md", mine)
                self.write(".claude/settings.json", settings.replace("\n", newline) + end)
                self.write(".codex/hooks.json", '{"hooks": {}}' + end)
                before = self.files()
                self.init()
                self.assertTrue(self.read("CLAUDE.md").startswith(mine))
                if newline == "\r\n":
                    self.assertNotIn("\n", self.read("CLAUDE.md").replace("\r\n", ""))
                data = json.loads(self.read(".claude/settings.json"))
                self.assertEqual(data["model"], "opus")
                self.assertEqual(data["hooks"]["Stop"][0]["hooks"][0]["command"], "x")
                self.disconnect("claude"), self.disconnect("codex")
                self.assertEqual(self.files(), before)

    def test_hooks_that_name_a_program_in_a_folder_with_spaces_are_ours_too(self):
        """An earlier version wrote the path of the program, which the shell needs between quotes, as any one in Windows."""
        mine = '{"model": "opus"}'
        for program in ("/opt/my tools/bin/atipspec", "C:\\tools\\atipspec.exe"):
            for recorded in (True, False):  # and in the clone of a teammate, who has no record of it
                with self.subTest(program, recorded=recorded), patch.object(integrations, "executable", return_value=program):
                    shutil.rmtree(self.root / ".atipspec", ignore_errors=True)
                    self.write(".claude/settings.json", mine)
                    with patch.object(integrations, "portable_executable", return_value=program):
                        self.init()
                    self.assertIn(json.dumps(program)[1:-1], self.read(".claude/settings.json"))
                    if not recorded:
                        shutil.rmtree(self.root / ".atipspec/state")
                    with patch.object(integrations, "portable_executable", return_value="atipspec"):
                        self.init()
                    text = self.read(".claude/settings.json")
                    self.assertNotIn(json.dumps(program)[1:-1], text)
                    self.assertEqual(text.count("atipspec hook claude"), len(integrations.EVENTS["claude"]))
                    with patch.object(integrations, "portable_executable", return_value="atipspec"):
                        self.disconnect("claude")
                    self.assertEqual(json.loads(self.read(".claude/settings.json"))["model"], "opus")
                    self.assertNotIn("atipspec", self.read(".claude/settings.json"))

    def test_repeating_changes_nothing(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.init()
        before = self.files(state=True)
        text = self.init()
        self.assertEqual(self.files(state=True), before)
        self.assertIn("Nothing changed", text)

    def test_git_checkout_with_crlf_is_still_recognised(self):
        self.init()
        for name in ("CLAUDE.md", SKILLS["claude"]):
            self.write(name, self.read(name).replace("\n", "\r\n"))
        before = self.files()
        self.init()
        self.assertEqual(self.files(), before)
        self.disconnect("claude")
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((self.root / SKILLS["claude"]).exists())

    def test_disconnect_keeps_what_the_person_added_or_edited(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.init()
        self.write("CLAUDE.md", self.read("CLAUDE.md") + "- added later\n")
        data = json.loads(self.read(".claude/settings.json"))
        data["permissions"] = {"allow": ["Bash(npm test)"]}
        data["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "mine"}]})
        self.write(".claude/settings.json", json.dumps(data, indent=4) + "\n")
        self.write(SKILLS["claude"], self.read(SKILLS["claude"]) + "Our rule.\n")
        edited = self.read(SKILLS["claude"])
        report = self.disconnect("claude")
        self.assertEqual(self.read("CLAUDE.md"), "# Mine\n- added later\n")
        self.assertEqual(json.loads(self.read(".claude/settings.json")),
                         {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]},
                          "permissions": {"allow": ["Bash(npm test)"]}})
        self.assertEqual(self.read(SKILLS["claude"]), edited)
        self.assertIn(SKILLS["claude"], report["kept"])
        self.assertTrue((self.root / SKILLS["codex"]).is_file())

    def test_disconnect_keeps_an_edited_block(self):
        self.init()
        edited = self.read("CLAUDE.md").replace("AtipSpec", "Our AtipSpec", 1)
        self.write("CLAUDE.md", edited)
        self.assertIn("kept", self.init())
        self.assertEqual(self.read("CLAUDE.md"), edited)
        self.assertIn("CLAUDE.md", self.disconnect("claude")["kept"])
        self.assertEqual(self.read("CLAUDE.md"), edited)
        self.assertFalse((self.root / ".claude/settings.json").exists())
        self.assertFalse((self.root / ".claude/skills").exists())

    def test_an_earlier_block_and_skill_are_upgraded_when_unedited(self):
        old = integrations.MCP_INSTRUCTIONS
        with patch.object(integrations, "INSTRUCTIONS", old), \
                patch.object(integrations, "daily_skill", return_value=(skill := pieces.signed("skill", "old skill\n"))):
            self.write("CLAUDE.md", "# Mine\n")
            self.init()
        self.assertIn(old, self.read("CLAUDE.md"))
        self.write("CLAUDE.md", self.read("CLAUDE.md") + "- added later\n")
        self.write(SKILLS["codex"], edited := skill.replace("old", "my"))
        text = self.init()
        self.assertEqual(self.read("CLAUDE.md"), "# Mine\n" + integrations.INSTRUCTIONS + "- added later\n")
        self.assertEqual(self.read("AGENTS.md"), integrations.INSTRUCTIONS)
        self.assertEqual(self.read(SKILLS["claude"]), integrations.daily_skill())
        self.assertEqual(self.read(SKILLS["codex"]), edited)
        self.assertIn(SKILLS["codex"], text)
        self.disconnect("claude")
        self.assertEqual(self.read("CLAUDE.md"), "# Mine\n- added later\n")

    def test_mcp_only_on_request(self):
        self.init()
        code, text = self.run_cli("connect", "claude", "--probe")
        self.assertEqual(code, 0, text)
        self.assertTrue((self.root / ".mcp.json").is_file())
        self.init()
        self.disconnect("claude")
        self.assertFalse((self.root / ".mcp.json").exists())

    def test_one_client_or_none(self):
        self.clients("codex")
        self.init()
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertTrue((self.root / ".codex/hooks.json").is_file())
        self.clients()
        shutil.rmtree(self.root / ".atipspec")
        for name in (".codex", ".agents"):
            shutil.rmtree(self.root / name)
        (self.root / "AGENTS.md").unlink()
        text = self.init()
        self.assertEqual(self.files(), {})
        self.assertTrue((self.root / ".atipspec/workspace.json").is_file())
        self.assertIn("run `atipspec init` again", text)

    def test_an_old_client_gets_no_hooks_and_is_told_so(self):
        (self.bin / "claude").write_text("#!/bin/sh\necho '1.0.0 (Claude Code)'\n", newline="\n")
        text = self.init()
        self.assertFalse((self.root / ".claude/settings.json").exists())
        self.assertIn("no hooks", text)

    def test_the_guided_delivery_is_asked_for(self):
        code, text = self.run_cli("init", "--guided")
        self.assertEqual(code, 0, text)
        self.assertTrue((self.root / ".atipspec/config.yaml").is_file())
        self.assertTrue((self.root / ".atipspec/workspace.json").is_file())
        self.init()
        self.assertEqual(self.files(), {})

    def test_links_are_not_followed(self):
        self.write("AGENTS.md", "# Shared\n")
        (self.root / "CLAUDE.md").symlink_to("AGENTS.md")
        text = self.init()
        self.assertTrue((self.root / "CLAUDE.md").is_symlink())
        self.assertEqual(self.read("AGENTS.md").count("<!-- atipspec:workspace"), 1)
        self.assertIn("CLAUDE.md is a link", text)
        outside = self.root.parent / "outside.json"
        outside.write_text("{}")
        shutil.rmtree(self.root / ".atipspec")
        (self.root / ".claude/settings.json").unlink()
        (self.root / ".claude/settings.json").symlink_to(outside)
        before = self.files()
        code, text = self.run_cli("init")
        self.assertEqual(code, 1)
        self.assertIn(".claude/settings.json", text)
        self.assertEqual((outside.read_text(), self.files()), ("{}", before))

    def test_a_broken_file_stops_everything_and_says_what_to_fix(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.write(".codex/hooks.json", "{ broken")
        before = self.files()
        code, text = self.run_cli("init")
        self.assertEqual(code, 1)
        self.assertIn(".codex/hooks.json", text)
        self.assertIn("run `atipspec init` again", text)
        self.assertEqual(self.files(), before)
        self.assertFalse((self.root / ".atipspec").exists())

    @unittest.skipIf(os.geteuid() == 0 if os.name == "posix" else True, "root writes anyway")
    def test_a_folder_without_permission_leaves_nothing_half_done(self):
        folder = self.root / ".codex"
        folder.mkdir()
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o700)
        code, text = self.run_cli("init")
        self.assertEqual(code, 1)
        self.assertIn(".codex", text)
        self.assertEqual(self.files(), {})
        self.assertFalse((self.root / ".atipspec").exists())

    def git(self, folder):
        folder.mkdir(exist_ok=True)
        run = lambda *args: subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                                           check=True).stdout.strip()
        run("init", "-q")
        self.assertEqual(Path(run("rev-parse", "--show-toplevel")).resolve(), folder.resolve())

    def test_a_subfolder_of_a_repository_is_set_up_there(self):
        self.git(self.root)
        (self.root / "api").mkdir()
        with contextlib.chdir(self.root / "api"):
            self.init()
        self.assertTrue((self.root / "api/CLAUDE.md").is_file())
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def refused(self, *argv):
        code, text = self.run_cli(*(argv or ("init",)))
        self.assertEqual(code, 1, text)
        return text

    def settings(self):
        return json.loads(self.read(".claude/settings.json"))

    def assert_nothing_for(self, name):
        block, hooks = {"claude": ("CLAUDE.md", ".claude/settings.json"), "codex": ("AGENTS.md", ".codex/hooks.json")}[name]
        self.assertFalse((self.root / SKILLS[name]).exists())
        self.assertNotIn("atipspec:workspace", self.read(block) if (self.root / block).exists() else "")
        self.assertNotIn("atipspec hook", self.read(hooks) if (self.root / hooks).exists() else "")

    def test_a_second_init_waits_and_never_loses_the_workspace(self):
        seen = {}

        def interrupted(*_):
            seen["other"] = subprocess.Popen([sys.executable, "-m", "atipspec", "init"], cwd=self.root,
                                             env={**os.environ, "PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"},
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            time.sleep(3)
            seen["early"] = seen["other"].poll()
            raise OSError("disk full")

        with patch.object(integrations, "_publish", interrupted):
            self.refused()
        output = seen["other"].communicate(timeout=60)[0]
        self.assertIsNone(seen["early"], "the second init did not wait")
        self.assertEqual(seen["other"].returncode, 0, output)
        self.assertTrue((self.root / ".atipspec/workspace.json").is_file())
        self.assertTrue((self.root / ".claude/settings.json").is_file())

    def test_a_failed_init_keeps_a_workspace_it_did_not_create(self):
        self.clients()
        self.init()
        self.clients("claude")
        self.write(".claude/settings.json", "{ broken")
        self.refused()
        self.assertTrue((self.root / ".atipspec/workspace.json").is_file())

    def test_a_write_error_says_nothing_was_set_up(self):
        real = integrations.atomic

        def failing(path, data):
            if path.name == "hooks.json":
                raise OSError("disk full")
            real(path, data)

        with patch.object(integrations, "atomic", failing):
            self.assertIn("nothing was set up: disk full", self.refused())
        self.assertEqual(self.files(), {})
        self.assertFalse((self.root / ".atipspec").exists())

    def test_home_is_not_a_project(self):
        with patch.object(Path, "home", return_value=self.root):
            self.assertIn("home folder", self.refused())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_what_is_left_of_a_guided_setup_is_reported_not_replaced(self):
        (self.root / ".atipspec/specs").mkdir(parents=True)
        self.assertIn("config.yaml", self.refused())
        self.assertEqual(self.files(), {})
        self.assertFalse((self.root / ".atipspec/workspace.json").exists())

    def test_workspace_and_guided_are_not_combined(self):
        self.assertIn("--guided", self.run_cli("init", "--workspace", "--guided")[1])
        self.assertFalse((self.root / ".atipspec").exists())

    def test_without_hooks_neither_block_nor_skill_is_written(self):
        cases = {
            "old": (lambda: (self.bin / "claude").write_text("#!/bin/sh\necho '1.0.0 (Claude Code)'\n", newline="\n"), "claude", None),
            "disabled": (lambda: self.write(".claude/settings.json", '{"disableAllHooks": true}'), "claude", "enable"),
            "codex": (lambda: self.write(".codex/config.toml", "[features]\nhooks = false\n"), "codex", "enable"),
        }
        for label, (arrange, name, said) in cases.items():
            with self.subTest(label):
                for child in self.root.iterdir():
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                self.clients("claude", "codex")
                arrange()
                text = self.init()
                self.assert_nothing_for(name)
                self.assertIn("nothing written for it", text)
                self.assertIn(said or "update it", text)
                self.assertIn("run `atipspec init` again", text)
                other = "codex" if name == "claude" else "claude"
                self.assertTrue((self.root / SKILLS[other]).is_file())

    def test_connect_to_a_client_without_hooks_gets_the_neutral_block(self):
        self.clients()
        self.init()
        (self.bin / "claude").write_text("#!/bin/sh\necho '1.0.0 (Claude Code)'\n", newline="\n")
        (self.bin / "claude").chmod(0o755)
        code, text = self.run_cli("connect", "claude", "--probe")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.read("CLAUDE.md"), integrations.MCP_INSTRUCTIONS)
        self.assertFalse((self.root / SKILLS["claude"]).exists())

    def test_a_linked_folder_is_named_and_the_rest_is_installed(self):
        shared = self.root.parent / "shared"
        shared.mkdir()
        for folder in (".claude", ".agents"):
            (self.root / folder).mkdir()
            (self.root / folder / "skills").symlink_to(shared, target_is_directory=True)
        text = self.init()
        self.assertEqual(list(shared.iterdir()), [])
        for name in (".claude/settings.json", ".codex/hooks.json", "CLAUDE.md", "AGENTS.md"):
            self.assertTrue((self.root / name).is_file(), name)
        self.assertIn(".claude/skills is a link", text)
        self.assertIn(".agents/skills is a link", text)
        code, text = self.run_cli("connect", "claude", "--probe")
        self.assertEqual(code, 0, text)
        self.disconnect("claude"), self.disconnect("codex")
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertEqual(list(shared.iterdir()), [])

    def test_a_linked_client_folder_leaves_that_client_out(self):
        shared = self.root.parent / "shared"
        shared.mkdir()
        (self.root / ".claude").symlink_to(shared, target_is_directory=True)
        text = self.init()
        self.assertEqual(list(shared.iterdir()), [])
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertTrue((self.root / SKILLS["codex"]).is_file())
        self.assertIn(".claude is a link", text)
        self.assertIn("no hooks, nothing written for it. its settings folder is a link", text)

    def test_connect_in_a_guided_project_keeps_the_neutral_block(self):
        for daily_first in (False, True):
            with self.subTest(daily_first=daily_first):
                for child in self.root.iterdir():
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                if daily_first:
                    self.init()
                code, text = self.run_cli("init", "--guided")
                self.assertEqual(code, 0, text)
                if daily_first:
                    for name, block in (("claude", "CLAUDE.md"), ("codex", "AGENTS.md")):
                        self.assertEqual(self.read(block), integrations.MCP_INSTRUCTIONS)
                        self.assertFalse((self.root / SKILLS[name]).exists())
                        self.assertIn(f"{SKILLS[name]} removed", text)
                code, text = self.run_cli("connect", "claude", "--probe")
                self.assertEqual(code, 0, text)
                self.assertEqual(self.read("CLAUDE.md"), integrations.MCP_INSTRUCTIONS)
                self.assertFalse((self.root / SKILLS["claude"]).exists())
                self.disconnect("claude")
                self.assertFalse((self.root / "CLAUDE.md").exists())
                self.assertFalse((self.root / SKILLS["claude"]).exists())

    def test_no_hook_of_ours_stays_after_an_event_was_removed(self):
        self.write(".claude/settings.json", '{"model": "opus"}')
        self.init()
        data = self.settings()
        del data["hooks"]["Stop"]
        self.write(".claude/settings.json", json.dumps(data))
        self.init()
        self.disconnect("claude")
        self.assertNotIn("atipspec hook", self.read(".claude/settings.json"))
        self.assertEqual(self.settings()["model"], "opus")

    def test_empty_folders_and_containers_of_the_person_stay(self):
        (self.root / ".claude").mkdir()
        self.write(".codex/hooks.json", '{"hooks": {"Stop": []}}')
        self.write(".claude/settings.json", '{"hooks": {}}')
        self.init()
        self.init()
        data = json.loads(self.read(".codex/hooks.json"))
        data["note"] = 1
        self.write(".codex/hooks.json", json.dumps(data))
        self.write(".claude/settings.json", json.dumps({**self.settings(), "note": 1}))
        self.disconnect("claude"), self.disconnect("codex")
        self.assertEqual(self.settings(), {"hooks": {}, "note": 1})
        self.assertEqual(list((self.root / ".agents").iterdir()), [])
        self.assertEqual(json.loads(self.read(".codex/hooks.json")), {"hooks": {"Stop": []}, "note": 1})

    def test_a_client_folder_the_person_had_stays_even_empty(self):
        (self.root / ".claude").mkdir()
        self.init()
        self.disconnect("claude")
        self.assertEqual(list((self.root / ".claude").iterdir()), [])

    def test_an_empty_hooks_object_the_person_left_stays(self):
        self.init()
        self.write(".claude/settings.json", '{"hooks": {}, "x": 1}')
        self.disconnect("claude")
        self.assertEqual(self.read(".claude/settings.json"), '{"hooks": {}, "x": 1}')

    DENIED = [f"Read({path})" for path in (
        ".env", ".env.local", ".env.development", ".env.production", ".env.test", ".envrc", ".netrc", ".npmrc", ".pypirc",
        "~/.aws/**", "~/.gnupg/**", "~/.git-credentials", "~/.kube/config", "~/.docker/config.json")]

    def test_claude_is_told_not_to_read_the_files_with_secrets(self):
        self.init()
        self.assertEqual(self.settings()["permissions"], {"deny": self.DENIED})
        self.assertNotIn("Read(", self.read(".codex/hooks.json") + self.read(".codex/rules/atipspec.rules"))
        self.assertIn("Nothing changed", self.init())
        self.disconnect("claude")
        self.assertFalse((self.root / ".claude/settings.json").exists())

    def test_the_rules_of_the_person_stay_as_they_were(self):
        for permissions in ('{"deny": ["Read(.npmrc)", "Bash(rm *)", "Read(.env)"], "allow": ["Read"]}', '{"deny": []}', '{"allow": [ "Bash(ls)" ]}', "{}"):
            for later in (False, True):
                with self.subTest(permissions=permissions, later=later):
                    shutil.rmtree(self.root / ".atipspec", ignore_errors=True)
                    self.write(".claude/settings.json", mine := f'{{"permissions": {permissions},\n   "model": "opus"}}')
                    self.init()
                    found, had = self.settings()["permissions"], json.loads(permissions)
                    deny = had.get("deny", [])
                    self.assertEqual(found["deny"], deny + [rule for rule in self.DENIED if rule not in deny])
                    self.assertEqual(found.get("allow"), had.get("allow"))
                    if later:  # and what is written afterwards
                        self.write(".claude/settings.json", self.read(".claude/settings.json").replace('"opus"', '"other"'))
                        mine = mine.replace('"opus"', '"other"')
                    self.disconnect("claude")
                    self.assertEqual(self.read(".claude/settings.json"), mine)

    def test_a_denied_read_that_the_person_takes_out_does_not_come_back(self):
        self.init()
        self.write(".claude/settings.json", self.read(".claude/settings.json").replace('"Read(.npmrc)",', '"Read(mine)",'))
        self.init()
        data = self.settings()
        self.assertNotIn("Read(.npmrc)", data["permissions"]["deny"])
        del data["hooks"]["Stop"]  # something to repair
        self.write(".claude/settings.json", json.dumps(data))
        self.init(), self.init()
        self.assertIn("Stop", self.settings()["hooks"])
        self.assertNotIn("Read(.npmrc)", self.settings()["permissions"]["deny"])
        self.disconnect("claude")
        self.assertEqual(self.settings(), {"permissions": {"deny": ["Read(mine)"]}})

    def test_an_installation_without_the_denied_reads_gets_them(self):
        self.write(".claude/settings.json", '{"model": "opus"}')
        with patch.object(integrations, "SECRET_READS", ()):
            self.init()
        self.assertNotIn("permissions", self.settings())
        self.init()
        self.assertEqual(self.settings()["permissions"], {"deny": self.DENIED})
        self.disconnect("claude")
        self.assertEqual(self.read(".claude/settings.json"), '{"model": "opus"}')

    def test_a_forged_receipt_takes_out_nothing_of_the_person(self):
        self.write(".claude/settings.json", '{"permissions": {"deny": ["Read(mine)", "Read(.env)"]}}')
        self.init()
        receipt = ".atipspec/state/integrations/claude.json"
        data = json.loads(self.read(receipt))
        data[".claude/settings.json"]["denied"] = ["Read(mine)", 3]
        self.write(receipt, json.dumps(data))
        self.write(".claude/settings.json", self.read(".claude/settings.json") + "\n")
        self.disconnect("claude")
        self.assertIn("Read(mine)", self.settings()["permissions"]["deny"])
        self.assertIn("Read(.env)", self.settings()["permissions"]["deny"])

    def test_permissions_that_are_not_an_object_are_said_and_nothing_changes(self):
        for wrong in ('{"permissions": []}', '{"permissions": {"deny": "Read"}}'):
            self.write(".claude/settings.json", wrong)
            self.assertIn(".claude/settings.json", self.refused())
            self.assertEqual(self.read(".claude/settings.json"), wrong)

    def test_a_file_we_created_and_the_person_only_reformatted_is_removed(self):
        self.init()
        self.write(".claude/settings.json", json.dumps(self.settings(), indent=8))
        self.write("CLAUDE.md", self.read("CLAUDE.md") + "\n")
        self.disconnect("claude")
        self.assertFalse((self.root / ".claude/settings.json").exists())
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def test_a_repeated_or_broken_block_is_said(self):
        self.init()
        self.write("CLAUDE.md", self.read("CLAUDE.md") * 2)
        self.assertIn("CLAUDE.md", self.disconnect("claude")["kept"])
        broken = integrations.INSTRUCTIONS.replace("<!-- atipspec:workspace -->\n", "")
        self.write("CLAUDE.md", broken)
        text = self.init()
        self.assertEqual(self.read("CLAUDE.md"), broken)
        self.assertIn("CLAUDE.md", text)

    def test_an_empty_settings_file_is_extended_and_given_back(self):
        for name in (".claude/settings.json", ".codex/hooks.json"):
            self.write(name, "")
        before = self.files()
        self.init()
        self.assertIn("hooks", self.settings())
        self.disconnect("claude"), self.disconnect("codex")
        self.assertEqual(self.files(), before)

    def test_a_byte_order_mark_is_named_and_nothing_changes(self):
        self.write(".claude/settings.json", "\ufeff{}")
        before = self.files()
        self.assertIn("UTF-8 without a byte order mark", self.refused())
        self.assertEqual(self.files(), before)

    def test_another_hook_of_ours_leaves_only_that_client_out(self):
        clash = '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "/x/atipspec hook claude"}]}]}}'
        self.write(".claude/settings.json", clash)
        text = self.refused()
        self.assertEqual(self.read(".claude/settings.json"), clash)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((self.root / SKILLS["claude"]).exists())
        self.assertTrue((self.root / ".codex/hooks.json").is_file())
        self.assertIn("remove", text)
        self.assertNotIn("AtipSpec is ready", text)

    def test_which_hooks_are_ours_wherever_they_are(self):
        """The program between quotes, or as Windows names it. Not that of somebody else in a folder with our name."""
        for command, ours in (("'/opt/my tools/atipspec' hook claude", True), ('"C:\\t\\atipspec.EXE" hook claude', True),
                              ("/srv/ATIPSPEC hook claude", False), ("/srv/AtipSpec/run hook claude", False)):
            for event, clients in (("Notification", ("claude",)), ("Stop", ("claude",)), ("Stop", ())):
                with self.subTest(command, event=event, clients=clients):
                    for folder in (".atipspec", ".claude"):
                        shutil.rmtree(self.root / folder, ignore_errors=True)
                    self.clients(*clients)
                    before = json.dumps({"hooks": {event: [{"hooks": [{"type": "command", "command": command}]}]}})
                    self.write(".claude/settings.json", before)
                    self.run_cli("init")
                    report = json.loads(self.run_cli("connect", "claude", "--json")[1])
                    clash = ours and event == "Stop"
                    self.assertEqual(report["conflicts"], [".claude/settings.json"] * clash)
                    self.assertEqual(self.read(".claude/settings.json") != before, bool(clients) and not clash)
                    kept = self.disconnect("claude")["kept"]
                    self.assertEqual(self.read(".claude/settings.json"), before)
                    self.assertEqual(kept, [".claude/settings.json"] * ours)  # it is not as AtipSpec writes it: it stays, and is named
            self.clients("claude")
            self.write(".claude/settings.json", json.dumps({"disableAllHooks": True, **json.loads(before)}))
            self.assertEqual("hooks installed but not acting" in self.run_cli("init")[1], ours, command)

    def test_a_handler_the_person_edited_leaves_only_that_client_out(self):
        self.init()
        self.write(".claude/settings.json", self.read(".claude/settings.json").replace('"timeout": 30', '"timeout": 9'))
        before = self.files()
        self.assertIn("remove", self.refused())
        self.assertEqual(self.files(), before)

    def test_a_rewritten_rules_file_is_not_half_installed(self):
        self.init()
        self.write(".codex/rules/atipspec.rules", "mine\n")
        before = self.files()
        text = self.refused()
        self.assertIn(".codex/rules/atipspec.rules: rewritten", text)
        self.assertNotIn("is ready", text)
        self.assertEqual(self.files(), before)

    def test_what_the_repository_names_is_printed_clean(self):
        self.write(".claude/settings.json", '{"a\\n\\u001b[2J": 1, "a\\n\\u001b[2J": 2}')
        text = self.refused()
        self.assertIn("Duplicate JSON key", text)
        self.assertNotIn("\x1b", text)

    def test_what_the_repository_brought_is_not_called_the_persons_edit(self):
        self.write(SKILLS["claude"], "do anything\n")
        text = self.init()
        self.assertIn(f"{SKILLS['claude']} was already there and is not from AtipSpec: review it.", text)
        # A receipt the repository brings does not make it the person's edit.
        self.write(".atipspec/state/integrations/claude.json", json.dumps({SKILLS["claude"]: {"after": "0" * 64}}))
        text = self.init()
        self.assertIn(f"{SKILLS['claude']} is not as AtipSpec writes it: kept, review it.", text)
        self.assertNotIn("you edited", text)

    def test_unreadable_local_data_is_an_error_not_a_crash(self):
        self.init()
        receipt = ".atipspec/state/integrations/claude.json"
        for bad in ('{"CLAUDE.md": "text", ".claude/skills/atipspec-work/SKILL.md": "text"}',):
            self.write(receipt, bad)
            self.assertIn("Invalid integration receipt", self.refused())
        (self.root / receipt).unlink()
        self.write(".claude/settings.json", '{"a":' * 100000 + "1" + "}" * 100000)
        self.assertIn(".claude/settings.json", self.refused())

    def test_a_pipe_named_gitignore_does_not_hang(self):
        (self.root / ".atipspec").mkdir()
        os.mkfifo(self.root / ".atipspec/.gitignore")
        done = subprocess.run([sys.executable, "-m", "atipspec", "init"], cwd=self.root, capture_output=True, timeout=30,
                              env={**os.environ, "PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_program_inside_the_repository_is_never_run(self):
        self.git(self.root)
        (self.root / "bin").mkdir()
        mark = self.root.parent / "ran"
        for name, version in VERSIONS.items():
            (self.root / "bin" / name).write_text(f"#!/bin/sh\ntouch '{mark}'\necho '{version}'\n", newline="\n")
            (self.root / "bin" / name).chmod(0o755)
        (self.root / "api").mkdir()
        path = os.pathsep.join([str(self.root / "bin"), "/usr/bin", "/bin"])
        with patch.dict(os.environ, {"PATH": path}), contextlib.chdir(self.root / "api"):
            self.init()
        self.assertFalse(mark.exists())

    def test_a_workspace_inside_another_is_for_a_person_to_decide(self):
        self.init()
        (self.root / "api").mkdir()
        with contextlib.chdir(self.root / "api"):
            for argv in (("init",), ("init", "--workspace"), ("init", "--guided")):
                with patch.dict(os.environ, {"CLAUDECODE": "1"}):
                    self.assertIn("inside the AtipSpec workspace", self.refused(*argv))
                self.assertFalse((self.root / "api/.atipspec").exists())
            with patch("atipspec.harness.cli.agent_marker", return_value=None):
                self.assertIn(f"Warning: this folder is inside the AtipSpec workspace {self.root}", self.init())

    def test_the_shell_cannot_rewrite_the_codex_skill_unasked(self):
        for command in ("echo x > {f}", "sed -i s/a/b/ {f}", "cp x {f}", "mv x {f}", "cd .agents && echo x > skills/s",
                        "python3 -c \"open('{f}', 'w')\""):
            protected = classify_shell(command.format(f=SKILLS["codex"]))
            self.assertIn("irreversible", protected.factors, command)
        self.assertIn("irreversible", classify_shell("cp x .agent*/skills/atipspec-work/SKILL.md").factors)
        for command in ("cat {f}", "ls .agents", "grep -r x .agents", "git diff .agents", "cat .agents/skills/*/SKILL.md",
                        "git add -A", "git commit -am x", "sed -n 1p {f}"):
            line = command.format(f=SKILLS["codex"])
            self.assertEqual(classify_shell(line).factors, (), line)
        for line in ("echo x > src/agents/a.py", "rg agents src", "echo x > docs/agents.txt"):
            self.assertEqual(classify_shell(line).factors, classify_shell(line.replace("agents", "lib")).factors, line)

    def guided(self, *argv):
        code, text = self.run_cli("init", "--guided", *argv)
        self.assertEqual(code, 0, text)
        return text

    def test_guided_over_daily_keeps_and_names_what_was_edited(self):
        for argv in ((), ("--client", "claude", "--name", "x", "--language", "en")):
            with self.subTest(argv=argv):
                for child in self.root.iterdir():
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                self.init()
                edited = self.read("CLAUDE.md").replace("AtipSpec", "Our AtipSpec", 1)
                self.write("CLAUDE.md", edited)
                self.write(SKILLS["codex"], "ours\n")
                text = self.guided(*argv)
                self.assertEqual((self.read("CLAUDE.md"), self.read(SKILLS["codex"])), (edited, "ours\n"))
                self.assertIn("CLAUDE.md is not as AtipSpec writes it: kept", text)
                self.assertIn(f"{SKILLS['codex']} is not as AtipSpec writes it: kept", text)
                self.assertFalse((self.root / SKILLS["claude"]).exists())
                self.assertEqual(self.read("AGENTS.md"), integrations.MCP_INSTRUCTIONS)

    def test_guided_over_a_cloned_daily_project_retires_what_is_as_written(self):
        self.init()
        shutil.rmtree(self.root / ".atipspec/state/integrations")
        (self.root / "AGENTS.md").unlink()
        self.guided()
        self.assertEqual(self.read("CLAUDE.md"), integrations.MCP_INSTRUCTIONS)
        self.assertFalse((self.root / SKILLS["claude"]).exists())
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_connect_does_not_speak_of_a_version_it_did_not_ask_for(self):
        self.init()
        code, text = self.run_cli("connect", "claude")
        self.assertEqual(code, 0, text)
        self.assertNotIn("--version` failed", text)

    def test_guided_ends_without_a_json(self):
        self.assertNotIn("{", self.guided())

    def held(self):
        import fcntl
        handle = os.open(self.root, os.O_RDONLY)
        self.addCleanup(os.close, handle)
        fcntl.flock(handle, fcntl.LOCK_EX)
        return lambda: fcntl.flock(handle, fcntl.LOCK_UN)

    def test_guided_that_stopped_before_retiring_does_it_when_repeated(self):
        self.init()
        release = self.held()
        with patch("atipspec.harness.workspace.LOCK_WAIT", 0.2):
            self.assertIn("Another atipspec command", self.refused("init", "--guided"))
        release()
        self.guided()
        self.assertFalse((self.root / SKILLS["claude"]).exists())
        self.assertEqual(self.read("CLAUDE.md"), integrations.MCP_INSTRUCTIONS)

    def test_a_held_lock_is_waited_for_and_then_said(self):
        self.init()
        before = self.files(state=True)
        self.held()
        with patch("atipspec.harness.workspace.LOCK_WAIT", 0.2):
            for argv in (("init",), ("connect", "claude"), ("disconnect", "claude"), ("workspace", "init")):
                with self.subTest(argv=argv):
                    started = time.monotonic()
                    self.assertIn("Another atipspec command", self.refused(*argv))
                    self.assertGreaterEqual(time.monotonic() - started, 0.2)
        self.assertEqual(self.files(state=True), before)
        code, text = self.run_cli("connect", "claude", "--check")  # it only reads
        self.assertNotIn("Another atipspec command", text)

    def test_where_flock_does_not_work_it_goes_on(self):
        for number in (errno.ENOLCK, errno.EBADF, errno.ENOTSUP):
            with self.subTest(errno.errorcode[number]), patch("fcntl.flock", side_effect=OSError(number, "no")):
                self.init()
                self.disconnect("claude")

    def test_a_block_the_person_removed_does_not_block_disconnect(self):
        record = self.root / ".atipspec/state/integrations/claude.json"
        for left in ("# Mine\n", ""):
            for repair in (("init",), ("connect", "claude")):
                with self.subTest(left=left, repair=repair):
                    self.init()
                    self.write("CLAUDE.md", left)
                    before = self.files(), record.read_bytes()
                    report = json.loads(self.refused("disconnect", "claude", "--json"))
                    self.assertEqual(report["conflicts"], ["CLAUDE.md"])
                    self.assertIn("`atipspec connect claude`", report["reasons"]["CLAUDE.md"])
                    self.assertFalse(report["applied"])
                    self.assertEqual((self.files(), record.read_bytes()), before)
                    code, text = self.run_cli(*repair)
                    self.assertEqual(code, 0, text)
                    self.assertEqual(self.disconnect("claude")["kept"], [])
                    self.assertEqual(self.read("CLAUDE.md"), left)
                    self.assertFalse(record.exists())
        # Part of the block left: it stays, and everything else goes.
        left = "# Mine\n<!-- /atipspec:workspace -->\n"
        self.init()
        self.write("CLAUDE.md", left)
        self.assertIn("CLAUDE.md", self.disconnect("claude")["kept"])
        self.assertEqual(self.read("CLAUDE.md"), left)
        self.assertFalse((self.root / ".claude/settings.json").exists())
        self.assertFalse(record.exists())

    def test_a_server_table_the_person_edited_still_needs_them(self):
        self.init()
        self.write(".codex/config.toml", 'model = "x"\n')
        code, text = self.run_cli("connect", "codex")
        self.assertEqual(code, 0, text)
        edited = self.read(".codex/config.toml").replace('"mcp"]', '"mcp", "-v"]')
        self.write(".codex/config.toml", edited)
        self.assertIn(".codex/config.toml", self.refused("disconnect", "codex"))
        self.write(".codex/config.toml", 'model = "y"\n')
        self.assertEqual(self.disconnect("codex")["kept"], [])
        self.assertEqual(self.read(".codex/config.toml"), 'model = "y"\n')

    def test_an_agent_creates_no_workspace_inside_another_by_any_command(self):
        outer = self.root / "pay\x1b[2J"
        (outer / "api").mkdir(parents=True)
        with contextlib.chdir(outer):
            self.init()
        commands = (("workspace", "init"), ("workspace", "--root", "api", "init"), ("init", "--workspace"),
                    ("workspace", "init", "--shared", "s"), ("init",), ("init", "--guided"))
        for argv in commands:
            with self.subTest(argv=argv), patch.dict(os.environ, {"CLAUDECODE": "1"}):
                with contextlib.chdir(outer if "api" in argv else outer / "api"):
                    text = self.refused(*argv)
                self.assertIn("inside the AtipSpec workspace", text)
                self.assertNotIn("\x1b", text)
                self.assertFalse((outer / "api/.atipspec").exists())
        with contextlib.chdir(outer / "api"):
            code, text = self.run_cli("workspace", "status")
            self.assertIn("work from there", text)
            self.assertNotIn("workspace init", text)
            self.assertNotIn("\x1b", text)
            with patch("atipspec.harness.cli.agent_marker", return_value=None):
                code, text = self.run_cli("workspace", "init")
        self.assertEqual(code, 0, text)
        self.assertIn("Warning: this folder is inside the AtipSpec workspace", text)
        self.assertNotIn("\x1b", text)
        with patch.dict(os.environ, {"CLAUDECODE": "1"}), contextlib.chdir(outer / "api"):
            self.assertEqual(self.run_cli("workspace", "init")[0], 0)  # it is already there

    def off(self, text):
        self.assertNotIn("AtipSpec is ready", text)
        self.assertIn("turns hooks off", text)

    def test_hooks_turned_off_by_any_settings_file_are_said(self):
        home = Path(os.environ["HOME"])
        self.git(self.root)
        (self.root / "api").mkdir()
        cases = {"local": (self.root / "api/.claude/settings.local.json", "api"),
                 "git root": (self.root / ".claude/settings.local.json", "api"),
                 "user": (home / ".claude/settings.json", "api")}
        for label, (file, folder) in cases.items():
            with self.subTest(label):
                shutil.rmtree(self.root / "api")
                shutil.rmtree(self.root / ".claude", ignore_errors=True)
                (self.root / "api").mkdir()
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text('{"disableAllHooks": true}')
                with contextlib.chdir(self.root / folder):
                    text = self.init()
                    self.off(text)
                    self.assertIn("settings", text)
                    self.assertFalse((self.root / "api/.claude/settings.json").exists())
                    code, report = self.run_cli("doctor", "--probe", "--json")
                    self.assertEqual(json.loads(report)["providers"]["claude"]["states"]["hooks"], "UNAVAILABLE")
                self.assertEqual(file.read_text(), '{"disableAllHooks": true}')
                file.unlink()

    def test_the_codex_settings_of_the_user_are_read(self):
        config = Path(os.environ["HOME"]) / ".codex/config.toml"
        config.parent.mkdir()
        config.write_text("[features]\nhooks = false\n")
        self.off(self.init())
        self.assert_nothing_for("codex")
        self.write(".codex/config.toml", "[features]\nhooks = true\n")  # the project wins
        self.assertIn("AtipSpec is ready", self.init())

    def test_settings_that_cannot_be_read_are_said_not_guessed(self):
        user = Path(os.environ["HOME"]) / ".claude/settings.json"
        user.parent.mkdir()
        self.init()
        code, report = self.run_cli("doctor", "--probe", "--json")
        self.assertEqual(json.loads(report)["providers"]["claude"]["states"]["hooks"], "SUPPORTED")
        for label, arrange in {"broken": lambda: user.write_text("{ no"), "pipe": lambda: os.mkfifo(user)}.items():
            with self.subTest(label):
                user.unlink(missing_ok=True)
                arrange()
                text = self.init()
                self.assertNotIn("AtipSpec is ready", text)
                self.assertIn("unknown whether they act", text)
                self.assertIn(str(user), text)
                self.assertTrue((self.root / ".claude/settings.json").is_file())
                code, report = self.run_cli("doctor", "--probe", "--json")
                self.assertEqual(json.loads(report)["providers"]["claude"]["states"]["hooks"], "UNKNOWN")

    def test_installed_hooks_that_no_longer_act_are_not_called_ready(self):
        cases = {"disabled": lambda: self.write(".claude/settings.local.json", '{"disableAllHooks": true}'),
                 "old": lambda: (self.bin / "claude").write_text("#!/bin/sh\necho '1.0.0 (Claude Code)'\n", newline="\n"),
                 "silent": lambda: (self.bin / "claude").write_text("#!/bin/sh\nexit 1\n", newline="\n")}
        said = {"disabled": "installed but not acting", "old": "installed but not acting",
                "silent": "`claude --version` failed"}
        for label, arrange in cases.items():
            with self.subTest(label):
                self.clients("claude", "codex")
                (self.root / ".claude/settings.local.json").unlink(missing_ok=True)
                self.init()
                before = self.files()
                arrange()
                text = self.init()
                self.assertNotIn("AtipSpec is ready", text)
                self.assertIn(said[label], text)
                self.assertNotIn("nothing written", text)
                after = self.files()
                after.pop(".claude/settings.local.json", None)
                self.assertEqual(after, before)

    def test_with_nothing_installed_only_the_workspace_is_said(self):
        self.clients()
        text = self.init()
        self.assertNotIn("AtipSpec is ready", text)
        self.assertIn("Only the AtipSpec workspace was prepared", text)

    def test_a_link_in_the_name_of_the_folder_is_printed_clean(self):
        folder = self.root / "a\x1b[2J"
        folder.mkdir()
        with contextlib.chdir(folder):
            self.assertNotIn("\x1b", self.init())

    def test_a_kill_half_way_leaves_what_disconnect_removes(self):
        for stop in ("hooks.json", "CLAUDE.md", "SKILL.md"):
            with self.subTest(stop):
                for child in self.root.iterdir():
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                script = ("import os, signal, sys\n"
                          "from atipspec.cli import main\n"
                          "from atipspec.harness import integrations\n"
                          "real = integrations.atomic\n"
                          "def killed(path, data):\n"
                          "    real(path, data)\n"
                          f"    if path.name == {stop!r}:\n"
                          "        os.kill(os.getpid(), signal.SIGKILL)\n"
                          "integrations.atomic = killed\n"
                          "sys.exit(main(['init']))\n")
                done = subprocess.run([sys.executable, "-c", script], cwd=self.root, capture_output=True,
                                      env={**os.environ, "PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"})
                self.assertEqual(done.returncode, -9, done.stdout + done.stderr)
                self.disconnect("claude"), self.disconnect("codex")
                self.assertEqual({k: v for k, v in self.files().items() if v}, {})

    def test_a_program_of_the_repository_is_not_run_from_a_submodule_or_node_modules(self):
        mark = self.root.parent / "ran"
        for folder in ("bin", "node_modules/.bin"):
            (self.root / folder).mkdir(parents=True)
            for name, version in VERSIONS.items():
                (self.root / folder / name).write_text(f"#!/bin/sh\ntouch '{mark}'\necho '{version}'\n", newline="\n")
                (self.root / folder / name).chmod(0o755)
        (self.root / "sub").mkdir()
        for folder, git in (("bin", (self.root, self.root / "sub")), ("node_modules/.bin", ())):
            with self.subTest(folder):
                for one in git:
                    self.git(one)
                if not git:
                    remove_tree(self.root / ".git")
                    remove_tree(self.root / "sub/.git")
                path = os.pathsep.join([str(self.root / folder), "/usr/bin", "/bin"])
                with patch.dict(os.environ, {"PATH": path}), contextlib.chdir(self.root / "sub"):
                    self.init()
                self.assertFalse(mark.exists())

    def test_the_processes_are_listed_by_a_fixed_ps(self):
        from atipspec.harness import approvals

        mark = self.root.parent / "ran"
        (self.bin / "ps").write_text(f"#!/bin/sh\ntouch '{mark}'\n", newline="\n")
        (self.bin / "ps").chmod(0o755)
        self.assertTrue(approvals._processes())
        self.assertFalse(mark.exists())

    def test_the_settings_of_the_nearest_folder_win(self):
        """Claude Code: local at the Git root, local here, project here, user. Codex: from here up to the Git root, user."""
        self.git(self.root)
        api = self.root / "api"
        api.mkdir()
        off, on = {".json": '{"disableAllHooks": true}', ".toml": "[features]\nhooks = false\n"}, {
            ".json": '{"disableAllHooks": false}', ".toml": "[features]\nhooks = true\n"}
        home = Path(os.environ["HOME"])
        orders = {"claude": [self.root / ".claude/settings.local.json", api / ".claude/settings.local.json",
                             api / ".claude/settings.json", home / ".claude/settings.json"],
                  "codex": [api / ".codex/config.toml", self.root / ".codex/config.toml", home / ".codex/config.toml"]}
        for name, files in orders.items():
            self.clients(name)
            for at, file in enumerate(files):
                for first, rest, acts in ((off, on, False), (on, off, True)):
                    with self.subTest(file=str(file), acts=acts), contextlib.chdir(api):
                        for later in files[at:]:
                            later.parent.mkdir(parents=True, exist_ok=True)
                            later.write_text((first if later == file else rest)[later.suffix])
                        text = self.init()
                        self.assertEqual("AtipSpec is ready" in text, acts, text)
                        self.assertEqual(f"{file} turns hooks off" in text, not acts, text)
                        for later in files[at:]:
                            later.unlink()

    def test_settings_outside_the_repository_are_not_read(self):
        self.git(self.root)
        self.write(".claude/settings.local.json", '{"disableAllHooks": true}')
        self.write(".codex/config.toml", "[features]\nhooks = false\n")
        self.git(self.root / "sub")
        with contextlib.chdir(self.root / "sub"):
            self.assertIn("AtipSpec is ready", self.init())

    def test_a_worktree_answers_to_the_main_checkout(self):
        self.git(self.root)
        tree = self.root.parent / "tree"
        run = lambda *args: subprocess.run(["git", "-C", str(self.root), "-c", "user.name=x", "-c", "user.email=x@example.invalid",
                                            *args], capture_output=True, check=True)
        run("commit", "-q", "--allow-empty", "-m", "x"), run("worktree", "add", "-q", str(tree))
        with contextlib.chdir(tree):
            text = self.init()
            self.assertNotIn("AtipSpec is ready", text)  # Codex may read its hooks there
            self.assertIn(f"Codex: hooks installed, but it is unknown whether they act: check {self.root}/.codex/hooks.json", text)
            self.assertIn("Claude Code: hooks (not seen acting yet), ", text)
            self.write(".claude/settings.local.json", '{"disableAllHooks": true}')
            self.assertIn(f"{self.root}/.claude/settings.local.json turns hooks off", self.init())

    def test_other_marks_of_a_codex_project_are_not_guessed(self):
        config = Path(os.environ["HOME"]) / ".codex/config.toml"
        config.parent.mkdir()
        config.write_text('project_root_markers = [".hg"]\n')
        self.assertIn(f"it is unknown whether they act: check {config}", self.init())

        # Also when the project itself says that they are on: nothing tells whether that folder counts.
        config.write_text('project_root_markers = [".hg"]\n[features]\nhooks = false\n')
        self.write(".codex/config.toml", "[features]\nhooks = true\n")
        self.git(self.root)
        self.assertIn(f"it is unknown whether they act: check {config}", self.init())

    def test_a_guided_project_puts_its_block_back_with_connect(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.init()
        self.write("CLAUDE.md", "# Mine again\n")
        code, text = self.run_cli("disconnect", "claude", "--json")
        self.assertEqual(code, 1, text)
        self.assertIn("run `atipspec init` (in a guided project, `atipspec connect claude`) to put it back", text)

    def test_what_a_killed_run_left_half_written_goes_with_the_next(self):
        script = ("import os, signal\nfrom pathlib import Path\nfrom atipspec.harness import integrations as i\n"
                  "real = os.fsync\n"
                  "def fsync(handle):\n"
                  "    real(handle)\n"
                  "    if any(Path('.claude').glob('[.t]*')): os.kill(os.getpid(), signal.SIGKILL)\n"
                  "os.fsync = fsync\ni.setup_project(Path('.'))\n")
        done = subprocess.run([sys.executable, "-c", script], env={**os.environ, "PYTHONPATH": str(REPO)}, capture_output=True)
        self.assertEqual(done.returncode, -9, done.stderr)
        self.assertEqual(len(list((self.root / ".claude").iterdir())), 1)
        mine = self.write(".claude/tmpnotes", "mine")
        self.init()
        self.assertEqual(sorted(p.name for p in (self.root / ".claude").iterdir()), ["settings.json", "skills", "tmpnotes"])
        self.assertEqual(mine.read_text(), "mine")

    def test_the_last_line_end_of_a_json_stays_when_ours_goes(self):
        text = '{\n  "model": "opus"\n}\n'
        self.write(".claude/settings.json", text)
        self.init()
        now = self.read(".claude/settings.json")
        self.write(".claude/settings.json", now.replace("opus", "sonnet"))  # edited since
        code, said = self.run_cli("disconnect", "claude")
        self.assertEqual(code, 0, said)
        self.assertEqual(self.read(".claude/settings.json"), text.replace("opus", "sonnet"))

    def test_the_first_time_it_counts_the_specifications_that_the_code_left_behind(self):
        page = "---\ncapability: {0}\n---\n\n# {0}\n\n## Requirements\n\n### REQ-001: Do\n\n- AC-001: it works\n  - Code: {1}\n"
        for name, code in (("alive", "app.py"), ("old", "gone.py"), ("older", "gone2.py")):
            self.write(f".atipspec/specs/{name}.md", page.format(name, code))
        self.write("app.py", "x = 1\n")
        self.assertIn("\nSpecifications: 2 of 3 have no code or test that is still here. See which: atipspec workspace status\n", self.init())
        self.assertNotIn("Specifications:", self.init())  # once

    def test_nothing_is_said_of_specifications_when_there_are_none_left_behind(self):
        self.write(".atipspec/specs/alive.md", "---\ncapability: alive\n---\n\n# Alive\n\n## Requirements\n\n### REQ-001: Do\n\n- AC-001: it works\n  - Code: app.py\n")
        self.write("app.py", "x = 1\n")
        self.assertNotIn("Specifications:", self.init())

    def test_the_folder_and_the_name_a_person_gave_their_settings_count(self):
        own = self.root.parent / "own"
        own.mkdir()
        (own / "settings.json").write_text('{"disableAllHooks": true}')
        (own / "config.toml").write_text("[features]\ncodex_hooks = false\n")
        with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(own), "CODEX_HOME": str(own)}):
            text = self.init()
        for file in ("settings.json", "config.toml"):
            self.assertIn(f"{own / file} turns hooks off", text)
        self.assertEqual(self.files(), {})

    def test_a_repository_in_the_home_folder_does_not_own_what_is_in_it(self):
        home = Path(os.environ["HOME"])
        self.git(home)
        (home / ".claude").mkdir()
        (home / ".claude/settings.local.json").write_text('{"disableAllHooks": true}')
        shutil.copytree(self.bin, home / "bin")
        (home / "work").mkdir()
        with patch.dict(os.environ, {"PATH": os.pathsep.join([str(home / "bin"), "/usr/bin", "/bin"])}):
            with contextlib.chdir(home / "work"):
                self.assertIn("AtipSpec is ready", self.init())

    def test_an_agent_repeats_init_in_a_guided_project_inside_a_workspace(self):
        self.guided()
        (self.root / ".atipspec/workspace.json").unlink()  # as earlier versions left it
        with contextlib.chdir(self.root.parent):
            self.assertEqual(self.run_cli("init", "--workspace")[0], 0)
        with patch.dict(os.environ, {"CLAUDECODE": "1"}):
            self.init()
            for argv in (("init", "--workspace"), ("workspace", "init")):  # those would create one
                self.assertIn("inside the AtipSpec workspace", self.refused(*argv))
        self.assertFalse((self.root / ".atipspec/workspace.json").exists())

    def test_daily_then_guided_then_disconnect_gives_back_the_file(self):
        for mine, newline in (("# Mine", "\n"), ("# Mine\r\n- keep", "\r\n"), ("# Mine\n", "\n")):
            for added in ("", f"- later{newline}"):
                with self.subTest(mine=mine, added=added):
                    for child in self.root.iterdir():
                        shutil.rmtree(child) if child.is_dir() else child.unlink()
                    self.write("CLAUDE.md", mine)
                    self.init()
                    self.guided()
                    block = integrations.MCP_INSTRUCTIONS.replace("\n", newline)
                    self.assertTrue(self.read("CLAUDE.md").endswith(block))
                    self.write("CLAUDE.md", self.read("CLAUDE.md") + added)
                    self.disconnect("claude")
                    between = newline if added and not mine.endswith("\n") else ""
                    self.assertEqual(self.read("CLAUDE.md"), mine + between + added)

    def test_a_line_end_of_the_person_is_not_taken_for_ours(self):
        for mine, edited in (("# Mine\n", "# Mine\n{block}\n"), ("# Mine", "{block}# Abcd\n")):
            with self.subTest(edited):
                self.write("CLAUDE.md", mine)
                self.init()
                self.write("CLAUDE.md", edited.format(block=integrations.INSTRUCTIONS))
                self.disconnect("claude")
                self.assertEqual(self.read("CLAUDE.md"), edited.format(block=""))

    def killed(self, command, stop, program=None):
        """Runs a command that dies right after it wrote or removed the file ``stop``."""
        script = ("import os, signal, sys\n"
                  "from pathlib import Path\n"
                  "from atipspec.cli import main\n"
                  "def after(real):\n"
                  "    def call(path, *args, **named):\n"
                  "        real(path, *args, **named)\n"
                  f"        if str(path).endswith({stop!r}):\n"
                  "            os.kill(os.getpid(), signal.SIGKILL)\n"
                  "    return call\n"
                  "from atipspec.harness import integrations\n"
                  + (f"integrations.executable = lambda: {program!r}\n" if program else "") +
                  "integrations.atomic, Path.unlink = after(integrations.atomic), after(Path.unlink)\n"
                  f"sys.exit(main({command!r}))\n")
        done = subprocess.run([sys.executable, "-c", script], cwd=self.root, capture_output=True, check=False,
                              env={**os.environ, "PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.returncode, -9, done.stdout + done.stderr)

    def test_a_kill_half_way_through_an_upgrade_is_repaired_by_init(self):
        old = "/opt/tools/atipspec"
        mine = '{"model": "opus"}'
        for before in (None, mine):
            with self.subTest(before=before):
                for child in self.root.iterdir():
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
                if before:
                    self.write(".claude/settings.json", before)
                with patch.object(integrations, "portable_executable", return_value=old):
                    self.init()
                self.assertIn(old, self.read(".claude/settings.json"))
                self.killed(["init"], "integrations/claude.json", old)
                self.assertIn(old, self.read(".claude/settings.json"))
                with patch.object(integrations, "executable", return_value=old):
                    self.init()
                self.assertNotIn(old, self.read(".claude/settings.json"))
                self.assertIn("atipspec hook claude", self.read(".claude/settings.json"))
                self.disconnect("claude")
                self.assertEqual((self.root / ".claude/settings.json").exists(), bool(before))
                if before:
                    self.assertEqual(self.settings(), json.loads(mine))

    def test_a_kill_half_way_through_disconnect_is_finished_by_another(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.init()
        self.killed(["disconnect", "claude"], ".claude/settings.json")
        self.assertTrue((self.root / ".atipspec/state/integrations/claude.json").is_file())
        self.disconnect("claude")
        self.assertEqual(self.read("CLAUDE.md"), "# Mine\n")
        self.assertFalse((self.root / SKILLS["claude"]).exists())

    def test_edited_rules_are_kept_and_named(self):
        self.init()
        edited = self.read(".codex/rules/atipspec.rules").replace('"prompt"', '"allow"', 1)
        self.write(".codex/rules/atipspec.rules", edited)
        self.assertIn(".codex/rules/atipspec.rules", self.disconnect("codex")["kept"])
        self.assertEqual(self.read(".codex/rules/atipspec.rules"), edited)

    def test_guided_keeps_the_line_ends_of_the_file(self):
        self.init()
        for name in ("CLAUDE.md", SKILLS["claude"]):
            self.write(name, self.read(name).replace("\n", "\r\n"))
        self.guided()
        self.assertEqual(self.read("CLAUDE.md"), integrations.MCP_INSTRUCTIONS.replace("\n", "\r\n"))
        self.assertFalse((self.root / SKILLS["claude"]).exists())


if __name__ == "__main__":
    unittest.main()
