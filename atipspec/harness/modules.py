"""Which file of a repository an import names, worked out once: when the index is written.

It follows the rules of each language over the list of files and over what the project declares in pyproject.toml, tsconfig.json
and package.json. Between two candidates it never chooses, and that import stays unknown."""

from __future__ import annotations

import json
import re
import sys
import tomllib
from functools import cached_property
from pathlib import Path
from posixpath import dirname, join, normpath, splitext

from ..errors import AtipSpecError
from ..trust import read_regular

# What a specifier can stand for: `./x`, and `./x.js` that is written x.ts.
SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs", ".json", ".d.ts")
WRITTEN = {".js": (".js", ".ts", ".tsx", ".jsx", ".d.ts"), ".jsx": (".jsx", ".tsx"), ".mjs": (".mjs", ".mts"), ".cjs": (".cjs", ".cts")}
CONFIG = re.compile(r"(?:^|/)(?:pyproject\.toml|package\.json|[jt]sconfig[\w.-]*\.json)$")
PACKAGE = re.compile(r"(@[\w.~-]+/)?\w[\w.-]*")
LOOSE = re.compile(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/|,(?=\s*[}\]])', re.DOTALL)  # what JSON has not and tsconfig.json has


def _strings(value):
    return [value] if isinstance(value, str) else [s for v in (value.values() if isinstance(value, dict) else value or ()) for s in _strings(v)]


class Modules:
    """``files``: {name: absolute path} of the repository."""

    def __init__(self, files=None):
        self.files, self.known = files or {}, {}

    def file_of(self, path, spec):
        """(file, name in it) that ``spec`` means in the file ``path``. The file is None if nothing sure is known, and
        `external:...` if the project has nothing of that name."""
        python = path.endswith(".py")
        key = path if python and spec[0] == "." else dirname(path), spec, python
        if key not in self.known:
            self.known[key] = self._python(path, spec) if python else (self._script(dirname(path), spec), "")
        return self.known[key]

    def written(self, path, spec):
        """The file an import would name if there was nothing to know: from its folder, or from the root of the repository."""
        if not path.endswith(".py"):
            target = normpath(join(dirname(path), spec)) if spec[0] == "." else spec
            return target + ("" if splitext(target)[1] else splitext(path)[1])
        dots = len(spec) - len(spec.lstrip("."))
        module, _, symbol = spec[dots:].partition("#")
        above = dirname(path).split("/")[: 1 - dots or None] if dots and "/" in path else []
        return "/".join([*above, *(module or symbol).split(".")]) + ".py" + ("#" + symbol if module and symbol else "")

    @cached_property
    def offers(self):
        """What another repository can import from this one, as it would be outside of it."""
        return {"external:py:" + name for name in self.tops} | {"external:js:" + name for name in self.packages}

    def _data(self, name):
        try:
            text = read_regular(Path(self.files[name])).decode("utf-8")
            return tomllib.loads(text) if name.endswith(".toml") else json.loads(LOOSE.sub(lambda m: m[1] or "", text))
        except (AtipSpecError, OSError, ValueError, RecursionError):
            return {}

    # Python

    def _root(self, name):
        """The folder where the package of a file starts: whoever runs it has that one in its path."""
        folder = dirname(name)
        while folder and folder + "/__init__.py" in self.files:
            folder = dirname(folder)
        return folder

    @cached_property
    def declared(self):
        """The folders where Python looks because the project says so."""
        roots = {""}
        for name in self.files:
            if name.endswith("pyproject.toml"):
                tool = self._data(name).get("tool") or {}
                own = tool.get("setuptools") or {}
                packages = own.get("packages")
                for said in ((tool.get("pytest") or {}).get("ini_options") or {}).get("pythonpath"), (own.get("package-dir") or {}).get(""), \
                        ((packages if isinstance(packages, dict) else {}).get("find") or {}).get("where"):
                    roots.update(normpath(join(dirname(name), folder)).removeprefix(".") for folder in _strings(said))
        return roots

    @cached_property
    def tops(self):
        """{first name of a module: the folders that have it}, of those declared and those where a package or a script starts."""
        files, found = [name for name in self.files if name.endswith(".py")], {}
        roots = self.declared.union(map(self._root, files))
        for name in files:
            folder, _, last = name.rpartition("/")
            last = last.removesuffix(".py")
            while True:
                if folder in roots and last != "__init__":
                    found.setdefault(last, set()).add(folder)
                if not folder:
                    break
                folder, _, last = folder.rpartition("/")
        return found

    def _module(self, base):
        return next((name for name in (base + "/__init__.py", base + ".py") if name in self.files), None)

    def _python(self, path, spec):
        dots = len(spec) - len(spec.lstrip("."))
        module, _, symbol = spec[dots:].partition("#")
        parts = module.split(".") if module else []
        if dots:
            above = dirname(path).split("/") if "/" in path else []
            if dots - 1 > len(above):
                return None, symbol
            folders = own = {"/".join(above[: len(above) + 1 - dots])}
        else:
            folders, own = self.tops.get(parts[0], set()), {self._root(path)}
            if not folders or parts[0] in sys.stdlib_module_names and not own & folders:
                return "external:py:" + parts[0], symbol
            # A script in a folder apart may only be called as a library that is installed.
            folders = {folder for folder in folders if folder in self.declared or path.startswith(folder + "/") or f"{folder}/{parts[0]}/__init__.py" in self.files}
        for some in (own & folders, folders):  # its own package first, and then the only one there is
            found = set()
            for folder in some:
                base = "/".join(filter(None, (folder, *parts)))
                inner = symbol and self._module(f"{base}/{symbol}" if base else symbol)
                if inner or (base and self._module(base)):
                    found.add((inner, "") if inner else (self._module(base), symbol))
            if found:
                return found.pop() if len(found) == 1 else (None, symbol)
        return None, symbol

    # JavaScript and TypeScript

    def _file(self, base):
        base = normpath(base)
        stem, suffix = splitext(base)
        if suffix in WRITTEN:
            found = [stem + s for s in WRITTEN[suffix] if stem + s in self.files]
        else:
            found = [base] if base in self.files else [base + s for s in SUFFIXES if base + s in self.files]
        if not found:
            found = [f"{base}/index{s}" for s in SUFFIXES if f"{base}/index{s}" in self.files]
        found = [name for name in found if not name.endswith(".d.ts")] or found  # it only says the types of the other
        return found[0] if len(found) == 1 else None

    def _config(self, name, seen=()):
        """What a tsconfig.json says of where things are, with what it extends; each folder from the root of the repository."""
        said, folder, result = self._data(name), dirname(name), {}
        for parent in _strings(said.get("extends")):
            parent = normpath(join(folder, parent + ("" if parent.endswith(".json") else ".json")))
            if parent in self.files and parent not in seen:
                result.update(self._config(parent, (*seen, name)))
        options = said.get("compilerOptions") or {}
        result.update({key: normpath(join(folder, options[key])) for key in ("baseUrl", "outDir", "rootDir") if isinstance(options.get(key), str)})
        if isinstance(options.get("paths"), dict):
            result["paths"] = {alias: [join(result.get("baseUrl", folder), to) for to in _strings(targets)] for alias, targets in options["paths"].items()}
        return result

    @cached_property
    def configs(self):
        found = {}
        for name in sorted(self.files):
            if CONFIG.search(name) and "tsconfig" in name or name.endswith("jsconfig.json"):
                found.setdefault(dirname(name), []).append(self._config(name))
        return found

    @cached_property
    def packages(self):
        found = {}
        for name in self.files:
            if name.rpartition("/")[2] == "package.json" and isinstance(said := self._data(name), dict) and isinstance(said.get("name"), str):
                found.setdefault(said["name"], []).append((dirname(name), said))
        return found

    def _script(self, folder, spec):
        if spec[0] == ".":
            target = normpath(join(folder, spec.partition("?")[0]))
            return None if target.startswith("..") else self._file(target)
        near = folder
        while near and near not in self.configs:
            near = dirname(near)
        found, aliased = set(), False
        for config in self.configs.get(near, ()):
            fits = [(alias.partition("*")[0], alias) for alias in config.get("paths", ())
                    if alias == spec or "*" in alias and spec.startswith(alias.partition("*")[0]) and spec.endswith(alias.partition("*")[2])]
            if fits:
                before, alias = max(fits, key=lambda fit: (fit[1] == spec, len(fit[0])))
                rest = spec[len(before): len(spec) - len(alias.partition("*")[2])]
                aliased = aliased or bool(before)
                found.add(next(filter(None, (self._file(to.replace("*", rest)) for to in config["paths"][alias])), None))
            elif "baseUrl" in config:
                found.add(self._file(join(config["baseUrl"], spec)))
        if found := found - {None}:
            return found.pop() if len(found) == 1 else None
        name = PACKAGE.match(spec)
        if name and name[0] in self.packages:
            found = {self._entry(at, said, spec[len(name[0]) + 1:]) for at, said in self.packages[name[0]]}
            return found.pop() if len(found) == 1 else None
        return "external:js:" + name[0] if name and not aliased else None

    def _entry(self, folder, said, inner):
        """The source of what a package of the repository exports: a compiled file is the one its tsconfig.json compiles there."""
        exports, wanted = said.get("exports"), "./" + inner if inner else "."
        if exports is None:
            named = [wanted] if inner else _strings([said.get(key) for key in ("types", "module", "main")]) or ["./index"]
        elif not isinstance(exports, dict) or not any(key.startswith(".") for key in exports):
            named = [] if inner else _strings(exports)
        elif wanted in exports:
            named = _strings(exports[wanted])
        else:
            fits = [key for key in exports if "*" in key and wanted.startswith(key.partition("*")[0]) and wanted.endswith(key.partition("*")[2])]
            before, _, after = max(fits, key=len, default="").partition("*")
            named = [to.replace("*", wanted[len(before): len(wanted) - len(after)]) for to in _strings(exports[before + "*" + after])] if fits else []
        found = set()
        for name in named:
            name = normpath(join(folder, re.sub(r"\.d\.([cm]?)ts$", r".\1js", name)))
            sources = [config["rootDir"] + name.removeprefix(config["outDir"]) for config in self.configs.get(folder, ())
                       if {"rootDir", "outDir"} <= config.keys() and name.startswith(config["outDir"] + "/")]
            found.update(self._file(source) for source in (name, *sources))
        found.discard(None)
        return found.pop() if len(found) == 1 else None
