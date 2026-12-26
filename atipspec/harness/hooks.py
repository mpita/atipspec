"""Narrow command-hook adapter for the documented Claude Code and Codex envelopes."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from contextlib import suppress
from pathlib import Path

from ..errors import AtipSpecError
from ..gitrepo import git
from ..trust import canonical, digest
from .approvals import IN_CHAT, approving
from .clients import CLIENTS
from .effects import NATIVE, SHELLS, classify_tool, command_of
from .specs import SPEC, only
from .store import Busy, Told, bounded, bounded_command, connect, get, put, view_line, whole_request
from . import tracking
from .tracking import call_digest, downloaded, session_id, unpacking
from .index import raise_error
from .naming import unpasted
from .workspace import Workspace, local, require

STAGES = {
    "SessionStart": "session.started",  # one per client session
    "UserPromptSubmit": "turn.started",  # a turn of the open task, never a new task
    "PreToolUse": "pre_action",  # the only stage that can deny a call
    "PostToolUse": "post_action",
    "Stop": "turn.completed",  # end of a response, never task completion
    "Interrupt": "turn.interrupted",
    "SessionEnd": "session.disconnected",
    "PostModelRequest": "usage.reported",  # Codex only: provider-reported token usage
}
# Events each adapter subscribes to. Only documented events of each provider are listed.
EVENTS = {"claude": tuple(event for event in STAGES if event != "PostModelRequest"), "codex": tuple(STAGES)}
SETTINGS = re.compile(r"\.atipspec/(?:workspace(?:\.shared)?|local)\.json\b")
PATCH_PATH = re.compile(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+)$", re.MULTILINE)
# Seconds within which an identical prompt without a turn ID is taken as the same submission.
DUPLICATE_WINDOW = 10
# Permission modes in which Claude Code shows a hook's "ask" to the person, as documented in
# code.claude.com/docs/en/permission-modes. bypassPermissions and dontAsk show no prompt.
PROMPTING_MODES = frozenset({"default", "acceptEdits", "plan", "auto"})


def person_sees_prompt(name, payload):
    """True only when the client will show its permission prompt to a person. Codex hooks cannot
    ask; `claude -p` and the Agent SDK show no dialog (code may answer); an absent or unknown mode
    is not assumed to prompt. Otherwise the decision goes through the explicit CLI."""
    if name != "claude" or payload.get("permission_mode") not in PROMPTING_MODES:
        return False
    return not os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-")


# The only Codex mode known to show a rule's prompt to a person.
RULE_MODES = frozenset({"default"})
TURN_SETTINGS = '"type":"turn_context"'
MANUAL = 'To answer in the chat, they choose "Ask for approval" in Codex (approvals_reviewer = "user").'


def reviewer(ws, payload):
    """Who answers what Codex asks in this session: "user" is a person, another name is an AI, None is not known. Its hooks do
    not say it. Of the file of the session only this setting is read, in the lines that hold no conversation."""
    from .integrations import codex_reviewer

    file, said = payload.get("transcript_path"), None
    if isinstance(file, str) and os.path.isfile(file):
        with suppress(OSError), open(file, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if TURN_SETTINGS in line[:200].replace(" ", ""):
                    with suppress(ValueError, AttributeError):
                        said = json.loads(line).get("payload") or said  # the last one is that of this turn
    if isinstance(said, dict) and isinstance(said.get("approvals_reviewer"), str):
        return said["approvals_reviewer"]
    # A version that does not write it there asks a person, unless its settings say something else.
    return codex_reviewer(ws.root) or ("user" if said else None)


def acts_alone(ws, name, payload):
    """Whether the person chose that this client works without asking for each action. Never a reason to skip a decision
    that is theirs: only to leave for the end what Git gives back."""
    if name == "claude":
        return payload.get("permission_mode") == "auto" and person_sees_prompt(name, payload)
    return payload.get("permission_mode") in RULE_MODES and reviewer(ws, payload) not in ("user", None)


def _rules_changed(ws):
    """When the installed rules of Codex last changed, in seconds, or None when they are not intact."""
    from .integrations import rules_intact

    path = local(ws.root, CLIENTS["codex"].rules_file)
    if not rules_intact(ws, "codex"):
        return None
    stat = path.stat()
    return max(stat.st_mtime, stat.st_ctime)


def _channel(ws, name, payload):
    """How this client asks the person about an approval command, and why it cannot."""
    if name == "claude":
        return {"channel": "ask" if person_sees_prompt(name, payload) else None}
    if payload.get("permission_mode") not in RULE_MODES:
        return {"channel": None, "no_channel": "In this permission mode it is not certain that Codex asks a person."}
    changed = _rules_changed(ws)
    if changed is None:
        return {"channel": None, "no_channel": "The rule that makes Codex ask is missing or was edited: run atipspec connect codex."}
    if (who := reviewer(ws, payload)) != "user":
        return {"channel": None, "no_channel": ("In this session another AI answers what Codex asks" if who else
                "It is not certain that a person answers what Codex asks in this session")
                + f", and only a person can approve. {MANUAL}"}
    return {"channel": "rule", "rules_changed": changed}


# A longer command is stored cut, and says so.
LONGEST_COMMAND = 20_000


class Refused(AtipSpecError):
    """A refusal whose text is written here for the model: it holds no payload and no local path."""


OUTSIDE = (
    "is outside the workspace, where AtipSpec cannot check it, so the call is refused. Use a path inside the "
    "workspace (.atipspec/tmp/ for scratch files and reports), or ask the person to do it or to register that "
    "repository."
)


def _inside(ws, path, what):
    """The path relative to the workspace, also when the client spells the workspace through a link.
    Links and `..` inside the workspace are left as they are for `local` to refuse."""
    if path.is_relative_to(ws.root) and Path(os.path.normpath(path)).is_relative_to(ws.root):
        return path.relative_to(ws.root).as_posix()
    resolved = path.resolve()
    if resolved.is_relative_to(ws.root):
        return resolved.relative_to(ws.root).as_posix()
    raise Refused(f"{what} {OUTSIDE}")


def _scope(ws: Workspace, cwd: Path, name: str):
    """Select the most specific repository, validating every path component first."""
    require(isinstance(name, str) and name and "#" not in name, "Expected a file path")
    relative = _inside(ws, cwd / name, "That path")
    try:
        target = local(ws.root, relative)
    except AtipSpecError as exc:
        raise Refused("That path goes through a link or uses `..`. Name the file by its plain path inside "
                      "the workspace.") from exc
    if target.is_dir():
        raise Refused("That path is a folder and this tool works on files. Name a file inside it.")
    candidates = [
        (len(root.parts), repo, root) for repo in ws.repos if target.is_relative_to(root := ws.repository(repo))
    ]
    _, repo, root = max(candidates)
    return f"file:{repo}:{target.relative_to(root).as_posix()}"


def _saved_output(name, session, tool, file):
    """Claude Code saves the long output of a call in the session's own folder and tells the agent to read it."""
    if name != "claude" or tool != "Read" or not isinstance(file, str):
        return False
    path = Path(file)
    folder = path.parent
    return (".." not in path.parts and folder.name == "tool-results" and folder.parent.name == session
            and folder.parent.parent.parent == Path.home() / ".claude" / "projects")


# What a build makes again. Being ignored by Git is not enough: so are the databases and the files people uploaded.
CACHES = {"node_modules", "__pycache__", ".next", ".nuxt", ".turbo", ".parcel-cache", ".angular", ".pytest_cache", ".mypy_cache", ".ruff_cache",
          ".tox", ".gradle", ".cache"}
# In these people leave things too. What can be seen to be of a person in them is asked, and nothing else.
OUTPUTS = {"dist", "build", "out", "target", "coverage", "htmlcov", "bin", "obj", "_build"}
MADE_AGAIN = CACHES | OUTPUTS
# Databases, dumps, copies, documents and keys.
THEIRS = re.compile(
    r"(?i)(?:\.(?:db|sqlite\w*|mdb|rdb|sql|dump|bak|tsv|parquet|docx?|xlsx?|pptx?|od[tsp]|rtf|pdf|pages|numbers|pem|key|p12|pfx|jks|keystore|kdbx|ipynb|psd|blend)|(?<!jacoco)\.csv)"
    r"(?:-\w+|\.(?:gz|bz2|xz|zst|zip))?$|^(?:pg_version|ibdata\d+|wiredtiger|\.env.*|id_(?:rsa|dsa|ecdsa|ed25519))$|(?:backup|dump).*\.(?:tar|t?gz|bz2|xz|zst|zip|7z)$")
# A text is of a person as well, unless a tool gives that name to it or to its folder.
BY_TOOLS = re.compile(
    r"(?i)(?:^|/)(?:(?:[\w-]*classes|generated|intermediates|outputs/(?:logs|mapping)|(?:surefire|failsafe)-reports|meta-inf|_sources|[^/]+\.(?:egg|dist)-info|"
    r"cmakefiles|testing/temporary|(?:debug|release)/build)/|"
    r"(?:robots|humans|ads|llms[\w-]*|(?:[^/]*[._-]|third-?party-?|3rdparty)?(?:licen[cs]es?|copyright|notices?|legal)(?:[._-](?:apache|mit|bsd|electron|[0-9a-f]{8}))*|copying|changelog|[^/]*checksums|output|cmakecache|install_manifest|__next[^/]*|"
    r"[^/]*\.filelist\w*)\.(?:txt|md)$)")
LOOKING, MOST = 1.0, 50_000  # seconds, and files


# What goes on after its client says that a command ended: by its line, or by what the client answers.
BACKGROUND = re.compile(r"(?<![&<>|])&(?![&>])|\b(?:nohup|setsid|disown|coproc|systemd-run|Start-(?:Process|Job))\b|"
                        r"\b(?:docker|podman)\b.*\s(?:-d|--detach)\b|\b(?:tmux|screen)\b.*\s-\w*d")
RUNS = re.compile(r"backgroundTaskId|Process running with session ID")
# Text, unless a shell runs it.
QUOTED = re.compile(r"(?P<shell>(?<![\w.-])(?:(?:ba|z|da|k)?sh(?: +[\w-]+){0,5}|eval) +)?(?:'[^']*'|\\.|"
                    r"\"(?:\\.|[^\"\\])*\"|<<-?[ \t]*(['\"]?)(\w+)\2(?P<on>[^\n]*)\n(?:.*?\n)?\s*\3(?!\S))", re.DOTALL)


def _left_running(line):
    """Whether this line leaves something running. A shell that waits for all that it started does not."""
    line = QUOTED.sub(lambda text: text[0] if text["shell"] else "''" + (text["on"] or ""), line)
    waited = "(" not in line and re.search(r"[&;\n]\s*wait\s*$", line)
    return bool(BACKGROUND.search(re.sub(r"(?<!&)&(?!&)", ";", line) if waited else line))


WRITTEN = re.compile(r"(?i)\.(?:(?:ba|z|fi)?sh|py|rb|pl|ps1|m?js|ts|bat|cmd|php|lua)$")


def _script(path):
    """A build leaves programs in the first level of bin/, and people the scripts that they write."""
    with open(path, "rb") as file:
        return bool(WRITTEN.search(path.name)) or file.read(2) == b"#!"


def _of_a_person(place):
    """What a person seems to have left in this folder, as far as names tell and in little time: None when there is no time."""
    until, found = time.monotonic() + LOOKING, []
    for folder, inner, files in os.walk(place, onerror=raise_error):
        if time.monotonic() > until:
            return None
        inner[:] = [f for f in inner if f not in CACHES | {".venv", "venv", "_deps"}]
        inside = Path(os.path.relpath(folder, place)).as_posix() + "/"
        found += [os.path.join(folder, f) for f in inner if f in ("local", "pgdata") and not BY_TOOLS.search(inside) or f == ".git"]
        for file in files:
            stem, _, kind = file.rpartition(".")
            text = kind.lower() in ("md", "txt") and not BY_TOOLS.search(inside + file)
            text = text or folder == os.fspath(place) and place.name == "bin" and (place / file).is_file() and _script(place / file)
            if (THEIRS.search(file) or text or file == ".git") and not (
                    kind in ("txt", "pdf") and {f"{stem}.html", f"{stem}.tex", f"{stem}.log"} & set(files)):  # made with it
                found.append(os.path.join(folder, file))
    return found


def _copies(place, found):
    """Whether each of these is what a file that Git keeps holds: a build copies those as they are."""
    if len(found) > 1000 or not all(map(os.path.isfile, found)) or sum(map(os.path.getsize, found)) > 50_000_000:
        return False
    kept = {line.split()[1] for line in git(place, "ls-files", "-s", "--", ":/").stdout.splitlines()}
    held = git(place, "hash-object", "--", *found).stdout.split()
    return len(held) == len(found) and kept.issuperset(held)


def _made_again(ws, path):
    """Whether a build makes this folder again: by its name, with nothing in it that Git keeps or that is of a person."""
    if path.name not in MADE_AGAIN or path.is_symlink() or path == ws.root or not path.resolve().is_relative_to(ws.root):
        return False
    try:
        if git(ws.root, "check-ignore", "-q", "--", ".").returncode != 1:
            return False  # no repository, or one around it that ignores the workspace whole and tells nothing of it
        ignored = git(path.parent, "check-ignore", "-q", "--", path.name)
        return ignored.returncode == 0 and git(path.parent, "ls-files", "--", path.name).stdout == b"" and (
            path.name in CACHES or (found := _of_a_person(path)) == [] or bool(found) and _copies(path.parent, found))
    except (OSError, subprocess.SubprocessError):
        return False


def _given_back(ws, path):
    """The content of this file, if Git gives it back as it is: the latest commit holds the same."""
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ws.root):
        return None
    try:
        kept = git(path.parent, "rev-parse", "-q", "--verify", f"HEAD:./{path.name}").stdout.strip()
        return digest(path.read_bytes()) if kept and kept == git(path.parent, "hash-object", "--", path.name).stdout.strip() else None
    except (OSError, subprocess.SubprocessError):
        return None


# A line that only downloads, and says where: what is not there afterwards was not brought. Anything else in it (another command, an
# option that is not here) may leave the file in another place.
SURE = re.compile(r"\s*(?:curl|wget)(?: +(?:-[fsSLkqoO]+|--(?:fail|silent|location)|[\w./~][\w./~-]*|([\"']?)https?://[^\s\"'$`;&|<>()\\]+\1))+\s*")


def _at(cwd, name):  # with `/` also on Windows, as the lines of a shell write it
    return Path(os.path.normpath(cwd / os.path.expanduser(name))).as_posix()


def _came_out(ws, folders, since):
    """What appeared in these folders since a command started. A folder with nothing older, other than the workspace, is
    named whole and ends in "/": so is every one of them when there is too much to name."""
    found, older, seen = [], {os.fspath(p) for p in (ws.root, *ws.root.parents)}, 0
    folders = [f for f in folders if f.endswith("/")]
    for place in folders:
        for folder, folders_, files in os.walk(place):
            folders_[:] = [f for f in folders_ if f not in (".git", "node_modules", ".atipspec")]
            for file in files:
                seen += 1
                with suppress(OSError):
                    # Its own date may be the one of the archive; the other one is when it got here, but not in Windows.
                    if max((s := os.lstat(f"{folder}/{file}")).st_ctime, s.st_mtime * (os.name == "nt")) > since - 0.02:
                        found.append(Path(folder, file))
                    else:
                        older.update(map(os.fspath, (Path(folder), *Path(folder).parents)))
            if seen > MOST:
                return folders
    whole = {next((f"{p.as_posix()}/" for p in reversed(file.parents) if os.fspath(p) not in older and any(
        p.is_relative_to(place) for place in folders)), file.as_posix()) for file in found}
    return sorted(whole) if len(whole) <= 1000 else folders


OWN = "written here:"
# A line that runs one script, and nothing in it hides another.
SCRIPT = re.compile(r"\s*(?:(?:(?:ba|da|z)?sh|python3?|node|ruby|perl) +|(?=\S*/))([\w./~][\w./~-]*)(?: +[\w./=:,@%+-]+)*\s*")


def _brought(ws, name, session, cwd, request, ended, line=""):
    """The files that the commands of this session brought from elsewhere, as a line that runs in ``cwd`` names them."""
    with connect(ws) as db:
        for _, since, folders in unpacking(db, name, session, request if ended else None):
            came = _came_out(ws, folders, since)
            downloaded(db, name, session, came, {n for n in downloaded(db, name, session) if n.startswith(tuple(OWN + c for c in came))})
        known = downloaded(db, name, session)
    script = (run := SCRIPT.fullmatch(line)) and _at(cwd, run[1])
    own = f"{OWN}{script}" in known  # then it does not matter where it is
    known = {n for n in known if not n.startswith(OWN) and not (own and n.endswith("/") and script.startswith(n))}

    def near(path):
        way = os.path.relpath(path, cwd).replace(os.sep, "/")
        return "./" * path.endswith("/") if not way.strip("./") else f"./{way}{'/' * path.endswith('/')}"  # or the line runs inside it

    return {way for n in known for way in ((n, near(n)) if os.path.isabs(n) else (n,))} - {""}


def _action(ws, name, tool, args, cwd, session, ended=False, alone=lambda: False):
    """Classify a tool call from the declared effect table; resolve its file scope. ``alone``: see acts_alone."""
    require(isinstance(args, dict), "Unrecognized tool input")
    if tool in SHELLS and tool != "Monitor":
        require(command_of(args), "Missing shell input")

    def exists(path):
        target = Path(os.path.normpath(cwd / path))
        return target.is_relative_to(ws.root) and target.exists()

    def made(path):
        said = [name, session_id(session), call_digest(tool, args), os.path.normpath(cwd / path)]
        with connect(ws) as db:
            known = get(db, "made_again", [])
            if ended:
                return said in known  # it is gone: what was said of it when it was there
            found = _made_again(ws, Path(said[-1]))
            if found != (said in known):
                put(db, "made_again", [*(k for k in known[-19:] if k != said), *[said] * found])
        return found

    def kept(path):
        """To delete it loses nothing, and the person asked not to be asked for each step: it is said at the end instead."""
        said = [name, session_id(session), call_digest(tool, args), os.path.normpath(cwd / path)]
        with connect(ws) as db:
            known = get(db, tracking.GIVEN_BACK, [])
            if ended:
                return said in [entry[:4] for entry in known]
            if not (content := _given_back(ws, Path(said[-1]))) or not alone():
                return False
            put(db, tracking.GIVEN_BACK, [*(k for k in known[-199:] if k[:4] != said), [*said, _scope(ws, cwd, path), content]])
        return True

    exists.made, exists.kept = made, kept
    known = ()
    if tool not in NATIVE and command_of(args):
        known = _brought(ws, name, session_id(session), cwd, call_digest(tool, args),
                         ended and not args.get("run_in_background"), command_of(args))  # one in the background has only started
    effect = classify_tool(name, tool, args, cwd.relative_to(ws.root).as_posix(), exists, known)
    if (effect.unpacks or effect.downloads) and not ended:
        line, places = command_of(args), [f"{_at(cwd, f)}/" for f in effect.unpacks]
        if SURE.fullmatch(line) and not args.get("run_in_background"):
            places += [_at(cwd, w) for n in effect.downloads if n not in known for w in (
                [w for w in line.split() if w.rpartition("/")[2] == n and "://" not in w] or [n])]
        with connect(ws) as db:
            unpacking(db, name, session_id(session), call_digest(tool, args), places, effect.downloads)
    files = []
    action = effect.action
    if tool == "apply_patch":
        patch = args.get("command") or args.get("input") or ""
        require(isinstance(patch, str), "Invalid patch input")
        matches = PATCH_PATH.findall(patch)
        require(matches, "Missing patch paths")
        files = sorted({_scope(ws, cwd, path.strip()) for _, path in matches})
        if not ended and any(map(SPEC.fullmatch, files)) and not only(files):
            raise Refused("Change the specification in a patch of its own, before the other files: a person agrees its criteria first.")
        if any(op == "Delete File" for op, _ in matches):
            action = "delete"
    elif tool in ("Edit", "Write", "MultiEdit", "Read", "NotebookEdit", "NotebookRead"):
        file = args.get("notebook_path") if tool.startswith("Notebook") else args.get("file_path")
        files = [] if _saved_output(name, session, tool, file) else [_scope(ws, cwd, file)]
    new = [path for f in files if not (path := ws.repository(f.split(":")[1]) / f.split(":", 2)[2]).exists()]
    if new and not ended and action == "edit":
        with connect(ws) as db:
            whole = tuple(n for n in downloaded(db, name, session_id(session)) if n.endswith("/"))
            downloaded(db, name, session_id(session), [OWN + p for p in map(Path.as_posix, new) if p.startswith(whole)])
    if not ended and action != "inspect" and any(re.search(r":\.atipspec/specs/", f) and not SPEC.fullmatch(f) for f in files):
        raise Refused("Each specification is one file, .atipspec/specs/CAPABILITY.md, with no folder inside.")
    return action, files, list(effect.factors), effect


def _forward(ws, name, event, payload):
    from .lifecycle import handle_event

    session = payload.get("session_id")
    require(
        name in CLIENTS
        and event in EVENTS[name]
        and isinstance(session, str)
        and re.fullmatch(r"[a-zA-Z0-9.:_-]{1,160}", session),
        "Invalid hook source",
    )
    cwd = ws.root / _inside(ws, Path(payload.get("cwd", ws.root)), "The directory this call runs in")
    local(ws.root, cwd.relative_to(ws.root).as_posix())
    options = {}
    if event == "Stop":
        # Only whether it ends with a question: the text itself is not kept.
        options.update(again=payload.get("stop_hook_active") is True,
                       asking=bool(re.search(r"[?？][\s*_)\]»\"'`]*$", str(payload.get("last_assistant_message") or "")[-300:])))
        _brought(ws, name, session_id(session), cwd, None, False)  # what came out by now, also of a command that failed
    stage = STAGES[event]
    turn = payload.get("turn_id") or payload.get("prompt_id")
    correlation = turn if event in ("UserPromptSubmit", "Stop", "Interrupt", "PostModelRequest") else None
    if isinstance(turn, str) and re.fullmatch(r"[\w.:-]{1,160}", turn):
        # Correlate turns without retaining provider identifiers.
        options["turn"] = digest(canonical({"name": name, "session": session, "turn": turn}))[:32]
    if event == "UserPromptSubmit":
        prompt = payload.get("prompt")
        require(isinstance(prompt, str), "Missing objective")
        # Bounded and redacted, for whoever goes on with it. Never open transcript_path or store other conversation fields.
        options["goal"] = bounded(unpasted(prompt).split("\n")[0])
        options["asked"] = whole_request(unpasted(prompt))
        if isinstance(correlation, str) and correlation:
            # Claude Code reuses the ID of the running turn for a prompt that waits: the same delivery
            # is the same ID with the same text.
            correlation = f"{correlation}:{digest(prompt.encode())[:24]}"
    elif event in ("PreToolUse", "PostToolUse"):
        tool = payload.get("tool_name")
        require(isinstance(tool, str) and re.fullmatch(r"[\w.:-]{1,200}", tool), "Invalid tool name")
        args = payload.get("tool_input")
        action, files, factors, effect = _action(ws, name, tool, args, cwd, session, event == "PostToolUse",
                                                 lambda: acts_alone(ws, name, payload))
        correlation = payload.get("tool_use_id")
        options["client_prompt"] = person_sees_prompt(name, payload)
        options.update(
            tool=tool,
            effect=effect.effect,
            writes=effect.writes,
            request=call_digest(tool, args),
            background=effect.writes and not files and bool(
                tool == "Monitor" or args.get("run_in_background") or RUNS.search(str(payload.get("tool_response")))
                or _left_running(command_of(args) or "")),
            matches=tool == "apply_patch" and "*** Add File" not in str(args),  # or the client refuses it
            delegation=effect.delegation,
            files=files,
            factors=factors,
            action=action,
            downloads=[f"{_at(cwd, n)}/" if n.endswith("/") else n for n in effect.downloads],
        )
        line = command_of(args) if tool not in NATIVE else None
        asked = approving(args.get("command") or args.get("cmd")) if tool in SHELLS and tool != "Monitor" and not (
            args.get("run_in_background")) else None
        if asked is not None:
            options.update(approving=asked["key"], option=asked["option"], why=asked["reason"], line=" ".join(line.split()),
                           **_channel(ws, name, payload))
            if isinstance(correlation, str) and correlation:
                options["call"] = digest(canonical({"session": session, "call": correlation}))[:32]
            if name == "codex" and event == "PostToolUse":
                # Codex also reports commands that failed: the line of the CLI shows that this one ran.
                options["ran"] = IN_CHAT in str(payload.get("tool_response"))
        elif effect.mutation and not files:
            # What a person is asked about when no file is known: the command itself, redacted.
            named = "" if tool in SHELLS else f"{tool}: "
            options["command"] = named + bounded_command(line, LONGEST_COMMAND) if line else tool
    elif event == "PostModelRequest":
        usage = payload.get("token_usage")
        tokens = None
        if isinstance(usage, dict):
            values = {k: v for k, v in usage.items() if type(v) is int and v >= 0}
            tokens = values.get("total_tokens")
            if tokens is None and {"input_tokens", "output_tokens"} <= values.keys():
                tokens = values["input_tokens"] + values["output_tokens"]
        options["tokens"] = tokens
        options["status"] = payload.get("status") if payload.get("status") in ("completed", "failed", "cancelled") else None
        if isinstance(correlation, str) and correlation:
            # A response makes several requests, all with its turn ID: what each one measured tells them apart.
            correlation = f"{correlation}:{digest(canonical([usage, options['status']]))[:24]}"
    elif event == "SessionEnd":
        reason = payload.get("reason")
        options["end_reason"] = reason if isinstance(reason, str) and re.fullmatch(r"[a-z_]{1,40}", reason) else None
    if event == "Stop" and isinstance(correlation, str) and correlation:
        # A response that went on because of a hook ends again with the same turn: it is another end, with other last words.
        correlation = f"{correlation}:{options['again']}:{digest(str(payload.get('last_assistant_message')).encode())[:24]}"
    if event == "UserPromptSubmit" and not (isinstance(correlation, str) and correlation):
        # No client turn ID (earlier Claude Code versions): the same text in the same session within
        # the same 10-second window is one submission delivered twice, an inferred identity.
        window = int(time.time() // DUPLICATE_WINDOW)
        correlation = f"prompt:{digest(payload['prompt'].encode())[:24]}:{window}"
        options["inferred_identity"] = True
    if isinstance(correlation, str) and correlation:
        options["event_id"] = digest(
            canonical({"name": name, "session": session, "event": event, "id": correlation})
        )
    return handle_event(ws, name, stage, session, **options)


# What each short policy reason means for the client and how to go on. The reason itself stays first.
NEXT = {
    "authorization-required": "a person decides before this runs.",
    "forbidden": "this action or file is never available to a client. Leave it to the person.",
    "clarification": "the request is ambiguous. Ask the person what exactly has to change.",
    "outside-declared-scope": "this task declared its files and this one is not among them. Ask the person to change the "
    "scope (atipspec task scope). What it already changed there is undone, or finish asks them to accept it.",
    "concurrent-file-change": "this file changed after this session last saw it. Read it again; to accept its current "
    "content, checkpoint and resume the task.",
    "stale-reference": "the branch changed, or a repository this task relies on, and its work belongs to what there was "
    "before. Reading still works. To go on here, the person reviews the change and runs this in their terminal:",
    "dependency-changed": "a repository this task depends on changed. Reading still works. To go on, the person reviews "
    "the change and runs this in their terminal:",
    "unindexed-scope": "the file is not in the index (ignored, too large or not text), so its change could not be "
    "verified. Ask the person.",
    "missing-knowledge": "required workspace context is missing. Check status and run doctor.",
    "insufficient-budget": "the required context does not fit the token budget of the workspace.",
    "unresolved-conflicts": "the workspace records contradict each other. Check status and settle them first.",
    "budget-exceeded": "this task used up a budget of .atipspec/workspace.json. The person can raise it, or finish asks them to end over it.",
}


NOT_CHECKED = "AtipSpec: what changed here is not checked yet."
GO_ON = ("If the work is done, check it now: atipspec finish. If something is left, do it or say it in one sentence. "
         "Do not repeat what you already said.")
ANSWER = re.compile(r"\batipspec\s[^\n]*\bapprove\b")
# Clients take up to 10,000 characters from a hook.
LONGEST_TEXT = 9000


def _lines(text):
    """Clean text that keeps its line breaks: a person reads the brief in a permission prompt."""
    text = "\n".join(view_line(line, LONGEST_TEXT) for line in text.split("\n"))
    if len(text) <= LONGEST_TEXT:
        return text
    return text[:LONGEST_TEXT] + f"\n[CUT: the first {LONGEST_TEXT} of {len(text)} characters. See atipspec tasks]"


def explain(reason, line=None):
    how = NEXT.get(reason.split(":", 1)[0].strip())
    return f"{reason}: {how}{' ' + line if line else ''}" if how else reason


def handle_hook(ws: Workspace, name: str, payload: dict):
    """Never emit an allow decision or override a native permission prompt."""
    event = payload.get("hook_event_name")
    if event == "UserPromptSubmit" and str(payload.get("prompt")).strip() == f"{NOT_CHECKED} {GO_ON}":
        return {}  # what a client makes of what the hook of the end answered: no person asked for it
    try:
        result = _forward(ws, name, event, payload)
        denied = result["blocked"]
        reason = explain(_lines(result.get("reason") or "Workspace policy blocked the action."), result.get("resolve"))
        line = str((payload.get("tool_input") or {}).get("command"))
        if reason.startswith("forbidden") and ANSWER.search(line) and "--no-tests" in line:
            reason = ('forbidden: write it as `atipspec approve --no-tests "WHY" ID`, alone on its line. WHY is their reason: up to 400 characters, '
                      "without quotes, `$`, backticks or `\\`.")
        elif reason.startswith("forbidden") and ANSWER.search(line):
            reason = ("forbidden: only `atipspec approve` or `atipspec approve ID` runs from here, alone on its line and after their "
                      "yes in the chat. Any other way to answer is theirs, in their terminal.")
        if reason.startswith("unindexed-scope") and SETTINGS.search(str(payload.get("tool_input"))):
            reason = "AtipSpec settings: a person edits this file."
        text = result.get("text", "")
        notice = result.get("notice", "")
        require(isinstance(denied, bool) and isinstance(text, str), "Invalid hook response")
        asks = result.get("ask") is True and isinstance(result.get("brief"), str)
        brief = result.get("brief") or ""
    except Exception as exc:  # noqa: BLE001 - any event failure must deny a pending tool call
        if event == "Stop" and isinstance(exc, Busy):
            return {}  # the next event settles it, and it says nothing to a person
        denied, asks, brief, notice, result = True, False, "", "", {}
        # Never leak hook payloads, local paths or tracebacks to either model.
        text = reason = str(exc) if isinstance(exc, (Refused, Told)) else (
            "AtipSpec could not validate the event. Check workspace status and run doctor.")
    if event == "PreToolUse" and (asks or denied):
        # The client asks the person in its own permission prompt; only the person can let it run.
        return {
            "hookSpecificOutput": {
                "hookEventName": event,
                "permissionDecision": "ask" if asks else "deny",
                "permissionDecisionReason": _lines(brief) if asks else reason,
            }
        }
    if event == "PreToolUse" and notice:
        return {"systemMessage": _lines(notice)}
    if event in ("SessionEnd", "Interrupt", "PostModelRequest"):
        return {}
    if event == "Stop":
        if result.get("go_on"):  # once: the assistant checks what it did, and nobody has to ask for it
            return {"decision": "block", "reason": f"{NOT_CHECKED} {GO_ON}"}
        message = notice or (reason if denied else "")
        return {"systemMessage": message} if message else {}
    if not text and not denied:
        return {}
    if not isinstance(event, str) or event not in STAGES:
        return {"systemMessage": reason}
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text or reason}}
