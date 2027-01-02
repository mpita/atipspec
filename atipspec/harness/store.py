"""Two local databases: a rebuildable index and a persistent operational state.

``index.db`` holds only derived data (files, graph nodes and edges, search, cache,
snapshot metadata) and can be deleted or rebuilt at any time. ``state.db`` holds
what cannot be regenerated from the sources: tasks, sessions, turns, events,
reservations, idempotency receipts, sealed-record registry and approvals. The
state database is attached to every connection as schema ``state``. A commit is
atomic per file: a power loss can leave the index behind, and a refresh repairs it.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager, suppress
from contextvars import ContextVar
from datetime import UTC, datetime
from stat import S_ISREG
from uuid import uuid4

from ..errors import AtipSpecError
from ..trust import date_time, timestamp
from .pieces import update
from .workspace import Workspace, local, require

INDEX = ".atipspec/index.db"
STATE = ".atipspec/state.db"
SIDECARS = ("", "-wal", "-shm", "-journal")

INDEX_VERSION = 4
INDEX_SCHEMA = """
    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE files(id TEXT PRIMARY KEY, repo TEXT, path TEXT, sha TEXT, stamp TEXT, revision TEXT, issue TEXT);
    CREATE UNIQUE INDEX location ON files(repo, path);
    CREATE TABLE nodes(id TEXT PRIMARY KEY, owner TEXT, kind TEXT, state TEXT, scope TEXT,
                       title TEXT, body TEXT, payload TEXT);
    CREATE INDEX owned ON nodes(owner);
    CREATE INDEX by_kind ON nodes(state,kind,scope);
    CREATE TABLE edges(owner TEXT, source TEXT, target TEXT, type TEXT, provenance TEXT,
                       revision TEXT, confidence REAL, verified INTEGER,
                       PRIMARY KEY(owner,source,target,type));
    CREATE INDEX outbound ON edges(source,type,target);
    CREATE INDEX inbound ON edges(target,type,source);
    CREATE TABLE cache(key TEXT PRIMARY KEY, refs TEXT);
"""
# ``{s}`` is the schema prefix of the attached state database.
STATE_MIGRATIONS = (
    """
    CREATE TABLE {s}events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, topic TEXT, metrics TEXT,
                           id TEXT, workspace TEXT, task_id TEXT, execution TEXT, provider TEXT,
                           source TEXT DEFAULT 'engine', confidence TEXT DEFAULT 'UNKNOWN', session TEXT);
    CREATE UNIQUE INDEX {s}event_id ON events(id);
    CREATE INDEX {s}event_time ON events(at);
    CREATE INDEX {s}task_events ON events(task_id,seq);
    CREATE TABLE {s}tasks(id TEXT PRIMARY KEY, execution TEXT UNIQUE, session TEXT, provider TEXT,
                          status TEXT, updated TEXT, version INTEGER, body TEXT);
    CREATE INDEX {s}task_session ON tasks(provider,session,updated);
    CREATE INDEX {s}task_state ON tasks(status,updated);
    CREATE TABLE {s}agents(provider TEXT, session TEXT, task_id TEXT, phase TEXT, updated TEXT, status TEXT,
                           started TEXT, turns INTEGER DEFAULT 0, turn TEXT, delivered TEXT,
                           PRIMARY KEY(provider,session));
    CREATE TABLE {s}turns(id TEXT PRIMARY KEY, provider TEXT, session TEXT, task_id TEXT, started TEXT,
                          ended TEXT, status TEXT, summary TEXT);
    CREATE INDEX {s}session_turns ON turns(provider,session,started);
    CREATE INDEX {s}task_turns ON turns(task_id,started);
    CREATE TABLE {s}reservations(path TEXT PRIMARY KEY, task_id TEXT, sha TEXT);
    CREATE INDEX {s}task_locks ON reservations(task_id);
    CREATE TABLE {s}receipts(key TEXT PRIMARY KEY, result TEXT, at TEXT);
    CREATE TABLE {s}records(id TEXT PRIMARY KEY, kind TEXT, task_id TEXT, at TEXT, result TEXT, path TEXT);
    CREATE INDEX {s}record_kind ON records(kind, at);
    CREATE INDEX {s}record_task ON records(task_id, at);
    CREATE TABLE {s}approvals(id TEXT PRIMARY KEY, task_id TEXT, action TEXT, subject TEXT, approver TEXT,
                              requester TEXT, policy TEXT, created TEXT, expires TEXT, status TEXT, body TEXT);
    CREATE INDEX {s}task_approvals ON approvals(task_id, created);
    """,
    # Approvals are human decisions on a task's action and files (no signatures or digests).
    """
    ALTER TABLE {s}approvals ADD COLUMN files TEXT;
    ALTER TABLE {s}approvals ADD COLUMN decision TEXT;
    ALTER TABLE {s}approvals ADD COLUMN note TEXT;
    """,
    # What happened here and no file tells again. It was in the index, that anybody may delete.
    """
    CREATE TABLE {s}kept(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """,
)
# What the index says of itself. Any other key is kept in the state: whoever adds one and forgets this loses nothing.
DERIVED = ("format", "snapshot", "coverage", "limits", "issues", "inventory", "links", "fts", "config_hash", "recent_queries", "filling")
COPIES = ".atipspec/state/copies"  # of the state, made before a change of its schema
RESTORING = 10  # seconds that it waits for another session


class Told(AtipSpecError):
    """Its text names no path: the client can read it."""


class Busy(Told):
    """Another command has the database now: to try again is enough, and a person has nothing to do."""


class CorruptIndex(AtipSpecError):
    """Only explicit rebuilds may set a damaged local index aside."""

    def __init__(self):
        super().__init__("Damaged index. Close clients and run atipspec index --rebuild "
                         "to preserve the damaged files and regenerate it. Tasks and evidence are kept.")


class CorruptState(AtipSpecError):
    """Operational state is not regenerable. Never move it aside automatically."""


DAMAGED_STATE = ("Damaged operational state (.atipspec/state.db). It is never rebuilt automatically. A person sees the copies there "
                 "are, and puts one back, with: atipspec workspace restore")


def _paths(ws: Workspace, name: str):
    return [local(ws.root, name + suffix) for suffix in SIDECARS]


def preserve_corrupt_index(ws: Workspace, why="damaged"):
    """Move only the derived index aside. The state database is never touched."""
    target = local(ws.root, f".atipspec/tmp/{why}-index-" + uuid4().hex)
    target.mkdir(parents=True)
    for path in _paths(ws, INDEX):
        if path.is_file():
            path.rename(target / path.name)
    return target.relative_to(ws.root).as_posix()


def _read_only(path):
    """A read-only SQLite URI that is valid for any absolute path, Windows drive letters included."""
    return path.resolve().as_uri() + "?mode=ro"


def pending_migration(ws: Workspace):
    """Read-only: the change of the state that the next connection would make, or None."""
    path = local(ws.root, STATE)
    if not path.is_file():
        return None
    try:
        with closing(sqlite3.connect(_read_only(path), uri=True, timeout=5)) as probe:
            version = probe.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.DatabaseError:
        return None  # said by damaged()
    return {"schema": version, "target": len(STATE_MIGRATIONS), "copy": COPIES + "/"} if 0 < version < len(STATE_MIGRATIONS) else None


def damaged(ws: Workspace) -> list[str]:
    """Name the database files whose pages fail an integrity check (read-only)."""
    result = []
    for name in (INDEX, STATE):
        path = local(ws.root, name)
        if not path.is_file():
            continue
        result.append(name)
        # Closed explicitly even when the check fails: on Windows an open handle stops the
        # damaged file from being moved aside by index --rebuild.
        with suppress(sqlite3.DatabaseError), closing(sqlite3.connect(_read_only(path), uri=True, timeout=5)) as probe:
            if probe.execute("PRAGMA quick_check").fetchone()[0] == "ok":
                result.remove(name)
    return result


_created: ContextVar[list | None] = ContextVar("created_files", default=None)


def created(path):
    """Register a file published inside the current transaction: rolling back removes it as well,
    so a failed operation leaves no sealed record that the database does not know."""
    files = _created.get()
    if files is not None:
        files.append(path)


def _discard(files, keep=0):
    while len(files) > keep:
        files.pop().unlink(missing_ok=True)


@contextmanager
def transaction(db, *, write=False):
    if db.in_transaction:
        # A verification may refresh the projection while a coordinator owns the writer.
        point = "sp_" + uuid4().hex
        files = _created.get()
        known = len(files) if files is not None else 0
        db.execute(f"SAVEPOINT {point}")
        try:
            yield
        except BaseException:
            db.execute(f"ROLLBACK TO {point}")
            if files is not None:
                _discard(files, known)
            raise
        finally:
            db.execute(f"RELEASE {point}")
        return
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    files = []
    token = _created.set(files)
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        _discard(files)
        raise
    finally:
        _created.reset(token)


def _table(key):
    return "main.meta" if key in DERIVED else "state.kept"


def get(db, key, default=None):
    row = db.execute(f"SELECT value FROM {_table(key)} WHERE key=?", (key,)).fetchone()
    try:
        return json.loads(row[0]) if row else default
    except (TypeError, ValueError):
        raise CorruptIndex from None


def put(db, key, value):
    db.execute(f"INSERT INTO {_table(key)} VALUES (?,?) ON CONFLICT DO UPDATE SET value=excluded.value "
               "WHERE value!=excluded.value", (key, json.dumps(value, sort_keys=True)))


def fts_available(db):
    try:
        db.execute("CREATE VIRTUAL TABLE temp.test_fts USING fts5(body)")
        db.execute("DROP TABLE temp.test_fts")
        return True
    except sqlite3.OperationalError as exc:
        if "no such module" not in str(exc):
            raise
        return False


def _script(db, sql: str):
    for statement in sql.split(";"):
        if statement.strip():
            db.execute(statement)


def _tables(db, schema):
    return {row[0] for row in db.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table'")}


def migrate_state(db):
    version = db.execute("PRAGMA state.user_version").fetchone()[0]
    if version > len(STATE_MIGRATIONS):
        raise Told("A later AtipSpec already worked here, and this one cannot read its tasks. A person updates it (" + update() + ") "
                   "or, with the later one, puts back the copy that it made before: atipspec workspace restore")
    if not version:
        require(not _tables(db, "state"), "Refusing to overwrite an unrecognized state database")
    for step in STATE_MIGRATIONS[version:]:
        _script(db, step.format(s="state."))
    db.execute(f"PRAGMA state.user_version={len(STATE_MIGRATIONS)}")


def migrate(db):
    """Bring the derived index to the current schema, moving legacy operational rows out of it."""
    version = db.execute("PRAGMA main.user_version").fetchone()[0]
    if not version:
        require(not _tables(db, "main"), "Refusing to overwrite an unrecognized database")
        _script(db, INDEX_SCHEMA)
    db.execute(f"PRAGMA main.user_version={INDEX_VERSION}")
    if fts_available(db):
        if not get(db, "fts"):
            db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS main.search USING fts5(id,title,body)")
            db.execute("DELETE FROM main.search")
            db.execute("INSERT INTO main.search(rowid,id,title,body) SELECT rowid,id,title,body FROM main.nodes")
            put(db, "fts", True)
    elif get(db, "fts") is not False:
        put(db, "fts", False)


OTHERS = f"key NOT IN ({','.join(repr(key) for key in DERIVED)})"


def _update(ws, db):
    """Bring both databases to the schema of this version. One process does it and the others wait; whoever is stopped half
    way leaves what there was, and a copy of it."""
    with transaction(db, write=True):
        version = db.execute("PRAGMA state.user_version").fetchone()[0]
        if 0 < version < len(STATE_MIGRATIONS):
            copy_state(ws)
        migrate_state(db)
        migrate(db)
        db.execute(f"INSERT OR IGNORE INTO state.kept SELECT key,value FROM main.meta WHERE {OTHERS}")
    # Each file is committed on its own: what was moved goes only once it is in the other one for sure.
    with transaction(db, write=True):
        db.execute(f"DELETE FROM main.meta WHERE {OTHERS}")


def _counts(db):
    """{table: rows} of a database that is whole, or an error."""
    require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "it is damaged")
    names = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*'")]
    return {name: db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0] for name in names}


def copy_state(ws: Workspace, why="before-update"):
    """A copy of the state as it is committed now, checked against it. Nothing goes on without one."""
    if STATE in damaged(ws):
        raise CorruptState(DAMAGED_STATE)
    folder = local(ws.root, COPIES)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{why}-{uuid4().hex[:6]}.db"
    try:
        with closing(sqlite3.connect(_read_only(local(ws.root, STATE)), uri=True, timeout=5)) as there, \
                closing(sqlite3.connect(target)) as copy:
            if os.name == "posix":
                os.chmod(target, 0o600)
            there.execute("BEGIN")  # what is compared is what was copied, whatever another session writes meanwhile
            there.execute("SELECT count(*) FROM sqlite_master").fetchone()
            there.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")  # one file, whole
            require(_counts(copy) == _counts(there), "it is not the same")
    except (sqlite3.Error, OSError, AtipSpecError) as exc:
        with suppress(OSError):
            target.unlink(missing_ok=True)
        raise Told(f"AtipSpec keeps its tasks and decisions in a file that this version has to update, and no copy of it can be made "
                   f"first ({exc}). Nothing was changed. Free some space in .atipspec/state and try again.") from exc
    return target


def copies(ws: Workspace):
    """The copies of the state, the latest first: {copy, made, schema, tasks} or why it cannot be read."""
    found = []
    for path in sorted(local(ws.root, COPIES).glob("*.db"), reverse=True):
        item = {"copy": path.name, "made": datetime.fromtimestamp(path.stat().st_mtime, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
        try:
            with closing(sqlite3.connect(_read_only(path), uri=True, timeout=5)) as db:
                item |= {"tasks": _counts(db)["tasks"], "schema": db.execute("PRAGMA user_version").fetchone()[0]}
        except (sqlite3.Error, AtipSpecError, KeyError) as exc:
            item["unreadable"] = clean_text(str(exc))
        found.append(item)
    return found


def restore_state(ws: Workspace, name):
    """Put a copy in the place of the state. What was there is copied first, or set aside if it cannot be read. It is written
    inside the same file and in one transaction: a session that is working sees the one or the other, never a half."""
    require(re.fullmatch(r"[\w.-]+\.db", name or ""), "Say which copy: atipspec workspace restore lists them")
    source = local(ws.root, f"{COPIES}/{name}")
    require(source.is_file(), f"There is no copy {name}: atipspec workspace restore lists them")
    with closing(sqlite3.connect(_read_only(source), uri=True, timeout=5)) as copy:
        try:
            counts, schema = _counts(copy), copy.execute("PRAGMA user_version").fetchone()[0]
            require("tasks" in counts and 0 < schema, "it holds no tasks")
        except (sqlite3.Error, AtipSpecError) as exc:
            raise AtipSpecError(f"The copy {name} cannot be used: {exc}. Nothing was changed") from exc
        require(schema <= len(STATE_MIGRATIONS), f"The copy {name} is of a newer AtipSpec: update it first. Nothing was changed")
        state, aside = local(ws.root, STATE), None
        if state.is_file() and STATE in damaged(ws):
            aside = local(ws.root, ".atipspec/tmp/damaged-state-" + uuid4().hex)
            aside.mkdir(parents=True)
            for path in _paths(ws, STATE):
                if path.is_file():
                    path.rename(aside / path.name)
        busy = "Another session of AtipSpec is working: close it and try again. Nothing was changed"
        until = time.monotonic() + RESTORING

        def waited(status, *_):  # the copy waits for ever by itself
            require(status not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or time.monotonic() < until, busy)

        kept = []
        try:
            with closing(sqlite3.connect(state, timeout=5)) as there:
                if state.stat().st_size:
                    kept = there.execute("SELECT key,value FROM kept").fetchall() if "kept" in _counts(there) else []
                    for _ in range(5):  # what a session writes while it is copied would be in none of the two
                        before = there.execute("PRAGMA data_version").fetchone()[0]
                        aside = copy_state(ws, "before-restore")
                        if there.execute("PRAGMA data_version").fetchone()[0] == before:
                            break
                    else:
                        raise AtipSpecError(busy)
                copy.backup(there, pages=-1, progress=waited)
                require(_counts(there) == counts, "The state is not the copy. Try again")
        except sqlite3.OperationalError as exc:
            raise AtipSpecError(busy) from exc
        if "kept" not in counts and kept and local(ws.root, INDEX).is_file():
            # That schema had it in the index: the version that wrote it finds it there, and so does this one.
            with suppress(sqlite3.Error), closing(sqlite3.connect(local(ws.root, INDEX), timeout=5)) as index, index:
                index.executemany("INSERT OR IGNORE INTO meta VALUES(?,?)", kept)
    _private(ws)
    return {"restored": name, "schema": schema, "tasks": counts["tasks"], "before": aside and aside.relative_to(ws.root).as_posix()}


def _safe(ws: Workspace):
    for name in (INDEX, STATE):
        for target in _paths(ws, name):
            try:
                found = target.stat()  # asked once: when another session closes the database, its sidecars go at any moment
            except FileNotFoundError:
                continue
            except NotADirectoryError:
                raise AtipSpecError("Unsafe database path") from None
            # A file that is being deleted has no name left. More than one is a link to it from another place.
            require(S_ISREG(found.st_mode) and found.st_nlink <= 1, "Unsafe database path")


def _current(db):
    return (
        db.execute("PRAGMA main.user_version").fetchone()[0] == INDEX_VERSION
        and db.execute("PRAGMA state.user_version").fetchone()[0] == len(STATE_MIGRATIONS)
        and get(db, "fts") == fts_available(db)
    )


def _private(ws: Workspace):
    """Operational state (the first line of prompts, decisions, events) is readable by its owner only."""
    if os.name != "posix":
        return
    for name in (INDEX, STATE):
        for path in _paths(ws, name):
            with suppress(FileNotFoundError):  # another session closed the database
                if path.stat().st_mode & 0o077:
                    os.chmod(path, 0o600)
    for folder in (".atipspec/state", ".atipspec/tmp"):
        path = local(ws.root, folder)
        if path.is_dir() and path.stat().st_mode & 0o077:
            os.chmod(path, 0o700)


def _open(ws: Workspace):
    db = sqlite3.connect(local(ws.root, INDEX), timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    return db


@contextmanager
def connect(ws: Workspace):
    _safe(ws)
    try:
        db = _open(ws)
    except sqlite3.Error as exc:
        raise AtipSpecError(f"The folder .atipspec cannot be written ({exc})") from exc
    try:
        if (version := db.execute("PRAGMA user_version").fetchone()[0]) not in (0, INDEX_VERSION):
            db.close()
            if version < INDEX_VERSION:  # of a development build, that was never published: it may hold tasks, so it is kept whole
                preserve_corrupt_index(ws, "earlier")
            else:  # a later version made it, and somebody went back: it is made again, and nothing else is in it
                try:
                    for path in _paths(ws, INDEX):
                        path.unlink(missing_ok=True)
                except PermissionError as exc:  # in Windows, while another session has it open
                    raise Busy("A session of a later AtipSpec is open here. Close it, and try again") from exc
            db = _open(ws)
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("ATTACH DATABASE ? AS state", (str(local(ws.root, STATE)),))
        db.execute("PRAGMA main.journal_mode=WAL")
        db.execute("PRAGMA state.journal_mode=WAL")
        _private(ws)
        if not _current(db):
            _update(ws, db)
        with event_scope(
            workspace=ws.config["id"],
            retention=ws.config.get("retention", 1000),
            idle_seconds=ws.config.get("idle_seconds", 120),
            budgets=ws.config.get("budgets", {}),
        ):
            yield db
    except sqlite3.Error as exc:
        if getattr(exc, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            db.close()
            broken = damaged(ws)
            if STATE in broken:
                raise CorruptState(DAMAGED_STATE) from exc
            raise CorruptIndex from exc
        if getattr(exc, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise Busy("AtipSpec is busy with another command, try again.") from exc
        raise AtipSpecError(
            f"Local index: {exc}. Retry if busy. For corruption run atipspec doctor, "
            "then atipspec index --rebuild."
        ) from exc
    finally:
        db.close()


_context: ContextVar[dict] = ContextVar("event_scope")
HIDDEN = r"(?!\[(?:\d+ characters hidden|redacted)\])"
SECRET = re.compile(
    r"(?i)(?:(?<![\w-])(?=[\w-]*?(?:password|passwd|secret|api[-_]?key|access[-_]?key|token|authorization|credential))"
    rf"[\w-]++\s*[:=]\s*{HIDDEN}"
    rf"(?:bearer\s+)?{HIDDEN}\S+|\bbearer\s+{HIDDEN}\S+|(?:sk-|ghp_|github_pat_|AKIA|AIza)[\w.-]{{8,}}|"
    rf"(?<!\w)\w+://[^\s/]+:{HIDDEN}[^\s/]+@|"
    r"-----BEGIN [^\n]*?PRIVATE KEY-----.*?(?:-----END [^\n]*?PRIVATE KEY-----|\Z))",
    re.DOTALL,
)
# In a command each pattern takes the secret (`v`) and nothing that a shell reads as more of the line: what a
# person approves is everything but the secret.
_SECRET_NAME = r"(?:password|passwd|passphrase|secret|api[-_]?key|access[-_]?key|private[-_]?key|token|credential|(?<![a-z])pass(?![a-z])|_pwd(?![a-z]))"
_BARE = r"""[^\s;|&<>()`'"$\\\[{},]"""
_VALUE = rf"""{HIDDEN}(?:'(?P<q>[^']+)'|"(?P<d>[^"$`\\]+)"|(?P<v>{_BARE}+))"""
_REST = r"[^;|&\n]{0,400}?"  # more of the same command
COMMAND_SECRETS = [re.compile(pattern, re.IGNORECASE if flags else 0) for pattern, flags in (
    # A short word that could be the path of a program stays.
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:\s|\\n)*(?P<v>(?:(?:[A-Za-z0-9+=][A-Za-z0-9+/=]{39}|/[A-Za-z0-9+/=]{59})[A-Za-z0-9+/=]*"
     r"(?:\s|\\n)+)*(?:[A-Za-z0-9+=][A-Za-z0-9+/=]*(?=(?:\s|\\n)*-----END))?)", 0),
    # `NAME= command` runs the command: a value starts right after the sign.
    (rf"(?<![\w-])(?=[\w-]*{_SECRET_NAME}(?!s\b))(?P<name>[\w-]++)[\"']?(?:\s*:\s*|=|\s*=\s*(?=[\"']))" + _VALUE, 1),
    # JSON inside double quotes.
    (rf"\\\"[\w-]*{_SECRET_NAME}[\w-]*\\\"\s*:\s*\\\"{HIDDEN}(?P<v>[^\"\\$`]+)\\\"", 1),
    (rf"\bgh\s+secret\s+set\b{_REST}\s(?:-b|--body)[\s=]*" + _VALUE, 0),
    (r"(?<![\w-])(?P<v>eyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]*)?)", 0),
    (rf"(?<![\w-])--?[\w-]*{_SECRET_NAME}\s+(?!-)" + _VALUE, 1),
    (rf"\bauthorization[\"']?(?:\s*:\s*|=)[\"']?(?:(?:bearer|basic|token|digest)\s+)?{HIDDEN}(?P<v>{_BARE}+)", 1),
    (rf"\bbearer\s+{HIDDEN}(?P<v>{_BARE}+)", 1),
    (r"(?<![\w-])(?P<v>(?:sk-|gh[op]_|github_pat_|glpat-|xox[a-z]-|AKIA|AIza|[sr]k_(?:live|test)_|whsec_)[\w.-]{8,})", 0),
    (rf"(?<!\w)\w+://[^\s/:@]*:{HIDDEN}(?P<v>[^\s/@;|&<>()`'\"$\\]+)@", 0),
    (rf"\b(?:mysql\w*|mariadb[\w-]*)\b{_REST}\s-p" + _VALUE, 0),
    (rf"\b(?:sshpass|(?:docker|podman|buildah|helm|skopeo|oras)\s{_REST}\blogin)\b{_REST}\s-p\s*" + _VALUE, 0),
    (rf"\bredis-cli\b{_REST}\s-a\s*" + _VALUE, 0),
    (rf"\bcurl\b{_REST}\s(?:-\w*u|--user|--proxy-user)[\s=]*[\"']?[^\s:;|&\"'$`]+:{HIDDEN}(?P<v>{_BARE}+)", 0),
)]
SYNTAX = re.compile(r"[;|&<>()`\n]")


def _quote_opens(line, at):
    """Whether the quote at this place opens a text. After a substitution or a document it is not certain."""
    before, quote = line[:at], ""
    if re.search(r"\$\(|`|<<|\$'|#", before):
        return False
    for match in re.finditer(r"\\.|['\"]", before, re.DOTALL):
        if not quote and match[0] in "'\"":
            quote = match[0]
        elif match[0] == quote or (quote == "'" and match[0] == "\\'"):
            quote = ""
    return not quote


def _hide(value: str, mark, *, prose=False):
    """``value`` with ``mark(secret)`` in the place of each secret that a command gives. ``prose``: it is a text that nobody
    runs, so nothing in it has to be shown because a shell could read it as more of the line."""
    for pattern in COMMAND_SECRETS:
        def replaced(match, line=value):
            found = match.groupdict()
            group = next((g for g in ("v", "q", "d") if found.get(g)), None)
            if not group:
                return match[0]
            if prose:
                pass
            elif group in "qd" and SYNTAX.search(match[group]) and not _quote_opens(line, match.start(group) - 1):
                return match[0]  # the quote may end a text, and what follows be more of the line
            elif re.search(r"[\s$]", match[group]) and found.get("name") and re.search(
                    (r"" if SYNTAX.search(match[group]) else
                     r"(?:(?:^|[;&|(\n`])\s*|\beval\b[^;|&\n]*|sh\s+-\w*c\b[^;|&\n]*|<<<\s*)[\"']*")
                    + rf"\$\{{?{re.escape(found['name'])}\b", line):
                return match[0]  # it is used later in the line and may run: it is code, whatever its name
            start, end = (n - match.start() for n in match.span(group))
            return match[0][:start] + mark(match[group]) + match[0][end:]

        value = pattern.sub(replaced, value)
    return value


def printable(value: str, limit=None):
    return (value if value.isprintable() else "".join(c if c.isprintable() else " " for c in value))[:limit]


def clean_text(value: str, limit=320):
    """Bound untrusted text and remove control characters before terminal or log output."""
    return printable(_redacted(value), limit)


def _redacted(value):
    return _hide(SECRET.sub("[redacted]", value), lambda _: "[redacted]", prose=True)


def clean_command(value: str):
    """A command line for a person who decides on it: without its secrets, saying how much is hidden, and
    with nothing pushed out of sight by spaces."""
    text = _hide(value, lambda secret: f"[{len(secret)} characters hidden]")
    text = printable(re.sub(r"\r?\n", " ⏎ ", text))
    return re.sub(r" {20,}", lambda m: f" [{len(m[0])} spaces] ", text).strip()


def bounded_command(value: str, limit):
    text = clean_command(value[:8 * limit])  # far beyond what is kept
    return text if len(text) <= limit else text[:limit] + f" [… cut at {limit} characters; ask the person for the rest]"


# What comes before a command in every view: see approvals.brief and render.approved.
RUNNING = " by running: "


def view_line(line: str, limit):
    """A line of a view. The command in it was cleaned when it was stored, and stays as it is."""
    head, mark, command = line.partition(RUNNING)
    return (clean_text(head, limit) + mark + printable(command))[:limit]


# What is kept of one request: enough for its requirements to survive a handoff.
REQUEST_LIMIT = 2000
TITLE_LIMIT = 160


def bounded(value: str, limit=REQUEST_LIMIT):
    """Redacted text that says so when it was cut, so nobody takes a part for the whole."""
    text = clean_text(value, limit + 1)
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + f" [… cut at {limit} characters; ask the person for the rest]"


WHOLE_REQUEST = 12_000
LINE = " ⏎ "  # a line end while the text is cleaned, which has to see it whole: a secret may take several lines


def whole_request(value: str, limit=WHOLE_REQUEST):
    """What a person asked for, redacted and with its lines: a list of things to do is all of them, and not its first line."""
    value = _redacted(value)  # with its own line ends: a secret can be on the line after its name
    lines = [" ".join(line.split()) if not line[:1].isspace() else line.rstrip() for line in value.strip().splitlines()]
    return re.sub(r"\n{3,}", "\n\n", bounded(LINE.join(lines), limit).replace(LINE, "\n"))


def title(value: str, limit=TITLE_LIMIT):
    """A short form for lists and policy, visibly cut at a word."""
    text = clean_text(value, limit + 1)
    if len(text) <= limit:
        return text
    head = text[:limit - 1]
    return (head[: head.rfind(" ")] if " " in head[limit // 2:] else head).rstrip(" ,;:.") + "…"


def headline(request):
    """The objective of a task: the short form of the first line of a stored request, without the notes about its limits."""
    return title(re.sub(r" \[(?:\+\d+ more line|… cut at )[^\]]*\]", "", request).split("\n")[0])


def safe_metrics(data):
    if isinstance(data, dict):
        return {
            k: safe_metrics(v)
            for k, v in data.items()
            if not re.search(
                r"(?i)password|secret|api.?key|auth.?token|access.?token|credential|prompt|conversation|"
                r"^token$|^command$|^input$|^output$|^goal$|^text$|^body$|^authorization$",
                k,
            )
        }
    if isinstance(data, (tuple, list)):
        return [safe_metrics(x) for x in data[:50]]
    return clean_text(data) if isinstance(data, str) else data


@contextmanager
def event_scope(**values):
    token = _context.set({**_context.get({}), **{k: v for k, v in values.items() if v is not None}})
    try:
        yield
    finally:
        _context.reset(token)


def emit(
    db,
    topic: str,
    *,
    event_id=None,
    at=None,
    source=None,
    confidence="CONFIRMED",
    task_id=None,
    execution=None,
    provider=None,
    **metrics,
):
    """Sequence is arrival order. A late observation retains its original timestamp."""
    require(confidence in ("CONFIRMED", "OBSERVED", "INFERRED", "UNKNOWN"), "Unknown event confidence")
    info = _context.get({})
    at = date_time(at).astimezone(UTC).isoformat().replace("+00:00", "Z") if at else timestamp()
    key = event_id or uuid4().hex
    require(isinstance(key, str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,160}", key), "Invalid event ID")
    values = (
        key,
        info.get("workspace"),
        task_id or info.get("task_id"),
        execution or info.get("execution"),
        provider or info.get("provider"),
        source or info.get("source", "engine"),
        confidence,
    )
    with transaction(db, write=True):
        if event_id and db.execute("SELECT 1 FROM events WHERE id=?", (key,)).fetchone():
            return None
        latest = db.execute("SELECT max(at) FROM events").fetchone()[0]
        if latest and date_time(at) < date_time(latest):
            metrics["late"] = True
        if topic in ("approval.requested", "action.denied") and "hook_start" in info:
            metrics["decision_ms"] = round((time.perf_counter() - info["hook_start"]) * 1000, 3)
        session = metrics.get("session") if isinstance(metrics.get("session"), str) else info.get("session")
        cursor = db.execute(
            """INSERT INTO events(at,topic,metrics,id,workspace,task_id,execution,provider,source,confidence,session)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (at, topic, json.dumps(safe_metrics(metrics), sort_keys=True), *values, session),
        )
        db.execute("DELETE FROM events WHERE seq<=?", (cursor.lastrowid - info.get("retention", 1000),))
    return key


def metrics_of(row):
    try:
        return {**json.loads(row["metrics"])}
    except (TypeError, ValueError):
        return {"unreadable": True}


def events(db, after=None, limit=50, task_id=None):
    """Events in arrival order: those that follow a cursor, or the latest ones without a cursor."""
    require(
        (after is None or (type(after) is int and after >= 0)) and type(limit) is int and 1 <= limit <= 10000,
        "Invalid event cursor or limit",
    )
    where = "seq>?" if task_id is None else "seq>? AND task_id=?"
    args = (after or 0, limit) if task_id is None else (after or 0, task_id, limit)
    source = f"SELECT * FROM events WHERE {where} ORDER BY seq {'DESC' if after is None else 'ASC'} LIMIT ?"
    return [
        {
            **dict(row),
            "metrics": metrics_of(row),
            "workspace": row["workspace"] or _context.get({}).get("workspace"),
        }
        for row in db.execute(f"SELECT * FROM ({source}) ORDER BY seq", args)
    ]


def records(db, sql, *args):
    return [dict(row) for row in db.execute(sql, args)]


def elapsed(since):
    return max(0, round((datetime.now(UTC) - date_time(since)).total_seconds(), 3))


def agents(db):
    result = []
    for row in db.execute("SELECT *,(julianday('now')-julianday(updated))*86400 AS idle FROM agents ORDER BY updated DESC LIMIT 250"):
        item = dict(row)
        idle = item.pop("idle")
        if item["status"] == "active" and (idle is None or idle > _context.get({}).get("idle_seconds", 120)):
            item["status"] = "unknown"
        result.append(item)
    return result


def legacy_rejection(task):
    """Earlier versions recorded a person's rejection only inside the reason text."""
    for part in str(task.get("reason") or "").split(" | "):
        if part.startswith("rejected: "):
            task.setdefault("rejected", part)
    return task


def ask_with(task):
    """The command that asks the person of this task. Codex remembers the answer that it got for a command, and each spelling is
    another one: that task keeps how much of its ID the next has to say. Where a person decides in the chat, how it is asked there."""
    if task.get("chat") and not task.get("ask_with"):
        from . import chat
        from .specs import asks_for, pending

        question = task.get("approval") or {}
        waits = chat.kind(question) if question.get("status") == "pending" else ("beside" if task.get("beside") else asks_for(task)) if pending(task) else None
        if waits:
            return f"in the chat, ending with: {chat.asks(waits, task['chat'])}"
    return task.get("ask_with") or f"atipspec approve {task['id'][:task.get('_spelled') or 12]}"


def public_task(row):
    from .naming import name
    from .specs import stage, waits

    task = legacy_rejection(json.loads(row["body"]))
    task.setdefault("turns", 0)
    if task["status"] in ("created", "ready", "in_progress"):
        task["usage"]["seconds"] = round(
            task.get("_prior_seconds", 0) + elapsed(task.get("_started", task["created"])), 3
        )
    if task["status"] in ("completed", "cancelled"):
        # What was left belongs to its checkpoints, that keep it. Nothing waits in work that ended.
        task.update(pending=[], pending_declared=False)
    if not task.get("title"):
        task["title"], task["title_from"] = name(task)
    return {**{k: v for k, v in task.items() if not k.startswith("_")}, "stage": stage(task), "unagreed": waits(task), "ask_with": ask_with(task)}


UNREADABLE = "This task could not be read"
UNKNOWN = "Its rules are not known: until it is corrected, a person decides on every change"


def listed(row):
    """A task for the views that show them all: one that cannot be read says so and hides no other."""
    try:
        task = public_task(row)
        return {**{k: task[k] for k in ("id", "goal", "created", "updated", "phase", "risk", "mode", "files")}, **task, "usage": {**task["usage"]}}
    except Exception:  # noqa: BLE001 - whatever is wrong in its record
        from .specs import stage

        return {**{k: row[k] for k in ("id", "execution", "session", "provider", "status", "updated")}, "created": row["updated"],
                "goal": UNREADABLE, "title": UNREADABLE, "phase": "unknown", "risk": "UNKNOWN", "mode": "unknown", "files": [], "turns": 0, "usage": {},
                "stage": stage({"status": row["status"]}), "unreadable": True}


def unread(db):
    """The files that could not be analysed, and why. Each one matters only to who changes it."""
    return dict(tuple(row) for row in db.execute("SELECT id,issue FROM files WHERE issue IS NOT NULL ORDER BY id"))


def conflicts(db):
    """What the records of the workspace say that cannot be true at once, or do not let read, whatever is being done."""
    alone = {f"{path}: {why}" for path, why in unread(db).items() if ":.atipspec/memory/" not in path}
    return [issue for issue in get(db, "issues", []) if issue not in alone]


def unseen(db, files):
    """What the index could not see, if it is in one of these files or in a repository that they are in or depend on."""
    named = {n for f in files for n in (f.split(":", 2)[2], "mem:" + f.rpartition("/")[2].removesuffix(".json"))}
    for repo in {f.split(":")[1] for f in files}:
        named.update((repo, *(((get(db, "coverage") or {}).get(repo) or {}).get("dependencies") or ())))
    # What each one says that it is about: a document, who cites one that is here, or repositories. Any other is of all.
    about = re.compile(r"(?:file:[^:]+:|mem:[^:]+: )([^:]+): |Not verified \(\S+ is present here\).* e\.g\. (.+)|"
                       r"Not verified \((\S+) is |Incomplete repository coverage: (.+)")
    said = [(limit, about.match(limit)) for limit in get(db, "limits", [])]
    return [limit for limit, of in said if not of or not named.isdisjoint(of[of.lastindex].split(", "))]


def tasks(db, *, status=None, limit=250):
    """The most recently updated tasks; ``limit=None`` gives every one (the CLI's own answers)."""
    require(limit is None or (type(limit) is int and 1 <= limit <= 10000), "Invalid task limit")
    limit = -1 if limit is None else limit  # SQLite: no limit
    return [public_task(row) for row in db.execute(
        "SELECT body FROM tasks WHERE status=coalesce(?,status) ORDER BY updated DESC LIMIT ?", (status or None, limit))]


def monitor(db, *, limit=250):
    counts = {row[0]: row[1] for row in db.execute("SELECT kind, count(*) FROM nodes GROUP BY kind")}
    info = _context.get({})
    visible = [listed(row) for row in db.execute("SELECT * FROM tasks ORDER BY updated DESC LIMIT ?", (-1 if limit is None else limit,))]
    usage = {"limits": info.get("budgets", {})}
    for key in ("tools", "retries", "delegations", "estimated_tokens", "seconds", "tokens", "cost"):
        values = [task["usage"][key] for task in visible if task["usage"].get(key) is not None]
        usage[key] = sum(values) if values or key not in {"tokens", "cost"} else None
    sequence = db.execute("SELECT coalesce(max(seq),0) FROM events").fetchone()[0]
    from .usage import accounting

    usage["context"] = accounting(db)
    return {
        "workspace": info.get("workspace"),
        "snapshot": get(db, "snapshot"),
        "repositories": get(db, "coverage", {}),
        "limits": get(db, "limits", []),
        "nodes": counts,
        "fts5": get(db, "fts"),
        "files": db.execute("SELECT count(*) FROM files").fetchone()[0],
        "relations": db.execute("SELECT count(*) FROM edges").fetchone()[0],
        "issues": get(db, "issues", []),
        "recent": list(reversed(events(db, max(0, sequence - 12)))),
        "sequence": sequence,
        "tasks": visible,
        "agents": agents(db),
        "usage": usage,
        "idle_seconds": info.get("idle_seconds", 120),
        **{f"{name}_bytes": db.execute(f"PRAGMA {file}.page_size").fetchone()[0] * db.execute(f"PRAGMA {file}.page_count").fetchone()[0]
           for name, file in (("database", "main"), ("state", "state"))},
        "records": records(
            db, "SELECT id,kind,task_id,at,result FROM records WHERE kind='evidence' ORDER BY at DESC LIMIT 50"),
        "approvals": records(
            db, """SELECT id,task_id,action,decision,approver,requester,created,status,note FROM approvals
                   ORDER BY created DESC,rowid DESC LIMIT 50"""),
    }
