"""The example projects say the truth of themselves, and the index finds what they import."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from collections import defaultdict
from contextlib import contextmanager
from functools import cache
from pathlib import Path, PurePosixPath
from posixpath import dirname, join, normpath
from unittest.mock import patch

from atipspec.delivery import parse_spec
from atipspec.harness.service import execute
from atipspec.harness.workspace import Workspace
from tests.example_projects import ENOUGH, EXAMPLES, LEFT, NAMES, SCRIPTS, figures, measure, pairs, python_imports, script_imports, texts, truth

CODE = (".py", *SCRIPTS)
PAGES = (".atipspec/specs/", ".atipspec/drafts/")
measure = cache(measure)


def is_test(path):
    return bool(re.search(r"(?:^|/)test_[^/]+\.py$|\.test\.tsx?$", path))


def address(heading):
    """The end of a link to a section."""
    return re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")


def circles(depends):
    """The groups whose members reach each other."""
    def reached(start):
        seen, left = set(), [start]
        while left:
            new = depends.get(left.pop(), set()) - seen
            seen |= new
            left += new
        return seen
    reach = {one: reached(one) for one in depends}
    return sorted({tuple(sorted(other for other in reach if other in reach[one] and one in reach[other])) for one in reach if one in reach[one]})


class Example:
    """One project with its truth, and what can be worked out again from its files."""

    def __init__(self, name):
        self.name, self.said, self.files = name, truth(name), texts(name)
        self.pairs = pairs(self.said)
        self.pages = {path: text for path, text in self.files.items() if path.startswith(PAGES)}
        self.documents = {path: text for path, text in self.files.items() if path.endswith(".md")}
        self.parts = [dirname(path) for path in self.files if path.endswith("/package.json")]

    def part(self, file):
        """The component of a file: the package it is in, or its folder."""
        return next((part for part in self.parts if file.startswith(part + "/")), dirname(file) or ".")

    def fitting(self, file, says):
        """The files that fit a name that is worked out while it runs; in Python, with the function that is called on it."""
        if "{" not in says:
            return []
        shape = re.sub(r"\$?\{.+?\}", "*", re.search(r"""(["`])(.+)\1""", says)[2])
        called = re.search(re.escape(says) + r"\.(\w+)\(", self.files[file])
        ways = [join(dirname(file), shape)]
        if file.endswith(".py"):
            ways = [join(root, shape.replace(".", "/") + ".py") for root in self.said["roots"]]
        names = [re.escape(normpath(way)).replace(r"\*", "[^/]+") for way in ways]
        return [path for path, text in self.files.items() if any(re.fullmatch(name, path) for name in names)
                and (not called or f"def {called[1]}(" in text)]

    def is_about(self, path, words, part):
        """Whether the component says these words of itself, their line names it, or they are of a page that names its code."""
        line = next(line for line in self.files[path].split("\n") if words in line)
        code = [code for criterion in self.criteria({path: self.files[path]}).values() for code in criterion.code] if path in self.pages else ()
        return bool(self.part(path) == part or re.search(rf"\b{PurePosixPath(part).name}\b", line)
                    or any(one.startswith(part + "/") for one in code))

    def depends(self):
        found = {self.part(path): set() for path in self.files if path.endswith(CODE)}
        for file, target in self.pairs:
            if target.endswith(CODE) and self.part(file) != self.part(target):
                found[self.part(file)].add(self.part(target))
        return found

    def reaching(self, files):
        """The files that import one of these, and the others that get to one through them."""
        near = {file for file, target in self.pairs if target in files}
        every, left = set(near), list(near)
        while left:
            one = left.pop()
            new = {file for file, target in self.pairs if target == one} - every
            every |= new
            left += new
        return near, every - near

    def criteria(self, pages=None):
        return {f"{page} {one.id}": one for page, text in (pages or self.pages).items() for one in parse_spec(text).criteria}

    def citing(self, ident):
        """The code that has an ID as a word: FR-1 is not in FR-10."""
        return [path for path, text in self.files.items() if path.endswith(CODE) and re.search(rf"(?<![\w-]){ident}(?![\w-])", text)]

    def with_added(self):
        """The pages as they will be with what 1.0 cannot write and with the draft."""
        added = self.said["requirements"]["added"]
        later = {page: self.pages[page] + "\n".join(lines) + "\n" for page, lines in added.get("later", {}).items()}
        return {**self.pages, **later, **{page: "\n".join(lines) + "\n" for page, lines in added.get("draft", {}).items()}}

    def technologies(self):
        """{what it is built with: the files that declare it}, and the same of what is only for its development."""
        used, own = (defaultdict(list), defaultdict(list)), set()
        for path, text in self.files.items():
            if PurePosixPath(path).name == "package.json":
                own.add(json.loads(text)["name"])
                for found, key in zip(used, ("dependencies", "devDependencies")):
                    for name in json.loads(text).get(key, ()):
                        found[name].append(path)
            elif PurePosixPath(path).name == "pyproject.toml":
                for wanted in tomllib.loads(text)["project"]["dependencies"]:
                    used[0][re.match(r"[\w-]+", wanted)[0]].append(path)
        return [{name: paths for name, paths in found.items() if name not in own} for found in used]

    def known(self, wanted, pages):
        """(row, what names it, its criteria, the code that cites it) of a requirement, with these pages."""
        ident, heading = wanted["id"], f"{wanted['id']}: {wanted['title']}" if wanted["id"] else wanted["title"]
        link = re.compile(rf"{re.escape(wanted['document'])}#{address(heading)}(?![\w-])")
        own = ident and ident not in self.said["requirements"]["repeated"] and re.compile(rf"(?<![\w-]){ident}(?![\w-])")

        def names(text):
            return bool(link.search(text) or own and own.search(text))

        by, criteria = [], {}
        for page, text in pages.items():
            spec = parse_spec(text)
            under = [item for item in spec.requirements if names(item.title + "\n" + "\n".join(item.body))]
            by += [f"{page} {item.id}" for item in under] or [page] * names(text)
            for item in under or spec.requirements * names(text):
                for criterion in item.criteria:
                    criteria[f"{page} {criterion.id}"] = (
                        "proposed" if page.startswith(".atipspec/drafts/") else "with a test" if criterion.tests
                        else "for later" if item.title.endswith("(for later)") else "without a test")
        cited = self.citing(ident) if own else []
        row = ("a page names it" if by else "only a test names it" if cited and all(map(is_test, cited)) else "only the code names it" if cited
               else "nothing names it" if own else "not known")
        return row, by, criteria, cited

    def rule(self, page, ident):
        return next(rule for rule in self.said["rules"] if (rule["at"][0], rule["id"]) == (page, ident))

    def section(self, about):
        """The text under a heading, as `docs/page.md#the-heading` names it."""
        page, _, wanted = about.partition("#")
        parts = re.split(r"(?m)^#+ (.+)\n", self.files[page])
        return next(text for heading, text in zip(parts[1::2], parts[2::2]) if address(heading) == wanted)


@cache
def examples():
    return [Example(name) for name in NAMES]


def asked(*kinds, where="questions", there=False):
    """``there``: only what is about something that the project has."""
    return [(one, question) for one in examples() for question in one.said[where]
            if question["kind"] in kinds and not (there and question.get("about", "") is None)]


class TheTruth(unittest.TestCase):
    def test_they_are_small_and_have_nothing_that_is_made(self):
        for one in examples():
            with self.subTest(one.name):
                self.assertTrue(15 <= len(one.files) <= 40, len(one.files))
                self.assertEqual([path for path, text in one.files.items() if "\r" in text or not text.endswith("\n") and text], [])
                self.assertEqual([path for path in one.files if path.endswith((".db", "workspace.json")) or "/dist/" in path], [])
                self.assertEqual(any(path.endswith(CODE) for path in one.files), one.name != "pool")

    def test_what_a_computer_leaves_in_a_folder_is_not_read(self):
        with tempfile.TemporaryDirectory() as folder, patch("tests.example_projects.EXAMPLES", Path(folder)):
            (Path(folder) / "pool/__pycache__").mkdir(parents=True)
            for file, said in {"__pycache__/prices.pyc": b"\xff", ".DS_Store": b"\xff", "prices.md": b"# Prices\n"}.items():
                (Path(folder) / "pool" / file).write_bytes(said)
            self.assertEqual(texts("pool"), {"prices.md": "# Prices\n"})

    def test_every_import_is_there_and_reaches_what_it_says(self):
        for one in examples():
            with self.subTest(one.name):
                found = python_imports(one.name, one.said["roots"]) if "roots" in one.said else script_imports(one.name)
                inside = {row for row in found if row[3] in one.files}
                self.assertEqual({(file, *row) for file, rows in one.said["imports"].items() for row in rows}, inside)
                external = defaultdict(set)
                for file, _, _, module in found - inside:
                    if module:
                        external[module].add(file)
                self.assertEqual({module: set(files) for module, files in one.said["external"].items()}, external)
                unknown = {(row["file"], row["line"], row["says"]) for row in one.said["unknown"]}
                for file, line, says in unknown:
                    self.assertIn(says, one.files[file].split("\n")[line - 1])
                self.assertEqual(unknown, {row[:3] for row in found if row[3] is None})
                for row in one.said["unknown"]:
                    self.assertEqual(row["could_be"], one.fitting(row["file"], row["says"]))

    def test_what_looks_like_an_import_and_is_none(self):
        for one in examples():
            with self.subTest(one.name):
                found = {(path, number, match[1]) for path, text in one.files.items() if path.endswith(SCRIPTS)
                         for number, line in enumerate(text.split("\n"), 1) if (match := re.match(r"""(?://.*\bfrom |vi\.mock\()"(\.[^"]+)\"""", line))}
                self.assertEqual({(row["file"], row["line"], row["says"]) for row in one.said["not_imports"]}, found)
                for row in one.said["not_imports"]:
                    self.assertEqual(normpath(join(dirname(row["file"]), row["says"])), row["names"].partition(".")[0])
                    self.assertIn(row["names"], one.files)
                    self.assertNotIn((row["file"], row["names"]), one.pairs)

    def test_what_is_external_is_declared(self):
        for one in examples():
            with self.subTest(one.name):
                outside = {name for name in one.said["external"] if name not in sys.stdlib_module_names and not name.startswith("node:")}
                self.assertLessEqual(outside, set().union(*one.technologies()))

    def test_library_works(self):
        ran = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=EXAMPLES / "library",
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("Ran 11 tests", ran.stderr)

    def test_what_each_project_is_there_for(self):
        library, boxes, meals = map(Example, ("library", "boxes", "meals"))
        users = {file for file, target in library.pairs if target == "backend/shared/tenant.py"}
        self.assertGreaterEqual(len(users), 12)
        self.assertIn("backend/notices/email.py", library.files)  # as the one of Python, and so is loans/calendar.py
        self.assertIn("tools/markdown.py", library.files)  # as a library that it uses
        self.assertTrue({"email", "calendar", "markdown"} <= library.said["external"].keys())
        says = {row[1] for one in (boxes, meals) for rows in one.said["imports"].values() for row in rows}
        for how in ("@boxes/dates", "@boxes/pricing/vat", "@shop/orders", "~/today.js", "./week.js", "./basket", "@/pages/WeekPage", "./Card.css"):
            self.assertIn(how, says)
        word = {path for path, text in meals.files.items() if path.endswith(CODE) and re.search(r"\bCard\b", text)}
        self.assertEqual({file for file, target in meals.pairs if target == "src/components/Card.tsx"}, {"src/components/RecipeList.tsx"})
        self.assertGreater(len(word), 7)

    def test_the_pages_are_in_the_format_of_now(self):
        for one in examples():
            with self.subTest(one.name):
                for page, text in one.with_added().items():
                    spec = parse_spec(text)
                    self.assertEqual(spec.problems, [], page)
                    self.assertTrue(spec.criteria and spec.capability, page)
                for criterion in one.criteria().values():
                    for named in criterion.tests + criterion.code:
                        path, *names = named.split("::")
                        for name in names:
                            self.assertRegex(one.files[path], rf"(?:class|def|function) {name}\b|it\(\"{name}\"", named)

    # The six questions.

    def test_where_it_is_done(self):
        for one, question in asked("where"):
            with self.subTest(question["asks"]):
                about, _, ident = question["about"].partition(" ")
                if criterion := one.criteria().get(question["about"]):
                    code = criterion.code
                else:
                    said = one.section(about) if "#" in about else one.files[about].split("\n")[one.rule(about, ident)["at"][1] - 1]
                    code = [path for path in one.files if path.endswith(CODE) and path in said]
                self.assertEqual(question["code"], code)
                self.assertEqual(question["cited_in"], one.citing(ident) if ident else [])

    def test_what_a_function_covers(self):
        for one, question in asked("covers", there=True):
            with self.subTest(question["asks"]):
                named = {key: criterion.code for key, criterion in one.criteria().items()}
                about = question["about"]
                self.assertEqual(question["names_it"], sorted(key for key, code in named.items() if about in code))
                self.assertEqual(question["names_its_file"], sorted(key for key, code in named.items() if about.partition("::")[0] in code))

    def test_who_names_a_contract(self):
        for one, question in asked("contract", there=True):
            with self.subTest(question["asks"]):
                about = question["about"]
                self.assertEqual(question["named_in"], sorted(path for path, text in one.files.items() if about in text))
                self.assertIn("openapi", one.files[about])

    def test_which_tests_back_it(self):
        for one, question in asked("tests"):
            with self.subTest(question["asks"]):
                about = question["about"]
                tests = [path for path in one.files if is_test(path) and path in one.section(about)] if "#" in about else one.criteria()[about].tests
                self.assertEqual(question["tests"], tests)

    def test_what_a_change_touches(self):
        for one, question in asked("impact"):
            with self.subTest(question["asks"]):
                about = question["about"]
                inside = {path for path in one.files if path == about or about.endswith("/") and path.startswith(about)}
                near, far = one.reaching(inside)
                self.assertEqual(question["used_by"], sorted(near - inside))
                self.assertEqual(question["tests"], sorted(filter(is_test, near)))
                replaced = {row["file"] for row in one.said["not_imports"] if row["names"] == about}  # by the test, with something else
                self.assertEqual(question["tests_through"], sorted(filter(is_test, far - replaced)))
                self.assertEqual(question.get("may_also", []), sorted(filter(is_test, far & replaced)))
                self.assertEqual(question["named_by"], [path for path, text in one.documents.items() if about in text])
                if "#" in about:
                    wanted = next(each for each in one.said["requirements"]["each"] if f"{each['document']}#{address(each['title'])}" == about)
                    criteria = one.known(wanted, one.pages)[2]
                else:
                    criteria = [key for key, criterion in one.criteria().items() if inside & {code.partition("::")[0] for code in criterion.code}]
                self.assertEqual(question["criteria"], sorted(criteria))
                if "never" in question:  # they write its name, and do not use it
                    name = PurePosixPath(about).stem
                    users = {path for path, text in one.files.items() if path.endswith(CODE) and re.search(rf"\b{name}\b", text)}
                    self.assertEqual(question["never"], sorted(users - {about, *question["used_by"]}))

    def test_why_and_what_for_are_written_or_nobody_wrote_them(self):
        for where in ("questions", "architecture"):
            for one, question in asked("why", "for", where=where):
                with self.subTest(question["asks"]):
                    self.assertNotEqual(bool(question.get("written")), bool(question.get("nobody")))
                    for path, words in question.get("written", ()):
                        self.assertIn(words, one.files[path])
                        if question["kind"] == "for" and question["about"]:
                            self.assertTrue(one.is_about(path, words, question["about"]), words)
                    if question.get("date"):
                        self.assertIn(f"\ndate: {question['date']}\n", one.files[question["written"][0][0]])
                    for words in question.get("nobody", ()):
                        self.assertEqual([path for path, text in one.documents.items() if words.lower() in text.lower()], [], words)
                    if "nobody" in question and question["kind"] == "for":  # nor does the component say it of itself
                        self.assertIn(PurePosixPath(question["about"]).name, question["nobody"])
                        own = [text for path, text in one.files.items() if one.part(path) == question["about"]]
                        self.assertEqual([text for text in own if re.match(r'\s*(?:"""|#|/\*|//)', text) or '"description"' in text], [])
        for one in examples():
            with self.subTest(one.name):
                self.assertGreaterEqual(sum("nobody" in question for question in one.said["architecture"]), 2)

    def test_all_six_are_asked_of_each_project_and_twelve_of_its_architecture(self):
        for one in examples():
            with self.subTest(one.name):
                self.assertEqual({question["kind"] for question in one.said["questions"]}, {"where", "covers", "contract", "tests", "why", "impact"})
                self.assertEqual(len({question["asks"] for question in one.said["architecture"]}), 12)
                self.assertEqual({question["kind"] for question in one.said["architecture"]},
                                 {"components", "for", "depends_on", "used_by", "cycles", "technologies", "why"} - ({"used_by"} if one.name == "pool" else set()))

    def test_what_is_asked_about_is_there(self):
        for where in ("questions", "architecture"):
            for one, question in asked("where", "covers", "contract", "tests", "why", "impact", "for", "depends_on", "used_by", where=where):
                with self.subTest(question["asks"]):
                    about = question["about"]
                    if about and about.startswith(".atipspec/specs/"):
                        self.assertIn(about, one.criteria())
                    elif about and "#" in about:
                        self.assertTrue(one.section(about).strip())
                    elif about and " " in about:
                        self.assertTrue(one.rule(*about.split(" ")))
                    elif about:
                        path, _, name = about.partition("::")
                        self.assertIn(path.rstrip("/"), {*one.files, *one.depends(), *one.technologies()[0]})
                        self.assertIn(name, one.files.get(path, ""))

    def test_what_is_not_there_yet_has_no_answer_to_compare(self):
        for one in examples():
            for question in one.said["questions"] + one.said["architecture"]:
                if question.get("about", "") is None:
                    with self.subTest(question["asks"]):
                        says = question.keys() - {"kind", "asks", "about"}
                        self.assertIn(says, ({"written"}, {"nobody"}, {"unknown"}))
                        for path, words in question.get("written", ()):
                            self.assertIn(words, one.files[path])

    # The architecture.

    def test_the_components_and_who_depends_on_whom(self):
        for one, question in asked("components", "depends_on", "used_by", "cycles", where="architecture", there=True):
            with self.subTest(question["asks"]):
                depends, about = one.depends(), question.get("about")
                right = {"components": [*depends], "cycles": [list(circle) for circle in circles(depends)], "depends_on": [*depends.get(about, ())],
                         "used_by": [part for part in depends if about in depends[part]]}[question["kind"]]
                also = question.get("may_also", [])
                self.assertEqual(sorted(question["answer"] + also), sorted(right))
                self.assertEqual([part for part in question.get("never", ()) if part in right], [])
                for path, words in question.get("written", ()):
                    self.assertIn(words, one.files[path])

    def test_what_it_is_built_with(self):
        for one, question in asked("technologies", where="architecture"):
            with self.subTest(question["asks"]):
                self.assertEqual([question["answer"], question["for_development"]], one.technologies())

    # The documents.

    def test_the_rules_are_where_it_says(self):
        shape = {"section": r"#+ {}: {}", "list": r"- {}: {}", "table": r"\| {} \| {}"}
        for one in examples():
            with self.subTest(one.name):
                for rule in one.said["rules"]:
                    path, line = rule["at"]
                    self.assertRegex(one.files[path].split("\n")[line - 1], shape[rule["form"]].format(rule["id"], re.escape(rule["title"])))
                    self.assertEqual(rule["cited_in"], one.citing(rule["id"]))
                numbered = {(path, number) for path, text in one.documents.items() if path.startswith("docs/")
                            for number, line in enumerate(text.split("\n"), 1) if re.match(r"(?:#+|-|\|) (?:AD|P)-\d+", line)}
                self.assertEqual(numbered, {tuple(rule["at"]) for rule in one.said["rules"]})

    def test_what_is_known_of_each_requirement(self):
        for one in examples():
            with self.subTest(one.name):
                said = one.said["requirements"]
                for wanted in said["each"]:
                    with self.subTest(wanted["title"]):
                        heading = one.files[wanted["document"]].split("\n")[wanted["line"] - 1]
                        self.assertEqual(heading.lstrip("# "), (wanted["id"] + ": " if wanted["id"] else "") + wanted["title"])
                        row, by, criteria, cited = one.known(wanted, one.with_added())
                        self.assertEqual((wanted["row"], wanted.get("named_by", []), wanted.get("criteria", {})), (row, by, criteria))
                        self.assertEqual(wanted.get("cited_in", []), cited if row.startswith("only") else [])
                        self.assertEqual(wanted.get("before", row), one.known(wanted, one.pages)[0])
                        self.assertEqual("built_in" in wanted, row == "nothing names it")
                        self.assertLessEqual(set(wanted.get("built_in", ())), one.files.keys())
                agreed = {key for key in one.criteria(one.with_added()) if "/drafts/" not in key} | {path for path in one.files if "/decisions/" in path}
                self.assertEqual(set(said["added"].get("accepted", agreed)), agreed)
                asks = {(path, match[1]) for path in said["documents"] for match in re.finditer(r"(?m)^##+ (.+)\n\n(?!#)", one.files[path])}
                self.assertEqual(asks, {(wanted["document"], (wanted["id"] + ": " if wanted["id"] else "") + wanted["title"]) for wanted in said["each"]})

    def test_library_has_every_row_of_what_can_be_said_of_a_requirement(self):
        each = truth("library")["requirements"]["each"]
        self.assertEqual({wanted["row"] for wanted in each},
                         {"a page names it", "only the code names it", "only a test names it", "nothing names it", "not known"})
        states = {state for wanted in each for state in wanted.get("criteria", {}).values()}
        self.assertEqual(states, {"with a test", "without a test", "for later", "proposed"})
        # Of two that nothing names, one is built: so nobody can say that it is missing.
        self.assertEqual([wanted["built_in"] for wanted in each if "built_in" in wanted], [[], ["backend/reports.py"]])

    def test_what_is_numbered_twice_or_nowhere(self):
        for one in examples():
            with self.subTest(one.name):
                said, defined = one.said["requirements"], defaultdict(list)
                for wanted in said["each"]:
                    if wanted["id"]:
                        defined[wanted["id"]].append(wanted["document"])
                self.assertEqual(said["repeated"], {ident: {"documents": paths, "cited_in": one.citing(ident)}
                                                    for ident, paths in defined.items() if len(paths) > 1})
                code = "\n".join(text for path, text in one.files.items() if path.endswith(CODE))
                nowhere = set(re.findall(r"(?<![\w-])(?:FR|REQ)-\d+(?![\w-])", code)) - defined.keys()
                self.assertEqual(said["cited_and_in_no_document"], {ident: one.citing(ident) for ident in nowhere})


class WhatTheIndexFinds(unittest.TestCase):
    """What the index has stored, and who imports each file when it is asked. The same link answers both."""

    def test_it_finds_what_they_import_and_nothing_else(self):
        for name in NAMES[:3]:
            with self.subTest(name):
                now = measure(name)
                print("\n" + figures(name, now))
                for what in ("stored", "asked"):
                    self.assertGreaterEqual(now[what]["found"] / now["all"], ENOUGH, what)
                    self.assertEqual(now[what]["wrong"], [], what)

    def test_a_library_and_what_nobody_can_know_are_told_apart(self):
        for name in NAMES[:3]:
            with self.subTest(name):
                now, said = measure(name), truth(name)
                self.assertEqual(now["libraries"], {library: set(files) for library, files in said["external"].items()})
                self.assertEqual(now["unknown"].keys(), {(row["file"], row["line"]) for row in said["unknown"]})
                for row in said["unknown"]:
                    could = now["unknown"][row["file"], row["line"]]
                    self.assertLessEqual(set(row["could_be"]), could)  # of Python, it does not look at whether they have the function
                    self.assertEqual({dirname(file) for file in could}, {dirname(file) for file in row["could_be"]})

    def test_documents_alone_import_nothing(self):
        nothing = {"found": 0, "wrong": []}
        self.assertEqual(measure("pool"), {"all": 0, "stored": nothing, "asked": nothing, "libraries": {}, "unknown": {}})


class WhatImpactSays(unittest.TestCase):
    """Of each folder, and of each file that the truth asks about: who uses it from outside, the tests that get to it, its criteria and its decisions."""

    @contextmanager
    def asking(self, one):
        """A copy of a project, and what `impact` says of a path of it."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / one.name
            shutil.copytree(EXAMPLES / one.name, root, ignore=shutil.ignore_patterns(*LEFT))
            ws = Workspace.initialize(root)
            yield lambda path: execute(ws, "graph", start=path, direction="in")

    def users(self, one, said, by=("link", "name")):
        return sorted({user["path"] for user in said["users"] if user["path"] in one.files and user["by"] in by and not user["path"].startswith(".atipspec/")})

    def test_each_folder(self):
        seen = 0
        for one in examples():
            with self.asking(one) as ask:
                for folder in sorted({f"{parent}/" for path in one.files for parent in map(str, PurePosixPath(path).parents) if parent != "." and not parent.startswith(".atipspec")}):
                    with self.subTest(one.name, folder=folder):
                        said, inside = ask(folder), {path for path in one.files if path.startswith(folder)}
                        near, far = one.reaching(inside)
                        self.assertEqual((said["path"], said["inside"]), (folder, len(inside)))
                        self.assertEqual(self.users(one, said), sorted(near - inside))
                        self.assertEqual([user["of"] for user in said["users"] if user["of"] not in inside], [])
                        self.assertEqual(sorted(filter(is_test, (test["path"] for test in said["tests"]))), sorted(filter(is_test, near)))
                        self.assertEqual(sorted(filter(is_test, said["tests_through"])), sorted(filter(is_test, far)))
                        unknown = {row["file"] for row in one.said["unknown"] if inside & {*row["could_be"]}} - inside - near
                        self.assertLessEqual(unknown, {user["path"] for user in said["could_use"]})
                        criteria = {key for key, criterion in one.criteria().items() if inside & {name.partition("::")[0] for name in criterion.code + criterion.tests}}
                        self.assertEqual({f"{its['path']} {ac}" for its in said["criteria"] for ac in its["criteria"]}, criteria)
                        pages = {PurePosixPath(key.partition(" ")[0]).stem for key in criteria}
                        decided = {path for path, text in one.files.items() if path.startswith(".atipspec/decisions/")
                                   and (folder in text or pages & set(re.search(r"(?m)^affects: \[(.*)\]$", text)[1].split(", ")))}
                        self.assertEqual({its["path"] for its in said["decisions"]}, decided)
                        self.assertEqual({its["agreed"] for its in said["decisions"]} - {False}, set())  # a page that says that it is accepted is no yes
                        seen += bool(near - inside) + bool(criteria) + bool(decided)
        self.assertGreater(seen, 30)

    def test_what_the_truth_asks_about(self):
        for one in examples():
            with self.asking(one) as ask:
                for question in one.said["questions"]:
                    if question["kind"] == "impact" and "#" not in question["about"]:
                        with self.subTest(question["asks"]):
                            said = ask(question["about"])
                            self.assertEqual(self.users(one, said, by=("link",)), question["used_by"])
                            self.assertEqual(set(self.users(one, said)) & {*question.get("never", ())}, set())
                            if question["about"].endswith((".ts", ".tsx")):
                                self.assertEqual(self.users(one, said), question["used_by"])
                            if "tests_through" in said:
                                self.assertEqual(said["tests_through"], question["tests_through"])


if __name__ == "__main__":
    unittest.main()
