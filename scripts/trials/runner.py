"""Prepares the copies of a trial, says the exact command of each conversation, and runs them only when it is asked to.

A conversation is one session of a client. The clients are the real ones, and they spend the account of a person: nothing is started
without ``--run``, and what it will spend is said before. A program never answers for a person: where AtipSpec waits for their yes,
they give it in their terminal, and what is written here to a client only asks for work.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from scripts.trials import transcripts

CLIENTS = ("claude", "codex")
MINUTES = 30  # the longest that one message may take
# What tells a program that an assistant started it. A client that is started from here is started by a person.
MARKS = ("CLAUDE", "CODEX", "AI_AGENT", "CURSOR", "GEMINI_CLI", "COPILOT", "GIT_")
KEPT = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "CLAUDE_CODE_OAUTH_TOKEN")


class Stopped(Exception):
    """The trial cannot go on, and why."""


@dataclass(frozen=True)
class Trial:
    """A folder with the copies, what was said in them and what came of it. ``programs``: how each client is started, and ``more``:
    what its environment has besides that of the person."""

    place: Path
    programs: dict = field(default_factory=lambda: {client: [client] for client in CLIENTS})
    more: dict = field(default_factory=dict)

    @property
    def record(self):
        return self.place / "trial.json"

    def load(self):
        if not self.record.is_file():
            raise Stopped(f"Nothing was prepared in {self.place}")
        return json.loads(self.record.read_text(encoding="utf-8"))

    def save(self, what):
        new = self.record.with_suffix(".new")
        new.write_text(json.dumps(what, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        new.replace(self.record)

    def environment(self):
        """That of a person at their terminal, where `atipspec` is the version of this trial."""
        env = {key: value for key, value in os.environ.items() if not key.startswith(MARKS) or key in KEPT}
        env |= self.more
        return {**env, "PATH": os.pathsep.join([str(self.place / "bin"), env.get("PATH", "")])}

    def atipspec(self, folder, *args):
        return subprocess.run([str(self.place / "bin/atipspec"), *args], cwd=folder, env=self.environment(), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", check=False)


def git(folder, *args):
    done = subprocess.run(["git", "-c", "user.name=Trial", "-c", "user.email=trial@example.com", "-c", "commit.gpgsign=false", *args], cwd=folder,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if done.returncode:
        raise Stopped(f"git {args[0]} failed in {folder}: {done.stderr.strip()[:300]}")
    return done.stdout


def start(trial, program):
    """A new folder for a trial of one version of AtipSpec, the one of ``program``. Returns what is known of it."""
    if trial.place.exists() and any(trial.place.iterdir()):
        raise Stopped(f"{trial.place} is not empty. It is not touched: say another folder")
    found = shutil.which(program or "atipspec", path=trial.environment()["PATH"])
    if not found:
        raise Stopped(f"There is no {program or 'atipspec'} to try")
    (trial.place / "bin").mkdir(parents=True)
    (trial.place / "bin/atipspec").symlink_to(Path(found).resolve())
    said = trial.atipspec(trial.place, "--version")
    if said.returncode:
        raise Stopped(f"{found} does not start: {said.stderr.strip()[:300]}")
    return {"version": said.stdout.split()[-1].removeprefix("v"), "conversations": {}}


def prepare(trial, source, folder):
    """A project of its own with AtipSpec in both clients, committed. ``source`` is what it starts with, or None."""
    shutil.copytree(source, folder) if source else folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    done = trial.atipspec(folder, "init")
    hooks = [name for name in (".claude/settings.json", ".codex/hooks.json") if not (folder / name).is_file()]
    if done.returncode or hooks:
        raise Stopped(f"AtipSpec did not set up {folder}: {(done.stderr or done.stdout).strip()[:500]}")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "The project, before the trial")


def first(client, session):
    """How a conversation begins, without what is said. Claude Code takes the ID of the session from here, and Codex gives its own."""
    if client == "claude":
        return ["-p", "--permission-mode", "auto", "--output-format", "json", "--session-id", session]
    return ["exec", "--json", "-c", 'sandbox_mode="workspace-write"']


def then(client, session, compact_at=None):
    """How it goes on. ``compact_at``: Codex has no order to compact outside its own screen, but it does it alone over a number of tokens."""
    if client == "claude":
        return ["-p", "--permission-mode", "auto", "--output-format", "json", "--resume", session]
    return ["exec", "--json", "-c", 'sandbox_mode="workspace-write"', *(["-c", f"model_auto_compact_token_limit={compact_at}"] if compact_at else []), "resume", session]


def line(trial, folder, argv):
    """The same, to copy into a terminal."""
    return f"cd {shlex.quote(str(folder))} && PATH={shlex.quote(str(trial.place / 'bin'))}:\"$PATH\" {shlex.join(argv)}"


def say(trial, client, folder, text, session=None, compact_at=None):
    """Says something to a client and waits for its answer. Returns the session and the conversation until now, as its file has it."""
    new = None if session else str(uuid4())
    argv = [*trial.programs[client], *(then(client, session, compact_at) if session else first(client, new)), text]
    try:
        done = subprocess.run(argv, cwd=folder, env=trial.environment(), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=MINUTES * 60, check=False)
    except subprocess.TimeoutExpired:
        raise Stopped(f"{client} took more than {MINUTES} minutes to answer") from None
    if done.returncode:
        raise Stopped(f"{client} ended with {done.returncode}: {transcripts.clean_text((done.stderr or done.stdout).strip(), 400)}")
    if not session:
        session = new if client == "claude" else _thread(done.stdout)
    return session, keep(trial, client, folder, session)


def _thread(said):
    for row in said.splitlines():
        with suppress(ValueError, AttributeError):
            if found := json.loads(row).get("thread_id"):
                return found
    raise Stopped("codex did not say which session it opened")


def keep(trial, client, folder, session):
    """A copy of the file of a conversation, that the client may delete later, and what it says."""
    found = next((path for path in transcripts.files(client, folder, trial.environment()) if path.stem.endswith(session)), None)
    if not found:
        raise Stopped(f"{client} kept no file of the session {session}")
    place = trial.place / "transcripts"
    place.mkdir(exist_ok=True)
    for path in (found, *transcripts.of_agents(client, found, session)):
        to = place / path.relative_to(found.parent)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, to)
    return transcripts.read(client, place / found.name)


def again(trial, client, session):
    """A conversation that was kept."""
    found = next((trial.place / "transcripts").glob(f"*{session}.jsonl"), None)
    return transcripts.read(client, found) if found else None


def acted(conversation):
    """Whether the hooks of AtipSpec acted in it. Without them it says nothing of AtipSpec."""
    return any("AtipSpec" in text for text in (*conversation.given, *(text for turn in conversation.turns for text in turn.given)))


NO_HOOKS = {"claude": "Look at /hooks in Claude Code, opened in that folder.",
            "codex": "Open Codex once in that folder, trust the folder and its hooks when it asks, close it and run this again."}


def leave(folder, to):
    """What a conversation left, kept to be judged."""
    shutil.rmtree(to, ignore_errors=True)
    shutil.copytree(folder, to, ignore=shutil.ignore_patterns(".git", "index.db*", "state.db*", "__pycache__", "node_modules"), symlinks=True)


def tell(text):
    print(text, flush=True)


def main(command, argv=None):
    """Runs a command of a trial, and says in one sentence why it cannot go on."""
    try:
        return command(argv)
    except (Stopped, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
