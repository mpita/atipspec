"""Versioned workspace configuration, confined I/O and local discovery."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import time
import copy
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from uuid import uuid4

from .. import __version__
from ..errors import AtipSpecError
from ..gitrepo import conflict
from ..trust import read_regular
from . import pieces

MANIFEST = ".atipspec/workspace.json"
# Personal and machine-specific: where each repository lives here and personal preferences. Never
# versioned (listed in .atipspec/.gitignore).
LOCAL = ".atipspec/local.json"
HALF = ".atipspec-half-"  # how the name of a file that is not whole yet starts
# The team configuration published in the knowledge repository, so a multi-repository workspace can
# version it in Git. A local.json "shared" entry points at the checkout that holds it.
SHARED = ".atipspec/workspace.shared.json"
# Team values a person may only tighten from local.json (lower is stricter for all of them).
PREFERENCES = {"tokens": 3000, "retention": 1000, "idle_seconds": 120, "evidence_days": 90}
TECH = {
    "pyproject.toml": "Python",
    "requirements.txt": "Python",
    "package.json": "JavaScript",
    "tsconfig.json": "TypeScript",
    "Cargo.toml": "Rust",
    "go.mod": "Go",
    "pom.xml": "Java",
    "Dockerfile": "Docker",
    "build.gradle": "JVM",
    "Gemfile": "Ruby",
    "composer.json": "PHP",
}
LANGUAGES = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".rs": "Rust",
    ".go": "Go",
    ".java": "Java",
    ".kt": "Kotlin",
    ".cs": "C#",
    ".tf": "Terraform",
    ".sql": "SQL",
    ".swift": "Swift",
    ".css": "CSS",
    ".html": "HTML",
}
SKIP = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    "target",
    "site",
    "vendor",
    ".cache",
    ".tox",
    "coverage",
    ".next",
    ".idea",
    ".vscode",
}
RANKS = ("LOW", "MODERATE", "HIGH", "CRITICAL", "FORBIDDEN")
# Local-only files: derived index, operational state, sealed records and scratch space.
IGNORED = (b"tmp/", b"/index.db", b"/index.db-*", b"state/", b"/state.db", b"/state.db-*", b"/local.json")


def require(ok, message: str):
    if not ok:
        raise AtipSpecError(message)


def identifier(value) -> str:
    require(
        isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}", value),
        f"Invalid identifier {value!r}",
    )
    return value


def strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def decode(raw: str | bytes) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON key {key}")
            result[key] = value
        return result

    data = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(data, dict), "Expected a JSON object")
    return data


def relative(value: str) -> Path:
    require(
        isinstance(value, str)
        and value
        and not PureWindowsPath(value).anchor
        and "\\" not in value
        and ":" not in value
        and "\0" not in value
        and ".." not in Path(value).parts
        and ".git" not in Path(value).parts
        and Path(value).as_posix() == value,
        f"Unsafe or non-canonical path {value!r}",
    )
    return Path(value)


def local(root: Path, value: str) -> Path:
    path = root
    for part in relative(value).parts:
        path /= part
        require(not path.is_symlink(), f"Symlink refused: {path}")
    # Asked again before it is refused: in Windows, a file that another process is deleting has for a moment another name (\\?\...).
    require(path.resolve().is_relative_to(root) or path.resolve().is_relative_to(root), f"Outside workspace: {value}")
    return path


def file_stamp(stat):
    """A file with the same stamp as before has the same in it: nobody reads it again."""
    return f"{stat.st_size}:{stat.st_mtime_ns}:{stat.st_ctime_ns}:{stat.st_ino}:{stat.st_mode}"


def atomic(path: Path, data: bytes):
    """Publish a complete file in one rename, never following an existing link."""
    require(not any(p.is_symlink() for p in (path, *path.parents)), f"Symlink refused: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=HALF, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        if path.is_file():
            temp.chmod(path.stat().st_mode & 0o777)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def save(path: Path, data: dict):
    atomic(path, (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())


class Later(AtipSpecError):
    """Something that this version does not know, and a later one may."""


LATER = "it may be of a later AtipSpec than this one ({}). If a teammate uses it, update yours: {}. If not, correct it"


def known(data, keys, what):
    """Refuse a field that this version does not know: to go on without it could mean to go on without a rule."""
    if others := sorted(map(str, set(data) - set(keys))):
        raise Later(f"{what} {', '.join(others[:5])} is not known here: {LATER.format(__version__, pieces.update())}")


def check_rule(rule):
    from .policy import ACTIONS, FACTORS

    if isinstance(rule, dict):
        known(rule, {"level", "action", "path", "factor", "allow_untested"}, "In a policy rule,")
        for field, values in (("level", RANKS), ("action", (*ACTIONS, "*")), ("factor", FACTORS)):
            if isinstance(value := rule.get(field), str) and re.fullmatch(r"[\w*-]+", value):
                known([value], values, f"In a policy rule, {field}")

    require(
        isinstance(rule, dict)
        and set(rule) <= {"level", "action", "path", "factor", "allow_untested"}
        # A rule only makes it stricter, and it is about the end of a work: no action of its own goes with it.
        and ("allow_untested" not in rule or rule["allow_untested"] is False and rule.get("action", "*") in ("*", "edit"))
        and rule.get("level") in RANKS
        and rule.get("action", "*") in (*ACTIONS, "*")
        and ("factor" not in rule or rule["factor"] in FACTORS)
        and all(isinstance(x, str) and x.strip() for key, x in rule.items() if key != "allow_untested"),
        f"Invalid policy rule {rule!r}",
    )


class Unusable(AtipSpecError):
    """A configuration file cannot be read. It says which one, and a client may be told."""


def _read(root: Path, name: str, use):
    """What this configuration file gives when it is used, or an error that names it."""
    raw = b""
    try:
        raw = read_regular(local(root, name))
        return use(decode(raw))
    except (AtipSpecError, ValueError, TypeError, AttributeError, LookupError, RecursionError, PermissionError) as exc:
        line = conflict(raw.decode("utf-8", "replace"))
        said = "it cannot be opened: no permission" if isinstance(exc, PermissionError) else exc
        until = "Nothing runs until then" if isinstance(exc, Later) and not line else "A person corrects it by hand: nothing runs until then"
        raise Unusable(f"{name}: {f'unresolved Git conflict, line {line}' if line else said}. {until}") from exc


@dataclass(frozen=True)
class Workspace:
    """`config` is the effective configuration: the team's, with this machine's repository paths
    and the personal preferences that tighten it. `shared` is the team configuration exactly as
    stored in `manifest`; it is the only thing ever written back."""

    root: Path
    config: dict
    shared: dict | None = None
    local_settings: dict = field(default_factory=dict)
    ignored: tuple = ()
    manifest: str = MANIFEST

    @property
    def repos(self) -> dict:
        return self.config["repositories"]

    @property
    def memory(self) -> Path:
        return local(self.repository(self.config["knowledge"]), ".atipspec/memory")

    def repository(self, name: str) -> Path:
        require(name in self.repos, f"Unknown repository {name}")
        return local(self.root, self.repos[name]["path"])

    def validate(self):
        data = self.config
        known(data, {"schema", "id", "repositories", "knowledge", "rules", "tokens", "retention", "idle_seconds", "evidence_days", "budgets", "approvals",
                     "tdd", "allow_untested"}, "The setting")
        if type(data.get("schema")) is int:
            known([data["schema"]], [1], "The schema")
        require(
            data.get("schema") == 1
            and isinstance(data.get("repositories"), dict)
            and isinstance(data.get("rules"), list)
            and type(data.get("tokens")) is int
            and 0 < data["tokens"] <= 100000
            and data.get("knowledge") in self.repos
            and "id" in data,
            "Invalid workspace manifest",
        )
        require(data.get("approvals", "risk") in ("risk", "all"),
                'Invalid approvals: use "risk" (a person decides when the risk is high) or "all" (on every task)')
        require(type(data.get("tdd", True)) is bool, "Invalid tdd: use true (each criterion has a test that failed first) or false")
        require(type(data.get("allow_untested", True)) is bool,
                "Invalid allow_untested: use true (a person can accept that a work ends without tests, and says why) or false")
        for field in ("retention", "idle_seconds", "evidence_days"):
            value = data.get(field, 1)
            require(type(value) is int and 1 <= value <= 1_000_000, f"Invalid {field}")
        budgets = data.get("budgets", {})
        require(
            isinstance(budgets, dict)
            and budgets.keys()
            <= {"tools", "retries", "delegations", "seconds", "tokens", "cost", "estimated_tokens"},
            "Invalid budgets",
        )
        for field, value in budgets.items():
            require(
                (type(value) is int or (field in {"cost", "seconds"} and type(value) is float))
                and 0 <= value <= 10**12
                and math.isfinite(value),
                f"Invalid budget for {field}",
            )
        identifier(data["id"])
        for rule in data["rules"]:
            check_rule(rule)
        paths = set()
        for name, spec in self.repos.items():
            identifier(name)
            require(
                isinstance(spec, dict)
                and set(spec) <= {"path", "teams", "depends", "partial"}
                and isinstance(spec.get("path"), str)
                and strings(spec.get("teams", []))
                and strings(spec.get("depends", []))
                and type(spec.get("partial", False)) is bool,
                f"Invalid repository {name}",
            )
            for dep in spec.get("depends", []):
                identifier(dep)
            path = self.repository(name)
            require(
                path not in paths
                and (not path.exists() or path.is_dir())
                and ".atipspec" not in Path(spec["path"]).parts,
                f"Invalid or duplicate repository path {path}",
            )
            paths.add(path)
        require(self.repos.get("root", {}).get("path") == ".", "Expected root repository at .")
        return self

    @classmethod
    def load(cls, root: Path):
        root = root.resolve(strict=True)
        settings = _local_settings(root)
        manifest = f"{settings['shared']}/{SHARED}" if settings.get("shared") else MANIFEST
        path = local(root, manifest)
        outer = outer_workspace(root) if manifest == MANIFEST and not path.is_file() else None
        require(path.is_file(), f"This folder is inside the AtipSpec workspace {outer}: work from there" if outer
                else f"Shared workspace configuration not found at {manifest}" if manifest != MANIFEST
                else "Not set up here. Run atipspec init" + " --workspace" * (root / ".atipspec/config.yaml").is_file())
        shared = _read(root, manifest, lambda data: cls(root, data).validate().config)
        # What is wrong from here on is of this machine's own file.
        return _read(root, LOCAL if settings else manifest, lambda _: cls.compose(root, shared, settings, manifest))

    @classmethod
    def plain(cls, root: Path):
        """For who only checks a repository that has specifications and no settings of its own, as one that a workspace
        registers from outside: nothing is written, and it is the same in every checkout."""
        root = root.resolve(strict=True)
        if local(root, MANIFEST).exists() or _local_settings(root).get("shared") or not any((root / ".atipspec/specs").glob("*.md")):
            return cls.load(root)
        return cls(root, {"schema": 1, "id": "unregistered", "knowledge": "root", "tokens": 3000, "rules": [],
                          "repositories": {"root": {"path": "."}}}).validate()

    @classmethod
    def compose(cls, root: Path, shared: dict, settings: dict, manifest: str = MANIFEST):
        """Apply this machine's paths and the personal preferences that tighten team values."""
        cls(root, shared).validate()  # the team configuration is valid on its own
        effective = copy.deepcopy(shared)
        for name, path in settings.get("paths", {}).items():
            require(name in shared["repositories"], f"{LOCAL} locates an unknown repository {name}")
            effective["repositories"][name] = {**effective["repositories"][name], "path": path}
        ignored = []
        preferences = settings.get("preferences", {})
        for key, default in PREFERENCES.items():
            if key in preferences:
                team = shared.get(key, default)
                if preferences[key] <= team:
                    effective[key] = preferences[key]
                else:
                    ignored.append(f"{key} {preferences[key]} is above the team value {team}")
        team_budgets = shared.get("budgets", {})
        for key, value in preferences.get("budgets", {}).items():
            if key in team_budgets and value > team_budgets[key]:
                ignored.append(f"budget {key} {value} is above the team limit {team_budgets[key]}")
            else:
                effective.setdefault("budgets", {})[key] = value
        return cls(root, effective, shared, settings, tuple(ignored), manifest).validate()

    @classmethod
    def initialize(cls, root: Path):
        root = root.resolve(strict=True)
        path = local(root, MANIFEST)
        if path.exists() or _local_settings(root).get("shared"):
            ws = cls.load(root)
        else:
            ws = cls(
                root,
                {
                    "schema": 1,
                    "id": uuid4().hex,
                    "knowledge": "root",
                    "tokens": 3000,
                    "rules": [],
                    "repositories": {"root": {"path": "."}},
                },
            ).validate()
        ignore = local(root, ".atipspec/.gitignore")
        original = read_regular(ignore) if ignore.is_file() else b""
        missing = [line for line in IGNORED if line not in original.splitlines()]
        if missing:
            atomic(
                ignore,
                original
                + (b"\n" if original and not original.endswith(b"\n") else b"")
                + b"\n".join(missing)
                + b"\n",
            )
        if not path.exists() and ws.manifest == MANIFEST:
            save(path, ws.team)
        return ws

    def register(self, name: str, path: str, teams: list, depends: list, partial: bool, knowledge: bool):
        require(name not in self.repos, "Repository already registered. Use workspace locate to move it here.")
        spec = {"path": path, "teams": teams, "depends": depends, "partial": partial}
        shared = {**self.team, "repositories": {**self.team["repositories"], name: spec}}
        if knowledge:
            require(
                not self.memory.exists() or not any(self.memory.iterdir()),
                "Move existing memory explicitly before changing the knowledge repository",
            )
            shared["knowledge"] = name
        updated = Workspace.compose(self.root, shared, self.local_settings, self.manifest)
        save(local(self.root, self.manifest), shared)
        return updated

    @property
    def team(self) -> dict:
        return self.shared if self.shared is not None else self.config

    def locate(self, name: str, path: str):
        """Record where a repository lives on this machine (local.json, never versioned)."""
        require(name in self.repos, f"Unknown repository {name}")
        settings = copy.deepcopy(self.local_settings) or {"schema": 1}
        settings.setdefault("paths", {})[name] = path
        updated = Workspace.compose(self.root, self.team, _validate_local(settings), self.manifest)
        save(local(self.root, LOCAL), settings)
        return updated

    def share(self):
        """Publish the team configuration in the knowledge repository and use it from there.
        The root workspace.json is kept, renamed, so nothing is lost."""
        require(self.manifest == MANIFEST, "The team configuration is already shared")
        knowledge = self.config["knowledge"]
        require(knowledge != "root", "Register a separate knowledge repository first")
        folder = self.repos[knowledge]["path"]
        require(self.repository(knowledge).is_dir(), f"Knowledge repository {knowledge} is not present here")
        target = local(self.root, f"{folder}/{SHARED}")
        require(not target.exists(), f"{folder}/{SHARED} already exists")
        save(target, self.team)
        settings = copy.deepcopy(self.local_settings) or {"schema": 1}
        settings["shared"] = folder
        save(local(self.root, LOCAL), _validate_local(settings))
        local(self.root, MANIFEST).replace(local(self.root, ".atipspec/workspace.json.before-share"))
        return Workspace.load(self.root)

    @classmethod
    def join(cls, root: Path, folder: str):
        """Use the team configuration a knowledge checkout publishes (a second developer's setup)."""
        root = root.resolve(strict=True)
        require(not local(root, MANIFEST).exists(), "This folder already has its own workspace.json")
        require(local(root, f"{folder}/{SHARED}").is_file(), f"No shared configuration at {folder}/{SHARED}")
        settings = _local_settings(root) or {"schema": 1}
        require(settings.get("shared") in (None, folder), "This folder already uses another shared configuration")
        settings["shared"] = folder
        shared = decode(read_regular(local(root, f"{folder}/{SHARED}")))
        knowledge = shared.get("knowledge")
        if knowledge in shared.get("repositories", {}) and shared["repositories"][knowledge].get("path") != folder:
            settings.setdefault("paths", {})[knowledge] = folder
        ws = cls.compose(root, shared, _validate_local(settings), f"{folder}/{SHARED}")
        save(local(root, LOCAL), settings)
        cls.initialize(root)  # .gitignore entries
        return ws


def _validate_local(settings: dict) -> dict:
    require(
        isinstance(settings, dict)
        and settings.get("schema", 1) == 1
        and set(settings) <= {"schema", "shared", "paths", "preferences"}
        and isinstance(settings.get("paths", {}), dict)
        and isinstance(settings.get("preferences", {}), dict)
        and set(settings.get("preferences", {})) <= {*PREFERENCES, "budgets"},
        f"Invalid {LOCAL}: team rules and repositories belong in the shared workspace.json",
    )
    if "shared" in settings:
        relative(settings["shared"])
    for name, path in settings.get("paths", {}).items():
        identifier(name)
        relative(path)
    preferences = settings.get("preferences", {})
    for key in PREFERENCES:
        if key in preferences:
            require(type(preferences[key]) is int and preferences[key] > 0, f"Invalid preference {key}")
    budgets = preferences.get("budgets", {})
    require(isinstance(budgets, dict), "Invalid personal budgets")
    for key, value in budgets.items():
        require((type(value) in (int, float)) and math.isfinite(value) and value >= 0, f"Invalid budget {key}")
    return settings


def _local_settings(root: Path) -> dict:
    path = local(root, LOCAL)
    return _read(root, LOCAL, _validate_local) if path.is_file() else {}


LOCK_WAIT = 10  # seconds


@contextmanager
def setup_lock(root: Path):
    """One command at a time changes the setup of a folder, locking the folder itself: nothing to create or
    delete. Where `flock` is missing or the file system refuses it, without a lock."""
    handle = None
    try:
        with suppress(ImportError, OSError):
            import fcntl

            handle, deadline = os.open(root, os.O_RDONLY), time.monotonic() + LOCK_WAIT
            while True:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    require(time.monotonic() < deadline, "Another atipspec command is still setting up this folder: "
                                                         "run this again when it ends")
                    time.sleep(0.1)
        yield
    finally:
        if handle is not None:
            os.close(handle)


def find_root(start: Path) -> Path | None:
    """The nearest folder at or above `start` that holds a workspace (its own workspace.json or a
    local.json): how hooks and the MCP server find the project without a machine path."""
    current = start.resolve()
    return next((folder for folder in (current, *current.parents)
                 if (folder / MANIFEST).is_file() or (folder / LOCAL).is_file()), None)


def outer_workspace(root: Path) -> str | None:
    """The workspace this folder is inside of, safe to print: a folder may be named anything."""
    outer = find_root(root.parent)
    return outer and "".join(c if c.isprintable() else " " for c in str(outer))


def discover(root: Path) -> list[dict]:
    """Suggest project boundaries without registering, cloning or invoking any build tools."""
    projects = []
    for base, folders, names in os.walk(root):
        directory = Path(base)
        git = ".git" in folders or ".git" in names
        folders[:] = sorted(
            f for f in folders if f not in SKIP and not f.startswith(".") and not (directory / f).is_symlink()
        )
        tech = sorted(
            {TECH[name] for name in names if name in TECH}
            | {LANGUAGES[p.suffix] for p in map(Path, names) if p.suffix in LANGUAGES}
        )
        if git or tech or directory == root:
            projects.append({"path": directory.relative_to(root).as_posix(), "git": git, "technologies": tech})
    return projects
