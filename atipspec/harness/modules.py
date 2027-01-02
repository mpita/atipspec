"""Which file an import names, worked out once: when the index is written. Every answer uses what was stored then.

It follows the rules of each language over the list of files and over what the project declares in pyproject.toml, requirements.txt,
tsconfig.json and package.json. What it says is one of three: a file, a library, or that it is not known. Between two files it never
chooses, and what is put together while the program runs is not known either: then it says which files it could be."""

from __future__ import annotations

import json
import re
import sys
import tomllib
from contextlib import suppress
from functools import cache, cached_property
from pathlib import Path
from posixpath import dirname, join, normpath, splitext

from ..errors import AtipSpecError
from ..trust import read_regular

OUTSIDE = "external:"  # a library: `external:py:flask`, `external:js:react`
UNRESOLVED = "unresolved:"  # then the repository and where it would be, with no extension
# What a specifier can stand for: `./x`, and `./x.js` that is written x.ts.
SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs", ".json", ".d.ts")
WRITTEN = {".js": (".js", ".ts", ".tsx", ".jsx", ".d.ts"), ".jsx": (".jsx", ".tsx"), ".mjs": (".mjs", ".mts"), ".cjs": (".cjs", ".cts")}
EXTENSION = re.compile(r"(?:\.d)?\.[cm]?[jt]sx?$|\.py$")
# What is declared, in the name of a file or of its node: when one changes, an import of any other file can mean something else.
CONFIG = re.compile(r"(?:^|[/:])(?:pyproject\.toml|package\.json|[jt]sconfig[\w.-]*\.json|requirements(?:[\w.-]*|/[\w.-]+)\.txt)$")
PACKAGE = re.compile(r"(@[\w.~-]+/)?\w[\w.-]*")
SCHEME = re.compile(r"(?:node|bun):[^/]+|(?:npm|jsr|https?):.+|data:")  # with any other, a tool of the project makes it
NODE = frozenset("""assert async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns domain events fs
    http http2 https inspector module net os path perf_hooks process punycode querystring readline repl stream string_decoder sys timers tls
    trace_events tty url util v8 vm wasi worker_threads zlib""".split())
DEPENDENCIES = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
LOOSE = re.compile(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/|,(?=\s*[}\]])', re.DOTALL)  # what JSON has not and tsconfig.json has


def stem(name):
    """The name of a file as a module: with no extension, and the folder for the file that stands for it."""
    name = EXTENSION.sub("", name)
    return name.removesuffix("/__init__").removesuffix("/index")


def gone(ref):
    """How a link to a file that is not there is stored: nobody can know its extension."""
    _, repo, name = ref.split(":", 2)
    return f"{UNRESOLVED}{repo}:{stem(name)}"


def _dict(value):
    return value if isinstance(value, dict) else {}


def _strings(value):
    inside = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [value] if isinstance(value, str) else [text for one in inside for text in _strings(one)]


def _at(folder, path):
    """A path that a file of settings says, from the root of the repository, whatever system it was written in."""
    found = normpath(join(folder, path.replace("\\", "/")))
    return "" if found == "." else found


@cache
def _plain(name):
    """The name of a distribution of Python, that can be written in several ways."""
    return re.sub(r"[-_.]+", "-", re.match(r"[\w.-]*", name.strip())[0]).lower()


class Modules:
    """``listed()``: {repository: {name of a file: its absolute path}}. It is asked only if a file is read, as most times none changed."""

    def __init__(self, listed=dict):
        self.listed, self.known = listed, {}

    @cached_property
    def repos(self):
        return {repo: Files(files) for repo, files in self.listed().items()}

    def meant(self, owner, spec):
        """(what ``spec`` names in the file ``owner``, the files that it could be when that is not known, both as they are stored). In
        Python ``spec`` is `module`, or `module#name` for a name that is taken from it. In both languages * is what is only known while
        it runs."""
        folder, _, name = owner.rpartition("/")
        itself = name if name.partition(".")[0] == spec.partition("#")[0] else ""  # redis.py imports redis, and that is not itself
        key = folder or owner.rpartition(":")[0], spec, name.endswith(".py"), itself
        if key not in self.known:
            _, repo, path = owner.split(":", 2)
            target, could = self._meant(repo, dirname(path), *key[1:])
            self.known[key] = target, could, json.dumps([target, *could])
        return self.known[key]

    def about(self, touched):
        """A word for each of these files, that came or went. An import that has none of them in it means what it meant, unless it has a *
        or, in a script, it is the name of a package or an alias. None: any import can mean something else."""
        words = {}
        for owner in touched if len(touched) < 50 else ():
            _, repo, path = owner.split(":", 2)
            folder, _, name = path.rpartition("/")
            words.setdefault((repo, folder), set()).add(name.partition(".")[0])
            if repo not in self.repos or words[repo, folder] & {"__init__", "index"}:
                return None
        for (repo, folder), names in words.items():  # the first module of a folder, or the last, says where others are looked for
            if not self.repos[repo].python_folders.get(folder, names) - names and any(owner.endswith(".py") for owner in touched):
                return None
        return set().union(*words.values()) if words else None

    def _meant(self, repo, folder, spec, python, itself):
        own = self.repos.get(repo) or Files({})
        found, could, otherwise = own.python(folder, spec, itself) if python else own.script(folder, spec)
        found, could = _nodes(repo, found), _nodes(repo, could)
        if otherwise.startswith(OUTSIDE) and not could:  # another repository of the workspace can have it
            for name, other in self.repos.items():
                if other is not own:
                    theirs, maybe = other.python_from_outside(spec, own.libraries) if python else (other.package(spec)[0], {})
                    found.update(_nodes(name, theirs))
                    could.update(_nodes(name, maybe))
        if len(found) == 1 and "*" not in spec:
            return next(iter(found)), ()
        could = tuple(sorted({node.partition("#")[0] for node in found or could}))
        if otherwise.startswith(OUTSIDE) and not could:
            return otherwise, ()
        return f"{UNRESOLVED}{repo}:{otherwise.removeprefix(OUTSIDE + 'py:').removeprefix(OUTSIDE + 'js:')}", could


def _nodes(repo, files):
    return {f"file:{repo}:{file}" + (f"#{name}" if name else ""): None for file, name in files.items()}


class Files:
    """Those of one repository. Each language answers with ({file: the name that is taken from it} by its rules, the same of what it
    could be when they say nothing, and what it is otherwise: the library, or where it would be)."""

    def __init__(self, files):
        self.files = files

    def _said(self, name):
        try:
            text = read_regular(Path(self.files[name])).decode("utf-8-sig")
            if name.endswith(".toml"):
                return tomllib.loads(text)
            with suppress(ValueError):
                return _dict(json.loads(text))
            for _ in range(2):  # a comma can be before a comment
                text = LOOSE.sub(lambda found: found[1] or "", text)
            return _dict(json.loads(text))
        except (AtipSpecError, OSError, ValueError, RecursionError):
            return {}

    def _named(self, last):
        return [name for name in self.files if name.rpartition("/")[2] == last]

    @cached_property
    def endings(self):
        """{the last part of the name of a module: the files that have it}, whatever folder they are in."""
        found = {}
        for name in self.files:
            found.setdefault(stem(name).rpartition("/")[2], []).append(name)
        return found

    def _ending(self, module, python):
        """The files that end like this path: where a module is when nothing says from which folder it is looked for."""
        found = {}
        for name in self.endings.get(module.rpartition("/")[2], ()):
            path = f"/{stem(name)}"
            before = path.removesuffix(f"/{module}")
            # What is inside of a package has a longer name.
            if before != path and name.endswith(".py") == python and not (python and f"{before}/__init__.py"[1:] in self.files):
                found[name] = ""
        return found

    def _like(self, *shapes):
        """The files with one of these names, where each * is anything but another folder."""
        asked = re.compile("|".join(re.escape(shape).replace(r"\*", r"(?!__init__\.)[^/]*") for shape in shapes))
        return [name for name in self.files if asked.fullmatch(name)]

    # Python

    @cached_property
    def projects(self):
        return [(dirname(name), said, _dict(said.get("tool"))) for name in self._named("pyproject.toml") for said in [self._said(name)]]

    @cached_property
    def declared(self):
        """{folder of a pyproject.toml: those where Python looks because it says so}"""
        found = {}
        for folder, _, tool in self.projects:
            own = _dict(tool.get("setuptools"))
            for said in (_dict(_dict(tool.get("pytest")).get("ini_options")).get("pythonpath"), _dict(own.get("package-dir")).get(""),
                         _dict(_dict(own.get("packages")).get("find")).get("where")):
                found.setdefault(folder, set()).update(_at(folder, path) for path in _strings(said))
        return found

    @cached_property
    def distributions(self):
        """The names under which others install what is here."""
        return {_plain(name) for _, said, tool in self.projects for part in (said.get("project"), tool.get("poetry"))
                if isinstance(name := _dict(part).get("name"), str)}

    @cached_property
    def libraries(self):
        """The distributions that the project asks for, and are not of it."""
        found = set()
        for _, said, tool in self.projects:
            project, poetry = _dict(said.get("project")), _dict(tool.get("poetry"))
            found.update(_strings(project.get("dependencies")), _strings(project.get("optional-dependencies")))
            found.update(one for group in _dict(said.get("dependency-groups")).values() for one in group if isinstance(one, str))
            for group in (poetry, *map(_dict, _dict(poetry.get("group")).values())):
                found.update(_dict(group.get("dependencies")))
        for name in self.files:
            if name.endswith(".txt") and CONFIG.search(name):
                try:
                    found.update(read_regular(Path(self.files[name])).decode("utf-8-sig").splitlines())
                except (AtipSpecError, OSError, ValueError):
                    continue
        return {_plain(name) for name in found} - self.distributions - {""}

    @cached_property
    def library_words(self):
        """What those distributions can be imported as: django-ninja as ninja, and PyYAML as yaml."""
        return {part.removeprefix("py") for name in self.libraries for part in name.split("-")} | self.libraries

    @cached_property
    def python_folders(self):
        """{folder: the modules in it}"""
        found = {}
        for name in self.files:
            if name.endswith(".py"):
                folder, _, last = name.rpartition("/")
                found.setdefault(folder, set()).add(last.removesuffix(".py"))
        return found

    @cached_property
    def roots(self):
        """{folder: the one where the package that it is in starts}: whoever runs it has that one in its path."""
        found = {}
        for folder in self.python_folders:
            found[folder] = folder
            while found[folder] and found[folder] + "/__init__.py" in self.files:
                found[folder] = dirname(found[folder])
        return found

    @cached_property
    def words(self):
        """What the name of a module of the project can start with, wherever it is looked for. With any other it is a library."""
        return set().union(*self.python_folders.values(), *(folder.split("/") for folder in self.python_folders))

    @cached_property
    def tops(self):
        """{first name of a module: the folders that have it}, of those declared and those where a package or a script starts."""
        found, roots = {}, {""}.union(self.roots.values(), *self.declared.values())
        for folder, inside in self.python_folders.items():
            names = inside - {"__init__"}
            while True:
                if folder in roots:
                    for name in names:
                        found.setdefault(name, set()).add(folder)
                if not folder:
                    break
                folder, _, last = folder.rpartition("/")
                names = {last}
        return found

    def _module(self, base):
        names = base + "/__init__.py", base + ".py"
        return self._like(*names) if "*" in base else next(([name] for name in names if name in self.files), [])

    def _modules(self, folders, parts, name):
        found = {}
        for folder in folders:
            base = "/".join(filter(None, (folder, *parts)))
            inside = self._module(f"{base}/{name}".lstrip("/")) if name else ()
            found.update(dict.fromkeys(inside, "") if inside else dict.fromkeys(self._module(base), name))
        return found

    def _ways(self, own, top, library):
        """The folders where a file whose package starts in ``own`` looks for a module, in groups: each one only if those before have
        nothing."""
        above = [own]
        while above[-1]:
            above.append(dirname(above[-1]))
        yield from (self.declared[up] for up in above if up in self.declared)
        if not library:  # a library that is asked for is not what a folder that nobody declares has with its name
            yield from ({up} for up in above)
            packages = {one for one in self.tops.get(top, ()) if f"{one}/{top}/__init__.py".lstrip("/") in self.files}
            yield packages.union(*self.declared.values())

    def python(self, folder, spec, itself=""):
        dots = len(spec) - len(spec.lstrip("."))
        module, _, name = spec[dots:].partition("#")
        parts = module.split(".") if module else []

        def place(home):
            return "/".join(filter(None, (home, *(parts or [name])))) + (f"#{name}" if parts and name else "")

        if dots:
            above = folder.split("/") if folder else []
            if dots > len(above) + 1:
                return {}, {}, spec
            home = "/".join(above[: len(above) + 1 - dots])
            return self._modules([home], parts, name), {}, place(home)
        top, outside = parts[0], f"{OUTSIDE}py:{parts[0]}"
        if "*" in top or top not in self.words:
            return {}, {}, "*" if "*" in top else outside
        own, folders, library = self.roots.get(folder, folder), self.tops.get(top, set()), _plain(top) in self.libraries
        if found := self._modules([own], parts, name):
            # Of a package, it is the folder that it is in, and nobody says that Python looks there: the library can be what it means.
            doubt = library and folder != own and own not in set().union(*self.declared.values())
            return {} if doubt else found, found if doubt else {}, place(own)
        if own not in folders and top in sys.stdlib_module_names:
            return {}, {}, outside
        ways = [{own}, *self._ways(own, top, library)]
        if found := next(filter(None, (self._modules(way, parts, name) for way in ways)), {}):
            return found, {}, place("")
        could = {}
        if not library:  # a script in a folder apart, one beside who imports it, as nobody knows how they are run, or what ends like it
            beside = {} if top in self.library_words or f"{top}.py" == itself else self._modules([folder], parts, name)
            ends = [way for way in ([*parts, name] if name else [], parts) if len(way) > 1]  # one word alone is the name of a library
            could = next(filter(None, (self._modules(folders, parts, name), beside, *(self._ending("/".join(way), True) for way in ends))), {})
        homes = next(filter(None, (way & folders for way in ways)), set())  # those that have the package, and not that module
        if could or homes:
            return {}, could, place(homes.pop() if len(homes) == 1 else "")
        return {}, {}, outside

    def python_from_outside(self, spec, libraries):
        """What another repository can take from this one: what is in a folder for sure, and a script that is alone perhaps."""
        module, _, name = spec.partition("#")
        parts = module.split(".")
        if parts[0] in sys.stdlib_module_names or _plain(parts[0]) in libraries - self.distributions:
            return {}, {}
        folders = self.tops.get(parts[0], set())
        sure = {folder for folder in folders if f"{folder}/{parts[0]}.py".lstrip("/") not in self.files}
        return self._modules(sure, parts, name), self._modules(folders - sure, parts, name)

    # JavaScript and TypeScript

    def _file(self, base, inside=False):
        """The files that a path can be: itself, with an extension, or the index of the folder, that is all if it is ``inside`` of it."""
        suffix = splitext(base)[1]
        ways = [[("" if base in ("", ".") else base + "/") + "index" + one for one in SUFFIXES]]
        if not inside:
            ways = [[base.removesuffix(suffix) + one for one in WRITTEN[suffix]], *ways] if suffix in WRITTEN else [[base], [base + one for one in SUFFIXES], *ways]
        if "*" in base:
            return dict.fromkeys(self._like(*(name for way in ways for name in way)), "")
        found = next(filter(None, ([name for name in way if name in self.files] for way in ways)), [])
        return dict.fromkeys([name for name in found if not name.endswith(".d.ts")] or found, "")  # that one only says the types of the other

    def _config(self, name, seen=()):
        """What a tsconfig.json says of where things are, with what it extends. Each folder is from the root of the repository."""
        said, folder, result = self._said(name), dirname(name), {}
        for parent in _strings(said.get("extends")):
            parent = _at(folder, parent + ("" if parent.endswith(".json") else ".json"))
            if parent in self.files and parent not in seen:
                result.update(self._config(parent, (*seen, name)))
        options = _dict(said.get("compilerOptions"))
        result.update({key: _at(folder, options[key]) for key in ("baseUrl", "outDir", "rootDir") if isinstance(options.get(key), str)})
        if isinstance(options.get("paths"), dict):
            result["paths"], result["from"] = {alias: _strings(targets) for alias, targets in options["paths"].items()}, folder
        return result

    @cached_property
    def configs(self):
        found = {}
        for name in sorted(self.files):
            if name.endswith(".json") and "sconfig" in name and CONFIG.search(name):
                found.setdefault(dirname(name), []).append(self._config(name))
        return found

    @cached_property
    def manifests(self):
        return [(dirname(name), self._said(name)) for name in self._named("package.json")]

    @cached_property
    def packages(self):
        """{name: [(folder, what its package.json says)]} of those that are here."""
        found = {}
        for folder, said in self.manifests:
            if isinstance(said.get("name"), str):
                found.setdefault(said["name"], []).append((folder, said))
        return found

    @cached_property
    def asked(self):
        """The packages that the project asks for, and are not of it."""
        return {name.removeprefix("@types/") for _, said in self.manifests for key in DEPENDENCIES for name in _dict(said.get(key))} - self.packages.keys()

    def package(self, spec):
        """What this import takes from the packages that are here, and where it would be: nowhere, if none has that name."""
        name, found, place = PACKAGE.match(spec), {}, None
        for folder, said in self.packages.get(name and name[0], ()):
            files, where = self._entry(folder, said, spec[len(name[0]) + 1:])
            found.update(files)
            place = place or where or spec
        return found, place

    def script(self, folder, spec):
        spec = spec.partition("?")[0]  # what follows is for the tool that builds it
        if not spec or spec == "*":
            return {}, {}, "*"
        if spec[0] == ".":
            base = normpath(join(folder, spec))
            inside = bool(re.search(r"(?:^|/)\.{0,2}$", spec))
            return {} if base.startswith("..") else self._file(base, inside), {}, stem(base)
        near, found, place, aliased = folder, {}, spec, False
        while near and near not in self.configs:
            near = dirname(near)
        for config in self.configs.get(near, ()):
            fits = [(alias == spec, len(before), alias) for alias in config.get("paths", ()) for before, star, after in [alias.partition("*")]
                    if alias == spec or star and spec.startswith(before) and spec.endswith(after)]
            if fits:
                before, star, after = (alias := max(fits)[2]).partition("*")
                rest = spec[len(before): len(spec) - len(after)]
                ways = [_at(config.get("baseUrl", config["from"]), to.replace("*", rest)) for to in config["paths"][alias]]
                found.update(next(filter(None, map(self._file, ways)), {}))
                if before and not aliased:
                    aliased, place = True, next(iter(ways), spec)
            elif "baseUrl" in config:
                found.update(self._file(_at(config["baseUrl"], spec)))
        if found:
            return found, {}, stem(place)
        found, where = self.package(spec)
        if where:
            return found, {}, stem(where)
        if ":" in spec:
            named = SCHEME.match(spec)
            return {}, {}, f"{OUTSIDE}js:{named[0]}" if named else spec
        name = PACKAGE.match(spec)
        own = name and name[0] in NODE and name[0] not in self.asked and not aliased
        library = name and f"{OUTSIDE}js:{'node:' if own else ''}{name[0]}"
        if name and (name[0] in self.asked or own):
            return {}, {}, library
        first, _, rest = spec.partition("/")
        if first in ("@", "~") and not aliased:  # no library has that name: it is where the sources are, and only the tool that builds it says so
            while folder and folder + "/package.json" not in self.files:
                folder = dirname(folder)
            found = {**self._file(_at(folder, "src/" + rest)), **self._file(_at(folder, rest))}
            if len(found) == 1:
                return found, {}, stem(spec)
        could = self._ending(stem(rest if first[:1] in ("", *"@~#$") else spec), False) if rest else {}
        return {}, could, library if library and not aliased and not could else stem(place)

    def _entry(self, folder, said, inner):
        """The source of what a package exports, and where it would be. What it names is often compiled, and not in the repository: then
        it is the file that its tsconfig.json compiles there, or the one in src/."""
        exports, wanted = said.get("exports"), "./" + inner if inner else "."
        if exports is None:
            named = [wanted] if inner else _strings([said.get(key) for key in ("types", "module", "main")]) or ["./index"]
        elif not isinstance(exports, dict) or not any(key.startswith(".") for key in exports):
            named = [] if inner else _strings(exports)
        elif wanted in exports:
            named = _strings(exports[wanted])
        else:
            fits = [key for key in exports for before, star, after in [key.partition("*")] if star and wanted.startswith(before) and wanted.endswith(after)]
            before, _, after = max(fits, key=len, default="").partition("*")
            named = [to.replace("*", wanted[len(before): len(wanted) - len(after)]) for to in _strings(exports[before + "*" + after])] if fits else []
        compiled = [(config["outDir"], config.get("rootDir", join(folder, "src"))) for config in self.configs.get(folder, ()) if "outDir" in config]
        found, place = {}, None
        for name in (_at(folder, re.sub(r"\.d\.([cm]?)ts$", r".\1js", name)) for name in named):
            first = join(folder, name.removeprefix(folder).strip("/").partition("/")[0])
            sources = [_at(source, name.removeprefix(out + "/")) for out, source in (*compiled, (first, join(folder, "src"))) if name.startswith(out + "/")]
            found.update(next(filter(None, map(self._file, (name, *sources))), {}))
            place = place or (*sources, name)[0]
        return found, place
