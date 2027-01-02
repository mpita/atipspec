"""What happened in a conversation with the real Claude Code or Codex, from the file that each client keeps of it.

Both are read as the same thing: a list of turns, and in each one what was written to the assistant, what it answered, which files
it opened and changed, which commands it ran, whether the context was compacted before, and the tokens of each request to the model.

Written for Claude Code 2.1.358 and Codex 0.180.0. Neither format is documented, and either may change: a file where nothing is
found says so (see ``read``) instead of looking like a conversation where nothing happened. ``show`` hides what looks like a secret.

    python -m scripts.trials.transcripts FOLDER     the conversations that were held in a project
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import unicodedata
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from atipspec.harness.store import clean_text


@dataclass
class Tokens:
    """Of one request to the model. ``entered`` is all that it was given, also what the client had in its cache."""

    entered: int = 0
    cached: int = 0
    written: int = 0
    at: str = field(default="", compare=False)  # when, as the client wrote it


@dataclass
class Turn:
    asked: str
    by: str = "person"  # who the client says that wrote it. What a program sends to `claude -p` or `codex exec` also says person
    said: list[str] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    searches: list[str] = field(default_factory=list)
    edited: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    given: list[str] = field(default_factory=list)  # what the hooks gave to the assistant
    compacted: bool = False  # the context was compacted after the turn before and until the end of this one
    requests: list[Tokens] = field(default_factory=list)
    agents: list[Tokens] = field(default_factory=list)  # requests of the agents that it started. What they opened is with what it opened
    at: str = ""

    @property
    def answer(self):
        return self.said[-1] if self.said else ""

    @property
    def looked(self):
        return len(set(self.opened)) + len(self.searches)


@dataclass
class Conversation:
    client: str
    session: str
    folder: str
    version: str = ""
    models: list[str] = field(default_factory=list)
    given: list[str] = field(default_factory=list)  # before the first message
    turns: list[Turn] = field(default_factory=list)
    compacted: bool = False  # after its last turn, and nothing was asked since

    def find(self, text, after=0):
        """The position of the turn where this was asked, from ``after`` on, or None. A client may add something around a message."""
        wanted = _flat(text)
        return next((n for n in range(after, len(self.turns)) if wanted in _flat(self.turns[n].asked)), None)


def _flat(text):
    return " ".join(str(text).split())


WORD = r"(?:[^\s.,;:]+ )"  # one word of a ``plain`` text, without leaving its sentence


def plain(text):
    """What an answer says, without accents, capitals or how it is laid out."""
    text = "".join(letter for letter in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(letter))
    return " ".join(re.sub(r"[*`_#>|]", " ", text).split())


def sentences(text):
    """The same, one by one. A point within a number or a name ends nothing."""
    return [said for part in re.split(r"(?<=[.!?;])[\s*_`»\"”)]+|\n+", text) if (said := plain(part))]


# Programs that show a file, and those that look for something in many.
OPENS = {"cat", "head", "tail", "sed", "less", "more", "nl", "bat", "awk", "wc", "strings", "cut", "sort"}
LOOKS = {"grep", "rg", "find", "ls", "fd", "tree", "ag"}
ASKS = {"search", "graph", "impact", "show", "context"}  # what looks for something in AtipSpec, in a command and as a tool of it
_READS = re.compile(r"""\b(?:open|Path)\(\s*['"]([^'"]+)['"]\s*(?:,\s*(?:encoding|['"]r)[^)]*)?\)(?!\.(?:write|mkdir|unlink|touch))""")  # in the code of a `python -c`
TAKES = {"head": {"-n", "-c"}, "tail": {"-n", "-c"}, "cut": {"-d", "-f", "-c"}, "sed": {"-e", "-f"}, "awk": {"-F", "-v", "-f"}}


def looked_at(line):
    """The files that a command shows, and its searches. By its words: what a script opens by itself is not seen."""
    opened, searches = [], []
    with suppress(ValueError):
        words = shlex.shlex(line, posix=True, punctuation_chars=";|&<>()\n")
        words.whitespace, words.whitespace_split = " \t\r", True
        parts = [[]]
        for word in words:
            parts.append([]) if set(word) <= set(";|&()\n") else parts[-1].append(word)
        for part in parts:
            while part and ("=" in part[0].split("/")[0] or part[0] in ("sudo", "command", "env", "time")):
                part = part[1:]
            if not part:
                continue
            program, rest = os.path.basename(part[0]), part[1:]
            for n, word in enumerate(rest):
                if set(word) <= set("<>") and word:  # where it writes, or what it is given
                    if word == "<" and n + 1 < len(rest):
                        opened.append(rest[n + 1])
                    rest = rest[:n]
                    break
            if program == "atipspec" and rest[:1] and rest[0] in ASKS:
                searches.append(" ".join(part))
            elif program == "git" and rest[:1] and rest[0] in ("show", "grep", "log", "blame"):
                files = [word.partition(":")[2] for word in rest[1:] if ":" in word.strip(":")] if rest[0] == "show" else rest[-1:] if rest[0] == "blame" else []
                opened += files
                searches += [" ".join(part)] * (not files)
            elif re.fullmatch(r"python[\d.]*", program) and "-c" in rest[:-1]:
                opened += _READS.findall(rest[rest.index("-c") + 1])
            elif program in LOOKS:
                searches.append(" ".join(part))
            elif program in OPENS:
                files, skip = [], False
                for word in rest:
                    if skip or word.startswith("-") and word != "-":
                        skip = not skip and word in TAKES.get(program, ())
                        continue
                    files.append(word)
                if program in ("sed", "awk") and not any(word in ("-e", "-f") for word in rest):
                    files = files[1:]  # its script
                opened += files
    return opened, searches


def _rows(path):
    with open(path, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            with suppress(ValueError):
                row = json.loads(line)
                if isinstance(row, dict):
                    yield row


def _inside(path, folder):
    """A path as the project names it. One of another place stays whole."""
    path = str(path)
    for root in {folder, os.path.realpath(folder)} if folder else ():
        if path.startswith(root + "/"):
            return path[len(root) + 1:]
    return path.removeprefix("./")


def _look(turn, line, folder):
    opened, searches = looked_at(line)
    turn.opened += [_inside(path, folder) for path in opened]
    turn.searches += searches


# --- Claude Code -------------------------------------------------------------

# What the client writes as a message and nobody asked: a command of its own, what it printed, the report of an agent.
_TOOL = re.compile(rf"mcp__\w*atipspec\w*__({'|'.join(sorted(ASKS))})")
_APART = re.compile(r"\s*(?:<(?:command-|local-command|bash-|task-notification|system-reminder|agent-message)|/compact\b)")


def _text(content):
    if isinstance(content, str):
        return content
    return "\n".join(part.get("text") or "" for part in content or () if isinstance(part, dict) and part.get("type") == "text")


def _tokens_of_claude(rows):
    """One for each answer of the model: the client writes an answer in several rows, each one with the tokens of all of it."""
    found = {}
    for row in rows:
        message = row.get("message") or {}
        if row.get("type") == "assistant" and (usage := message.get("usage")) and message.get("model") != "<synthetic>":
            cached = usage.get("cache_read_input_tokens") or 0
            found[message.get("id") or row.get("uuid")] = Tokens(
                (usage.get("input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0) + cached, cached, usage.get("output_tokens") or 0, row.get("timestamp") or "")
    return found


def _claude(path, agent=False):
    rows = list(_rows(path))
    its = Conversation("claude", Path(path).stem, next((row["cwd"] for row in rows if row.get("cwd")), ""),
                       next((row["version"] for row in rows if row.get("version")), ""))
    refused = {part.get("tool_use_id") for row in rows if row.get("type") == "user" and isinstance((row.get("message") or {}).get("content"), list)
               for part in row["message"]["content"] if isinstance(part, dict) and part.get("is_error")}
    its.models = sorted({row["message"]["model"] for row in rows if row.get("type") == "assistant" and (row.get("message") or {}).get("model", "<synthetic>") != "<synthetic>"})
    tokens, seen, compacted = _tokens_of_claude(rows), set(), False
    its.turns += [Turn("")] * agent
    for row in rows:
        if row.get("isSidechain") and not agent:
            continue
        kind, message = row.get("type"), row.get("message") or {}
        turn = its.turns[-1] if its.turns else None
        if kind == "system" and row.get("subtype") == "compact_boundary":
            # While a turn runs it is of that turn, and after its end of the next one. Its last words say which.
            compacted = True
        elif kind == "attachment" and str((row.get("attachment") or {}).get("type")).startswith("hook_additional_context"):
            text = row["attachment"].get("content")
            (turn.given if turn else its.given).append("\n".join(text) if isinstance(text, list) else str(text or ""))
        elif kind == "user" and not row.get("isMeta") and not row.get("isCompactSummary"):
            content = message.get("content")
            answers = isinstance(content, list) and any(isinstance(part, dict) and part.get("type") == "tool_result" for part in content)
            text = _text(content)
            if answers or not text.strip() or _APART.match(text) or text.startswith("[Request interrupted"):
                continue
            origin = row.get("turnOrigin") or "human"
            its.turns.append(Turn(text, "person" if origin == "human" else origin, compacted=compacted, at=row.get("timestamp") or ""))
            compacted = False
        elif kind == "assistant" and turn and message.get("model") != "<synthetic>":  # that one is written by the client
            if compacted:
                turn.compacted, compacted = True, False
            if (key := message.get("id") or row.get("uuid")) in tokens and key not in seen:
                seen.add(key)
                turn.requests.append(tokens[key])
            for part in message.get("content") or ():
                if part.get("type") == "text" and part["text"].strip():
                    turn.said.append(part["text"])
                elif part.get("type") == "tool_use":
                    name, args = part.get("name"), part.get("input") or {}
                    if name == "Bash":
                        turn.commands.append(args.get("command") or "")
                        if part.get("id") not in refused:
                            _look(turn, args.get("command") or "", its.folder)
                    elif part.get("id") in refused:
                        continue
                    elif name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
                        turn.edited.append(_inside(args.get("file_path") or args.get("notebook_path") or "", its.folder))
                    elif name == "Read":
                        turn.opened.append(_inside(args.get("file_path") or "", its.folder))
                    elif name in ("Grep", "Glob", "LS"):
                        turn.searches.append(f"{name} {args.get('pattern') or args.get('path') or ''}")
                    elif _TOOL.fullmatch(name or ""):
                        turn.searches.append(f"{name} {args.get('query') or args.get('start') or args.get('goal') or ''}")
    its.compacted = compacted
    return its


# --- Codex -------------------------------------------------------------------

_ADDED = ("# AGENTS", "<environment", "<hook_prompt", "<user_shell", "<user_instructions", "<turn_aborted", "<permissions")


def _tokens_of_codex(row):
    """Of a row that says what one request took, or None."""
    usage = (row.get("payload") or {}).get("usage") if row.get("type") == "token_usage_record" else None
    return Tokens(usage.get("input_tokens") or 0, usage.get("cached_input_tokens") or 0, usage.get("output_tokens") or 0, row.get("timestamp") or "") if usage else None


def _codex(path, agent=False):
    its, compacted = None, False
    for row in _rows(path):
        said = row.get("payload") or {}
        kind, item = said.get("type"), said.get("item") if isinstance(said.get("item"), dict) else {}
        if row.get("type") == "session_meta" and its is None:
            its = Conversation("codex", said.get("id") or "", said.get("cwd") or "", said.get("cli_version") or "", turns=[Turn("")] * agent)
            continue
        if its is None:
            continue
        turn = its.turns[-1] if its.turns else None
        if row.get("type") == "turn_context" and said.get("model") and said["model"] not in its.models:
            its.models.append(said["model"])
        if row.get("type") == "compacted" or kind == "context_compacted" or item.get("type") == "ContextCompaction":
            # Codex compacts before it answers, when the message is already there, or while it works.
            if turn and not turn.said:
                turn.compacted = True
            else:
                compacted = True
        elif (tokens := _tokens_of_codex(row)) and turn:
            turn.requests.append(tokens)
        elif kind == "message" and said.get("role") == "user":
            text = _text([{**part, "type": "text"} for part in said.get("content") or () if isinstance(part, dict) and part.get("type") == "input_text"])
            kinds = (said.get("internal_chat_message_metadata_passthrough") or {}).get("content_item_kinds")
            if (kinds and "user.text" not in kinds and kinds != ["unknown"]) or not text.strip() or text.startswith(_ADDED):
                continue
            its.turns.append(Turn(text, compacted=compacted, at=row.get("timestamp") or ""))
            compacted = False
        elif kind == "message" and said.get("role") == "developer":
            kinds = (said.get("internal_chat_message_metadata_passthrough") or {}).get("content_item_kinds") or ()
            if "hooks.additional_context" in kinds:
                (turn.given if turn else its.given).append("".join(part.get("text") or "" for part in said.get("content") or ()))
        elif kind == "message" and said.get("role") == "assistant" and turn:
            if compacted:
                turn.compacted, compacted = True, False
            turn.said.append("".join(part.get("text") or "" for part in said.get("content") or ()))
        elif item.get("type") == "CommandExecution" and turn:
            command = item.get("command") or []
            line = command[-1] if isinstance(command, list) and command else str(command)
            turn.commands.append(line)
            if item.get("status") != "declined":
                known = [part for part in item.get("parsed_cmd") or () if part.get("type") in ("read", "search", "list_files")]
                if known:
                    turn.opened += [_inside(part.get("path") or part.get("name") or "", its.folder) for part in known if part["type"] == "read"]
                    turn.searches += [part.get("cmd") or "" for part in known if part["type"] != "read"]
                else:
                    _look(turn, line, its.folder)
        elif item.get("type") == "FileChange" and item.get("status") == "completed" and turn:
            turn.edited += [_inside(name, its.folder) for name in item.get("changes") or ()]
        elif item.get("type") == "McpToolCall" and item.get("status") == "completed" and turn and _TOOL.fullmatch(f"mcp__{item.get('server')}__{item.get('tool')}"):
            turn.searches.append(f"{item['server']} {item['tool']}")
    if its:
        its.compacted = compacted
    return its


# --- Where they are ----------------------------------------------------------

def home(client, env=os.environ):
    if client == "claude":
        return Path(env.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    return Path(env.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"


def _first(path):
    """What the first rows of a file say of its session: the folder, and of which conversation it is an agent."""
    for n, row in enumerate(_rows(path)):
        said = row.get("payload") or {}
        if row.get("type") == "session_meta":
            source = said.get("source")
            spawned = (source.get("subagent") or {}) if isinstance(source, dict) else None
            parent = json.dumps(spawned) if spawned is not None else None
            return {"folder": said.get("cwd"), "session": said.get("id"), "agent_of": parent}
        if row.get("cwd"):
            return {"folder": row["cwd"], "session": path.stem, "agent_of": None}
        if n > 50:
            break
    return {}


def files(client, folder, env=os.environ):
    """The files of the conversations that were held in this folder, the oldest first. Of any other only its first rows are read."""
    place, wanted = home(client, env), {str(folder), os.path.realpath(folder)}
    if client == "claude":  # one folder for each project, with its path as a name
        found = {path for name in wanted for path in (place / re.sub(r"[^A-Za-z0-9]", "-", name)).glob("*.jsonl")}
    else:
        found = set(place.glob("*/*/*/*.jsonl"))
    its = [(path, said) for path in found if (said := _first(path)).get("folder") in wanted]
    return [path for path, said in sorted(its, key=lambda one: one[0].stat().st_mtime) if said["agent_of"] is None]


def of_agents(client, path, session):
    """The files of the agents that a conversation started, next to its own."""
    if client == "claude":
        return sorted(Path(path).with_suffix("").glob("subagents/**/*.jsonl"))
    return [other for other in sorted(Path(path).parent.glob("*.jsonl")) if other != Path(path) and session in (_first(other).get("agent_of") or "")]


def read(client, path):
    """A conversation, or an error when nothing in its file is a message: its format is another one."""
    reads = _claude if client == "claude" else _codex
    its = reads(Path(path))
    if its is None or not its.turns:
        raise ValueError(f"No conversation of {client} is understood in {path}")
    for agent in filter(None, (reads(file, agent=True) for file in of_agents(client, path, its.session))):
        if tokens := [request for turn in agent.turns for request in turn.requests]:
            turn = next((turn for turn in reversed(its.turns) if turn.at <= tokens[0].at), its.turns[0])  # the one that started it
            turn.agents += tokens
            for one in agent.turns:
                turn.opened += one.opened
                turn.searches += one.searches
                turn.edited += one.edited
                turn.commands += one.commands
    return its


def show(its, width=300):
    """A conversation in a few lines, to look at it. What looks like a secret is hidden."""
    lines = [f"{its.client} {its.version}, {len(its.turns)} turns, {sum(len(turn.agents) for turn in its.turns)} requests of its agents"]
    for n, turn in enumerate(its.turns, 1):
        lines.append(f"{n}. {clean_text(_flat(turn.asked), width)}" + " [compacted]" * turn.compacted)
        for name, what in (("opened", turn.opened), ("searched", turn.searches), ("ran", turn.commands), ("changed", turn.edited)):
            if what:
                lines.append(f"   {name}: {clean_text(', '.join(map(_flat, dict.fromkeys(what))), width)}")
        for name, tokens in (("tokens", turn.requests), ("of its agents", turn.agents)):
            if tokens or name == "tokens":
                lines.append(f"   {name}: {sum(r.entered for r in tokens)} in, {sum(r.written for r in tokens)} out, {len(tokens)} requests")
        lines.append(f"   answered: {clean_text(_flat(turn.answer), width)}")
    return "\n".join(lines)


def main(folder, env=os.environ):
    for client in ("claude", "codex"):
        for path in files(client, folder, env):
            try:
                print(show(read(client, path)), end="\n\n")
            except ValueError as error:
                print(error, end="\n\n")


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "."))
