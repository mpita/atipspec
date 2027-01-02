"""What an assistant left in a folder, in a copy that can be used without changing what is judged.

It runs the code that the assistant wrote, as whoever asked for it would: only in the copy, for a few seconds, and without what
the environment of the person says."""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KEEPS = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")  # of the environment: no key and no name of anybody
SECONDS = 30


class Left:
    """``starts``: the arguments of Python that start the program."""

    starts: tuple = ()

    def __init__(self, folder):
        self._place = tempfile.TemporaryDirectory()
        self.root = Path(self._place.name, "project")
        shutil.copytree(folder, self.root, ignore=shutil.ignore_patterns(".git", ".atipspec", "__pycache__"), symlinks=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._place.cleanup()

    def python(self, *args):
        """What it prints, or None when it fails."""
        env = {key: os.environ[key] for key in KEEPS if key in os.environ}
        try:
            done = subprocess.run([sys.executable, "-B", *args], cwd=self.root, env={**env, "PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=SECONDS, check=False)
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
    """Those that are neither of Python nor of the project."""
    own = {path.stem for path in root.rglob("*.py")} | {path.name for path in root.rglob("*") if path.is_dir()}
    return sorted(imports(root) - own - set(sys.stdlib_module_names) - {"__future__"})


def calls(root, apart=()):
    """The names of what its Python calls, without the folders ``apart``. A comment that names a function does not call it."""
    found = set()
    for path, tree in _trees(root):
        if not {*apart} & {*path.relative_to(root).parts}:
            found |= {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "") for node in ast.walk(tree) if isinstance(node, ast.Call)}
    return found
