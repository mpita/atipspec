"""A project is brought up to date in any clone, with one command, and what a person wrote stays. The clients are simulated."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atipspec import __version__
from atipspec.harness import integrations, pieces, records
from atipspec.harness.clients import CLIENTS
from tests import test_setup
from tests.test_change_of_mind import Conversation
from tests.test_first_real_run import CLAUDE, CODEX
from tests.test_setup import SKILLS

BLOCK, SKILL = "Words of an earlier version.\n", "---\nname: atipspec-work\ndescription: earlier\n---\n\nDo it.\n"


def earlier(version="0.9.0"):
    """The texts that another version writes."""
    with patch.object(pieces, "__version__", version):
        return pieces.signed("workspace", BLOCK), pieces.signed("skill", SKILL), pieces.signed("rules", "prefix_rule()\n")


class Teams(test_setup.Setup):
    def another(self, version="0.9.0"):
        """The project as another version sets it up."""
        block, skill, rules = earlier(version)
        with patch.object(integrations, "INSTRUCTIONS", block), patch.object(integrations, "daily_skill", return_value=skill), \
                patch.object(CLIENTS["codex"], "rules", rules):
            return self.init()

    def clone(self):
        """What a teammate gets: what Git keeps, without the record of who wrote it."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve() / "clone"
        shutil.copytree(self.root, root, ignore=shutil.ignore_patterns("state", "state.db*", "index.db*", "tmp"), dirs_exist_ok=True)
        return root

    def at(self, root, work):
        mine, self.root = self.root, root
        try:
            with patch("os.getcwd", return_value=str(root)), patch.object(Path, "cwd", return_value=root):
                return work()
        finally:
            self.root = mine

    def texts(self, root):
        return {str(p.relative_to(root)): p.read_text(encoding="utf-8") for p in sorted(root.rglob("*")) if p.is_file()
                and not {"state", "tmp"} & set(p.relative_to(root).parts) and not p.name.startswith(("state.db", "index.db"))}

    def test_a_clone_and_the_original_end_the_same(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.another()
        self.write("CLAUDE.md", self.read("CLAUDE.md") + "\nAlso mine.\n")
        other = self.clone()
        self.init()
        said = self.at(other, self.init)
        self.assertNotIn("not from AtipSpec", said)
        self.assertEqual(self.texts(other), self.texts(self.root))
        for kept in ("# Mine\n", "\nAlso mine.\n"):
            self.assertIn(kept, self.read("CLAUDE.md"))
        self.assertIn(integrations.INSTRUCTIONS, self.read("CLAUDE.md"))
        self.assertEqual(self.read(SKILLS["claude"]), integrations.daily_skill())
        self.assertEqual(self.read(".codex/rules/atipspec.rules"), CLIENTS["codex"].rules)

    def test_what_a_person_edited_stays_and_is_named(self):
        self.another()
        for file, words in ((SKILLS["claude"], "Do it."), ("AGENTS.md", "Words of")):
            self.write(file, self.read(file).replace(words, "In my words"))
        said = self.at(other := self.clone(), self.init)
        for file in (SKILLS["claude"], "AGENTS.md"):
            self.assertIn("In my words", (other / file).read_text(encoding="utf-8"))
            self.assertIn(f"{file} is not as AtipSpec writes it: kept, review it.", said)

    def test_to_update_the_program_changes_no_file_for_that_alone(self):
        self.init()
        before = self.texts(self.root)
        with patch.object(pieces, "__version__", "99.0.0"):
            block, skill = pieces.signed("workspace", pieces.found(integrations.INSTRUCTIONS, "workspace")[0][2]), integrations.daily_skill()
            with patch.object(integrations, "INSTRUCTIONS", block), patch.object(integrations, "daily_skill", return_value=skill):
                self.assertIn("Nothing changed", self.init())
        self.assertEqual(self.texts(self.root), before)

    def test_what_a_later_version_wrote_is_not_taken_back(self):
        self.another("99.1.0")
        before = self.texts(self.root)
        said = self.init()
        self.assertEqual(self.texts(self.root), before)
        self.assertIn(f"written by AtipSpec 99.1.0, later than this one ({__version__})", said)
        self.assertRegex(said, r'uv tool install --upgrade "atipspec\S*==99\.1\.0"')

    def test_a_clone_can_be_disconnected(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.write(".claude/settings.json", '{"model": "opus"}')
        self.init()
        other = self.clone()
        self.at(other, lambda: self.disconnect("claude"))
        self.assertEqual((other / "CLAUDE.md").read_text(encoding="utf-8"), "# Mine\n")
        self.assertNotIn("atipspec", (other / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertFalse((other / SKILLS["claude"]).exists())

    def left(self, root, name):
        """What `disconnect` says in a clone, and the files that still have something of AtipSpec."""
        code, said = self.at(root, lambda: self.run_cli("disconnect", name, "--json"))
        client = CLIENTS[name]
        files = [f for f in (client.mcp_file, client.hooks_file, client.instruction_file, client.skill_file, client.rules_file) if f]
        return code, json.loads(said), [f for f in files if (root / f).is_file() and "atipspec" in (root / f).read_text(encoding="utf-8")]

    def test_a_clone_loses_the_server_of_connect_too(self):
        self.write(".mcp.json", '{\n  "mcpServers": {\n    "other": {"command": "x"}\n  }\n}\n')
        self.init()
        for name in CLIENTS:
            self.assertEqual(self.run_cli("connect", name)[0], 0)
        other = self.clone()
        for name in CLIENTS:
            self.assertIn("atipspec", (other / CLIENTS[name].mcp_file).read_text(encoding="utf-8"))
            code, said, files = self.left(other, name)
            self.assertEqual((code, said["kept"], files), (0, [], []))
        self.assertEqual(json.loads((other / ".mcp.json").read_text(encoding="utf-8")), {"mcpServers": {"other": {"command": "x"}}})

    def test_the_hooks_of_the_program_of_a_teammate_go_too(self):
        """They stop every tool where that program is not, and nothing said that they stayed."""
        self.init()
        for name in CLIENTS:
            path = self.root / CLIENTS[name].hooks_file
            path.write_text(path.read_text(encoding="utf-8").replace('"atipspec hook', '"/Users/ana/.local/bin/atipspec hook'), encoding="utf-8")
            self.assertIn("/Users/ana", path.read_text(encoding="utf-8"))
        other = self.clone()
        for name in CLIENTS:
            code, said, files = self.left(other, name)
            self.assertEqual((code, said["kept"], files), (0, [], []))
            self.assertEqual("still denies reading" in str(said["limitations"]), name == "claude")

    def test_what_stays_in_a_clone_is_said(self):
        self.write("CLAUDE.md", "# Mine\n")
        self.init()
        self.write("CLAUDE.md", self.read("CLAUDE.md").replace("Never answer for them.", "Never answer for them. And mine."))
        settings = self.root / ".claude/settings.json"
        settings.write_text(settings.read_text(encoding="utf-8").replace('"timeout": 30', '"timeout": 31', 1), encoding="utf-8")
        code, said, files = self.left(self.clone(), "claude")
        self.assertEqual((code, sorted(said["kept"])), (0, sorted(files)))
        self.assertEqual(sorted(files), [".claude/settings.json", "CLAUDE.md"])

    def test_two_blocks_are_one_again(self):
        """As a merge can leave them: `init` said that all was ready and left the old one."""
        self.another()
        old = self.read("CLAUDE.md")
        for text in (f"# Mine\n{old}\nbetween\n{integrations.INSTRUCTIONS}\nafter\n", f"# Mine\n{integrations.INSTRUCTIONS}\nbetween\n{old}\nafter\n"):
            self.write("CLAUDE.md", text)
            self.init()
            now = self.read("CLAUDE.md")
            self.assertEqual((now.count("<!-- atipspec:workspace"), now.count(integrations.INSTRUCTIONS), old in now), (1, 1, False))
            self.init()
            self.assertEqual(self.read("CLAUDE.md"), now)
            self.disconnect("claude")
            self.assertNotIn("atipspec", self.read("CLAUDE.md"))
            for word in ("# Mine", "between", "after"):
                self.assertIn(word, self.read("CLAUDE.md"))
            self.init()

    def test_the_diagnosis_tells_it(self):
        self.another()
        self.assertEqual(json.loads(self.run_cli("doctor", "--json")[1])["project_files"]["earlier"],
                         sorted(["CLAUDE.md", "AGENTS.md", *SKILLS.values(), ".codex/rules/atipspec.rules"]))
        self.init()
        self.assertEqual(json.loads(self.run_cli("doctor", "--json")[1])["project_files"], {"earlier": [], "later": None})


for inherited in [name for name in dir(test_setup.Setup) if name.startswith("test_")]:
    setattr(Teams, inherited, None)


class Pieces(unittest.TestCase):
    def test_only_what_nobody_edited_is_ours(self):
        for kind, text in zip(("workspace", "skill", "rules"), earlier(), strict=True):
            with self.subTest(kind):
                (whole, version, _), = pieces.found(text, kind)
                self.assertEqual((whole, version), (text, "0.9.0"))
                self.assertEqual(len(pieces.found(text.replace("\n", "\r\n"), kind)), 1)  # as Git may leave it
                self.assertEqual(pieces.found(text.replace("i", "o"), kind), [])
                self.assertEqual(pieces.found("", kind), [])

    def test_what_the_candidates_wrote_is_known(self):
        self.assertEqual(len(pieces.UNSIGNED), 7)
        self.assertEqual(pieces.found("<!-- atipspec:workspace -->\nanything\n<!-- /atipspec:workspace -->\n", "workspace"), [])

    def test_the_order_of_versions(self):
        listed = ["0.3.1", "0.5.0rc1", "0.5.0rc3", "0.5.0", "1.0.0rc1", "1.0.0rc10", "1.0.0", "1.0.1", "1.10.0"]
        self.assertEqual(sorted(reversed(listed), key=pieces.order), listed)


class InTheChat(Conversation):
    """The person hears of it once in a session, from their assistant, and one command does it."""

    def older(self, version="0.9.0"):
        self.write("CLAUDE.md", earlier(version)[0])
        self.write("AGENTS.md", earlier(version)[0])

    def test_the_assistant_tells_it_when_a_session_starts_and_not_again(self):
        for at, file in ((CLAUDE, "CLAUDE.md"), (CODEX, "AGENTS.md")):
            with self.subTest(at[1]):
                self.setUp()
                self.assertNotIn("earlier AtipSpec", str(self.hook("SessionStart", *at, source="startup")))
                self.older()
                said = self.hook("SessionStart", *at, source="startup")
                self.assertIn(f"instructions of an earlier AtipSpec ({file})", str(said))
                self.assertIn("run exactly: atipspec init", str(said))
                self.assertNotIn("systemMessage", said)
                self.assertNotIn("earlier AtipSpec", str(self.prompt("Change something", *at)))
        self.assertIsNone(self.do("atipspec init"))

    def test_with_a_later_one_it_is_the_program_that_has_to_be_updated(self):
        self.older("99.1.0")
        said = str(self.hook("SessionStart", *CLAUDE, source="startup"))
        self.assertIn("with AtipSpec 99.1.0", said)
        self.assertIn(pieces.update("99.1.0"), said)


class WrittenByALaterVersion(Conversation):
    def test_a_setting_that_this_one_does_not_know_says_what_to_do(self):
        path = self.root / ".atipspec/workspace.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "future": 1}), encoding="utf-8")
        call = {"tool_name": "Edit", "tool_input": {"file_path": "a.py", "new_string": "x"}, "tool_use_id": "1"}
        code, said = self.cli_as(["tasks"], person=True)
        self.assertEqual(code, 1)
        for text in (said,):
            self.assertIn("future", text)
            self.assertIn(f"a later AtipSpec than this one ({__version__})", text)
            self.assertIn(pieces.update(), text)
        self.assertTrue(call)

    def test_a_rule_of_the_memory_too(self):
        self.committed(".atipspec/memory/r.json", json.dumps({"id": "r", "kind": "policy", "state": "current", "text": "t", "scope": "workspace",
                                                              "rules": [{"level": "HIGH", "later": "x"}]}))
        self.assertIn("a later AtipSpec than this one", str(self.command("index")["issues"]))

    def test_each_record_says_which_version_made_it(self):
        self.prompt("Change something")
        self.assertIsNone(self.edit("notes.txt", "x\n"))
        self.agent("finish")
        task = self.command("show", key=self.key())
        self.assertEqual(self.command("evidence", key=task["evidence"])["atipspec"], __version__)
        with patch.object(records, "__version__", "0.5.0"):
            self.assertEqual(records.unseal(self.ws, "evidence", task["evidence"])["atipspec"], __version__)


if __name__ == "__main__":
    unittest.main()
