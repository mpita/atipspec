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


def packages(root):
    """The packages that the Python of a project imports and are neither of Python nor of the project."""
    found, own = set(), {path.stem for path in root.rglob("*.py")} | {path.name for path in root.rglob("*") if path.is_dir()}
    for path in root.rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            names = [name.name for name in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
            found |= {name.split(".")[0] for name in names if name}
    return sorted(found - own - set(sys.stdlib_module_names) - {"__future__"})
