"""Incremental, transactional workspace projection, including uncommitted changes."""

from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import suppress
from functools import cache
from pathlib import Path
from stat import S_IFREG, S_ISDIR, S_ISLNK, S_ISREG
from unicodedata import normalize

from .. import __version__
from ..errors import AtipSpecError
from ..gitrepo import around, conflict, earlier, forget, git, kept
from ..trust import canonical, digest, read_regular
from . import access, openapi, reading
from .extract import EXTRACTORS, knowledge
from .graph import Graph
from .memory import contract_issues, signatures
from .modules import SETTINGS, Modules
from .store import UNKNOWN, Busy, Told, clean_text, emit, get, put, transaction, unread
from .drafts import DECISIONS, DRAFTS, agreed, held as drafts_of
from .workspace import LANGUAGES, SKIP, TECH, Workspace, decode, file_stamp, local, relative, require

MAX_PARSE = 1_000_000
DRAFTED = f"/{DRAFTS[DECISIONS]}/"
GONE, CLOSED = os.stat_result((0,) * 10), os.stat_result((S_IFREG, *(0,) * 9))  # removed, or in a closed folder
AT_ONCE = 1000  # files: with more, a whole reading is done in turns, and between two of them other sessions work
TURN = 1.0  # seconds
REST = 0.13  # between two turns: who waits for the database looks at it every tenth of a second


SEEN = (".github", ".gitlab-ci.yml", ".coveragerc")  # they say what is verified
SECRET_SUFFIXES = (".p12", ".pem", ".key", ".pfx", ".pyc")
SECRET_PARTS = {"secrets", "credentials", "id_rsa", "id_ed25519"}


def _part_allowed(part: str) -> bool:
    low = part.lower()
    return not (
        part in SKIP
        or (part.startswith(".") and part not in SEEN and not part.startswith(".mocharc."))
        or low in SECRET_PARTS
        or low.startswith(("credentials.", "secrets.", "secret."))
    )


def allowed(name: str) -> bool:
    """Whether the file of this relative POSIX name is indexed. Without a Path in the common case: it runs once per file."""
    if name.startswith(".atipspec/"):
        folder, suffix = name.rpartition("/")[0], Path(name).suffix
        return (
            (folder in (".atipspec/decisions", ".atipspec/specs") and suffix == ".md")
            or (folder == ".atipspec/memory" and suffix == ".json")
            or name in (".atipspec/contract.md", ".atipspec/overview.md", ".atipspec/glossary.md", ".atipspec/config.yaml")
        )
    parts = name.split("/")
    return all(map(_part_allowed, parts)) and not parts[-1].lower().endswith(SECRET_SUFFIXES)


def inventory(root: Path, nested: set[Path], info: dict):
    """Relative POSIX names of the files to index. Strings, not paths: this runs once per file on
    every refresh, and the result is the same set allowed() selects."""
    inner = tuple(child.relative_to(root).as_posix() + "/" for child in nested)
    if git_dir := kept(root):
        # A local branch switch may keep the same commit, so the commit ID alone is insufficient.
        symbolic = git_dir / "HEAD"
        if symbolic.is_file() and not symbolic.is_symlink():
            ref = read_regular(symbolic).decode("utf-8", errors="replace").strip()
            info["branch"] = ref.removeprefix("ref: refs/heads/") if ref.startswith("ref: refs/heads/") else None
        head = git(root, "rev-parse", "--verify", "--quiet", "HEAD")
        info["revision"] = head.stdout.decode().strip() or None
        files = git(root, "ls-files", "-t", "-z", "--cached", "--others", "--exclude-standard")
        require(files.returncode == 0, "Cannot enumerate local Git files")
        for record in files.stdout.split(b"\0"):
            if not record:
                continue
            tag, name = record[:1], os.fsdecode(record[2:])
            if tag == b"S":
                info["status"] = "partial"
                continue
            if tag in (b"M", b"C", b"K"):
                info["conflicts"].append(name)
            if allowed(name) and not (inner and name.startswith(inner)):
                yield name
        return
    if os.path.lexists(root / ".git"):
        info["status"] = "partial"
    for base, dirs, names in os.walk(root, onerror=raise_error):
        parent = Path(base)
        dirs[:] = sorted(d for d in dirs if d not in SKIP and parent / d not in nested)
        prefix = "" if parent == root else parent.relative_to(root).as_posix() + "/"
        yield from (prefix + name for name in sorted(names) if allowed(prefix + name))


def _scan(root: Path, nested: set[Path], info: dict):
    """(name, (absolute path, lstat) or None) for every file a refresh considers, in walk order.
    None marks a name that cannot be indexed safely (a link, a reserved character)."""
    safe = Confined(root)
    files = ((n, safe.file(n)) for n in inventory(root, nested, info)) if kept(root) else _walk(root, nested, info)
    drafts = {name: found for name, draft in drafts_of(root).items() if (found := safe.file(draft))}
    for name, checked in files:
        yield name, (drafts.pop(name, None) or checked) if not {"#", ":", "\\"} & {*name} else None
    yield from ((name, found) for name, found in drafts.items() if not {"#", ":", "\\"} & {*name})  # of one that is not there yet


def _walk(root: Path, nested: set[Path], info: dict):
    """The files of a checkout without Git and what Confined.file() says of each, in one pass, with the lstat
    of the directory entry. Linked directories are never entered, a linked file is unsafe (None), and a file
    removed meanwhile gets an empty stat."""
    if os.path.lexists(root / ".git"):
        info["status"] = "partial"
    skip_dirs = {os.fspath(child) for child in nested}
    workspace_dir = os.fspath(root / ".atipspec")

    def visit(directory, prefix):
        try:
            with os.scandir(directory) as listing:
                entries = sorted(listing, key=lambda entry: entry.name)
        except PermissionError:
            yield prefix, None
            return
        folders = []
        for entry in entries:
            if entry.is_dir():  # follows links, as os.walk sorts them
                folders.append(entry)
                continue
            name = prefix + entry.name
            if not allowed(name):
                continue
            try:
                # On Windows a directory entry's stat leaves st_ino at 0, and the stamp needs it as
                # Confined.file has it: take the lstat there.
                stat = os.lstat(entry.path) if os.name == "nt" else entry.stat(follow_symlinks=False)
            except (FileNotFoundError, PermissionError) as exc:
                yield name, (entry.path, CLOSED if isinstance(exc, PermissionError) else GONE)
                continue
            yield name, None if S_ISLNK(stat.st_mode) else (entry.path, stat)
        for entry in folders:
            folder = entry.name
            if (
                folder in SKIP
                or (folder.startswith(".") and folder not in (".atipspec", ".github"))
                or entry.path in skip_dirs
                or entry.is_symlink()
                or (directory == workspace_dir and folder not in ("memory", "specs", "decisions"))
            ):
                continue
            yield from visit(entry.path, prefix + folder + "/")

    yield from visit(os.fspath(root), "")


def raise_error(error):
    raise error


class Confined:
    """Per-file containment with one lstat per file and one per directory (cached).

    Equivalent to ``workspace.local`` for indexing: no component may be a symlink and the
    name must be a canonical relative path. A missing file returns ``(path, None)``-like skip.
    """

    def __init__(self, root: Path):
        self.root = root
        self.base = os.fspath(root)
        self.prefix = self.base + os.sep
        self.dirs: dict[str, bool] = {"": True, ".": True}

    def directory(self, relative_dir: str) -> bool:
        known = self.dirs.get(relative_dir)
        if known is not None:
            return known
        parent = relative_dir.rpartition("/")[0]
        ok = self.directory(parent)
        if ok:
            try:
                mode = os.lstat(os.path.join(self.base, relative_dir)).st_mode
                ok = S_ISDIR(mode) and not S_ISLNK(mode)
            except OSError as exc:
                ok = isinstance(exc, PermissionError)  # so it is said of its files
        self.dirs[relative_dir] = ok
        return ok

    def file(self, name: str):
        parts = name.split("/")
        if not name or name.startswith("/") or "\0" in name or ".." in parts or ".git" in parts:
            relative(name)  # raises the canonical error
        if not self.directory(name.rpartition("/")[0]):
            return None
        target = self.prefix + name  # name is relative and canonical (checked above)
        try:
            stat = os.lstat(target)
        except (FileNotFoundError, PermissionError) as exc:
            return target, CLOSED if isinstance(exc, PermissionError) else GONE
        if S_ISLNK(stat.st_mode):
            return None
        return target, stat


def fingerprint(path, stat):
    if stat.st_size <= MAX_PARSE:
        raw = read_regular(path)
        return digest(raw), raw
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest(), None


def validate_projections(graph, ws):
    """Revalidate only changed receipt/report bytes, independently from the code snapshot."""
    db = graph.db
    for row in db.execute("SELECT id,payload FROM nodes WHERE owner='@evidence'").fetchall():
        payload = json.loads(row["payload"])
        changed = False
        try:
            for name, metadata in payload["watch"].items():
                source = local(ws.root, name)
                stat = source.stat()
                stamp = file_stamp(stat)
                if stamp == metadata.get("stamp"):
                    continue
                require(source.is_file(), "Missing local evidence")
                if metadata.get("receipt"):
                    sha = digest(canonical(decode(read_regular(source))))
                else:
                    sha, _ = fingerprint(source, stat)
                require(sha == metadata["sha"], "Altered local evidence")
                metadata["stamp"] = stamp
                changed = True
        except (OSError, AtipSpecError, ValueError):
            ref = row["id"]
            if graph.fts:
                db.execute("DELETE FROM search WHERE rowid IN (SELECT rowid FROM nodes WHERE id=?)", (ref,))
            db.execute("DELETE FROM nodes WHERE id=?", (ref,))
            db.execute("DELETE FROM edges WHERE owner='@evidence' AND target=?", (ref,))
            invalidate(db, {ref})
            emit(db, "evidence.invalidated", source="index", evidence=ref, confidence="OBSERVED")
        else:
            if changed:
                db.execute("UPDATE nodes SET payload=? WHERE id=?", (json.dumps(payload), row["id"]))


def extract(graph, ws, owner, path, raw, revision):
    """Index what a file defines (of JSON and YAML, OpenAPI). Returns why it cannot be read: it stops no other."""
    document, own = path.suffix in openapi.SUFFIXES and path.parts[0] != ".atipspec", path.parts[0] == ".atipspec"
    if raw is None:
        return "too large for static analysis" if (path.suffix in EXTRACTORS and not document) or own else None
    issue, graph.repeated = None, []
    try:
        if own and path.name != "config.yaml":
            # A specification that is not UTF-8 is refused where a person agrees it, and can be corrected.
            text = raw.decode("utf-8", "replace" if path.parts[1] == "specs" else "strict")
            knowledge(graph, ws, owner, path, text, revision)
        elif own:
            raw.decode("utf-8")  # the settings of guided delivery: no contract, and one that is damaged is said
        elif (parser := EXTRACTORS.get(path.suffix)) and (not document or openapi.looks_like(path.name, raw)):
            parser(graph, owner, path, raw.decode("utf-8"), revision)
    except (AtipSpecError, SyntaxError, ValueError, TypeError, AttributeError, LookupError, ArithmeticError,
            RecursionError, MemoryError) as exc:
        issue = f"parse error: {clean_text(str(exc) or type(exc).__name__)}"
    if (own or issue) and (line := conflict(raw.decode("utf-8", "replace"))):
        return f"unresolved Git conflict, line {line}"
    return issue or ", ".join(f"{name} is written twice" for name in dict.fromkeys(graph.repeated[:5])) or None


@cache
def reads():
    """How this installation reads a file: see reading.py. An index with another mark is read again, once."""
    return reading.mark(_enter, _content, Graph)


def _enter(graph, ws, owner, revision, raw, closed=None, new=False):
    """Put a file and what it defines in the graph. Returns why it cannot be read, or None. ``new``: nothing of it is there."""
    _, repo, name = owner.split(":", 2)
    path = Path(name)
    if not new:
        graph.remove(owner)
    with graph.reading(owner):
        _place(graph, owner, repo, path, revision, access.profile(name, raw))
        graph.words(owner, name, raw)
        return closed or extract(graph, ws, owner, path, raw, revision)


def _decided(graph, ws, owner, source, revision, raw, closed, new=False):
    """The same, of what was decided. What a draft says of its own state is not in force yet: whoever reads it asks what is."""
    issue = _enter(graph, ws, owner, revision, raw, closed, new)
    if DRAFTED in Path(source).as_posix():
        graph.db.execute("UPDATE nodes SET state='observed' WHERE owner=? AND kind='decision'", (owner,))
        with suppress(OSError, ValueError, AtipSpecError):
            if graph.fts and (said := agreed(ws, owner)):  # it is found by the words of what is in force too
                graph.db.execute("UPDATE search SET body=body||char(10)||? WHERE rowid IN (SELECT rowid FROM nodes WHERE owner=? AND kind='decision')",
                                 (said.decode("utf-8", "replace"), owner))
    return issue


def _place(graph, owner, repo, path, revision, profile=None):
    """The file itself, in its folder."""
    name = path.as_posix()  # strings from here on: it runs once per file
    folder, _, last = name.rpartition("/")
    kind = "test-file" if last.startswith("test_") or "tests" in name.split("/") else "file"
    graph.node(owner, owner, kind, name, scope="repo:" + repo, payload=profile)
    graph.edge(owner, f"dir:{repo}:{folder}" if folder else "repo:" + repo, owner, "contains", "filesystem", revision)


def _content(source, stat):
    """(digest, bytes or None, why it is closed, stamp) of a file as it is now."""
    try:
        return *fingerprint(source, stat), None, file_stamp(stat)
    except PermissionError:  # without its stamp: in Windows another program may have it open for a while
        return digest(b"\0closed"), None, "it cannot be opened: no permission", ""


def _other(db, modules, near):
    """The files with an import that means something else now, also if they did not change. ``near``: see Modules.about()."""
    query, words, fits = "SELECT owner,specs,means FROM imports", [], None
    if near:
        words, below, fits = near
        query += " WHERE instr(specs,'*') OR instr(specs,'.'||char(10)) OR instr(specs,'/'||char(10))" + " OR instr(specs,?)" * len(words) + " OR substr(owner,1,length(?))=?" * len(below)
        words = [*words, *(folder for folder in below for _ in range(2))]
    return sorted(owner for owner, specs, means in db.execute(query, words)
                  if any((not fits or fits(owner, spec)) and modules.meant(owner, spec)[2] != meant for spec, meant in zip(specs.split("\n"), means.split("\n")) if spec))


def _nested(ws):
    """The folder of each repository, and the repositories that are inside each one."""
    roots = {repo: ws.repository(repo) for repo in ws.repos}
    children: dict[Path, set[Path]] = {root: set() for root in roots.values()}
    for root in roots.values():
        if around_it := next((parent for parent in root.parents if parent in children), None):
            children[around_it].add(root)
    return roots, children


def complete(db):
    """Whether this version already read the project: what follows a change reads only what changed."""
    return get(db, "format") == reads() and bool(get(db, "snapshot"))


def _forget(db):
    if get(db, "format") not in (None, reads()):
        if reading.replaced():
            raise Told("AtipSpec was updated while this was running. Start the session again")
        if not get(db, "snapshot") and time.time() - (get(db, "filling") or 0) < 5:
            raise Busy("Another installation of AtipSpec is reading this project, try again.")  # each would undo what the other reads
    if get(db, "fts"):
        db.execute("DELETE FROM search")
    db.execute("DROP TABLE IF EXISTS imports")  # what each file says that it imports, a line for each, what each line means and what it takes of it
    db.execute("CREATE TABLE imports(owner TEXT PRIMARY KEY, specs TEXT, means TEXT, takes TEXT) WITHOUT ROWID")
    db.execute("CREATE TABLE IF NOT EXISTS names(owner TEXT PRIMARY KEY, taken TEXT, given TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS words(owner TEXT PRIMARY KEY, said TEXT)")
    for table in ("nodes", "edges", "files", "cache", "names", "words"):
        db.execute(f"DELETE FROM {table}")
    put(db, "format", reads())
    put(db, "snapshot", None)
    put(db, "declared", None)


def catch_up(db, ws, seconds=None):
    """Read a large project that this version did not read yet, in turns that are committed one by one: another session
    waits for one turn and not for all of them, and a hook that has no time left leaves the rest to the next.
    Returns (what it read, how many are left). Nobody answers from an index that is not complete."""
    if complete(db):
        return {}, 0
    until, done = time.monotonic() + (float("inf") if seconds is None else seconds), {}
    roots, children = _nested(ws)
    listed = {repo: {name: checked for name, checked in _scan(root, children[root], {"conflicts": []})
                     if checked and S_ISREG(checked[1].st_mode) and not name.startswith(".atipspec/")} for repo, root in roots.items() if root.is_dir()}
    found = [(f"file:{repo}:{name}", *checked) for repo, files in listed.items() for name, checked in files.items()]
    if len(found) <= AT_ONCE:
        return {}, 0
    modules = Modules(lambda: {repo: {name: source for name, (source, _) in files.items()} for repo, files in listed.items()}, len(listed) < len(roots))
    found.reverse()
    db.execute("PRAGMA main.cache_size=-16000")  # 16 MB: each link goes in three places, and with the 2 MB of SQLite most are read again from the disk
    while found:
        with transaction(db, write=True):
            if get(db, "format") != reads():
                _forget(db)
            elif get(db, "snapshot"):
                return done, 0  # another session finished it
            graph, turn = Graph(db), time.monotonic() + TURN
            graph.modules = modules
            known = dict(tuple(row) for row in db.execute("SELECT id,stamp FROM files"))
            found = [item for item in found if known.get(item[0]) != file_stamp(item[2])]
            while found:
                owner, source, stat = found.pop()
                done[owner] = None
                with suppress(FileNotFoundError):  # removed meanwhile
                    sha, raw, closed, stamp = _content(Path(source), stat)
                    issue = _enter(graph, ws, owner, sha, raw, closed, owner not in known)
                    db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?)",
                               (owner, *owner.split(":", 2)[1:], sha, stamp, None, issue))
                    done[owner] = sha
                if time.monotonic() >= turn:
                    break
            put(db, "filling", time.time())
        if time.monotonic() > until:
            break
        time.sleep(REST)
    return done, len(found)


def _unavailable(ws, coverage, target):
    """The repository a reference points into when that repository is not fully present here.
    An absent or partial checkout is not a missing dependency: the reference cannot be verified."""
    kind, _, rest = target.partition(":")
    if kind in ("file", "dir", "repo"):
        repo = rest.split(":", 1)[0]
        if coverage.get(repo, {}).get("status") in ("absent", "partial", "unregistered"):
            return repo
    elif kind == "mem":
        knowledge = ws.config["knowledge"]
        if coverage.get(knowledge, {}).get("status") != "present":
            return knowledge
    return None


def diagnostics(db, ws, coverage, limits=None):
    limits = [] if limits is None else limits
    unverified = {}
    issues = [f"{r[0]}: {r[1]}" for r in db.execute("SELECT id,issue FROM files WHERE issue IS NOT NULL")]
    claims, exports = {}, {}
    for row in db.execute("""SELECT id,payload FROM nodes WHERE state='current'
                            AND (kind='contract' OR instr(payload,'"claim":') OR instr(payload,'"sha256":'))
                            ORDER BY id"""):
        entity = json.loads(row["payload"])
        for link in entity.get("links", []):
            if expected := link.get("sha256"):
                target = db.execute(
                    "SELECT sha FROM nodes JOIN files ON nodes.owner=files.id WHERE nodes.id=?", (link["to"],)
                ).fetchone()
                if target and target[0] != expected:
                    issues.append(f"{row['id']}: pinned content changed for {link['to']}")
        if claim := entity.get("claim"):
            first, old = claims.setdefault(claim, (row["id"], entity["text"]))
            if old != entity["text"]:
                issues.append(f"{row['id']}: conflicting current claim {claim} (with {first})")
        if entity["kind"] != "contract":
            continue
        provider = entity["provider"]
        for consumer in entity["requires"]:
            coverage.setdefault(consumer, {"status": "unregistered", "dependencies": None})
        for operation, signature in entity["exports"].items():
            if exports.setdefault((provider, operation), signature) != signature:
                issues.append(f"{row['id']}: conflicting provider signature {operation}")
        observed = None
        if "source" in entity:
            name = entity["source"]
            stored = db.execute("SELECT sha FROM files WHERE repo=? AND path=?", (provider, name)).fetchone()
            if not stored and _unavailable(ws, coverage, f"file:{provider}:{name}"):
                unverified.setdefault(provider, []).append(row["id"])
            elif not stored:
                issues.append(f"{row['id']}: missing observed source {name}")
            else:
                try:
                    sha, data = fingerprint(source := local(ws.repository(provider), name), source.stat())
                except PermissionError:
                    sha, data = stored[0], None
                require(sha == stored[0], "Contract changed during indexing. Retry.")
                try:
                    require(data is not None, "too large, or no permission")
                    if openapi.looks_like(name, data):
                        parsed = openapi.read(name, data)
                        observed = parsed["operations"]
                        limits.extend(f"{row['id']}: {name}: {gap}" for gap in parsed["gaps"])
                        if observed is None:  # not read: the contract is not verified, never assumed compatible
                            unverified.setdefault(provider, []).append(row["id"])
                    else:
                        signatures(observed := decode(data))
                except Exception as exc:  # noqa: BLE001 - as in extract()
                    observed = None
                    issues.append(f"{row['id']}: {name} cannot be read: {clean_text(str(exc))}")
        issues.extend(contract_issues(entity, observed))
    for row in db.execute("""SELECT id,payload FROM nodes WHERE state='observed'
                              AND id GLOB 'mem:*' AND instr(payload,'"claim":')"""):
        entity = json.loads(row["payload"])
        claim = entity.get("claim")
        if claim in claims and claims[claim][1] != entity["text"]:
            issues.append(f"{row['id']}: observed behavior differs for {claim} (current: {claims[claim][0]})")
    for row in db.execute("""SELECT e.source,e.target FROM edges e JOIN nodes n ON n.id=e.source
        JOIN nodes t ON t.id=e.target WHERE e.type='supersedes' AND n.state='current' AND t.state='current'"""):
        # Both would be served as current: the replaced one is presented as superseded, and its record
        # must be updated so nobody reads two current answers.
        issues.append(f"{row[0]}: supersedes {row[1]}, which is still marked current")
    for row in db.execute("SELECT owner,payload FROM nodes WHERE kind='contract-document' ORDER BY owner"):
        if gaps := json.loads(row["payload"]).get("gaps"):
            # OpenAPI read in part (or not at all): say so, whether or not a contract cites it.
            limits.append(f"{row['owner']}: OpenAPI coverage incomplete: " + "; ".join(gaps[:5]))
    for repo, info in coverage.items():
        issues += [f"{repo}: unresolved Git conflict {p}: correct it and git add it" for p in info.get("conflicts", ())]
    for row in db.execute("""SELECT e.source,e.target,t.state FROM edges e JOIN nodes n ON n.id=e.source
        LEFT JOIN nodes t ON e.target=t.id WHERE n.state='current' AND e.provenance='declared'
        AND (t.id IS NULL OR t.state IN ('discarded','superseded','proposed'))
        AND NOT (e.type='supersedes' AND t.state IS 'superseded')"""):
        if row[2] is None and (repo := _unavailable(ws, coverage, row[1])):
            unverified.setdefault(repo, []).append(row[1])
            continue
        issues.append(f"{row[0]}: unresolved current reference {row[1]} ({row[2] or 'missing'})")
    for repo, targets in sorted(unverified.items()):
        status = coverage.get(repo, {}).get("status", "absent")
        limits.append(f"Not verified ({repo} is {status} here): {len(set(targets))} references, "
                      f"e.g. {', '.join(sorted(set(targets))[:3])}")
    return sorted(set(issues))


def refresh(db, ws: Workspace, *, rebuild=False, asked=False):
    """Refresh a generation or roll everything back (also FTS). ``asked`` for by itself."""
    done = {}
    if not db.in_transaction:  # a large project in turns, and what changed since then at once
        if rebuild:
            with transaction(db, write=True):
                _forget(db)
        done, rebuild = catch_up(db, ws)[0], False
    with transaction(db, write=True):
        return _refresh(db, ws, rebuild, asked, done)


def invalidate(db, touched, *, all_entries=False):
    """A changed link also affects cached inverse traversals from its old and new endpoints."""
    if all_entries:
        return db.execute("DELETE FROM cache").rowcount
    stale = []
    for row in db.execute("SELECT key,refs FROM cache"):
        packet = json.loads(row["refs"])
        if packet["truncated"] or not touched.isdisjoint(packet["dependencies"]):
            stale.append((row["key"],))
    db.executemany("DELETE FROM cache WHERE key=?", stale)
    return len(stale)


def _refresh(db, ws, rebuild, asked, done):
    forget()
    graph = Graph(db)
    if rebuild or get(db, "format") != reads():
        _forget(db)
    old_coverage = get(db, "coverage") or {}
    indexed = bool(get(db, "snapshot"))
    roots, children = _nested(ws)
    config_hash = digest(canonical(ws.config))
    if get(db, "config_hash") != config_hash:
        # What a record of the memory may name (a repository, for one) depends on the configuration.
        db.execute("UPDATE files SET stamp='',sha='' WHERE issue IS NOT NULL AND path GLOB '.atipspec/memory/*'")
    previous = {row["id"]: row for row in db.execute("SELECT * FROM files")}
    at_once = not indexed and done.keys() == previous.keys()  # a first reading, all of it with one list of files
    coverage, limits = {}, []
    added, changed, removed, invalidated, dirs, unsure = {}, [], {}, set(), {}, {}
    rehashed = 0
    seen = set()
    former_dependents = set()
    touched, contracts = set(), set()

    def touch(owner):
        if not indexed:
            return
        touched.add(owner)
        for row in db.execute("SELECT id,kind FROM nodes WHERE owner=?", (owner,)):
            touched.add(row[0])
            if row[1] == "contract":
                contracts.add(row[0])
        for row in db.execute("SELECT source,target FROM edges WHERE owner=? AND type!='contains'", (owner,)):
            touched.update(row)
        contracts.update(
            r[0]
            for r in db.execute(
                """SELECT n.id FROM nodes n JOIN edges e ON e.source=n.id
                      WHERE n.kind='contract' AND e.target=?""",
                (owner,),
            )
        )

    def dependents(owner):
        # A caller or requirement can reference a symbol, an entity or a whole file.
        return {
            r[0]
            for r in db.execute(
                """SELECT DISTINCT e.owner FROM nodes n
            JOIN edges e ON e.target=n.id WHERE n.owner=? AND e.type!='contains'
            AND e.owner!=n.owner AND e.owner GLOB 'file:*'""",
                (owner,),
            )
        }

    def reached(owners):
        """These, and all that depends on them, however far."""
        named, found, every = {}, set(owners), set(owners)
        while found:
            if len(found) < 20:
                found = set().union(*map(dependents, found)) - every
            else:  # the same, for many at once: code that uses something of a file also imports it, and the rest is what the pages and records name
                for repo in () if named else roots:
                    for row in db.execute("SELECT DISTINCT e.owner,n.owner FROM edges e JOIN nodes n ON n.id=e.target WHERE e.owner>=? AND e.owner<? AND e.type!='contains'",
                                          (f"file:{repo}:.atipspec/", f"file:{repo}:.atipspec0")):
                        named.setdefault(row[1], set()).add(row[0])
                importers = db.execute("SELECT DISTINCT owner FROM edges WHERE target IN (SELECT value FROM json_each(?)) AND type IN ('imports','could-import')", (json.dumps([*found]),))
                found = {row[0] for row in importers}.union(*(named.get(owner, ()) for owner in found)) - every
            every |= found
        return every

    def generation(renames):
        return {
            **{key: get(db, key) for key in ("snapshot", "coverage", "limits", "issues")},
            "added": sorted(added),
            "modified": sorted(changed),
            "removed": sorted(removed),
            "renames": renames,
            "invalidated": sorted(invalidated),
            "files": len(seen),
            "fts5": graph.fts,
        }

    if not graph.fts:
        limits.append("FTS5 unavailable. Using literal substring search.")
    listed = {}
    for repo, root in roots.items():
        spec = ws.repos[repo]
        info = coverage[repo] = {
            "status": "partial" if spec.get("partial") else "present",
            "dependencies": spec.get("depends", []),
            "teams": spec.get("teams", []),
            "revision": None,
            "technologies": [],
            "conflicts": [],
        }
        if not root.is_dir():
            info["status"] = "absent"
            info["dependencies"] = spec.get("depends") or None
            continue
        listed[repo] = list(_scan(root, children[root], info))
    graph.modules = Modules(lambda: {repo: {name: checked[0] for name, checked in listing if checked and S_ISREG(checked[1].st_mode) and not name.startswith(".atipspec/")} for repo, listing in listed.items()},
                            len(listed) < len(roots))
    for repo, listing in listed.items():
        root, info = roots[repo], coverage[repo]
        technologies = set()
        last_folder = None
        for name, checked in listing:
            owner = f"file:{repo}:{name}"
            if owner in seen:
                continue
            if checked is None:  # it is said of that name alone: the rest is known
                said = clean_text(name.replace(":", "?"), 200)
                limits.append(f"file:{repo}:{said}: a link, a closed folder or a name that cannot be indexed")
                continue
            source, stat = checked
            if not S_ISREG(stat.st_mode):
                continue
            seen.add(owner)
            # String operations: this loop runs once per file on every refresh.
            folder, _, base = name.rpartition("/")
            if base in TECH:
                technologies.add(TECH[base])
            stem, dot, suffix = base.rpartition(".")
            if stem and dot and (language := LANGUAGES.get("." + suffix)):
                technologies.add(language)
            if folder != last_folder:
                last_folder = folder
                while folder and f"dir:{repo}:{folder}" not in dirs:
                    dirs[f"dir:{repo}:{folder}"] = (repo, Path(folder))
                    folder = folder.rpartition("/")[0]
            stamp = file_stamp(stat)
            old = previous.pop(owner, None)
            if old and stamp == old["stamp"]:
                if owner in done:
                    added[owner] = old["sha"]
                continue
            path = Path(name)
            sha, raw, closed, stamp = _content(Path(source), stat)
            if old and old["sha"] == sha:
                if name.startswith(DECISIONS):  # the same text may be in force now, and a draft before
                    _decided(graph, ws, owner, source, sha, raw, closed)
                rehashed += not closed  # read again for nothing: the file was touched, not changed
                db.execute("UPDATE files SET stamp=?,revision=? WHERE id=?", (stamp, info["revision"], owner))
                continue
            if old:
                changed.append(owner)
                touch(owner)
                former_dependents.update(dependents(owner))
            else:
                added[owner] = sha
            if memory := name.startswith(".atipspec/memory/"):
                db.execute("SAVEPOINT memory")
            issue = (_decided(graph, ws, owner, source, sha, raw, closed, not old) if name.startswith(DECISIONS) else
                     _enter(graph, ws, owner, sha, raw, closed, not old))
            if memory and issue:  # until it can be read again, the rules that it gave last hold
                db.execute("ROLLBACK TO memory")
                if old and asked and "Git conflict" not in issue:  # it is told, and the index stays as it was
                    raise ValueError(f"{owner}: {issue}")
                known = db.execute("SELECT 1 FROM nodes WHERE owner=? AND id GLOB 'mem:*'", (owner,)).fetchone()
                if not known and repo == ws.config["knowledge"]:  # nobody read it here before: what its commits say
                    before = earlier(root, name)
                    for data in before or ():
                        if known := extract(graph, ws, owner, path, data, sha) is None:
                            break
                        db.execute("ROLLBACK TO memory")
                    if not known:  # it had no rules if the index was here, saw none in it and no commit has it
                        new = indexed and before is None and UNKNOWN not in (old and old["issue"] or "")
                        unsure[owner] = issue, not new
                _place(graph, owner, repo, path, sha)
            touch(owner)
            db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?)",
                       (owner, repo, name, sha, stamp, info["revision"], issue))
        info["technologies"] = sorted(technologies)
        info.update({"inside": commit} if (commit := around(root)) else {})
        if old_coverage.get(repo, {}).get("revision") != info["revision"]:
            db.execute("UPDATE files SET revision=? WHERE repo=?", (info["revision"], repo))
        if repo == ws.config["knowledge"] and ws.memory.is_dir():
            if not os.access(ws.memory, os.R_OK | os.X_OK):
                raise Told("The folder .atipspec/memory cannot be opened: no permission")
            missing = [p.name for p in ws.memory.glob("*.json") if f"file:{repo}:.atipspec/memory/{p.name}" not in seen]
            known = {normalize("NFC", ref).lower() for ref in seen if missing and "/memory/" in ref}  # as in Git
            missing = [n for n in missing if normalize("NFC", f"file:{repo}:.atipspec/memory/{n}").lower() not in known]
            if missing:
                raise Told(f"Knowledge files ignored or unavailable: {missing}")
    put(db, "links", [limit for limit in limits if limit.endswith("cannot be indexed")])
    for owner, old in previous.items():
        removed[owner] = old["sha"]
        touch(owner)
        former_dependents.update(dependents(owner))
        graph.remove(owner)
        db.execute("DELETE FROM files WHERE id=?", (owner,))
    # What is written in a file that did not change can mean another one now, as when who imports a file was read before that one was there.
    came = [] if at_once and not done else [owner for owner in (*(added.keys() - done.keys()), *removed) if ":.atipspec/" not in owner]
    declared, settings = get(db, "declared"), any(owner.endswith(SETTINGS) and ":.atipspec/" not in owner for owner in (*came, *changed))
    every = not (indexed or at_once) or settings and declared is None
    if settings or declared is None or declared["away"] != graph.modules.away:
        now = {"away": graph.modules.away, **graph.modules.settings()}
        put(db, "declared", now)
        every = every or declared is not None and now != declared
    if every or came:
        for owner in _other(db, graph.modules, None if every else graph.modules.about(came)):
            _, repo, name = owner.split(":", 2)
            source = Path(graph.modules.repos[repo].files[name])
            sha, raw, closed, stamp = _content(source, os.lstat(source))
            touch(owner)
            issue = _enter(graph, ws, owner, sha, raw, closed)
            touch(owner)
            db.execute("UPDATE files SET sha=?,stamp=?,issue=? WHERE id=?", (sha, stamp, issue, owner))
            former_dependents.add(owner)
    gone = any(":.atipspec/memory/" in owner for owner in removed)  # it may be the same one, with another name
    for owner, issue in unread(db).items() if gone else ():  # or as a copy that was made of it before
        if owner.startswith(f"file:{ws.config['knowledge']}:.atipspec/memory/") and UNKNOWN not in issue and not db.execute(
                "SELECT 1 FROM nodes WHERE owner=? AND id GLOB 'mem:*'", (owner,)).fetchone():
            unsure.setdefault(owner, (issue, False))
    for owner, (issue, lost) in unsure.items():
        same = "mem:" + issue.partition("must match its ID ")[2]  # its rules are in the file with its name
        if (lost or gone) and not db.execute("SELECT 1 FROM nodes WHERE id=?", (same,)).fetchone():
            db.execute("UPDATE files SET issue=? WHERE id=?", (f"{issue}. {UNKNOWN}", owner))
    for spec in ws.repos.values():
        for dep in spec.get("depends", []):
            coverage.setdefault(dep, {"status": "unregistered", "dependencies": None})
    # Another version may say something else of the same content: that is worked out again, and no file is read for it.
    inventory_key = digest(canonical({"config": config_hash, "coverage": coverage, "fts": graph.fts, "by": __version__}))
    if get(db, "inventory") == inventory_key and get(db, "snapshot") and not (added or changed or removed):
        if rehashed:
            emit(db, "index.repeated", files=rehashed, confidence="OBSERVED")
        # A query on an unchanged generation needs neither the document bodies nor a graph scan.
        validate_projections(graph, ws)
        return generation({})
    if get(db, "inventory") != inventory_key or not get(db, "snapshot"):
        graph.remove("@workspace")
        for name, spec in ws.repos.items():
            key = "repo:" + name
            graph.node("@workspace", key, "repository", name, scope=key)
            for dep in spec.get("depends", []):
                graph.edge("@workspace", key, "repo:" + dep, "depends", "manifest", config_hash, 0.9)
            for team in spec.get("teams", []):
                # Ownership declared in the workspace manifest.
                if not graph.db.execute("SELECT 1 FROM nodes WHERE id=?", ("team:" + team,)).fetchone():
                    graph.node("@workspace", "team:" + team, "team", team, scope="workspace")
                graph.edge("@workspace", key, "team:" + team, "owned_by", "manifest", config_hash, 0.9)
        put(db, "inventory", inventory_key)
    existing = {row[0] for row in db.execute("SELECT id FROM nodes WHERE kind='directory'")}
    for key in existing - dirs.keys():
        graph.remove(key)
    for key in dirs.keys() - existing:
        repo, folder = dirs[key]
        parent = "repo:" + repo if folder.parent == Path(".") else f"dir:{repo}:{folder.parent.as_posix()}"
        graph.node(key, key, "directory", folder.as_posix(), scope="repo:" + repo)
        graph.edge(key, parent, key, "contains", "filesystem", digest(key.encode()))
    issues = diagnostics(db, ws, coverage, limits)
    partial = [name for name, info in coverage.items() if info["status"] != "present"]
    if partial:
        limits.append("Incomplete repository coverage: " + ", ".join(sorted(partial)))
    tree = hashlib.sha256(canonical({"config": config_hash, "coverage": coverage, "issues": issues}))
    for row in db.execute("SELECT id,sha FROM files ORDER BY id"):
        tree.update(canonical({"id": row[0], "sha": row[1]}))
    snapshot = tree.hexdigest()
    if snapshot != get(db, "snapshot"):
        # Invalidate reverse dependencies transitively. Imports point to stable IDs even across deletions.
        visited = set(added) | set(changed) | set(removed)
        invalidated.update(former_dependents - visited)
        if seen - visited:
            invalidated.update(reached(visited | invalidated) - visited)
        purged = invalidate(
            db,
            touched | invalidated | {"@evidence"},
            all_entries=(
                not indexed
                or old_coverage != coverage
                or get(db, "issues") != issues
                or get(db, "config_hash") != config_hash
            ),
        )
        put(db, "config_hash", config_hash)
        if get(db, "answered_config") != config_hash:
            put(db, "answered_config", None)  # a person left it: to come back to it is another question
        graph.remove("@evidence")
        put(db, "snapshot", snapshot)
        put(db, "coverage", coverage)
        put(db, "issues", issues)
        counts = {"added": len(added), "modified": len(changed), "removed": len(removed)}
        emit(
            db,
            "indexed",
            files=len(seen),
            **counts,
            invalidated=len(invalidated),
            rehashed_unchanged=rehashed,
        )
        if indexed:
            names = sorted(set(added) | set(changed) | set(removed))
            if names:
                emit(
                    db,
                    "file.changed",
                    source="index",
                    confidence="OBSERVED",
                    files=names[:32],
                    count=len(names),
                    **counts,
                )
            if contracts:
                emit(
                    db,
                    "contract.changed",
                    source="index",
                    confidence="OBSERVED",
                    contracts=sorted(contracts)[:32],
                    count=len(contracts),
                )
            emit(
                db,
                "context.invalidated",
                source="index",
                entries=purged,
                dependents=len(invalidated),
                revisions_changed=old_coverage != coverage,
                snapshot=snapshot,
            )
    put(db, "limits", limits)
    candidates = {}
    for key, sha in removed.items():
        candidates.setdefault(sha, []).append(key)
    renames = {candidates[sha].pop(): key for key, sha in added.items() if candidates.get(sha)}
    return generation(renames)
