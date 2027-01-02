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
from ..trust import digest, read_regular
from .reader import SCRIPT
from .store import get

OUTSIDE = "external:"  # a library: `external:py:flask`, `external:js:react`
UNRESOLVED = "unresolved:"  # then the repository and where it would be, with no extension
# What a specifier can stand for: `./x`, and `./x.js` that is written x.ts.
SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs", ".vue", ".json", ".d.ts")
# Of two with one name, the first of these is what a program gets: .js and .ts are the same to it, and a .d.ts only says the types of another.
AFTER = (".vue", ".json", ".d.ts")
# TypeScript adds fewer to a name that it looks for from baseUrl, where a library can have it, and no .json to one of paths. Some of the tools
# that build add them, so what they would find is only what it could be.
NAMED = tuple(one for one in SUFFIXES if one != ".json")
BASED = tuple(one for one in NAMED if one[1] not in "mc")
WRITTEN = {".js": (".js", ".ts", ".tsx", ".jsx", ".d.ts"), ".jsx": (".jsx", ".tsx"), ".mjs": (".mjs", ".mts"), ".cjs": (".cjs", ".cts")}
EXTENSION = re.compile(r"(?:\.d)?\.[cm]?[jt]sx?$|\.(?:py|vue)$")
# What is declared, by the name of a file. A tsconfig.json can extend any other .json.
CONFIG = re.compile(r"(?:^|/)(?:pyproject\.toml|package\.json|[jt]sconfig[\w.-]*\.json|requirements(?:[\w.-]*|/[\w.-]+)\.txt|manage\.py)$")
SETTINGS = (".json", ".toml", ".txt", "manage.py")  # how those names end: when one changes, an import of any other file can mean something else
MANY = 40  # words: with more, to look at every import is as fast
PACKAGE = re.compile(r"(@[\w.~-]+/)?\w[\w.-]*")
SCHEME = re.compile(r"(?:node|bun):[^/]+|(?:npm|jsr|https?):.+|data:")  # with any other, a tool of the project makes it
NODE = frozenset("""assert async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns domain events fs
    http http2 https inspector module net os path perf_hooks process punycode querystring readline repl stream string_decoder sys timers tls
    trace_events tty url util v8 vm wasi worker_threads zlib""".split())
DEPENDENCIES = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
ENTRIES = ("exports", "types", "module", "main")
KINDS = ("esm", "es", "cjs", "umd", "types", "src")  # folders in the one of what is compiled
LOOSE = re.compile(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/|,(?=\s*[}\]])', re.DOTALL)  # what JSON has not and tsconfig.json has


def stem(name):
    """The name of a file as a module: with no extension, and the folder for the file that stands for it."""
    name = EXTENSION.sub("", name)
    return name.removesuffix("/__init__").removesuffix("/index")


def gone(ref):
    """How a link to a file that is not there is stored: nobody can know its extension."""
    _, repo, name = ref.split(":", 2)
    return f"{UNRESOLVED}{repo}:{stem(name)}"


def unsure(db, ref, there=False):
    """How an import of this file can be stored when it is not there and nothing of its folder says where it was: as a library that has its
    name, or the one of a folder that it was in, and that nobody asks for. ``there``: also if it is, as a tool can be told to look in that folder."""
    repo, name = ref.partition("#")[0].split(":", 2)[1:]
    language = "py" if name.endswith(".py") else "js"
    if not name.endswith((".py", *SCRIPT)) or not there and db.execute("SELECT 1 FROM files WHERE repo=? AND path=?", (repo, name)).fetchone():
        return []
    asked = ((get(db, "declared") or {}).get(repo) or {}).get(language, ())
    return [f"{OUTSIDE}{language}:{part}" for part in stem(name).split("/")
            if (_plain(part) not in asked and part not in sys.stdlib_module_names if language == "py" else part not in asked)]


def told(target):
    """What is not known, as it is written. In what is stored a # is before a name that is taken from a file, and an alias can start with it."""
    return target.split(":", 2)[2].replace("%23", "#")


def _last(path):
    """The last part of a path, with no extension."""
    name = EXTENSION.sub("", path.rpartition("/")[2])
    return name[:name.rfind(".")] if name.rfind(".") > 0 else name


def _dict(value):
    return value if isinstance(value, dict) else {}


def _strings(value):
    inside = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [value] if isinstance(value, str) else [text for one in inside for text in _strings(one)]


def _at(folder, path):
    """A path that a file of settings says, from the root of the repository, whatever system it was written in."""
    found = normpath(join(folder, path.replace("\\", "/")))
    return "" if found == "." else found


def _shape(*names):
    return re.compile("|".join(re.escape(name).replace(r"\*\*/", "(?:.*/)?").replace(r"\*", r"(?!__init__\.)[^/]*") for name in names))


def _up(folder, until=""):
    """This folder, the one that it is in, and so on, without the last."""
    while folder != until:
        yield folder
        folder = dirname(folder)


@cache
def _plain(name):
    """The name of a distribution of Python, that can be written in several ways."""
    return re.sub(r"[-_.]+", "-", re.match(r"[\w.-]*", name.strip())[0]).lower()


class Modules:
    """``listed()``: {repository: {name of a file: its absolute path}}. It is asked only if a file is read, as most times none changed.
    ``away``: whether a repository of the workspace is not here, and nobody can know what it has."""

    def __init__(self, listed=dict, away=False):
        self.listed, self.away, self.known = listed, away, {}

    @cached_property
    def repos(self):
        return {repo: Files(files) for repo, files in self.listed().items()}

    def meant(self, owner, spec):
        """(what ``spec`` names in the file ``owner``, the files that it could be when that is not known, both as they are stored). In
        Python ``spec`` is `module`, or `module#name` for a name that is taken from it. In both languages * is what is only known while
        it runs."""
        folder, _, name = owner.rpartition("/")
        python = name.endswith(".py")
        itself = name if python and spec.startswith(name[:-3]) and spec[len(name) - 3:][:1] in ("", ".", "#") else ""  # redis.py imports redis, and that is not itself
        key = folder or owner.rpartition(":")[0], spec, python, itself
        if key not in self.known:
            _, repo, path = owner.split(":", 2)
            target, could = self._meant(repo, dirname(path), *key[1:])
            self.known[key] = target, could, "\t".join((target, *could)).replace("\n", " ")
        return self.known[key]

    def settings(self):
        """{repository: what it declares}. While it is the same, no import means another thing for that."""
        return {repo: files.settings for repo, files in self.repos.items()}

    def about(self, touched):
        """What can mean something else when these files, that came or went, are all that changed: (words that an import has written, the
        folders whose files of Python look for everything in another place, a test of one import). None: any import can."""
        words, below, homes, ends = set(), [], set(), False
        for repo, paths in _grouped(owner.split(":", 2)[1:] for owner in touched).items():
            if repo not in self.repos:
                return None
            more, folders, up = self.repos[repo].about(paths)
            words |= more
            below += [f"file:{repo}:{folder}/" for folder in folders]
            ends |= up
            for path in paths:
                homes.update(path.split("/")[:-1][-2 if stem(path) != EXTENSION.sub("", path) else -1:])
        if len(words) > MANY:
            return None

        def fits(owner, spec):
            if any(word in spec for word in words) or ends and spec[-1] in "./" or owner.endswith(".py") and owner.startswith(tuple(below)):
                return True
            before, star, after = spec.partition("*")
            if not star or spec == "*":
                return False
            folder = before.rpartition("/")[0].rpartition("/")[2]
            return spec[0] != "." or owner.endswith(".py") or "/" in after or folder.strip(".") == "" or folder in homes

        return words, below, fits

    def _meant(self, repo, folder, spec, python, itself):
        own = self.repos.get(repo) or Files({})
        found, could, otherwise = own.python(folder, spec, itself) if python else own.script(folder, spec)
        found = _nodes(repo, found)
        if len(found) == 1 and "*" not in spec:
            return *found, ()
        could = _nodes(repo, could)
        if otherwise.startswith(OUTSIDE) and not could:  # another repository of the workspace can have it
            for name, other in self.repos.items():
                if other is not own:
                    theirs, maybe = other.python_from_outside(spec, own.libraries) if python else (other.package(spec)[0], {})
                    found.update(_nodes(name, theirs))
                    could.update(_nodes(name, maybe))
        if len(found) == 1 and "*" not in spec:
            return next(iter(found)), ()
        could = tuple(sorted({node.partition("#")[0] for node in found or could}))
        library = otherwise.removeprefix(f"{OUTSIDE}{'py' if python else 'js'}:")
        if library != otherwise and not could and not (self.away and not own.asks(library, python)):
            return otherwise, ()
        return f"{UNRESOLVED}{repo}:{library if python else library.replace('#', '%23')}", could


def _nodes(repo, files):
    return {f"file:{repo}:{file}" + (f"#{name}" if name else ""): None for file, name in files.items()}


def _grouped(pairs):
    found = {}
    for key, value in pairs:
        found.setdefault(key, []).append(value)
    return found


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

    @cached_property
    def declaring(self):
        """{the last part of a name: the files of settings that have it}"""
        return _grouped((name.rpartition("/")[2], name) for name in self.files if name.endswith(SETTINGS) and CONFIG.search(name))

    @cached_property
    def folders(self):
        """{folder: the files in it}"""
        return _grouped((name.rpartition("/")[0], name) for name in self.files)

    @cached_property
    def endings(self):
        """{the last part of the name of a module: the files that have it}, whatever folder they are in."""
        return _grouped((stem(name).rpartition("/")[2], name) for name in self.files)

    @cached_property
    def settings(self):
        """A mark of all that is declared here, and of nothing else that those files say, and the libraries that it asks for."""
        packages = [(folder, [said.get(key) for key in ("name", *ENTRIES)]) for folder, said in self.manifests]
        declared = [(folder, sorted(ways)) for folder, ways in self.declared.items() if ways]
        mark = digest(repr((self.configs, packages, declared, sorted(self.starts), sorted(self.distributions))).encode())
        return {"mark": mark, "py": sorted(self.libraries), "js": sorted(self.asked)}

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
        """The files with one of these names, where each * is anything but another folder, and **/ any folders."""
        found = {}
        for folder, names in _grouped((dirname(shape), shape) for shape in shapes).items():
            asked, home = _shape(*names), _shape(folder + "/")
            inside = [folder] if "*" not in folder else [one for one in self.folders if home.fullmatch(one + "/")]
            found.update(dict.fromkeys(name for one in inside for name in self.folders.get(one, ()) if asked.fullmatch(name)))
        return [*found]

    def asks(self, library, python):
        """Whether this is a library for sure: the language has it, or the project asks for it."""
        if python:
            return library in sys.stdlib_module_names or _plain(library) in self.libraries
        return ":" in library or library in self.asked

    def about(self, paths):
        """What an import that can be about these files has written in it, whose files of Python look in other places, and whether one that
        ends in . or / can be too."""
        words, below, ends = set(), set(), False
        for path in paths:
            folder, last = dirname(path), _last(path)
            whole = last in ("index", "__init__")  # it is what its folder means
            its = {last, *([folder.rpartition("/")[2]] if whole and folder else [])}
            words |= its
            if path.endswith(".py"):
                continue
            ends |= whole
            for home, said in self.manifests:
                if folder == home or folder.startswith(home + "/") or not home:
                    entries = _strings([said.get(key) for key in ENTRIES])
                    near = {home, join(home, "src"), *(dirname(_at(home, entry)) for entry in entries), *(config["rootDir"] for config in self.configs.get(home, ()) if "rootDir" in config)}
                    if {_last(entry) for entry in entries} - {"index"} & its or whole and folder in near:
                        words.update(filter(None, (said.get("name") if isinstance(said.get("name"), str) else "", home.rpartition("/")[2])))
                        ends = True
            for config in (one for several in self.configs.values() for one in several):
                words.update(alias.partition("*")[0] for alias, targets in config.get("paths", {}).items() if its & set(map(_last, targets)))
        modules = _grouped((dirname(path), _last(path)) for path in paths if path.endswith(".py"))
        if modules:
            more, below = self._places(modules)
            words |= more
        return words, below, ends

    # Python

    @cached_property
    def projects(self):
        return [(dirname(name), said, _dict(said.get("tool"))) for name in self.declaring.get("pyproject.toml", ()) for said in [self._said(name)]]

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
        for name in (name for last, names in self.declaring.items() if last.endswith(".txt") for name in names):
            try:
                found.update(read_regular(Path(self.files[name])).decode("utf-8-sig").splitlines())
            except (AtipSpecError, OSError, ValueError):
                continue
        return {_plain(name) for name in found} - self.distributions - {""}

    @cached_property
    def starts(self):
        """The folders where Python looks for sure, before its own library: those that are declared, and where a manage.py is, as it is only run."""
        return set().union(*self.declared.values(), map(dirname, self.declaring.get("manage.py", ())))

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

    def _places(self, came):
        """The same as in about(), when these modules ({folder: their names}) came or went: an __init__.py, or the first module of a folder,
        says from which folder the others are looked for. (words, folders)."""
        words, below, steady = set(), [], {}  # steady: the folders that had modules and have them, and whether directly in them
        for folder, names in self.python_folders.items():
            if names - set(came.get(folder, ())):
                for up in _up(folder):
                    if up in steady:
                        break
                    steady[up] = False
                steady[folder] = True
        marked = {folder for folder, names in came.items() if "__init__" in names}

        def start(folder):
            """(where the package that it is in starts, whether one of these files changes that)"""
            ways = []
            while folder and (folder in marked or folder + "/__init__.py" in self.files):
                ways.append(folder)
                folder = dirname(folder)
            return folder, ways

        for folder in came:
            words.update(up.rpartition("/")[2] for up in _up(folder) if up not in steady)
            up, ways = start(folder)
            begin = [way for way in ways if way in marked]
            below += begin
            if up and not any(its and self.roots[one] == up and marked.isdisjoint(start(one)[1]) for one, its in steady.items()):
                begin.append(up)
            for up in begin:  # what is directly in it can be looked for from there, or no longer
                words |= self.python_folders.get(up, set()).union(one.removeprefix(up + "/").partition("/")[0] for one in self.python_folders if one.startswith(up + "/"))
        return words, below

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

        def look(folders):
            found = self._modules(folders, parts, name)
            if itself:
                found.pop(join(folder, itself), None)
            return found

        own, folders = self.roots.get(folder, folder), self.tops.get(top, set()) - ({folder} if itself else set())
        known, standard, library = own in self.starts, top in sys.stdlib_module_names, _plain(top) in self.libraries
        if found := look([own]):
            # Nobody says that Python looks in this folder before it looks for its own modules and for what is installed.
            doubt = (standard or library) and not known
            return {} if doubt else found, found if doubt else {}, place(own)
        if standard and not (known and own in folders):
            return {}, {}, outside
        ways, near = [{own}] * (known or not library), {}
        for up in (*_up(own), ""):  # from the nearest: what it declares, and then itself
            ways.append(self.declared.get(up, set()))
            if found := look(ways[-1]):
                both = {**near, **found}
                return ({}, both, place("")) if near and both != found else (found, {}, place(""))
            if not library:  # a library that is asked for is not what a folder that nobody declares has with its name
                ways.append({up})
                near = near or look([up])
        if near:
            return near, {}, place("")
        could, inner, homes = {}, [*_up(folder, own)], set()
        if not library:
            ways.append({one for one in folders if f"{one}/{top}/__init__.py".lstrip("/") in self.files}.union(*self.declared.values()))
            if found := look(ways[-1]):
                return found, {}, place("")
            # A script in a folder apart, or one of the package that it is in, as nobody knows how they are run. Or what ends like it.
            could = {**look(folders), **look(inner)}
            ends = [way for way in ([*parts, name] if name else [], parts) if len(way) > 1]  # one word alone is the name of a library
            could = could or next(filter(None, (self._ending("/".join(way), True) for way in ends)), {})
            homes = {one for one in inner if f"{one}/{top}" in self.python_folders}
        homes = next(filter(None, (way & folders for way in ways)), homes)  # those that have the package, and not that module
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

    def _file(self, base, inside=False, main=True, ends=SUFFIXES):
        """The files that a path can be: itself, with one of these ``ends``, or what its folder means, that is all if it is ``inside`` of it.
        ``main``: whether the package.json of that folder says it."""
        suffix, index = splitext(base)[1], ("" if base in ("", ".") else base + "/") + "index"
        ways = [] if inside else [[base.removesuffix(suffix) + one for one in WRITTEN[suffix]]] if suffix in WRITTEN else [[base], [base + one for one in ends]]
        if "*" in base:
            return dict.fromkeys(self._like(*(name for way in ways for name in way), *(index + one for one in SUFFIXES)), "")
        for way in ways:
            if found := [name for name in way if name in self.files]:
                return self._first(found)
        home = "" if base == "." else base
        if main and home in self.mains and (found := self._entry(home, {**self.mains[home], "exports": None}, "")[0]):
            return found
        return self._first([name for one in SUFFIXES if (name := index + one) in self.files])

    def _first(self, found):
        """Of these with one name, what a program gets. There is a doubt if it can get more than one, as with .js and .ts."""
        if len(found) > 1:
            last = [next((n for n, end in enumerate(AFTER, 1) if name.endswith(end)), 0) for name in found]
            found = [name for name, n in zip(found, last) if n == min(last)]
        return dict.fromkeys(found, "")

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
        for name in sorted(name for last, names in self.declaring.items() if last.endswith(".json") and last != "package.json" for name in names):
            found.setdefault(dirname(name), []).append(self._config(name))
        return found

    @cached_property
    def manifests(self):
        return [(dirname(name), self._said(name)) for name in self.declaring.get("package.json", ())]

    @cached_property
    def mains(self):
        return dict(self.manifests)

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
            return {} if base.startswith("..") else self._file(base, spec.rpartition("/")[2] in ("", ".", "..")), {}, stem(base)
        near, found, place, aliased, tried = folder, {}, spec, False, []
        while near and near not in self.configs:
            near = dirname(near)
        for config in self.configs.get(near, ()):
            fits = [(alias == spec, len(before), alias) for alias in config.get("paths", ()) for before, star, after in [alias.partition("*")]
                    if alias == spec or star and spec.startswith(before) and spec.endswith(after)]
            if fits:
                before, star, after = (alias := max(fits)[2]).partition("*")
                rest = spec[len(before): len(spec) - len(after)]
                ways, ends = [_at(config.get("baseUrl", config["from"]), to.replace("*", rest)) for to in config["paths"][alias]], NAMED
                if before and not aliased:
                    aliased, place = True, next(iter(ways), spec)
            else:
                ways, ends = [_at(config["baseUrl"], spec)] if "baseUrl" in config else [], BASED
            found.update(next(filter(None, (self._file(way, ends=ends) for way in ways)), {}))
            tried += ways
        if found:
            return found, {}, stem(place)
        found, where = self.package(spec)
        if where:  # one that does not say where its source is most times has it in src/
            could = {} if found else {file: "" for home, said in self.packages.get(spec, ()) for file in self._file(join(home, "src"), True, main=False)}
            return found, could, stem(where)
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
        could = {file: "" for way in tried for file in self._file(way)} if rest or aliased else {}
        could = could or (self._ending(stem(rest if first[:1] in ("", *"@~#$") else spec), False) if rest else {})
        return {}, could, library if library and not aliased and not could else stem(place)

    def _entry(self, folder, said, inner):
        """The source of what a package exports, and where it would be. What it names is often compiled, and not in the repository: then
        it is the file that its tsconfig.json compiles there, or the one in src/, whatever its extension is and if it is for one kind of
        import (dist/esm/)."""
        exports, wanted = said.get("exports"), "./" + inner if inner else "."
        if exports is None:
            named = [wanted] if inner else [one for one in _strings([said.get(key) for key in ENTRIES]) if _at(folder, one) != folder] or ["./index"]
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
            first, _, inside = name.removeprefix(folder).strip("/").partition("/")
            outs = [join(folder, first), *(join(folder, first, kind) for kind in [inside.partition("/")[0]] if kind in KINDS)]
            sources = [EXTENSION.sub("", _at(source, name.removeprefix(out + "/"))) for out, source in (*compiled, *((out, join(folder, "src")) for out in outs)) if name.startswith(out + "/")]
            found.update(next(filter(None, (self._file(one, main=False) for one in (name, *sources))), {}))
            place = place or (*sources, name)[0]
        return found, place
