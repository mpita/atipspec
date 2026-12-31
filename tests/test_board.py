"""The local board as a person sees it: what the server serves, painted by the real page script.

The tasks are made through the simulated hooks and the CLI. The page script runs under Node against a minimal
document: the tests read the text and the elements it builds. Without Node the painting cannot be checked and
the tests are skipped, after checking what the server serves."""

import asyncio
import copy
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote
from xml.etree import ElementTree

from atipspec.errors import AtipSpecError
from atipspec.harness import dashboard, monitor, tracking
from atipspec.harness.memory import remember
from atipspec.harness.store import connect, put, transaction
from atipspec.harness.workspace import MANIFEST
from tests import test_daily_flow as daily
from tests import test_monitor
from tests.helpers import remove_tree
from tests.test_risk_and_approval import git_in
from tests.test_stabilization import Clients

RESOURCES = Path(__file__).resolve().parents[1] / "atipspec/resources/dashboard"
NODE = shutil.which("node")
STAGES = ["specification", "implementation", "review", "validation", "done"]
SCRIPT = "<script>alert(1)</script>"
APPROVE = ["atipspec approve {key}", 'atipspec task changes {key} --note "what to change"', "atipspec task reject {key}"]
REOPEN = ["atipspec task reopen {key}", "atipspec task cancel {key}"]
CANCEL = ["atipspec task cancel {key}"]
PAUSED = ("implementation", "Paused", "Paused: ask your assistant to continue it", [], False)
# Every state a task can be in, produced by the hooks and the CLI: its column, the mark and the sentence of its card,
# the commands it offers and whether it waits for a person.
TABLE = {
    "working": ("implementation", None, "Implementing", [], False),
    "writing_specification": ("specification", None, "Writing the specification", [], False),
    "specification_asked": ("specification", None, "Needs your approval", APPROVE, True),
    "apart_asked": ("specification", None, "Needs your approval", APPROVE, True),
    "action_asked": ("implementation", None, "Needs your approval", APPROVE, True),
    "no_tdd_asked": ("implementation", None, "Needs your approval", APPROVE, True),
    "integration_asked": ("validation", None, "Needs your approval", APPROVE, True),
    "approved": ("validation", None, "Approved: ready to finish", [], False),
    "integration_sent_back": ("implementation", None, "Implementing", [], False),
    "specification_approved": ("implementation", None, "Implementing", [], False),
    "approved_and_edited": ("implementation", None, "Implementing", [], False),
    "edit_declined": ("implementation", None, "Nothing changed yet", [], False),
    "turn_ended": ("validation", None, "Needs verification", [], False),
    "awaits_review": ("review", None, "Needs a review", [], False),
    "finished_unreviewed": ("review", None, "Needs a review", [], False),
    "reviewed": ("validation", None, "Needs verification", [], False),
    "review_findings": ("implementation", None, "Fixing review findings", [], False),
    "failing_tests": ("implementation", "Failed", "Fixing what failed", [], False),
    "configuration_changed": ("validation", "Blocked", "The workspace configuration changed", APPROVE[:1], False),
    "reference_changed": ("validation", "Blocked", "What it relies on changed", APPROVE[:1], False),
    "forbidden": ("implementation", "Blocked", "Has a forbidden change to revert", [], False),
    "file_changed_outside": ("implementation", "Blocked", "Stopped: reopen it", REOPEN, True),
    "never_started": ("implementation", "Blocked", "It never started: cancel it", CANCEL, True),
    "over_budget": ("implementation", "Blocked", "Over budget: cancel it", CANCEL, True),
    "over_budget_asked": ("specification", "Blocked", "Over budget: cancel it", CANCEL, True),
    "rejected": ("implementation", "Blocked", "Rejected: reopen it", REOPEN, True),
    "reopened": ("implementation", None, "Implementing", [], False),
    "interrupted": ("implementation", "Paused", "Stopped midway", [], False),
    "session_ended": ("implementation", "Paused", "Stopped midway", [], False),
    "paused": PAUSED,
    "paused_and_changed": PAUSED,
    "paused_asked": ("validation", "Paused", "Needs your approval", APPROVE, True),
    "completed": ("done", None, None, [], False),
    "cancelled": (None, None, None, [], False),
}

# A document with what app.js uses of one. Setting innerHTML fails.
PAGE = r"""
const fs = require("fs"), vm = require("vm");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const find = (n, key) => n.dataset.key === key ? n : n.children.map(c => find(c, key)).find(Boolean);
let focused = null;
class N {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.on = {}; this.dataset = {}; this.style = {}; this.own = ""; }
  append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = c; this.own = ""; }
  setAttribute(k, v) { this.attrs[k] = v; if (k.startsWith("data-")) this.dataset[k.slice(5)] = v; }
  addEventListener(t, f) { this.on[t] = f; }
  set textContent(v) { this.own = String(v); this.children = []; }
  get textContent() { return this.own + this.children.map(c => c.textContent).join(" "); }
  set innerHTML(v) { throw new Error("innerHTML"); }
  showModal() { this.open = true; }
  close() {}
  focus() { focused = this.dataset.key; }
  dump() { return { tag: this.tag, cls: this.className || "", attrs: this.attrs, own: this.own, hidden: !!this.hidden,
    children: this.children.map(c => c.dump()) }; }
}
const fixed = {}, ready = [], streams = [];
global.Node = N;
global.document = {
  documentElement: new N("html"), activeElement: null,
  createElement: t => new N(t), createElementNS: (_, t) => new N(t),
  createTextNode: s => { const n = new N("#text"); n.own = String(s); return n; },
  querySelector: s => { const key = /^\[data-key="(.*)"\]$/.exec(s); return key ? find(fixed["#content"], key[1]) || null : fixed[s] ||= new N(s); },
  addEventListener: (t, f) => { if (t === "DOMContentLoaded") ready.push(f); },
};
global.window = { addEventListener() {} };
global.location = { hash: input.hash || "" };
global.localStorage = { getItem: () => null, setItem() {} };
global.matchMedia = () => ({ matches: false });
global.setInterval = () => 0;
global.EventSource = class { constructor() { streams.push(this); } };
global.fetch = async url => { const found = url.startsWith("/workspace") ? input.workspace : input.tasks[new URL(url, "http://x").searchParams.get("id")];
  return { ok: !!found, statusText: "Bad Request", text: async () => "", json: async () => found }; };
vm.runInThisContext(fs.readFileSync(input.script, "utf8") + "\n;globalThis.app = { state, VIEWS, showTask, showEvidence };");
(async () => {
  ready.forEach(f => f());
  const out = {};
  for (const data of [input.data, input.then]) if (data) { streams[0].onmessage({ data: JSON.stringify(data) });
    out.at_once = (fixed["#content"] ||= new N("#content")).dump(); await new Promise(setImmediate); }
  for (const s of ["#content", "#nav", "#title", "#warning"]) out[s] = (fixed[s] ||= new N(s)).dump();
  if (input.lost) { streams[0].onerror(); out.warning = fixed["#warning"].dump(); out.connection = fixed["#connection"].textContent;
    streams[0].onopen(); out.recovered = fixed["#warning"].dump(); }
  if (input.open) { await app.showTask(input.open); out.drawer = fixed["#drawer-body"].dump(); }
  if (input.evidence) { await app.showEvidence(input.evidence); out.drawer = fixed["#drawer-body"].dump(); }
  if (input.click) { const node = find(fixed["#content"], input.click); await node.on.click({ currentTarget: node });
    out.drawer = fixed["#drawer-body"].dump(); fixed["#drawer"].on.close(); out.focused = focused; }
  if (input.every) { out.views = {}; for (const v of Object.keys(app.VIEWS)) { app.state.view = v; out.views[v] = app.VIEWS[v].render().flat().map(n => n.dump()); } }
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def walk(node):
    yield node
    for child in node["children"]:
        yield from walk(child)


def text(node):
    return " ".join(filter(None, (n["own"] for n in walk(node))))


def having(node, cls):
    return [n for n in walk(node) if cls in n["cls"].split()]


def spec(capability, source):
    return daily.NOTES.replace("notes", capability).replace("Notes", capability.title()).replace(
        f"Code: {capability}.py", f"Code: {source}")


class Board(Clients):
    cli_as, agent, edit, review = daily.Daily.cli_as, daily.Daily.agent, daily.Daily.edit, daily.Daily.review
    http = test_monitor.DashboardTests.http

    def setUp(self):
        super().setUp()
        git_in(self.root, "init", "-q", "-b", "main")
        self.assertEqual(Path(git_in(self.root, "rev-parse", "--show-toplevel").strip()), self.root)
        self.write("README.md", "# Start\n")
        git_in(self.root, "add", "-A")
        git_in(self.root, "commit", "-qm", "base")
        self.command("index")

    def of(self, session):
        return self.tasks(session)[0]["id"]

    def done(self, session, title):
        self.prompt(f"Retitle the readme to {title}", session)
        self.assertIsNone(self.edit("README.md", f"# {title}\n", session))
        code, out = self.agent("finish", session=session)
        self.assertEqual(code, 0, out)

    def specified(self, session, capability, agreed=True):
        """A feature with its specification written and, unless not, agreed and coded."""
        self.prompt(f"Add {capability} to the notes", session)
        self.assertIsNone(self.edit(f".atipspec/specs/{capability}.md", spec(capability, f"{capability}.py"), session))
        if agreed is not None:
            self.edit(f"{capability}.py", "def find():\n    return []\n", session, yes=agreed)

    def stages(self):
        """One task in each stage; in specification, one of them waits for the person."""
        self.done("s-done", "Notes")
        self.prompt(f"{SCRIPT} tidy the helper", "s-code")
        self.assertIsNone(self.edit("helper.py", "x = 1\n", "s-code"))
        self.specified("s-spec", "tags", agreed=None)
        self.specified("s-ask", "folders", agreed=False)
        self.specified("s-review", "links")
        self.hook("Stop", "s-review", stop_hook_active=False)
        self.specified("s-check", "pins")
        self.review("s-check")

    def served(self, path="/events"):
        response = self.http(path)
        self.assertTrue(response.startswith("HTTP/1.1 200"), response[:300])
        body = response.split("\r\n\r\n", 1)[1]
        return json.loads(body.split("data: ")[1].split("\n\n")[0] if path.startswith("/events") else body)

    def change(self, session, **fields):
        """What is recorded of a task, as if it had got there."""
        key = self.of(session)
        with connect(self.ws) as db, transaction(db, write=True):
            body = json.loads(db.execute("SELECT body FROM tasks WHERE id=?", (key,)).fetchone()[0])
            body.update(fields)
            db.execute("UPDATE tasks SET body=?,status=? WHERE id=?", (json.dumps(body), body["status"], key))
        return key

    def report(self, **results):
        """A JUnit report of the tests of the specifications: True passes."""
        cases = "".join(f"<testcase classname='tests.test_{name}.{name.title()}' name='{test}'>"
                        + ("" if passed else "<failure message='no'/>") + "</testcase>"
                        for name, passed in results.items() for test in ("test_finds", "test_empty"))
        self.write(daily.REPORT, f"<testsuite>{cases}</testsuite>")

    def paint(self, data=None, **more):
        if not NODE:
            self.skipTest("Node runs the page script")
        done = subprocess.run([NODE, "-e", PAGE], input=json.dumps({"data": data, "script": str(RESOURCES / "app.js"), **more}),
                              capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def columns(self, painted):
        return {having(c, "stage-name")[0]["own"]: c for c in having(painted["#content"], "column")}

    # One way to get to each row of TABLE, as it happens with a client and a person. Each returns the task.

    def working(self):
        self.prompt("Change the helper", "s")
        self.assertIsNone(self.edit("helper.py", "x = 1\n", "s"))
        return self.of("s")

    def writing_specification(self):
        self.specified("s", "tags", agreed=None)
        return self.of("s")

    def specification_asked(self):
        self.specified("s", "tags", agreed=False)
        return self.of("s")

    def apart_asked(self):
        old = self.specification_asked()
        self.hook("Stop", "s", stop_hook_active=False)
        self.prompt("Change the readme", "s")
        self.edit("README.md", "# Other\n", "s")
        return next(t["id"] for t in self.tasks("s") if t["id"] != old)

    def action_asked(self):
        self.prompt("Change the shared configuration", "s")
        self.edit(".atipspec/workspace.shared.json", "{}\n", "s")
        return self.of("s")

    def no_tdd_asked(self):
        self.specified("s", "tags")
        self.agent("approve", "--no-tdd", self.of("s")[:12], session="s")
        return self.of("s")

    def integration_asked(self):
        self.write("migrations/001.sql", "CREATE TABLE a(x);\n")
        self.command("index")
        self.prompt("Delete the old data", "s")
        self.edit("migrations/001.sql", "DROP TABLE a;\n", "s")
        self.agent("finish", session="s")
        return self.of("s")

    def approved(self):
        return self.person_runs(self.integration_asked(), "approve")

    def integration_sent_back(self):
        return self.person_runs(self.integration_asked(), "task", "changes", "--note", "keep a copy")

    def specification_approved(self):
        return self.person_runs(self.specification_asked(), "approve")

    def approved_and_edited(self):
        key = self.approved()
        self.edit("migrations/001.sql", "DROP TABLE a; -- old\n", "s")
        return key

    def person_runs(self, key, *verb):
        code, out = self.cli_as([*verb, key], person=True)
        self.assertEqual(code, 0, out)
        return key

    def edit_declined(self):
        self.prompt("Change the helper", "s")
        self.hook("PreToolUse", "s", tool_name="Edit", tool_input={"file_path": "helper.py", "new_string": "x"},
                  tool_use_id=self.call_id())
        self.hook("Stop", "s", stop_hook_active=False)
        return self.of("s")

    def turn_ended(self):
        key = self.working()
        self.hook("Stop", "s", stop_hook_active=False)
        return key

    def awaits_review(self):
        self.specified("s", "tags")
        self.hook("Stop", "s", stop_hook_active=False)
        return self.of("s")

    def finished_unreviewed(self):
        self.prompt("Add tags to the notes", "s")
        self.assertIsNone(self.edit(".atipspec/specs/tags.md", spec("tags", "tags.py"), "s"))
        self.report(tags=False)
        self.edit("tags.py", "def find():\n    return []\n", "s", yes=True)
        self.report(tags=True)
        self.agent("finish", "--report", daily.REPORT, session="s")
        return self.of("s")

    def reviewed(self):
        self.specified("s", "tags")
        self.review("s")
        return self.of("s")

    def review_findings(self):
        self.specified("s", "tags")
        self.agent("review", "--task", session="s")
        self.agent("review", "--task", "--finding", "tags.py:1 finds nothing", session="s")
        return self.of("s")

    def failing_tests(self):
        self.specified("s", "tags")
        self.report(tags=False)
        self.agent("finish", "--report", daily.REPORT, session="s")
        return self.of("s")

    def configuration_changed(self):
        self.working()
        config = json.loads((self.root / MANIFEST).read_text(encoding="utf-8"))
        self.write(MANIFEST, json.dumps({**config, "idle_seconds": 90}))
        self.cli_as(["finish"], "s")
        return self.of("s")

    def reference_changed(self):
        self.working()
        git_in(self.root, "checkout", "-q", "-b", "other")
        self.cli_as(["finish"], "s")
        return self.of("s")

    def forbidden(self):
        key = self.working()
        self.assertIsNotNone(self.edit(".env", "A=1\n", "s"))
        return key

    def file_changed_outside(self):
        key = self.working()
        self.write("helper.py", "x = 2\n")
        self.assertIsNotNone(self.edit("helper.py", "x = 3\n", "s"))
        return key

    def never_started(self):
        held = self.working()
        self.cli_as(["workspace", "begin", "Also the helper", "--file", "file:root:helper.py"], person=True)
        return next(t["id"] for t in self.tasks() if t["id"] != held)

    def budget(self, then):
        self.ws.config["budgets"] = {"tools": 0}
        then()
        self.ws.config["budgets"] = {}
        return self.of("s")

    def over_budget(self):
        self.working()
        return self.budget(lambda: self.edit("helper.py", "x = 2\n", "s"))

    def over_budget_asked(self):
        self.specification_asked()
        return self.budget(lambda: self.shell("ls", "s"))

    def rejected(self):
        return self.person_runs(self.action_asked(), "task", "reject")

    def reopened(self):
        return self.person_runs(self.file_changed_outside(), "task", "reopen")

    def interrupted(self):
        key = self.working()
        self.hook("Interrupt", "s")
        return key

    def session_ended(self):
        key = self.working()
        self.hook("SessionEnd", "s", reason="exit")
        return key

    def paused(self):
        return self.person_runs(self.working(), "checkpoint")

    def paused_and_changed(self):
        key = self.paused()
        self.write("helper.py", "x = 2\n")  # by hand: no event says so
        return key

    def paused_asked(self):
        return self.person_runs(self.integration_asked(), "checkpoint")

    def completed(self):
        self.done("s", "Notes")
        return self.of("s")

    def cancelled(self):
        return self.person_runs(self.working(), "task", "cancel")

    def runs(self, command):
        """The command exactly as it is offered, run by a person. Then everything is as it was."""
        with tempfile.TemporaryDirectory() as kept:
            shutil.copytree(self.root, kept, dirs_exist_ok=True, symlinks=True)
            code, out = self.cli_as(shlex.split(command)[1:], person=True)
            remove_tree(self.root)
            shutil.copytree(kept, self.root, symlinks=True)
        self.assertEqual(code, 0, f"{command}\n{out}")

    def test_every_state_says_its_step_and_its_commands_work(self):
        boards, seen = {}, set()
        for name, (column, _, sentence, commands, waits) in TABLE.items():
            with self.subTest(name):
                self.setUp()
                key = getattr(self, name)()
                data = self.served()
                board = data["board"]
                seen.add(next((t["status"] for t in data["tasks"] if t["id"] == key), None))
                self.assertEqual([c["stage"] for c in board["columns"] if key in c["tasks"]], [column] if column else [])
                steps = board["next"].get(key, [])
                self.assertEqual(steps[0]["text"] if steps else None, sentence)
                self.assertEqual([s["command"] for s in steps if s["command"]], [c.format(key=key[:12]) for c in commands])
                self.assertEqual(key in board["waiting"], waits)
                detail = self.served(f"/task?id={key}")
                self.assertEqual(detail["next"], steps)
                boards[name] = data, key
                for step in steps:
                    if step["command"]:
                        self.runs(step["command"])
        # "created" is never left recorded and nothing writes "verified".
        self.assertEqual(seen, {*tracking.STATES} - {"created", "verified"})
        for name, (data, key) in boards.items():
            column, mark, _, _, waits = TABLE[name]
            if column:
                with self.subTest(name, painted=True):
                    cards = [n for n in walk(self.paint(data)["#content"]) if n["attrs"].get("data-key") == f"card-{key}"]
                    marks = [b["own"] for b in having(cards[0], "badge") if b["own"] in ("Failed", "Blocked", "Paused", "! Waiting for you")]
                    self.assertEqual(sorted(marks), sorted([*["! Waiting for you"] * waits, *[mark] * bool(mark)]))

    def test_the_board_has_one_column_per_stage(self):
        empty = self.served()
        self.assertEqual([(c["stage"], c["count"]) for c in empty["board"]["columns"]], [(stage, 0) for stage in STAGES])
        icon = re.search(r'<link rel="icon" href="data:image/svg\+xml,([^"]+)">', self.http("/"))  # no request for it
        assert icon is not None
        ElementTree.fromstring(unquote(icon[1]))
        self.stages()
        for number in range(5):
            self.done(f"s-more{number}", f"Title {number}")
        self.prompt("Drop this one", "s-drop")
        self.assertIsNone(self.edit("dropped.py", "x = 1\n", "s-drop"))
        dropped = self.of("s-drop")
        code, out = self.cli_as(["task", "cancel", dropped], person=True)
        self.assertEqual(code, 0, out)

        data = self.served()
        columns = data["board"]["columns"]
        self.assertEqual([c["stage"] for c in columns], STAGES)
        ids = {c["stage"]: c["tasks"] for c in columns}
        self.assertEqual(set(ids["specification"]), {self.of("s-spec"), self.of("s-ask")})
        for stage, session in (("implementation", "s-code"), ("review", "s-review"), ("validation", "s-check")):
            self.assertEqual(ids[stage], [self.of(session)], stage)
        self.assertEqual((columns[-1]["count"], len(ids["done"])), (6, 5))  # the recent ones, the rest counted
        self.assertEqual(ids["done"], [self.of(f"s-more{n}") for n in (4, 3, 2, 1, 0)])
        said = {key: (steps[0]["text"], steps[0]["command"]) for key, steps in data["board"]["next"].items() if steps}
        self.assertEqual(said[self.of("s-code")], ("Implementing", None))
        self.assertEqual(said[self.of("s-spec")], ("Writing the specification", None))
        self.assertEqual(said[self.of("s-review")], ("Needs a review", None))
        self.assertEqual(set(data["board"]["where"].values()), {""})  # one repository: its name says nothing
        self.assertFalse([stage for stage, found in ids.items() if dropped in found])

        # What a card opens: before finish, nothing is checked and nothing fails.
        key = ids["validation"][0]
        before = self.served(f"/task?id={key}")["criteria"]
        self.assertEqual({(c["result"], c["note"]) for c in before}, {(None, "")})
        self.agent("finish", session="s-check")
        detail = self.served(f"/task?id={key}")
        self.assertEqual((detail["criteria"][0]["id"], detail["criteria"][0]["proof"]),
                         ("AC-001", ["tests/test_pins.py::Pins::test_finds"]))

        first = self.paint(empty)
        self.assertIn("No tasks yet", text(first["#content"]))
        self.assertIn("atipspec init", text(first["#content"]))
        painted = self.columns(self.paint(data))
        self.assertEqual(list(painted), ["Specification", "Implementation", "Review", "Validation", "Done"])
        self.assertEqual([having(c, "count")[0]["own"] for c in painted.values()], ["2", "1", "1", "1", "6"])
        self.assertIn("1 older", text(painted["Done"]))
        self.assertEqual(len(having(painted["Done"], "card")), 5)
        card = text(having(painted["Implementation"], "card")[0])
        for shown in (f"{SCRIPT} tidy the helper", "Claude Code", "Implementing"):
            self.assertIn(shown, card)
        for hidden in ("root", "atipspec"):
            self.assertNotIn(hidden, card)
        self.assertNotIn("risk", card)  # only a high one is said
        self.assertIn("Waiting for you", text(painted["Specification"]))
        self.assertNotIn("Waiting for you", card)
        self.assertFalse([n for c in painted.values() for n in walk(c) if n["tag"] == "script"])
        task = next(t for t in data["tasks"] if t["id"] == ids["implementation"][0])
        for asked, warns in (({"status": "pending"}, True), ({"status": "approved"}, False), (None, False)):  # a warning is for who has to decide
            high = self.paint({**data, "tasks": [{**t, "risk": "HIGH", "approval": asked} if t is task else t for t in data["tasks"]]})
            self.assertEqual("High risk" in text(having(self.columns(high)["Implementation"], "card")[0]), warns)

        # What a card opens: criteria with their proof, reviews, checks and what was not verified.
        drawer = text(self.paint(data, open=key, tasks={key: detail})["drawer"])
        for shown in ("Criteria", "AC-001", "tests/test_pins.py::Pins::test_finds", "Reviews", "code: passed",
                      "Checks passed", "Not verified", "does not pass"):
            self.assertIn(shown, drawer)
        self.assertIn("pins AC-001", drawer)
        for checks, shown in (([{"name": "scope", "status": "PASSED"}], "Every check passed."), ([], "No check has run yet.")):
            painted = self.paint(data, open=key, tasks={key: {**detail, "checks": checks}})
            self.assertIn(shown, text(painted["drawer"]))
        # What a person accepted is on its own, never among what was checked nor as if nothing had been left out.
        for others in ([], [{"name": "scope", "status": "PASSED"}]):
            accepted = [*others, {"name": "security review", "status": "ACCEPTED", "detail": "accepted by a person without a review"}]
            painted = text(self.paint(data, open=key, tasks={key: {**detail, "checks": accepted}})["drawer"])
            self.assertLess(painted.index("Accepted by a person"), painted.index("security review:"))
            self.assertLess(painted.index("Checks passed"), painted.index("Accepted by a person"))
            self.assertNotIn("Every check passed.", painted)
        # A click on a card opens its detail, and closing it gives the focus back to the card.
        painted = self.paint(data, click=f"card-{key}", tasks={key: detail})
        self.assertIn("AC-001", text(painted["drawer"]))
        self.assertEqual(painted["focused"], f"card-{key}")
        # A task that does not go on says so on its card.
        stopped = self.of("s-code")
        for status, mark in (("failed", "Failed"), ("blocked", "Blocked"), ("interrupted", "Paused")):
            changed = {**data, "tasks": [{**t, "status": status} if t["id"] == stopped else t for t in data["tasks"]]}
            self.assertIn(mark, text(having(self.columns(self.paint(changed))["Implementation"], "card")[0]))

    def test_each_criterion_says_its_specification_and_its_result(self):
        self.prompt("Add tags and pins to the notes", "s-two")
        for capability in ("tags", "pins"):
            self.assertIsNone(self.edit(f".atipspec/specs/{capability}.md", spec(capability, f"{capability}.py"), "s-two"))
        self.report(pins=False)  # seen failing: only the tests of pins
        self.edit("tags.py", "def find():\n    return []\n", "s-two", yes=True)
        key = self.of("s-two")
        rows = lambda: {(c["spec"], c["id"]): c for c in self.served(f"/task?id={key}")["criteria"]}
        self.assertEqual({(c["result"], c["note"]) for c in rows().values()}, {(None, "")})  # nothing was checked yet
        self.report(tags=True, pins=False)
        self.agent("finish", "--report", daily.REPORT, session="s-two")
        self.assertEqual(rows()["pins", "AC-001"]["result"], "BLOCKED")
        self.report(tags=True, pins=True)
        self.agent("finish", "--report", daily.REPORT, session="s-two")
        found = rows()
        self.assertEqual(len(found), 4)
        self.assertEqual((found["pins", "AC-001"]["result"], found["pins", "AC-001"]["note"]), ("PASSED", ""))
        self.assertEqual(found["tags", "AC-001"]["result"], "UNKNOWN")  # it passes, and nobody saw it fail
        self.assertIn("not seen failing", found["tags", "AC-001"]["note"])
        # The board says it from "test first": the CLI and --json have no row of their own for it.
        checks = self.command("show", key=key)["checks"]
        unseen = next(c["unseen"] for c in checks if c["name"] == "test first")
        self.assertEqual(unseen, [["file:root:.atipspec/specs/tags.md", "AC-001"], ["file:root:.atipspec/specs/tags.md", "AC-002"]])
        self.assertEqual(sorted(c["spec"].split("/")[-1] for c in checks if c["name"] == "criterion"), ["pins.md"] * 2)
        data, detail = self.served(), self.served(f"/task?id={key}")

        # Its text is another one now: what the check said was about the earlier one.
        page = self.root / ".atipspec/specs/pins.md"
        earlier = page.read_text(encoding="utf-8")
        page.write_text(earlier.replace("contain the text", "start with the text"), encoding="utf-8")
        self.assertEqual({(c["result"], c["note"]) for k, c in rows().items() if k[0] == "pins"}, {(None, "The specification changed since this check")})
        self.assertEqual(rows()["tags", "AC-001"]["result"], "UNKNOWN")
        page.write_text(earlier, encoding="utf-8")

        # A criterion of the other specification with the same ID, which this task did not change: nothing is said of it.
        self.change("s-two", checks=[c for c in checks if c["name"] != "criterion"])
        self.assertEqual({k: c["result"] for k, c in rows().items() if k[0] == "pins"}, {("pins", "AC-001"): None, ("pins", "AC-002"): None})
        # Checks recorded before they said their specification: nothing says whose they are.
        self.change("s-two", checks=[{k: v for k, v in c.items() if k not in ("spec", "unseen")} for c in checks])
        self.assertEqual({c["result"] for c in rows().values()}, {None})

        drawer = text(self.paint(data, open=key, tasks={key: detail})["drawer"])
        criteria = drawer.split("Reviews")[0]  # said on its row, not only among the checks
        for shown in ("verified by a test  pins AC-001", "not verified  tags AC-001", "not seen failing"):
            self.assertIn(shown, criteria)

    def test_a_criterion_that_a_person_observes_says_so(self):
        self.prompt("Add tags to the notes", "s")
        written = spec("tags", "tags.py").replace("AC-002:", "AC-002 [manual]:").replace("  - Test: tests/test_tags.py::Tags::test_empty\n", "")
        self.assertIsNone(self.edit(".atipspec/specs/tags.md", written, "s"))
        self.report(tags=False)
        self.edit("tags.py", "def find():\n    return []\n", "s", yes=True)
        self.report(tags=True)
        self.agent("finish", "--report", daily.REPORT, session="s")
        key = self.of("s")
        data, detail = self.served(), self.served(f"/task?id={key}")
        found = {c["id"]: c for c in detail["criteria"]}
        self.assertEqual((found["AC-001"]["result"], found["AC-002"]["result"]), ("PASSED", "UNKNOWN"))
        self.assertIn("for a person to check", found["AC-002"]["note"])
        self.assertIn("No test: somebody looks at it", text(self.paint(data, open=key, tasks={key: detail})["drawer"]))

    def test_with_several_repositories_the_card_names_their_folders(self):
        (self.root / "web-app").mkdir()
        code, out = self.cli_as(["workspace", "register", "web", "web-app"], person=True)
        self.assertEqual(code, 0, out)
        self.command("index")
        self.prompt("Change the page", "s-web")
        self.assertIsNone(self.edit("web-app/page.py", "x = 1\n", "s-web"))
        key = self.change("s-web", repositories=["root", "web"])
        data = self.served()
        self.assertEqual(data["board"]["where"][key], f"{self.root.name}, web-app")
        self.assertIsNone(self.edit(".atipspec/specs/tags.md", spec("tags", "web-app/page.py"), "s-web"))
        self.assertEqual({c["spec"] for c in self.served(f"/task?id={key}")["criteria"]}, {f"{self.root.name}/tags"})
        card = text(having(self.columns(self.paint(data))["Implementation"], "card")[0])
        self.assertIn(f"{self.root.name}, web-app", card)

    def test_an_unfinished_task_is_never_cut(self):
        self.done("s-old", "Old")
        self.stages()
        everything = {t["id"] for t in self.served()["tasks"] if t["status"] != "completed"}
        real = monitor.monitor
        with patch("atipspec.harness.monitor.monitor", new=lambda db: real(db, limit=1)):
            data = self.served()
        self.assertEqual({t["id"] for t in data["tasks"] if t["status"] != "completed"}, everything)
        self.assertNotIn(self.of("s-old"), [t["id"] for t in data["tasks"]])  # the limit cuts finished ones
        self.assertEqual(len(data["tasks"]), len({t["id"] for t in data["tasks"]}))
        self.assertIn(self.of("s-ask"), data["board"]["waiting"])

    def test_the_board_counts_running_tasks(self):
        for session in ("s-live", "s-idle", "s-gone"):
            self.prompt(f"Change {session}", session)
            self.assertIsNone(self.edit(f"{session}.py", "x = 1\n", session))
        self.done("s-done", "Notes")  # its session is alive, its task is finished
        self.prompt("Change s-stop", "s-stop")
        self.assertIsNone(self.edit("s-stop.py", "x = 1\n", "s-stop"))
        self.hook("Stop", "s-stop", stop_hook_active=False)  # it ended its turn
        self.specified("s-ask", "folders", agreed=False)  # it waits for the person
        self.hook("SessionEnd", "s-gone", reason="exit")
        old = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
        with connect(self.ws) as db, transaction(db, write=True):
            db.execute("UPDATE agents SET updated=? WHERE session='s-idle'", (old,))
        data = self.served()
        self.assertEqual(len([t for t in data["tasks"] if t["stage"] != "done"]), 5)  # open is not running
        self.assertEqual(data["board"]["running"], [self.of("s-live")])
        with patch("atipspec.harness.store.agents", new=lambda db: []):  # however many sessions are listed
            self.assertEqual(self.served()["board"]["running"], [self.of("s-live")])
        # A new connection that is up to date gets no board: only one that reconnects does.
        current = self.http(f"/events?after={data['sequence']}")
        self.assertEqual((current.count("data: "), current.count(": heartbeat")), (0, 1))

        # A session that goes quiet writes no event: the stream sends the board again when its time is up.
        sent, waits = io.BytesIO(), []

        class Writer:
            write = sent.write

            def get_extra_info(self, name):
                return ("127.0.0.1", 8765)

            async def drain(self):
                waits.append(1)
                if len(waits) == 2:
                    reader.feed_eof()

            def close(self):
                pass

        async def later(*args):
            pass

        async def stream():
            nonlocal reader
            reader = asyncio.StreamReader()
            reader.feed_data(b"GET /events HTTP/1.1\r\nHost: 127.0.0.1:8765\r\n" + again + b"\r\n")
            await dashboard.handle(self.root, reader, Writer())

        reader, again = None, b""
        for now, messages in ((0, 1), (data["board"]["expires"] + 1, 2)):
            sent.seek(0)
            sent.truncate()
            waits.clear()
            with patch("atipspec.harness.dashboard.asyncio.sleep", new=later), \
                    patch("atipspec.harness.dashboard.time.time", return_value=now):
                asyncio.run(stream())
            self.assertEqual(sent.getvalue().count(b"data: "), messages, now)
        # A page that reconnects may still show as running what stopped with no event: it gets the board once.
        again = f"Last-Event-ID: {data['sequence']}\r\n".encode()
        sent.seek(0)
        sent.truncate()
        waits.clear()
        with patch("atipspec.harness.dashboard.asyncio.sleep", new=later):
            asyncio.run(stream())
        self.assertEqual((sent.getvalue().count(b"data: "), sent.getvalue().count(b": heartbeat")), (1, 1))

        painted = self.paint(data, lost=True)
        self.assertIn("1 running now · 1 waiting for you", text(painted["#content"]))
        marked = [text(c) for c in having(painted["#content"], "card") if having(c, "running")]
        self.assertEqual(len(marked), 1)
        self.assertIn("Change s-live", marked[0])
        self.assertFalse(painted["warning"]["hidden"])
        self.assertIn("not answering", painted["warning"]["own"])
        self.assertTrue(painted["recovered"]["hidden"])

    def recorded(self):
        """Everything AtipSpec keeps: the rows of its databases and its files."""
        with connect(self.ws) as db:
            rows = {(schema, table): sorted(map(repr, map(tuple, db.execute(f"SELECT * FROM {schema}.{table}"))))
                    for schema in ("main", "state") for (table,) in db.execute(
                        f"SELECT name FROM {schema}.sqlite_master WHERE type='table' AND name NOT LIKE '%search%'").fetchall()}
        return rows, {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*")
                      if p.is_file() and ".git" not in p.parts and ".db" not in p.name}

    def starts(self):
        """The server as `monitor --web` starts it, until it prints its address."""
        async def start():
            ready = asyncio.Event()
            server = asyncio.ensure_future(dashboard.dashboard(self.root, 0, ready=lambda url: ready.set()))
            waiting = asyncio.ensure_future(ready.wait())
            await asyncio.wait({server, waiting}, return_when=asyncio.FIRST_COMPLETED)
            if server.done():
                server.result()
            server.cancel()
            await asyncio.gather(server, return_exceptions=True)

        with patch("builtins.print"):
            asyncio.run(start())

    def test_the_board_records_nothing(self):
        key = self.paused_and_changed()
        self.done("s-done", "Notes")
        self.write("helper.py", "x = 3\n")  # nobody indexed it
        evidence = next(t for t in self.served()["tasks"] if t["status"] == "completed")["evidence"]
        before = self.recorded()
        with connect(self.ws) as other, transaction(other, write=True):  # finish holds the writer while its commands run
            started = time.monotonic()
            self.starts()
            for path in ("/events", f"/task?id={key}", "/workspace", "/diagnostics", "/search?q=helper",
                         "/graph?id=repo:root", f"/evidence?id={evidence}"):
                self.served(path)
            self.assertLess(time.monotonic() - started, 4)
        self.assertEqual(self.recorded(), before)

    def test_without_an_index_nothing_is_said_of_the_project(self):
        """A clone that was just made. It says how to read it, and does not read it."""
        self.write(".atipspec/decisions/DEC-001-cache.md", "---\ntitle: Cache\nstatus: proposed\naffects: [notes]\n---\n\nText\n")
        for path in (self.root / ".atipspec").glob("*.db*"):
            path.unlink()
        data, workspace, checks = self.served(), self.served("/workspace"), self.served("/diagnostics")
        self.assertIsNone(data["snapshot"])
        self.assertIn(("index", "ERROR", "Not indexed yet: run `atipspec index`"), [(c["name"], c["state"], c["detail"]) for c in checks["checks"]])
        self.assertFalse({"memory", "knowledge", "repositories"} & {c["name"] for c in checks["checks"]})
        painted = self.paint(data, workspace=workspace, hash="#board")
        shown = text(painted["#content"])
        self.assertIn("Not indexed yet", shown)
        self.assertIn("Not indexed yet: run `atipspec index`", painted["#warning"]["own"])
        for page in (shown, text(self.paint(data, workspace=workspace, hash="#workspace")["#content"])):
            self.assertIn("Run atipspec index", page)
            for claim in ("No tasks yet", "No repositories", "Nothing is waiting", "None"):
                self.assertNotIn(claim, page)
        self.command("index")
        again = self.paint(data, then=self.served(), workspace=self.served("/workspace"))
        self.assertTrue(again["#warning"]["hidden"])
        self.assertIn("Decision to accept or discard", text(again["#content"]))

    def test_the_context_inspector_follows_the_task(self):
        first, key = self.served(), self.working()
        self.assertIn("No task yet", text(self.paint(first, hash="#context")["#content"]))
        shown = text(self.paint(first, then=self.served(), hash="#context", tasks={key: self.served(f"/task?id={key}")})["#content"])
        self.assertIn("Mandatory", shown)

    def test_a_damaged_index_says_so_and_is_rebuilt(self):
        key = self.working()
        with connect(self.ws) as db, transaction(db, write=True):
            db.execute("UPDATE main.meta SET value='{\"half' WHERE key='coverage'")
        with self.assertRaisesRegex(AtipSpecError, "run atipspec index --rebuild"):
            self.starts()  # the server says it before it prints an address
        self.assertIn("preserved", self.command("index", rebuild=True))
        self.assertEqual([t["id"] for t in self.served()["tasks"]], [key])

    def test_what_cannot_be_read_affects_only_its_own(self):
        self.done("s-done", "Notes")
        self.specified("s-spec", "tags")
        self.prompt("Change the helper", "s-pause")
        self.assertIsNone(self.edit("helper.py", "x = 1\n", "s-pause"))
        self.person_runs(self.of("s-pause"), "checkpoint")
        remember(self.ws, {"id": "cache", "kind": "decision", "state": "proposed", "scope": "workspace", "text": "Cache the search"})
        self.command("index")
        broken, others = self.of("s-spec"), [self.of("s-done"), self.of("s-pause")]
        evidence = next(t for t in self.served()["tasks"] if t["id"] == others[0])["evidence"]
        whole = self.served()
        records = self.root / ".atipspec/state/records"
        missing = "No criteria to show: it was deleted or retired, or it cannot be read"

        def sql(statement, *args):
            def run():
                with connect(self.ws) as db, transaction(db, write=True):
                    db.execute(statement, args)
            return run

        def files(folder, change):
            def run():
                found = [p for p in folder.rglob("*") if p.is_file()] if folder.is_dir() else [folder]
                self.assertTrue(found, folder)
                for path in found:
                    path.chmod(0o600)
                    change(path)
            return run

        half = lambda p: p.write_bytes(b'{"half": \xff')
        closed = lambda p: p.chmod(0)
        page = self.root / ".atipspec/specs/tags.md"
        cases = {f"{name} {how}": files(folder, change)
                 for name, folder in (("memory", self.root / ".atipspec/memory"), ("specification", page), ("code", self.root / "helper.py"),
                                      *((kind, records / kind) for kind in ("checkpoint", "execution", "evidence")))
                 # Windows has no permission that stops its owner from reading.
                 for how, change in (("broken", half), *[("closed", closed)] * (os.name == "posix"), ("missing", Path.unlink))}
        body = "UPDATE tasks SET body=? WHERE id=?"
        cases |= {f"task {written}": sql(body, written, broken) for written in ('{"half', "", "{}", "[]", "null", '{"status": "blocked"}')}
        cases |= {"task usage": sql("UPDATE tasks SET body=json_set(body,'$.usage',json('[1]'),'$.status','implemented') WHERE id=?", broken),
                  "event list": sql("UPDATE events SET metrics='[1]' WHERE seq IN (SELECT seq FROM events ORDER BY seq DESC LIMIT 3)"),
                  "task fields": sql("UPDATE tasks SET body=json_set(body,'$.checks',json('[1]'),'$.approval',7) WHERE id=?", broken),
                  "event": sql("UPDATE events SET metrics='{\"half' WHERE seq IN (SELECT seq FROM events ORDER BY seq DESC LIMIT 3)"),
                  "session": sql("UPDATE agents SET updated='no date' WHERE session='s-spec'")}
        for name, breaks in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as kept:
                shutil.copytree(self.root, kept, dirs_exist_ok=True, symlinks=True)
                try:
                    breaks()
                    self.starts()
                    data = self.served()
                    self.assertEqual({t["id"] for t in data["tasks"]}, {broken, *others})
                    for key in others:
                        self.assertEqual(data["board"]["next"][key], whole["board"]["next"][key])
                        self.assertEqual([key in c["tasks"] for c in data["board"]["columns"]], [key in c["tasks"] for c in whole["board"]["columns"]])
                        self.assertEqual(self.served(f"/task?id={key}")["next"], whole["board"]["next"][key])
                    self.assertEqual(data["board"]["notes"], whole["board"]["notes"])
                    if name.startswith("task"):
                        self.assertEqual(data["board"]["next"][broken], [{"text": "This task could not be read", "command": None}])
                        self.assertEqual(sum(broken in c["tasks"] for c in data["board"]["columns"]), 1)
                        if NODE:
                            painted = self.paint(data, every=True, open=broken, tasks={})
                            self.assertIn("This task could not be read", text(painted["#content"]))
                            self.assertIn("This task could not be read", text(painted["drawer"]))
                        self.assertIn(broken[:12], self.cli_as(["monitor", "--once"], person=True)[1])  # the terminal shows them too
                    else:
                        self.assertEqual(data["board"]["next"], whole["board"]["next"])
                        found = self.served(f"/task?id={broken}")["criteria"]
                        self.assertEqual([c["text"] for c in found if not c["id"]], [missing] * name.startswith("specification"))
                        self.assertEqual(len(found), 1 if name.startswith("specification") else 2)
                    self.assertIn(self.http(f"/evidence?id={evidence}")[9:12], ("400", "500") if name.startswith("evidence") else ("200",))
                finally:
                    for path in [p for p in self.root.rglob("*") if p.is_file()]:
                        path.chmod(0o600)
                    remove_tree(self.root)
                    shutil.copytree(kept, self.root, symlinks=True)

    def test_a_record_of_other_content_says_so(self):
        self.done("s", "Notes")
        key = self.served()["records"][0]["id"]
        self.assertTrue(self.served(f"/evidence?id={key}")["current"])
        self.write("helper.py", "x = 1\n")
        self.command("index")
        data, record = self.served(), self.served(f"/evidence?id={key}")
        self.assertFalse(record["current"])
        shown = text(self.paint(data, evidence=key, tasks={key: record})["drawer"])
        for said in ("The workspace changed after this record", "PASSED", "implementation"):
            self.assertIn(said, shown)
        self.assertNotIn("changed after", text(self.paint(data, evidence=key, tasks={key: {**record, "current": True}})["drawer"]))
        self.assertIn("missing or damaged", text(self.paint(data, evidence=key, tasks={})["drawer"]))

    def test_running_follows_the_session_and_not_what_a_person_does(self):
        running = lambda: self.served()["board"]["running"]
        for session in ("s-on", "s-finish", "s-pause", "s-resume"):
            self.prompt(f"Change {session}", session)
            self.assertIsNone(self.edit(f"{session}.py", "x = 1\n", session))
            if session in ("s-on", "s-resume"):
                self.hook("Stop", session, stop_hook_active=False)
        self.assertEqual(set(running()), {self.of("s-finish"), self.of("s-pause")})
        self.change("s-finish", status="failed")  # its turn is open: it is fixing it
        self.assertIn(self.of("s-finish"), running())
        self.change("s-finish", status="in_progress")
        # It goes on editing after it ended its turn, with no prompt in between.
        self.assertIsNone(self.edit("s-on.py", "x = 2\n", "s-on"))
        self.assertIn(self.of("s-on"), running())
        # From a terminal, with the turns of the sessions still open: nothing of it is running.
        self.person_runs(self.of("s-finish"), "finish")
        self.person_runs(self.of("s-pause"), "checkpoint")
        self.person_runs(self.of("s-resume"), "checkpoint")
        code, out = self.cli_as(["resume", self.of("s-resume"), "--session", "s-resume", "--client", "claude"], person=True)
        self.assertEqual(code, 0, out)
        self.assertEqual(running(), [self.of("s-on")])

    def test_what_needs_the_person_comes_first(self):
        self.stages()
        working = self.of("s-code")
        self.write("migrations/001.sql", "CREATE TABLE a(x);\n")
        self.command("index")
        self.prompt("Delete the old data", "s-risk")
        self.edit("migrations/001.sql", "DROP TABLE a;\n", "s-risk")
        self.agent("finish", session="s-risk")  # HIGH: a person decides before it is integrated
        data = self.served()
        waiting = data["board"]["waiting"]
        self.assertEqual(set(waiting), {self.of("s-ask"), self.of("s-risk")})
        self.assertNotIn(working, waiting)
        # The sentence and the command come apart from the server, the command in the short form of the help.
        steps = data["board"]["next"]
        for key in waiting:
            self.assertEqual(steps[key][0], {"text": "Needs your approval", "command": f"atipspec approve {key[:12]}"})
            shown = self.cli_as(["task", "show", key], person=True)[1]  # the CLI says the same short form
            self.assertIn(f"atipspec approve {key[:12]}", shown)
            self.assertNotIn("task approve", shown)
        self.assertFalse([s for found in steps.values() for s in found if "atipspec" in s["text"]])
        step = tracking.next_step(self.command("show", key=self.of("s-ask")))[0]
        for copied in (copy.copy(step), copy.deepcopy(step), tracking.Step(str(step))):
            self.assertEqual(copied, step)
        self.assertEqual((copy.deepcopy(step).run, tracking.Step("x").say), (step.run, ""))
        script = (RESOURCES / "app.js").read_text(encoding="utf-8")
        for own in ("function nextStep", "atipspec finish $", "atipspec resume $", "atipspec task approve", "lastIndexOf"):
            self.assertNotIn(own, script)  # none is built or cut by the page
        painted = self.paint(data, every=True)
        content = painted["#content"]
        first = content["children"][0]
        self.assertIn("waiting", first["cls"])
        self.assertIn("Waiting for you (2)", text(first))
        for key in waiting:
            task = next(t for t in data["tasks"] if t["id"] == key)
            self.assertIn(task["goal"], text(first))
            self.assertIn(data["board"]["asks"][key], text(first))  # what they decide, and not how it is recorded
            # The command is only where there is no other way to answer. The technical views have it always.
            self.assertEqual(steps[key][0]["command"] in [n["own"] for n in having(first, "cmd")], data["board"]["answer"][key] == "terminal")
        self.assertEqual(data["board"]["answer"], {self.of("s-ask"): "client", self.of("s-risk"): "terminal"})
        self.assertNotIn("no security review of this change", text(first))
        self.assertEqual(data["board"]["asks"][self.of("s-risk")], "This change has HIGH risk. Do you accept it as it is now?")
        self.assertIn(f"Copy: atipspec approve {self.of('s-risk')[:12]}", [n["attrs"].get("aria-label") for n in walk(first)])
        self.assertIn(f"atipspec approve {waiting[0][:12]}", [n["own"] for v in painted["views"]["reviews"] for n in having(v, "cmd")])
        self.assertNotIn("tidy the helper", text(first))
        self.assertEqual([n["own"] for n in having(painted["#nav"]["children"][0], "count")], ["2"])
        key = self.of("s-risk")
        clicked = self.paint(data, click=f"wait-{key}", tasks={key: self.served(f"/task?id={key}")})
        self.assertIn("Delete the old data", text(clicked["drawer"]))
        self.assertEqual(clicked["focused"], f"wait-{key}")
        # The detail gives every way to answer, not only the first.
        self.assertEqual([n["own"] for n in having(clicked["drawer"], "cmd")], [c.format(key=key[:12]) for c in APPROVE])
        # Only commands that run as they are given, and none for a task that was cancelled while it waited.
        offered = lambda painted: [n["own"] for v in painted["views"]["reviews"] for n in having(v, "cmd")]
        self.assertFalse([c for c in offered(painted) if "<" in c])
        self.person_runs(key, "task", "cancel")
        self.assertFalse([c for c in offered(self.paint(self.served(), every=True)) if key[:12] in c])

    def test_every_reason_to_wait_for_a_person_is_on_top(self):
        for name in ("over", "no", "stuck", "quiet"):
            self.prompt(f"Change {name}", f"s-{name}")
            self.assertIsNone(self.edit(f"{name}.py", "x = 1\n", f"s-{name}"))
        for number, size in enumerate(("10", "20")):
            remember(self.ws, {"id": f"limit-{number}", "kind": "decision", "state": "current", "scope": "workspace",
                               "claim": "page-size", "text": f"Pages have {size} rows"})
        for number in (2, 3):  # a second conflict
            remember(self.ws, {"id": f"order-{number}", "kind": "decision", "state": "current", "scope": "workspace",
                               "claim": "sort-order", "text": f"Sorted by column {number}"})
        remember(self.ws, {"id": "cache", "kind": "decision", "state": "proposed", "scope": "workspace",
                           "text": "Cache the search"})
        remember(self.ws, {"id": "seen", "kind": "decision", "state": "observed", "scope": "workspace",
                           "claim": "page-size", "text": "Pages have 30 rows"})
        remember(self.ws, {"id": "newer", "kind": "decision", "state": "current", "scope": "workspace",
                           "text": "Sorted by name", "links": [{"type": "supersedes", "to": "mem:order-2"}]})
        # What blocks finish and is nobody's to decide: a reference that leads nowhere and a file that cannot be read.
        remember(self.ws, {"id": "search", "kind": "requirement", "state": "current", "scope": "workspace",
                           "text": "Search", "links": [{"type": "decided-by", "to": "mem:missing"}]})
        self.write("broken.py", "def (:\n")
        self.command("index")
        over = self.change("s-over", exceeded="budget-exceeded:tools")
        rejected = self.change("s-no", rejected="rejected: no", status="blocked")
        stuck = self.change("s-stuck", status="blocked", checks=[])
        never = self.change("s-quiet", execution=None)
        data = self.served()
        self.assertEqual(set(data["board"]["waiting"]), {over, rejected, stuck, never})
        for key, verb in ((over, "cancel"), (rejected, "reopen"), (stuck, "reopen"), (never, "cancel")):
            self.assertEqual(data["board"]["next"][key][0]["command"], f"atipspec task {verb} {key[:12]}")
        notes = " ".join(f"{n['kind']} {n['text']}" for n in data["board"]["notes"])
        for shown in ("finish", "page-size", "sort-order", "mem:cache", "mem:seen: observed", "mem:newer: supersedes"):
            self.assertIn(shown, notes)
        self.assertEqual({n["status"] for n in data["board"]["notes"]}, {"blocked", "pending"})  # a proposal blocks nothing
        blocks = " ".join(data["board"]["blocks"])
        for shown in ("mem:missing", "broken.py"):
            self.assertIn(shown, blocks)
            self.assertNotIn(shown, notes)
        for shown in ("page-size", "sort-order", "mem:seen", "mem:newer"):
            self.assertNotIn(shown, blocks)
        painted = self.paint(data)
        first, second = painted["#content"]["children"][:2]
        for shown in ("Waiting for you (9)", "page-size", "sort-order", "mem:cache"):
            self.assertIn(shown, text(first))
        self.assertNotIn("broken.py", text(first))
        for shown in ("Blocks finish", "mem:missing", "broken.py"):
            self.assertIn(shown, text(second))
        self.assertNotIn("Knowledge conflict", text(second))
        self.assertEqual([n["own"] for n in having(painted["#nav"]["children"][0], "count")], ["9"])
        # With no task at all, what blocks is still said.
        alone = self.paint({**data, "tasks": [], "board": {**data["board"], "waiting": [], "next": {},
                            "columns": [{**c, "count": 0, "tasks": []} for c in data["board"]["columns"]]}})
        for shown in ("page-size", "broken.py", "No tasks yet"):
            self.assertIn(shown, text(alone["#content"]))
        # The note says how to decide on a proposal, and doing it takes it off.
        said = next(n["text"] for n in data["board"]["notes"] if "mem:cache" in n["text"])
        self.assertIn("set state to current or discarded in .atipspec/memory/cache.json", said)
        path = self.root / ".atipspec/memory/cache.json"
        self.write(".atipspec/memory/cache.json", json.dumps({**json.loads(path.read_text(encoding="utf-8")), "state": "discarded"}))
        self.command("index")
        self.assertFalse([n for n in self.served()["board"]["notes"] if "mem:cache" in n["text"]])

    def test_a_decision_of_the_contract_is_accepted_with_it(self):
        for name, affects in (("DEC-001-stack", "[contract:stack]"), ("DEC-002-all", "[]"), ("DEC-003-notes", "[notes]")):
            self.write(f".atipspec/decisions/{name}.md", f"---\ntitle: {name}\nstatus: proposed\naffects: {affects}\n---\n\nText\n")
        self.command("index")
        said = lambda: {n["text"].split(":")[3]: n["text"] for n in self.served()["board"]["notes"]}
        # Without guided delivery there is no contract to present.
        self.assertIn("set status to accepted or rejected in .atipspec/decisions/DEC-001-stack.md", said()["DEC-001-stack"])
        self.write(".atipspec/config.yaml", "language: en\n")
        self.command("index")
        notes = said()
        source = (RESOURCES.parents[1] / "cli.py").read_text(encoding="utf-8")
        for name in ("DEC-001-stack", "DEC-002-all"):  # what the CLI says when it creates one
            said = notes[name].split(". ", 1)[1]
            self.assertEqual(said, "It is accepted with the contract: present `atipspec proposal contract`; never edit its status by hand")
            self.assertIn(said, source.replace('"\n                  "', ""))
        self.assertIn("set status to accepted or rejected in .atipspec/decisions/DEC-003-notes.md", notes["DEC-003-notes"])

    def test_what_the_index_says_is_cleaned_before_it_is_shown(self):
        self.working()
        secret = "password=hunter22hunter22"
        with connect(self.ws) as db, transaction(db, write=True):
            put(db, "issues", [f"mem:a: conflicting current claim {secret}\x1b[31m", f"file:root:a.py: {secret}\x1b[31m " + "y" * 900])
            db.execute("INSERT INTO nodes(id,owner,kind,state,title) VALUES('mem:x','file:root:.atipspec/memory/x.json','decision','proposed',?)",
                       (secret + "\x1b[31m",))
        board = self.served()["board"]
        self.assertEqual((len(board["notes"]), len(board["blocks"])), (2, 1))
        self.assertNotIn("hunter22", json.dumps(board))
        self.assertNotIn("\\u001b", json.dumps(board))
        self.assertLessEqual(len(board["blocks"][0]), 300)

    def test_an_event_shows_only_the_data_it_has(self):
        self.working()
        data = self.served()
        data["history"] = [{**data["history"][-1], "topic": "task.updated", "metrics": {"evidence": None, "reason": None, "risk": "LOW"}}]
        for view in ("overview", "activity"):
            shown = " ".join(text(n) for n in self.paint(data, every=True)["views"][view])
            self.assertIn("risk=LOW", shown)
            self.assertNotIn("null", shown)

    def test_a_session_that_ended_midway_says_so(self):
        self.prompt("Change the helper", "s-code")
        self.assertIsNone(self.edit("helper.py", "x = 1\n", "s-code"))
        self.hook("SessionEnd", "s-code", reason="exit")
        self.assertEqual(self.served()["board"]["next"][self.of("s-code")], [{"text": "Stopped midway", "command": None}])

    def test_no_report_or_file_name_reaches_a_command_of_the_board(self):
        self.prompt("Change the helper", "s-code")
        self.assertIsNone(self.edit("x; rm -rf y.py", "x = 1\n", "s-code"))
        name = ".atipspec/tmp/atipspec x; touch PWNED; #.xml"
        self.write(name, "<testsuite><testcase classname='a.B' name='test_a'><failure/></testcase></testsuite>")
        self.cli_as(["finish", "--report", name], "s-code")
        key = self.of("s-code")
        self.assertIn("PWNED", self.cli_as(["task", "show", key], person=True)[1])  # the CLI quotes it for the agent
        for status in ("failed", "blocked", "implemented"):
            self.change("s-code", status=status)
            data = self.served()
            detail = self.served(f"/task?id={key}")
            self.assertNotIn("PWNED", json.dumps([data["board"]["next"], detail["next"]]))
        self.person_runs(key, "checkpoint")
        self.write("x; rm -rf y.py", "x = 2\n")
        self.assertEqual(self.served()["board"]["next"][key], [{"text": PAUSED[2], "command": None}])

    def test_what_was_shown_of_a_task_stays_until_the_new_one_arrives(self):
        """An empty page, while it is asked for, would lose the place where the person was reading."""
        self.stages()
        data = self.served()
        details = {t["id"]: self.served(f"/task?id={t['id']}") for t in data["tasks"]}
        for view, shown in (("context", "Delivered to the client"), ("flow", "Path taken")):
            with self.subTest(view=view):
                painted = self.paint(data, then={**data, "sequence": data["sequence"] + 1}, tasks=details, hash=f"#{view}")
                self.assertIn(shown, text(painted["at_once"]))
                self.assertIn(shown, text(painted["#content"]))

    def test_an_index_that_is_damaged_while_the_page_is_open_says_how_to_repair_it(self):
        self.stages()
        good = self.served()
        for file in (".atipspec/index.db-wal", ".atipspec/index.db-shm"):
            (self.root / file).unlink(missing_ok=True)
        kept = (self.root / ".atipspec/index.db").read_bytes()
        (self.root / ".atipspec/index.db").write_bytes(b"not a database" * 100)
        self.assertIn("\nid: \ndata: ", self.http(f"/events?after={good['sequence']}"))  # the page asks for all of it later
        said = self.served(f"/events?after={good['sequence']}")
        self.assertIn("atipspec index --rebuild", said["stopped"])
        self.assertNotIn(str(self.root), said["stopped"])
        painted = self.paint(good, then=said)
        self.assertIn("atipspec index --rebuild", painted["#warning"]["own"])
        self.assertIn("Specification", text(painted["#content"]))  # what it showed stays
        (self.root / ".atipspec/index.db").write_bytes(kept)
        self.assertTrue(self.paint(said, then=self.served())["#warning"]["hidden"])

    def test_technical_views_are_under_advanced(self):
        self.stages()
        data = self.served()
        self.assertTrue({"board", "tasks", "agents", "usage", "history", "approvals"} <= data.keys())
        self.assertIn("claude", {a["provider"] for a in data["agents"]})
        painted = self.paint(self.served(), every=True)
        self.assertEqual(painted["#title"]["own"], "Board")
        first, advanced = painted["#nav"]["children"]
        self.assertEqual((first["tag"], first["attrs"]["href"], first["attrs"]["aria-current"]), ("a", "#board", "page"))
        self.assertEqual(advanced["tag"], "details")
        self.assertNotIn("open", advanced["attrs"])
        self.assertEqual(advanced["children"][0]["tag"], "summary")
        self.assertIn("Advanced", text(advanced["children"][0]))
        views = ["overview", "activity", "flow", "workspace", "explorer", "context", "reviews", "quality", "usage", "settings"]
        self.assertEqual([n["attrs"]["href"] for n in walk(advanced) if n["tag"] == "a"], ["#" + v for v in views])
        self.assertEqual(sorted(painted["views"]), sorted(["board", *views]))  # nothing was lost: each still paints
        usage = " ".join(text(n) for n in painted["views"]["usage"])
        for column in ("Client", "Phase", "Last signal", "Duration", "claude"):
            self.assertIn(column, usage)
        inside = self.paint(self.served(), hash="#workspace")["#nav"]["children"][1]
        self.assertIn("open", inside["attrs"])


if __name__ == "__main__":
    unittest.main()
