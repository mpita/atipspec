"""Risk assessment and authorization for requests routed through the workspace."""

from __future__ import annotations

import json
import re
import sys
from fnmatch import fnmatchcase

from ..errors import AtipSpecError
from ..trust import canonical, digest
from . import access
from .drafts import is_page
from .effects import SECRET_FILE
from .modules import gone, unsure
from .store import UNKNOWN, Told, conflicts, get, unread
from .workspace import RANKS, Workspace, local, require, strings

# What a person or a client can name, and what a command can change and still be verified.
DECLARED, OBSERVED = 100, 5000
MANY = 20  # files: a change of more needs its tests, whatever they are
ACTIONS = ("inspect", "edit", "integrate", "migrate", "deploy", "delete", "export")
FACTORS = {
    "ambiguous": "MODERATE",
    "complex": "MODERATE",
    "dependencies": "MODERATE",
    "functional": "LOW",
    "architecture": "MODERATE",
    "uncertain": "MODERATE",
    "broad": "MODERATE",
    "security": "HIGH",
    "authentication": "HIGH",
    "authorization": "HIGH",
    "infrastructure": "HIGH",
    "migration": "HIGH",
    "sensitive": "CRITICAL",
    "irreversible": "CRITICAL",
    "destructive": "CRITICAL",
    "credentials": "FORBIDDEN",
    # The sources of AtipSpec's own controls: workspace rules, policy and constraint entities, and the
    # client hook and MCP configuration. A change there governs every later action, so a person
    # decides before it is made (a shell write to them is already irreversible).
    "governance": "CRITICAL",
    # Shell and tool signals from effects.classify_*.
    "execution": "LOW",
    "network": "MODERATE",
    "privileged": "CRITICAL",
    # Code downloaded and run in one line: nobody has read what it does.
    "remote-code": "CRITICAL",
    # It writes in a terminal or a window as a person would, and what they write in the chat decides.
    "typing": "CRITICAL",
    # In a project where some changes are authorized before: a program that decides what it writes.
    "unsaid": "CRITICAL",
}
# What each factor tells a person about, that is not the same thing: the danger of an action, what else a change reaches, and what
# is not known. Only the first is a warning. Whether they have to decide, and where the work is, are not here: see chat.kind and specs.stage.
REACHES = {"dependencies": "other files use what changes", "architecture": "it touches what an architecture decision covers", "broad": "it changes many files",
           "complex": "it is complex"}
NOT_KNOWN = {"uncertain": "what a command would change was not known before it ran", "ambiguous": "the request can be read in more than one way"}
ORDINARY = {"functional", "execution"}  # that it changes what the product does, and that a command ran
OF_ACTION = {"migrate": "migration", "delete": "destructive", "deploy": "infrastructure", "export": "sensitive"}
# Files whose kind decides. Code that controls access is judged by its content (access.py).
CLIENT_FILES = r"(^|/)(\.claude/settings(?:\.local)?\.json|\.codex/(config\.toml|hooks\.json|rules/.+)|\.mcp\.json"
PATH_RISKS = {
    "security": r"\.atipspec/(workspace(\.shared)?\.json|local\.json|memory/)|" + CLIENT_FILES + r"|AGENTS(?:\.override)?\.md|CLAUDE\.md)$",
    "infrastructure": r"(^|/)(infra|terraform|\.github/workflows|k8s)/|\.tf$|dockerfile",
    "migration": r"(^|/)migrations?/|\.sql$",
    "dependencies": r"(^|/)(pyproject\.toml|package\.json|requirements.*txt|go\.mod|cargo\.toml)|\.lock$",
    "credentials": SECRET_FILE,
    # local.json chooses which shared configuration, and so which rules, apply here.
    "governance": r"(^|/)\.atipspec/(workspace(\.shared)?\.json|local\.json)$|" + CLIENT_FILES + ")$",
}
GOAL_HINTS = {
    "ambiguous": r"^(?:fix|improve|mejorar|arreglar|corrigir)\s+(?:it|this|eso|esto|isso|todo)[.!?]?$",
    "functional": r"\b(?:feature|functionality|funcionalidad|funcionalidade|behavior|comportamiento)\b",
    "architecture": r"\b(?:architecture|arquitectura|arquitetura|architectural)\b",
    "irreversible": r"\b(?:irreversible|irreversível)\b",
}


# No test proves these: a plan, a trial run or the pipeline itself does. Who decides is told that nothing checked them.
UNPROVEN = re.compile(rf"{PATH_RISKS['infrastructure']}|\.(?:sql|svg)$|{PATH_RISKS['security']}|(^|/)(?:docker-)?compose[\w.-]*\.ya?ml$|"
                      r"(^|/)\.circleci/|(^|/)(?!requirements)[^/]*\.txt$", re.IGNORECASE)


def unproven(name):
    """Whether no test covers this kind of file. Code is code in whatever folder: `infra/` is also a layer of a program."""
    from .quality import CI_PATH, PROGRAM

    return not PROGRAM.search(name) and bool(access.inert(name) or UNPROVEN.search(name) or CI_PATH.search(name))


def needs_tests(risk, changed, after):
    """The files of a change that a passing test has to answer for. What is checked depends on what changes, and who decides
    on the risk: a file with more risk never takes this away from the others. A file that is gone counts if something used it."""
    if RANKS.index(risk["level"]) < RANKS.index("MODERATE"):
        return []
    used = "dependencies" in risk["factors"]
    return [ref for ref in changed if (ref in after or used)
            and not unproven(ref.split(":", 2)[2])]


def forbids_untested(ws, risk):
    """Where it says that no work ends without tests, whoever accepts it: the project, or a rule that applies to this change."""
    if not ws.config.get("allow_untested", True):
        return ws.manifest
    return next((layer["source"] for layer in risk["layers"] if layer["rule"].get("allow_untested") is False), None)


def told_apart(factors):
    """The factors of a risk as three things: what is dangerous, what else it reaches, and what is not known."""
    factors = set(factors or ())
    return {"danger": sorted(factors - REACHES.keys() - NOT_KNOWN.keys() - ORDINARY), "reach": [REACHES[f] for f in sorted(factors & REACHES.keys())],
            "unknown": [NOT_KNOWN[f] for f in sorted(factors & NOT_KNOWN.keys())]}


def _sources(db, ws):
    yield "workspace", ".atipspec/workspace.json", ws.config["rules"]
    for row in db.execute("SELECT id,payload,scope FROM nodes WHERE kind='policy' AND state='current' ORDER BY id"):
        yield row["scope"], row["id"], json.loads(row["payload"])["rules"]


def _layers(db, ws):
    return [{"scope": scope, "source": origin, "rule": rule} for scope, origin, rules in _sources(db, ws) for rule in rules]


def applicable_rules(db, ws, paths, action, factors):
    """Keep provenance even when several independent rules impose the same floor."""
    for scope, origin, rules in _sources(db, ws):
        subset = (
            paths.get(scope[5:], []) if scope.startswith("repo:") else [p for ps in paths.values() for p in ps]
        )
        if paths and not subset:
            continue
        for rule in rules:
            if rule.get("action", action) not in (action, "*"):
                continue
            # An edit that names no file is not an edit of these ones. What it may write is seen before it runs: see before().
            if "path" in rule and action == "edit" and not paths:
                continue
            if "factor" in rule and rule["factor"] not in factors:
                continue
            if "path" in rule and subset and not any(fnmatchcase(p, rule["path"]) for p in subset):
                continue
            yield {"scope": scope, "source": origin, "rule": rule}


def _suggest(ws, roots, path):
    """The reference of a plain workspace path, for an error a client can act on."""
    if ":" in path or "#" in path or path.startswith("/") or ".." in path.split("/"):
        return ""
    target = ws.root / path
    owners = [(len(root.parts), repo) for repo, root in roots.items() if target.is_relative_to(root)]
    if not owners:
        return ""
    repo = max(owners)[1]
    return f", for example file:{repo}:{target.relative_to(roots[repo]).as_posix()}"


def name_of(ref):
    return ref.split(":", 2)[2]


def _contents(db, roots, start, files, graded, *, final, future=None):
    """What the content of the files adds to the risk, compared with the start of the work when it has one.
    ``graded`` are those whose kind already needs a person.
    The last item says which content that is, for a decision that covers this one and no later one."""

    future = future or {}

    def read(ref):
        _, repo, name = ref.split(":", 2)
        if ref in future:
            return future[ref]
        try:
            return local(roots[repo], name).read_bytes()
        except (OSError, AtipSpecError):
            return None

    compared = start is not None and access.comparable(start)
    found, content = [], {}
    for ref in files:
        row = db.execute("SELECT f.sha,n.payload FROM files f JOIN nodes n ON n.id=f.id WHERE f.id=?", (ref,)).fetchone()
        now, sha = (json.loads(row["payload"] or "null"), row["sha"]) if row else (None, None)
        old = (now or {}) if start is None else start["access"].get(ref, {}) if compared else None
        if ref in future:  # what it will hold is judged as if it were there
            now, sha = access.profile(name_of(ref), future[ref]), digest(future[ref])
        found.append((ref, old, now, ref in future or start is not None and (final or sha != start["before"].get(ref))))
        content[ref] = (now or {}).get("code") or sha
    created = [ref for ref in files if start is not None and ref not in start["before"]]
    factors, because, review, sensitive = access.changed(db, found, read, created)
    return factors, because, review, {ref: content[ref] for ref in {*sensitive, *(graded if final else ())}}


def _reached(db, ws, roots, start, files, factors, final):
    """What the change alters of what others used, see reach.py. While the work goes on, one is enough to know that it needs its tests, and
    none is looked for when something else says it."""
    from .reach import any_reached, reached

    def read(ref):
        try:
            return local(roots[ref.split(":", 2)[1]], name_of(ref)).read_bytes()
        except (KeyError, OSError, AtipSpecError):
            return None

    if final:
        return reached(db, ws, start, files, read)
    return not any(RANKS.index(FACTORS[factor]) >= RANKS.index("MODERATE") for factor in factors) and any_reached(db, ws, start, files, read)


# To change who gets in is only known by what is written.
ACCESS = {"authentication", "authorization", "security"}


def before(db, ws):
    """The rules of the project and of the organization by which a person authorizes an edit before it is written: those of the
    level that waits before acting. Without one, a command is judged by what it changed."""
    return [layer["rule"] for layer in _layers(db, ws) if layer["rule"]["level"] in ("CRITICAL", "FORBIDDEN") and layer["rule"].get("action", "edit") in ("edit", "*")]


def guarded(db, ws, files, start=None, future=None):
    """The files of an edit that a rule wants authorized before it is written, with why: {file: [factor or path, ...]}. ``future``:
    what they will hold, when the tool that writes them says it."""
    found = {}
    if not files or not before(db, ws):
        return found
    for ref in dict.fromkeys(map(lambda ref: as_indexed(db, ref), files)):
        if re.search(r":\.atipspec/(?:specs|drafts|tmp)/", ref) or is_page(ws, ref):
            continue  # a page is accepted by itself
        try:
            risk = assessment(db, ws, {"goal": "edit", "action": "edit", "files": [ref], "factors": []}, start, future=future or {})
        except AtipSpecError:
            continue  # it cannot be judged as an edit of this project, and it is refused as such
        if its := [layer["rule"] for layer in risk["layers"] if layer["rule"]["level"] in ("CRITICAL", "FORBIDDEN")]:
            found[ref] = ["forbidden"] if any(rule["level"] == "FORBIDDEN" for rule in its) else sorted({rule.get("factor") or rule.get("path") or "*" for rule in its})
    return found


def as_indexed(db, ref):
    """A file as the index calls it: in macOS and Windows, `APP/login.py` is the one of `app/login.py`."""
    if db.execute("SELECT 1 FROM files WHERE id=?", (ref,)).fetchone():
        return ref
    if sys.platform not in ("darwin", "win32"):
        return ref
    if same := db.execute("SELECT id FROM files WHERE id=? COLLATE NOCASE", (ref,)).fetchone():
        return same[0]
    folder, name = ref, ""
    while "/" in folder:  # a new file, in a folder that is there with another case
        folder, _, last = folder.rpartition("/")
        name = f"/{last}{name}"
        if same := db.execute("SELECT id FROM files WHERE substr(id,1,?)=? COLLATE NOCASE LIMIT 1", (len(folder) + 1, folder + "/")).fetchone():
            return same[0][:len(folder)] + name
    return ref


def left(task, guard, *, written=False):
    """Of the files that are authorized before they are changed, those that nobody authorized for that reason in this task.
    ``written``: they are changed already, also by a program that a person let run. That one authorizes no other change."""
    given = {ref: its for ref, its in ((task or {}).get("_authorized") or {}).items() if written or not its.get("program")}
    return {ref: why for ref, why in guard.items() if not set(why) <= set((given.get(ref) or {}).get("why") or ())}


def authorized_before(db, ws, task, risk, changed, start):
    """The sensitive files of a work that ends, when a person authorized each one before it was written and only the rule that
    asks for that makes the change one for them: {file: who authorized it}. Then nobody is asked to accept the result once more:
    it is checked as any other. Empty, and a person accepts it at its end, when a rule only asks for that (HIGH), when this
    program finds a risk by itself (access, a migration, a secret), when a program wrote one of them, when one was written
    already when they authorized it, or when one changed that nobody authorized."""
    if risk["level"] != "CRITICAL" or risk.get("without_rules") not in ("LOW", "MODERATE") or risk.get("whole"):
        return {}
    if any(rule["level"] == "HIGH" for rule in risk.get("matched") or ()):
        return {}
    guard = guarded(db, ws, sorted(changed), start)
    if not guard or left(task, guard):
        return {}
    given = task.get("_authorized") or {}
    recorded = {row[0] for row in db.execute("SELECT id FROM approvals WHERE task_id=? AND decision='approved'", (task["id"],))}
    if any(given[ref].get("approval") not in recorded or given[ref].get("after") for ref in guard):
        return {}  # what the record of the decisions does not have is not taken from the task, nor what was written before their yes
    if any(r.get("other") is False for r in (task.get("reviews") or {}).values()):
        return {}  # the reviews take the place of their look at the end only when somebody else may have read the change
    return {ref: given[ref].get("by") for ref in sorted(guard)}


def by_access(db, ws):
    return any(rule.get("factor") in ACCESS for rule in before(db, ws))


def all_given(db, ws, task):
    """Whether a person already authorized, in this task, every file that the project wants authorized: then what a program writes
    in them is not another question. Only when the rules name each file, and not by what it is about nor with a wildcard."""
    given = {ref for ref, its in ((task or {}).get("_authorized") or {}).items() if not its.get("program")}
    paths = [rule.get("path") for rule in before(db, ws)]
    return bool(given and paths) and all(path and not re.search(r"[*?\[]", path) and any(path in (ref, name_of(ref)) for ref in given) for path in paths)


def unread_access(db, ws, files):
    """The files that say who may do what, in a project where that is authorized before: a command that does not say what it
    writes in them leaves nothing to ask about."""
    if not by_access(db, ws):
        return []
    return [ref for ref in files if (row := db.execute("SELECT payload FROM nodes WHERE id=?", (ref,)).fetchone()) and json.loads(row[0] or "null")]


def governs(ref):
    """Whether a file says what the project, or its assistant, may do, or keeps a secret: each change of it is looked at."""
    return any(re.search(PATH_RISKS[kind], ref.split(":", 2)[2], re.IGNORECASE) for kind in ("governance", "security", "credentials"))


def assessment(db, ws: Workspace, task: dict, start=None, *, final=False, future=None):
    """``start`` is the execution record of the work: what its files held before it. Until a file is
    written its new content is unknown, unless ``future`` says it; ``final`` says that nothing else will be written. That other files use
    these ones, or how many they are, is told and raises nothing: a change that alters what they used does, see reach.py."""
    require(
        set(task) <= {"goal", "action", "files", "factors"}
        and task.get("action") in ACTIONS
        and isinstance(task.get("goal"), str)
        and task["goal"].strip()
        and strings(task.get("files"))
        and strings(task.get("factors"))
        and set(task["factors"]) <= FACTORS.keys(),
        "Invalid task",
    )
    action, files = task["action"], task["files"]
    if len(files) > OBSERVED:
        raise Told(f"This work changed {len(files)} files and at most {OBSERVED} can be verified together. If they are "
                   "generated, add their folder to .gitignore; if not, remove them and make the change in parts.")
    factors = set(task["factors"])
    factors.update(
        hint for hint, pattern in GOAL_HINTS.items() if re.search(pattern, task["goal"].strip(), re.IGNORECASE)
    )
    paths, affected, contracts = {}, set(), set()
    roots = {repo: ws.repository(repo) for repo in ws.repos}
    unindexed, graded = [], set()
    for ref in files:
        kind, _, key = ref.partition(":")
        repo, _, name = key.partition(":")
        require(kind == "file" and name and "#" not in name, "Expected file:<repository>:<path>" + _suggest(ws, roots, ref))
        require(
            repo in roots,
            f"Unknown repository {repo}. Registered: {', '.join(sorted(roots))}. A new folder belongs to the repository "
            f"that contains it{_suggest(ws, roots, f'{repo}/{name}')}",
        )
        target = local(roots[repo], name)
        require(not target.exists() or target.is_file(), f"Not a file: {ref}")
        for other, root in roots.items():
            if other != repo and root.is_relative_to(roots[repo]):
                require(not target.is_relative_to(root), "Use the nested repository ID")
        if target.exists() and not db.execute("SELECT 1 FROM files WHERE id=?", (ref,)).fetchone():
            factors.add("uncertain")
            unindexed.append(ref)
        paths.setdefault(repo, []).extend((name, ref))
        for factor, pattern in PATH_RISKS.items():
            if re.search(pattern, name, re.IGNORECASE):
                factors.add(factor)
                if RANKS.index(FACTORS[factor]) >= RANKS.index("HIGH"):
                    graded.add(ref)
        for row in db.execute(
            """SELECT DISTINCT e.source,n.kind FROM edges e
            LEFT JOIN nodes n ON n.id=e.source
            WHERE e.target IN (SELECT value FROM json_each(?) UNION ALL SELECT id FROM nodes WHERE owner=?)
              AND e.owner!=? AND e.type!='contains' AND e.provenance!='criterion' AND (n.state IS NULL OR n.state IN ('current','observed'))
            ORDER BY e.source LIMIT 101""",
            (json.dumps([ref, gone(ref), *unsure(db, ref)]), ref, ref),  # one that was deleted is still what others import
        ):
            affected.add(row[0])
            if row["kind"] == "contract":
                contracts.add(row[0])
            if row["kind"] in ("decision", "architecture"):
                factors.add("architecture")
        for row in db.execute("SELECT id,kind FROM nodes WHERE owner=? AND state='current'", (ref,)):
            if row["kind"] in ("policy", "constraint"):
                factors.add("governance")
            if row["kind"] == "contract":
                contracts.add(row["id"])
            if row["kind"] in ("architecture", "decision"):
                factors.add("architecture")
    added, because, review, content = _contents(db, roots, start, files, graded, final=final, future=future)
    factors |= added
    repos = set(paths)
    coverage = get(db, "coverage") or {}
    # A repository's declared dependencies matter only when the change touches what crosses it: several repositories or a contract.
    if len(repos) > 1 or contracts:
        factors.add("dependencies")
    if len(files) > MANY:
        factors.add("broad")
    if (
        (not files and action != "inspect")
        or conflicts(db) or not unread(db).keys().isdisjoint(files)
        or any((coverage.get(r) or {"status": "present"})["status"] != "present" for repo in repos
               for r in (repo, *((coverage.get(repo) or {}).get("dependencies") or ())))
    ):
        factors.add("uncertain")
    if action in OF_ACTION:
        factors.add(OF_ACTION[action])
    relations = sorted(factors & {"dependencies", "architecture"})
    reached = _reached(db, ws, roots, start, files, factors, final) if start is not None and future is None else {}
    if reached:
        factors.add("dependencies")
    levels = ["LOW", *(FACTORS[f] for f in factors)]
    if action == "integrate":
        levels.append("HIGH")
    if action in ("migrate", "deploy"):
        levels.append("CRITICAL")
    if coverage.get(ws.config["knowledge"], {}).get("status") != "present":
        levels.append("HIGH")
    lost = [f"{ref.split(':', 2)[2]}: {why}" for ref, why in unread(db).items() if why.endswith(UNKNOWN)]
    levels += ["CRITICAL"] * bool(lost)
    # A rule of the project is about what it says: a file that others use, whatever is changed in it.
    ruled = factors | ({"dependencies"} if affected else set()) | ({"broad"} if len(affected) > 100 else set())
    rules = list(applicable_rules(db, ws, paths, action, ruled))
    matches = [layer["rule"] for layer in rules]
    plain = max(levels, key=RANKS.index)  # without what the rules of the project add
    levels.extend(rule["level"] for rule in matches)
    level = max(levels, key=RANKS.index)
    subject = digest(
        canonical(
            {
                "workspace": ws.config["id"],
                "task": task,
                "rules": rules,
                "snapshot": get(db, "snapshot"),
                "level": level,
            }
        )
    )
    return {
        "level": level,
        "without_rules": plain,
        "layers": rules,
        "controls": {
            "planning": "ADVISORY",
            "workspace_dispatch": "ENFORCED",
            "provider_permissions": "EXTERNAL",
            "integration": "EXTERNAL",
        },
        "contracts": sorted(contracts),
        "file_count": len(files),
        "unindexed": unindexed,
        "factors": sorted(factors),
        "because": [*lost, *because],
        "review": review,
        "content": content,
        "matched": matches,
        "subject": subject,
        "affected": sorted(affected),
        "reached": reached if final else {},  # before the end only whether there is any is looked for
        "relations": relations,
        "repositories": sorted(repos),
        "action": action,
    }


# The only status under which work proceeds.
PROCEED = ("ready",)
# Risk ladder: LOW runs; MODERATE runs with extra checks; HIGH prepares the change and waits for a
# person before integrating it or running the sensitive operation; CRITICAL waits before acting.
PREPARE = ("inspect", "edit")


def workflow(risk, context, *, authorized=False, ask=False):
    """Plan a minimal flow. No shell, integration, or provider permission is granted here. ``ask``: the
    workspace wants a person's decision on every task (`approvals: all`) and this one has none."""
    level, factors, action = risk["level"], set(risk["factors"]), risk["action"]
    steps = []
    blocked = None
    if level == "FORBIDDEN":
        return {"mode": "CRITICAL", "steps": [], "status": "blocked", "reason": "forbidden"}
    known = context["mandatory_complete"] or bool(context.get("shortened"))  # the rules in force, whole or by how they begin
    multi = len(risk["repositories"]) > 1
    if level in ("CRITICAL", "HIGH"):
        mode = "CRITICAL"
    elif multi or factors.intersection({"complex", "architecture", "dependencies"}):
        mode = "COMPLEX"
    elif (
        level != "LOW"
        or "functional" in factors
        or risk.get("file_count", 0) > 1
        or not known
    ):
        mode = "STANDARD"
    else:
        mode = "DIRECT"
    if "ambiguous" in factors:
        steps.extend(["clarify", "specify"])
        blocked = "clarification"
    if mode != "DIRECT":
        steps.append("context")
    if mode in ("COMPLEX", "CRITICAL"):
        steps.append("impact")
    if mode == "CRITICAL":
        steps.append("assess-risk")
    if multi or "dependencies" in factors:
        steps.append("coordinate-contracts")
    if mode == "COMPLEX":
        steps.append("minimal-plan")
    if "uncertain" in factors:
        steps.append("resolve-uncertainty")
    if risk.get("unindexed") and action != "inspect":
        blocked = "unindexed-scope"
    elif action == "inspect" and "snapshot" in context and not context["snapshot"]:
        pass  # there is no index yet, and to look at the project needs none
    elif not known and context.get("required_tokens", 0) <= context.get("budget", 0):
        blocked = "missing-knowledge"
    elif not known:
        blocked = "insufficient-budget"
    elif context["conflicts"] and action in ("integrate", "deploy"):
        blocked = "unresolved-conflicts"
    if level == "HIGH" and action in PREPARE:
        steps.append("prepare")
    sensitive = level == "CRITICAL" or (level == "HIGH" and action not in PREPARE)
    # A client prompt runs the command immediately on approval. It cannot supply missing rules.
    if known and (ask or (sensitive and not authorized)) and action != "inspect":
        # A person decides: approve, change, redirect, rescope, reject or cancel.
        steps.append("request-authorization")
        blocked = blocked or "authorization-required"
    steps.append("implement" if action == "edit" else action)
    steps.append("verify-integration" if multi else "verify")
    if level != "LOW":
        steps.append("additional-checks")
    if factors.intersection({"architecture", "functional", "migration"}) or risk.get("contracts"):
        steps.append("propose-memory-update")
    if level == "HIGH" and action in PREPARE:
        steps.append("decision-before-integration")
    return {
        "mode": mode,
        "steps": steps,
        "status": "blocked" if blocked else "ready",
        "reason": blocked,
    }
