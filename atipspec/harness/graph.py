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
from .given import accepted, telling, waiting
from .modules import OUTSIDE, UNRESOLVED, Modules, gone, stem, told, unsure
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
        self.db.execute("DELETE FROM imports WHERE owner=?", (owner,))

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
# What a line holds only as a comment; in doubt it stays (`# {name}` in a template, a `*` that multiplies). The group
# is what goes back: a `/*` that neither closes nor starts its line. No pattern here reads a text twice.
COMMENTS = {".py": re.compile(r"()^\s*+#[^{]*+$"),
            **dict.fromkeys(CODE[1:], re.compile(r"^\s*+(?://|/\*(?!.*?\*/)).*|/\*(?:[^*]++|\*(?!/))*+\*/|(/\*.*)"))}
# An import or export statement and the list it opens; read also without comments, whose brackets end no list.
STATEMENT = re.compile(r"\b(?:import|exports?)\b\s*+(?:=\s*+)?+(?:(?:default|type|[\w$]++\s*+,)\s*+)*+"
                       r"(?:\([^)]*+|\{[^}]*+)?+(?:(?!\b(?:import|exports?)\b)[^\n]|(?<=\\)\n)*+")
NOTE = re.compile(r"//.*|#.*|/\*(?:[^*]++|\*(?!/))*+(?:\*/)?")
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


def _place(db, ws, key):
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


class _Map:
    """What one answer reads once, however many definitions it is about."""

    def __init__(self, db, ws, history):
        self.db = db
        self.files = {row["id"]: _shown(ws, row["repo"], row["path"])
                      for row in db.execute("SELECT id,repo,path FROM files ORDER BY repo,path")}
        self.refs = {path: ref for ref, path in self.files.items()}
        self.live = "" if history else (" AND NOT EXISTS (SELECT 1 FROM nodes n WHERE n.id=edges.source "
                                        "AND n.state NOT IN ('current','observed'))")
        self.near = {}  # files a link or an import ties to what was asked: a walk goes on from them
        self.words, self.rows, self.walked, self.defined = {}, {}, {}, defaultdict(list)
        for row in db.execute(f"SELECT title,owner,payload FROM nodes WHERE {SYMBOL}"
                              + ("" if history else " AND state IN ('current','observed')")):
            self.defined[row["title"]].append(row)
        # Worked out once per file or name: an answer about many definitions asks thousands of times.
        self.root, self.text, self.split = cache(ws.repository), cache(self.text), cache(lambda r: self.text(r).split("\n"))
        self.hands, self.elsewhere = cache(self.hands), cache(self.elsewhere)
        self.importers, self.calls = defaultdict(set), defaultdict(set)  # who imports each file, and what is called on it
        for row in db.execute(f"SELECT target,type,owner FROM edges WHERE target GLOB 'file:*' AND type IN ('imports','calls'){self.live}"):
            meant, _, named = row["target"].partition("#")
            if row["type"] == "imports":
                self.importers[meant].add(row["owner"])
            else:
                self.calls[named].add((meant, row["owner"]))

    def elsewhere(self, name):
        """Lines that define a top-level ``name``, and the files where the name means one of those definitions."""
        top = {(row["owner"], (json.loads(row["payload"]) or {}).get("line") or 1) for row in self.defined.get(name, ())}
        meant = {meant for meant, _ in self.calls.get(name, ())
                 if self.db.execute("SELECT 1 FROM nodes WHERE id=?", (f"{meant}#{name}",)).fetchone()}
        # An indented definition (a local, an `except` fallback) does not say what the rest of its file means.
        own = {owner for owner, line in top if not "".join(self.split(owner)[line - 1:line])[:1].isspace()}
        return top, own | {owner for found, owner in self.calls.get(name, ()) if found in meant}

    def text(self, ref):
        """The text of an indexed file that a rename could break; nothing when it cannot be read now."""
        repo, name = _file(ref)
        prose = name.lower().endswith(PROSE) or name.startswith(".atipspec/")
        return "" if prose else _read(self.root(repo), name)

    def mentions(self, names):
        """{name: {file: [(number, line, imports, called)]}} of the lines that write a name as a word, comments
        aside. A file is read once for all the names asked together."""
        wanted = names - self.words.keys()
        self.words.update((name, {}) for name in wanted)
        for ref in self.files if wanted else ():
            if len(wanted) < 20 and not any(name in self.text(ref) for name in wanted):
                continue
            comment = COMMENTS.get(PurePosixPath(ref).suffix)
            for number, line in enumerate(self.split(ref), 1):
                code = comment.sub(r"\1", line) if comment else line
                if found := wanted.intersection(re.findall(r"[\w$]+", code)):
                    entry = number, line, IMPORTING.search(line), set(re.findall(r"(?<![\w$])[\w$]++(?=\s*+\()", line))
                    for name in found:
                        self.words[name].setdefault(ref, []).append(entry)
        return {name: self.words[name] for name in names}

    def naming(self, ref, but, whole):
        """The lines that write the name of a file: with its extension, as a page that loads it, or as a module of Python with its folders,
        as the settings of a program. One that is in no package is also a word alone between quotes, or before what is taken from it. In code,
        only at the start of a text: an import has its link, and `app.config` can be what an object has. ``whole``: a name that other files
        have too (apps.py) has to come with its folder."""
        repo, path = _file(ref)
        name = PurePosixPath(path).name
        if name.lower().endswith(PROSE):
            return
        shown, words = PurePosixPath(path).parent.name, [name]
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
            words.append(last)
        said = re.compile(said)
        for other in self.files.keys() - {ref} - but:
            if any(word in self.text(other) for word in words):
                comment, code = COMMENTS.get(PurePosixPath(other).suffix), other.endswith((".py", *SCRIPT))
                for number, line in enumerate(self.split(other), 1):
                    line = comment.sub(r"\1", line) if comment else line
                    if found := next((f[0] for f in said.finditer(line) if f[0] == shown or not code or line[:f.start()][-1:] in ("'", '"', "`")), None):
                        yield {"path": self.files[other], "line": number, "symbol": "", "uses": found, "how": "mentions", "by": "name"}
                        break

    def hands(self, ref):
        """The names a file can hand on (None: all it takes) and, per name, the others it gives it."""
        text = self.text(ref)
        plain = re.sub("#.*", "", text) if ref.endswith(".py") else NOTE.sub("", text)
        said = "\n".join(STATEMENT.findall(text) + STATEMENT.findall(plain))
        words = set(re.findall(r"[\w$]+", said))
        # A JS module that exports something may hand on any name it writes on its own, not as a member.
        if ref.endswith(CODE[1:]) and re.search(r"\bexports?\b", text):
            words.update(re.findall(r"(?<![\w$.])[\w$]++", text))
        everything = re.search(r"\b(?:import|export)\s*+\*|\bexports\s*+=\s*+require\b", text)
        return None if everything else words, re.findall(r"(?<![\w$.])([\w$]++)\s++as\s++([\w$]++)", said)

    def reach(self, home, names):
        """The names a definition goes by, following the re-exports of its file, and the files that import it
        or one of those."""
        known, every, reach, queue = {home: set(names)}, set(names), set(), [home]
        walked = self.walked.setdefault(frozenset(names), {})  # from the other definitions of these names
        circle = False  # of imports: what is walked from a file in one depends on where it starts
        while queue:
            module = queue.pop()
            circle = circle or home in self.importers.get(module, ())
            for owner in self.importers.get(module, set()) - {home}:
                reach.add(owner)
                words, renamed = self.hands(owner)
                passed = known[module] if words is None else known[module] & words
                passed = passed | {alias for name, alias in renamed if name in passed}
                theirs, said, users = walked.get(owner, ({}, set(), {home}))
                if owner not in known and home not in users and names <= passed:  # what was walked from there stands
                    known, every, reach = {**theirs, **known}, every | said, reach | users
                if passed - known.get(owner, set()):
                    known[owner] = passed | known.get(owner, set())
                    every |= passed
                    queue.append(owner)
        if not circle:
            walked[home] = known, every, reach
        return every, reach


def _uses(m, key, *, types=(), by_name=True):
    """Who refers to a file, a symbol or an entity: what the graph links, then, only by name, every other
    indexed file that writes the name. What is tied to it by a link or an import comes first."""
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
    found = []
    for row in links:
        source = db.execute("SELECT title FROM nodes WHERE id=?", (row["source"],)).fetchone()
        line = row["provenance"].rpartition(":")[2]
        found.append({
            "path": m.files.get(row["owner"]),
            "line": int(line) if line.isdigit() else None,
            "symbol": "" if row["source"] == row["owner"] else source[0] if source and _file(row["owner"]) else row["source"],
            "uses": row["target"].partition("#")[2],
            "how": row["type"],
            "by": "link",
        })
    reach = set()
    if where and by_name:  # the search of the text: for what was asked, not for every file a walk reaches
        linked = {m.refs.get(user["path"]) for user in found}
        if symbol:
            names = {symbol.rpartition(".")[2]}
        else:
            names = {row[0] for row in db.execute(
                f"SELECT title FROM nodes WHERE owner=? AND {SYMBOL} AND kind!='test'", (key,))}
        names = {name for name in names if re.fullmatch(r"[\w$]+", name)}
        every, reach = m.reach(home, names)
        node = db.execute("SELECT payload FROM nodes WHERE id=?", (key,)).fetchone() if symbol else None
        span = (json.loads(node[0]) or {}) if node else {}
        own = {*range(span.get("line", 1), span.get("end", 0) + 1), *span.get("also", ())}  # this definition
        # Asked once, as there can be thousands of names; its own go first, as a file is listed by the first that it writes.
        for name, written in sorted(m.mentions(every).items(), key=lambda item: (item[0] not in names, item[0])):
            # A method is called on an object; a function or class of the same name elsewhere is another one.
            defined, others = m.elsewhere(name) if "." not in symbol else ((), ())
            todo = written.keys() - linked - (set() if symbol else {home})
            for ref in todo if name in names else todo & reach:
                # One row for every definition, but the one whose own lines are left out.
                key = ref != home and (name, ref, "." in symbol, ref in reach or ref not in others)
                if not key or key not in m.rows:
                    lines = [x for x in written[ref] if (x[0] not in own if not key else
                             (ref, x[0]) not in defined and (key[3] or "." + name in x[1]))]
                    number, _, imports, called = next((x for x in lines if not x[2]), lines[0] if lines else (0,) * 4)
                    m.rows[key] = lines and {"path": m.files[ref], "line": number, "symbol": "", "uses": name,
                        "how": "imports" if imports else "calls" if name in called else "mentions", "by": "name"}
                if (row := m.rows[key]) and (not types or row["how"] in types):
                    found.append(row)
                    if symbol:
                        linked.add(ref)  # one row for a file, whatever names it writes
        if not (symbol or types or names and found):  # nothing in it has a name that others write: who writes that of the file
            found += m.naming(home, linked, bool(names))
    for user in found:
        ref = m.refs.get(user["path"])
        if ref and (user["by"] == "link" or ref in reach):
            m.near[ref] = None
    return sorted(found, key=lambda u: (u["by"] != "link", m.refs.get(u["path"]) not in reach, u["path"] or "",
                                        u["line"] or 0, u["symbol"], u["how"]))


def _could_use(m, key, users):
    """Who imports something that could be this file, and nobody can know by reading: [{path, line, what it imports}]. If it is not there,
    also who imports a library that nobody asks for, with its name. And if nobody uses it, who imports what has no name until it runs."""
    where = _file(key)
    if not where:
        return []
    home, linked = key.partition("#")[0], {user["path"] for user in users if user["by"] == "link"}
    any_file = f"{UNRESOLVED}{where[0]}:*"
    rows = m.db.execute("""SELECT c.owner,c.provenance,i.target FROM edges c JOIN edges i ON i.owner=c.owner AND i.type='imports'
        AND i.provenance=c.provenance WHERE c.target=? AND c.type='could-import' ORDER BY c.owner,c.provenance""", (home,)).fetchall()
    for library in unsure(m.db, home):
        rows += m.db.execute("SELECT owner,provenance,target FROM edges WHERE target=? AND type='imports' ORDER BY owner", (library,))
    if not rows and not users:
        rows = m.db.execute("SELECT owner,provenance,target FROM edges WHERE target=? AND type='imports' ORDER BY owner", (any_file,)).fetchall()
        rows = [row for row in rows if row["owner"] != home and where[1].endswith(".py" if row["owner"].endswith(".py") else (*SCRIPT, ".json"))]
    found = {m.files[owner]: {"path": m.files[owner], "line": int(origin.rpartition(":")[2]), "imports": told(target)}
             for owner, origin, target in rows if owner in m.files and m.files[owner] not in linked}
    return list(found.values())


def _not_looked_for(m, key, types):
    """Why nothing can be said of who uses something when no use of it was found, or None: it was looked for."""
    from .quality import PROGRAM

    where = _file(key)
    if types:
        return "nothing with that relation"
    if not where:
        return "nothing is linked to it" if m.db.execute("SELECT 1 FROM nodes WHERE id=?", (key,)).fetchone() else "not known, as it is not in the index"
    suffix = PurePosixPath(where[1]).suffix.lower()
    if key.partition("#")[0] not in m.files:
        return "not known, as it is not in the index"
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


def find(db, ws, query, *, limit=15, history=False):
    """search(), with the definitions of exactly that name first, each with who uses it, and every hit with its place."""
    others = search(db, query, limit=limit, history=history)
    name = query.strip()
    exact = _named(db, name, history, limit) if name else []
    named = {hit["id"] for hit in exact}
    hits = [*exact, *(hit for hit in others if hit["id"] not in named)][:limit]
    m = _Map(db, ws, history) if exact else None
    mark_drafts(db, ws, hits)
    for hit in hits:
        hit.update(_place(db, ws, hit["id"]))
        if hit["id"] in named:
            hit["used_by"] = _uses(m, hit["id"])
            hit["could_use"] = _could_use(m, hit["id"], hit["used_by"])
    if m:
        vars(m).clear()  # its caches point back at it: tens of megabytes would wait for the collector
    return hits


def impact(db, ws, start, *, depth=1, relation=None, history=False):
    """What a walk towards ``start`` means to someone about to change it: its symbols, users and tests."""
    from .quality import TEST_PATH

    types = stored_types(relation) if relation else ()
    m = _Map(db, ws, history)
    users, seen, frontier = {}, {start}, [start]
    for step in range(depth):
        for key in frontier:
            users.update((tuple(user.values()), user) for user in _uses(m, key, types=types, by_name=not step))
        frontier = [key for key in m.near if key not in seen]
        seen.update(frontier)
    users = list(users.values())
    tests = {u["path"]: u["by"] for u in sorted(users, key=lambda u: u["by"], reverse=True)  # a link wins
             if u["path"] and TEST_PATH.search(u["path"])}
    where = _file(start)
    symbols, missing = [], False
    if where:
        stem = PurePosixPath(where[1]).stem.lower()
        named = {f"test_{stem}", f"{stem}_test", f"{stem}.test", f"{stem}.spec", f"{stem}test"}
        for ref, path in m.files.items():
            if PurePosixPath(path).stem.lower() in named and _file(ref)[1] != where[1]:
                tests.setdefault(path, "name")
        for row in db.execute(f"SELECT title,payload FROM nodes WHERE owner=? AND id!=owner AND {SYMBOL}", (start,)):
            span = json.loads(row["payload"]) or {}
            symbols.append({"title": row["title"], "line": span.get("line"), "end": span.get("end")})
        file = start.partition("#")[0]
        missing = file != start and file in m.files and not db.execute("SELECT 1 FROM nodes WHERE id=?", (start,)).fetchone()
    could = _could_use(m, start, users)
    why = None if users or could else _not_looked_for(m, start, types)
    vars(m).clear()  # as in find()
    return {"start": start, "path": _place(db, ws, start)["path"], "symbols": sorted(symbols, key=lambda s: s["line"] or 0),
            "users": users, "could_use": could, "not_looked_for": why,
            "tests": [{"path": path, "by": by} for path, by in sorted(tests.items())],
            **({"missing_symbol": start.partition("#")[2]} if missing else {})}


def resolve(db, ws, start, cwd=None):
    """``start`` as a node ID. A plain path may be relative to the current folder, to the workspace or, when it
    is neither, to any repository; two files are never chosen between."""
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

    near = candidates([Path(cwd) if cwd else ws.root, ws.root])
    inside = candidates(roots.values())
    for found in (
        [k for k in near if db.execute(known, (k,)).fetchone()],
        [k for k in inside if db.execute(known, (k,)).fetchone()],
        # A file that is gone is still what others import.
        [k for k in [*near, *inside] if any(db.execute(linked, (t, t + "#", t + "$")).fetchone() for t in (k, gone(k)))],
        [k for k in near[:1] if any(db.execute(linked, (t, t, t)).fetchone() for t in unsure(db, k))],
    ):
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
        folders = Counter(name.split("/")[0] for name in names if "/" in name).most_common()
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
