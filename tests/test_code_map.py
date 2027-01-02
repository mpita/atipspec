"""The code map an agent reads instead of the files: where a symbol is, who uses it and how to test."""

from __future__ import annotations

import contextlib
import gc
import io
import json
import time
import unittest
import weakref
from pathlib import Path
from unittest.mock import Mock, patch

from atipspec.cli import main
from atipspec.errors import AtipSpecError
from atipspec.harness import graph, mcp, render
from atipspec.harness.extract import openapi_document
from atipspec.harness.hooks import handle_hook
from atipspec.harness.store import connect, put, transaction
from tests.test_stabilization import Outside
from tests.test_workspace import Fixture

EFFECTS = "def classify(command):\n    return command\n\n\ndef tool(args):\n    return classify(args)\n"
HOOKS = "from pkg.effects import tool\n\n\ndef on_event(event):\n    from pkg.effects import classify\n    return classify(tool(event))\n"


class CodeMap(Outside, Fixture):
    def project(self):
        self.write("pkg/effects.py", EFFECTS)
        self.write("pkg/hooks.py", HOOKS)
        self.write("tests/test_effects.py", "from pkg.effects import classify\n\ndef test_classify():\n    classify('x')\n")

    def run_cli(self, *argv, code=0, cwd=None):
        out, err = io.StringIO(), io.StringIO()
        command, *rest = argv
        root = [] if cwd else ["--root", str(self.root)]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                contextlib.chdir(cwd or self.root):
            found = main([command, *root, *rest])
        self.assertEqual(found, code, out.getvalue() + err.getvalue())
        return out.getvalue() + err.getvalue()

    def test_search_gives_the_line_and_who_uses_it(self):
        self.project()
        text = self.run_cli("search", "classify")
        self.assertIn("pkg/effects.py:1-2", text)
        self.assertIn("used by", text)
        self.assertIn("pkg/effects.py:6  tool", text)
        self.assertIn("pkg/hooks.py:6  on_event", text)  # imported inside the function
        self.assertIn("tests/test_effects.py", text)
        self.assertLessEqual(len(text), 1500)

    def test_json_keeps_every_field_and_adds_the_new_ones(self):
        self.project()
        hit = json.loads(self.run_cli("search", "classify", "--json"))[0]
        self.assertLessEqual({"id", "kind", "title", "state", "scope", "owner", "excerpt"}, set(hit))
        self.assertEqual((hit["path"], hit["line"], hit["end"]), ("pkg/effects.py", 1, 2))
        self.assertIn("on_event", {u["symbol"] for u in hit["used_by"]})
        self.assertEqual({u["by"] for u in hit["used_by"]}, {"link"})
        over_mcp = mcp.call(self.root, "search", {"query": "classify"})[0]
        self.assertEqual(over_mcp, hit)
        self.assertIsInstance(self.cli("search", "classify"), list)  # `workspace search` keeps printing JSON

    def test_the_same_name_in_two_files_keeps_each_one_its_users(self):
        self.write("a/x.py", "def run():\n    return 1\n")
        self.write("b/x.py", "def run():\n    return 2\n")
        self.write("one.py", "from a.x import run\n\ndef first():\n    return run()\n")
        self.write("two.py", "from b.x import run\n\ndef second():\n    return run()\n")
        hits = {h["path"]: h for h in json.loads(self.run_cli("search", "run", "--json")) if "used_by" in h}
        self.assertEqual({u["path"] for u in hits["a/x.py"]["used_by"]}, {"one.py"})
        self.assertEqual({u["path"] for u in hits["b/x.py"]["used_by"]}, {"two.py"})

    def test_what_only_matches_by_name_says_so(self):
        self.write("budget.py", "class Budget:\n    def reserve(self, text):\n        return text\n")
        self.write("use.py", "def go(meter):\n    return meter.reserve('a')\n")
        self.write("src/lib/money.py", "def money():\n    return 1\n")
        self.write("app.py", "from lib.money import money\n")
        self.write("src/lib/logging.py", "def setup():\n    return 1\n")
        self.write("run.py", "import logging\n")  # the standard library, not that file
        self.assertNotIn("run.py", self.run_cli("impact", "src/lib/logging.py"))
        text = self.run_cli("search", "reserve")
        self.assertIn("by name", text)
        self.assertIn("use.py:2", text)
        (user,) = [h for h in json.loads(self.run_cli("search", "money", "--json")) if "used_by" in h][0]["used_by"]
        self.assertEqual((user["path"], user["by"]), ("app.py", "name"))

    def test_a_symbol_that_moves_and_a_file_that_goes_away(self):
        self.project()
        self.run_cli("search", "classify")
        self.write("pkg/effects.py", "# moved\n\n\n" + EFFECTS)
        self.assertIn("pkg/effects.py:4-5", self.run_cli("search", "classify"))
        (self.root / "pkg/effects.py").rename(self.root / "pkg/policy.py")
        self.assertIn("pkg/policy.py:4-5", self.run_cli("search", "classify"))
        gone = self.run_cli("impact", "pkg/effects.py")
        self.assertIn("not in the index", gone.lower())
        self.assertIn("pkg/hooks.py", gone)  # who still imports what went away
        (self.root / "pkg/policy.py").unlink()
        self.assertIn('No definition named "classify_gone"', self.run_cli("search", "classify_gone"))

    def test_a_missing_symbol_and_a_file_that_does_not_parse_are_said(self):
        self.write("broken.py", "def nope(:\n")
        text = self.run_cli("search", "nope_at_all")
        self.assertIn('No match for "nope_at_all"', text)
        self.assertIn("broken.py", text)
        self.assertIn("could not be analysed", text)

    def test_javascript_typescript_and_openapi_symbols_have_lines(self):
        self.write("web/price.ts", "// prices\n\nexport function total(xs) {\n  return xs.length\n}\n\nexport const tax = 1;\n")
        self.write("web/cart.ts", "import { total } from './price'\nexport const view = () => total([1])\n")
        self.write("api/openapi.json", json.dumps({"openapi": "3.1.0", "info": {"title": "a", "version": "1"}, "paths": {
            "/roles": {"get": {"operationId": "getRoles", "responses": {}}}}}, indent=1))
        text = self.run_cli("search", "total")
        self.assertIn("web/price.ts:3-5", text)
        self.assertIn("web/cart.ts:2", text)
        self.assertIn("web/price.ts:7-7", self.run_cli("search", "tax"))
        line = next(n for n, t in enumerate((self.root / "api/openapi.json").read_text().splitlines(), 1) if "getRoles" in t)
        self.assertIn(f"api/openapi.json:{line}", self.run_cli("search", "getRoles"))

    def test_impact_takes_a_plain_path_and_gives_users_and_tests(self):
        self.project()
        text = self.run_cli("impact", "pkg/effects.py")
        self.assertIn("pkg/hooks.py", text)
        self.assertIn("Tests", text)
        self.assertIn("tests/test_effects.py", text)
        self.assertLessEqual(len(text), 1500)
        self.assertEqual(self.run_cli("impact", "file:root:pkg/effects.py"), text)
        self.assertIn("pkg/hooks.py", self.run_cli("impact", "effects.py", cwd=self.root / "pkg"))
        data = json.loads(self.run_cli("impact", "pkg/effects.py", "--json"))
        self.assertLessEqual({"nodes", "edges", "unresolved", "cycles", "truncated", "depth", "users", "tests"}, set(data))
        graph = json.loads(self.run_cli("graph", "pkg/effects.py", "--direction", "in"))
        self.assertEqual(graph, data)
        self.assertEqual(mcp.call(self.root, "graph", {"start": "pkg/effects.py", "direction": "in"}), data)
        with self.assertRaises(AssertionError):  # outgoing edges are not a list of users
            self.assertIn("users", json.loads(self.run_cli("graph", "pkg/effects.py")))

    def test_several_repositories_paths_with_spaces_and_ambiguity(self):
        for name in ("api", "web"):
            self.write(f"{name}/shared/util.py", "def helper():\n    return 1\n")
            self.register(name)
        self.write("api/my docs/x y.py", "def spaced():\n    return 1\n")
        self.write("api/main.py", "from shared.util import helper\n\ndef go():\n    return helper()\n")
        self.assertIn("api/my docs/x y.py:1-2", self.run_cli("search", "spaced"))
        self.assertIn("api/my docs/x y.py", self.run_cli("impact", "api/my docs/x y.py"))
        self.assertIn("api/main.py", self.run_cli("impact", "api/shared/util.py"))
        self.assertIn("api/main.py", self.run_cli("impact", "shared/util.py", cwd=self.root / "api"))
        text = self.run_cli("impact", "shared/util.py", code=1)
        self.assertIn("file:api:shared/util.py", text)
        self.assertIn("file:web:shared/util.py", text)

    def test_a_long_answer_is_cut_and_says_how_many_are_left(self):
        self.write("core.py", "def core():\n    return 1\n")
        for n in range(80):
            self.write(f"callers/module_number_{n:02}.py", "from core import core\n\ndef go():\n    return core()\n")
        for argv in (("search", "core"), ("impact", "core.py")):
            text = self.run_cli(*argv)
            self.assertLessEqual(len(text), 1500, text)
            self.assertRegex(text, r"\+\d+ more")
            self.assertIn("--json", text)
        data = json.loads(self.run_cli("impact", "core.py", "--json"))
        self.assertEqual(len({u["path"] for u in data["users"]}), 80)

    def test_many_definitions_of_one_name_are_all_listed_with_their_uses_counted(self):
        for n in range(8):
            self.write(f"part{n}.py", "class Part:\n    def setup(self):\n        return 1\n")
        text = self.run_cli("search", "setup")
        self.assertIn("8 definitions", text)
        for n in range(8):
            self.assertIn(f"part{n}.py:2-3", text)
        self.assertLessEqual(len(text), 1500)

    def test_an_index_of_an_earlier_version_updates_itself(self):
        self.project()
        self.command("index")
        self.command("begin", goal="Keep me", files=["file:root:pkg/effects.py"], client="claude", session="s1")
        def kept():
            return [(t["id"], t["status"], t["files"]) for t in self.command("tasks")]

        before = kept()
        with connect(self.ws) as db, transaction(db, write=True):
            db.execute("UPDATE nodes SET payload='null' WHERE kind!='file'")
            put(db, "format", "of another version")
        self.assertIn("pkg/effects.py:1-2", self.run_cli("search", "classify"))
        self.assertEqual(kept(), before)

    def greeting(self, session="s1"):
        reply = handle_hook(self.ws, "claude", {"session_id": session, "hook_event_name": "SessionStart",
                                                 "cwd": str(self.root)})
        return reply["hookSpecificOutput"]["additionalContext"]

    def test_a_session_starts_with_a_short_map(self):
        self.project()
        self.write("pyproject.toml", '[project]\nname = "x"\n[project.scripts]\ndemo = "pkg.hooks:on_event"\n')
        self.write("scripts/run_tests.py", "print()\n")
        self.write("secrets.py", "TOKEN = 'hunter2hunter2'\n")
        self.write("package.json", '{"scripts": {"test": "API_KEY=hunter2hunter2 jest"}, "main": "web/index.js"}')
        self.entity("rule", "constraint", text="Always keep audit logs")
        text = self.greeting()
        for part in ("pkg/", "tests/", "demo", "python3 scripts/run_tests.py", "npm test", "atipspec search",
                     "atipspec impact", "Always keep audit logs"):
            self.assertIn(part, text)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("secrets", text)
        self.assertLessEqual(len(text[text.index("Project map"):]), 1500)
        again = handle_hook(self.ws, "claude", {"session_id": "s1", "hook_event_name": "UserPromptSubmit",
                                                "cwd": str(self.root), "prompt": "classify the command", "prompt_id": "p"})
        self.assertNotIn("Project map", json.dumps(again))

    def test_a_large_map_counts_what_it_leaves_out(self):
        for n in range(90):
            self.write(f"a_rather_long_folder_name_{n:02}/module.py", "x = 1\n")
        text = self.greeting()
        self.assertLessEqual(len(text[text.index("Project map"):]), 1500)
        self.assertRegex(text, r"\+\d+ more folders")
        self.assertIn("atipspec graph repo:root --relation contains", text)

    def test_an_ambiguous_identifier_never_guesses(self):
        with self.assertRaises(AtipSpecError):
            self.write("a.py")
            self.write("sub/a.py")
            self.command("graph", start="a.py", cwd=str(self.root / "sub"))


class EveryUse(Outside, Fixture):
    """What the list gives as sure is true, what is doubtful says `by name`, and what is cut is counted."""

    run_cli = CodeMap.run_cli

    def users(self, name, *argv):
        hits = json.loads(self.run_cli("search", name, "--json", *argv))
        (hit,) = [h for h in hits if "used_by" in h]
        return {u["path"]: u for u in hit["used_by"]}

    def package(self):
        self.write("pkg/__init__.py", "from .core import helper, other as renamed\n")
        self.write("pkg/core.py", "def helper():\n    return 1\n\n\ndef other():\n    return 2\n\n\n"
                   "def registered():\n    return 3\n\n\nHANDLERS = {'a': registered}\n\n\n"
                   "def deco(f):\n    return f\n\n\n@deco\ndef wrapped():\n    return 4\n")
        self.write("by_package.py", "from pkg import helper\n\nhelper()\n")
        self.write("by_module.py", "import pkg.core\n\npkg.core.helper()\n")
        self.write("by_star.py", "from pkg.core import *\n\nhelper()\n")
        self.write("by_attribute.py", "import pkg\n\npkg.helper()\n")
        self.write("by_alias.py", "from pkg import renamed\n\nrenamed()\n")

    def test_every_use_of_a_reexported_name_is_listed(self):
        self.package()
        callers = {"by_package.py", "by_module.py", "by_star.py", "by_attribute.py"}
        found = self.users("helper")
        self.assertLessEqual(callers | {"pkg/__init__.py"}, set(found))
        self.assertEqual({found[path]["line"] for path in callers}, {3})
        self.assertEqual({found[path]["how"] for path in callers}, {"calls"})
        self.assertEqual(found["pkg/__init__.py"]["how"], "imports")
        self.assertEqual(self.users("other")["by_alias.py"]["uses"], "renamed")
        data = json.loads(self.run_cli("impact", "pkg/core.py", "--json"))
        self.assertLessEqual(callers | {"by_alias.py", "pkg/__init__.py"}, {u["path"] for u in data["users"]})
        self.assertEqual(self.users("registered")["pkg/core.py"]["line"], 13)
        self.assertEqual(self.users("deco")["pkg/core.py"]["line"], 20)

    def test_a_module_that_another_hands_on_is_all_of_it(self):
        self.write("pkg/__init__.py")
        self.write("pkg/core.py", "def helper():\n    return 1\n")
        self.write("middle.py", "from pkg import core\n")
        self.write("z_user.py", "from middle import core\n\nhold(core.helper)\n")
        self.write("a_word.py", "helper = 1\n")
        self.write("a_mention.py", "x.helper\n")
        (hit,) = [hit for hit in json.loads(self.run_cli("search", "helper", "--json")) if "used_by" in hit]
        self.assertEqual([user["path"] for user in hit["used_by"]], ["z_user.py", "a_mention.py", "a_word.py"])  # who gets to it by its imports goes first

    def test_a_star_reexport_and_a_submodule_named_from_its_package_are_followed(self):
        self.write("pkg/__init__.py", "from .core import *\n")
        self.write("pkg/core.py", "def helper():\n    return 1\n")
        self.write("star.py", "from pkg import helper\n\nhelper()\n")
        self.write("sub.py", "from pkg import core\n\ncore.helper()\n")
        data = json.loads(self.run_cli("impact", "pkg/core.py", "--json"))
        self.assertLessEqual({"star.py", "sub.py"}, {u["path"] for u in data["users"]})

    def test_a_javascript_require_that_takes_names_is_a_use(self):
        self.write("lib.js", "export function greet() {}\n")
        self.write("app.js", "const {greet} = require('./lib')\ngreet()\n")
        self.assertEqual((self.users("greet")["app.js"]["line"], self.users("greet")["app.js"]["by"]), (2, "link"))

    def test_importers_come_first_and_another_binding_of_the_name_is_not_mixed_in(self):
        self.write("z/core.py", "def helper():\n    return 1\n")
        self.write("y/core.py", "def helper():\n    return 1\n")
        self.write("a_mention.py", "x.helper\n")
        self.write("b_other.py", "from y.core import helper\n\nhelper()\n")
        self.write("z_user.py", "from z import core\n\ncore.helper\n")
        hit = next(h for h in json.loads(self.run_cli("search", "helper", "--json")) if h.get("path") == "z/core.py")
        self.assertEqual([u["path"] for u in hit["used_by"]], ["z_user.py", "a_mention.py"])

    def test_a_comment_is_not_a_use(self):
        self.write("core.py", "def helper():\n    return 1\n")
        self.write("note.py", "import core\n# from core import helper\n")
        self.write("note.js", "// helper()\n/* helper */\n/* helper\n")
        self.write("note.md", "helper\n")
        self.assertEqual(self.users("helper"), {})

    def test_code_that_looks_like_a_comment_is_still_listed(self):
        self.write("core.py", "def helper():\n    return 1\n")
        self.write("page.py", 'PAGE = f"""\n# {helper()}\n"""\n')
        self.write("sum.js", "const n = 2\n  * helper()\n")
        self.write("noted.js", "/* why */ helper()\n")
        self.assertEqual(set(self.users("helper")), {"page.py", "sum.js", "noted.js"})

    def test_an_import_inside_a_function_names_only_that_function(self):
        self.write("a.py", "def run():\n    return 1\n")
        self.write("b.py", "def run():\n    return 2\n")
        self.write("use.py", "def one():\n    from a import run\n    return run()\n\n\n"
                   "def two():\n    from b import run\n    return run()\n\n\ndef three(run):\n    return run()\n")
        hits = {h["path"]: h for h in json.loads(self.run_cli("search", "run", "--json")) if "used_by" in h}
        for path, caller in (("a.py", "one"), ("b.py", "two")):
            self.assertEqual([u["symbol"] for u in hits[path]["used_by"] if u["by"] == "link"], [caller])

    def test_the_last_definition_wins_and_the_other_lines_are_said(self):
        self.write("m.py", "from typing import overload\n\n\n@overload\ndef pick(a: int): ...\n\n\n"
                   "def pick(a):\n    return a\n\n\ndef dup():\n    return 1\n\n\ndef dup():\n    return 2\n\n\n"
                   "class C:\n    @property\n    def v(self):\n        return 1\n\n"
                   "    @v.setter\n    def v(self, x):\n        pass\n")
        self.write("w.ts", "export function f(a: string): void;\nexport function f(a) {\n  return a\n}\n")
        self.assertIn("m.py:8-9 (also at 5)", self.run_cli("search", "pick"))
        self.assertIn("m.py:16-17 (also at 12)", self.run_cli("search", "dup"))
        self.assertIn("m.py:26-27 (also at 22)", self.run_cli("search", "C.v"))
        self.assertIn("w.ts:2-4 (also at 1)", self.run_cli("search", "f"))
        self.assertEqual(self.users("dup"), {})  # its other definition is not a use

    def test_javascript_ranges_with_the_brace_on_its_own_line_and_long_templates(self):
        self.write("a.ts", "function allman()\n{\n  return 1\n}\n\nconst page = `\n<p>\n</p>\n`;\n\nconst z = 1;\n")
        self.assertIn("a.ts:1-4", self.run_cli("search", "allman"))
        self.assertIn("a.ts:6-9", self.run_cli("search", "page"))

    def test_impact_says_only_tests_and_a_symbol_that_is_not_there(self):
        self.write("core.py", "def core():\n    return 1\n")
        self.write("tests/test_core.py", "from core import core\n\ndef test_core():\n    core()\n")
        self.assertIn("Used by: only tests", self.run_cli("impact", "core.py"))
        text = self.run_cli("impact", "core.py#nothing")
        self.assertIn("no symbol nothing in this file", text)
        self.assertNotIn("not in the index", text)

    def test_retired_knowledge_is_a_use_only_with_history(self):
        self.write("core.py", "def core():\n    return 1\n")
        self.entity("old", "constraint", state="superseded", text="Old rule",
                    links=[{"type": "affects", "to": "file:root:core.py#core"}])
        self.assertEqual(self.users("core"), {})
        self.assertEqual({u["symbol"] for u in self.users("core", "--history").values()}, {"old"})

    def test_impact_walks_further_when_asked(self):
        self.write("c.py", "def c():\n    return 1\n")
        self.write("b.py", "from c import c\n\ndef b():\n    return c()\n")
        self.write("a.py", "from b import b\n\ndef a():\n    return b()\n")
        def paths(*argv):
            return {u["path"] for u in json.loads(self.run_cli("impact", "c.py", "--json", *argv))["users"]}

        self.assertEqual(paths(), {"b.py"})
        self.assertEqual(paths("--depth", "2"), {"a.py", "b.py"})

    def test_a_repository_that_is_not_here_is_said(self):
        self.write("api/x.py", "x = 1\n")
        self.register("api")
        self.register("gone")
        self.assertIn("Not fully indexed here: gone", self.run_cli("search", "nothing_at_all"))

    def test_a_file_that_calls_it_is_not_listed_again_for_importing_it(self):
        self.write("core.py", "def core():\n    return 1\n")
        self.write("use.py", "from core import core\n\ndef go():\n    return core()\n")
        text = self.run_cli("search", "core")
        self.assertIn("use.py:4  go", text)
        self.assertNotIn("imports it", text)
        self.assertEqual(len(json.loads(self.run_cli("search", "core", "--json"))[0]["used_by"]), 1)

    def test_mcp_cuts_long_lists_and_says_where_the_rest_is(self):
        self.write("core.py", "def core():\n    return 1\n")
        for n in range(150):
            self.write(f"callers/module_{n:03}.py", "from core import core\n\ndef go():\n    return core()\n")
        self.assertEqual(len(self.users("core")), 150)  # the command line stays complete
        (hit, *_) = mcp.call(self.root, "search", {"query": "core"})
        self.assertEqual((len(hit["used_by"]) + hit["used_by_more"], hit["all"]),
                         (150, "atipspec search core --json"))
        data = mcp.call(self.root, "graph", {"start": "core.py", "direction": "in"})
        whole = json.loads(self.run_cli("impact", "core.py", "--json"))["users"]
        self.assertEqual((len({u["path"] for u in whole}), len(data["users"]) + data["users_more"], data["all"]),
                         (150, len(whole), "atipspec impact core.py --json"))
        for answer in (mcp.call(self.root, "search", {"query": "core"}), data):
            self.assertLess(len(json.dumps(answer)), 60_000)

    def test_a_file_that_only_mentions_the_name_does_not_pass_it_on(self):
        self.write("core.py", "def helper():\n    return 1\n")
        self.write("mid.py", "import core\n\ndef go(o):\n    return o.helper()\n")
        self.write("far.py", "import mid\n\ndef helper():\n    return 2\n\n\nHELD = helper\n")
        self.write("relay.js", "const {helper} = require('./lib')\nmodule.exports = {\n  helper,\n}\n")
        self.write("lib.js", "export function helper() {}\n")
        self.write("end.js", "const x = require('./relay')\nfunction helper() {}\nconst held = helper\n")
        hits = {h.get("path"): h for h in json.loads(self.run_cli("search", "helper", "--json")) if "used_by" in h}
        self.assertEqual({u["path"] for u in hits["core.py"]["used_by"]}, {"mid.py", "relay.js"})  # not far.py
        self.assertIn("end.js", {u["path"] for u in hits["lib.js"]["used_by"]})  # an export does pass it on

    def test_a_name_bound_some_other_way_is_no_longer_the_import(self):
        self.write("a.py", "def run():\n    return 1\n")
        self.write("b.py", "def run():\n    return 2\n")
        top = "from a import run\n\n"
        cases = {
            "lambda_.py": top + "f = lambda run: run()\n",
            "comprehension.py": top + "def go(xs):\n    return [run() for run in xs]\n",
            "assigned.py": top + "run = make()\nrun()\n",
            "nested.py": top + "def go():\n    def run():\n        return 3\n    return run()\n",
            "klass.py": top + "class K:\n    from b import run\n    x = run()\n",
            "shared.py": top + "def go():\n    global run\n    from b import run\n\n\nrun()\n",
            "fallback.py": "try:\n    from a import run\nexcept ImportError:\n    from b import run\n\nrun()\n",
            "typed.py": "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from a import run\n"
                        "else:\n    from b import run\n\nrun()\n",
        }
        for name, text in cases.items():
            self.write(name, text)
        hits = [h for h in json.loads(self.run_cli("search", "run", "--json", "--limit", "100")) if "used_by" in h]
        self.assertEqual([(h["path"], u["path"]) for h in hits for u in h["used_by"]
                          if u["by"] == "link" and u["how"] == "calls" and u["path"] in cases], [])
        listed = {u["path"] for h in hits if h["path"] == "a.py" for u in h["used_by"]}
        self.assertLessEqual(set(cases), listed)

    def test_a_class_name_does_not_hide_the_import_from_its_methods(self):
        self.write("util.py", "def fetch():\n    return 1\n\n\ndef load():\n    return 2\n")
        self.write("client.py", "from util import fetch, load\n\n\nclass Client:\n    def fetch(self):\n"
                   "        return fetch()\n\n    def other(self):\n        return fetch()\n\n\nclass Cfg:\n"
                   "    load: int = 0\n    x = load()\n\n    def go(self):\n        return load()\n")
        hits = {h["title"]: h for h in json.loads(self.run_cli("search", "fetch", "--json")) if "used_by" in h}
        sure = {u["symbol"] for u in hits["fetch"]["used_by"] if u["by"] == "link"}
        self.assertEqual(sure, {"Client.fetch", "Client.other"})
        (hit,) = [h for h in json.loads(self.run_cli("search", "load", "--json")) if "used_by" in h]
        self.assertEqual({u["symbol"] for u in hit["used_by"] if u["by"] == "link"}, {"Cfg.go"})  # not the class body

    def test_a_lambda_or_a_comprehension_binds_only_inside_itself(self):
        self.write("a.py", "def run():\n    return 1\n")
        self.write("use.py", "from a import run\n\nsorted([1], key=lambda run: 0)\n[run for run in [1]]\n\n\n"
                   "def go():\n    {run: 1 for run in [1]}\n    return run()\n\n\nrun()\n")
        self.write("walrus.py", "from a import run\n\n[(run := n) for n in [1]]\nrun()\n")
        (hit,) = [h for h in json.loads(self.run_cli("search", "run", "--json")) if "used_by" in h]
        sure = {(u["path"], u["symbol"]) for u in hit["used_by"] if u["by"] == "link"}
        self.assertEqual(sure, {("use.py", "go"), ("use.py", "")})

    def test_a_reexport_after_a_brace_or_a_parenthesis_is_followed(self):
        self.write("core.js", "export function helper() {}\n")
        self.write("relay.js", "const {helper} = require('./core')\nmodule.exports = {\n  opts: {},\n  helper,\n}\n")
        self.write("end.js", "const {helper: h} = require('./relay')\nfunction helper() {}\nh()\n")
        self.write("core.py", "def helper():\n    return 1\n")
        self.write("relay.py", "from core import (  # one (a)\n    helper,\n)\n")
        self.write("end.py", "from relay import (  # two )\n    helper as h,\n)\n\n\ndef helper():\n"
                   "    return 2\n\n\nh()\n")
        self.write("named.js", "import def, { /* } */ helper as other } from './core'\nexport { other }\n")
        self.write("far.js", "const {other} = require('./named')\nfunction helper() {}\nother()\n")
        self.write("whole.js", "module.exports = require('./core')\n")
        self.write("taker.js", "const {helper: h} = require('./whole')\nfunction helper() {}\nh()\n")
        hits = {h["path"]: {u["path"] for u in h["used_by"]}
                for h in json.loads(self.run_cli("search", "helper", "--json")) if "used_by" in h}
        self.assertLessEqual({"relay.js", "end.js", "far.js", "taker.js"}, hits["core.js"])
        self.assertIn("end.py", hits["core.py"])

    def test_a_circle_of_imports_gives_the_same_whatever_was_asked_before(self):
        self.write("a.py", "from b import run as x\n\n\ndef run():\n    return 1\n")
        self.write("b.py", "from a import *\nfrom c import *\nfrom a import x as y\n\n\ndef run():\n    return 2\n")
        self.write("c.py", "def run():\n    return 3\n")
        self.write("d.py", "from e import run\n\n\ndef run():\n    return 4\n")
        self.write("e.py", "import d\n\n\ndef run():\n    return 5\n")
        self.run_cli("index")
        with connect(self.ws) as db:
            homes = [f"file:root:{name}.py" for name in "abcde"]
            asked, alone = graph._Map(db, self.ws, False), lambda: graph._Map(db, self.ws, False)
            for order in (homes, homes[::-1]):
                asked.walked.clear()
                self.assertEqual([asked.reach(home, {"run"}) for home in order], [alone().reach(home, {"run"}) for home in order])

    def test_definitions_that_share_users_are_not_walked_again(self):
        self.write("a.py", "from b import *\n\n\ndef run():\n    return 1\n")
        self.write("b.py", "def run():\n    return 2\n")
        for n in range(5):
            self.write(f"use{n}.py", "from a import run\n\nrun()\n")
            self.write(f"says{n}.txt.py", "# nothing\nx.run\n")
        self.run_cli("index")
        with connect(self.ws) as db:
            m, seen = graph._Map(db, self.ws, False), []
            hands = m.hands
            m.hands = lambda ref: seen.append(ref) or hands(ref)
            m.reach("file:root:a.py", {"run"})
            seen.clear()
            self.assertEqual(len(m.reach("file:root:b.py", {"run"})[1]), 6)
            self.assertEqual(seen, ["file:root:a.py"])
            first, second = (hit["used_by"] for hit in graph.find(db, self.ws, "run") if "used_by" in hit)
            self.assertTrue({id(user) for user in first if user["path"].startswith("says")}
                            & {id(user) for user in second if user["path"].startswith("says")})

    def test_an_alias_inside_a_text_does_not_hide_the_line_that_uses_the_name(self):
        self.write("core.py", "def run():\n    return 1\n")
        self.write("relay.py", "from core import run as alias\n")
        self.write("use.py", "import relay\nimport core\n\nTEXT = 'the alias'\ncall = core.run\n")
        self.assertEqual((self.users("run")["use.py"]["line"], self.users("run")["use.py"]["uses"]), (5, "run"))

    def test_what_a_lambda_assigns_is_not_the_import(self):
        self.write("a.py", "def run():\n    return 1\n")
        self.write("inside.py", "from a import run\n\nf = lambda: ((run := print), run())\n")
        self.write("default.py", "from a import run\n\n\ndef go():\n    f = lambda x=(run := print): x\n    run()\n")
        self.write("sure.py", "from a import run\n\nf = lambda x: run()\n")
        self.assertEqual({path for path, user in self.users("run").items() if user["by"] == "link" and user["how"] == "calls"}, {"sure.py"})

    def test_an_operation_keeps_its_line_however_its_id_is_written(self):
        paths = {"/pets": {"get": {"tags": ["pets"], "operationId": "list pets", "responses": {}}},
                 "/toys": {"get": {"responses": {}}}}
        self.write("api.json", json.dumps({"openapi": "3.1.0", "info": {"title": "a", "version": "1"}, "paths": paths}, indent=1))
        lines = (self.root / "api.json").read_text().split("\n")
        for asked, written in (("list pets", '"list pets"'), ("GET /toys", '"/toys"')):
            (hit,) = [h for h in json.loads(self.run_cli("search", asked, "--json")) if h["title"] == asked]
            self.assertEqual(hit["line"], next(n for n, line in enumerate(lines, 1) if written in line))
        graph_ = Mock()
        text = "openapi: 3.1.0\npaths:\n  {/pets: {get: {responses: {}}}}\n"
        with patch("atipspec.harness.openapi.read", return_value={"version": "3.1.0", "gaps": [], "operations": {"GET /pets": ""}}):
            openapi_document(graph_, "file:root:a.yaml", Path("a.yaml"), text, "")
        self.assertEqual(graph_.node.call_args.kwargs["payload"], {"line": 3, "end": 3})

    def test_an_answer_leaves_nothing_for_the_collector(self):
        self.write("core.py", "def run():\n    return 1\n")
        self.write("use.py", "from core import run\n\nrun()\n")
        self.run_cli("index")
        maps = []
        with connect(self.ws) as db, patch.object(graph, "_Map", side_effect=lambda *a, new=graph._Map: maps.append(weakref.ref(m := new(*a))) or m):
            gc.disable()
            self.addCleanup(gc.enable)
            graph.find(db, self.ws, "run")
            graph.impact(db, self.ws, "file:root:core.py")
        self.assertEqual([m() for m in maps], [None, None])

    def test_a_pattern_of_files_in_python_is_not_a_comment(self):
        self.write("core.py", "def helper():\n    return 1\n")
        self.write("relay.py", "P = '**/*.py'\nfrom core import (  # )\n    helper as h,\n)\n")
        self.write("end.py", "from relay import h\n\nh()\n")
        self.assertIn("end.py", self.users("helper"))

    def test_a_large_file_is_read_in_linear_time(self):
        """Each of these took seconds to hours when a pattern searched on from every keyword or declaration."""
        def fill(piece, size=300_000):
            return piece * (size // len(piece))

        self.write("core.js", "export function run() {}\n")
        texts = {
            "min.js": "var c=require('./core');" + fill("t.exports=function(e){return e};") + "var running=1;",
            "paren.js": "require('./core');" + fill("import (") + " run",
            "brace.js": "require('./core');" + fill("import {") + " run",
            "spaces.js": "require('./core');\nimport" + " " * 999_000 + "run\n",
            "words.js": "require('./core');\n" + fill("import ") + " run\n",
            "taken.js": "require('./core');\n" + fill("const {") + " run\n",
            "comments.js": "require('./core');\nrun; " + fill("/* ") + "\n",
            "decls.js": "require('./core');" + "".join(f"function f{n}() {{}}\n" for n in range(30_000)) + "run\n",
            "blank.js": "".join(f"{' ' * n}function g{n}() {{\n" for n in range(600)) + "\n" * 500_000,
            "api.json": json.dumps({"openapi": "3.1.0", "info": {"title": "a", "version": "1"}, "paths": {
                f"/r{n}": {"get": {"responses": {}}} for n in range(12_000)}}),
        }
        for name, text in texts.items():
            self.assertLessEqual(len(text), 1_000_000, name)
            self.write(name, text)
        start = time.perf_counter()
        found = self.users("run")
        self.assertLess(time.perf_counter() - start, 30)
        self.assertLessEqual(set(texts) - {"api.json", "blank.js", "min.js"}, set(found))  # these never write it

    def test_many_aliases_of_one_name_are_not_searched_one_by_one(self):
        self.write("core.py", "def run():\n    return 1\n")
        self.write("relay.py", "from core import " + ", ".join(f"run as r{n}" for n in range(20_000)) + "\n")
        start = time.perf_counter()
        self.assertIn("relay.py", self.users("run"))
        self.assertLess(time.perf_counter() - start, 10)

    def test_an_odd_backtick_does_not_stretch_a_javascript_range(self):
        for name, odd in (("comment", "// the ` mark"), ("regex", "const r = /`/"), ("string", "const s = '`'")):
            self.write(f"{name}.js", f"function {name}_here() {{\n  {odd}\n}}\n\nconst held = [{name}_here]\n")
            self.assertIn(f"{name}.js:1-3", self.run_cli("search", f"{name}_here"))
            self.assertEqual(self.users(f"{name}_here")[f"{name}.js"]["line"], 5)
        self.write("first.js", "const r = /`/\n\nconst held = r\n")
        self.assertIn("first.js:1-2", self.run_cli("search", "r"))

    def test_a_local_const_elsewhere_in_the_file_is_not_the_imported_name(self):
        self.write("src/money.ts", "export function total() {}\n")
        self.write("page.ts", "import {total} from '@/money'\n\ntotal()\n\nfunction other() {\n"
                              "  const total = 0\n}\n")
        hits = {h.get("path"): h for h in json.loads(self.run_cli("search", "total", "--json")) if "used_by" in h}
        (user,) = hits["src/money.ts"]["used_by"]
        self.assertEqual((user["path"], user["line"], user["by"]), ("page.ts", 3, "name"))
        self.assertEqual({u["by"] for u in hits["page.ts"]["used_by"]}, {"name"})

    def test_the_command_mcp_gives_prints_what_it_cut(self):
        self.write("core.py", "def core():\n    return 1\n")
        for n in range(60):
            self.write(f"callers/module_{n:03}.py", "from core import core\n\ndef go():\n    return core()\n")
        (hit, *_) = mcp.call(self.root, "search", {"query": "core", "limit": 100, "history": True})
        self.assertEqual(hit["all"], "atipspec search core --limit 100 --history --json")
        data = mcp.call(self.root, "graph", {"start": "core.py", "direction": "in", "depth": 2,
                                             "limit": 90, "relation": "calls"})
        self.assertEqual(data["all"], "atipspec impact core.py --depth 2 --limit 90 --relation calls --json")

    def test_mcp_shares_one_budget_of_uses_among_the_definitions(self):
        for n in range(60):
            self.write(f"part{n:02}.py", "def setup():\n    return 1\n\n\ndef go():\n    return setup()\n")
        hits = [h for h in mcp.call(self.root, "search", {"query": "setup", "limit": 100}) if "used_by" in h]
        self.assertEqual(len(hits), 60)
        self.assertLessEqual(sum(len(h["used_by"]) for h in hits), mcp.MOST)
        self.assertEqual({len(h["used_by"]) + h.get("used_by_more", 0) for h in hits}, {1})


CARD = "export function Card({ front }) {\n  return <button>{front}</button>\n}\n"


class OnlyWhoTakesIt(Outside, Fixture):
    maxDiff = None

    """In JavaScript and TypeScript nobody uses what a module defines without an import that says so: a word is no use of it."""

    run_cli = CodeMap.run_cli

    def files(self, **said):
        """``said``: {name of the file, with __ for / and its extension after _: its text}"""
        for name, text in said.items():
            self.write(name.replace("__", "/").rpartition("_")[0] + "." + name.rpartition("_")[2], text)

    def users(self, name, path):
        """{file: (line, how it is known)} of one definition."""
        (hit,) = [hit for hit in json.loads(self.run_cli("search", name, "--json", "--limit", "100")) if "used_by" in hit and hit["path"] == path]
        return {user["path"]: (user["line"], user["by"]) for user in hit["used_by"]}

    def touched(self, path):
        return {user["path"]: user["by"] for user in json.loads(self.run_cli("impact", path, "--json"))["users"]}

    def test_a_word_is_not_a_use(self):
        self.files(ui__Card_tsx=CARD, ui__List_tsx='import { Card } from "./Card"\n\nexport const List = () => <Card front="a" />\n',
                   other__Card_tsx=CARD, other__Use_tsx='import { Card } from "./Card"\n\nexport const Use = () => <Card front="b" />\n',
                   lib_tsx='import { Card, Progress } from "@mantine/core"\n\nexport const Week = () => <Card.Section><Card /></Card.Section>\n',
                   own_tsx='import { List } from "./ui/List"\n\nconst Card = () => <List />\nexport const Own = () => <Card />\n',
                   text_tsx='export const title = "Card (3)"\nexport const Title = () => <h2>Card</h2>\n', typed_ts="/**\n * What a Card shows.\n */\nexport interface Shown { Card: string }\n",
                   words_json='{"Card": "Tarjeta"}\n', page_css=".Card { color: red }\n", server_py="class Card:\n    pass\n\n\nCard()\n", page_html="<p>Card</p>\n")
        for path, user in (("ui/Card.tsx", "ui/List.tsx"), ("other/Card.tsx", "other/Use.tsx")):
            self.assertEqual(self.users("Card", path), {user: (3, "link")})
            self.assertEqual(self.touched(path), {user: "link"})
        text = self.run_cli("impact", "ui/Card.tsx")
        self.assertIn("Used by (1 files, 0 only by name):\n  ui/List.tsx:1", text)

    def test_what_goes_through_another_file_is_followed_to_who_takes_it(self):
        self.files(ui__Card_tsx=CARD + "export function Lid() {}\nexport default Lid\n", ui__index_ts='export * from "./Card"\nexport { default as Cover } from "./Card"\nexport { Card as Tile } from "./Card"\nexport const other = 1\n',
                   ui__again_ts='import { Card as Inner } from "./Card"\nimport * as all from "./Card"\nexport { Inner as Box, all as boxes }\n',
                   a_tsx='import { Card } from "./ui"\n\nexport const A = () => <Card />\n', b_tsx='import {\n  other,\n  Tile as Own,\n} from "./ui"\n\nexport const B = () => <Own />\n',
                   c_tsx='import { Box } from "./ui/again"\n\nexport const C = () => <Box />\n', d_tsx='import { other } from "./ui"\n\nexport const Card = other\n',
                   e_tsx='import { Cover } from "./ui"\n\nexport const E = () => <Cover />\n', f_tsx='import { boxes } from "./ui/again"\n\nexport const F = () => <boxes.Card />\n')
        every = {"a.tsx": (3, "link"), "b.tsx": (6, "link"), "c.tsx": (3, "link"), "f.tsx": (3, "name")}
        self.assertEqual({path: how for path, how in self.users("Card", "ui/Card.tsx").items() if "ui/" not in path}, every)
        self.assertEqual({path: how for path, how in self.users("Lid", "ui/Card.tsx").items() if "ui/" not in path}, {"e.tsx": (3, "link")})
        self.assertEqual({path: how for path, how in self.touched("ui/Card.tsx").items() if "ui/" not in path}, {**{path: how for path, (_, how) in every.items()}, "e.tsx": "link"})

    def test_every_way_to_take_it_is_one(self):
        ways = {
            "import { run } from './core'\nrun()": "link", "import { type Shape, run as go } from './core'\ngo()": "link", "import def, { run } from './core.js'\nrun()": "link",
            "import type { run } from './core'\nlet a: typeof run": "link", "import { type run } from './core'\nlet a: typeof run": "link", "export { run } from './core'": "link", "export { run as other } from './core'": "link",
            "const { run } = require('./core')\nrun()": "link", "const { run: go } = require('./core')\ngo()": "link", "const { run } = await import('./core')\nrun()": "link",
            "const go = require('./core').run\ngo()": "name", "import * as core from './core'\ncore.run()": "link", "const core = require('./core')\ncore.run()": "link",
            "import * as core from './core'\nhand(core.run)": "name", "import('./core').then(({ run }) => run())": "name", "import {run}from'./core'\nrun()": "name",
            "import type * as core from './core'\nlet a: typeof core.run": "name", "import type * as core from './core'\nconst { run } = proxy<typeof core>()": "name", "import type core = require('./core')\ncore.run()": "link",
            "import type { Shape } from './core'\nconst Late = lazy(() => import('./core').then((m) => ({ default: m.run })))": "name", "import { Shape } from './core'\nrequire('./core').run()": "name",
            "import { Shape } from './core'\nlet m\nm = await import('./core')\nm.run()": "name", "await vi.importActual('./core').run": "name", "function go(way: import('./core').run) {}": "name",
            "export * from './core'": None, "import { Shape } from './core'\nconst run = 1": None, "import './core'": None, "import { run } from 'library'\nrun()": None, "run()": None, "x.run()": None,
        }
        self.write("core.ts", "export function run() {}\nexport interface Shape {}\n")
        for number, text in enumerate(ways):
            self.write(f"way{number:02}.ts", text + "\n")
        found = self.users("run", "core.ts")
        self.assertEqual({text: found.get(f"way{number:02}.ts", (0, None))[1] for number, text in enumerate(ways)}, ways)

    def test_every_way_to_hand_it_on_is_one(self):
        ways = {"export function run() {}": "{ run }", "export const run = () => 1": "{ run }", "const run = () => 1\nexport { run }": "{ run }", "const run = () => 1\nexport { run as go }": "{ go }",
                "export default function run() {}": "any", "function run() {}\nexport default run": "any", "const run = () => 1\nexport default memo(run)": "any", "class run {}\nexport = run": "any",
                "const run = () => 1\nexport { run as default }": "any", "function run() {}\nmodule.exports = { run }": "{ run }", "function run() {}\nexports.run = run": "{ run }"}
        for number, (text, name) in enumerate(ways.items()):
            self.write(f"{number:02}/core.ts", text + "\n")
            self.write(f"{number:02}/relay.ts", "export { default } from './core'\n" if name == "any" else "export * from './core'\n")
            for where in ("core", "relay"):
                self.write(f"{number:02}/{where}_user.ts", f"import {name} from './{where}'\n\nhold({name.strip('{ }')})\n")
        for number, text in enumerate(ways):
            with self.subTest(text):
                found = self.users("run", f"{number:02}/core.ts")
                self.assertEqual({path: how for path, how in found.items() if "user" in path}, {f"{number:02}/{where}_user.ts": (3, "link") for where in ("core", "relay")})

    def test_it_is_followed_however_many_files_hand_it_on(self):
        """As in a folder of hooks, types or parts, where an index.ts hands on the one of each folder. None of them writes the name."""
        one, of_common = "export const useAuth = () => 1\n", "const useAuth = () => 1\nmodule.exports = { useAuth }\n"
        ways = {
            "two": (one, {"hooks/index.ts": "export * from './it'\n", "index.ts": "export * from './hooks'\n"}, "import { useAuth } from '.'\n\nuseAuth()\n"),
            "three": (one, {"hooks/index.ts": "export * from './it'\n", "all/index.ts": "export * from '../hooks'\n", "index.ts": "export * from './all'\n"}, "import { useAuth } from '.'\n\nuseAuth()\n"),
            "by its name first": (one, {"hooks/index.ts": "export { useAuth } from './it'\n", "index.ts": "export * from './hooks'\n"}, "import { useAuth } from '.'\n\nuseAuth()\n"),
            "types": ("export interface useAuth {}\n", {"hooks/index.ts": "export type * from './it'\n", "index.ts": "export type * from './hooks'\n"}, "import type { useAuth } from '.'\n\nlet a: useAuth\n"),
            "common": (of_common, {"hooks/index.js": "module.exports = require('./it')\n", "index.js": "module.exports = { ...require('./hooks') }\n"}, "const { useAuth } = require('.')\n\nuseAuth()\n"),
            "common, each with its name": (of_common, {"hooks/index.js": "exports.own = require('./it')\n", "index.js": "module.exports = require('./hooks')\n"}, "const { own } = require('.')\n\nown.useAuth()\n"),
            "as a whole": (one, {"hooks/index.ts": "export * from './it'\n", "index.ts": "export * as hooks from './hooks'\n"}, "import { hooks } from '.'\n\nhooks.useAuth()\n"),
        }
        for folder, (text, relays, user) in ways.items():
            for name, said in {f"hooks/it.{'js' if folder.startswith('common') else 'ts'}": text, **relays, "user.ts": user}.items():
                self.write(f"{folder}/{name}", said)
            with self.subTest(folder):
                path = f"{folder}/hooks/it.{'js' if folder.startswith('common') else 'ts'}"
                how = "name" if folder in ("as a whole", "common, each with its name") else "link"
                self.assertEqual(self.users("useAuth", path).get(f"{folder}/user.ts"), (3, how))
                self.assertEqual(self.touched(path).get(f"{folder}/user.ts"), how)

    def test_who_imports_what_nobody_knows_is_a_hint(self):
        """A package that says nothing of its source, a tool that looks in a folder, or a file that Git ignores: it can be from there."""
        use = "export const Use = () => <Card front='a' />\n"
        self.files(ui__src__index_ts="export * from './parts/card'\n", ui__src__parts__card_tsx=CARD, a_tsx="import { Card } from '@own/ui'\n\n" + use, b_tsx="import { Card } from './made/parts'\n\n" + use,
                   c_tsx="import { Card } from 'parts'\n\n" + use, d_tsx="import * as ui from '@own/ui'\n\nexport const Use = () => <ui.Card front='a' />\n", e_tsx="import { Card } from 'library'\n\n" + use,
                   f_tsx="import { Lid } from '@own/ui'\n\nexport const title = 'Card'\n")
        self.write("ui/package.json", '{"name": "@own/ui", "module": "./dist/ui.js"}\n')
        hints = dict.fromkeys(("a.tsx", "b.tsx", "c.tsx", "d.tsx"), (3, "name"))
        self.assertEqual({path: how for path, how in self.users("Card", "ui/src/parts/card.tsx").items() if "ui/" not in path}, hints)
        self.assertEqual({path: how for path, how in self.touched("ui/src/parts/card.tsx").items() if "ui/" not in path}, dict.fromkeys(hints, "name"))
        self.assertIn("Used by: not known\nCould use it, by what they import:\n  a.tsx:1", self.run_cli("impact", "ui/src/index.ts"))
        self.assertIn("  a.tsx:1", self.run_cli("impact", "ui/src/"))
        self.write("package.json", '{"dependencies": {"parts": "1"}}\n')  # then it is a library for sure
        self.assertNotIn("c.tsx", self.users("Card", "ui/src/parts/card.tsx"))

    def test_a_default_made_of_it_is_a_hint_for_who_takes_it_by_its_name(self):
        ways = ("function Card() {}\nexport default connect(\n  state,\n  null,\n)(Card)\n", "function Card() {}\nexport default memo(\n  Card,\n  (a, b) => a === b,\n)\n",
                "function Card() {}\nconst Connected = connect(null)(Card)\nexport default Connected\n", "export default observer(\n  function Card() {\n    return null\n  },\n)\n", "class Card {}\nexport default on\n  ? track(Card)\n  : Card\n")
        for number, text in enumerate(ways):
            self.write(f"{number}/card.tsx", "import { connect, memo, observer } from 'library'\n\n" + text)
            self.write(f"{number}/user.tsx", "import Card from './card'\n\nhold(<Card />)\n")
            self.write(f"{number}/other.tsx", "import Thing from './card'\n\nexport const title = 'Card'\nhold(Thing)\n")
            with self.subTest(text):
                self.assertEqual({path: how for path, how in self.users("Card", f"{number}/card.tsx").items() if "card" not in path}, {f"{number}/user.tsx": (3, "name")})
        self.files(ui__row_ts="export const Row = () => 1\n", ui__again_ts="import { Row } from './row'\nimport { memo } from 'library'\n\nexport default memo(Row)\n", page_ts="import Row from './ui/again'\n\nRow()\n")
        self.assertEqual(self.users("Row", "ui/row.ts"), {"ui/again.ts": (4, "link"), "page.ts": (3, "name")})

    def test_what_is_handed_on_inside_of_something_is_a_hint(self):
        load = "const load = (id: number) => {\n  return id\n}\n"
        ways = {load + "export const api = {\n  load,\n}\n": "import { api } from './core'\n\napi.load(1)\n", load + "export const api = { read: load, load }\n": "import { api } from './core'\n\nconst { load } = api\n",
                load + "export default { load }\n": "import api from './core'\n\nhold('x', api.load)\n", load + "export function api() {}\napi.load = load\n": "import { api } from './core'\n\napi.load(1)\n",
                "export function useApi() {\n" + load + "  return { load }\n}\n": "import { useApi } from './core'\n\nconst { load } = useApi()\n"}
        for number, (text, user) in enumerate(ways.items()):
            self.write(f"{number}/core.ts", text)
            self.write(f"{number}/index.ts", "export * from './core'\n" if "default" not in text else "export { default } from './core'\n")
            self.write(f"{number}/user.ts", user)
            self.write(f"{number}/far.ts", user.replace("./core", "."))
            self.write(f"{number}/other.ts", user.replace("./core", "library"))
            with self.subTest(text):
                self.assertEqual({path: how for path, how in self.users("load", f"{number}/core.ts").items() if "core" not in path}, dict.fromkeys((f"{number}/user.ts", f"{number}/far.ts"), (3, "name")))
        self.files(ui__row_ts="export const Row = () => 1\n", ui__index_ts="import { Row } from './row'\nimport { Menu } from './menu'\n\nexport const UI = {\n  Row,\n}\nMenu.Row = Row\nexport { Menu }\n", ui__menu_ts="export function Menu() {}\n",
                   a_ts="import { UI } from './ui'\n\nhold(UI.Row)\n", b_ts="import { Menu } from './ui'\n\nhold(Menu.Row)\n", c_ts="import { Menu } from './ui/menu'\n\nhold(Menu.Row)\n")
        self.assertEqual(self.users("Row", "ui/row.ts"), {"ui/index.ts": (5, "link"), "a.ts": (3, "name"), "b.ts": (3, "name")})

    def test_who_takes_a_whole_file_and_does_not_say_what_of_it_could_use_it(self):
        self.files(pages__user_page_ts="export default function UserPage() {}\n", routes_ts="import './pages/user_page'\nexport const routes = [\n  { page: lazy(() => import('./pages/user_page')) },\n]\n")
        self.assertIn("  used by: not known\n  Could use it, by what they import:\n    routes.ts:1  (pages/user_page.ts)", self.run_cli("search", "UserPage"))
        self.write("routes.ts", "import './pages/user_page'\n")
        self.assertIn("  used by: no import takes it", self.run_cli("search", "UserPage"))
        for say in ("require.context('./pages', true, /\\.ts$/)", "import.meta.glob('./pages/*.ts')"):
            self.write("routes.ts", f"export const routes = {say}\n")
            self.assertIn("Used by: not known\nCould use it, by what they import:\n  routes.ts:1", self.run_cli("impact", "pages/user_page.ts"))

    def test_what_is_used_with_no_import_is_a_hint(self):
        self.files(src__user_ts="import { db } from './db'\n\nexport const load = () => db()\n", src__db_ts="export const db = () => 1\n", words_yml="load: user.loads\nuser: load\nother: db.load\n")
        self.assertEqual(self.users("load", "src/user.ts"), {})
        self.write("serverless.yml", "functions:\n  load:\n    handler: src/user.load\n")
        self.assertEqual(self.users("load", "src/user.ts"), {"serverless.yml": (3, "name")})
        self.assertEqual(self.touched("src/user.ts"), {"serverless.yml": "name"})
        self.files(test__setup_js="import { draw } from 'library'\n\nfunction drawPage(it) {\n  return draw(it)\n}\n\nglobal.drawPage = drawPage\n", test__page_test_js="import { page } from './page'\n\ndrawPage(page)\n",
                   menu_js="import { draw } from 'library'\n\nfunction openMenu() {\n  draw()\n}\nfunction closeMenu() {}\nObject.assign(window, { openMenu })\n", page_html='<a onclick="openMenu(); closeMenu()">a</a>\n')
        self.assertEqual(self.users("drawPage", "test/setup.js"), {"test/setup.js": (7, "name"), "test/page_test.js": (3, "name")})
        self.assertEqual(self.users("openMenu", "menu.js"), {"menu.js": (7, "name"), "page.html": (1, "name")})
        self.assertEqual(self.users("closeMenu", "menu.js"), {})

    def test_what_a_module_does_not_hand_on_is_only_its_own(self):
        self.files(core_ts="function inner() {}\nexport function outer() {\n  return inner()\n}\n", use_ts="import { outer } from './core'\n\nconst inner = outer()\nhold(inner)\n")
        self.assertEqual(self.users("inner", "core.ts"), {"core.ts": (3, "link")})

    def test_who_also_defines_one_of_that_name_is_in_doubt(self):
        self.files(core_ts="export function run() {}\n", use_ts="import { run } from './core'\n\nexport function go() {\n  const run = 1\n  return run\n}\nrun()\n")
        self.assertEqual(self.users("run", "core.ts"), {"use.ts": (4, "name")})

    def test_nobody_imports_it_is_said_as_that(self):
        self.files(core_ts="import './a.css'\nexport function run() {}\n", words_ts="export const text = 'run'\n")
        self.assertIn("  used by: no import takes it", self.run_cli("search", "run"))
        self.assertIn("Used by: no file imports it", self.run_cli("impact", "core.ts"))
        self.write("page.html", '<script type="module" src="/core.ts"></script>\n')
        self.assertEqual(self.touched("core.ts"), {"page.html": "name"})  # who loads it writes the name of the file
        self.write("2026-01 a.css", "a { color: red }\n")
        self.write("page.html", '<link rel="stylesheet" href="2026-01 a.css">\n')
        self.assertEqual(self.touched("2026-01 a.css"), {"page.html": "name"})

    def test_what_is_of_the_page_is_used_by_its_name(self):
        """A script that is no module, what a module leaves in the page, and what a .d.ts says that there is."""
        self.files(old_js="function save() {}\n", mod_js="import './x.js'\nfunction send() {}\nfunction hide() {}\nwindow.send = send\n", x_js="", all_d_ts="", page_html='<a onclick="save(); send(); hide()">a</a>\n')
        self.write("all.d.ts", "export {}\ndeclare global {\n  interface Price {}\n}\n")
        self.write("use.ts", "import './x.js'\n\nlet price: Price\n")
        self.assertEqual(self.users("save", "old.js"), {"page.html": (1, "name")})
        self.assertEqual(self.users("send", "mod.js"), {"mod.js": (4, "name"), "page.html": (1, "name")})
        self.assertEqual(self.users("hide", "mod.js"), {})
        self.assertEqual(self.users("Price", "all.d.ts"), {"use.ts": (3, "name")})
        self.write("drawn.d.ts", "declare module 'drawn' {\n  export interface Line {}\n}\n")
        self.write("draws.ts", "import type { Line } from 'drawn'\n\nlet line: Line\n")
        self.assertEqual(self.users("Line", "drawn.d.ts"), {"draws.ts": (3, "name")})
        self.assertEqual(self.touched("mod.js"), {"page.html": "name"})

    def test_where_a_tool_imports_by_itself_its_name_is_a_hint(self):
        self.files(composables__useCart_ts="export function useCart() {}\n", composables__useCart_test_ts="import { useCart } from './useCart'\n\nuseCart()\n", components__Lid_vue="<template><b>lid</b></template>\n",
                   pages__index_vue="<script setup>\nconst cart = useCart()\n</script>\n<template><Lid :cart='cart' /></template>\n", pages__other_vue="<script setup>\nimport { useCart } from 'library'\nconst cart = useCart()\n</script>\n",
                   text_ts="export const text = 'useCart and Lid'\n")
        test = {"composables/useCart_test.ts": (3, "link")}
        self.assertEqual(self.users("useCart", "composables/useCart.ts"), test)
        self.write("package.json", '{"devDependencies": {"nuxt": "^3.0.0"}}\n')
        self.assertEqual(self.users("useCart", "composables/useCart.ts"), {**test, "pages/index.vue": (2, "name")})
        self.assertEqual(self.touched("components/Lid.vue"), {"pages/index.vue": "name"})

    def test_python_is_as_it_was(self):
        self.files(core_py="def run():\n    return 1\n", use_py="def go(x):\n    return x.run\n", use_js="run()\n")
        self.assertEqual(self.users("run", "core.py"), {"use.js": (1, "name"), "use.py": (2, "name")})
        self.write("perhaps.py", "try:\n    from library import run\nexcept ImportError:\n    def run():\n        return 2\n\nhold(run)\n")
        self.write("other.py", "def run():\n    return 3\n\n\nhold(run)\n")
        self.assertEqual(self.users("run", "core.py"), {"perhaps.py": (7, "name"), "use.js": (1, "name"), "use.py": (2, "name")})


PAGE = "# Prices\n\n## Requirements\n\n### REQ-001: The price\n\n- AC-001: given a box, it has a price\n  - Code: `app/prices/vat.py::rate`\n- AC-002: given no box, nothing is paid\n"


class AWholeFolder(Outside, Fixture):
    """Who uses a folder from outside, with the tests that get to it, its criteria and what was decided about it. Nothing of what is inside."""

    run_cli = CodeMap.run_cli

    def project(self):
        self.write("app/__init__.py")
        self.write("app/prices/__init__.py")
        self.write("app/prices/vat.py", "def rate():\n    return 21\n")
        self.write("app/prices/total.py", "from app.prices.vat import rate\n\n\ndef total():\n    return rate()\n")
        self.write("app/prices/inner/deep.py", "def deep():\n    return 1\n")
        self.write("app/shop.py", "from app.prices.total import total\nfrom app.prices.inner.deep import deep\n\n\ndef shop():\n    return total() + deep()\n")
        self.write("app/words.py", "# of app/prices/\nrate = total = deep = 'app/prices/vat.py'\n")
        self.write("tests/test_vat.py", "from app.prices.vat import rate\n\n\ndef test_rate():\n    rate()\n")
        self.write("tests/test_shop.py", "from app.shop import shop\n\n\ndef test_shop():\n    shop()\n")

    def impact(self, path, *argv):
        return json.loads(self.run_cli("impact", path, "--json", *argv))

    def test_what_it_says(self):
        self.project()
        self.write(".atipspec/specs/prices.md", PAGE)
        text = self.run_cli("impact", "app/prices/")
        self.assertEqual(text, "app/prices/  (4 files)\nCriteria in .atipspec/specs/prices.md: AC-001\nUsed from outside by (1 files):\n  app/shop.py:1  total.py, inner/deep.py\n"
                               "Tests (2):\n  tests/test_vat.py\n  tests/test_shop.py  (through other files)\n")
        data = self.impact("app/prices/")
        self.assertEqual((data["start"], data["path"], data["inside"], data["tests"], data["tests_through"]),
                         ("dir:root:app/prices", "app/prices/", 4, [{"path": "tests/test_vat.py", "by": "link"}], ["tests/test_shop.py"]))
        self.assertEqual({(user["path"], user["by"], user["of"]) for user in data["users"]},
                         {("app/shop.py", "link", "app/prices/total.py"), ("app/shop.py", "link", "app/prices/inner/deep.py"), ("tests/test_vat.py", "link", "app/prices/vat.py")})
        self.assertLessEqual({"nodes", "edges", "unresolved", "cycles", "truncated", "depth", "users", "could_use", "not_looked_for", "symbols"}, set(data))
        self.assertEqual(mcp.call(self.root, "graph", {"start": "app/prices/", "direction": "in"}), data)
        self.assertEqual(self.run_cli("impact", "app/prices/inner").split("\n")[1:3], ["Used from outside by (1 files):", "  app/shop.py:2  deep.py"])
        self.write("app/prices/inner/back.py", "from app.shop import shop\n\n\ndef back():\n    return shop()\n")
        self.assertEqual({user["path"] for user in self.impact("app/prices/inner", "--depth", "2")["users"]}, {"app/shop.py", "tests/test_shop.py"})  # and not back.py

    def test_the_ways_to_name_it(self):
        self.project()
        said = self.run_cli("impact", "app/prices/")
        for path in ("app/prices", "./app/prices/", "dir:root:app/prices", str(self.root / "app/prices")):
            self.assertEqual(self.run_cli("impact", path), said)
        for cwd, path in (("app", "prices/"), ("app/prices", "."), ("tests", "../app/prices"), ("tests", "app/prices/")):
            self.assertEqual(self.run_cli("impact", path, cwd=self.root / cwd), said)
        self.write("app/prices.py", "x = 1\n")
        self.assertEqual(self.impact("app/prices.py")["start"], "file:root:app/prices.py")
        self.assertIn("  (", self.run_cli("impact", ".").split("\n")[0])
        self.assertIn("not in the index", self.run_cli("impact", "app/nothing/"))
        self.assertEqual(self.impact("app/shop.py/")["start"], "file:root:app/shop.py")

    def test_who_takes_it_from_a_file_outside_that_hands_it_on_uses_it(self):
        self.write("web/parts/button/button.tsx", "export function Button() {}\nexport interface Props {}\n")
        self.write("web/parts/button/index.ts", "export * from './button'\n")
        self.write("web/parts/index.ts", "export * from './button'\nexport * from './row'\n")
        self.write("web/parts/row.tsx", "export function Row() {}\n")
        self.write("web/index.ts", "export * from './parts'\nexport * as parts from './parts'\n")
        for name, text in {"a": "import { Button } from './parts'\n", "b": "import {\n  Row,\n  Button,\n} from '.'\n", "c": "import { Row } from './parts'\n", "d": "import { parts } from '.'\n\nhold(parts.Button)\n", "a.test": "import { Props } from './parts'\n"}.items():
            self.write(f"web/{name}.ts", text)
        text = self.run_cli("impact", "web/parts/button/")
        self.assertEqual(text, "web/parts/button/  (2 files)\nUsed from outside by (4 files):\n  web/a.ts:1  button.tsx\n  web/b.ts:4  button.tsx\n  web/parts/index.ts:1  index.ts\n  web/d.ts:1  button.tsx  (by name)\n"
                               "Tests (1):\n  web/a.test.ts\n")
        self.assertEqual({(user["path"], user["of"]) for user in self.impact("web/parts/")["users"]} - {("web/index.ts", "web/parts/index.ts")},
                         {(f"web/{name}.ts", f"web/parts/{of}.tsx") for name, of in (("a", "button/button"), ("b", "row"), ("b", "button/button"), ("c", "row"), ("d", "button/button"), ("a.test", "button/button"))} | {(f"web/{name}.ts", "web/parts/index.ts") for name in ("a", "c", "a.test")})
        self.project()
        self.write("app/__init__.py", "from app.prices.total import total, ROUND\n")
        self.write("app/menu.py", "from app.prices.vat import rate\n")  # what it takes is for itself
        self.write("main.py", "from app import total\n\ntotal()\n")
        self.write("other.py", "from app.menu import rate\n")
        self.write("round.py", "from app import ROUND\n")
        self.write("whole.py", "import app\n\napp.total()\n")
        self.write("nothing.py", "import app\n\napp.shop()\n")
        self.assertEqual({user["path"] for user in self.impact("app/prices/")["users"]}, {"app/__init__.py", "app/menu.py", "app/shop.py", "main.py", "round.py", "whole.py", "tests/test_vat.py"})

    def test_each_repository_has_its_folders(self):
        for name in ("api", "web"):
            self.write(f"{name}/shared/__init__.py")
            self.write(f"{name}/shared/util.py", "def helper():\n    return 1\n")
            self.register(name)
        self.write("api/only/__init__.py")
        self.write("api/only/thing.py", "def thing():\n    return 1\n")
        self.write("web/main.py", "from only.thing import thing\nfrom shared.util import helper\n\nthing(helper())\n")
        text = self.run_cli("impact", "shared/", code=1)
        self.assertIn("atipspec impact dir:api:shared", text)
        self.assertIn("atipspec impact dir:web:shared", text)
        self.assertIn("  web/main.py:2  util.py", self.run_cli("impact", "web/shared/"))
        self.assertIn("Used from outside by: no file outside of it imports it", self.run_cli("impact", "api/shared/"))
        for path in ("api/only/", "only/", "api/"):  # the last one is the whole repository
            self.assertEqual({user["path"] for user in self.impact(path)["users"]}, {"web/main.py"}, path)

    def test_one_that_is_gone_is_told_with_who_still_imports_it(self):
        self.project()
        self.run_cli("index")
        for path in sorted((self.root / "app/prices").rglob("*.py")):
            path.unlink()
        self.write("main.py", "from app.prices import total\n\ntotal.total()\n")
        text = self.run_cli("impact", "app/prices/")
        self.assertIn("app/prices/: not in the index", text)
        self.assertIn("  app/shop.py:1", text)
        self.assertIn("  main.py:1", text)

    def test_what_cannot_be_known_is_said(self):
        self.write("svc/main.go", "package main\n")
        self.assertIn("Used from outside by: not known, as the imports of .go files are not read", self.run_cli("impact", "svc/"))
        self.write("svc/tool.py", "def tool():\n    return 1\n")
        self.write("use.py", "from svc.tool import tool\n")
        text = self.run_cli("impact", "svc/")
        self.assertIn("  use.py:1  tool.py", text)
        self.assertIn("There can be more users: the imports of .go files are not read", text)
        self.write("docs/a.md", "# A\n")
        self.assertIn("Used from outside by: nothing is linked to it. Who names a document is not looked for", self.run_cli("impact", "docs/"))
        self.write("words/es.ts", "export const yes = 'sí'\n")
        self.write("words/pt.ts", "export const yes = 'sim'\n")
        self.write("page.ts", "export const said = (lang: string) => import(`./words/${lang}.ts`)\n")
        text = self.run_cli("impact", "words/")
        self.assertIn("Used from outside by: not known\nCould use it, by what they import:\n  page.ts:1  (words/*)", text)
        self.write("any.ts", "export const any = (name: string) => import(name)\n")
        self.write("alone/a.py", "x = 1\n")
        self.write("alone/README.md", "# Alone\n")
        self.assertIn("Used from outside by: no file outside of it imports it", self.run_cli("impact", "alone/"))  # no script imports what is in Python

    def test_what_was_decided_about_it(self):
        self.project()
        self.entity("no-floats", "constraint", text="Money is never a float", links=[{"type": "affects", "to": "file:root:app/prices/vat.py"}])
        self.entity("whole-app", "decision", text="One process", links=[{"type": "affects", "to": "dir:root:app"}])
        self.entity("by-name", "decision", text="What is paid is worked out in `app/prices/total.py`")
        self.entity("other", "decision", text="Nothing of my-app/prices/ nor of app/prices-old is kept", links=[{"type": "affects", "to": "file:root:app/shop.py"}])
        self.entity("old", "decision", text="app/prices/ is a service", state="superseded")
        self.entity("any-word", "decision", text="The app is in two languages")
        self.write(".atipspec/specs/prices.md", PAGE)
        self.write(".atipspec/decisions/cents.md", "---\ntitle: In cents\nstatus: accepted\n---\n\n# In cents\n\nSee [it](../../app/prices/total.py), and not ../../my-app/prices/.\n")
        self.write(".atipspec/decisions/rounding.md", "---\ntitle: Rounded at the end\nstatus: accepted\naffects: [prices]\n---\n\n# Rounded at the end\n")
        data = self.impact("app/prices/")
        self.assertEqual([(one["title"], one["agreed"]) for one in data["decisions"]], [("In cents", False), ("What is paid is worked out in `app/prices/total.py`", True), ("Money is never a float", True), ("One process", True), ("Rounded at the end", False)])
        text = self.run_cli("impact", "app/prices/")
        self.assertIn("Decided in .atipspec/memory/no-floats.json: Money is never a float\n", text)
        self.assertIn("Decided in .atipspec/decisions/rounding.md: Rounded at the end  (no yes of a person is on record)\n", text)
        self.assertEqual({user["path"] for user in data["users"]}, {"app/shop.py", "tests/test_vat.py"})
        self.assertEqual([Path(one["path"]).stem for one in self.impact("app/")["decisions"]], ["cents", "by-name", "no-floats", "other", "whole-app", "rounding"])

    def test_a_long_answer_is_cut_and_counted(self):
        self.write("core/__init__.py")
        self.write("core/it.py", "def it():\n    return 1\n")
        for n in range(130):
            self.write(f"callers/module_{n:03}.py", "from core.it import it\n\ndef go():\n    return it()\n")
            self.write(f".atipspec/specs/page-{n:03}.md", PAGE.replace("app/prices/vat.py::rate", "core/it.py::it"))
            self.entity(f"rule-{n:03}", "constraint", text="Read core/it.py first")
        text = self.run_cli("impact", "core/")
        self.assertLessEqual(len(text), 1500)
        for more in (r"\+\d+ more specifications\n", r"\+\d+ more decisions\n", r"\+\d+ more: atipspec impact core/ --json"):
            self.assertRegex(text, more)
        self.assertIn("Used from outside by (130 files):", text)
        data = self.impact("core/")
        self.assertEqual((len(data["users"]), len(data["criteria"]) + data["criteria_more"], len(data["decisions"]) + data["decisions_more"]), (260, 130, 130))
        cut = mcp.call(self.root, "graph", {"start": "core/", "direction": "in"})
        self.assertEqual((len(cut["criteria"]), cut["criteria_more"], len(cut["decisions"]), cut["decisions_more"]), (mcp.MOST, 130 - mcp.MOST) * 2)


class TheLengthOfAnAnswer(unittest.TestCase):
    def test_it_is_never_over_its_limit(self):
        """With no tests, and whatever the length of each path is."""
        for length in range(8, 60):
            for holds in ({}, {"inside": 3}):
                users = [{"path": f"{'x' * length}{n:03}.py", "line": 1, "symbol": "", "uses": "it", "how": "calls", "by": "link", "of": "core/it.py"} for n in range(200)]
                text = render.impacted({"start": "core", "path": "core/", "nodes": [{"id": "core", "state": "observed"}], "symbols": [], "users": users, "could_use": [], "not_looked_for": None, "tests": [], **holds}, "core/", [])
                self.assertLessEqual(len(text) + 1, 1500)
                self.assertTrue(text.endswith("\nTests: none linked to it"))


class WhatOneAnswerReads(Outside, Fixture):
    """An answer opens who writes what was asked, and not the whole project; and two of them are the same text."""

    run_cli = CodeMap.run_cli

    def test_only_who_writes_it_is_opened(self):
        self.write("core.py", "def run():\n    return 1\n\n\ndef own():\n    return 3\n")  # each part has one of its own
        self.write("use.py", "import core\n\nhold(core.run)\n")
        self.write("core.ts", "export function walk() {}\n")
        self.write("use.ts", "import { walk } from './core'\n\nhold(walk)\n")
        self.write("box.py", "def unused():\n    return 1\n")
        self.write("names.py", "PARTS = ['box', 'box:unused']\n")
        for n in range(40):
            self.write(f"many/part_{n:02}.py", "# run() and walk()\nrunning = 'nothing'\nbox = 'box of nothing'\n\n\ndef own():\n    return 2\n")
            self.write(f"many/part_{n:02}.ts", "export const walk = 2\n")
        self.run_cli("index")
        opened, text = set(), graph._Map.text
        with patch.object(graph._Map, "text", lambda m, ref: opened.add(ref) or text(m, ref)):
            for argv, files in ((("search", "run"), {"core.py", "use.py"}), (("impact", "core.py"), {"use.py"}), (("impact", "core.ts"), {"core.ts"}), (("search", "nothing_has_it"), set()),
                                (("impact", "box.py"), {"names.py"})):
                opened.clear()
                self.assertIn(argv[1], self.run_cli(*argv))
                self.assertLessEqual(opened, {f"file:root:{file}" for file in files}, argv)

    def test_the_map_of_the_start_has_one_order(self):
        names = [f"folder_{letter}" for letter in "qzmbxaktwcor"]
        for name in names:
            self.write(f"{name}/one.py", "x = 1\n")
        self.write("zz_most/one.py", "x = 1\n")
        self.write("zz_most/two.py", "x = 2\n")
        self.run_cli("index")
        with connect(self.ws) as db:
            line = next(line for line in graph.project_map(db, self.ws).split("\n") if "folders: " in line)
        self.assertEqual(line.strip(), "folders: zz_most/ (2), " + ", ".join(f"{name}/ (1)" for name in sorted(names)))


if __name__ == "__main__":
    unittest.main()
