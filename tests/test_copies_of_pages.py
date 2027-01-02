"""What each specification said before an action is copied, to put it back if nobody accepted what the action wrote in it. In a project with
many, those that nobody touched are not read again each time, and what waits for a yes is looked at once. What is put back is the same."""

from __future__ import annotations

import os
import shutil
import time
import unittest
from contextlib import ExitStack, nullcontext, suppress
from pathlib import Path
from unittest.mock import patch

from atipspec.harness import drafts, specs
from tests import test_daily_flow as daily

WORD = ("price", "order", "client", "invoice", "stock", "return", "shift")
MORE = "- AC-003: the price of a day is never below zero\n"


def page(number, more=""):
    area = f"{WORD[number % len(WORD)]}-{number}"
    return f"""---
capability: {area}
---

# The {area}

## Goal

Whoever works with the {area} knows what happens with it.

## Out of scope

What others do with it.

## Where it fits

`area/a{number}.py`.

## Risks

None.

## Requirements

### REQ-001: The {area}

- AC-001: the {area} is kept for ninety days, and after that only the total of each month stays
  - Test: tests/test_a{number}.py::test_kept
  - Code: area/a{number}.py#kept
- AC-002: nobody sees the {area} of another shop, whoever asks for it and whatever they know of it
  - Test: tests/test_a{number}.py::test_seen
  - Code: area/a{number}.py#seen
{more}"""


def code(number, days=90, note=""):
    return f"def kept(days):\n{note}    return days < {days}\n\n\ndef seen(shop, its):\n    return shop == {number} and its == {number}\n"


def place(number, folder="specs"):
    return f".atipspec/{folder}/a{number}.md"


class Pages(daily.Daily):
    PAGES = 12

    def setUp(self):
        super().setUp()
        for number in range(self.PAGES):
            self.write(place(number), page(number))
            self.write(f"area/a{number}.py", code(number))
            self.write(f"tests/test_a{number}.py", f"from area.a{number} import kept, seen\n\n\ndef test_kept():\n    assert kept(1)\n\n\ndef test_seen():\n    assert seen({number}, {number})\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "pages")
        self.command("index")

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8") if (self.root / path).is_file() else None

    def old(self):
        """As pages that are there since before: what was written a moment ago is read until its date says something."""
        for path in (self.root / ".atipspec/specs").glob("*.md"):
            os.utime(path, (time.time() - 60,) * 2)
        self.command("index")

    def reads(self, act):
        """The pages, and their copies, that are read while something happens."""
        found, real = [], Path.read_bytes

        def read(how):
            def reads(path, *mode):
                if Path(path).suffix == ".md" and Path(path).parent.name in ("specs", "root"):
                    found.append(Path(path).name)
                return how(path, *mode)
            return reads
        with patch.object(Path, "read_bytes", read(real)), patch.object(drafts, "open", read(open), create=True):
            act()
        return found


for inherited in [name for name in dir(daily.Daily) if name.startswith("test_")]:
    setattr(Pages, inherited, None)


class Full:
    """A file in a disk that has room for a part of it."""

    def __init__(self, stream):
        self.stream = stream

    def __enter__(self):
        return self

    def write(self, said):
        self.stream.write(said[:20])
        raise OSError(28, "No space left on device")

    def __exit__(self, *_):
        self.stream.close()


class WhoReadsThem(Pages):
    """A page that nobody touched is not read again before an action, nor after it."""

    def test_what_nobody_touched_is_not_read(self):
        self.old()
        with patch.object(drafts, "_settled", return_value=True):
            self.prompt("Keep the prices for a hundred days")
            self.assertEqual({*self.reads(lambda: self.edit("area/a0.py", code(0, 100)))}, {f"a{n}.md" for n in range(self.PAGES)})  # once, to have them
            for act in (lambda: self.edit("area/a0.py", code(0, 120)), lambda: self.shell("python3 tools/look.py")):
                self.assertLessEqual({*self.reads(act)}, {"a0.md"})  # the one that names what changes

    def test_what_was_written_a_moment_ago_is_read_until_its_date_says_something(self):
        self.prompt("Keep the prices for a hundred days")
        self.edit("area/a0.py", code(0, 100))
        self.assertIn(f"a{self.PAGES - 1}.md", self.reads(lambda: self.edit("area/a0.py", code(0, 120))))

    def test_what_changed_with_the_same_size_is_seen(self):
        self.old()
        self.hook("SessionStart", "claude-1", source="startup")
        with patch.object(drafts, "_settled", return_value=True):
            kept = drafts.keep(self.ws, specs.asks_more, ())
            self.assertEqual(kept, [])
            stat = (self.root / place(3)).stat()
            self.write(place(3), page(3).replace("ninety days", "eighty days"))
            os.utime(self.root / place(3), ns=(stat.st_atime_ns, stat.st_mtime_ns + (1000 if os.name == "nt" else 0)))  # there, only the date says it
            self.assertEqual(drafts.set_aside(self.ws, specs.asks_more), [f"file:root:{place(3)}"])
        self.assertEqual(self.read(place(3)), page(3))
        self.assertIn("eighty days", self.read(place(3, "drafts")))

    def test_a_copy_that_another_version_wrote_is_read(self):
        self.old()
        with patch.object(drafts, "_settled", return_value=True):
            drafts.keep(self.ws, specs.asks_more, ())
            self.write(".atipspec/state/pages/root/a3.md", "another thing\n")
            drafts.keep(self.ws, specs.asks_more, ())
        self.assertEqual(self.read(".atipspec/state/pages/root/a3.md"), page(3))

    def test_the_first_time_all_or_none(self):
        """Whatever stops it half way, no copy says less than its page."""
        folder, written = self.root / ".atipspec/state/pages", []

        def full(path, mode):  # the disk, half way
            written.extend([path] * (mode == "wb"))
            return Full(open(path, mode)) if len(written) == 5 and mode == "wb" else open(path, mode)

        def copies():
            return {path.name: path.read_text(encoding="utf-8") for path in (folder / "root").glob("*.md")}

        pages = {f"a{number}.md": page(number) for number in range(self.PAGES)}
        for name, failures in {"another session did it": [patch.object(os, "rename", side_effect=PermissionError)],
                               "it is stopped": [patch.object(os, "rename", side_effect=KeyboardInterrupt)],
                               "the disk is full": [patch.object(drafts, "open", full, create=True), patch.object(drafts, "atomic", side_effect=OSError)]}.items():
            with self.subTest(name):
                shutil.rmtree(folder, ignore_errors=True)
                with suppress(KeyboardInterrupt, OSError), ExitStack() as stack:
                    for failure in failures:
                        stack.enter_context(failure)
                    drafts.keep(self.ws, specs.asks_more, ())
                self.assertEqual(copies(), {name: pages[name] for name in copies()})
                drafts.keep(self.ws, specs.asks_more, ())
                self.assertEqual(copies(), pages)
                self.assertEqual([path.name for path in folder.glob(".atipspec-half-*")], [])

    def test_a_copy_that_the_disk_lost_is_no_page(self):
        """A machine stopped after the copies were made and before the disk had them: a page does not become empty. Not even one that was written
        just before the first copy. One that was empty is."""
        for age in ("since before", "a moment ago"):
            for actions in (1, 2):
                with self.subTest(age, actions=actions):
                    self.setUp()
                    self.write(place(4), "")
                    with patch.object(drafts, "_settled", return_value=True) if age == "since before" else nullcontext():
                        for _ in range(actions):
                            drafts.keep(self.ws, specs.asks_more, ())
                        (self.root / ".atipspec/state/pages/root/a3.md").write_bytes(b"")
                        for number in (3, 4):
                            self.write(place(number), page(number, MORE))
                        self.assertEqual(drafts.set_aside(self.ws, specs.asks_more), [f"file:root:{place(number)}" for number in (3, 4)])
                    for number, was in ((3, page(3)), (4, "")):
                        self.assertEqual((self.read(place(number)), self.read(place(number, "drafts"))), (was, page(number, MORE)))

    def test_the_first_page_that_one_session_writes_while_another_one_looks(self):
        """It was not there when that action began, and nobody accepted it: who looks meanwhile does not make it what there was."""
        shutil.rmtree(self.root / ".atipspec/specs")
        shutil.rmtree(self.root / ".atipspec/state/pages", ignore_errors=True)
        self.command("index")
        ref = f"file:root:{daily.SPEC}"
        drafts.keep(self.ws, specs.asks_more, [ref])
        self.write(daily.SPEC, page(1))
        drafts.keep(self.ws, None, ())  # a session whose client does not say who writes
        self.assertEqual(drafts.set_aside(self.ws, specs.asks_more, [ref]), [ref])
        self.assertIsNone(self.read(daily.SPEC))


class ManyDrafts(Pages):
    PAGES = 3

    def test_the_folders_are_looked_at_once(self):
        for count in (4, 40):
            for number in range(count):
                self.write(place(number, "drafts"), page(number))
            looked = []
            real = os.listdir, os.scandir
            with patch.object(os, "listdir", lambda path: looked.append(path) or real[0](path)), patch.object(os, "scandir", lambda path: looked.append(path) or real[1](path)):
                self.assertEqual(drafts.held(self.root), {place(n): place(n, "drafts") for n in sorted(range(count), key=str)})
            self.assertEqual(len(looked), 3)

    def test_the_last_one_that_was_written_when_only_the_capitals_change(self):
        now = time.time()
        for age, name in enumerate(("a1.md", "other.md", "a2.md")):
            self.write(f".atipspec/drafts/{name}", page(1))
            os.utime(self.root / f".atipspec/drafts/{name}", (now - age,) * 2)
        if (self.root / ".atipspec/drafts/A1.md").exists():
            self.skipTest("this disk takes them for the same file")
        self.write(".atipspec/drafts/A1.md", page(1))
        os.utime(self.root / ".atipspec/drafts/A1.md", (now + 5,) * 2)
        self.assertEqual(drafts.held(self.root), {place(1): ".atipspec/drafts/A1.md", place(2): place(2, "drafts"), ".atipspec/specs/other.md": ".atipspec/drafts/other.md"})


if __name__ == "__main__":
    unittest.main()
