"""Made-up projects of three sizes, and how AtipSpec does in them.

    python -m scripts.scale                                             everything, one size after another
    python -m scripts.scale medium --part events --seconds 60 --limits  one part of one size, against the limits
    python -m scripts.scale large --seconds 90 --keep FOLDER            more times each thing, and the project is made only once
    PYTHONPATH=<a checkout> python scripts/scale.py                     the AtipSpec of that checkout

Nothing here is a real project. AtipSpec runs as the clients run it, one process for each event, with a home of its own. Each
part starts from a copy of the project as AtipSpec has read it, so parts may run at the same time. The seconds depend on what
else the machine does; those of the processor, less.

It ends with 1 when something that was to be measured fails or, with --limits, when one is not met. It ends with 2 when nothing is
over them and it was done too few times to say so: then give it more --seconds. Eight sessions at once take --times 150 --seconds 330.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import platform
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, suppress
from functools import partial
from pathlib import Path
from unittest.mock import patch

import atipspec
from atipspec.harness.hooks import handle_hook
from atipspec.harness.memory import remember
from atipspec.harness.service import execute
from atipspec.harness.workspace import Workspace

ROOT = Path(__file__).resolve().parents[1]
ATIPSPEC = (sys.executable, "-P", "-m", "atipspec")
LIMITS = {"small": 1, "medium": 1, "large": 2}  # seconds in which 95 of each 100 events of a client are answered
NEVER = 5  # seconds that no event takes
PATIENCE = 30  # seconds: then a client goes on without an answer
THINKS = 3  # seconds, at most, until an assistant does the next thing, where there are several at once
ENOUGH = 20  # times that each thing is done, to say how long 95 of 100 take
# Events, where there are several sessions at once. What goes wrong there goes wrong now and then: with 1.0.1, 10 of 2821. Of each three runs
# of 300 events one finds nothing; of 1000, 3 of each 100.
ENOUGH_TOGETHER = 1000
# Files, specifications, decisions and yeses.
SIZES = {"small": (500, 50, 50, 250), "medium": (2000, 200, 200, 1000), "large": (10_000, 2000, 2000, 10_000)}
AREAS = ("billing orders stock shipping members payroll reports catalogue refunds support pricing suppliers returns loyalty "
         "rentals audit calendar messages exports imports quotes contracts vehicles warehouses").split()
SIDES = ("rules store api jobs models views forms events queue cache format totals filters alerts history limits search sync "
         "checks tasks labels rates notes plans").split()
THINGS = ("account address amount balance basket bonus box card charge claim copy credit customer delivery deposit discount "
          "entry fee item label line offer parcel price receipt").split()
VERBS = "check round split merge count find close open move hold print send".split()
WHEN = ("it is late", "the month ends", "nobody has paid it", "a person checks it", "the night starts", "the shop is closed")
SHALL = ("keep the {thing} for {n} days", "refuse the {thing} and say why", "round the {thing} to {n} cents",
         "show the {thing} with its date", "send the {thing} to {area} once", "count the {thing} in the total of {area}")
WHERE = ("one table of the main database", "a queue that one worker reads", "files of one month each", "the memory of each process")
WHY = ("one system less to look after", "two copies did not say the same in March", "nobody could tell who had changed it",
       "the nightly job took more than four hours", "the support team asked for it after an incident")
# What fills a project around the 48 records of tests/data/requests.json: the same library, and nothing that those requests are about.
FILLER = {
    "en": ("Each {} with a {} in the {} is {}.", "book loan fine reservation member receipt reminder card shelf event author title donation magazine map visit".split(),
           ("desk", "website", "archive", "children's room", "north branch", "reading club", "print service", "study room", "mobile van", "town office", "film section", "music section"),
           ("kept in one table with the day it changed", "shown in lists of fifty, the newest first", "exported once a month as a plain file",
            "checked again by the nightly job", "numbered in order, and a number is never used twice", "locked while somebody else has it open"),
           "It was decided after a week of complaints. Doing it by hand was discarded."),
    "es": ("Cada {} con {} en {} se {}.", "libro préstamo multa reserva socio recibo aviso carné estante acto autor título donación revista mapa visita".split(),
           ("el mostrador", "la web", "el archivo", "la sala infantil", "la sede norte", "el club de lectura", "la imprenta", "la sala de estudio", "el bibliobús", "el ayuntamiento",
            "la sección de cine", "la sección de música"),
           ("guarda en una sola tabla con el día en que cambió", "muestra en listas de cincuenta, primero lo más nuevo", "exporta una vez al mes en un archivo sencillo",
            "comprueba otra vez en el proceso de la noche", "numera en orden, y un número no se usa dos veces", "bloquea mientras otra persona lo tiene abierto"),
           "Se decidió tras una semana de quejas. Hacerlo a mano se descartó."),
}
IN_FOLDER = 25
# What each 20 files are: 12 modules in Python, 4 in TypeScript, 3 files of tests and a document.
KINDS = ("py", "py", "py", "ts", "test") * 3 + ("py", "py", "py", "ts", "md")


def place(number):
    """The area, the part and the thing that a file is about: 25 files in each folder."""
    folder = number // IN_FOLDER
    return AREAS[folder % len(AREAS)], SIDES[folder // len(AREAS)], THINGS[number % IN_FOLDER]


def path_of(number):
    folder, name = "/".join(place(number)[:2]), place(number)[2]
    return {"py": f"app/{folder}/{name}.py", "ts": f"web/{folder}/{name}.ts", "md": f"docs/{folder}/{name}.md",
            "test": f"tests/{folder}/test_{name}.py"}[KINDS[number % len(KINDS)]]


def python(rng, number, others):
    area, part, thing = place(number)
    names = ["_".join(place(other)) for other in others]
    lines = [f'"""The {thing} of {area}: its {part}."""', "", "from __future__ import annotations", "", "from dataclasses import dataclass", "",
             *(f"from app.{'.'.join(place(other))} import {name}" for other, name in zip(others, names)),
             "", f"{part.upper()} = {{", *(f'    "{rng.choice(THINGS)}-{n}": {rng.randrange(1, 900)},' for n in range(rng.randrange(4, 14))), "}",
             "", "", "@dataclass", f"class {area.title()}{thing.title()}:", f'    """One {thing}, as {area} knows it."""', "",
             *(f"    {field}: {rng.choice(('int', 'str', 'bool'))}" for field in dict.fromkeys(rng.choice(THINGS) for _ in range(6)))]
    for n, verb in enumerate(["", *VERBS[:rng.randrange(6, 11)]]):
        asks = f"{rng.choice(names)}([line])" if names and rng.randrange(3) else f"{part.upper()}.get(str(line), {rng.randrange(90)})"
        lines += ["", "", f"def {f'{verb}_{thing}' if verb else '_'.join(place(number))}(lines, most={rng.randrange(5, 90)}):",
                  f'    """{(verb or "give").title()} each {thing} of {area} when {rng.choice(WHEN)}."""', "    total = 0",
                  "    for number, line in enumerate(lines):", "        if number >= most:", "            break", f"        total += {asks}"]
        if rng.randrange(2):
            lines += [f"    if total > {rng.randrange(100, 9000)}:", f'        raise ValueError("{area}: the {thing} is over its limit")']
        lines += [f"    return total + {n}"]
    return lines


def typescript(rng, number, others):
    area, part, thing = place(number)
    names = ["_".join(place(other)) for other in others]
    lines = [*(f'import {{ {name} }} from "../../{"/".join(place(other))}";' for other, name in zip(others, names)),
             "", f"export interface {area.title()}{thing.title()} {{",
             *(f"  {field}: {rng.choice(('number', 'string', 'boolean'))};" for field in dict.fromkeys(rng.choice(THINGS) for _ in range(6))), "}"]
    for n, verb in enumerate(["", *VERBS[:rng.randrange(5, 10)]]):
        asks = f"{rng.choice(names)}([line])" if names and rng.randrange(3) else f"line.length + {rng.randrange(90)}"
        lines += ["", f"/** {(verb or 'give').title()} each {thing} of {area} when {rng.choice(WHEN)}. */",
                  f"export function {verb + thing.title() if verb else '_'.join(place(number))}(lines: string[]): number {{", "  let total = 0;",
                  "  for (const line of lines) {", f"    total += {asks};", "  }",
                  *(["  if (total < 0) {", f'    throw new Error("{area}: the {thing} cannot be negative");', "  }"] if rng.randrange(2) else []),
                  f"  return total + {n};", "}"]
    return lines


def tests(rng, number, others):
    lines = ["import unittest", "", *(f"from app.{'.'.join(place(other))} import {'_'.join(place(other))}" for other in others)]
    for other in others:
        area, part, thing = place(other)
        lines += ["", "", f"class {area.title()}{part.title()}{thing.title()}(unittest.TestCase):"]
        for n, verb in enumerate(VERBS[:5]):
            lines += [f"    def test_{verb}(self):", f'        """{verb.title()} the {thing} when {rng.choice(WHEN)}."""',
                      f"        found = {'_'.join(place(other))}([], most={rng.randrange(1, 90)})", "        self.assertEqual(found, 0)", *([""] if n < 4 else [])]
    return lines


def document(rng, number, others):
    area, part, thing = place(number)
    lines = [f"# The {thing} of {area}", "", f"How the {part} of {area} work with each {thing}."]
    for verb in VERBS[:6]:
        lines += ["", f"## {verb.title()} a {thing}", "", *(f"When {rng.choice(WHEN)}, {area} has to {rng.choice(SHALL).format(thing=rng.choice(THINGS), area=rng.choice(AREAS), n=rng.randrange(2, 90))}." for _ in range(4))]
    return lines


def specification(rng, number, tested):
    """A page with 3 to 8 criteria, each one with a test and code that are there. ``tested``: {module: the file with its tests}."""
    module = list(tested)[number % len(tested)]
    area, part, thing = place(module)
    lines = ["---", f"capability: {area}-{part}-{thing}-{number}", "---", "", f"# The {part} of each {thing} in {area}", "", "## Goal", "",
             f"Whoever works in {area} knows what happens with each {thing}, and nobody has to ask {rng.choice(AREAS)} for it.", "", "## Out of scope", "",
             f"The {rng.choice(SIDES)} of {rng.choice(AREAS)}.", "", "## Where it fits", "", f"`{path_of(module)}`, used by {rng.choice(AREAS)}.", "", "## Risks", "",
             f"Slow when there is more than one {rng.choice(THINGS)} for each {thing}.", "", "## Requirements"]
    for n in range(1, rng.randrange(4, 10)):
        lines += ["", f"### REQ-{n // 4 + 1:03}: {VERBS[n // 4].title()} a {thing}", ""] if n == 1 or n % 4 == 0 else []
        lines += [f"- AC-{n:03}: when {rng.choice(WHEN)}, {area} shall {rng.choice(SHALL).format(thing=rng.choice(THINGS), area=rng.choice(AREAS), n=rng.randrange(2, 90))}",
                  f"  - Test: {path_of(tested[module])}::{area.title()}{part.title()}{thing.title()}::test_{VERBS[n % 5]}", f"  - Code: {path_of(module)}"]
    return lines


def decision(rng, number, modules):
    area, part, thing = place(rng.choice(modules))
    where, before = rng.sample(WHERE, 2)
    return ["---", f"affects: [app/{area}/{part}]", "---", f"# The {part} of each {thing} in {area} are kept in {where}",
            f"Why: {rng.choice(WHY)}.", f"Instead of: {before}, which {rng.choice(AREAS)} used before."]


def make(root, files, specs, decisions, seed=7):
    """Write a project. The same seed gives the same files, byte by byte."""
    earlier, tested = {"py": [], "ts": []}, {}
    write(root / "README.md", ["# A shop", "", "It sells, sends and takes back. Each area has its folder in `app/` and in `web/`."])
    for number in range(files):
        name, kind = path_of(number), KINDS[number % len(KINDS)]
        rng, there = random.Random(f"{seed} {name}"), earlier["ts" if kind == "ts" else "py"]
        # The first ones are used more than the rest, as what is common to a whole project is.
        others = [there[int(len(there) * rng.random() ** 2)] for _ in range(rng.randrange(1, 5))] if there else []
        if kind == "test":
            others = there[-3:]
            tested.update(dict.fromkeys(others, number))
        write(root / name, {"py": python, "ts": typescript, "test": tests, "md": document}[kind](rng, number, list(dict.fromkeys(others))))
        if kind in earlier:
            there.append(number)
    for number in range(specs):
        write(root / f".atipspec/specs/{'-'.join(place(list(tested)[number % len(tested)]))}-{number}.md", specification(random.Random(f"{seed} spec {number}"), number, tested))
    for number in range(decisions):
        write(root / f".atipspec/decisions/{number:04}.md", decision(random.Random(f"{seed} decision {number}"), number, earlier["py"]))


def agree(root, yeses, seed=7):
    """Write what a person said yes to, one file for each time, as AtipSpec will. Nothing reads it yet."""
    pages = sorted(path.name for path in (root / ".atipspec/specs").glob("*.md"))
    for number in range(yeses):
        rng = random.Random(f"{seed} yes {number}")
        day = f"{rng.choice((2025, 2026))}-{rng.randrange(1, 13):02}-{rng.randrange(1, 29):02}"
        write(root / f".atipspec/agreed/{day[:4]}/{day}-{rng.getrandbits(48):012x}.md", [
            f"Accepted on {day}. Written by AtipSpec: do not edit.", "", f"specs/{pages[number % len(pages)]}",
            *(f"- AC-{n:03} {rng.getrandbits(48):012x}" for n in range(1, rng.randrange(2, 6)))])


def propose(root, drafts):
    """Leave so many drafts waiting for a yes: a criterion more in each page that there is, and then new pages."""
    pages = sorted((root / ".atipspec/specs").glob("*.md"))
    for number in range(drafts):
        page = pages[number % len(pages)]
        name = page.name if number < len(pages) else f"new-{number}.md"
        write(root / ".atipspec/drafts" / name, [page.read_text(encoding="utf-8").rstrip("\n"), "- AC-090: when it is late, somebody is told"])


def write(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(lines) + "\n").encode())


def environment(home):
    """Of who runs this, nothing but where the programs are."""
    ours = ("CLAUDE", "CODEX", "AI_AGENT", "ATIPSPEC", "GIT_", "XDG_", "PYTHON")
    return {**{name: value for name, value in os.environ.items() if not name.startswith(ours)}, "HOME": str(home), "USERPROFILE": str(home),
            "GIT_CONFIG_NOSYSTEM": "1", "PYTHONPATH": str(Path(atipspec.__file__).resolve().parents[1])}


def commit(root, git):
    """One commit with all there is. `git add` writes a file for each one: in the large project it takes longer than all the rest."""
    said = [b"commit refs/heads/main\ncommitter t <t@example.com> 1767225600 +0000\ndata 7\nproject\n"]
    for path in sorted(path for path in root.rglob("*") if path.is_file()):
        content = path.read_bytes()
        said.append(b"M 100644 inline %s\ndata %d\n%s\n" % (path.relative_to(root).as_posix().encode(), len(content), content))
    git("init", "-q", "-b", "main")
    git("fast-import", "--quiet", said=b"".join(said))
    git("read-tree", "HEAD")


def made(size, keep, seed=7):
    """The project of this size in ``keep``, committed and read by AtipSpec. It is made the first time, and again when what makes it changes."""
    code = [Path(__file__), *sorted(Path(atipspec.__file__).parent.rglob("*.py"))]
    place = Path(keep) / f"{size}-{seed}-{hashlib.sha256(b''.join(path.read_bytes() for path in code)).hexdigest()[:12]}"
    if not place.is_dir():
        Path(keep).mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=keep, prefix="new-") as folder:
            project = Project(Path(folder).resolve())
            project.root.mkdir()
            make(project.root, *SIZES[size][:3], seed)
            Workspace.initialize(project.root)
            commit(project.root, project.git)
            project.run("", *ATIPSPEC, "index")
            with suppress(OSError):  # another part made it meanwhile
                project.root.rename(place)
    return place


@contextmanager
def copy(size, keep, seed=7):
    with tempfile.TemporaryDirectory(prefix="scale-") as folder:
        project = Project(Path(folder).resolve())
        shutil.copytree(made(size, keep, seed), project.root)
        project.git("update-index", "-q", "--refresh")  # the files are others for Git and for AtipSpec, with the same in them
        project.run("", *ATIPSPEC, "index")
        project.size, project.another = size, partial(copy, size, keep, seed)
        project.modules = sorted((project.root / "app").rglob("*.py"))
        project.decisions = sorted((project.root / ".atipspec/decisions").glob("*.md"))
        project.samples.clear()
        yield project


class Failed(Exception):
    """A command did not do what was to be measured, so how long it took says nothing."""


class Project:
    """A project in ``folder``, with a home beside it, and how long what runs in it takes."""

    def __init__(self, folder):
        self.root, home = folder / "project", folder / "home"
        home.mkdir()
        self.env, self.samples, self.works = environment(home), defaultdict(list), itertools.count()
        self.state, self.thinks = "", 0  # what is not as usual in the project, for those that compare

    def git(self, *args, said=None):
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, input=said, stdout=subprocess.PIPE, check=True).stdout

    def run(self, what, *command, ends=(0,), said="", patience=None):
        """Start a program, wait for it and keep how long it took. Returns what it says, and its sample. ``ends``: how it ends when it did what it
        was asked; without them, who calls looks at it."""
        with tempfile.TemporaryFile() as asked, tempfile.TemporaryFile() as answer:
            asked.write(said.encode())
            asked.seek(0)
            start = time.perf_counter()
            process = subprocess.Popen(command, cwd=self.root, env=self.env, stdin=asked, stdout=answer, stderr=subprocess.STDOUT)
            late = threading.Timer(patience or 3600, process.kill)
            late.start()
            used = None
            if hasattr(os, "wait4"):
                _, status, used = os.wait4(process.pid, 0)
                process.returncode = os.waitstatus_to_exitcode(status)
            sample = {"ended": process.wait(), "seconds": time.perf_counter() - start, "characters": None, "refused": None}
            late.cancel()
            sample["gave_up"] = bool(patience) and sample["seconds"] >= patience
            sample["processor"] = used and used.ru_utime + used.ru_stime
            sample["mib"] = used and used.ru_maxrss / (1024**2 if sys.platform == "darwin" else 1024)
            answer.seek(0)
            text = answer.read().decode("utf-8", "replace")
            if ends and sample["ended"] not in ends:
                raise Failed(f"`{' '.join(command[-3:])}` ended with {sample['ended']}: {text.strip()[-300:]}")
            self.samples[what, self.state].append(sample)
            return text, sample

    def done(self, session):
        """The last that AtipSpec has kept of a session. It keeps something more with each event that goes well, and only then. What it answers
        does not tell: most of its errors are text for the assistant, and at the end of a response one of them is no text at all."""
        with closing(sqlite3.connect(self.root / ".atipspec/state.db", timeout=PATIENCE)) as db:
            return db.execute("SELECT max(seq) FROM events WHERE session=? AND topic LIKE 'agent.%'", (session,)).fetchone()[0]

    def event(self, what, name, session, **fields):
        """What a client sends. Returns whether what the assistant was about to do goes on: when it is asked, the person says yes."""
        said = {"hook_event_name": name, "session_id": session, "cwd": str(self.root), "permission_mode": "default", **fields}
        time.sleep(random.Random(f"{session} {what}").uniform(0, self.thinks))
        before = self.done(session)
        text, sample = self.run(what, *ATIPSPEC, "hook", "claude", ends=None, said=json.dumps(said), patience=PATIENCE)
        try:
            reply = json.loads(text)
        except ValueError:  # it could not even begin
            reply = {}
        own = reply.get("hookSpecificOutput", {})
        told = own.get("additionalContext") or own.get("permissionDecisionReason") or reply.get("reason") or ""
        sample["characters"] = len(told)
        if not sample["gave_up"] and (own.get("permissionDecision") == "deny" or sample["ended"] != 0 or self.done(session) == before):
            sample["refused"] = (told or f"it ended with {sample['ended']}, said {text.strip() or 'nothing'} and kept nothing")[:200]
        return not sample["gave_up"] and not sample["refused"]

    def work(self, _=None):
        """A session of a client: somebody asks for a change, and two files change."""
        number = next(self.works)
        session, modules = f"session-{number}", self.modules
        title = self.decisions[number * 7 % len(self.decisions)].read_text(encoding="utf-8").partition("\n# ")[2].partition("\n")[0]
        self.event("start of a session", "SessionStart", session, source="startup")
        self.event("request", "UserPromptSubmit", session, prompt=f"Change this, please: {title[0].lower()}{title[1:]}", prompt_id=f"{session}-1")
        for what, path in (("before the first edit", modules[number * 14 % len(modules)]), ("before the next edit", modules[(number * 14 + 7) % len(modules)])):
            old, new = "return total + 0", "return total + len(lines)"
            edit = {"tool_name": "Edit", "tool_input": {"file_path": str(path), "old_string": old, "new_string": new}, "tool_use_id": f"{session}-{path.stem}-{what}"}
            if not self.event(what, "PreToolUse", session, **edit):
                break
            path.write_bytes(path.read_bytes().replace(old.encode(), new.encode()))
            self.event("after an edit", "PostToolUse", session, **edit, tool_response={})
        self.event("end of a response", "Stop", session, stop_hook_active=False, last_assistant_message="It is changed.")


def repeat(action, times, seconds, at_once=1):
    """Do it so many times, or for so long, and at least once for each of those at once."""
    end = time.monotonic() + seconds

    def one(number):
        if number < at_once or time.monotonic() < end:
            action(number)

    with ThreadPoolExecutor(at_once) as pool:
        list(pool.map(one, range(max(times, at_once))))


# Each part: what it measures in a project, and what else it says of it.
def unread(project, *_):
    """The first session in a project that AtipSpec has not read: who has just cloned it waits for this."""
    for path in project.root.glob(".atipspec/index.db*"):
        path.unlink()
    project.event("start of a session, nothing read yet", "SessionStart", "first", source="startup")


def reading(project, times, seconds):
    """The first reading, and the next one when a file has changed."""
    def first(_):
        for path in project.root.glob(".atipspec/index.db*"):
            path.unlink()
        project.run("first reading", *ATIPSPEC, "index")

    def again(number):
        path = project.modules[number % len(project.modules)]
        path.write_bytes(path.read_bytes() + b"\n\nLAST = 1\n")
        project.run("reading again, a file changed", *ATIPSPEC, "index")

    repeat(first, times, seconds / 2)
    repeat(again, times, seconds / 2)
    return {"index, MiB": round((project.root / ".atipspec/index.db").stat().st_size / 1024**2, 1)}


def events(project, times, seconds):
    """What a client sends, with one session."""
    repeat(project.work, times, seconds)
    whole, records = (sum(path.stat().st_size for path in (project.root / ".atipspec/state").glob(there) if path.is_file()) for there in ("**/*", "records/**/*"))
    works = next(project.works)
    return {f".atipspec/state after {works} pieces of work, MiB": round(whole / 1024**2, 1), "of it, for each piece of work, KiB": round(records / 1024 / works)}


def together(project, times, seconds):
    """The same with eight sessions at once. Each one waits a little before what it does next: without it, they would do nothing but wait for
    each other, as no assistant works."""
    project.state, project.thinks = "8 at once", THINKS
    repeat(project.work, max(times, 24), seconds, 8)


def drafts(number, project, times, seconds):
    """The same while so many proposals wait for a yes."""
    project.state = f"{number} drafts"
    propose(project.root, number)
    repeat(project.work, times, seconds)


def commands(project, times, seconds):
    """What the assistant runs."""
    def module(number):
        return project.modules[number * 7 % len(project.modules)]

    repeat(lambda n: project.run("search", *ATIPSPEC, "search", f"{VERBS[n % 6]}_{module(n).stem}"), times, seconds / 3)
    repeat(lambda n: project.run("impact", *ATIPSPEC, "impact", module(n).relative_to(project.root).as_posix()), times, seconds / 3)
    repeat(lambda _: project.run("verify", *ATIPSPEC, "verify", ends=(0, 2)), times, seconds / 3)  # 2: some criteria have no proof, as here


def agreed(project, times, seconds):
    """What Git, AtipSpec and what a client sends take without and with a file for each yes: in two copies and in turns, so that what else the
    machine does falls on both. What the files add is less than what changes from one time to the next, so look at the processor of the events
    that take the least: the start, the request and after an edit."""
    with project.another() as without:
        agree(project.root, yeses := SIZES[project.size][3])
        without.state, project.state = "0 yeses", f"{yeses} yeses"
        project.run("git add, all of them", "git", "add", "-A")
        project.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "yeses")
        project.run("reading all of them", *ATIPSPEC, "index")

        def in_turns(action, seconds):
            repeat(lambda _: [action(one) for one in (without, project)], times, seconds)

        began = time.monotonic()
        in_turns(lambda one: one.run("git status", "git", "status", "--short"), seconds / 6)
        in_turns(lambda one: one.run("reading again, nothing changed", *ATIPSPEC, "index"), seconds / 6)
        in_turns(Project.work, seconds - (time.monotonic() - began))
        project.samples.update(without.samples)


def quality(decisions=2000, form="memory", files=0, seed=7):
    """What of what matters arrives with each of the 72 requests of tests/data/requests.json, when their 48 records are among so many decisions and
    so many files, and how much that is of no use arrives with it: all but the words of what matters, or of what may be there. ``form``: where the
    decisions are, in the "memory" or in "pages"."""
    asked = json.loads((ROOT / "tests/data/requests.json").read_text(encoding="utf-8"))
    records = asked["records"] + filler(decisions - len(asked["records"]), seed)
    random.Random(seed).shuffle(records)
    total = dict.fromkeys(("matters", "arrives", "records of no use", "characters of no use", "characters", "asked", "empty", "quiet", "for nothing"), 0)
    with tempfile.TemporaryDirectory(prefix="scale-") as folder, patch.dict(os.environ, environment(folder), clear=True):
        root = Path(folder).resolve() / "project"
        root.mkdir()
        make(root, files, 0, 0, seed)
        ws = Workspace.initialize(root)
        for record in records:
            if form == "pages":
                write(root / f".atipspec/decisions/{record['id']}.md", [f"# {record['text']}", f"Why: {record['reason']}" if record["reason"] else ""])
            else:
                remember(ws, {"id": record["id"], "kind": record["kind"], "state": "current", "scope": "workspace", "links": [], "text": record["text"],
                              **({"reason": record["reason"]} if record["reason"] else {})})
        execute(ws, "index")
        for number, request in enumerate(asked["requests"]):
            event = {"session_id": f"session-{number}", "cwd": str(root)}
            handle_hook(ws, "claude", {**event, "hook_event_name": "SessionStart", "source": "startup"})
            reply = handle_hook(ws, "claude", {**event, "hook_event_name": "UserPromptSubmit", "prompt": request["text"], "prompt_id": f"request-{number}"})
            text = " ".join(reply.get("hookSpecificOutput", {}).get("additionalContext", "").split())
            # However it is written there: by how it begins, as what is long may be cut.
            there = {record["id"]: record for record in records if record["text"][:60] in text}
            if not request["must"] and not request["ok"]:
                total["empty"] += 1
                total["quiet"] += not text
                total["for nothing"] += len(text)
                continue
            useful = [record for key, record in there.items() if key in (*request["must"], *request["ok"])]
            total["asked"] += 1
            total["matters"] += len(request["must"])
            total["arrives"] += len(there.keys() & set(request["must"]))
            total["records of no use"] += len(there) - len(useful)
            total["characters of no use"] += len(text) - sum(arrived(part, text) for record in useful for part in (record["text"], record["reason"]) if part)
            total["characters"] += len(text)
    each = {name: round(total[name] / total["asked"], 2) for name in ("records of no use", "characters of no use", "characters")}
    return {"decisions": len(records), "arrives, of 100": round(100 * total["arrives"] / total["matters"], 1), **each,
            "quiet when nothing is about it": f"{total['quiet']} of {total['empty']}", "characters when nothing is about it": round(total["for nothing"] / total["empty"], 2)}


def arrived(part, text):
    """How many characters of ``part`` are in ``text``, as what is long may be cut."""
    return next((end for end in range(len(part), 20, -1) if part[:end] in text), 0)


def filler(number, seed=7):
    """Decisions of the same library that no request is about, half of them in each language."""
    found, rng = {}, random.Random(f"{seed} filler")
    while len(found) < number:
        sentence, things, areas, does, reason = FILLER[("en", "es")[len(found) % 2]]
        text = sentence.format(rng.choice(things), rng.choice(things), rng.choice(areas), rng.choice(does))
        found.setdefault(text, {"id": f"filler-{len(found)}", "kind": "decision", "text": text, "reason": reason})
    return list(found.values())


def rows_of(size, part, samples):
    def at(values, of_100):
        return round(sorted(values)[math.ceil(of_100 * len(values) / 100) - 1], 3) if values else None  # what is not known is no 0

    def known(its, field):
        return [sample[field] for sample in its if sample[field] is not None]

    return [{"size": size, "part": part, "what": what, "with": state, "event": bool(known(its, "characters")), "times": len(its),
             **{f"p{n}": at(known(its, "seconds"), n) for n in (50, 95)}, "worst": at(known(its, "seconds"), 100),
             "late": sum(seconds > NEVER for seconds in known(its, "seconds")), "processor": at(known(its, "processor"), 50),
             "mib": at([round(mib) for mib in known(its, "mib")], 100),
             "characters": at(known(its, "characters"), 50), "gave_up": sum(known(its, "gave_up")), "refused": known(its, "refused")}
            for (what, state), its in samples.items()]


PARTS = {"unread": unread, "reading": reading, "events": events, "commands": commands, "together": together, "drafts-20": partial(drafts, 20), "drafts-60": partial(drafts, 60),
         "agreed": agreed, "quality": quality}
# Without --part, what is measured of each size.
USUAL = {"small": [part for part in PARTS if part != "together"], "medium": [*PARTS], "large": ["unread", "reading", "events", "commands", "agreed", "quality"]}


def measure(size="small", part="events", times=20, seconds=30, keep=None, seed=7):
    """One part of one size, for whoever imports this: {"rows": how long each thing takes, "facts": {what else is known: its value}}. Each thing is
    done ``times`` times, or for as many as fit in ``seconds``. ``keep``: a folder where the made-up projects stay for the next one."""
    if part == "quality":
        return {"rows": [], "facts": {form: quality(SIZES[size][2], form, 500, seed) for form in ("memory", "pages")}}
    with tempfile.TemporaryDirectory(prefix="scale-") as folder, copy(size, keep or folder, seed) as project:
        facts = PARTS[part](project, times, seconds)
        return {"rows": rows_of(size, part, project.samples), "facts": facts or {}}


def most(row):
    """The seconds in which 95 of 100 of these are answered: only of what a client sends, in a project of the sizes of P6 and with one session.
    With several, or with drafts that wait, only the longest one counts."""
    return LIMITS.get(row["size"]) if row["event"] and row["part"] in ("events", "agreed") else None


def over(rows):
    """What is over the limits, said one by one. What is refused is no answer, however soon it comes: nothing that is asked for here has a
    reason to be."""
    said = []
    for row in rows:
        name = f"{row['size']}, {row['what']}" + f", {row['with']}" * bool(row["with"])
        if most(row) and row["p95"] > most(row):
            said.append(f"{name}: 95 of 100 take up to {row['p95']} s, and the limit is {most(row)} s")
        if row["event"] and row["late"]:
            said.append(f"{name}: {row['late']} of {row['times']} took more than {NEVER} s, up to {row['worst']} s, and none may")
        said += [f"{name}: {len(row['refused'])} of {row['times']} refused, such as: {row['refused'][0]}"] if row["refused"] else []
    return said


def few(rows):
    """What was done too few times to say that it is inside the limits, one by one."""
    said = []
    for size, part in dict.fromkeys((row["size"], row["part"]) for row in rows):
        its = [row for row in rows if row["event"] and (row["size"], row["part"]) == (size, part)]
        least, events = min((row["times"] for row in its if most(row)), default=ENOUGH), sum(row["times"] for row in its)
        if least < ENOUGH:
            said.append(f"{size}, {part}: something was done only {least} times, and it takes {ENOUGH} to say how long 95 of 100 take")
        if part == "together" and events < ENOUGH_TOGETHER:
            said.append(f"{size}, {part}: {events} events, and with fewer than {ENOUGH_TOGETHER} the next time may find one that goes wrong")
    return said


def shown(value):
    return "-" if value is None else f"{value:.2f}" if isinstance(value, float) else str(value)


def table(rows):
    lines = [("size", "what", "with", "times", "p50", "p95", "worst", "processor", "MiB", "characters", "")]
    for row in rows:
        notes = [f"{count} {said}" for count, said in ((row["gave_up"], "gave up"), (len(row["refused"]), "refused")) if count]
        lines.append((row["size"], row["what"], row["with"], *(shown(row[name]) for name in ("times", "p50", "p95", "worst", "processor", "mib")),
                      shown(row["characters"]) if row["event"] else "", ", ".join(notes)))
    wide = [max(len(line[n]) for line in lines) for n in range(len(lines[0]))]
    return "\n".join("  ".join(cell.ljust(width) if n < 3 else cell.rjust(width) for n, (cell, width) in enumerate(zip(line, wide))).rstrip() for line in lines)


def load():
    return round(os.getloadavg()[0], 1) if hasattr(os, "getloadavg") else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sizes", nargs="*", metavar="size", help=", ".join(SIZES))
    parser.add_argument("--part", action="append", choices=PARTS, help="only this part; it can be said more than once")
    parser.add_argument("--times", type=int, default=20, help="how many times each thing is done, at most (20)")
    parser.add_argument("--seconds", type=float, default=30, help="for how long each part goes on repeating (30)")
    parser.add_argument("--keep", help="a folder for the made-up projects: the next time they are there")
    parser.add_argument("--json", action="store_true", help="the record, and not a table")
    parser.add_argument("--limits", action="store_true", help="end with 1 when a limit is not met and with 2 when it was measured too few times, and say which")
    args = parser.parse_args(argv)
    if unknown := set(args.sizes) - set(SIZES):
        parser.error(f"there is no size {', '.join(unknown)}: {', '.join(SIZES)}")
    rows, facts, failed, without, began = [], [], [], [], load()
    with tempfile.TemporaryDirectory(prefix="scale-") as folder:
        for size in args.sizes or SIZES:
            for part in args.part or USUAL.get(size, PARTS):
                start = time.monotonic()
                try:
                    found = measure(size, part, args.times, args.seconds, args.keep or folder)
                except Failed as exc:  # what was measured before is not lost
                    failed.append(f"{size}, {part}: {exc}")
                    continue
                print(f"{size}, {part}: {time.monotonic() - start:.0f} s", file=sys.stderr, flush=True)
                rows += found["rows"]
                without += [] if any(row["event"] for row in found["rows"]) else [f"{size}, {part}"]
                facts += [{"size": size, "part": part, **found["facts"]}] if found["facts"] else []
    record = {"atipspec": atipspec.__version__, "system": platform.system(), "machine": platform.machine(), "python": platform.python_version(),
              "processors": os.cpu_count(), "load": [began, load()], "rows": rows, "facts": facts, "failed": failed}
    if args.json:
        print(json.dumps(record, indent=1))
    else:
        print(f"AtipSpec {record['atipspec']}, {record['system']} {record['machine']}, {record['processors']} processors, load {shown(began)} to {shown(load())}. Seconds.\n")
        print(table(rows))
        for fact in facts:
            print(f"\n{fact.pop('size')}, {fact.pop('part')}")
            for name, value in fact.items():
                print(f"  {name}: " + (", ".join(f"{one} {its}" for one, its in value.items()) if isinstance(value, dict) else str(value)))
    missed, short = (over(rows), few(rows)) if args.limits else ([], [])
    for said, lines in (("Failed", failed), ("Over the limit", missed), ("Too few times", short), ("There is no limit for this", without if args.limits else [])):
        for line in lines:
            print(f"{said}: {line}", file=sys.stderr)
    return 1 if failed or missed else 2 if short else 0


if __name__ == "__main__":
    sys.exit(main())
