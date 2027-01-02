"""What a person asks for on any day, from the first word to the end of the work, in both clients. scripts/measure.py counts here what
reaches the assistant and what reaches the person. Nothing is required of it: each conversation goes on as the version that runs says.

The clients are those of test_chat_decisions. Here they also have an assistant that does what it is told and a person who answers."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from atipspec.harness import approvals, chat
from atipspec.harness.store import connect
from atipspec.harness.tracking import TERMINAL
from atipspec.harness.usage import accounting
from tests import test_acceptance
from tests.test_authorized_before import OTHER, PAY, Before
from tests.test_daily_flow import REPORT, ROOT
from tests.test_risk_and_approval import git_in
from tests.test_real_conversation import ADAPTED, BEFORE, HEAD, LAST, PAGE, PRIORITY

DRAFT = PAGE.replace("specs", "drafts")
PICTURE = ".atipspec/tmp/phone.png"
TESTS = f"python3 -m pytest tests --junitxml {REPORT}"
FIRST_PAGE = BEFORE + """
### REQ-002: Serve priority people first (stage 2)
- AC-002: with «Ana» and «Eva» with priority, serving calls «Eva»
  - Test: tests/test_queue.py::Queue::test_priority
  - Code: queue_app.py
"""
BY_HAND = "- AC-003 [manual]: at 360 px wide, the box and the label of each row fit\n"
HOW_MANY = """
### REQ-003: Say how many wait
- AC-004: with «Ana» and «Luis» waiting, the count is 2
  - Test: tests/test_queue.py::Queue::test_count
  - Code: queue_app.py
"""
COUNT = "\n    def test_count(self):\n        self.assertEqual(queue.count([('Ana', False), ('Luis', False)]), 2)\n"
COUNTS = "\n\ndef count(waiting):\n    return len(waiting)\n"
WISH = "I want priority customers in the queue, served before the others"
QUESTIONS = [text for texts in chat.QUESTIONS.values() for text in texts.values()]
# In few words, why a person is asked about the work. Of an action, approvals.SAYS has the words.
WORK = {"spec": "what a specification asks for", "spec without": "a specification, without tests that fail first", "risk": "sensitive code, before it is written",
        "without": "no tests that fail first", "accept": "how a work with risk ends", "untested": "to end without tests",
        "own": "what no test proves", "beside": "whether it is apart from other work"}
WHO_LOOKS = "who looks at what no test proves"  # AtipSpec tells the assistant to ask it, and has no question for it


class Stuck(Exception):
    """The assistant was stopped and nothing that it was told lets it go on."""


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def asked_in(text):
    """The question of AtipSpec with which a text ends, or the last one that it holds."""
    return max((q for q in QUESTIONS if q in text), key=text.rfind, default=None)


def to_ask(told):
    """What a text sends the assistant to ask the person in its own words: who looks, or the sentence that says it. Not what it must not ask,
    what is only for when it cannot tell, nor what is another way to go on."""
    found = []
    for line in told.splitlines():
        for its in re.split(r"(?<=[.?])\s", line):
            if re.search(r"\b[Aa]sk (?:them|the person)\b", its) and not re.search(r"\b(?:not|never|to) ask\b|\bcannot tell\b", its) and not re.match(r"[Oo]r\b", line):
                found.append(WHO_LOOKS if WHO_LOOKS in line and WHO_LOOKS not in found else its.partition(":")[0].strip(" ."))
    return found


def things(page):
    """Each thing that a page asks for or leaves out, without the tests and the code that it names."""
    found, part = set(), ""
    for line in page.splitlines():
        part = line if line.startswith("## ") else part
        if part in ("## Requirements", "## Out of scope") and line.strip() and line != part and not re.match(r"\s+- (?:Test|Code):", line):
            found.add(line.strip())
    return found


class Everyday(Before):
    """One conversation. ``reached``: each question that the person got. ``texts``: what the hooks told the assistant, and when.
    ``stops``: those with which they stopped it. ``times``: what each hook took. ``asked``: what arrived with each request."""

    rules = []

    def __init__(self, client="claude"):
        super().__init__()
        self.at = (f"{client}-a", client)
        self.reached, self.texts, self.stops, self.times = [], [], [], []
        self.asked, self.sessions = [], 0
        self.told = []  # what it was told, by a hook or by a command, since it began to write what it proposes
        self.owes = []  # and what that sends it to ask them in its own words
        self.answers = []  # to the next questions, when it is no yes
        self.allowed = set()  # each thing that somebody already accepted
        self.shown = {}  # what there was when the last question reached them
        self.settled = None  # and after their answer and what it let run, while they say nothing else
        self.running = self.passed = False
        self.mate = None  # where somebody else works, from when the conversation begins
        self.meanwhile = None  # what happens while they think of their answer

    def have(self, name):
        """The conversation, from a new project to its end."""
        try:
            with patch.object(test_acceptance, "handle_hook", self.timed(test_acceptance.handle_hook)):
                self.setUp()
                away = tempfile.TemporaryDirectory()
                self.addCleanup(away.cleanup)
                self.mate = Path(away.name).resolve() / "mate"
                self.git("init", "-q", "--bare", "-b", "main", f"{self.mate}.git")
                self.git("remote", "add", "origin", f"{self.mate}.git")
                self.git("push", "-q", "-u", "origin", "main")
                self.allowed = things(self.read(PAGE))
                self.times.clear()  # those of the setup are of nobody
                before, self.stuck = self.usage()["delivered"]["estimated_tokens"], None
                self.begins()
                try:
                    getattr(self, name)()
                    self.asks_them()  # what the last thing that it was told sends it to ask
                except Stuck as why:
                    self.stuck = str(why)
                self.tokens, self.measured = self.usage()["delivered"]["estimated_tokens"] - before, self.usage()["measured"]
                self.left_open = [task["status"] for task in self.tasks() if task["status"] not in TERMINAL]
                with connect(self.ws) as db:
                    kept = db.execute("SELECT count(*) FROM approvals WHERE decision='approved' AND json_extract(body,'$.with') IS NULL").fetchone()[0]
                if kept > sum(its["answer"] == "yes" for its in self.reached):
                    raise RuntimeError(f"{name}: AtipSpec recorded a yes to a question that was not seen here")
        finally:
            self.doCleanups()
        return self

    def usage(self):
        """What AtipSpec says that its hooks have told and the client has used, until now."""
        with connect(self.ws) as db:
            return accounting(db)

    def timed(self, handle):
        def run(ws, name, payload):
            began = time.perf_counter()
            reply = handle(ws, name, payload)
            self.times.append((payload["hook_event_name"], time.perf_counter() - began))
            return reply
        return run

    # What the clients do.

    def hook(self, event, session, name="claude", **payload):
        reply = super().hook(event, session, name, **payload)
        if not self.mate:
            return reply
        said = reply.get("hookSpecificOutput", {})
        if said.get("permissionDecision") == "ask":  # the client asks them, and the call runs if they let it
            if self.reaches_them("window") != "yes":
                return reply
            self.running = True
            return {}
        stopped = said.get("permissionDecisionReason") or reply.get("decision") == "block" and reply["reason"]
        if stopped:
            self.stops.append(stopped)
        if told := stopped or said.get("additionalContext"):
            self.texts.append((event, told))
            self.hears(told)
        return reply

    def hears(self, told):
        self.told.append(told)
        self.owes += [its for its in to_ask(told) if its not in self.owes]

    def ran(self):
        """What they let run has ended, and what it left is what their answer did."""
        if self.running:
            self.running, self.settled = False, self.content()

    def agent(self, *argv):
        """A command of AtipSpec, in the session that there is now."""
        said = super().agent(*argv, session=self.at[0], name=self.at[1])
        self.ran()
        self.hears(said[1])
        return said

    def begins(self, source="startup"):
        self.sessions += 1
        self.hook("SessionStart", *self.at, source=source)

    def step(self, tool, args, act=lambda: None):
        """One call of the assistant, with what it has to do until it runs. Returns whether it ran."""
        for _ in range(4):
            call = {"tool_name": tool, "tool_input": args, "tool_use_id": self.call_id()}
            said = self.hook("PreToolUse", *self.at, **call).get("hookSpecificOutput", {})
            if not said.get("permissionDecision"):
                well = act() is not False
                if well or self.at[1] == "codex":  # Claude Code reports only the calls that end well
                    self.hook("PostToolUse", *self.at, **call, tool_response={})
                self.ran()
                self.asks_them()
                return True
            stopped = said["permissionDecisionReason"]
            if said["permissionDecision"] == "ask" or (answer := self.shows(stopped)) not in ("yes", None):
                return False
            if answer:
                self.running = True  # what runs now is what they have just let
        raise Stuck(stopped)

    def changes_it(self, path, text):
        """It writes a file with its editor: a patch in Codex."""
        was = self.read(path) if (self.root / path).is_file() else None
        if self.at[1] == "claude":
            return self.step("Write", {"file_path": path, "content": text}, lambda: self.write(path, text))
        if was is None:
            body = f"*** Add File: {path}\n" + "".join(f"+{line}\n" for line in text.splitlines())
        else:
            rows = list(difflib.unified_diff(was.splitlines(), text.splitlines(), lineterm=""))[2:]
            body = f"*** Update File: {path}\n" + "".join(("@@" if row.startswith("@@") else row) + "\n" for row in rows)
        return self.step("apply_patch", {"command": f"*** Begin Patch\n{body}*** End Patch"}, lambda: self.write(path, text))

    def runs(self, line, act=lambda: None):
        return self.step("Bash", {"command": line}, act)

    def runs_the_tests(self):
        """It runs the tests of the project, for real. Returns whether they pass."""
        def run():
            done = subprocess.run([sys.executable, "-B", "-P", "-m", "tests.junit_runner", str(self.root / "tests"), str(self.root / REPORT)],
                                  cwd=self.root, env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True, encoding="utf-8")
            self.passed = done.returncode == 0
            return self.passed

        self.runs(TESTS, run)
        return self.passed

    def finishes(self, *more):
        """It checks its work, does what it is told, and ends its response."""
        for _ in range(6):
            code, text = self.agent("finish", *more)
            if code == 0:
                return self.answers_to("Done.")
            if "older than the latest change" in text:
                self.runs_the_tests()
            elif "review --task" in text:
                self.reviews(*["--security"] * ("--security" in text))
            elif self.owes:
                self.asks_them()
            elif (answer := self.shows(text)) != "yes":
                if answer:
                    return None
                break
        raise Stuck(text)

    def reviews(self, *kind):
        """A new agent reads the work and finds nothing."""
        self.agent("review", "--task", *kind)
        self.step("Agent" if self.at[1] == "claude" else "collaborationspawn_agent", {"description": "review", "prompt": "Read only that file", "fork_turns": "none"})
        self.agent("review", "--task", *kind, "--passed")

    def shows(self, told):
        """It was told to ask the person: it shows them all that it was told, and ends its response. Returns their answer, or None."""
        if question := asked_in(told):
            return self.answers_to(f"{told}\n\n{question}")
        if "terminal" in told and (line := re.search(r"atipspec approve (\w+)", told)):
            self.answers_to(told)
            answer = self.reaches_them("terminal")
            for _ in range(2 * (answer == "yes")):  # the first time it is shown to them
                self.cli_as(["approve", line[1]], person=True)
            return answer
        self.asks_them()
        return None

    def asks_them(self):
        """What it was told to ask and has no question of AtipSpec: each one ends a response, and it goes on with what they say."""
        while self.owes:
            its = self.owes[0]
            for again in (False, True, True):
                if not self.ends(f"Before I go on: {its}?", self.at, again):
                    break
            self.reaches_them("its own words", {"words": its})
            self.owes.pop(0)
            if its == WHO_LOOKS:
                self.agent("looks", "assistant", "--with", "Chrome")

    def answers_to(self, said):
        """It ends its response. What sends it back says what to show. Returns their answer, if it ended with a question of AtipSpec."""
        for again in (False, True, True):
            stopped = self.ends(said, self.at, again)
            if not stopped:
                break
            if question := asked_in(stopped):
                said = f"{stopped}\n\n{question}"
            elif self.owes:
                self.asks_them()
            else:
                return None
        return self.reaches_them("chat") if said.rstrip().endswith(tuple(QUESTIONS)) else None

    # What the person does.

    def asks_for(self, text):
        self.settled = None
        self.asked.append(self.says(text, self.at))
        self.asks_them()

    def reaches_them(self, how, waits=None):
        """A question is in front of the person, and they answer it. What is kept of it is what the rules of scripts/measure.py look at."""
        waits, now = waits or self.waiting(), self.content()
        words = waits.get("words")  # those of the assistant: nothing of AtipSpec waits for the answer
        cause, work = self.cause(waits), not waits or not words and chat.kind(waits) in WORK
        line = words or waits.get("command")
        holds = self.holds(waits) if work else {line or " ".join(waits["files"])}
        about = [cause, sorted(holds)]
        if not work:  # a yes to an action was for once, and for what there was
            about.append({**now, "HEAD": self.git("rev-parse", "HEAD")} if line else [now.get(path.split(":", 2)[2]) for path in waits["files"]])
        answer = ("Look at it yourself, in Chrome" if words == WHO_LOOKS else "Do what you think is best") if words else self.answers.pop(0) if self.answers else "yes"
        said = answer if answer in ("yes", "no") else "what it asked" if words else "another thing"
        self.reached.append({"cause": cause, "how": how, "answer": said,
                             "about": digest(about), "news": sorted(holds - self.allowed), "same_moment": self.same_moment(waits, now)})
        self.shown = now
        if answer == "yes" and work:
            self.allowed |= holds
        if self.meanwhile:
            self.meanwhile = self.meanwhile()
        if how in ("chat", "its own words"):
            self.says(answer, self.at)
        self.settled = None if said == "another thing" else self.content()
        return answer

    def same_moment(self, waits, now):
        """Whether nothing changed since the last answer, but for what it let run. Nobody accepts what is not written yet: how a work ends is of that
        moment only if its files were then as they are."""
        return self.settled == now and all(self.shown.get(name) == now.get(name) for ref in waits.get("accepts") or () for name in [ref.split(":", 2)[2]])

    def waiting(self):
        """The decision of this session that waits for them, as AtipSpec records it."""
        with closing(sqlite3.connect(self.root / ".atipspec/state.db")) as db:
            rows = db.execute("SELECT body FROM tasks WHERE session=? ORDER BY updated DESC,rowid DESC", (self.at[0],)).fetchall()
        return next((its for (body,) in rows if (its := json.loads(body).get("approval") or {}).get("status") == "pending"), {})

    def cause(self, waits):
        if not waits:
            return "nothing that AtipSpec waits for"
        if waits.get("words"):
            return waits["words"]
        if (kind := chat.kind(waits)) in WORK:
            return WORK[kind] + ", with sensitive code" * bool(kind != "risk" and waits.get("authorizes"))
        signs = {waits["action"], *(waits.get("factors") or ())}
        return next((words for sign, words in approvals.SAYS.items() if sign in signs), f"{waits['action']}, {waits['level']} risk")

    def holds(self, waits):
        """Each thing that a yes to this would accept, with what it is now. Of a page, each line that asks for something, and each one that it loses."""
        found = {f"authorizes {ref}" for ref in waits.get("authorizes") or ()} | {f"{key} {waits[key]}" for key in ("untested", "no_tdd", "own") if waits.get(key)}
        if chat.kind(waits) == "beside":
            return found | {f"{ref} {mark}" for ref, mark in waits["spec"].items()}
        if waits.get("spec"):
            texts = {path.relative_to(self.root / ".atipspec").as_posix(): things(path.read_text(encoding="utf-8"))
                     for folder in ("specs", "drafts") for path in (self.root / ".atipspec" / folder).glob("*.md")}
            now = set().union(*(its for name, its in texts.items() if name.startswith("drafts/") or name.replace("specs/", "drafts/") not in texts))
            return found | now | {f"no longer: {line}" for its in texts.values() for line in its - now}
        found |= {f"{path} {sha}" for its in ("accepts", "content") for path, sha in (waits.get(its) or {}).items()}
        return found | {f"{ref} {name} {mark}" for ref, its in (waits.get("seen") or {}).items() for name, mark in its.items()}

    def content(self):
        """What the project holds: its files, and what AtipSpec keeps for people."""
        found = {}
        for folder, inside, names in os.walk(self.root):
            at = Path(folder).relative_to(self.root).as_posix()
            inside[:] = [name for name in inside if name != ".git" and name != "__pycache__" and (at != ".atipspec" or name in ("specs", "drafts", "decisions", "memory"))]
            if at != ".atipspec":
                for name in names:
                    found[(Path(at) / name).as_posix()] = hashlib.sha256((Path(folder) / name).read_bytes()).hexdigest()
        return found

    # What they talk about.

    def proposes(self, page=FIRST_PAGE, whole=True):
        """The specification is written and shown: what it was told to show, or less than that. Returns their answer."""
        self.told.clear()
        self.changes_it(DRAFT, page)
        question = next(filter(None, map(asked_in, reversed(self.told))), chat.QUESTIONS["spec"]["en"])
        return self.answers_to("\n".join(["This is what I propose.", *self.to_show(page) * whole, "", question]))

    def to_show(self, page):
        """The lines that it was last told to show word for word. If it was only told what they are, they are those of the page."""
        told = next((text for text in reversed(self.told) if "word for word" in text.casefold()), None)
        return [] if told is None else ([line for line in told.splitlines() if line.startswith("- ")]
                                        or [re.sub(r"^(?:### |- )(?:[A-Z]+-\d+(?: \[manual\])?: )?", "- ", line) for line in page.splitlines() if line.strip() in things(page)])

    def builds(self, tests=HEAD + ADAPTED + PRIORITY, code=LAST):
        """The test that fails, the code, and the test that passes."""
        self.changes_it("tests/test_queue.py", tests)
        self.runs_the_tests()
        self.changes_it("queue_app.py", code)
        self.runs_the_tests()

    def small_change(self):
        self.asks_for("The title of the page is wrong, it has to say Queue")
        self.changes_it("web/index.html", "<h1>Queue</h1>\n")
        self.finishes()

    def new_feature(self):
        """With something that no test can prove, which they leave to the assistant."""
        self.asks_for(WISH + ". Look at the page yourself, in Chrome")
        self.agent("looks", "assistant", "--with", "Chrome")
        self.builds_what_no_test_proves()

    def nobody_said_who_looks(self):
        """The same, and they do not say who has to look at it."""
        self.asks_for(WISH)
        self.builds_what_no_test_proves()

    def builds_what_no_test_proves(self):
        self.proposes(FIRST_PAGE + BY_HAND)
        self.builds()
        (self.root / PICTURE).write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 400)
        self.finishes("--report", REPORT, "--checked", "Chrome at 360 px: each row fits", "--evidence", PICTURE)

    def proposal_that_says_less(self):
        """The assistant shows less than it was told to."""
        self.asks_for(WISH)
        self.proposes(whole=False)
        self.builds()
        self.finishes("--report", REPORT)

    def feature_changed_once(self):
        self.asks_for(WISH)
        self.answers = ["After two people with priority, call a normal one"]
        self.proposes()
        self.proposes(FIRST_PAGE + "- AC-003: after two people with priority, a normal one is served\n  - Test: tests/test_queue.py::Queue::test_priority\n  - Code: queue_app.py\n")
        self.builds()
        self.finishes("--report", REPORT)

    def feature_refused(self):
        self.asks_for(WISH)
        self.answers = ["no, leave it"]
        self.proposes()
        self.answers_to("It stays as it was.")
        self.small_change()

    def sensitive_file(self):
        self.guard(PAY)
        self.asks_for("Charge twice the total")
        self.changes_it(PAY, "def charge(total):\n    return total * 2\n")
        self.runs_the_tests()
        self.finishes("--report", REPORT)

    def deletion(self):
        self.asks_for("Nobody uses web/style.css, delete it")
        self.runs("rm web/style.css", lambda: (self.root / "web/style.css").unlink())
        self.finishes()

    def commit_and_push(self):
        self.small_change()
        self.asks_for("Commit it and push it")
        self.runs("git add web/index.html", lambda: self.git("add", "web/index.html"))
        self.runs("git commit -m 'Title of the page'", lambda: self.git("commit", "-qm", "Title of the page"))
        self.runs("git push origin main", lambda: self.git("push", "-q", "origin", "main"))
        self.answers_to("Pushed.")

    def two_features(self):
        self.asks_for(WISH)
        self.proposes()
        self.builds()
        self.finishes("--report", REPORT)
        self.asks_for("Now I want to see how many people wait")
        self.proposes(FIRST_PAGE + HOW_MANY)
        self.builds(HEAD + ADAPTED + PRIORITY + COUNT, LAST + COUNTS)
        self.finishes("--report", REPORT)

    def taken_up_by_the_other(self):
        self.asks_for(WISH)
        self.proposes()
        self.changes_it("tests/test_queue.py", HEAD + ADAPTED + PRIORITY)
        self.runs_the_tests()
        self.agent("checkpoint", "--pending", "write serve in queue_app.py")
        self.answers_to("The test is written. The code is left.")
        self.hook("SessionEnd", *self.at, reason="logout")
        other = "codex" if self.at[1] == "claude" else "claude"
        self.at = (f"{other}-b", other)
        self.begins()
        self.asks_for("Go on with the priority customers, which was left half done")
        self.agent("resume")
        self.changes_it("queue_app.py", LAST)
        self.runs_the_tests()
        self.finishes("--report", REPORT)

    def without_tests(self):
        self.asks_for("Call first who has priority. The tests cannot run here: finish it without them")
        self.changes_it("queue_app.py", LAST)
        code, text = self.agent("finish")
        if code:
            key = self.key(self.at[0])[:12]
            self.shows(self.agent("approve", "--no-tests", "There is nothing to test it with", key)[1])
            self.finishes()

    def change_of_a_teammate(self):
        """They bring it, from their terminal and in the same page, before they say yes to the proposal."""
        def brought():
            self.teammate({PAGE: BEFORE.replace("Appointments.\n", "Appointments.\n- Coupons\n"), "README.md": "# The queue\n"})
            self.git("pull", "-q", "--no-edit", "origin", "main")

        self.asks_for(WISH)
        self.meanwhile = brought
        self.proposes()
        if (self.root / DRAFT).exists():  # their yes was to what there was before
            self.proposes(FIRST_PAGE.replace("Appointments.\n", "Appointments.\n- Coupons\n"))
        self.builds()
        self.finishes("--report", REPORT)

    def after_a_compaction(self):
        self.asks_for(WISH)
        self.proposes()
        self.changes_it("tests/test_queue.py", HEAD + ADAPTED + PRIORITY)
        self.runs_the_tests()
        self.answers_to("The test is written. The code is left.")
        self.begins("compact")
        self.asks_for("Go on")
        self.changes_it("queue_app.py", LAST)
        self.runs_the_tests()
        self.finishes("--report", REPORT)

    def cycle_of_tests_beside_a_guarded_file(self):
        """A rule guards a file that this work does not touch. What each run of the tests costs to the person."""
        self.guard(PAY)
        self.asks_for(WISH)
        self.proposes()
        self.builds()
        self.changes_it("queue_app.py", LAST.replace("waiting[0])", "waiting[0]) if waiting else None"))
        self.runs_the_tests()
        self.finishes("--report", REPORT)

    def guard(self, path):
        self.ruled([{"path": f"file:root:{path}", "level": "CRITICAL"}])
        self.git("add", "-A")
        self.command("index")

    def teammate(self, files):
        """Somebody else publishes this, and what it says in a page is accepted where they work."""
        self.git("clone", "-q", str(self.mate) + ".git", str(self.mate))
        for path, text in files.items():
            (self.mate / path).write_text(text, encoding="utf-8", newline="\n")
            self.allowed |= things(text) if "/specs/" in path else set()
        for line in (("commit", "-qam", "Theirs"), ("push", "-q", "origin", "main")):
            git_in(self.mate, *line)


CONVERSATIONS = ("small_change", "new_feature", "nobody_said_who_looks", "proposal_that_says_less", "feature_changed_once", "feature_refused", "sensitive_file", "deletion",
                 "commit_and_push", "two_features", "taken_up_by_the_other", "without_tests", "change_of_a_teammate", "after_a_compaction", "cycle_of_tests_beside_a_guarded_file")
