"""Narrow command-hook adapter for the documented Claude Code and Codex envelopes."""

from __future__ import annotations

import glob
import itertools
import json
import os
import re
import shlex
import subprocess
import tempfile
import time
from contextlib import suppress
from itertools import islice
from pathlib import Path

from ..errors import AtipSpecError
from ..gitrepo import git
from ..trust import canonical, digest
from .approvals import IN_CHAT, approving
from .chat import Message, apart, author, language, no, ours, yes
from .clients import CLIENTS
from .drafts import clashes, draft_of, guided, is_decision, is_page, page
from .effects import ATIPSPEC_READ, ATIPSPEC_STATE, NATIVE, SCRATCH, SHELLS, Effect, classify_tool, command_of
from .given import ROOM, fit
from .quality import PROGRAM
from .remote import Reader
from .specs import SPEC, in_force, only
from .store import Busy, Told, bounded, bounded_command, connect, get, put, view_line, whole_request
from . import chat, tracking, words, writes
from .tracking import call_digest, downloaded, session_id, unpacking
from .index import raise_error
from .naming import chosen, unpasted, wrapped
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


def patched(cwd, patch):
    """What a patch does, in order: (what, the file)."""
    def holds(path, line):
        with suppress(OSError, UnicodeDecodeError, ValueError):
            return line in (cwd / path).read_text(encoding="utf-8").split("\n")
        return False

    return [(op, path) for _, op, path in writes.marks(patch, holds) if path]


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


PUSHES = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose"}  # with these a push is still only that: every other option is not


def said_there(cwd, root, line, ruled=False):
    """Whether a line is one that a person may allow by writing in the chat of Codex. Nothing in it is read as a shell would:
    it is only letters, digits and `_ . / -` in words with one space between them, which every shell gives to the program as
    they are written. It pushes, to a remote and a branch if it names them, or it deletes files that it names one by one and
    that are plain files of the project, through no link. All else is theirs to answer in their terminal; and so is a line that
    deletes where the project has rules (``ruled``): which file each one guards is not read here."""
    if not re.fullmatch(r"[A-Za-z0-9_./-]+(?: [A-Za-z0-9_./-]+)*", line):
        return False
    words = line.split(" ")
    if words[:2] == ["git", "push"]:
        rest = [word for word in words[2:] if word not in PUSHES]
        return len(rest) <= 2 and all(re.fullmatch(r"[A-Za-z0-9][\w.-]*", word) for word in rest[:1]) and all(
            re.fullmatch(r"[A-Za-z0-9][\w./-]*", word) and ".." not in word for word in rest[1:])
    names = [] if ruled else words[2:] if words[:2] == ["git", "rm"] else words[1:] if words[:1] == ["rm"] else []
    names = [word for word in names if word not in ("-q", "--quiet")]

    def own(name):
        path = Path(os.path.normpath(cwd / name))
        return (not name.startswith(("-", "/")) and not any(part.startswith(".") for part in Path(name).parts) and path.is_file() and not path.is_symlink()
                and path.resolve() == Path(os.path.normpath(root.resolve() / path.relative_to(root))) if path.is_relative_to(root) else False)

    return 0 < len(names) <= chat.MOST_NAMED and all(map(own, names))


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


PAGE_PATH = re.compile(r"[\w@+./~-]*\.atipspec/(?:specs|decisions)/[\w.-]+\.md\b")


NO_WRITES = re.compile(r"\s*(?:(?:rm|unlink)(?:\s+-f)?\s+[^\s;&|<>$`(){}*]+|(?:ls|cat|head|tail|readlink|stat|file|wc|git|atipspec|grep)\b[^;&|<>$`(){}\n]*)\s*")


def _through(name, line):
    """Whether a line may write through this link of the temporary folder: it names it from there, or a name there is known only when it runs.
    The rest goes on: a script there may have a link to the packages of the project."""
    return bool(re.search(rf"(?:(?:^|[\s'\"=<>(,;&|])(?:\./)?|\.atipspec/tmp/|\$\{{?(?!PWD\b)\w+\}}?/){re.escape(name)}(?![\w.-])", line)
                or re.search(r"\.atipspec/tmp/?[^\s;&|]*[*?\[$`{]", line))


def _link(ws, cwd, line):
    """A link among what AtipSpec lets anybody write (the pages, the drafts and the temporary files), when this line may write there."""
    if ".atipspec" not in line.lower() or NO_WRITES.fullmatch(line):
        return None
    for folder in [root / ".atipspec" / name for root in map(ws.repository, ws.repos) for name in ("specs", "drafts", "tmp", *(() if guided(root) else ("decisions", "drafts/decisions")))]:
        with suppress(OSError):
            for one in os.scandir(folder) if folder.is_dir() else ():
                if (one.is_symlink() and not Path(os.path.realpath(one.path)).is_relative_to(folder.resolve()) and (
                        folder.name != "tmp" or _through(one.name, line))) or (one.is_file() and one.stat().st_nlink > 1 and _through(one.name, line) and _shared(ws, Path(one.path))):
                    return Path(one.path).relative_to(ws.root).as_posix()
    for word in re.findall(r"[^\s'\";|&<>()=]*\.atipspec/tmp/[^\s'\";|&<>()]+", line):
        with suppress(OSError, ValueError):
            if (not Path(os.path.realpath(cwd / word)).is_relative_to(ws.root / ".atipspec/tmp") or _shared(ws, cwd / word)) and Path(os.path.normpath(cwd / word)).is_relative_to(ws.root / ".atipspec/tmp"):
                return word
    return None


def _says(ws, cwd, line):
    """What a command says that it writes in the project: its files, whether some code on the line does not say it, a program that
    decides it, and the name of a task of the project that writes no source, as long as the project says the same of it."""
    found = writes.said(line)
    refs, code = _places(ws, cwd, sorted(found.files), found.trees)
    return refs, code or found.code, found.program, found.task


MOST_MOVED = 2000


def _places(ws, cwd, names, trees=()):
    """The files of the project that these names are, where they lead. Of a folder that is moved or taken away, all that is in it."""
    refs, code = [], False
    for name in names:
        with suppress(OSError, ValueError):
            place = Path(os.path.realpath(cwd / name))
            if not place.is_relative_to(ws.root):
                continue
            if place.is_dir():
                inside = list(islice((p for p in place.rglob("*") if p.is_file()), MOST_MOVED + 1)) if name in trees and place != ws.root else []
                code |= name in trees and place == ws.root or len(inside) > MOST_MOVED  # more than what can be told
            else:
                inside = [place]
            for one in inside:
                try:
                    refs.append(_scope(ws, cwd, str(one)))
                except AtipSpecError:
                    code = True
    return refs, code


def _named_page(ws, cwd, word):
    with suppress(AtipSpecError, OSError, ValueError):
        return [_scope(ws, cwd, word)]
    return []


# The tools with which an assistant can write to its own session later.
SCHEDULES = re.compile(r"(?i)automat|schedul|cron|wake_?up|heartbeat|remind")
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
    return f"file:{repo}:{page(target.relative_to(root).as_posix(), root)}"


FILE_TOOLS = ("Edit", "Write", "MultiEdit", "Read", "NotebookEdit", "NotebookRead")


def _own_scratch(ws, payload):
    """The folder that the client gives a session for its temporary files, as the client itself says it, or None. What is there
    is nobody's work. One that holds the project, or a person's home, is no such folder."""
    said = payload.get("scratchpad_dir")
    if not isinstance(said, str) or not os.path.isabs(said):
        return None
    # A missing system temp directory must not prevent PostToolUse from setting drafts aside.
    temporary = {os.path.realpath("/tmp"), os.path.realpath("/var/tmp")}
    with suppress(OSError):
        temporary.add(os.path.realpath(tempfile.gettempdir()))
    folder = Path(os.path.realpath(said))
    if len(folder.parts) < 4 or not any(map(folder.is_relative_to, temporary)) or any(place.is_relative_to(folder) or folder.is_relative_to(place) for place in (ws.root, Path.home().resolve())):
        return None
    return folder


def _shared(ws, path):
    """Whether this file has another name in the project: what is written in one is written in the other. A package has names of
    its own files in the cache of its manager, and that is no matter."""
    with suppress(OSError):
        its = path.stat()
        if not path.is_file() or its.st_nlink < 2:
            return False
        with connect(ws) as db:
            names = [ws.repository(ref.split(":")[1]) / ref.split(":", 2)[2] for ref, in db.execute("SELECT id FROM files") if ref.split(":")[1] in ws.repos]
        for repo in ws.repos:
            names += [p for folder in (".claude", ".codex", ".atipspec", ".git") for p in (ws.repository(repo) / folder).glob("*") if p.is_file()]
        for name in names:
            with suppress(OSError):
                if os.path.samestat(its, name.stat()):
                    return True
    return False


def _in_tmp(ws, cwd, file):
    """Whether this is in the folder of temporary files of the project, also where its links lead. A note there is nobody's work."""
    with suppress(OSError, ValueError, TypeError):
        lies, leads = Path(os.path.normpath(cwd / file)), Path(os.path.realpath(cwd / file))
        return any(lies.is_relative_to(tmp) and leads.is_relative_to(os.path.realpath(tmp)) and lies != tmp for tmp in (
            ws.repository(repo) / ".atipspec/tmp" for repo in ws.repos)) and not _shared(ws, leads)
    return False


def _in_scratch(folder, cwd, file):
    return bool(folder) and isinstance(file, str) and Path(os.path.realpath(cwd / file)).is_relative_to(folder)


def _links_out(folder, line):
    """Whether something in this folder leads out of it. Looked at only for a line that takes something away or writes."""
    looked = 0
    with suppress(OSError):
        for place, folders, files in os.walk(folder):
            for name in (*folders, *files):
                looked += 1
                path = os.path.join(place, name)
                if looked > 2000 or os.path.islink(path) and not Path(os.path.realpath(path)).is_relative_to(folder):
                    return True
    return False


def _aside(root, line):
    """Whether a command only copies, moves, makes or removes in the folders of temporary files."""
    with suppress(ValueError):
        words = shlex.split(line)
        if re.search(r"[;&|<>$`(){}*?\n]", line) or len(words) < 2 or words[0] not in ("cp", "mv", "mkdir", "touch", "rm"):
            return False
        names = [w for w in words[1:] if not w.startswith("-")]
        places = names[-1:] if words[0] == "cp" else names
        return bool(places) and all(SCRATCH.search(os.path.normpath(p)) and ".." not in p.split("/") and (
            not os.path.isabs(p) or Path(p).is_relative_to(root)) for p in places)
    return False


# One path, whole: a pattern only in its last name, where it takes a link and not what the link leads to.
REMOVED = re.compile(r"/[\w./@+-]*/[\w.@+-]*\*?[\w.@+-]*")


# A path in a folder of temporary files.
PASSING = re.compile(r"(?<![\w./@+-])(?:/private)?/(?:tmp|var/tmp|var/folders)/[\w./@+-]+")


def _where_it_leads(args, root):
    """The same command with the real place of each temporary path that goes, through a link, into the project: only to judge it."""
    def real(match):
        place, _, name = match[0].rstrip("/").rpartition("/")
        place = os.path.realpath(place)
        return f"{place}/{name}" if Path(place).is_relative_to(root) else match[0]

    line = command_of(args)
    return {**args, "command": PASSING.sub(real, line)} if line and not Path(root).is_relative_to("/tmp") and PASSING.search(line) else args


def _only_removes(folder, names, line):
    """Whether a line does nothing else but remove things of this folder, and run AtipSpec. A link that is inside may lead out of
    it, as those that a browser leaves in its profile: `rm` follows none, unless the path goes through one."""
    if re.search(r"[$`\\{}()<>~#!?\[\]]", line):
        return False  # a path that is not written whole
    try:
        parts = Reader().read(line)
    except ValueError:
        return False
    removes = [part for part in parts if part.program == "rm"]

    def inside(word):
        place, _, name = word.rpartition("/")
        return bool(REMOVED.fullmatch(word)) and name not in ("", ".", "..") and any(word.startswith(n + "/") for n in names) and Path(
            os.path.realpath(place)).is_relative_to(folder)

    return bool(removes) and all(part.written == part.words and part.words[0] == "rm" and not (part.inner or part.targets or part.sources or part.piped)
                                 and all(re.fullmatch(r"-[rRfv]+", w) or inside(w) for w in part.words[1:]) for part in removes) and all(
        part.words == part.written and part.words[0] == "atipspec" and {*part.words[1:2]} & (ATIPSPEC_READ | ATIPSPEC_STATE)
        and not (part.inner or part.targets or part.sources) for part in parts if part.program != "rm")


def _calls_us(line):
    """Whether this line may run a command of AtipSpec, that looks at the work while the rest of the line has not run yet. It is only
    of use when one did: what else has that word in it changes nothing."""
    return bool(re.search(r"(?<![.\w-])atipspec(?![\w-])", line))


def _kept_by(names, line):
    """Whether each variable that a line gives this folder has it for sure when it is used: set once, by itself, and never in another way."""
    place = "|".join(map(re.escape, names))
    given = set(re.findall(rf"(\w+)(?:\[[^\]]*\])?\+?=['\"]?(?:{place})", line))
    return all(re.search(rf"(?:^|[;\n])[ \t]*{var}=['\"]?(?:{place})[\w./@+-]*['\"]?[ \t]*(?:;|\n|&&|$)", line)
               and len(re.findall(rf"\b{var}(?:\[[^\]]*\])?\+?=", line)) == 1
               and not re.search(rf"\b(?:read|unset|mapfile|readarray|for|select|getopts)\b[^;\n|&]*\b{var}\b|\bprintf\s+-v|\beval\b", line) for var in given)


REMOVES = re.compile(r"\b(?:rm|unlink|rmdir|find|shred|truncate)\b")


def _said_scratch(args, folder, said, root):
    """The same command with the temporary folder of the client called as that of AtipSpec: only to judge it."""
    line = command_of(args)
    if not folder or not line:
        return args
    names = [name.rstrip("/") for name in dict.fromkeys(map(str, (said, folder, *([str(folder).removeprefix("/private")] if str(folder).startswith("/private/") else []))))]
    # Not a line that may leave it: with `..` or a pattern that takes it, or by a link that is inside or that the line makes.
    if re.search(r"(?:^|[/\s'\"=])\.\.(?:[/\s'\"`;|&)]|$)|/\.[?*\[{]|\bln['\"]?\s|symlink|\bIFS=", line) or not _kept_by(names, line):
        return args
    if _links_out(folder, line) and not _only_removes(folder, names, line):
        # What it removes may be somewhere else: this folder is not taken for a temporary one.
        for name in names * bool(REMOVES.search(line)):
            line = re.sub(re.escape(name) + r"(?=[/\s'\"`;|&)]|$)", "/with-links", line)
        return {**args, "command": line}
    for name in names:
        line = re.sub(re.escape(name) + r"(?=[/\s'\"`;|&)]|$)", lambda _: f"{root}/.atipspec/tmp/client", line)  # as it is: a path of Windows has `\`
    return {**args, "command": line}


# What a command writes by its text: its redirections, the programs that write what they are told, and the usual calls of a script.
WRITING = re.compile(
    r"(?:(?<![<>=\-0-9&])|(?<=[\s\w'\"]&))>{1,2}\|?\s*(?!&|/dev/|\S*\.atipspec/tmp/|(?:/private)?/tmp/)[\w./~$\"'{]|\b(?:tee|patch|install|rsync|apply_patch|truncate|touch|ed|dd)\b|(?:^|[\s;|&(])(?:cp|mv)\s|"
    r"\b(?:sed|perl)\b[^\n]*\s(?:-\w*i|--in-place)|\bgit\s+(?:apply|am|cherry-pick|revert|merge)\b|\bopen\([^)\n]*,\s*(?:mode\s*=\s*)?['\"][rb]*[wax+]|"
    r"\.write(?:_text|_bytes|lines)?\(|\b(?:write|append)File(?:Sync)?\(|\bcopyFile(?:Sync)?\(|\bshutil\.\w+\(|\bFile\.(?:write|open)\b|\bfile_put_contents\(|\bSet-Content\b|\bOut-File\b")


def _mentioned(ws, cwd, line):
    """The files of the workspace that the text of a command names: those that are there, and those of a program or a
    specification that it may be about to write. The text of what it writes counts too: nothing else says where a script writes."""
    found = set()
    if first := re.match(r"\s*cd\s+([\w@+./~-]+)\s*(?:&&|;|\n)", line):
        cwd = Path(os.path.normpath(cwd / first[1]))
    # What a redirection or the file of a patch names is written whatever its kind, and also when it is not there yet.
    written = [*re.findall(r"(?:(?<![<>=\-0-9&])|(?<=[\s\w'\"]&))>{1,2}\|?\s*['\"]?([\w@+./~-]+)", line), *re.findall(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", line, re.M),
               *re.findall(r"\btee\s+(?:-a\s+)?([\w@+./~-]+)", line), *re.findall(r"\btouch\s+([\w@+./~-]+)", line)]
    for word in dict.fromkeys([*written, *re.findall(r"[\w@+~-]?[\w@+./~-]*\.\w{1,12}\b", line)]):
        path = Path(os.path.normpath(cwd / word))
        if len(word) > 400 or not path.is_relative_to(ws.root) or ".." in Path(word).parts or not (
                word in written or PROGRAM.search(word) or path.is_file() or "specs/" in word or "drafts/" in word or "decisions/" in word):
            continue
        with suppress(AtipSpecError, OSError, ValueError):
            found.add(_scope(ws, cwd, word))
    return sorted(f for f in found if is_page(ws, f) or not f.split(":", 2)[2].startswith(".atipspec/"))[:200]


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


# A line that commits, or that ends what Git left half way.
COMMITS = re.compile(r"""\bgit((?:\s+(?:(?:-[cC]|--git-dir|--work-tree)\s+(?!-)(?:'[^']*'|"(?:\\.|[^"\\])*"|\\.|\$\([^()]*\)|(?!\$\()[^\s'"\\])+|--?[a-zA-Z][\w-]*(?:=(?:"(?:\\.|[^"\\])*"|'[^']*'|[^\s'"])+)?))*)\s+(?:commit(?![-\w])|(?:merge|rebase|cherry-pick|revert|am)\s[^\n;&|]*--(?:cont\w*|resolved)\b)""")
FOLDER = r"""(?:'([^']*)'|"([^"$`]*)"|([^\s'"$`;&|()]+))"""
ONLY_THERE = re.compile(rf"\s*cd\s+{FOLDER}(?:\s+2>\S+)?\s*(?:&&|;|\n)(?!.*\b(?:cd|pushd|popd)\b)(?!.*\s-C\b)", re.DOTALL)


HERE = re.compile(r"""\$(?:PWD\b|\{PWD\}|\(pwd\))|(["']?)\$\(git rev-parse --show-toplevel\)\1(?=[\s;&|)]|$)""")  # wherever the line is by then: the same repository
GOES = re.compile(rf"\s*cd\s+{FOLDER}(?:\s+2>\S+)?\s*")
WELL = re.compile(r"\s*(?:echo|pwd|true|:|export|set)(?:\s[^<>]*)?")  # it always ends well
TEXT = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*["]""")
# What only the shell knows, or a way to go to a folder that is not read here. Only what can move the commit: where the line goes before it...
HIDES = re.compile(r"""\b(?:cd|pushd)\s+(?:-|["']?[^\s;&|]*[$`{\\*?\[])|(?:\bxargs|\s-exec\w*)\s[^;&|\n]{0,300}\bgit\b[^;&|\n]{0,300}\scommit\b|\bGIT_(?:DIR|WORK_TREE)=|\bchdir\b""")
# ... and the options of the command that commits.
ITS_OWN = re.compile(r"""\s-C\s+(?:-|["']?[^\s;&|]*[$`{\\*?\[])|\s--(?:git-dir|work-tree)\b""")
MESSAGE = re.compile(r"""(\s(?:-[a-zA-Z]*m|--message))[\s=]*(?:'[^']*'|"(?:\\.|[^"\\$`])*")""")  # it goes nowhere


def _bare(line):
    """The line without the text of its documents. What follows `<<EOF` in its own line is still a part of it."""
    line, found = line.replace("\\\n", " "), True
    while found:
        line, found = writes.DOCUMENT.subn(lambda text: re.sub(r"<<-?\s*(['\"]?)\w+\1", " ", text[0].partition("\n")[0], count=1), line)
    return line


def _walked(cwd, line):
    """Where each commit of this line may be made when it only goes from one folder to another, or None when that cannot be told for
    sure. What follows `&&` runs only if what goes before it ends well, and nobody knows that yet: from then on it may be in either."""
    def blank(text):  # of the same length. What is between quotes or in a comment says nothing, unless it could be taken for a part of the line
        return ("$" if text[0][0] in "'\"#" and re.search(r"[;&\n$`]|\bcd\b", text[0]) else " ").ljust(len(text[0]))

    bare = re.sub(r"'[^']*'|\"[^\"]*\"|(?<!\S)#[^\n]*|\d?>&\d", blank, line)
    joints = [("", 0, 0), *((joint[0].strip(), *joint.span()) for joint in re.finditer(r"&&\s*|;|\n", bare)), ("", len(line), len(line))]
    parts = [(joint, line[start:end]) for (joint, _, start), (_, end, _) in itertools.pairwise(joints)]
    if (re.search(r"[(){}$`|]|(?<!&)&(?!&)|\b(?:if|for|while|until|case|pushd|popd|eval)\b", bare)
            or sum(bool(GOES.fullmatch(part)) for _, part in parts) != len(re.findall(r"\bcd\b", line))):
        return None
    at, found = {(Path(cwd), True)}, []  # each folder where it may be, and whether what it did last ended well
    for joint, part in parts[:1 + max((n for n, (_, part) in enumerate(parts) if COMMITS.search(part)), default=-1)]:
        runs = {place for place, well in at if well or joint != "&&"}
        at = {(place, well) for place, well in at if joint == "&&" and not well}
        if go := GOES.fullmatch(part):
            to = {place: place / os.path.expanduser(next(filter(None, go.groups()), "")) for place in runs}
            # One by one, as a shell does: Windows finds `nope/../web` also when `nope` is not there.
            there = {place for place, way in to.items() if all(folder.is_dir() for folder in (way, *way.parents))}
            if not there or any(Path(os.path.normpath(way)).is_dir() != (place in there) for place, way in to.items()):
                return None
            # Where that folder is not there, the line stays.
            at |= {(Path(os.path.normpath(to[place])), True) for place in there} | {(place, False) for place in runs - there}
            continue
        for commit in COMMITS.finditer(part):
            names = [os.path.expanduser(next(filter(None, name), "")) for name in re.findall(rf"-C\s+{FOLDER}", commit[1])]
            found += [place.joinpath(*names) for place in runs]
        at |= {(place, well) for place in runs for well in ((True,) if WELL.fullmatch(TEXT.sub(" ", part)) else (True, False))}
    return found


def _commits_in(cwd, line, known=()):
    """The repositories of Git in which this line may commit, or an empty set when it does not. It is the folder that it goes to before
    anything else, the one that each commit names, or where the line is by then. In any other case, where it runs and every folder that it
    names, or all the ones of the workspace (``known``) when only the shell can tell: in a doubt it waits."""
    line = MESSAGE.sub(r"\1", HERE.sub(".", _bare(line))).strip()
    if not (commits := list(COMMITS.finditer(line))):
        return set()
    if known and (HIDES.search(line, 0, commits[-1].end()) or any(ITS_OWN.search(told[1]) for told in commits)):
        return {git(folder, "rev-parse", "--show-toplevel").stdout for folder in known if folder.is_dir()}  # one of the team may not be here
    if re.fullmatch(r"\([^()]*\)", line):
        line = line[1:-1]
    named = [[next(filter(None, name), "") for name in re.findall(rf"-C\s+{FOLDER}", told[1])] for told in commits]
    if one := ONLY_THERE.match(line):
        folders = [next(filter(None, one.groups()), "")]
    elif all(len(names) == 1 for names in named) and not re.search(r"\b(?:cd|pushd|popd)\b", line):
        folders = [names[0] for names in named]
    elif walked := _walked(cwd, line):
        folders = walked
    else:
        folders = [".", *(next(filter(None, name), "") for name in re.findall(rf"(?:\bcd|\bpushd|\s-C)\s+{FOLDER}", line))]
        ways = {Path(cwd)}  # one after another
        for name in folders[1:]:
            ways |= {way for place in ways if (way := Path(os.path.normpath(place / os.path.expanduser(name)))).is_dir()}
        folders += ways
        folders += {os.path.join(*map(os.path.expanduser, pair)) for pair in itertools.permutations(dict.fromkeys(folders), 2)}  # one may be said from another
        if re.search(r"(?:\bcd|\bpushd|\s-C)\s+[\"']?[^\s;&|]*[$`]", line):  # the shell knows which one: any repository that the line names
            words = {word for word in re.split(r"[\s;&|(){}'\"`=,]+", line) if word and "$" not in word}
            folders += [found for word in words for found in glob.glob(os.path.join(cwd, os.path.expanduser(word))) if os.path.exists(os.path.join(found, ".git"))]
    there = {folder.resolve() for name in folders if (folder := Path(cwd) / os.path.expanduser(name)).is_dir()} or {Path(cwd)}
    return {git(folder, "rev-parse", "--show-toplevel").stdout for folder in there}


def _commits_page(ws, cwd, line):
    """The page that this line writes and commits at once, or None. Git would have it before a person accepts it, and from
    then on nothing could tell it from what somebody brought: a branch, a merge, a teammate. In two lines, what they had accepted is
    back in its place when it is committed. What resolves a conflict of Git in it is no different."""
    if "specs" not in line and "decisions" not in line or not COMMITS.search(_bare(line)):
        return None
    said = writes.said(line)  # where a `cd` leaves it in doubt between two folders, both are there: it is the deepest one
    if re.search(r"(?<!git )\bmv\b", line) and any(not re.search(r"(?<!drafts/)(?:specs|decisions)/", name) for name in said.trees):  # the draft, or a file of its own, that takes the place of the page
        said.trees.clear()
    return max((ref for ref in _places(ws, cwd, sorted(said.files - said.trees))[0] if is_page(ws, ref)),
               key=lambda ref: len(ws.repos[ref.split(":")[1]]["path"]), default=None)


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


def _written_here(ws, name, session, paths):
    """Remember what this session writes by itself in a folder that it unpacked: that is code that somebody has read."""
    paths = [Path(os.path.normpath(path)).as_posix() for path in paths if not Path(path).exists()]
    if not paths:
        return
    with connect(ws) as db:
        whole = tuple(n for n in downloaded(db, name, session_id(session)) if n.endswith("/"))
        if found := [OWN + path for path in paths if whole and path.startswith(whole)]:
            downloaded(db, name, session_id(session), found)


def _action(ws, name, tool, args, cwd, session, ended=False, alone=lambda: False, scratch=None, said=None):
    """Classify a tool call from the declared effect table; resolve its file scope. ``alone``: see acts_alone. ``scratch``: the
    temporary folder of the session, that its client calls ``said``."""
    require(isinstance(args, dict), "Unrecognized tool input")
    if tool in SHELLS and tool != "Monitor":
        require(command_of(args), "Missing shell input")
    if tool in FILE_TOOLS and (_in_scratch(scratch, cwd, file := args.get("notebook_path") if tool.startswith("Notebook") else args.get("file_path"))
                               or _in_tmp(ws, cwd, file)):
        if not ended:
            _written_here(ws, name, session, [cwd / file])
        return "inspect", [], [], Effect("read", "inspect")  # it is no part of the work, whatever is done there
    if tool == "apply_patch" and (said := patched(cwd, str(args.get("command") or args.get("input") or ""))) and all(
            _in_tmp(ws, cwd, path.strip()) for _, path in said):
        if not ended:
            _written_here(ws, name, session, [cwd / path.strip() for op, path in said if op == "Add File"])
        return "inspect", [], [], Effect("read", "inspect")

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
            # What was decided goes only with their yes, whoever keeps its text: until then it is in force.
            if _decided(ws, cwd, path) or not (content := _given_back(ws, Path(said[-1]))) or not alone():
                return False
            put(db, tracking.GIVEN_BACK, [*(k for k in known[-199:] if k[:4] != said), [*said, _scope(ws, cwd, path), content]])
        return True

    exists.made, exists.kept, exists.guided = made, kept, lambda path: guided(ws.root / path.partition(".atipspec/")[0])
    if tool in SHELLS and not ended and (link := _link(ws, cwd, str(command_of(args)))):
        raise Refused(f"{link} is a link, and what is written there goes somewhere else. Remove that link first, alone: rm {link}")
    if tool in SHELLS and not ended and (spec := _commits_page(ws, cwd, str(command_of(args)))):
        folder = ws.repos[spec.split(":")[1]]["path"]
        draft, decided = f"{folder}/" * (folder != ".") + draft_of(spec.split(":", 2)[2]), is_decision(spec)
        if clashes(ws, spec) and decided:
            raise Refused("What resolves a conflict of Git in what is decided is not written and committed in one line. Write it, show it, and commit in another one after their yes.")
        if clashes(ws, spec):
            raise Refused("What resolves a conflict of Git in a specification is not written and committed in one line. Write it, show it, and commit in another one after their yes.")
        if decided:
            raise Refused(f"What is decided is not written and committed in one line. Write it in one and commit in the next: what nobody has to accept stays, and the "
                          f"rest waits in {draft} for their yes.")
        raise Refused(f"A specification is not written and committed in one line. Write it in one and commit in the next: what nobody has to accept stays, and the "
                      f"rest waits in {draft} for their yes.")
    known = ()
    if tool not in NATIVE and command_of(args):
        known = _brought(ws, name, session_id(session), cwd, call_digest(tool, args),
                         ended and not args.get("run_in_background"), command_of(args))  # one in the background has only started
    effect = classify_tool(name, tool, _said_scratch(_where_it_leads(args, ws.root), scratch, said, ws.root), cwd.relative_to(ws.root).as_posix(), exists, known)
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
        matches = patched(cwd, patch)
        require(matches, "Missing patch paths")
        matches = [(op, path) for op, path in matches if not _in_tmp(ws, cwd, path.strip())]  # a note among them is no part of the work
        files = sorted({_scope(ws, cwd, path.strip()) for _, path in matches})
        if not ended and not only(ws, files) and any(map(SPEC.fullmatch, files)):
            raise Refused("Change the specification in a patch of its own, before the other files: a person agrees its criteria first.")
        if not ended and not only(ws, files) and any(is_page(ws, f) and in_force(ws, f) for f in files):  # one that is new holds nothing back: it goes to its draft
            raise Refused("Change what was decided in a patch of its own, before the other files: a person says first whether it is.")
        if _goes(ws, cwd, patch):
            action = "delete"
    elif tool in FILE_TOOLS:
        file = args.get("notebook_path") if tool.startswith("Notebook") else args.get("file_path")
        files = [] if _saved_output(name, session, tool, file) else [_scope(ws, cwd, file)]
    new = [path for f in files if not (path := ws.repository(f.split(":")[1]) / f.split(":", 2)[2]).exists()]
    if new and not ended and action == "edit":
        _written_here(ws, name, session, new)
    if not ended and action != "inspect" and any(re.search(r":\.atipspec/specs/", f) and not SPEC.fullmatch(f) for f in files):
        raise Refused("Each specification is one file, .atipspec/specs/CAPABILITY.md, with no folder inside.")
    if not ended and action != "inspect" and any(re.search(r":\.atipspec/(?:drafts/)?decisions/.+/[^/]+\.md$", f) and not guided(ws.repository(f.split(":")[1])) for f in files):
        raise Refused("Each decision is one file, .atipspec/decisions/NAME.md, with no folder inside.")
    return action, files, list(effect.factors), effect


def _decided(ws, cwd, path):
    """Whether this is the page of something that was decided, and not its draft."""
    with suppress(AtipSpecError, OSError, ValueError):
        ref = _scope(ws, cwd, path)
        return is_page(ws, ref) and is_decision(ref) and not DRAFTED.search(_slashed(cwd / path))
    return False


def _one(path):
    """The same for two names of one file that only differ in their capitals, on a disk that takes them for the same."""
    path = os.path.normpath(path)
    with suppress(OSError):
        return os.stat(path).st_ino, path.casefold()
    return path


def _slashed(path):
    return os.path.normpath(path).replace(os.sep, "/")


DRAFTED, ACCEPTED = (re.compile(rf"/\.atipspec/{folder}/[^/]+\.md$") for folder in ("drafts(?:/decisions)?", "specs"))


def _goes(ws, cwd, patch):
    """The files that a patch takes away, by what it does last with each one: one that it writes again after that is only changed. One
    that it moves to the temporary files goes as well. A draft and its specification are two files here, and to drop a draft that
    nobody accepted takes nothing from anybody."""
    ends, now = {}, None
    for op, path in patched(cwd, patch):
        lies = _one(cwd / path)
        if op == "Move to":  # a specification is in its place or it is gone, wherever it goes
            if now and (_in_tmp(ws, cwd, path) or ACCEPTED.search(_slashed(cwd / ends[now][1])) or (
                    not DRAFTED.search(_slashed(cwd / ends[now][1])) and is_page(ws, _scope(ws, cwd, ends[now][1])))):
                ends[now] = (True, ends[now][1])
            continue
        now = lies
        if not _in_tmp(ws, cwd, path):
            ends[lies] = (op == "Delete File", path)
        else:
            ends.setdefault(lies, (False, path))
    return sorted({_scope(ws, cwd, path) for gone, path in ends.values() if gone and not DRAFTED.search(_slashed(cwd / path))})


def _deletes(ws, cwd, args):
    """The files that a line deletes, if it does nothing else and names each one plainly."""
    line, there = str(args.get("command") or args.get("cmd") or ""), cwd / str(args.get("workdir") or args.get("cwd") or "")
    found = re.fullmatch(r"(?:git rm(?: -q)?|rm(?: -f)?)((?: [A-Za-z0-9_.][A-Za-z0-9_./-]*)+)", line)
    with suppress(OSError, ValueError, AtipSpecError):  # a folder, or outside of the project
        return sorted({_scope(ws, there, name) for name in found[1].split()}) if found else []
    return []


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
    options = {"no_channel": lambda: _channel(ws, name, payload).get("no_channel"), "author": lambda turn=None: author(name, {**payload, "prompt_id": turn} if turn else payload), "client_turn": payload.get("prompt_id"), "program": os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-")}
    if event == "Stop":
        # Whether it ends with a question, and whether it showed a person what they decide: the text itself is not kept.
        options.update(message=Message(payload.get("last_assistant_message")), again=payload.get("stop_hook_active") is True,
                       asking=bool(re.search(r"[?？][\s*_)\]»\"'`]*$", str(payload.get("last_assistant_message") or "")[-300:])),
                       courtesy=bool(COURTESY.search(str(payload.get("last_assistant_message") or "")[-300:])))
        _brought(ws, name, session_id(session), cwd, None, False)  # what came out by now, also of a command that failed
    if event == "SessionStart":
        options["source"] = payload.get("source")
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
        if AUTOMATIC.match(prompt):  # the client says no other way that nobody wrote it: see AUTOMATIC
            # Of what it says, only which agents it is of: one that was started here has answered.
            options.update(goal="", asked="", automatic=True, reports=sorted(set(re.findall(r"(?:\bfrom=[\"']|<task-id>\s*)([\w.:-]{1,80})", prompt[:4000])))[:20])
        else:
            options.update(yes=yes(prompt), no=no(prompt), apart=apart(prompt), wrote_in=language(unpasted(prompt)), chosen=[question for _, question in chosen(prompt)],
                           around=wrapped(prompt) and bool(yes(unpasted(prompt))))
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
                                                 lambda: acts_alone(ws, name, payload), _own_scratch(ws, payload), payload.get("scratchpad_dir"))
        correlation = payload.get("tool_use_id")
        # The pages that it names in their own place, and not through a draft.
        text = command_of(args) if tool in SHELLS else str(args.get("file_path") or args.get("input") or args.get("command") or "")
        # Their names are only looked for in a text where no tool says which files it writes: a name may have a space, or any other sign.
        named = [path.strip() for _, path in patched(cwd, text)] if tool == "apply_patch" else [text] if tool in FILE_TOOLS and text else set(PAGE_PATH.findall(text or ""))
        options["pages"] = [f for word in named for f in _named_page(ws, cwd, word) if is_page(ws, f) and not DRAFTED.search(_slashed(cwd / word))]
        options["client_prompt"] = person_sees_prompt(name, payload)
        options["asks_ours"] = event == "PreToolUse" and (tool == "AskUserQuestion" or tool.startswith("request_user_input")) and ours(args)
        if name == "codex" and event == "PreToolUse" and tool in SHELLS and isinstance(args.get("command") or args.get("cmd"), str):
            # The folder that is judged is the one of the session: a call that names another one is not this line.
            options["said_there"] = lambda: (cwd / str(args.get("workdir") or args.get("cwd") or "")).resolve() == cwd.resolve() and said_there(
                cwd, ws.root, args.get("command") or args.get("cmd"), bool(ws.config.get("rules")))
        if event == "PreToolUse" and tool == "request_user_input_async":  # it does not wait: their answer is another message
            options["asks_apart"] = [str(q.get("title")) for q in asked if isinstance(q, dict)] if isinstance(asked := args.get("questions"), list) else []
        options["schedules"] = event == "PreToolUse" and bool(SCHEDULES.search(tool))
        options.update(
            tool=tool,
            effect=effect.effect,
            writes=effect.writes,
            request=call_digest(tool, args),
            background=effect.writes and not files and bool(
                tool == "Monitor" or args.get("run_in_background") or RUNS.search(str(payload.get("tool_response")))
                or _left_running(command_of(args) or "")),
            matches=tool == "apply_patch" and "*** Add File" not in str(args),  # or the client refuses it
            goes=_goes(ws, cwd, str(args.get("command") or args.get("input") or "")) if tool == "apply_patch" else [],
            deletes=_deletes(ws, cwd, args) if tool in SHELLS and action == "delete" else [],
            use=digest(canonical({"session": session, "use": correlation}))[:32] if isinstance(correlation, str) and correlation else None,
            delegation=effect.delegation,
            inherits=effect.delegation and _inherits(tool, args),
            # The name that the client gives to an agent that goes on working: its report comes with it.
            agent_works=effect.delegation and event == "PostToolUse" and isinstance(payload.get("tool_response"), dict)
            and payload["tool_response"].get("status") == "async_launched" and (bounded_command(str(payload["tool_response"].get("agentId") or ""), 80) or "?"),
            files=files,
            factors=factors,
            action=action,
            downloads=[f"{_at(cwd, n)}/" if n.endswith("/") else n for n in effect.downloads],
        )
        line = command_of(args) if tool not in NATIVE else None
        options["calls_us"] = tool in SHELLS and _calls_us(line or "")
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
        elif event == "PreToolUse" and effect.mutation and files:
            options["future"] = lambda: writes.future(tool, args, {f: ws.repository(f.split(":")[1]) / f.split(":", 2)[2] for f in files})
        elif effect.mutation and not files:
            # What a person is asked about when no file is known: the command itself, redacted.
            named = "" if tool in SHELLS else f"{tool}: "
            options["command"] = named + bounded_command(line, LONGEST_COMMAND) if line else tool
        if event == "PreToolUse" and tool not in NATIVE and tool not in SHELLS and not files and tool != "apply_patch":
            named = [] if writes.LOOKS_AT.search(tool) else [v.removeprefix("file://") for k, v in args.items() if isinstance(v, str) and re.search(
                r"(?i)path|file|target|dest|uri", str(k)) and 0 < len(v) < 1000]
            unknown = tool if tool.startswith("mcp__") and not writes.LOOKS_AT.search(tool) else None
            options["says"] = lambda: (*_places(ws, cwd, named), unknown, None)
            options["told"] = f"{tool} " + bounded_command(json.dumps(args, ensure_ascii=False), 600)
        if line and asked is None and effect.writes and not files and event == "PreToolUse":
            options["says"] = lambda: _says(ws, cwd, line)
            options.setdefault("command", bounded_command(line, LONGEST_COMMAND))
        if line and asked is None and effect.writes:
            options["commits"] = _commits_in(cwd / str(args.get("workdir") or ""), line, [ws.repository(repo) for repo in ws.repos])
            options.update(mentions=_mentioned(ws, cwd, line), rewrites=bool(WRITING.search(line)),
                           aside=_aside(ws.root, command_of(_said_scratch(args, _own_scratch(ws, payload), payload.get("scratchpad_dir"), ws.root))))
    elif event == "PostModelRequest":
        usage = payload.get("token_usage")
        tokens = None
        if isinstance(usage, dict):
            values = {k: v for k, v in usage.items() if type(v) is int and v >= 0}
            tokens = values.get("total_tokens")
            if tokens is None and {"input_tokens", "output_tokens"} <= values.keys():
                tokens = values["input_tokens"] + values["output_tokens"]
            if "input_tokens" in values and 0 <= values.get("cached_input_tokens", -1) <= values["input_tokens"]:
                options["cached_input_tokens"] = values["cached_input_tokens"]
                options["uncached_input_tokens"] = values["input_tokens"] - values["cached_input_tokens"]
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
        # No client turn ID (earlier Claude Code versions): the same text in the same session, a moment after,
        # is one submission delivered twice, an inferred identity. See lifecycle.REPEATED.
        correlation = f"prompt:{digest(payload['prompt'].encode())[:24]}"
        options["inferred_identity"] = True
    if isinstance(correlation, str) and correlation:
        options["event_id"] = digest(
            canonical({"name": name, "session": session, "event": event, "id": correlation})
        )
    return handle_event(ws, name, stage, session, **options)


# What a client sends by the way of a request, and no person wrote: the report of an agent, or that something in the background
# ended. No field of the event tells it apart, only how it begins.
# A client may put one line of its own before it ("Another session sent a message:").
AUTOMATIC = re.compile(r"\s*(?:[^\n<]{1,80}:[ \t]*\n)?<(?:agent-message|task-notification|teammate-message|cross-session-message|system-reminder|bash-(?:input|stdout|stderr)|local-command-\w+)\b")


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
    "missing-knowledge": "required workspace context is missing. Ask the person to run atipspec doctor in their terminal and restore missing rules.",
    "insufficient-budget": "the required context does not fit the token budget of the workspace.",
    "unresolved-conflicts": "the workspace records contradict each other. Check status and settle them first.",
    "budget-exceeded": "this task used up a budget of .atipspec/workspace.json. The person can raise it, or finish asks them to end over it.",
}


# How a response ends when it only offers to go on, and has no doubt about what they asked for: the short whole forms.
COURTESY = re.compile(r"(?:^|[.!?\n])[\s*_>¿]*(?:(?:quieres|necesitas|hay) )?(?:algo más|alguna otra cosa)(?: en (?:que|lo que) [^.?\n]{0,30})?\?[\s*_)\]»\"'`]*$|"
                      r"(?:^|[.!?\n])[\s*_>¿]*(?:quieres que (?:haga|mire) algo más|en qué más [^.?\n]{0,30}|(?:(?:is there|do you (?:need|want)) )?anything else(?: i can [^.?\n]{0,30})?|what else [^.?\n]{0,30}|"
                      r"(?:(?:precisa de|quer) )?(?:mais alguma coisa|algo mais)|em que mais [^.?\n]{0,30})\?[\s*_)\]»\"'`]*$", re.IGNORECASE)


def _inherits(tool, args):
    """Whether the agent that this starts begins with the whole conversation: then it is no new reader of the work."""
    turns = args.get("fork_turns") or ("all" if tool == "collaborationspawn_agent" else "none")  # that one does unless it is told otherwise
    return str(turns).strip().casefold() != "none" or args.get("subagent_type") == "fork" or args.get("fork_context") is True


NOT_CHECKED = "AtipSpec: what changed here is not checked yet."
GO_ON = ("If the work is done, check it now: atipspec finish. If something is left, do it or say it in one sentence. "
         "Do not repeat what you already said.")
NOT_AGREED = "AtipSpec: the specification is written and nobody agreed it."
AGREE_NOW = ("If it is complete, run now, alone: {0}. That shows it to them and takes their answer: a yes in the chat is not "
             "recorded. If you asked them something else, or it is not complete, end without repeating what you said.")
NOT_ACCEPTED = "AtipSpec: how this work ends waits for a person."
NOT_SHOWN = "AtipSpec: a person decides this in the chat, and they have not been shown it yet."
NOT_ASKED = ("AtipSpec: nothing waits for their decision now, so a yes to that question would be kept nowhere. Do not end with it. "
             "If the work is done, check it: {0}. It says what they decide, if anything, and how to ask it.")
NOT_STOPPED = ("AtipSpec: nothing waits for their decision now, so a yes to that question would be kept nowhere. If they still want what AtipSpec stopped, try "
               "it again as it was, with nothing else in that call: it is stopped, and it says what to show them. If not, do not end with that question.")
NOT_PROPOSED = ("AtipSpec: nothing is proposed to be decided, so a yes to that question would be kept nowhere. Write it first in .atipspec/drafts/decisions/NAME.md, with a "
                "title that says what is decided: AtipSpec says what to show. If there is nothing to decide, do not end with that question.")
NOT_TAKEN = ("AtipSpec: a yes to that question would be kept nowhere: what is proposed waits in {0}, and no open work of this chat answers for it. To go on with it: {1}. "
             "Then AtipSpec says what to show.")
CONTINUED = {"show": f"{NOT_SHOWN} {{0}}", "again": "AtipSpec: a yes to that would not count yet. {0}", "check": f"{NOT_CHECKED} {GO_ON}", "agree": f"{NOT_AGREED} {AGREE_NOW}", "accept": f"{NOT_ACCEPTED} {AGREE_NOW}", "unasked": NOT_ASKED, "stopped": NOT_STOPPED,
             "undecided": NOT_PROPOSED, "left": NOT_TAKEN, "undo": "AtipSpec: they do not want it. {0}"}
SAID = re.compile("|".join(
    re.escape(words.say(text, lang)).replace(r"\{0\}", {"show": r"(?s:.*)", "again": r"(?s:.*)", "undo": r"(?s:.*)", "left": r"[^\n]+", "unasked": r"atipspec finish[^\n]*"}.get(key, r"atipspec (?:task )?approve(?: [0-9a-f]+)?")).replace(r"\{1\}", r"[^\n]*")
    for lang in ("en", "es", "pt") for key, text in CONTINUED.items()))
ANSWER = re.compile(r"\batipspec\s[^\n]*\bapprove\b")
LONGEST_TEXT = ROOM


def _lines(text):
    """Clean text that keeps its line breaks: a person reads the brief in a permission prompt."""
    text = "\n".join(view_line(line, LONGEST_TEXT) for line in text.split("\n"))
    if len(text) <= LONGEST_TEXT:
        return text
    return text[:LONGEST_TEXT] + f"\n[CUT: the first {LONGEST_TEXT} of {len(text)} characters. See atipspec tasks]"


def explain(reason, line=None, lang=None):
    how = NEXT.get(reason.split(":", 1)[0].strip())
    if how and lang and lang != "en":
        return words.say(how, lang) + (f" {line}" if line else "")
    return f"{reason}: {how}{' ' + line if line else ''}" if how else words.line(reason, lang)


def handle_hook(ws: Workspace, name: str, payload: dict):
    """Never emit an allow decision or override a native permission prompt."""
    event = payload.get("hook_event_name")
    if event == "Stop" and payload.get("agent_id"):
        return {}  # an agent of the session ended, and not the response that the person reads
    if event == "UserPromptSubmit" and SAID.fullmatch(str(payload.get("prompt")).strip()):
        return {}  # what a client makes of what the hook of the end answered: no person asked for it
    try:
        result = _forward(ws, name, event, payload)
        denied = result["blocked"]
        if denied and not result.get("speaks"):  # nobody works on anything yet, and it is read all the same
            with connect(ws) as db:
                result["speaks"] = get(db, "language")
        code = str(result.get("reason"))
        reason = explain(_lines(result.get("reason") or "Workspace policy blocked the action."), result.get("resolve"), result.get("speaks"))
        line = str((payload.get("tool_input") or {}).get("command"))
        if code.startswith("forbidden") and ANSWER.search(line) and "--no-tests" in line:
            reason = ('forbidden: write it as `atipspec approve --no-tests "WHY" ID`, alone on its line. WHY is their reason: up to 400 characters, '
                      "without quotes, `$`, backticks or `\\`.")
        elif code.startswith("forbidden") and re.search(r"\batipspec\s[^\n]*\bassess\b|\bapprove\b[^\n]*(?:--help|-h\b)", line):
            reason = ("forbidden: there is nothing to ask with a command. What a person authorizes goes in the proposal: write the draft, and AtipSpec says what to show. "
                      "Without a draft, make the change with your editor: AtipSpec stops it and says what to ask. Only when a question waits, `atipspec approve` runs, alone on its line.")
        elif code.startswith("forbidden") and ANSWER.search(line):
            reason = ("forbidden: only `atipspec approve` or `atipspec approve ID` runs from here, alone on its line: the client asks "
                      "them then. Any other way to answer is theirs, in their terminal.")
        if code.startswith("unindexed-scope") and SETTINGS.search(str(payload.get("tool_input"))):
            reason = "AtipSpec settings: a person edits this file."
        reason = words.known(reason, result.get("speaks"))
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
        with suppress(Exception), connect(ws) as db:  # a client shows it to a person
            text = reason = words.known(reason, get(db, "language"))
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
            return {"decision": "block", "reason": words.say(CONTINUED[result["go_on"]], result.get("speaks"), *(its if isinstance(its := result.get("ask_with"), list) else [its]))}
        message = notice or (reason if denied else "")
        return {"systemMessage": message} if message else {}
    if not text and not denied:
        return {}
    if not isinstance(event, str) or event not in STAGES:
        return {"systemMessage": reason}
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": fit(text or reason, name)}}
