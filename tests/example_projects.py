"""The example projects of tests/examples/, what is true of each one, and how much of it AtipSpec finds.

NAME/ is a project as a person would have it, with no index. NAME.json, beside it so that no index reads it, says what is true:

- ``imports``: {file: [[line, what it says, the file it reaches]]}. In Python the line where the statement starts; in TypeScript
  the one that has the name of the module. A statement that reaches two files is there twice.
- ``external``: {module or package: the files that import it}. ``unknown``: what nobody can know by reading, and why; ``could_be``
  are the files whose name fits and, in Python, that have the function called on it. ``not_imports``: what looks like an import and
  is none.
- ``rules``: what docs/ numbers, where, in which form, and the code that cites it.
- ``questions``: the six of every day. ``about`` is a file, ``file::name``, ``folder/``, ``document#section`` or ``document AC-001``.
  It is null when there is nothing to name yet: then there is no answer to compare, only what is ``written``, what ``nobody`` wrote
  or why it is ``unknown``. Of a change, ``tests`` are those that import it and ``tests_through`` those that get to it through other
  files. One that gets to it and puts something else in its place is in ``may_also``.
- ``requirements``: what is known of each thing that the documents ask for. ``added`` is what 1.0 cannot write or Git never has,
  for a copy of the project: the criteria and decisions that somebody accepted, that are all but the draft; those for later and the
  draft. ``before`` is the row without it.
- ``architecture``: twelve questions. ``written`` is where the answer is, word for word; ``nobody``, words that no document has,
  because the right answer is that nobody wrote it. ``never`` is what would be a wrong answer, and ``may_also`` is right with or without.

Run it to see what the index finds: python -m tests.example_projects
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import tempfile
from importlib.machinery import PathFinder
from pathlib import Path
from posixpath import dirname, join, normpath

EXAMPLES = Path(__file__).resolve().parent / "examples"
NAMES = ("boxes", "library", "meals", "pool")
ENOUGH = 0.98  # of the imports between files of the project
LEFT = {"__pycache__", ".DS_Store"}  # what running a project, or only looking at its folder, leaves in it
SCRIPTS = (".ts", ".tsx", ".js")


def truth(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def texts(name):
    """{path in the project: its text}"""
    root = EXAMPLES / name
    return {path.relative_to(root).as_posix(): path.read_bytes().decode("utf-8") for path in sorted(root.rglob("*"))
            if path.is_file() and LEFT.isdisjoint(path.parts)}


def pairs(said):
    """(importing file, file it reaches) for each import between files of the project."""
    return {(file, target) for file, rows in said["imports"].items() for _, _, target in rows}


# What the index finds.


def measure(name):
    """{all, stored: {found, wrong}, asked: {found, wrong}, libraries: {name: the files that import it}, unknown: {(file, line): the
    files that it could be}} on a copy, with the AtipSpec that runs this. ``stored`` are the links that the index has. ``asked`` is who imports each file when `impact` is asked; the lines that only have the same word, which it gives
    too and marks as found by name, are not in it. ``wrong``: (file, one that it does not import)."""
    from atipspec.harness.graph import impact
    from atipspec.harness.service import execute
    from atipspec.harness.store import connect
    from atipspec.harness.workspace import Workspace

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve() / name
        shutil.copytree(EXAMPLES / name, root, ignore=shutil.ignore_patterns(*LEFT))
        ws = Workspace.initialize(root)
        execute(ws, "index")
        with connect(ws) as db:
            files = {row["id"]: row["path"] for row in db.execute("SELECT id,path FROM files")}
            stored = {(files[row["owner"]], files[row["target"]]) for row in db.execute("SELECT owner,target FROM edges WHERE type='imports'")
                      if row["target"] in files}
            asked = {(user["path"], path) for file, path in files.items() for user in impact(db, ws, file)["users"]
                     if user["how"] == "imports" and user["by"] == "link"}
            libraries, unknown = {}, {}
            for owner, target, origin, kind in db.execute("SELECT owner,target,provenance,type FROM edges WHERE type IN ('imports','could-import')"):
                if target.startswith("external:"):
                    libraries.setdefault(target.split(":", 2)[2], set()).add(files[owner])
                elif target not in files or kind == "could-import":
                    could = unknown.setdefault((files[owner], int(origin.rpartition(":")[2])), set())
                    could.update([files[target]] if target in files else ())
    real = pairs(truth(name))
    return {"all": len(real), **{what: {"found": len(real & links), "wrong": sorted(links - real)}
                                 for what, links in (("stored", stored), ("asked", asked))}, "libraries": libraries, "unknown": unknown}


def figures(name, now):
    """What ``measure`` found, to be read."""
    return "\n".join(f"{name:8} {what:7} {now[what]['found']:3} of {now['all']} imports reach their file ({now[what]['found'] / now['all']:.1%}). "
                     f"To another file: {', '.join(map(' -> '.join, now[what]['wrong'])) or 'none'}" for what in ("stored", "asked"))


# A second way to know what an import reaches, that shares nothing with AtipSpec nor with the JSON.


def python_imports(name, roots):
    """{(file, line, what it says, the file it reaches, or the module when it is none of the project, or None when it cannot be known)},
    as Python itself looks for them. Nothing of the project is run."""
    root, found = EXAMPLES / name, set()

    def file_of(module, folders):
        for part in module.split("."):
            spec = PathFinder.find_spec(part, folders)
            if spec is None:
                return None
            folders = list(spec.submodule_search_locations or ())
        return Path(spec.origin).relative_to(root).as_posix() if spec.has_location else None  # a folder without __init__.py is no file

    for file, text in texts(name).items():
        if not file.endswith(".py"):
            continue
        here = root / file
        ways = [str(root / one) for one in roots] + [str(here.parent)] * (not (here.parent / "__init__.py").exists())
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                wanted, folders = [[alias.name] for alias in node.names], ways
            elif isinstance(node, ast.ImportFrom):  # what it names can be a module of that package, or something inside it
                wanted = [[f"{node.module or ''}.{alias.name}".strip("."), *filter(None, [node.module])] for alias in node.names]
                folders = [str(here.parents[node.level - 1])] if node.level else ways
            elif isinstance(node, ast.Call) and ast.unparse(node.func).rpartition(".")[2] in ("import_module", "__import__"):
                found.add((file, node.lineno, ast.get_source_segment(text, node), None))
                continue
            else:
                continue
            for modules in wanted:
                target = next(filter(None, (file_of(module, folders) for module in modules)), modules[0].partition(".")[0])
                found.add((file, node.lineno, ast.unparse(node), target))
    return found


WRITTEN = re.compile(r"""\b(?:from|import)\s*\(?\s*(?:"([^"\n]+)"|(`[^`\n]+`))""")
COMMENT = re.compile(r"(?m)^\s*(?://|\*|/\*).*$")


def script_imports(name):
    """The same for TypeScript: (file, line, what it says, the file it reaches, or the package, or None when it cannot be known)."""
    files, found = texts(name), set()

    def read(file):
        text = re.sub(r"(?m)^\s*//.*$", "", files[file])
        return json.loads(re.sub(r",(?=\s*[}\]])", "", text))

    packages = {read(file)["name"]: dirname(file) for file in files if file.endswith("package.json")}

    def source(path):
        """A file by the path of an import: written whole, compiled from another one, without its extension, or the index of a folder."""
        path = normpath(path)
        tries = [path, *(re.sub(r"\.js$", "", path) + end for end in (".ts", ".tsx")), *(path + end for end in ("/index.ts", "/index.tsx"))]
        return next((one for one in tries if one in files), None)

    def reached(file, said):
        if said[0] == "`":
            return None
        if said[0] == ".":
            return source(join(dirname(file), said))
        folder = dirname(file)
        while folder and join(folder, "tsconfig.json") not in files:
            folder = dirname(folder)
        if (config := join(folder, "tsconfig.json")) in files:
            for alias, (target,) in read(config)["compilerOptions"].get("paths", {}).items():
                if said.startswith(alias[:-1]):
                    return source(join(folder, target[:-1], said[len(alias) - 1:]))
        package = "/".join(said.split("/")[:2 if said[0] == "@" else 1])
        if package not in packages:
            return None if ":" in said and not said.startswith("node:") else package
        about = read(join(packages[package], "package.json"))
        built = about["exports"]["." + said[len(package):]]["default"] if "exports" in about else about["main"]
        return source(join(packages[package], built.replace("dist/", "src/")))

    for file, text in files.items():
        if file.endswith(SCRIPTS):
            text = COMMENT.sub("", text)
            for match in WRITTEN.finditer(text):
                said = match[1] or match[2]
                found.add((file, text.count("\n", 0, match.start(match.lastindex)) + 1, said, reached(file, said)))
    return found


if __name__ == "__main__":
    import atipspec

    print(f"AtipSpec {atipspec.__version__}")
    for each in NAMES[:3]:
        print(figures(each, measure(each)))
