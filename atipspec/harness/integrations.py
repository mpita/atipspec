"""Reversible project integration with lossless insertion and no credential backups."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sqlite3
import tomllib
from contextlib import nullcontext, suppress
from pathlib import Path

from .. import __version__
from ..errors import AtipSpecError
from ..project import resource_root
from ..trust import canonical, digest, read_regular
from . import pieces
from .clients import CLIENTS, State, capability_states, detect, executable, portable_executable
from .hooks import EVENTS
from .store import INDEX, clean_text, printable
from .workspace import HALF, Workspace, atomic, decode, local, outer_workspace, require, setup_lock

INSTRUCTIONS = pieces.signed("workspace", """AtipSpec follows the work in this project through its hooks: there is nothing to register, and nobody has to ask for it.
- To build, fix or change behaviour, or to go on with unfinished work, read the `atipspec-work` skill first.
- Before writing code, look for what exists with `atipspec search NAME`; before changing a file, run `atipspec impact PATH`.
- Solve what AtipSpec answers by yourself. Tell the person what they decide, what was done and what was checked.
- When a person decides, AtipSpec gives you a question or a command. A question: show them what it says and end your response with it, word for
  word. A command, such as `atipspec approve ID`: run it alone, in that same response, and the client asks them. Never answer for them.
""")
# What Claude Code is told not to read with its own tools. A name alone is that file in any folder of the project.
SECRET_READS = tuple(f"Read({path})" for path in (
    ".env", ".env.local", ".env.development", ".env.production", ".env.test", ".envrc", ".netrc", ".npmrc", ".pypirc",
    "~/.aws/**", "~/.gnupg/**", "~/.git-credentials", "~/.kube/config", "~/.docker/config.json"))
# That of a guided project, or of a client without hooks.
MCP_INSTRUCTIONS = pieces.signed("workspace", """AtipSpec tracks this project. Work normally; use its MCP tools when you need context,
impact, a resume or verification (finish with the execution ID and real test reports).
When AtipSpec says a person must decide, say in a few sentences the situation, the
proposed change, its impact, risk and alternatives and, in the same response, run
exactly `atipspec approve ID` and nothing else on that line: the client asks them, once,
and only their answer there counts. Never answer for them and never run any other
decision command; they give any other answer (changes, alternative, new scope, reject
or cancel) in their terminal. Follow it.
""")


OURS = re.compile(r"<!-- /?atipspec:workspace\b")
HOOK = re.compile(rb"atipspec(?:\.(?i:exe))?['\"\\]* hook ")  # the program may be in a folder with spaces, and quoted
# How each block of ours starts in a file that is not JSON or TOML.
MARKERS = ("<!-- atipspec:workspace", "# atipspec:rules")
SERVER = re.compile(rb'"atipspec"\s*:|\bmcp_servers\.atipspec\b')
# Codex caps SessionEnd and Interrupt hooks at 3 seconds (default 1).
SHORT = {"codex": {"SessionEnd": 3, "Interrupt": 3}}


def _handler(name, event, program=None):
    """No --root (the hook finds the workspace from the session directory), and `atipspec` by its name when it is on PATH."""
    return {"type": "command", "command": shlex.join([program or portable_executable(), "hook", name]),
            "timeout": SHORT.get(name, {}).get(event, 30),
            # Fail closed: if the hook cannot run, the tool call is blocked rather than allowed.
            **({"onFailure": "block"} if event == "PreToolUse" else {})}


def _hooks(name):
    return {"hooks": {event: [{"hooks": [_handler(name, event)]}] for event in EVENTS[name]}}


def _own_hooks(raw, name, anywhere=False):
    """The handlers in a settings file that are as AtipSpec writes them, for whichever events, in the same form: {} when there
    is none. One that a person changed is not among them, nor one of another installation, unless it is to take it out
    (``anywhere``): in a clone that program is not there. A version that changes how they are written adds here the earlier
    way: the test that updates the saved projects fails until it does."""
    programs = {portable_executable(), executable(), "atipspec"}
    if anywhere:
        with suppress(ValueError, TypeError, AttributeError, LookupError, RecursionError, AtipSpecError):
            words = [shlex.split(h["command"]) for groups in decode(raw or b"{}")["hooks"].values() for g in groups for h in g["hooks"]]
            programs |= {program for program, *rest in words if rest == ["hook", name] and re.search(r"(?i)(^|[/\\])atipspec(\.exe)?$", program)}
    with suppress(ValueError, TypeError, AttributeError, LookupError, RecursionError, AtipSpecError):
        its = {event: [g for g in groups if g in [{"hooks": [_handler(name, event, p)]} for p in programs]]
               for event, groups in decode(raw or b"{}")["hooks"].items()}
        return {"hooks": its} if (its := {event: groups for event, groups in its.items() if groups}) else {}
    return {}


def _ours(entry):
    """The denied reads that AtipSpec added. A receipt is untrusted local data: no other rule is ever taken out."""
    return [rule for rule in SECRET_READS if isinstance(entry.get("denied"), list) and rule in entry["denied"]]


def _denied(raw, entry):
    """The reads to deny. One that was denied before and is not there now was taken out by the person: it stays out."""
    with suppress(ValueError, TypeError, AttributeError, AtipSpecError):  # an odd file is said later
        there = decode(raw or b"{}").get("permissions", {}).get("deny", [])
        return [rule for rule in SECRET_READS if rule in there or rule not in entry.get("offered", [])]
    return list(SECRET_READS)


def _earlier(ws, client, raw, own, denied):
    """What any version may have written in each file, to update it or take it out byte for byte."""
    def text(filename):
        with suppress(UnicodeDecodeError, AttributeError, KeyError):  # not there, a link, or no text
            return raw[filename].decode("utf-8")
        return ""

    deny = {"permissions": {"deny": denied}} if denied else {}
    return {
        client.hooks_file: [{**its, **deny} for its in (_hooks(client.name), own) if its],
        client.instruction_file: [whole for whole, *_ in pieces.found(text(client.instruction_file), "workspace")],
        client.mcp_file: [client.configuration(ws, command=p) for p in dict.fromkeys([executable(), "atipspec"])],
        **({client.rules_file: [whole for whole, *_ in pieces.found(text(client.rules_file), "rules")]} if client.rules_file else {}),
    }


def _undo_any(current, entry, candidates):
    for candidate in candidates:
        try:
            return _undo(current, entry, candidate)
        except AtipSpecError:
            continue
    raise AtipSpecError("Edited integration")


def _items(text, pos):
    """Locate the members of the object or array that opens at ``pos`` without normalizing any byte:
    (key or None, start of the member, start of its value, end) and the position of the closing bracket."""
    decoder = json.JSONDecoder()
    named = text[pos] == "{"

    def skip(i):
        while text[i].isspace():
            i += 1
        return i

    found = []
    i = skip(pos + 1)
    while text[i] not in "}]":
        start, key = i, None
        if named:
            key, i = decoder.raw_decode(text, i)
            i = skip(skip(i) + 1)
        value = i
        _, i = decoder.raw_decode(text, i)
        found.append((key, start, value, i))
        i = skip(i)
        if text[i] == ",":
            i = skip(i + 1)
    return found, i


def _without(text, pos, ours, keep):
    """``text`` without our own server and handlers inside the object at ``pos``, byte for byte otherwise."""
    for index in reversed(range(len(_items(text, pos)[0]))):
        items = _items(text, pos)[0]
        key, start, value, end = items[index]
        if key not in ours:
            continue
        spec, data = ours[key], json.loads(text[value:end])
        if key == "atipspec":
            empty = data == spec
        elif isinstance(spec, dict) and isinstance(data, dict):
            changed = _without(text, value, spec, keep)
            empty = changed != text and key not in keep and not _items(changed, value)[0]
            text = changed
        elif isinstance(spec, list) and isinstance(data, list) and any(item in data for item in spec):
            empty = all(item in spec for item in data) and key not in keep  # empty before AtipSpec wrote in it
            for item in spec if not empty else ():
                if item in data:
                    text = _drop(text, _items(text, value)[0], data.index(item))
                    data.remove(item)
        else:
            continue
        if empty:
            text = _drop(text, _items(text, pos)[0], index)
    return text


def _drop(text, items, index):
    """Remove one member with the comma that separated it."""
    if index:
        start, end = text.index(",", items[index - 1][3]), items[index][3]
    else:
        start, end = items[0][1], items[1][1] if len(items) > 1 else items[0][3]
    return text[:start] + text[end:]


def _found(text, block):
    """The block as ``text`` holds it, also after Git checked it out with CRLF, or None."""
    return next((form for form in (block, block.replace("\n", "\r\n")) if form in text), None)


def _cut(current, candidates, entry, name):
    """What is left of an edited file after removing only what AtipSpec writes, and whether something
    of ours that the person edited stays. None as content deletes a file AtipSpec created."""
    text = current.decode("utf-8")
    if isinstance(candidates[0], dict):
        decode(text)
        result = text
        for ours in candidates:
            result = _without(result, len(result) - len(result.lstrip()), ours, entry.get("empty", []))
        kept = HOOK.search(result.encode()) is not None
        gone = entry["before"] is None and not decode(result)
    else:
        form = next((f for f in (_found(text, c) for c in candidates) if f), None)
        if form is None:
            if candidates[0].startswith(MARKERS[0]):  # the block: what is left of it stays
                require("/atipspec:workspace -->" in text, "the AtipSpec block was removed: run `atipspec init` "
                        f"(in a guided project, `atipspec connect {name}`) to put it back, then `disconnect` works")
                return current, True
            rules = candidates[0].startswith(MARKERS)
            require(MARKERS[1] in text if rules else "atipspec" not in tomllib.loads(text).get("mcp_servers", {}),
                    "Edited integration")
            return current, rules
        result, kept = text.replace(form, "", 1), text.count(form) > 1  # a second copy of the block stays
        if not candidates[0].startswith(MARKERS):
            # A TOML table we wrote: nothing the person added to it may move to another table.
            before, after = tomllib.loads(text), tomllib.loads(result)
            before.get("mcp_servers", {}).pop("atipspec", None)
            require(before.get("mcp_servers", {}) == after.get("mcp_servers", {}), "Edited integration")
        # The line end we put before our text goes too, unless something was written after it.
        start = result[:entry["spans"][0][0]] if entry["spans"] else ""
        if start[-1:] != "\n" and result[len(start):] in ("\n", "\r\n") and digest(start.encode("utf-8")) == entry["before"]:
            result = start
        gone = entry["before"] is None and not result.strip()
    return None if gone else result.encode("utf-8"), kept


def _json_additions(text: str, desired: dict):
    """Only add missing keys/handlers. Refuse an alternate binding to the same server."""
    edits = []

    def visit(data, spec, pos):
        require(isinstance(data, dict), "Invalid object")
        members, end = _items(text, pos)
        fields = {key: (value, stop) for key, _, value, stop in members}
        new = {}
        for name, value in spec.items():
            if name not in data:
                new[name] = value
                continue
            start, stop = fields[name]
            previous = data[name]
            if name == "atipspec":
                require(previous == value, "Conflicting server")
            elif isinstance(value, dict):
                visit(previous, value, start)
            else:
                require(isinstance(previous, list), "Invalid list" if name == "deny" else "Invalid hook group")
                missing = [item for item in value if item not in previous]
                if not missing:
                    continue
                require(name == "deny" or not HOOK.search(json.dumps(previous).encode()), "Conflicting hook")
                edits.append((stop - 1, ("," if previous else "") + json.dumps(missing, ensure_ascii=False)[1:-1]))
        if new:
            edits.append((end, ("," if data else "") + json.dumps(new, ensure_ascii=False)[1:-1]))

    visit(decode(text), desired, len(text) - len(text.lstrip()))
    return edits


def _plan(original: bytes | None, desired: str | dict):
    """Record only offsets and digests needed to invert our own insertions, and the reads that we deny."""
    text = original.decode("utf-8") if original is not None else ""
    empty, denied = [], desired.get("permissions", {}).get("deny", []) if isinstance(desired, dict) else []
    require(isinstance(desired, str) or not text.startswith("\ufeff"), "Save as UTF-8 without a byte order mark (BOM)")
    if original is None:
        text = desired if isinstance(desired, str) else json.dumps(desired, ensure_ascii=False, indent=2) + "\n"
        edits = []
    elif isinstance(desired, dict) and not text.strip():
        edits = [(len(text), json.dumps(desired, ensure_ascii=False, indent=2) + "\n")]
    elif isinstance(desired, dict):
        edits, data = _json_additions(text, desired), decode(text)
        denied = [rule for rule in denied if rule not in data.get("permissions", {}).get("deny", [])]
        empty = [k for d in (data, data.get("hooks", {}), data.get("permissions", {})) for k, v in d.items() if v in ({}, [])]
    else:
        newline = "\r\n" if "\r\n" in text else "\n"
        suffix = "" if not text or text.endswith("\n") else newline
        if marker := next((m for m in MARKERS if desired.startswith(m)), None):
            if _found(text, desired):
                return original, None
            require(marker not in text, "Conflicting text")
        else:
            servers = tomllib.loads(text).get("mcp_servers", {})
            require(isinstance(servers, dict), "Invalid MCP configuration")
            if "atipspec" in servers:
                require(
                    servers["atipspec"] == tomllib.loads(desired)["mcp_servers"]["atipspec"], "Conflicting server"
                )
                return original, None
            tomllib.loads(text + suffix + desired)
        edits = [(len(text), suffix + desired.replace("\n", newline))]
    for pos, part in sorted(edits, reverse=True):
        text = text[:pos] + part + text[pos:]
    result = text.encode("utf-8")
    if result == original:
        return result, None
    if isinstance(desired, dict):
        require(not _json_additions(text, desired), "Invalid result")
    return result, {
        "before": digest(original) if original is not None else None,
        "after": digest(result),
        "spans": [[pos, len(part)] for pos, part in sorted(edits)],
        "empty": empty,
        **({"denied": denied} if denied else {}),
    }


def _undo(current, entry, desired):
    if current is None or digest(current) != entry["after"]:
        raise AtipSpecError("Edited integration")
    before = None
    if entry["before"] is not None:
        text = current.decode("utf-8")
        for pos, length in entry["spans"]:
            text = text[:pos] + text[pos + length :]
        before = text.encode("utf-8")
        require(digest(before) == entry["before"], "Invalid receipt")
    # A receipt is untrusted local data. Recreate our own writes before allowing any removal.
    require(_plan(before, desired)[0] == current, "Unrecognized managed content")
    # An event added again left our own hooks in what was there before.
    require(isinstance(desired, str) or not HOOK.search(before or b""), "Edited integration")
    return before


def _read(path):
    if not path.exists():
        return None
    require(path.is_file() and path.stat().st_nlink == 1, "Expected an unlinked regular project file")
    return read_regular(path)


def rules_intact(ws, name):
    """Whether the client's rules file holds the rule of this version, as AtipSpec writes it."""
    client = CLIENTS[name]
    try:
        text = (_read(local(ws.root, client.rules_file)) or b"").decode("utf-8")
    except (ValueError, AtipSpecError, OSError):
        return False
    return any(body == its for its in [pieces.found(client.rules, "rules")[0][2]] for *_, body in pieces.found(text, "rules"))


def behind(ws, name):
    """What the files of this project that a client reads are, next to this version: (the files that an earlier one wrote and
    `atipspec init` brings up to date, the version of a later one that wrote some). What a person edited is not counted."""
    client, earlier, later = CLIENTS[name], [], None
    guided = (ws.root / ".atipspec/config.yaml").is_file()
    ours = {client.instruction_file: (MCP_INSTRUCTIONS if guided else INSTRUCTIONS, "workspace"),
            **({} if guided else {client.skill_file: (daily_skill(), "skill")}),
            **({client.rules_file: (client.rules, "rules")} if client.rules_file else {})}
    for filename, (binding, kind) in ours.items():
        with suppress(ValueError, AtipSpecError, OSError):
            text = (_read(local(ws.root, filename)) or b"").decode("utf-8")
            if pieces.found(text, kind):
                wanted, newer = pieces.settled(text, binding)
                later = max(later, newer, key=lambda v: pieces.order(v or "")) if newer else later
                earlier += [filename] if not newer and not _found(text, wanted) else []
    with suppress(ValueError, AtipSpecError, OSError):
        own = _own_hooks(_read(local(ws.root, client.hooks_file)), name)
        if own and set(own["hooks"]) != set(EVENTS[name]) and not later:
            earlier.append(client.hooks_file)
    return earlier, later


def daily_skill():
    return pieces.signed("skill", (resource_root() / "daily" / "SKILL.md").read_text(encoding="utf-8"))


def _publish(root, changes):
    """Rollback only bytes still matching our write on an interrupted multi-file install."""
    written = []

    def replace(name, old, new):
        path = local(root, name)
        require(_read(path) == old, "Concurrent configuration edit")
        if new is None:
            path.unlink(missing_ok=True)
            for folder in path.parents:
                # A client's own folder stays, empty or not: the person may have had it.
                if root in (folder, folder.parent) or not folder.is_dir() or any(folder.iterdir()):
                    break
                folder.rmdir()
        else:
            atomic(path, new)

    for folder in {(root / name).parent for name in changes}:
        for left in folder.glob(f"{HALF}*"):  # of a run that was killed: only one at a time gets here
            left.unlink()
    # A receipt is written before what it describes and removed after it: a killed run can still be undone.
    order = sorted(changes.items(), key=lambda c: 1 if not c[0].startswith(".atipspec/") else 0 if c[1][1] else 2)
    try:
        for name, (old, new) in order:
            replace(name, old, new)
            written.append((name, old, new))
    except BaseException:
        for name, old, new in reversed(written):
            replace(name, new, old)
        raise


def connect_project(
    ws: Workspace, name: str, *, dry_run=False, check=False, project=False, disconnect=False, probe=False
):
    """Preflight every target before changing project files. Trust is always the user's decision."""
    require(not (check and (dry_run or disconnect)), "Use --check by itself")
    with nullcontext() if dry_run or check else setup_lock(ws.root):
        report, changes = _prepare(ws, name, write=not (dry_run or check), disconnect=disconnect, probe=probe)
        if report["applied"]:
            _publish(ws.root, changes)
    report["ok"] = report["ok"] and (not check or report["configured"])
    report["mode"] = "check" if check else "dry-run" if dry_run else "disconnect" if disconnect else "connect"
    return report


def _main_checkout(repo):
    """The folder of the checkout a linked worktree belongs to; any other repository is its own."""
    with suppress(OSError, ValueError, AttributeError, AtipSpecError):  # no such file: None
        place = (repo / _read(repo / ".git").decode("utf-8").removeprefix("gitdir:").strip()).resolve()
        common = (place / _read(place / "commondir").decode("utf-8").strip()).resolve()
        return common.parent if common.name == ".git" else repo
    return repo


def codex_reviewer(root):
    """Who answers what Codex asks, as its settings say: "user", the name of an AI, or None where no file says it. What any of
    them gives to an AI is not taken as a person, whichever wins."""
    found = []
    for folder in (*(p / ".codex" for p in (root, *root.parents)), Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")):
        with suppress(OSError, ValueError, AttributeError):
            data = tomllib.loads((folder / "config.toml").read_text(encoding="utf-8"))
            chosen = data.get("profiles", {}).get(data.get("profile"), {})
            found += [value for its in (data, chosen) if isinstance(value := its.get("approvals_reviewer"), str)]
    return next((value for value in found if value != "user"), found[0] if found else None)


def _switch(root, name):
    """Read only, the settings that can turn a client's hooks off, the one that wins first (docs/clients.md says
    why). Gives the file that turns them off and the first that leaves it in doubt: both None where they are on."""
    claude, home = name == "claude", Path.home()
    user = Path(os.environ.get("CLAUDE_CONFIG_DIR" if claude else "CODEX_HOME") or home / f".{name}")
    repo = next((p for p in (root, *root.parents) if (p / ".git").exists()), root)
    main, unread = _main_checkout(repo), None
    if claude:
        files = [(root if repo == home.resolve() else main) / ".claude/settings.local.json",
                 root / ".claude/settings.local.json", root / ".claude/settings.json", user / "settings.json"]
    else:
        files = [p / ".codex/config.toml" for p in (root, *root.parents) if p.is_relative_to(repo)] + [user / "config.toml"]
        if main != repo:  # in a worktree, Codex may read the hooks of the main checkout
            unread = main / root.relative_to(repo) / ".codex/hooks.json"
        with suppress(OSError, ValueError):  # what cannot be read is said below
            if tomllib.loads(files[-1].read_text(encoding="utf-8")).get("project_root_markers", [".git"]) != [".git"]:
                unread = unread or files[-1]  # which of these folders count is not known, whatever they say
    for path in files:
        try:
            if not path.exists():
                continue
            require(path.is_file(), "Not a regular file")
            if claude:
                off = decode(path.read_bytes().strip() or b"{}").get("disableAllHooks")
            else:
                data = tomllib.loads(path.read_text(encoding="utf-8"))
                require(data.get("project_root_markers", [".git"]) == [".git"], "Other folders count")
                flags = data.get("features", {})
                off = {True: False, False: True}.get(flags.get("hooks", flags.get("codex_hooks")))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError, AtipSpecError):
            unread = unread or path
            continue
        if isinstance(off, bool):
            return (path if off else None), unread
    return None, unread


def _hook_state(client, detected, off, unread, *, present, conflict, linked):
    """The one word for a client's hooks and what `init` says of them: "on", "unsure" (it cannot be told whether
    they act) or "off". ``present``: a hook of AtipSpec is in its file, whether or not it acts."""
    need, again = ".".join(map(str, client.minimum)), "then run `atipspec init` again"
    if conflict:
        return "off", (f"not set up, nothing written for it. {client.hooks_file} has an AtipSpec hook edited or of "
                       f"another installation: remove it, {again}")
    sure = off or detected.hooks == State.UNSUPPORTED
    if off:
        why = f"{off} turns hooks off: enable them"
    elif linked:
        why = "its settings folder is a link"
    elif detected.hooks == State.UNSUPPORTED:
        why = f"needs {need} or newer on Linux or macOS, found {detected.version}: update it"
    elif detected.hooks != State.SUPPORTED:
        why = f"`{client.name} --version` failed, or `{client.name}` is inside this project. Fix it ({need}+)"
    elif unread:
        why = f"check {unread}"
    else:
        return "on", "hooks"
    if not present:
        return "off", f"no hooks, nothing written for it. {why}, {again}"
    if sure:
        return "off", f"hooks installed but not acting: {why}. What is installed stays"
    return "unsure", f"hooks installed, but it is unknown whether they act: {why}"


def _prepare(ws, name, *, write, disconnect=False, probe=False, daily=False):
    """The report and the file changes for one client. ``daily`` is `atipspec init`: no MCP server,
    and an instruction file that is a link is left alone instead of stopping the setup."""
    require(name in CLIENTS, "Unknown coding client")
    require(ws.root != Path.home().resolve(), "Personal home cannot be a project integration target")
    client = CLIENTS[name]
    # Never run a program the repository brings, also when the workspace is a folder or a submodule inside it.
    above = [p for p in ws.root.parents if (p / ".git").exists() and not Path.home().resolve().is_relative_to(p)]
    top = [ws.root, *above][-1]
    found = Path(shutil.which(name) or os.devnull)
    installed_by_it = found.absolute().parent.parts[-2:] == ("node_modules", ".bin")
    probe = probe and not installed_by_it and not found.resolve().is_relative_to(top)
    detected = detect(ws, client, probe)
    record = f".atipspec/state/integrations/{name}.json"
    receipt = _read(local(ws.root, record))
    entries = decode(receipt) if receipt else {}
    require(all(isinstance(entry, dict) for entry in entries.values()), "Invalid integration receipt")
    guided = (ws.root / ".atipspec/config.yaml").is_file()
    desired = {  # in this order: what the block and the skill say depends on the hooks
        client.mcp_file: client.configuration(ws),
        client.hooks_file: _hooks(name),
        client.instruction_file: INSTRUCTIONS,
        client.skill_file: daily_skill(),
        **({client.rules_file: client.rules} if client.rules_file else {}),
    }
    require(set(entries) <= desired.keys(), "Invalid integration receipt")
    conflicts, changes, installed, upgrades, kept, links, reasons, later = [], {}, set(), [], [], [], {}, {}
    unknown = False  # whether nothing here says what AtipSpec added to the settings
    ours_denied = _ours(entries.get(client.hooks_file, {}))
    raws = {}
    for filename in desired:
        with suppress(AtipSpecError, OSError):  # it is said of each file below
            raws[filename] = _read(local(ws.root, filename))
    own = _own_hooks(raws.get(client.hooks_file), name, disconnect)
    legacy = _earlier(ws, client, raws, own, ours_denied)
    # A clone has the files that a teammate committed and no record of them: what is there says it.
    server = disconnect and SERVER.search(raws.get(client.mcp_file) or b"")
    for filename, its in ((client.hooks_file, own), (client.mcp_file, server), *((f, legacy.get(f)) for f in (client.instruction_file, client.rules_file))):
        if its and filename not in entries:
            entries[filename] = {"before": None, "after": "", "spans": []}
            unknown = unknown or filename == client.hooks_file
    limitations = ["Project configuration only. Confirm workspace trust, MCP and hook loading in the client."]
    if portable_executable() != "atipspec":
        limitations.append(
            f"atipspec on PATH is not this installation, so these client files name {executable()}, a path of "
            "this machine: keep them out of version control, or put this installation first on PATH and reconnect."
        )
    if not detected.available:
        limitations.append(f"{name} unavailable on PATH")
    if detected.hooks != State.SUPPORTED:
        baseline = ".".join(map(str, client.minimum))
        limitations.append(f"Native hooks require --probe and a verified POSIX {name} CLI >= {baseline}.")
    if name == "codex" and local(ws.root, "AGENTS.override.md").exists():
        limitations.append("AGENTS.override.md may shadow the generated instructions.")
    if client.rules_file:
        limitations.append(
            f"To approve in the chat {name} asks by the rules in {client.rules_file}, an experimental feature of that "
            "client: trust the project and start a new session. Otherwise approve in a terminal: atipspec approve."
        )
    off, unread = _switch(ws.root, name)
    present = False
    if off:
        limitations.append(f"{off} turns hooks off: the hooks file is left unchanged.")
    elif unread:
        limitations.append(f"Whether hooks are on is unknown: check {unread}.")
    for filename, binding in desired.items():
        try:
            parts = (Path(filename), *Path(filename).parents)[filename != client.instruction_file:]
            link = next((p for p in parts if (ws.root / p).is_symlink()), None)
            if link and (daily or filename == client.skill_file):
                links.append(link.as_posix())
                continue
            hooked = client.hooks_file in changes or client.hooks_file in installed
            if filename in (client.instruction_file, client.skill_file) and not disconnect:
                if daily and not hooked:
                    continue  # both say that AtipSpec follows the work through its hooks
                if guided or not hooked and (off or detected.hooks == State.UNSUPPORTED):
                    if filename == client.skill_file:
                        continue
                    binding = MCP_INSTRUCTIONS
            raw = _read(local(ws.root, filename))
            if filename in (client.instruction_file, client.skill_file, client.rules_file):
                binding, newer = pieces.settled((raw or b"").decode("utf-8", "replace"), binding)
                if newer and not disconnect:  # a teammate already uses a later version: what it wrote is not taken back
                    later[filename] = newer
                    installed.add(filename)
                    continue
            if filename == client.skill_file:
                # A whole file of ours: replaced or removed only while it is as AtipSpec wrote it.
                same = raw is not None and raw.replace(b"\r\n", b"\n") == binding.encode()
                ours = same or raw is not None and bool(pieces.found(raw.decode("utf-8", "replace"), "skill"))
                if disconnect:
                    if ours:
                        changes[filename] = (raw, None)
                    elif filename in entries and raw is not None:
                        kept.append(filename)
                elif same:
                    installed.add(filename)
                elif raw is None or ours:
                    changes[filename] = (raw, binding.encode())
                    entries[filename] = {"after": digest(binding.encode())}
                else:
                    kept.append(filename)
                continue
            if disconnect:
                if filename in entries:
                    candidates = [binding, *legacy.get(filename, [])]
                    try:
                        changes[filename] = (raw, _undo_any(raw, entries[filename], candidates))
                    except AtipSpecError:
                        if raw is None:
                            continue
                        updated, edited = _cut(raw, candidates, entries[filename], name)
                        changes[filename] = (raw, updated)
                        if edited:
                            kept.append(filename)
                continue
            if daily and filename == client.mcp_file:
                continue  # the MCP server is added only by `atipspec connect`
            if filename == client.hooks_file:
                present = HOOK.search(raw or b"") is not None
                if off:
                    continue
                if detected.hooks != State.SUPPORTED and not present:
                    continue
                if name == "claude" and (denied := _denied(raw, entries.get(filename, {}))):
                    binding = {**binding, "permissions": {"deny": denied}}
            if filename == client.rules_file and not (hooked or legacy[filename]):
                continue  # the rule alone would only ask before a command that AtipSpec then refuses
            text = raw.decode("utf-8") if raw is not None and filename == client.instruction_file else ""
            text = raw.decode("utf-8") if raw is not None and filename == client.rules_file and legacy.get(filename) else text
            now = text and _found(text, binding)
            others = [f for f in (_found(text, b) for b in legacy.get(filename, ()) if text) if f and f != now]
            if (OURS.search(text) or text and filename == client.rules_file) and (not now or others):
                # Our block, from an earlier version or edited by the person. Two of them, as a merge can leave, are one again.
                old = next(iter(others), None)
                if old is None:
                    kept.append(filename)
                    installed.add(filename)
                    continue
                # Replace the block where it is, whatever the person wrote around it.
                block = binding.replace("\n", "\r\n") if "\r\n" in old else binding
                block = now or block
                updated = text if now else text.replace(old, block, 1)
                for other in others if now else others[1:]:
                    updated = updated.replace(other, "", 1)
                rest = updated.replace(block, "", 1)
                alone = not rest and entries.get(filename, {}).get("before", "") is None
                entry = {"before": None if alone else digest(rest.encode("utf-8")),
                         "after": digest(updated.encode("utf-8")), "spans": [[updated.index(block), len(block)]]}
                changes[filename] = (raw, updated.encode("utf-8"))
                entries[filename] = entry
                upgrades.append(filename)
                continue
            try:
                updated, entry = _plan(raw, binding)
            except AtipSpecError:
                if filename not in legacy or filename not in entries:
                    raise
                updated = entry = None
            if entry is None and updated is not None:
                installed.add(filename)
            elif filename in entries:
                if filename == client.rules_file and raw is not None:
                    conflicts.append(filename)
                    reasons[filename] = "rewritten since AtipSpec wrote it: move it away"
                    continue
                # Upgrade what an earlier version installed: undo exactly our old bytes, then reapply. A file
                # that no longer holds ours at all (rewritten or removed by the person) gets it added again.
                try:
                    updated, entry = _plan(_undo_any(raw, entries[filename], legacy.get(filename, [])), binding)
                except AtipSpecError:
                    if entry is None:  # a run killed after its receipt: that is not of this file yet
                        updated, entry = _plan(_cut(raw, legacy[filename], entries[filename], name)[0], binding)
                if entry is not None:
                    changes[filename] = (raw, updated)
                    entries[filename] = entry
                    upgrades.append(filename)
            elif filename != client.hooks_file or detected.hooks == State.SUPPORTED:
                changes[filename] = (raw, updated)
                entries[filename] = entry
        except (ValueError, KeyError, TypeError, IndexError, RecursionError, AtipSpecError, OSError) as exc:
            conflicts.append(filename)
            reasons[filename] = str(exc)
    if name == "claude" and client.hooks_file in changes and not disconnect:
        entry = entries[client.hooks_file]
        entry.update(offered=list(SECRET_READS), denied=[rule for rule in SECRET_READS if rule in (*_ours(entry), *ours_denied)])
    if disconnect:
        marks = {client.hooks_file: HOOK, client.mcp_file: SERVER, client.instruction_file: re.compile(OURS.pattern.encode()),
                 client.skill_file: re.compile(rb"\batipspec\b"), client.rules_file: re.compile(MARKERS[1].encode())}
        for filename in desired:  # whatever the reason, what stays is said
            if filename not in (*kept, *conflicts) and marks[filename].search(changes.get(filename, (None, raws.get(filename)))[1] or b""):
                kept.append(filename)
        if unknown and name == "claude" and set(SECRET_READS) & set(_denied(raws.get(client.hooks_file), {"offered": SECRET_READS})):
            limitations.append(f"{client.hooks_file} still denies reading files with secrets: nothing here says who asked for it. Take it out by hand if you want.")
    planned = [filename for filename in changes if filename not in (client.rules_file, client.skill_file)]
    applied = bool(changes) and write and not conflicts
    if applied:
        changes[record] = (receipt, None if disconnect else canonical(entries))
        if not disconnect:
            installed.update(f for f in desired if f in changes)
    configured = client.instruction_file in installed and (client.mcp_file in installed or client.hooks_file in installed)
    hooks = client.hooks_file in installed
    if detected.hooks == State.SUPPORTED and not off:
        configured &= hooks
    states = capability_states(
        detected,
        mcp=client.mcp_file in installed,
        hooks=hooks,
        instructions=client.instruction_file in installed,
        name=name,
        rules=bool(client.rules_file) and client.rules_file in installed,
    )
    if off or unread and hooks:
        for key in ("hooks", "session_observation", "execution_events"):
            states[key] = State.UNAVAILABLE if off else State.UNKNOWN
    report = {
        "client": name,
        "scope": "project",
        "available": detected.available,
        "version": detected.version,
        "states": states,
        "limitations": limitations,
        "configured": configured,
        "ok": not conflicts,
        "changes": planned,
        "conflicts": conflicts,
        "reasons": reasons,
        "kept": kept,
        "links": links,
        "applied": applied,
        "skill": {"file": client.skill_file, "installed": client.skill_file in installed},
        **({"rules": {"file": client.rules_file, "installed": client.rules_file in installed}} if client.rules_file else {}),
        "hooks_configured": hooks,
        "upgraded": upgrades,
        "later": later,
        "foreign": [f for f in kept if f not in entries and b"atipspec" not in (raws.get(f) or b"")],
        "events": list(EVENTS[name]) if hooks else [],
    }
    if daily:  # only `init` has asked the client its version, so only it can say whether the hooks act
        report["hooks_present"] = present = present or hooks
        report["hooks_said"] = _hook_state(client, detected, off, unread, present=present, conflict=bool(conflicts),
                                           linked=Path(client.hooks_file).parts[0] in links)
    return report, changes


LABELS = {"claude": "Claude Code", "codex": "Codex"}


def setup_project(root: Path):
    """`atipspec init`: the workspace and, for each client on PATH, hooks, instructions and the skill.
    Every file is checked before any is written; a failure leaves none of them changed."""
    root = root.resolve()
    require(root != Path.home().resolve(), "Run atipspec init inside a project, not in your home folder")
    dot = local(root, ".atipspec")
    again = "then run `atipspec init` again"
    fresh = False
    with setup_lock(root):
        try:
            with suppress(FileExistsError):
                dot.mkdir()
                fresh = True
            new = not (dot / "workspace.json").is_file()
            ws = Workspace.initialize(root)
            found = [name for name in CLIENTS if shutil.which(name)]
            prepared = [_prepare(ws, name, write=True, probe=True, daily=True) for name in found]
            # Another hook of ours in one client's settings leaves only that client out.
            broken = [f"\n  {file}: {clean_text(why)}" for report, _ in prepared
                      for file, why in report["reasons"].items() if file != CLIENTS[report["client"]].hooks_file
                      or why not in ("Conflicting hook", "Edited integration")]
            require(not broken, f"nothing was set up. Fix these files, {again}:" + "".join(broken))
            changes = {file: change for report, own in prepared if report["ok"] for file, change in own.items()}
            try:
                _publish(root, changes)
            except OSError as exc:
                raise AtipSpecError(f"nothing was set up: {exc}. Fix it, {again}.") from exc
        except BaseException:
            if fresh:
                shutil.rmtree(dot, ignore_errors=True)
            raise
    reports = [report for report, _ in prepared]
    pages = 0 if (root / INDEX).exists() else len(list(dot.glob("specs/*.md")))  # the first time that they are read
    from .service import execute

    try:
        execute(ws, "index")
        seen = {agent["provider"] for agent in execute(ws, "agents")}
        left = execute(ws, "status")["specifications"] if pages else []
    except (OSError, ValueError, AtipSpecError, sqlite3.Error) as exc:
        raise AtipSpecError(f"the files were set up, but AtipSpec cannot work here yet: {exc}") from exc
    print("\n".join(map(printable, _summary(ws, reports, bool(changes) or new, seen))))
    if left:
        print(f"Specifications: {len(left)} of {pages} have no code or test that is still here. "
              "See which: atipspec workspace status")
    return 0 if all(report["ok"] for report in reports) else 1


def retire_daily(root: Path):
    """Guided delivery has its own way in: the skill and the block with which `atipspec init` alone said
    otherwise go, while they are as written. What was edited stays, and is named. Returns what to say."""
    said, changes, root = [], {}, root.resolve()
    with setup_lock(root):
        for client in CLIENTS.values():
            for file, instead in ((client.skill_file, None), (client.instruction_file, MCP_INSTRUCTIONS)):
                try:
                    raw = _read(local(root, file))
                    text = (raw or b"").decode("utf-8")
                except (ValueError, AtipSpecError, OSError):  # a link
                    continue
                form = next((f for whole, *_ in pieces.found(text, "workspace" if instead else "skill") if (f := _found(text, whole))), None)
                if instead and form and pieces.settled(text, instead)[0] != instead:
                    continue  # it already is that of a guided project
                if not instead and raw and form == text:
                    changes[file], done = (raw, None), "removed: guided delivery has its own skills"
                elif instead and form:
                    block = instead.replace("\n", "\r\n") if "\r\n" in form else instead
                    changes[file] = (raw, text.replace(form, block).encode("utf-8"))
                    done = "now has the block of a guided project"
                elif raw is not None and (not instead or OURS.search(text)):
                    done = "is not as AtipSpec writes it: kept, review it"
                else:
                    continue
                said.append(f"{file} {done}.")
        _publish(root, changes)
    return said


def _summary(ws, reports, changed, seen=()):
    """``seen``: the clients whose hooks already told something here. Nothing else shows that they act: a company can turn
    them off where this does not look."""
    states = [report["hooks_said"][0] for report in reports]
    ready = ("ready" if set(states) == {"on"} else "only partly set up" if "on" in states else
             "installed, but no assistant is known to run its hooks,")
    head = (f"AtipSpec is {ready} in {ws.root}" if any(report["hooks_present"] for report in reports)
            else f"Only the AtipSpec workspace was prepared in {ws.root}: no assistant got its hooks")
    lines = [head + ("." if changed or not reports else ". Nothing changed.")]
    for report in reports:
        client = CLIENTS[report["client"]]
        state, said = report["hooks_said"]
        parts = [said + " (not seen acting yet)" * (state == "on" and report["client"] not in seen)]
        if state == "on":
            if client.instruction_file not in (*report["kept"], *report["links"]):
                parts.append(f"instructions ({client.instruction_file})")
            if report["skill"]["installed"]:
                parts.append("skill")
        lines.append(f"  {LABELS[report['client']]}: {', '.join(parts)}")
        lines += [f"  {file} was already there and is not from AtipSpec: review it." if file in report["foreign"]
                  else f"  {file} is not as AtipSpec writes it: kept, review it." for file in report["kept"]]
        lines += [f"  {file} is a link, not changed." for file in dict.fromkeys(report["links"])]
        if report["later"]:
            version = max(report["later"].values(), key=pieces.order)
            lines.append(f"  {', '.join(report['later'])}: written by AtipSpec {version}, later than this one ({__version__}): kept. "
                         f"Update the program: {pieces.update(version)}")
    if not reports:
        lines.append("No Claude Code or Codex on PATH. Install one, then run `atipspec init` again.")
    if outer := outer_workspace(ws.root):
        lines.append(f"Warning: this folder is inside the AtipSpec workspace {outer}, whose rules do not apply here.")
    if set(states) - {"off"}:
        if changed:
            lines.append("First time: trust this folder and its hooks when your assistant asks. "
                         "Restart a session that was already open.")
        lines.append("Next: open your assistant here and say what you want to change.")
    return lines
