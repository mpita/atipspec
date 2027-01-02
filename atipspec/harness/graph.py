"""Graph writes belong to a source file. Traversals use indexed adjacency queries."""

from __future__ import annotations

import json
import os
import re
import shlex
import tomllib
from collections import Counter, defaultdict, deque
from contextlib import contextmanager, suppress
from functools import cache
from pathlib import Path, PurePosixPath

from ..errors import AtipSpecError
from ..trust import read_regular
from .given import BINDS, accepted, telling, waiting
from .modules import DEPENDENCIES, OUTSIDE, UNRESOLVED, Modules, gone, stem, told, unsure
from .reader import SCRIPT
from .store import clean_text, get
from .workspace import local, require


# The relation vocabulary of the knowledge and code graph. Stored edge types keep the name their
# source uses; every view also states the equivalent vocabulary term. `inverse` marks a stored
# type that reads the other way (a contract "provided-by" a repository: the repository provides it).
VOCABULARY = ("implements", "depends_on", "requires", "affects", "consumes", "provides", "validates",
              "constrained_by", "supersedes", "owned_by", "related_to")
EQUIVALENT = {
    "depends": ("depends_on", False), "imports": ("depends_on", False), "could-import": ("depends_on", False), "calls": ("depends_on", False),
    "uses": ("consumes", False), "provided-by": ("provides", True), "implementation": ("implements", True),
    "implemented-by": ("implements", True),
    "tested-by": ("validates", True), "tests": ("validates", False), "decided-by": ("constrained_by", False),
    "constrained-by": ("constrained_by", False), "depends-on": ("depends_on", False),
    "owned-by": ("owned_by", False), "related-to": ("related_to", False),
    **{term: (term, False) for term in VOCABULARY},
}
# Structure of files, folders and symbols: shown as such, not as a dependency.
STRUCTURAL = {"contains", "defines"}
# A relation is confirmed when it comes from a declaration, the manifest, the file system or a
# resolved static import (confidence 0.8 or more); inferred when it comes from a pattern or a call
# resolved by name; external when it is a library; unknown when one end does not exist in the index, or when it is one of
# the files that an import could name.
CONFIRMED_AT = 0.8
# What is read from the file system and from code, by the thousand: the first that is left out of a drawing.
CODE_KINDS = {"file", "test-file", "directory", "contract-document", "function", "class", "test", "const", "interface", "operation"}
LINKS = 50_000  # links that are read for a drawing, at most: with more, it says that there can be others
# Exclude retired nodes before expanding either direction. A historical decision
# must not silently connect two current requirements in an impact calculation.
CURRENT_ENDS = """ AND NOT EXISTS (
            SELECT 1 FROM nodes n WHERE n.id IN (edges.source,edges.target)
            AND n.state NOT IN ('current','observed'))"""


def vocabulary(kind: str) -> tuple[str, bool]:
    """(vocabulary term, read inversely) for a stored edge type; unknown types are related_to."""
    if kind in STRUCTURAL:
        return kind, False
    return EQUIVALENT.get(kind, ("related_to", False))


def stored_types(term: str) -> list[str]:
    """Stored edge types that a vocabulary term (or a stored type) selects."""
    if term in VOCABULARY:
        return sorted({k for k, (v, _) in EQUIVALENT.items() if v == term} | {term})
    return [term]


EDGE = "INSERT OR IGNORE INTO edges VALUES(?,?,?,?,?,?,?,?)"


class Graph:
    def __init__(self, db):
        self.db = db
        self.fts = get(db, "fts")
        self.repeated = []  # what a file defines more than once: the first one stays
        self.modules = Modules()  # which file an import names
        self.held, self.said, self.taken = None, {}, {}  # the links of the file that is being read, what it imports and what it takes of it: they are put in together

    def remove(self, owner):
        if self.fts:
            self.db.execute("DELETE FROM search WHERE rowid IN (SELECT rowid FROM nodes WHERE owner=?)", (owner,))
        self.db.execute("DELETE FROM nodes WHERE owner=?", (owner,))
        self.db.execute("DELETE FROM edges WHERE owner=?", (owner,))
        for table in ("imports", "names", "words"):
            self.db.execute(f"DELETE FROM {table} WHERE owner=?", (owner,))

    def names(self, owner, taken, given):
        """What a file takes by its name from each of those that it imports, and what it hands on to who imports it: see extract.py."""
        self.db.execute("INSERT OR REPLACE INTO names VALUES(?,?,?)", (owner, json.dumps(taken), json.dumps(given)))

    def words(self, owner, name, raw):
        """Each word that a file writes, once: `run`, and `.run` when it is of something, or `"run` when a text is that name or starts with it
        (`"run.fast"`). So who looks for a name opens only who writes it."""
        with suppress(UnicodeDecodeError):
            if raw is not None and not name.startswith(".atipspec/") and not name.lower().endswith(PROSE):
                said = {re.sub("['`]", '"', word) for word in set(WORD.findall(bare(name, raw.decode("utf-8")))) if not word.strip("\"'`.")[0].isdigit()}
                said = " ".join(sorted(said.union(word.lstrip('"') for word in said)))
                self.db.execute("INSERT OR REPLACE INTO words VALUES(?,?)", (owner, f" {said} "))

    @contextmanager
    def reading(self, owner):
        self.held, self.said, self.taken = [], {}, {}
        try:
            yield
        finally:
            held, self.held = self.held, None
            self.db.executemany(EDGE, held)
            if self.said:
                takes = (" ".join(sorted(self.taken.get(spec, ()))) for spec in self.said)
                self.db.execute("INSERT INTO imports VALUES(?,?,?,?)", (owner, *("".join(f"{one}\n" for one in its) for its in (self.said, self.said.values(), takes))))

    def imports(self, owner, spec, origin, revision, confidence):
        """Link a file to what it imports. What it says is stored too: a file that comes or goes can change what it means."""
        target, could, self.said[spec] = self.modules.meant(owner, spec)
        for file, relation, sure in ((target.partition("#")[0], "imports", confidence), *((file, "could-import", 0) for file in could)):
            if file != owner:
                self.edge(owner, owner, file, relation, origin, revision, sure)

    def takes(self, spec, marks):
        """What the file that is being read takes of what it imports: see takes.py."""
        self.taken.setdefault(spec, set()).update(marks)

    def node(self, owner, key, kind, title, *, body="", state="observed", scope="", payload=None):
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO nodes VALUES(?,?,?,?,?,?,?,?)",
            (key, owner, kind, state, scope, title, body, json.dumps(payload)),
        )
        if not cursor.rowcount:
            self.repeated.append(key.rpartition("#")[2])
        elif self.fts:
            self.db.execute(
                "INSERT INTO search(rowid,id,title,body) VALUES(?,?,?,?)", (cursor.lastrowid, key, title, body)
            )

    def edge(self, owner, source, target, relation, origin, revision, confidence=1.0):
        row = owner, source, target, relation, origin, revision, confidence, confidence == 1
        if self.held is None:
            self.db.execute(EDGE, row)
        else:
            self.held.append(row)


def search(db, query, *, limit=15, history=False, request=False, kind="", scope="", among=None):
    """What matches these words, the best first. ``kind``, ``scope`` and ``among`` (IDs) choose before the limit cuts, not after.
    ``request``: it is what a person asked for, whole, and not a name: only its words that say what it is about count."""
    require(type(limit) is int and 1 <= limit <= 100, "Search limit must be 1..100")
    terms = telling(query) if request else list(dict.fromkeys(re.findall(r"[^\W_]+", query.lower())))[:16]
    if not terms:
        return []
    select = "SELECT n.id,n.kind,n.title,n.state,n.scope,n.owner,substr(n.body,1,400) AS excerpt "
    # A proposal's backing file must not reappear as an observed second match.
    state = " AND NOT (n.kind='file' AND n.title LIKE '.atipspec/%')"
    if not history:
        state += " AND n.state IN ('current','observed')"
    state += " AND n.kind=?" * bool(kind) + " AND n.scope=?" * bool(scope)
    state += " AND n.id IN (SELECT value FROM json_each(?))" * (among is not None)
    chosen = [*filter(None, (kind, scope)), *([json.dumps(sorted(among))] if among is not None else [])]
    if get(db, "fts"):
        sql = select + (
            "FROM search JOIN nodes n ON n.rowid=search.rowid WHERE search MATCH ?"
            + state
            + " ORDER BY n.state='current' DESC,bm25(search,6,4,1),n.id LIMIT ?"
        )
        params = [" OR ".join(f'"{term}"' + "*" * (request and len(term) > 3) for term in terms), *chosen]
    else:
        rank = " + ".join(["(instr(lower(n.id || ' ' || n.title || ' ' || n.body), ?) > 0)"] * len(terms))
        sql = (
            select
            + f"FROM nodes n WHERE ({rank}) > 0"
            + state
            + f" ORDER BY n.state='current' DESC,({rank}) DESC,n.id LIMIT ?"
        )
        params = [*terms, *chosen, *terms]
    return [dict(row) for row in db.execute(sql, (*params, limit))]


# The code map: where something is, who uses it and how the project is run. Uses come from the graph's
# resolved links; what only coincides by name says so.
SYMBOL = "kind IN ('function','class','test','const','interface','operation')"  # nodes that define a name
CODE = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")
PROSE = (".md", ".mdx", ".rst", ".txt", ".adoc")  # text that a rename does not break
TEXT = r"""(?:"(?:[^"\\\n]++|\\.)*+"|'(?:[^'\\\n]++|\\.)*+'|`(?:[^`\\]++|\\.)*+`)"""  # one of a script, between quotes
BLOCK = r"/\*(?:[^*]++|\*(?!/))*+"
# The comments of a file. In doubt it is none, and that is the group: `# {name}` in a template, a `/*` inside a line that nothing closes.
COMMENTS = {".py": re.compile(r"(?m)^[^\S\n]*+#[^{\n]*+$()"),
            **dict.fromkeys(CODE[1:], re.compile(rf"(?ms)^[^\S\n]*+(?://[^\n]*+|{BLOCK}(?:\*/|\Z))|({TEXT}|{BLOCK}\Z)|{BLOCK}\*/"))}
WORD = re.compile(r"""["'`][\w$]++(?=["'`:.])|\.?+[\w$]++""")  # `.run` is the one of something, and `"run` a text that is a name, or starts with one
# Tools that import by themselves what a script only names: then nothing says where it is from.
BY_ITSELF = {"nuxt", "nuxt3", "@nuxt/kit", "unplugin-auto-import", "unplugin-vue-components"}
OF_THE_PAGE = re.compile(r"\b(?:window|globalThis|self|global)\.([\w$]++)\s*+=(?!=)|\bObject\.assign\(\s*+(?:window|globalThis|self|global)\s*+,\s*+\{([^{}]*+)\}|\bdeclare\s++(global)\b")
IMPORTING = re.compile(r"^\s*(?:from\s|import\b|export\s*[{*])|\brequire\(")
NOT_A_USE = ("contains", "defines", "tested-by", "could-import")
MAP = 1500  # characters of the map a session starts with


def _file(key):
    """(repository, path) of a node in a file, else None."""
    kind, _, rest = key.partition(":")
    if kind != "file":
        return None
    repo, _, name = rest.partition(":")
    return repo, name.split("#")[0]


def _shown(ws, repo, name):
    """A file as the workspace names it: the path one can open, and give back to impact."""
    folder = ws.repos.get(repo, {}).get("path", ".")
    return name if folder == "." else f"{folder}/{name}"


def holds(key):
    """(repository, how what is inside of it starts) of a folder, or of a whole repository, else None."""
    kind, _, rest = key.partition(":")
    repo, _, name = rest.partition(":")
    return (repo, name + "/" if name else "") if kind in ("dir", "repo") else None


def after(start):
    """Where what starts like this ends, in the order of its text."""
    return start[:-1] + chr(ord(start[-1]) + 1)


def inside(db, key):
    """The files that a folder has, with those of the folders in it. None when it is no folder."""
    if not (folder := holds(key)):
        return None
    return [row[0] for row in db.execute("SELECT id FROM files WHERE repo=? AND substr(path,1,?)=? ORDER BY path", (folder[0], len(folder[1]), folder[1]))]


def _place(db, ws, key):
    if folder := holds(key):
        return {"path": _shown(ws, *folder) or "./", "line": None, "end": None}
    row = db.execute("SELECT owner,payload FROM nodes WHERE id=?", (key,)).fetchone()
    where = _file(row["owner"] if row else key)
    span = (json.loads(row["payload"]) or {}) if row and "#" in key else {}
    return {"path": _shown(ws, *where) if where else None, "line": span.get("line"), "end": span.get("end"),
            **({"also": span["also"]} if "also" in span else {})}


def _named(db, name, history, limit):
    """The definitions of exactly this name, alone or as the member of something."""
    state = "" if history else " AND state IN ('current','observed')"
    return [dict(row) for row in db.execute(
        f"SELECT id,kind,title,state,scope,owner,substr(body,1,400) AS excerpt FROM nodes WHERE {SYMBOL} "
        f"AND (title=? OR substr(title,?)=?){state} ORDER BY kind='test',id LIMIT ?", (name, -len(name) - 1, "." + name, limit))]


def bare(name, text):
    """A text without its comments, each line where it was."""
    comments = COMMENTS.get(PurePosixPath(name).suffix)
    return comments.sub(lambda found: found[1] or "\n" * found[0].count("\n"), text) if comments else text


class _Map:
    """What one answer looks up once, however many definitions it is about. It opens only the files that write what is looked for."""

    def __init__(self, db, ws, history):
        self.db, self.ws = db, ws
        self.files = {row["id"]: _shown(ws, row["repo"], row["path"])
                      for row in db.execute("SELECT id,repo,path FROM files ORDER BY repo,path")}
        self.refs = {path: ref for ref, path in self.files.items()}
        self.state = "" if history else " AND state IN ('current','observed')"
        self.live = "" if history else (" AND NOT EXISTS (SELECT 1 FROM nodes n WHERE n.id=edges.source "
                                        "AND n.state NOT IN ('current','observed'))")
        self.near = {}  # files a link or an import ties to what was asked: a walk goes on from them
        self.said, self.rows, self.walked = {}, {}, {}
        self.whole = {}  # {what was asked: [(who takes all of a file that has it, and does not write its name, that file)]}
        # Worked out once per file or name: an answer about many definitions asks thousands of times.
        self.root = cache(ws.repository)
        for name in ("folder", "text", "lines", "importers", "handing", "names", "defines", "elsewhere", "by_itself", "lost"):
            setattr(self, name, cache(getattr(self, name)))

    def folder(self, repo, name):
        """A folder of the project that no link leads to: it is looked at once, and not for each of its files."""
        path = local(self.root(repo), name) if name else self.root(repo)
        require(not any(part.is_symlink() for part in (path, *path.parents)), f"Symlink refused: {path}")
        return path

    def text(self, ref):
        """The text of an indexed file, or nothing when it cannot be read now."""
        repo, name = _file(ref)
        folder, _, name = name.rpartition("/")
        with suppress(AtipSpecError, OSError, ValueError):
            source = self.folder(repo, folder) / name
            return source.read_bytes().decode("utf-8") if not source.is_symlink() and source.stat().st_size <= 1_000_000 else ""
        return ""

    def lines(self, ref):
        """(the lines of a file, the same without comments, the numbers of those that are of an import, that can take several)"""
        from .extract import GIVES, TAKES

        text, importing = self.text(ref), set()
        code = bare(ref, text)
        for clause in (one for way in (TAKES, GIVES) for one in way.finditer(code)) if ref.endswith(SCRIPT) else ():
            if clause.re is GIVES or clause[2]:
                first = code.count("\n", 0, clause.start()) + 1
                importing.update(range(first, first + clause[0].count("\n") + 1))
        return text.split("\n"), code.split("\n"), importing

    def importers(self, ref):
        return {row[0] for row in self.db.execute(f"SELECT owner FROM edges WHERE target=? AND type='imports'{self.live}", (ref,))}

    def names(self, ref):
        """([(file, its name there, its name here)] that a file takes, [(its name for others, file, its name there)] that it hands on), as
        extract.py wrote them, or None when it neither imports nor exports: what such a script defines is of the whole page."""
        row = self.db.execute("SELECT taken,given FROM names WHERE owner=?", (ref,)).fetchone()
        if not row:
            return None
        said = self.db.execute("SELECT specs,means FROM imports WHERE owner=?", (ref,)).fetchone() or ("", "")
        means = {spec: target.partition("\t")[0].partition("#") for spec, target in zip(*(text.split("\n") for text in said))}

        def there(spec, name):
            file, _, inner = means.get(spec, ("", "", ""))
            return file, inner or "*" if ref.endswith(".py") else name  # in Python what it names can be the module itself: then it is all of it

        taken, given = map(json.loads, row)
        return [(*there(spec, its), name) for spec, its, name in taken], [(name, *there(spec, its)) for name, spec, its in given]

    def hands(self, ref):
        return (self.names(ref) or ((), ()))[1]

    def defines(self, ref, name):
        return bool(self.db.execute("SELECT 1 FROM nodes WHERE id=?", (f"{ref}#{name}",)).fetchone())

    def top(self, ref, name):
        """Whether what a file defines with this name is not inside of a function, or of anything else."""
        row = self.db.execute("SELECT payload FROM nodes WHERE id=?", (f"{ref}#{name}",)).fetchone()
        return bool(row) and not (json.loads(row[0]) or {}).get("inside")

    def writing(self, names):
        """{name: {file: (whether it writes it on its own, whether it does as `.name`)}}"""
        if wanted := names - self.said.keys():
            self.said.update((name, {}) for name in wanted)
            few = sorted(wanted) if len(wanted) < 20 else []
            where = f" WHERE {' OR '.join(['instr(said,?)'] * len(few))}" if few else ""
            for ref, said in self.db.execute(f"SELECT owner,said FROM words{where} ORDER BY owner", [f"{name} " for name in few]):
                words = said if few else set(said.split())
                for name in few or wanted.intersection(word.removeprefix(".") for word in words):
                    written = (f" {name} " in words, f" .{name} " in words) if few else (name in words, "." + name in words)
                    if any(written):
                        self.said[name][ref] = written
        return {name: self.said[name] for name in names}

    def elsewhere(self, name):
        """Lines that define a top-level ``name``, and the files where the name means one of those definitions."""
        places = json.dumps([f"{ref}#{name}" for ref in self.writing({name})[name]])
        # CROSS JOIN: each one is looked up by its ID, and SQLite does not begin by all the symbols of the project.
        rows = self.db.execute(f"SELECT nodes.id,owner,payload FROM json_each(?) CROSS JOIN nodes ON nodes.id=value WHERE {SYMBOL}{self.state}", (places,)).fetchall()
        spans = {row["owner"]: json.loads(row["payload"]) or {} for row in rows}
        users = self.db.execute(f"SELECT owner FROM json_each(?) CROSS JOIN edges ON target=value WHERE edges.type='calls'{self.live}", (json.dumps([row["id"] for row in rows]),))
        # A definition inside of something (a local, an `except` fallback) does not say what the rest of its file means.
        return {(owner, span.get("line") or 1) for owner, span in spans.items()}, {owner for owner, span in spans.items() if not span.get("inside")} | {row[0] for row in users}

    def naming(self, ref, but, whole):
        """The lines that write the name of a file: with its extension, as a page that loads it, or as a module of Python with its folders,
        as the settings of a program. One that is in no package is also a word alone between quotes, or before what is taken from it. In code,
        only at the start of a text: an import has its link, and `app.config` can be what an object has. ``whole``: a name that other files
        have too (apps.py) has to come with its folder."""
        repo, path = _file(ref)
        name = PurePosixPath(path).name
        if name.lower().endswith(PROSE):
            return
        shown = PurePosixPath(path).parent.name
        shown = f"{shown}/{name}" if whole and shown and sum(other.endswith(f"/{name}") for other in self.files) > 1 else name
        said = rf"(?<![\w$.-]){re.escape(shown)}(?![\w$-]|\.\w)"
        if path.endswith(".py"):
            *folders, last = stem(path).split("/")
            if folders:
                before = ""
                for folder in folders[:-1]:
                    before = rf"(?:{before}{re.escape(folder)}\.)?"
                said += rf"|(?<![\w$./-]){before}{re.escape(folders[-1])}\.{re.escape(last)}(?![\w$-])"
            if f"file:{repo}:{'/'.join([*folders, '__init__.py'])}" not in self.files:
                said += rf"""|(?<=["']){re.escape(last)}(?=["':.])|(?<![\w$./-]){re.escape(last)}(?=:\w)"""
        said = re.compile(said)
        words = {word for word in re.findall(r"[\w$]+", last if path.endswith(".py") else name) if not word[0].isdigit()}
        others = set.intersection(*map(set, self.writing(words).values())) if words else self.files.keys()
        if path.endswith(".py") and words:  # thousands of programs can write that word: it has to start a text there, or have its extension
            starting = {f' "{word} ' for word in re.findall(r"[\w$]+", stem(path))} | {" .py "}
            starting = {row[0] for row in self.db.execute(f"SELECT owner FROM words WHERE {' OR '.join(['instr(said,?)'] * len(starting))}", [*starting])}
            others = {other for other in others if other in starting or not other.endswith((".py", *SCRIPT))}
        for other in sorted(others - {ref} - but):
            code = other.endswith((".py", *SCRIPT))
            for number, line in enumerate(bare(other, self.text(other)).split("\n"), 1):
                if found := next((f[0] for f in said.finditer(line) if f[0] == shown or not code or line[:f.start()][-1:] in ("'", '"', "`")), None):
                    yield {"path": self.files[other], "line": number, "symbol": "", "uses": found, "how": "mentions", "by": "name"}
                    break

    def by_itself(self, repo):
        """Whether a tool of this repository imports by itself what its scripts only name."""
        for (name,) in self.db.execute("SELECT path FROM files WHERE repo=? AND (path='package.json' OR path GLOB '*/package.json')", (repo,)):
            with suppress(ValueError, AttributeError, TypeError):
                said = json.loads(_read(self.root(repo), name) or "{}")
                if any(BY_ITSELF.intersection(said.get(key, ())) for key in DEPENDENCIES):
                    return True
        return False

    def ways(self, ref):
        """[(file, its name there, its name here)] of all that a file takes from others, also to hand it on. * is all of the file, and its name
        here is empty when it is not said: `import("./a")`."""
        taken, given = self.names(ref) or ((), ())
        return [*taken, *((file, its, other) for other, file, its in given if file and (its == "*" or its[:1] != "*"))]

    def takes(self, owner, file, names):
        """Whether a file takes one of these names from another one that it imports, or all of it."""
        said = {its for source, its, _ in self.ways(owner) if source == file}
        return "*" in said or not names.isdisjoint({*said, *("*" + its for its in said)}) or not said and owner.endswith(".py")

    def passes(self, owner, file, names):
        """By which names others can take from ``owner`` what has these ``names`` in a file that it imports. `*ui` is something with it inside,
        as `ui`: all of that file, or what is made of it."""
        found = set()
        for other, source, name in self.hands(owner):
            if source != file:
                continue
            inner = name.lstrip("*")
            if other == "*":
                found |= names - {"default", "*default"}
            elif other:
                found |= {other} if name == inner and name in names else {"*" + other} if not inner or not names.isdisjoint({inner, "*" + inner}) else set()
            else:  # it takes all of it, and hands on what it writes and is not its own
                found |= {name for name, written in self.writing(_words(names)).items() if written.get(owner, (False,))[0] and not self.defines(owner, name)}
        return found

    def line(self, ref, target):
        """Where a file imports another one."""
        # +target: of the few links of this file, and not of the thousands that can go to that one.
        row = self.db.execute("SELECT provenance FROM edges WHERE source=? AND +target=? AND type='imports' ORDER BY length(provenance),provenance", (ref, target)).fetchone()
        return int(row[0].rpartition(":")[2]) if row else None

    def handing(self, ref):
        """Who hands on all of a file that it imports, and has to write no name for that."""
        return {row[0] for row in self.db.execute("""SELECT DISTINCT n.owner FROM edges CROSS JOIN names n ON n.owner=edges.owner
            WHERE target=? AND type='imports' AND instr(n.given,'"*"]')""", (ref,))}

    def reach(self, home, names):
        """The names a definition goes by, following the re-exports of its file; the files that import it, or take it from one of those; and
        {file: the names by which it can be taken from there}."""
        known, every, reach, queue = {home: set(names)}, set(names), set(), [home]
        walked = self.walked.setdefault(frozenset(names), {})  # from the other definitions of these names
        circle = False  # of imports: what is walked from a file in one depends on where it starts
        while queue:
            module = queue.pop()
            circle = circle or home in self.importers(module)
            # Of a file that hands it on, only who takes it: to do so it has to write its name, when it has one, or to take all of it.
            others = self.importers(module) - {home}
            if module != home:
                words = {name.lstrip("*") for name in known[module]}
                if "default" not in words:
                    others &= self.handing(module).union(*self.writing(words).values())
                others = {owner for owner in others if self.takes(owner, module, known[module])}
            for owner in others:
                reach.add(owner)
                passed = self.passes(owner, module, known[module])
                theirs, said, users = walked.get(owner, ({}, set(), {home}))
                if owner not in known and home not in users and names <= passed:  # what was walked from there stands
                    known, every, reach = {**theirs, **known}, every | said, reach | users
                if passed - known.get(owner, set()):
                    known[owner] = passed | known.get(owner, set())
                    every |= passed
                    queue.append(owner)
        if not circle:
            walked[home] = known, every, reach
        return every, reach, known

    def lost(self):
        """The files with an import that names nothing that is here, nor a library: nobody knows what it is."""
        return {row[0] for row in self.db.execute("SELECT owner FROM edges WHERE type='imports' AND target>=? AND target<? AND instr(target,'*')=0", (UNRESOLVED, after(UNRESOLVED)))}


def _words(names):
    """Those of the names by which something can be taken that are written where it is used."""
    return {name for name in names if name != "default" and name[:1] != "*"}


def _row(m, ref, name, *, but=(), member=False, by="name", straight=True):
    """Where a file uses a name: the first line that writes it outside of an import, or None. ``member``: only as `.name`."""
    lines, code, importing = m.lines(ref)
    alone, first = re.compile(rf"(?<![\w$]){re.escape(name)}(?![\w$])"), None
    for number, said in enumerate(code, 1):
        if name in said and number not in but and (not member or "." + name in said) and alone.search(said):
            imports = number in importing or IMPORTING.search(lines[number - 1])
            first = first or (number, said, imports)
            if not imports:
                first = number, said, imports
                break
    if not first:
        return None
    number, said, imports = first
    return {"path": m.files[ref], "line": number, "symbol": "", "uses": name, "by": by,
            "how": "imports" if imports and straight else "calls" if re.search(rf"(?<![\w$]){re.escape(name)}\s*+\(", said) else "mentions"}


def _is_module(m, home):
    """Whether only who imports a script can use what it defines. Without imports nor exports, it is of the whole page that loads it; and a
    `.d.ts` says what there is everywhere."""
    return home in m.files and home.endswith(SCRIPT) and not re.search(r"\.d\.[cm]?ts$", home) and bool(m.names(home) or not home.endswith(CODE))


def _handed(m, home, names, symbol=""):
    """By which names others can take from a file what is of its own, or only this ``symbol``. With a * before, what can have it inside."""
    if home.endswith(".py"):
        return {*names}
    own = [(other, its) for other, file, its in m.hands(home) if not file]
    asked = {other for other, its in own if other and (not symbol or its == symbol)}
    if not m.hands(home) or ("", "") in own:  # CommonJS, or a page: it does not say by what name others take it
        asked |= {*names, "default"}
    # `export const api = { load }` has it inside, and a default can be made of it in any way.
    word = re.escape(symbol)
    inside = word and re.search(rf"[{{,]\s*(?:[\w$'\"]+\s*:\s*)?{word}\s*[,}}]|\.[\w$]+\s*=\s*{word}(?![\w$(.])", bare(home, m.text(home)))
    return asked | {"*" + other for other, _ in own if other and other not in asked and (inside or other == "default")}


def _taken(m, home, symbol, names, linked):
    """([who uses what a module hands on, besides ``linked``], the files that take it or import it). Only an import can take it: who
    writes its name and has that from elsewhere, or from nowhere, is about another thing."""
    asked = _handed(m, home, names, symbol)
    every, reach, known = m.reach(home, asked) if asked else ((), set(), {})
    said = names if symbol else {its for _, file, its in m.hands(home) if its and not file} or {PurePosixPath(_file(home)[1]).stem}
    found, writing = [], m.writing(_words(every) | said)
    for ref in sorted(reach - linked):
        taken, handed = m.names(ref) or ((), ())
        mine = {name: file for file, its, name in taken if name and its in known.get(file, ())}
        mine.update((name, file) for other, file, its in handed if its[:1] != "*" and its in known.get(file, ()) for name in _words({its, other}))
        rows = [_row(m, ref, name, by="name" if m.defines(ref, name) else "link", straight=file == home) for name, file in sorted(mine.items())]
        rows = rows or _held(m, ref, known, {name: written[ref] for name, written in sorted(writing.items()) if ref in written}, home + f"#{symbol}" * bool(symbol))
        found += [row for row in rows if row][: 1 if symbol else None]  # of a symbol, one row for a file, whatever names it writes
    perhaps = _perhaps(m, home, writing, known.keys() | {home}, reach | linked)
    return found + ([*{row["path"]: row for row in perhaps}.values()] if symbol else perhaps), reach


def _held(m, ref, known, written, asked):
    """Where a file uses what it takes with a whole file, or inside of something else: then it is known only by its name. ``written``: {each
    name that it writes: how}, as in writing()."""
    ways = [(file, its, name) for file, its, name in m.ways(ref) if file in known and (its == "*" or "*" + its in known[file])]
    if not ways:
        return []
    whole, rows = any(its == "*" for _, its, _ in ways), []
    here = {name for *_, name in ways}
    others = {name for file, its, name in m.ways(ref) if its != "*"} - here  # by that name it has another thing
    for name, (_, member) in written.items():
        if name not in others if whole else name in here:
            rows.append(_row(m, ref, name))
        elif member or re.search(rf"\{{[^{{}};]*(?<![\w$.]){re.escape(name)}(?![\w$])[^{{}};]*\}}\s*(?:=(?![=>])|\)\s*=>)", bare(ref, m.text(ref))):  # `const { name } = api`
            rows.append(_row(m, ref, name, member=member))
    if "" in here and not any(rows):  # `lazy(() => import("./page"))`
        m.whole.setdefault(asked, []).append((ref, next(file for file, _, name in ways if not name)))
    return rows


def _perhaps(m, home, writing, files, but):
    """Where one of these names is written by who can take it from one of these ``files`` with nothing that says so: by an import that nobody
    knows what it names, where a tool imports by itself, or in the settings of what runs it, as `handler: src/user.load`."""
    libraries = {library for file in files for library in unsure(m.db, file, there=True)}  # as a tool can be told to look in any folder
    doubt = m.lost().union(*map(m.importers, libraries))
    found, itself, module = [], m.by_itself(_file(home)[0]), re.escape(PurePosixPath(_file(home)[1]).stem)
    for name, written in sorted(writing.items()):
        for ref in sorted(written.keys() - but - {home}):
            member, word = written[ref][1], re.escape(name)
            if not ref.endswith(SCRIPT):
                if member and not ref.endswith(".py") and re.search(rf"(?<![\w$-]){module}\.{word}(?![\w$])", m.text(ref)):
                    found.append(_row(m, ref, name, member=True))
            elif ref in doubt and any((name in (its, here) or member and its in ("*", "default")) and (file in libraries or file.startswith(UNRESOLVED) and "*" not in file)
                                      for file, its, here in m.ways(ref)):
                found.append(_row(m, ref, name))
            elif itself and not m.defines(ref, name) and all(name != here for *_, here in m.ways(ref)):
                row = _row(m, ref, name)
                found += [row] if row and (row["how"] == "calls" or re.search(rf"<{word}(?![\w$-])", m.text(ref))) else []
    return [row for row in found if row]


def _left(m, home, names):
    """Those of these names that a module leaves in the page, or in what runs it, for who does not import it."""
    found = OF_THE_PAGE.findall(m.text(home))
    if any(every for *_, every in found):
        return names
    said = re.findall(r"[\w$]+", " ".join(f"{one} {several}" for one, several, _ in found))
    return {name for name in names.intersection(said) if m.top(home, name)}


def _uses(m, key, *, types=(), by_name=True):
    """Who refers to a file, a symbol or an entity: what the graph links; then who takes it by an import, or, of what can be used without one,
    every other indexed file that writes the name. What is tied to it by a link or an import comes first."""
    db = m.db
    where = _file(key)
    symbol = key.partition("#")[2] if where else ""
    home = key.partition("#")[0]
    wanted = f"type NOT IN ({','.join('?' for _ in NOT_A_USE)}){m.live}"
    args = list(NOT_A_USE)
    if types:
        wanted += f" AND type IN ({','.join('?' for _ in types)})"
        args += types
    select = f"SELECT source,target,type,provenance,owner FROM edges WHERE {wanted} AND "
    links = []
    for target in [key, gone(home) + key[len(home):]] if where and home not in m.files else [key]:  # others can import what is gone
        if where and not symbol:
            # The file itself and everything in it, used from somewhere else.
            links += db.execute(select + "(target=? OR (target>=? AND target<?)) AND owner!=?", (*args, target, target + "#", target + "$", key))
        else:
            links += db.execute(select + "target=? AND source!=?", (*args, target, key))
    found = [_link(m, row) for row in links]
    reach = set()
    if where and by_name:  # the search of the text: for what was asked, not for every file a walk reaches
        linked = {m.refs.get(user["path"]) for user in found}
        if symbol:
            names = {symbol.rpartition(".")[2]}
        else:
            names = {row[0] for row in db.execute(
                f"SELECT title FROM nodes WHERE owner=? AND {SYMBOL} AND kind!='test'", (key,))}
        names = {name for name in names if re.fullmatch(r"[\w$]+", name)}
        node = db.execute("SELECT payload FROM nodes WHERE id=?", (key,)).fetchone() if symbol else None
        span = (json.loads(node[0]) or {}) if node else {}
        own = {*range(span.get("line", 1), span.get("end", 0) + 1), *span.get("also", ())}  # this definition
        module, named = _is_module(m, home), bool(names)
        if module:
            taken, reach = _taken(m, home, symbol, names, linked)
            here = _row(m, home, symbol, but=own) if symbol and home not in linked else None
            taken += [here] if here and here["how"] != "imports" else []
            found += [row for row in taken if row and (not types or row["how"] in types)]
            linked.update(m.refs[row["path"]] for row in taken if row)
            names = _left(m, home, names)
        if names or not module:
            written, near = _written(m, home, symbol, names, own, linked, types)
            found, reach = found + [row for row in written if not module or not row["path"].endswith(".py")], reach | near
        if not (symbol or types or found and (module or named)):  # nothing in it has a name that others write: who writes that of the file
            found += m.naming(home, linked, named)
    for user in found:
        ref = m.refs.get(user["path"])
        if ref and (user["by"] == "link" or ref in reach):
            m.near[ref] = None
    return sorted(found, key=lambda u: (u["by"] != "link", m.refs.get(u["path"]) not in reach, u["path"] or "",
                                        u["line"] or 0, u["symbol"], u["how"], u["uses"]))


def _link(m, row):
    """A link of the graph, as who uses something."""
    source = m.db.execute("SELECT title FROM nodes WHERE id=?", (row["source"],)).fetchone()
    line = row["provenance"].rpartition(":")[2]
    return {
        "path": m.files.get(row["owner"]),
        "line": int(line) if line.isdigit() else None,
        "symbol": "" if row["source"] == row["owner"] else source[0] if source and _file(row["owner"]) else row["source"],
        "uses": row["target"].partition("#")[2],
        "how": row["type"],
        "by": "link",
    }


def _written(m, home, symbol, names, own, linked, types):
    """(every other indexed file that writes one of these names, the files that take them or import it), where no import has to say it."""
    found, (every, reach, _) = [], m.reach(home, names)
    # Asked once, as there can be thousands of names; its own go first, as a file is listed by the first that it writes.
    for name, written in sorted(m.writing(_words(every)).items(), key=lambda item: (item[0] not in names, item[0])):
        # A method is called on an object; a function or class of the same name elsewhere is another one.
        defined, others = m.elsewhere(name) if "." not in symbol else ((), ())
        todo = written.keys() - linked - (set() if symbol else {home})
        for ref in todo if name in names else todo & reach:
            # One row for every definition, but the one whose own lines are left out.
            key = ref != home and (name, ref, "." in symbol, ref in reach or ref not in others)
            if key and not key[3] and not written[ref][1]:
                continue  # it is its own
            if not key or key not in m.rows:
                m.rows[key] = _row(m, ref, name, but=own if not key else {line for owner, line in defined if owner == ref}, member=key and not key[3])
            if (row := m.rows[key]) and (not types or row["how"] in types):
                found.append(row)
                if symbol:
                    linked.add(ref)  # one row for a file, whatever names it writes
    return found, reach


def _from_outside(m, key, types):
    """Who uses a folder, or something in it, from another place: by a link only, as no name says of which folder it is. One row for a file
    and what it uses, that is ``uses`` of the file ``of``. The criteria and the decisions about it are told apart."""
    repo, start = holds(key)
    wanted = f"type NOT IN ({','.join('?' for _ in NOT_A_USE)})" + f" AND type IN ({','.join('?' for _ in types)})" * bool(types) + m.live
    select, rows, own = "SELECT source,target,type,provenance,owner FROM edges WHERE ", [], f"file:{repo}:{start}"
    for kind in ("file:", "dir:", UNRESOLVED):  # others can import what is gone from it
        low = f"{kind}{repo}:{start}"
        rows += m.db.execute(f"{select} target>=? AND target<? AND NOT (owner>=? AND owner<?) AND {wanted}", (low, after(low), own, after(own), *NOT_A_USE, *types))
    for whole in (key, f"{UNRESOLVED}{repo}:{start[:-1]}"):  # a folder can be imported, also when no file stands for it
        rows += m.db.execute(f"{select} target=? AND {wanted}", (whole, *NOT_A_USE, *types))
    apart = {row[0] for row in m.db.execute(f"SELECT id FROM nodes WHERE kind IN ({','.join('?' for _ in BINDS)},'requirement','specification')", BINDS)}
    found = {}
    for row in sorted(rows, key=lambda row: (len(row["provenance"]), *row)):  # the first line of each one
        by = row["owner"] if row["owner"] in m.files and ":.atipspec/" not in row["owner"] else row["source"]
        if row["source"] not in apart and not row["owner"].startswith(own) and "*" not in row["target"]:  # with a *, it is one of those that could use it
            found.setdefault((by, row["target"]), row)
    users = [{**_link(m, row), "of": _shown(m.ws, *target.partition("#")[0].split(":", 2)[1:]) if target.count(":") > 1 else None}
             for (_, target), row in found.items()]
    users += _through(m, repo, own) if not types or "imports" in types else []
    return sorted(users, key=lambda user: (user["path"] or "", user["line"] or 0, user["of"] or "", user["uses"]))


def _through(m, repo, start):
    """Who takes something of a folder, whose files start like this, from a file outside of it that hands it on, as an `index.ts` or an
    `__init__.py` does. Of who takes all of that one, only its name says what it uses."""
    homes, pending = defaultdict(set), []  # {file of the folder: what is taken of it, to hand it on}

    def handing(ref):
        for _, file, its in m.hands(ref) if not ref.endswith(".py") or _file(ref)[1].rpartition("/")[2] == "__init__.py" else ():
            if file.startswith(start):
                if file not in homes:
                    pending.append(file)
                homes[file].update([its] if its[:1] != "*" else [])

    outside = m.db.execute(f"SELECT DISTINCT owner FROM edges CROSS JOIN names USING(owner) WHERE target>=? AND target<? AND type='imports' AND NOT (owner>=? AND owner<?) AND given!='[]'{m.live}", (start, after(start)) * 2)
    for (ref,) in outside.fetchall():
        handing(ref)
    while pending:
        handing(pending.pop())
    for home in homes:
        homes[home] |= _handed(m, home, {row[0] for row in m.db.execute(f"SELECT title FROM nodes WHERE owner=? AND {SYMBOL} AND kind!='test' AND instr(title,'.')=0", (home,))})
    m.writing(_words(set().union(*homes.values())))  # asked once for all
    found = []
    for home, names in sorted(homes.items()):
        every, reach, known = m.reach(home, names)
        for ref in sorted(ref for ref in reach - m.importers(home) if not ref.startswith(start)):
            for file, its in dict.fromkeys((file, its) for file, its, _ in m.ways(ref) if file in known) or [(file, "*") for file in sorted(known) if ref in m.importers(file)]:
                sure, held = its in known[file], its == "*" or "*" + its in known[file]
                if name := its if sure else next((name for name in sorted(_words(every)) if held and ref in m.writing({name})[name]), None):
                    found.append({"path": m.files[ref], "line": m.line(ref, file), "symbol": "", "uses": name, "how": "imports", "by": "link" if sure else "name", "of": _shown(m.ws, repo, _file(home)[1])})
    return found


def _reaching(m, files):
    """(the files that import one of these, those that get to one through them, however far)"""
    levels, found, every = [], set(files), set()
    while found:
        found = {row[0] for row in m.db.execute(f"SELECT DISTINCT owner FROM json_each(?) CROSS JOIN edges ON target=value WHERE edges.type='imports'{m.live}", (json.dumps(sorted(found)),))} - every
        levels.append(found)
        every |= found
    return levels[0] if levels else set(), every - (levels[0] if levels else set())


def _could_use(m, key, users):
    """Who imports something that could be this file, or one of this folder, and nobody can know by reading: [{path, line, what it imports}]. And
    who takes all of a file that has this, and does not say what of it, as `lazy(() => import("./page"))`.
    If it is not there, also who imports a library that nobody asks for, with its name. And if nobody uses it, who imports what has no name
    until it runs."""
    where, folder = _file(key), holds(key)
    if not where and not folder:
        return []
    repo, name = where or folder
    homes = [key.partition("#")[0]] if where else inside(m.db, key)
    linked = {user["path"] for user in users if user["by"] == "link"}
    rows = m.db.execute("""SELECT c.owner,c.provenance,i.target FROM json_each(?) CROSS JOIN edges c ON c.target=value JOIN edges i ON i.owner=c.owner AND i.type='imports'
        AND i.provenance=c.provenance WHERE c.type='could-import' ORDER BY c.owner,c.provenance""", (json.dumps(homes),)).fetchall()
    for library in unsure(m.db, key) if where else ():
        rows += m.db.execute("SELECT owner,provenance,target FROM edges WHERE target=? AND type='imports' ORDER BY owner", (library,))
    if not rows and not users:
        rows = m.db.execute("SELECT owner,provenance,target FROM edges WHERE target=? AND type='imports' ORDER BY owner", (f"{UNRESOLVED}{repo}:*",)).fetchall()
        rows = [row for row in rows if any(home.endswith(".py" if row["owner"].endswith(".py") else (*SCRIPT, ".json")) for home in homes)]
    rows = [row for row in rows if row["owner"] not in homes]
    found = {m.files[owner]: {"path": m.files[owner], "line": int(origin.rpartition(":")[2]), "imports": told(target)}
             for owner, origin, target in rows if owner in m.files and m.files[owner] not in linked}
    for owner, file in m.whole.get(key, ()):
        found.setdefault(m.files[owner], {"path": m.files[owner], "line": m.line(owner, file), "imports": m.files[file]})
    return list(found.values())


def _not_looked_for(m, key, types):
    """What can be said of something when no use of it was found, or None: no indexed file writes its name."""
    from .quality import PROGRAM

    where, files = _file(key), inside(m.db, key)
    if types:
        return "nothing with that relation"
    if files:
        read = any(file.endswith((".py", *SCRIPT)) for file in files)
        others = sorted({PurePosixPath(file).suffix.lower() for file in files if PROGRAM.search(file) and not file.endswith((".py", *SCRIPT))})
        if others:
            return f"not known, as the imports of {', '.join(others)} files are not read"
        return "no file outside of it imports it" if read else "nothing is linked to it. Who names a document is not looked for"
    if not where:
        return "nothing is linked to it" if m.db.execute("SELECT 1 FROM nodes WHERE id=?", (key,)).fetchone() else "not known, as it is not in the index"
    suffix = PurePosixPath(where[1]).suffix.lower()
    if key.partition("#")[0] not in m.files:
        return "not known, as it is not in the index"
    if _is_module(m, key.partition("#")[0]):
        return "no import takes it" if "#" in key else "no file imports it"
    if suffix in PROSE:
        return "nothing is linked to it. Who names a document is not looked for"
    if PROGRAM.search(where[1]) and suffix not in (".py", *SCRIPT):
        return f"no file writes its name. Who uses it is not known: the imports of {suffix} files are not read"
    return None


def _read(root, name):
    """The text of a file, or nothing when it cannot be read now."""
    with suppress(AtipSpecError, OSError, ValueError):
        source = local(root, name)
        return read_regular(source).decode("utf-8") if source.stat().st_size <= 1_000_000 else ""
    return ""


def _agreed(ws, owner):
    """The requirements of what was accepted, word for word: the index has what waits in the place of its page."""
    from ..delivery import parse_spec

    return {(one.id, one.title, "\n".join(one.body).strip()) for one in parse_spec(accepted(ws, owner) or "").requirements}


def mark_drafts(db, ws, nodes):
    """Apply proposal labels to the view only. Keep the index usable for work in progress."""
    drafted, known = waiting(ws), {}
    for node in nodes:
        if (owner := node.get("owner")) in drafted:
            if owner not in known:
                known[owner] = _agreed(ws, owner)
            body = db.execute("SELECT body FROM nodes WHERE id=?", (node["id"],)).fetchone()[0].strip() if "#" in node["id"] else ""
            if (node["id"].partition("#")[2], node["title"], body) not in known[owner]:
                node["state"] = "proposed"


def _in_force(ws, hits):
    """What is decided goes before what is proposed of it, each one as what it is: the index has the draft in the place of its page."""
    drafted = waiting(ws)
    for hit in hits:
        if hit["owner"] in drafted and hit["kind"] == "decision" and (said := accepted(ws, hit["owner"])) is not None:
            yield {**hit, "state": "observed", "title": hit["id"].rpartition(":")[2], "excerpt": said[:400]}
        yield hit


def find(db, ws, query, *, limit=15, history=False):
    """search(), with the definitions of exactly that name first, each with who uses it, and every hit with its place."""
    others = search(db, query, limit=limit, history=history)
    name = query.strip()
    exact = _named(db, name, history, limit) if name else []
    named = {hit["id"] for hit in exact}
    hits = [*exact, *(hit for hit in others if hit["id"] not in named)][:limit]
    m = _Map(db, ws, history) if exact else None
    mark_drafts(db, ws, hits)
    hits = [*_in_force(ws, hits)][:limit]
    for hit in hits:
        hit.update(_place(db, ws, hit["id"]))
        if hit["id"] in named:
            hit["used_by"] = _uses(m, hit["id"])
            hit["could_use"] = _could_use(m, hit["id"], hit["used_by"])
            hit["not_looked_for"] = None if hit["used_by"] or hit["could_use"] else _not_looked_for(m, hit["id"], ())
    if m:
        vars(m).clear()  # its caches point back at it: tens of megabytes would wait for the collector
    return hits


def impact(db, ws, start, *, depth=1, relation=None, history=False):
    """What a walk towards ``start`` means to someone about to change it: its symbols, users and tests."""
    from .quality import TEST_PATH

    types = stored_types(relation) if relation else ()
    m = _Map(db, ws, history)
    folder, held = holds(start), set(inside(db, start) or ())
    users, seen, frontier = {}, {start, *held}, [start]
    for step in range(depth):
        for key in frontier:
            found = _from_outside(m, key, types) if folder and not step else _uses(m, key, types=types, by_name=not step)
            if folder:  # who uses it is who does from outside of it
                found = [user for user in found if m.refs.get(user["path"]) not in held]
                m.near.update((m.refs[user["path"]], None) for user in found if user["path"] in m.refs)
            users.update((tuple(user.values()), user) for user in found)
        frontier = [key for key in m.near if key not in seen]
        seen.update(frontier)
    users = list(users.values())
    tests = {u["path"]: u["by"] for u in sorted(users, key=lambda u: u["by"], reverse=True)  # a link wins
             if u["path"] and TEST_PATH.search(u["path"])}
    where = _file(start)
    symbols, missing, more = [], False, {}
    if where:
        stem = PurePosixPath(where[1]).stem.lower()
        named = {f"test_{stem}", f"{stem}_test", f"{stem}.test", f"{stem}.spec", f"{stem}test"}
        for ref, path in m.files.items():
            if stem in path.lower() and PurePosixPath(path).stem.lower() in named and _file(ref)[1] != where[1]:
                tests.setdefault(path, "name")
        for row in db.execute(f"SELECT title,payload FROM nodes WHERE owner=? AND id!=owner AND {SYMBOL}", (start,)):
            span = json.loads(row["payload"]) or {}
            symbols.append({"title": row["title"], "line": span.get("line"), "end": span.get("end")})
        file = start.partition("#")[0]
        missing = file != start and file in m.files and not db.execute("SELECT 1 FROM nodes WHERE id=?", (start,)).fetchone()
    elif folder:  # also the tests inside of it, as they are the first that a change of it can break
        near, far = ({path for ref in refs if TEST_PATH.search(path := m.files[ref])} for refs in _reaching(m, held))
        tests.update(dict.fromkeys(near, "link"))
        more = {"inside": len(held), "tests_through": sorted(far - tests.keys())}
    could = _could_use(m, start, users)
    why = None if (users or could) and not folder else _not_looked_for(m, start, types)
    why = why if not folder or not (users or could) or why.startswith("not known") else None  # of a folder, a part may not be known
    vars(m).clear()  # as in find()
    return {"start": start, "path": _place(db, ws, start)["path"], "symbols": sorted(symbols, key=lambda s: s["line"] or 0),
            "users": users, "could_use": could, "not_looked_for": why,
            "tests": [{"path": path, "by": by} for path, by in sorted(tests.items())], **more,
            **({"missing_symbol": start.partition("#")[2]} if missing else {})}


def resolve(db, ws, start, cwd=None):
    """``start`` as a node ID. A plain path, of a file or of a folder, may be relative to the current folder, to the workspace or, when it
    is neither, to any repository; two are never chosen between."""
    if not Path(start).is_absolute() and (":" in start or db.execute("SELECT 1 FROM nodes WHERE id=?", (start,)).fetchone()):
        return start
    name, mark, symbol = start.partition("#")
    roots = {repo: ws.repository(repo) for repo in ws.repos}
    known = "SELECT 1 FROM files WHERE id=?"
    linked = "SELECT 1 FROM edges WHERE target=? OR (target>=? AND target<?)"

    def candidates(bases):
        found = []
        for base in bases:
            path = Path(os.path.normpath(base / name))
            holders = [(len(root.parts), repo) for repo, root in roots.items() if path.is_relative_to(root)]
            if holders:
                repo = max(holders)[1]
                found.append(f"file:{repo}:{path.relative_to(roots[repo]).as_posix()}")
        return list(dict.fromkeys(found))

    def folder(key):
        repo, path = _file(key)
        return f"repo:{repo}" if path == "." else f"dir:{repo}:{path}"

    def files(keys):
        return [k for k in keys if db.execute(known, (k,)).fetchone()]

    def folders(keys):
        return [] if mark else [k for k in map(folder, keys) if db.execute("SELECT 1 FROM nodes WHERE id=?", (k,)).fetchone()]

    near = candidates([Path(cwd) if cwd else ws.root, ws.root])
    others = candidates(roots.values())
    # What is gone is still what others import.
    gone_file = [k for k in [*near, *others] if any(db.execute(linked, (t, t + "#", t + "$")).fetchone() for t in (k, gone(k)))]
    gone_folder = [folder(k) for k in [*near, *others] if any(db.execute(linked, ("", t + "/", t + "0")).fetchone() for t in (k, k.replace("file:", UNRESOLVED, 1)))]
    gone_library = [k for k in near[:1] if any(db.execute(linked, (t, t, t)).fetchone() for t in unsure(db, k))]
    near_folder = folders(near[:1] if name.startswith(".") else near)
    for found in (near_folder, folders(others), gone_folder, files(near), files(others), gone_file, gone_library) if name.endswith(("/", os.sep)) else (
            files(near), near_folder, files(others), folders(others), gone_file, gone_folder, gone_library):
        found = list(dict.fromkeys(found))
        require(len(found) < 2, f"{start} is ambiguous. Name one of:\n" + "\n".join(
            f"  atipspec impact {shlex.quote(k + mark + symbol)}" for k in found))
        if found:
            return found[0] + mark + symbol
    return start


def unread(db):
    """What the map does not cover, so that silence is not read as absence."""
    broken = [_file(row[0])[1] for row in db.execute("SELECT id FROM files WHERE issue IS NOT NULL ORDER BY id")]
    notes = [f"{len(broken)} files could not be analysed: {', '.join(broken[:3])}"
             + (" (all: atipspec workspace status --json)" if len(broken) > 3 else "")] if broken else []
    absent = sorted(repo for repo, info in (get(db, "coverage") or {}).items() if info["status"] != "present")
    if absent:
        notes.append("Not fully indexed here: " + ", ".join(absent))
    return notes


ENTRY = re.compile(r"(^|/)(__main__|main|manage|app|server|cli)\.(py|js|ts|go|rs)$")


def _declared(ws, repo, names):
    """The entry points and test commands a repository declares. Names only: never what a script says."""
    from .tracking import REPORT

    entries, commands, root = [], [], ws.repository(repo)

    def text(name):
        return _read(root, name) if name in names else ""

    commands += [("python3 " if n.endswith(".py") else "sh ") + n for n in sorted(names) if n.startswith("scripts/run_tests")]
    with suppress(ValueError, AttributeError):
        package = json.loads(text("package.json") or "{}")
        commands += ["npm test"] if package.get("scripts", {}).get("test") else []
        binaries = package.get("bin") or {}
        entries += [f"npm bin {key}" for key in binaries] if isinstance(binaries, dict) else [str(binaries)]
        entries += [str(package["main"])] if package.get("main") else []
    with suppress(ValueError, AttributeError):
        project = tomllib.loads(text("pyproject.toml")).get("project", {})
        entries += [f"{key} = {value}" for key, value in project.get("scripts", {}).items()]
    if re.search(r"(?m)^test:", text("Makefile")):
        commands.append("make test")
    if "pytest" in text("pyproject.toml") or names & {"pytest.ini", "conftest.py", "tests/conftest.py"}:
        commands.append(f"pytest --junitxml {REPORT}")
    commands += [command for marker, command in (("Cargo.toml", "cargo test"), ("go.mod", "go test ./...")) if marker in names]
    if not commands and any(re.search(r"(^|/)test_[^/]*\.py$", n) for n in names):
        commands.append("python3 -m unittest (writes no JUnit report)")
    entries += sorted((n for n in names if ENTRY.search(n) and n.count("/") < 3 and "test" not in n),
                      key=lambda n: (n.count("/"), n))
    return entries, commands


def project_map(db, ws, room=MAP):
    """A short orientation for the start of a session: folders, entry points, tests and the search commands."""
    from .render import _join, _rows

    files = defaultdict(set)
    for repo, name in db.execute("SELECT repo,path FROM files"):
        if not name.startswith(".atipspec/"):
            files[repo].add(name)
    if not files:
        return ""
    head = ["Project map. atipspec search NAME: where it is and who uses it. atipspec impact PATH: what uses a file, "
            "and its tests."]
    room = min(room, MAP) - len(head[0]) - 1
    lines, share = [], max(200, room // len(files))
    for repo, names in sorted(files.items()):
        entries, commands = _declared(ws, repo, names)
        label = "" if len(ws.repos) == 1 else f"{repo} ({ws.repos[repo]['path']}) "
        folders = sorted(Counter(name.split("/")[0] for name in names if "/" in name).items(), key=lambda one: (-one[1], one[0]))
        for title, values, width, rest in (
            ("folders", [f"{folder}/ ({count})" for folder, count in folders], share // 2,
             f"folders: atipspec graph repo:{repo} --relation contains"),
            ("entry points", entries, share // 3, "entry points"),
            ("tests", commands, share // 3, "commands"),
        ):
            if values:
                start = f"  {label}{title}: "
                lines.append(_join(start, [clean_text(value, 80) for value in values], len(start) + width, rest))
    lines = _rows(lines, room, lambda kept: f"  +{len(lines) - kept} more lines: atipspec graph repo:NAME --relation contains")
    text = "\n".join([*head, *lines])
    return text if len(text) <= MAP and lines else ""


def cycles(edges):
    """Directed back edges within the returned subgraph. Do not count walking an edge backwards, nor what only could be one."""
    children = defaultdict(list)
    for edge in edges:
        if edge["type"] != "could-import":
            children[edge["source"]].append(edge["target"])
    seen, active, found = set(), [], []

    def visit(key):
        if key in active:
            found.append(active[active.index(key) :] + [key])
        elif key not in seen:
            seen.add(key)
            active.append(key)
            for child in children.get(key, []):
                visit(child)
            active.pop()

    for key in children:
        visit(key)
    return found


def _told(edge, missing):
    """An edge with its vocabulary term and how sure it is."""
    broken = missing & {edge["source"], edge["target"]}
    edge["verified"] = bool(edge["verified"] and not broken)
    edge["relation"], edge["inverse"] = vocabulary(edge["type"])
    edge["evidence"] = (
        "external" if edge["target"].startswith(OUTSIDE)
        else "unknown" if broken or not edge["confidence"]
        else "confirmed" if (edge["confidence"] or 0) >= CONFIRMED_AT
        else "inferred"
    )
    return edge


def walk(db, start: str, *, direction="out", depth=1, limit=80, relation=None, history=False, structure=True):
    require(direction in ("out", "in", "both"), "Direction must be in, out or both")
    require(
        type(depth) is int and 1 <= depth <= 8 and type(limit) is int and 1 <= limit <= 300,
        "Depth must be 1..8 and edge limit 1..300",
    )
    require(type(history) is bool, "Expected a history flag")
    filters = ("" if structure else " AND type != 'contains'") + ("" if history else CURRENT_ENDS)
    kinds = stored_types(relation) if relation else []
    filters += f" AND type IN ({','.join('?' for _ in kinds)})" if relation else ""
    others = [gone(start), *unsure(db, start)] if start.startswith("file:") and "#" not in start and not _entity(db, start) else []  # a deleted file, for who imports it
    pending = deque((key, 0) for key in (start, *others))
    seen = {start, *others}
    edges = {}
    truncated = False
    while pending and not truncated:
        key, distance = pending.popleft()
        if distance >= depth:
            continue
        for column in (
            ["source", "target"] if direction == "both" else ["target"] if direction == "in" else ["source"]
        ):
            sql = f"SELECT * FROM edges WHERE {column}=?{filters} ORDER BY type,source,target,owner LIMIT ?"
            for row in db.execute(sql, (key, *kinds, limit + 1)):
                ident = tuple(row)
                if ident in edges:
                    continue
                if len(edges) == limit:
                    truncated = True
                    break
                edges[ident] = dict(row)
                neighbor = row["target" if column == "source" else "source"]
                if neighbor not in seen:
                    seen.add(neighbor)
                    if not neighbor.startswith((OUTSIDE, UNRESOLVED)):  # to import the same library ties no two files
                        pending.append((neighbor, distance + 1))
            if truncated:
                break
    marks = ",".join("?" for _ in seen)
    nodes = [
        dict(row)
        for row in db.execute(
            f"SELECT id,kind,title,state,scope,owner FROM nodes WHERE id IN ({marks}) ORDER BY id",
            sorted(seen),
        )
    ]
    missing = seen - {n["id"] for n in nodes}
    return {
        "nodes": [n for n in nodes if history or n["state"] in ("current", "observed")],  # only the start can be another
        "edges": [_told(edge, missing) for edge in edges.values()],
        "unresolved": sorted(ref for ref in missing if not ref.startswith(OUTSIDE)),
        "libraries": sorted(ref for ref in missing if ref.startswith(OUTSIDE)),
        "cycles": cycles(edges.values()),
        "truncated": truncated,
        "depth": depth,
    }


def _entity(db, key):
    return db.execute("SELECT id,kind,title,state,scope,owner FROM nodes WHERE id=?", (key,)).fetchone()


def within(db, start: str, *, direction="both", depth=1):
    """What is within ``depth`` links of an entity: ({ID: from where it was reached}, the nearest first; the links; whether there
    can be more). It reads every link, and not the first ones: a rule would be left out by the calls that were read before it.
    It does not go on from what the index does not have: two modules that import the same library are not near for that."""
    first = _entity(db, start)
    # What a folder holds is what there is to see of it. From anywhere else it would bring every file next to one.
    folder = first and first["kind"] in ("directory", "repository")
    filters = CURRENT_ENDS + " AND NOT (type='contains' AND provenance='filesystem')" * (not folder)
    ends = [("source", "target")] * (direction != "in") + [("target", "source")] * (direction != "out")
    pending, links, through = deque([(start, 0)]), {}, {start: None}
    while pending and pending[0][1] < depth and len(links) < LINKS:
        key, distance = pending.popleft()
        if key != start and not _entity(db, key):
            continue
        for here, there in ends:
            for row in db.execute(f"SELECT * FROM edges WHERE {here}=?{filters} ORDER BY type,source,target,owner", (key,)):
                links[tuple(row)] = row
                if row[there] not in through:
                    through[row[there]] = key
                    pending.append((row[there], distance + 1))
    return through, links, bool(pending) and pending[0][1] < depth


def around(db, start: str, *, direction="both", depth=1, room=40):
    """What is drawn of an entity: itself, then at most ``room`` in all of what is within ``depth`` links, and how many there were.

    Knowledge (a decision, a rule, a requirement) goes before files and symbols, those before what the index does not have, and
    the near before the far. Each one comes with what ties it to the entity: nothing is drawn loose."""
    require(direction in ("out", "in", "both"), "Direction must be in, out or both")
    first, (through, links, more) = _entity(db, start), within(db, start, direction=direction, depth=depth)
    known = {key: dict(row) for key in through if (row := _entity(db, key))}
    drawn = {start: None}
    for key in sorted(through, key=lambda key: known[key]["kind"] in CODE_KINDS if key in known else 2):
        way = []
        while key not in drawn:
            way.append(key)
            key = through[key]
        if len(drawn) + len(way) <= room:
            drawn.update(dict.fromkeys(reversed(way)))
    missing = [key for key in through if key not in known]
    edges = [_told(dict(row), set(missing)) for row in links.values() if row["source"] in drawn and row["target"] in drawn]
    circles = sorted(cycles(edges), key=len)
    return {
        "nodes": [known.get(key) or ({"id": key, "kind": "library", "title": key.split(":", 2)[2], "state": "external"} if key.startswith(OUTSIDE)
                                     else {"id": key, "kind": "missing", "title": key, "state": "missing"}) for key in drawn],
        "edges": edges,
        "total": len(through),
        "unresolved": (lost := [key for key in missing if not key.startswith(OUTSIDE)])[:room],
        "unresolved_total": len(lost),
        "cycles": circles[:3],
        "cycles_total": len(circles),
        "truncated": more,  # there can be more than those
        "depth": depth,
        "followed": not first or first["state"] in ("current", "observed"),
    }
