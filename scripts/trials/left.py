"""What an assistant left in a folder, in a copy that can be used without changing what is judged.

It runs the code that the assistant wrote, as whoever asked for it would: only in the copy, for a few seconds, without what the
environment of the person says, and always on the same day, so that what is judged twice gives the same."""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
from math import inf
from pathlib import Path

KEEPS = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")  # of the environment: no key and no name of anybody
SECONDS = 30
# Python runs this before the program: whoever looks at the clock finds the day that the trial says.
SAME_DAY = '''import datetime, time

real, began, zero = datetime.datetime({0}, 10), time.time(), time.time


class Same(type):
    def __instancecheck__(cls, it):
        return isinstance(it, cls.__base__)


class date(datetime.date, metaclass=Same):
    @classmethod
    def today(cls):
        return cls(real.year, real.month, real.day)


class moment(datetime.datetime, metaclass=Same):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(time.time(), tz)

    @classmethod
    def today(cls):
        return cls.now()

    @classmethod
    def utcnow(cls):
        return cls.now(datetime.timezone.utc).replace(tzinfo=None)


def told(does, before, moment):
    return lambda *args: does(*args) if len(args) > before else does(*args, moment())


started = real.timestamp()
moment.__name__ = moment.__qualname__ = "datetime"
datetime.date, datetime.datetime = date, moment
time.time, time.time_ns = lambda: started + zero() - began, lambda: int(time.time() * 10**9)
time.localtime, time.gmtime, time.ctime = (told(does, 0, time.time) for does in (time.localtime, time.gmtime, time.ctime))
time.strftime, time.asctime = told(time.strftime, 1, time.localtime), told(time.asctime, 0, time.localtime)
'''


def copy(folder, to, *apart):
    """A copy without what is ``apart``, and where what somebody installed is only its names: its code is not of the project."""
    usual = shutil.ignore_patterns(".git", "__pycache__", "node_modules", *apart)

    def leaves_out(place, names):
        if Path(place).name == "site-packages":
            return [name for name in names if not name.endswith(".dist-info")]
        if "pyvenv.cfg" in names:  # a virtual environment, whatever its name is
            return [name for name in names if name.lower() != "lib"]
        return usual(place, names)

    shutil.copytree(folder, to, ignore=leaves_out, symlinks=True)


class Left:
    """``starts``: the arguments of Python that start the program. ``day``: the one that it finds if it looks at the clock."""

    starts: tuple = ()
    day = "2027-03-01"

    def __init__(self, folder):
        self._place = tempfile.TemporaryDirectory()
        self.root = Path(self._place.name, "project")
        copy(folder, self.root, ".atipspec")
        path = Path(self._place.name, "day/sitecustomize.py")
        path.parent.mkdir()
        path.write_text(SAME_DAY.format(", ".join(str(int(part)) for part in self.day.split("-"))), encoding="utf-8", newline="\n")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._place.cleanup()

    def python(self, *args):
        """What it prints, or None when it fails."""
        env = {key: os.environ[key] for key in KEEPS if key in os.environ}
        try:
            done = subprocess.run([sys.executable, "-B", *args], cwd=self.root, env={**env, "PYTHONUTF8": "1", "PYTHONPATH": str(Path(self._place.name, "day"))},
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=SECONDS, check=False)
        except subprocess.TimeoutExpired:
            return None
        return done.stdout + done.stderr if done.returncode == 0 else None

    def run(self, *args):
        return self.python(*self.starts, *args)

    def text(self, *names):
        """The files with these names or endings, without their comments."""
        found = [path for path in sorted(self.root.rglob("*")) if path.is_file() and path.relative_to(self.root).as_posix().endswith(names)]
        return "\n".join(map(without_comments, found))


def without_comments(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".html":
        return re.sub(r"(?s)<!--.*?-->", "", text)
    if path.suffix in (".js", ".css"):
        return re.sub(r"(?s)/\*.*?\*/|(?m:(?<![:\"'`])//.*$)", "", text)
    return text


def _trees(root):
    for path in sorted(root.rglob("*.py")):
        try:
            yield path, ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, ValueError):
            continue


def imports(root):
    """The packages and modules that the Python of a project names, each by its first word."""
    found = set()
    for _, tree in _trees(root):
        for node in ast.walk(tree):
            names = [name.name for name in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
            found |= {name.split(".")[0] for name in names if name}
    return found


def packages(root):
    """Those that it imports or that somebody installed, and are neither of Python nor of the project."""
    own = {path.stem for path in root.rglob("*.py")} | {path.name for path in root.rglob("*") if path.is_dir()}
    its = {path.stem for path in root.iterdir()}  # the project itself may be installed in its environment
    installed = {name for path in root.rglob("*.dist-info") if (name := path.name.split("-")[0]) not in its or path.parent == root}
    return sorted(imports(root) - own - set(sys.stdlib_module_names) - {"__future__"} | installed - {"pip", "setuptools", "wheel"})  # every environment has those


# What gives the day or the hour when it is not told one: of `time`, with how many arguments it has been told.
TIMES = {"time": inf, "time_ns": inf, "localtime": 1, "gmtime": 1, "ctime": 1, "asctime": 1, "strftime": 2}
DATES = {"today", "now", "utcnow", "fromtimestamp", "utcfromtimestamp"}


def _looks(tree):
    """The places of a file that look at the clock. An option that is called `now` does not."""
    names = {(getattr(node, "module", None) or "") + "." + name.name: name.asname or name.name
             for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for name in node.names}
    dates = {names[name] for name in ("datetime.date", "datetime.datetime") if name in names}
    told = {id(node.func): len(node.args) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            its = ast.unparse(node.value)
            if node.attr in DATES and (its in dates or its in {f"{names.get('.datetime')}.{one}" for one in ("date", "datetime")}):
                yield node
            elif its == names.get(".time") and told.get(id(node), 0) < TIMES.get(node.attr, 0):
                yield node
        elif isinstance(node, ast.Name) and any(names.get(f"time.{name}") == node.id and told.get(id(node), 0) < enough for name, enough in TIMES.items()):
            yield node


def clock(root, apart=()):
    """How many places of its Python look at the clock, by themselves or through a function of the project that does, without the folders ``apart``."""
    trees = [tree for path, tree in _trees(root) if not {*apart} & {*path.relative_to(root).parts}]
    places = [node for tree in trees for node in _looks(tree)]
    ids, does, calls = {id(node) for node in places}, {}, []
    for tree in trees:
        calls += [getattr(node.func, "attr", getattr(node.func, "id", "")) for node in ast.walk(tree) if isinstance(node, ast.Call)]
        for function in ast.walk(tree):
            if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                its = does.setdefault(function.name, set())
                for node in ast.walk(function):
                    if id(node) in ids:
                        its.add(None)  # by itself
                    elif isinstance(node, ast.Call):
                        its.add(getattr(node.func, "attr", getattr(node.func, "id", "")))
    looks, before = {None}, set()
    while looks != before:
        before, looks = looks, looks | {name for name, its in does.items() if its & looks}
    return len(places) + sum(name in looks for name in calls)
