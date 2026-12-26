"""Human decisions on sensitive work: approve, ask for changes, redirect, change scope, reject, cancel.

Risk decides when a person is needed: LOW work continues, MODERATE work continues with extra
checks, HIGH work is prepared and waits for a person before it is integrated, CRITICAL waits
before the sensitive action, and FORBIDDEN stays blocked. A decision is a simple record
(who, which task, which action, which files, an optional note, when). It is not a signature
and it is not presented as a cryptographic guarantee: it unblocks or redirects the work.

* approve: the task continues; the approval covers that action on those files, up to that risk
  level, for the session that asked. New files, a higher risk, another action or another session
  need a new decision; minor technical changes within the decision do not. A command whose files
  are not known in advance is approved as that exact command, and as nothing else.
* any other answer sends it back, redirects it, changes its files, stops it or closes it: see each function.

A decision happens in the permission prompt of the client (see resolved_in_client and answered_in_chat),
which only a person can let run, or in the local CLI, typed by a person at an interactive terminal.
AtipSpec never reads a prompt or an agent message as the person's decision, and the CLI records nothing
for an agent's shell, whatever the command.

With `approvals: all` in workspace.json every task needs one decision before its first change. It
covers the task (`whole`), and what the risk rules ask about keeps its own.
"""

from __future__ import annotations

import getpass
import json
import os
import posixpath
import re
import subprocess
from contextlib import suppress
from uuid import uuid4

from ..errors import AtipSpecError
from ..legacy import refuse_required_in
from ..trust import canonical, digest, timestamp
from .workspace import RANKS
from . import naming, records, tracking
from .effects import _names_secret, _words
from .policy import DECLARED, OF_ACTION, assessment
from .store import RUNNING, bounded, clean_command, clean_text, emit, printable
from .workspace import require

PROVIDERS = ("claude", "codex", "cli", "mcp", "hook", "agent")
# Actions an approval also covers. Approving an integration covers the edits it integrates; approving an
# edit never covers integrating it: HIGH and CRITICAL work needs its own decision before integration.
COVERS = {"integrate": {"integrate", "edit"}}


def refuse_legacy_trust(ws):
    """Legacy compatibility (atipspec/legacy.py): a `trust: required` left by an earlier version in
    the root or any registered checkout stops operations that accept or integrate work."""
    roots = [(ws.root, ".atipspec/config.yaml")]
    roots += [(ws.root / spec["path"], f"{spec['path']}/.atipspec/config.yaml")
              for spec in ws.repos.values() if spec["path"] != "."]
    refuse_required_in(roots)


def pending(task):
    approval = task.get("approval")
    return approval if isinstance(approval, dict) and approval.get("status") == "pending" else None


# The longest command a brief shows whole.
WHOLE = 1200


def fitted(text, limit, key):
    """Clean text for a person who decides: whole, or saying that it is cut and where the rest is. It is one
    line without runs of spaces, so that no part of it passes for another line of the question."""
    text = re.sub(r"\s{2,}", " ", printable(text))
    if len(text) <= limit:
        return text
    return (f"{text[:limit]} [CUT: the first {limit} of {len(text)} characters. Read it whole before deciding: "
            f"atipspec task show {key[:12]} --json]")


# What an action or a factor means for who decides, the worst first.
SAYS = {"deploy": "deploys or publishes", "delete": "deletes files or unsaved work", "migrate": "changes a database",
        "export": "sends data out", "integrate": "publishes or merges work", "sensitive": "may read secrets",
        "remote-code": "runs code that nobody has read", "privileged": "runs with administrator rights",
        "governance": "changes the rules of this project or of your assistant",
        "destructive": "may delete or overwrite work", "irreversible": "may be impossible to undo"}


def _title(risk, reason):
    """What is decided, in one sentence for somebody who does not know AtipSpec."""
    if risk.get("beside"):
        return f"Before going on: {reason}"
    if risk.get("seen"):
        return "Did you check this yourself, and is it as it says?"
    if risk.get("spec") or risk.get("no_tdd"):
        said = reason.removeprefix("agree ").replace("before the code", "before the code is written", 1)
        return f"Do you agree {said.replace('go on in', 'to go on in', 1)}?"
    ends = "accepts" in risk
    if risk.get("untested"):
        return ((f"This change has {risk['level']} risk and no test was run" if risk["level"] in RANKS[2:] else "No test was run for this change")
                + ". Do you accept that it ends as it is, without tests?")
    signs = {risk["action"], *risk.get("factors", ())} - {OF_ACTION.get(risk["action"])}  # which would say it twice
    said = "" if ends else ", and ".join(means for sign, means in SAYS.items() if sign in signs)
    why = ("This project asks before every change" if risk.get("whole") else f"This {said}" if said else
           f"This change has {risk['level']} risk" if risk["level"] in RANKS[2:] else "This needs your decision")
    return f"{why}. " + ("Do you accept it as it is now?" if ends else "Do you allow it?")


def _proposed(action, files, command, key):
    named = ", ".join(files[:6]) + (f" and {len(files) - 6} more" if len(files) > 6 else "")
    if not command:
        return f"{action} on {named or 'the whole workspace: no file is known yet'}"
    return f"{action}{RUNNING}{fitted(command, WHOLE, key)}\nCovers: this exact command only; it does not declare the files it writes" + (
        f" (files already in the task: {named})" if named else "")


OPTIONS = "Options: approve; ask for changes; propose an alternative or redirect; change the scope; reject; cancel."


def brief(task, risk, files, reason, command=None):
    """What a person needs to decide, in the order the agent and every view present it: the action and its risk go
    before any text that can be long, so that nothing hides them. Whole, for the record, and as it is asked: what is
    decided goes first, and what says nothing is left out."""
    files = tracking.delicate(files, risk)
    current = [r["id"] for r in task.get("references") or [] if r.get("kind") in ("decision", "contract", "policy",
                                                                                  "constraint")]
    current += [c for c in task.get("contracts") or [] if c not in current]
    key, level = task["id"], risk["level"]
    why = [*(risk.get("because") or []), *(risk.get("review") or [])]
    beside = risk.get("beside")
    # One line, of the least that it covers: two would contradict each other.
    covers = ("ending this task as it is now. A push, a merge or any other action is asked on its own" if "accepts" in risk else
              "what the specification asks for. An action of HIGH or CRITICAL risk is asked on its own" if risk.get("spec") and not beside else
              "this whole task, except what needs its own decision" if risk.get("whole") else "")
    proposed = f"Proposed: {_proposed(risk['action'], files, command, key)}"
    repos, contracts, uses = (risk.get(k) or [] for k in ("repositories", "contracts", "affected"))
    whole = [
        f"AtipSpec needs a person's decision on task {key}: {fitted(clean_text(reason or 'authorization-required', 10**6), 600, key)}",
        *([f"Tests: {risk['tests']}"] if risk.get("tests") else []),
        *([f"Why without tests: {fitted(clean_text(risk['untested']['reason'], 10**6), 400, key)}"] if risk.get("untested") else []),
        *(["Why: names a file with credentials"] if command and "sensitive" in (risk.get("factors") or []) and _names_secret(_words(command)) else []),
        proposed,
        *([f"Covers: {covers}" + " (this workspace asks on every task)" * bool(risk.get("whole"))] if covers else []),
        f"Risk: {level} ({', '.join(risk.get('factors') or []) or 'no extra factors'})",
        *([f"Why: {fitted(clean_text('; '.join(why), 10**6), 600, key)}"] if why else []),
    ]
    # A client shows about ten lines. Of a page to agree, they are its risk and what it asks for: the action is only to begin.
    first = [] if beside or command else risk.get("specification") or []
    if first:
        at = whole.index(proposed)
        whole = [*whole[:at], *(line for line in whole[at:] if line.startswith(("Risk: ", "Why: "))), *first,
                 *(line for line in whole[at:] if not line.startswith(("Risk: ", "Why: ")))]
    whole += beside or [
        f"Impact: repositories {', '.join(repos) or '-'}; contracts {', '.join(contracts) or '-'}; "
        f"{len(uses)} dependents",
        f"Situation: {fitted(clean_text(naming.objective(task), 10**6), 300, key)}",
        f"Current decisions and contracts: {', '.join(current[:6]) or 'none recorded for these files'}",
        *(risk.get("consumers") or []),
        OPTIONS,
    ]
    # The checks that wait for the answer, but the one that only says that a person has to give it.
    alone = ("before integration", "review and approve it")
    open_ = [c for c in risk.get("open") or [] if not c["detail"].endswith(alone)]
    said = f"{', '.join(c['name'] for c in open_)}: " * (len(open_) > 1) + "; ".join(c["detail"] for c in open_)
    calm = risk.get("spec") or risk.get("no_tdd") or risk.get("seen")
    if not (calm or beside or "open" in risk or reason == "authorization-required"):
        said = reason or ""  # what else stops it
    empty = ("Options: ",) + ("Covers: what",) * (not risk.get("whole")) if calm else ()
    empty += ("Proposed: ",) * bool(risk.get("seen"))
    if risk["action"] != "deploy":  # it leaves the project: what is not known of it is said as well
        empty += ("Impact: ",) * (not contracts and not uses and len(repos) < 2)
        empty += ("Current decisions",) * (not current)
    action, mark, scope = proposed.rpartition("\nCovers: ")  # the command stays as it is
    plain = {f"Risk: {level} (no extra factors)": f"Risk: {level}",
             **({} if calm else {f"Covers: {covers} (this workspace asks on every task)": f"Covers: {covers}"}),
             OPTIONS: "Options: approve; ask for changes; propose an alternative; reject; cancel.",
             proposed: action + mark + scope.replace("file:root:", "")}
    return "\n".join(whole), "\n".join([
        fitted(clean_text(_title(risk, reason), 10**6), 600, key),
        *(proof := [line for line in whole[1:3] if line.startswith(("Tests: ", "Why without tests: "))]),
        *([f"Open: {fitted(clean_text(said, 10**6), 600, key)}"] if said else []),
        *(plain.get(line, line) for line in whole[1:] if line not in proof and not line.startswith(empty)),
        f"AtipSpec task {key[:12]}",
    ])


def question(approval):
    """What a person reads of a decision that waits. An earlier version recorded only the whole text."""
    return approval.get("question") or approval.get("brief") or ""


# What a decision remembers of the risk it was taken on: that it covers the whole task, the content of the
# files that control access, that of every file of a verified change, the criteria of the specifications it changes,
# that the task does without tests that fail first, and what a person says they checked themselves. ``unrun``: it was asked before the action, that waits for it.
# ``snapshot``: what there was then in the workspace, which is what a command acts on.
# ``untested``: why it ends without tests, which holds while the content that it accepts is the same.
KEPT = ("whole", "content", "accepts", "spec", "no_tdd", "seen", "unreviewed", "unrun", "snapshot", "revisions", "untested")


def request(task, *, action, level, files, reason, via="cli", call=None, review=(), risk=None, command=None):
    """Ask a person. The task waits until the decision. `review` lists what they are shown
    (removed test expectations): the decision covers those and nothing else. `command` is a call
    whose files are unknown: the decision covers that call (`only`), not whatever else could run."""
    files = sorted(set(files))
    if not pending(task):  # if nobody answers, the pause goes on
        task["_on_pause"] = task["reason"] if tracking.paused(task) else None
    whole, asked = brief(task, {**(risk or {}), "action": action, "level": level}, files, reason, command)
    task["approval"] = {
        "status": "pending",
        "action": action,
        "level": level,
        "files": files,
        "reason": reason,
        "review": sorted({*review, *((risk or {}).get("review") or [])}),
        "brief": whole,
        "question": asked,
        **({"command": command, "only": call} if command else {}),
        **{k: v for k in KEPT if (v := (risk or {}).get(k)) or v == {}},
        "via": via,
        "call": call,
        "requested": timestamp(),
    }
    return task["approval"]


def granted(db, task_id, requester=None):
    """What a person approved in a task and still holds, the latest first; only what this ``requester`` asked, if it is given."""
    return db.execute("SELECT id,approver,action,files,body FROM approvals WHERE task_id=? AND requester=coalesce(?,requester) "
                      "AND decision='approved' AND status='granted' ORDER BY created DESC", (task_id, requester))


def deleting(db, task, files, after):
    """The yes of a person to delete, if that is all this work did: every file of it is gone, and they let each one go."""
    if not files or not set(files) <= set(task.get("authorized_deletions") or []) or not after.keys().isdisjoint(files):
        return None
    return next((row for row in granted(db, task["id"], f"{task['provider']}:{task['session']}") if row["action"] == "delete"), None)


def valid(db, task, action, files, *, call=None, unknown=False, wrote=(), content=None, acting=False, now=None,
          snapshot=None):
    """An approval of this task, by its current session, covering the action and every file.

    ``unknown`` marks a sensitive call that does not declare its files: approved files say nothing about it, only the
    approval of that same call does, with the same ``snapshot`` before it runs. ``wrote``: what it turned out to write.
    ``content`` says what the files that control access hold now: to integrate them, a person saw that.
    ``acting``: something is about to run, and what a person accepted of the work when it was verified lets nothing run.
    ``now``: what there is, to end the work. What a person accepted of exactly that goes before a later yes to an action."""
    requester = f"{task['provider']}:{task['session']}"
    current = task.get("risk") if task.get("risk") in RANKS else "LOW"

    def later(row):
        held = json.loads(row["body"] or "{}").get("accepts")
        return not (now and held and all(now.get(path) == sha for path, sha in held.items()))

    for row in sorted(granted(db, task["id"], requester), key=later):
        allowed = COVERS.get(row["action"], {row["action"]})
        body = json.loads(row["body"] or "{}") or {}
        if any(map(body.get, ("no_tdd", "spec", "seen"))) or acting and "accepts" in body:
            continue  # it says how to work, or what is wanted, and lets nothing sensitive through
        approved_level = body.get("level") or "CRITICAL"
        approved = set(json.loads(row["files"] or "[]"))
        if body.get("only"):
            covered = body["only"] == call and set(files) - set(wrote) <= approved
            covered = covered and snapshot in (None, body.get("snapshot"))
        else:
            covered = set(files) <= approved and not unknown
        if action == "integrate" and content:
            covered = covered and content.items() <= (body.get("content") or {}).items()
        # A higher risk than the one the person saw is a substantial change: ask again.
        if (
            action in allowed
            and covered
            and RANKS.index(current) <= RANKS.index(approved_level if approved_level in RANKS else "CRITICAL")
        ):
            return dict(row)
    return None


def accepted(db, task_id, current):
    """The files a person approved when the work was verified, while they hold what they held then."""
    return {path for row in granted(db, task_id) for path, sha in (json.loads(row["body"] or "{}").get("accepts") or {}).items()
            if current.get(path) == sha}


def agreed(db, task):
    """Whether the person already took the one decision `approvals: all` asks for on each task."""
    return any(json.loads(row["body"] or "{}").get("whole") for row in granted(db, task["id"], f"{task['provider']}:{task['session']}"))


CLIENT_PROMPT = "client permission prompt"


def resolved_in_client(db, task, call, *, prompted=True):
    """Record what happened to a call we asked about in the client's own permission prompt.

    The client reports that the call ran, not who allowed it. It counts as the decision only when
    the client was still in a mode that shows the prompt to a person; it is recorded as answered in
    the client's prompt, never as a confirmed identity. A call that ran while the client showed no
    prompt is recorded as unconfirmed and the task keeps waiting for a person."""
    # Several calls can wait for their own prompt at once: any of them may be the one that ran.
    asked = [r for r in (pending(task), *reversed(task.get("_asked") or [])) if r]
    request_ = next((r for r in asked if r.get("via") == "client-prompt" and r.get("call") == call), None)
    if not request_:
        return None
    task["_asked"] = [r for r in task.get("_asked") or [] if r.get("call") != call]
    requester = f"{task['provider']}:{task['session']}"
    decision_id = _record(db, task, request_, "approved" if prompted else "unconfirmed", CLIENT_PROMPT, requester,
                          None if prompted else "the call ran while the client showed no permission prompt",
                          method="client-prompt", result="executed")
    if not prompted:
        task["approval"] = {**request_, "via": "cli", "call": None, "unrun": False}
        task["status"] = "waiting_approval"
        task["reason"] = "ran without a person's confirmation; a person must decide"
        return decision_id
    task["approval"] = {**request_, "status": "approved", "id": decision_id, "by": CLIENT_PROMPT}
    task["status"] = "in_progress"
    task["reason"] = None
    return decision_id


# The commands the client itself asks the person about, exactly as written: anything else in the line
# could run together with the approval.
# A reason is a quoted text in which a shell finds nothing to do.
REASON = r"""(?:"(?P<why>[^"$`\\\n]{1,400})"|'(?P<said>[^'\\\n]{1,400})')"""
EXACT = re.compile(rf"atipspec +(?:approve(?: +--(?P<option>no-tdd|seen)| +--no-tests[ =]+{REASON})?(?: +(?P<id>[0-9a-f]{{6,64}}))?|"
                   r"task +approve +(?P<task>[0-9a-f]{6,64})) *")
ENOUGH = 10  # characters of a reason: fewer say nothing to who reads it later


def approving(command):
    """What a plain approval command asks for: {"key": the ID of a task or "", "option", "reason"}, or None for any other command."""
    match = EXACT.fullmatch(command) if isinstance(command, str) else None
    if not match:
        return None
    reason = match["why"] or match["said"]
    return {"key": match["id"] or match["task"] or "", "option": "--no-tests" if reason else f"--{match['option']}" if match["option"] else "",
            "reason": reason}


def undecided(db, *, provider=None, session=None, key=None):
    """The tasks that wait for a decision, newest first."""
    return [t for t in tracking.open_tasks(db, limit=500)
            if pending(t) and (key or "") == t["id"][:len(key or "")]
            and (provider is None or (t["provider"], t["session"]) == (provider, session))]


def _seen(db, task):
    """What a person decides on: the question and the content of the files it is about."""
    question = {k: v for k, v in task["approval"].items() if k != "chat"}
    current = tracking.footprint(db)
    files = {p: current.get(p) for p in {*question["files"], *task["files"]}}
    return digest(canonical({"question": question, "files": files, "execution": task["execution"]}))


def show_in_chat(db, task, call):
    """The client is about to show this question: remember which one, and in which call."""
    task["approval"]["chat"] = {"call": call, "seen": _seen(db, task)}


def answered_in_chat(db, task, call, *, ran=True):
    """The approval command ended. Record the person's decision if it answers what they were shown.
    Returns the reason when nothing is approved."""
    chat = task["approval"].pop("chat", {})
    if not ran:
        return "nothing shows that a person let the command run"
    if chat.get("call") != call or chat.get("seen") != _seen(db, task):
        return "the work or the question changed after it was shown. Verify the task again and ask again"
    request_ = task["approval"]
    decision_id = _record(db, task, request_, "approved", CLIENT_PROMPT, f"{task['provider']}:{task['session']}",
                          None, method="client-prompt")
    task["approval"] = {**request_, "status": "approved", "id": decision_id, "by": CLIENT_PROMPT}
    return None


OUTDATED = "What was asked is not what there is now. Go on: what a person has to agree is asked again."
IN_CHAT = "AtipSpec records the person's answer when this command ends"


def resume_first(task):
    return f"This work is paused. First: atipspec resume {task['id'][:12]}"


def _asks(task, kind):
    """A person can be asked this ``kind`` of thing now."""
    question = pending(task)
    require(not question or question.get(kind), "Another decision of this task waits for a person: that one goes first")
    require(task["status"] not in tracking.TERMINAL and not task.get("rejected"), f"Task already {task['status']}")
    require(not tracking.paused(task), resume_first(task))


def ask_seen(task, seen, lines, via="client-prompt"):
    """Ask a person whether they checked what only a person can see. It says something of the work and allows nothing."""
    _asks(task, "seen")
    request(task, action="edit", level=task["risk"], files=task["files"], via=via, reason="what only a person can check",
            risk={"seen": seen, "specification": lines})
    task.update(status="waiting_approval", reason=task["approval"]["reason"])


def ask_no_tdd(task, via="client-prompt", spec=None):
    """Ask whether this task does without tests that fail first and, if it is given, to agree its ``spec``."""
    _asks(task, "no_tdd")
    said = "go on in this task without tests that fail first (each criterion still needs one that passes)"
    request(task, action="edit", level=task["risk"], files=task["files"], via=via,
            risk={**(spec or {}), "no_tdd": True}, reason=f"{spec['reason']}, and {said}" if spec else said)
    task.update(status="waiting_approval", reason=task["approval"]["reason"])


def ask_untested(db, ws, task, reason):
    """Ask whether this work ends without tests, as it is now, together with what else a person decides at its end. It is
    verified first: with a test that fails, one that is there to run or something else to correct, nobody is asked."""
    from .coordinator import finish

    require(len(clean_text(reason or "", 400).strip()) >= ENOUGH, "Say why it can end without tests, in their words: it is kept with the decision")
    require("[redacted]" not in clean_text(reason, 400), "The reason holds a password or a key. Say it without that: it is kept")
    require(not tracking.paused(task), resume_first(task))
    require(task.get("execution") and task["status"] not in tracking.TERMINAL and not task.get("rejected"), "There is no work to end")
    receipt = finish(db, ws, task["id"], untested=clean_text(reason, 400).strip())
    task.clear()
    task.update(tracking.load_task(db, receipt["execution"]["task_id"]))
    if (pending(task) or {}).get("untested"):
        return
    left = [c["detail"] for c in receipt["quality"] if c.get("required") and c["status"] not in tracking.SETTLED
            and not c.get("untested")]
    raise AtipSpecError("Nobody has to be asked: " + (f"this comes first: {clean_text('; '.join(left), 600)}" if left else
                                                      "this work does not need more tests to end. Run: atipspec finish"))


def changing(task, files, line):
    """Whether this action writes again what a person was asked to accept as it was, once they have said something: a change
    that they want. It is no answer: what is there at the end is asked again."""
    request_ = pending(task) or {}
    if not request_.get("heard"):
        return False
    names = [path.split(":", 2)[2] for path in request_["files"]]
    return not files.isdisjoint(request_["files"]) if files else any(
        re.search(rf"(?<![\w./-]){re.escape(name)}(?![\w/-])", line or "") for name in names)


def unanswered(task, *, revising=False, gone=False):
    """Withdraw a question asked in the client's prompt: the session went on, so that call did not run.
    Nothing is granted and no decision is recorded; the same call would be asked again. ``revising``: the
    specification it is about is being written again. ``passed``: a person answered with something else. ``gone``: what it
    is about is done without, or is being changed."""
    request_ = pending(task)
    if not request_ or not (gone or
            request_.get("via") == "client-prompt" or revising and request_.get("spec") or request_.get("passed")):
        return None
    task["_asked"] = [*(task.get("_asked") or [])[-7:], request_]
    task["approval"] = {**request_, "status": "unanswered"}
    return request_


def revoke(db, task_id):
    """Void a task's approvals, for example when another session resumes it."""
    return db.execute(
        "UPDATE approvals SET status='revoked' WHERE task_id=? AND status='granted'", (task_id,)
    ).rowcount


CLIENTS = ("claude", "codex")
RUNTIMES = ("node", "nodejs", "bun", "deno")


def _processes():
    """Every process as {pid: (parent, program, command line)}. Empty where ``ps`` cannot tell."""
    found = {}
    if os.name != "posix":
        return found
    for column in ("comm", "args"):
        try:
            ps = "/bin/ps" if os.path.exists("/bin/ps") else "/usr/bin/ps"  # not what PATH names
            listed = subprocess.run([ps, "-A", "-o", f"pid=,ppid=,{column}="], capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=5, check=True).stdout
        except (OSError, subprocess.SubprocessError):
            return {}
        for line in listed.splitlines():
            pid, parent, name = (line.split(None, 2) + ["", ""])[:3]
            if pid.isdigit() and parent.isdigit():
                found[int(pid)] = (int(parent), *found.get(int(pid), (0,))[1:], name.strip())
    return {pid: entry for pid, entry in found.items() if len(entry) == 3}


def _client_process(program, line):
    """The coding client this process is, by the exact name of its program or of the script it runs."""
    words = line.split()
    names = {posixpath.basename(program), posixpath.basename(words[0]) if words else ""}
    if names & set(RUNTIMES):
        program = next((w for w in words[1:] if not w.startswith("-")), "")
        names = {re.sub(r"\.[cm]?js$", "", posixpath.basename(program))}
    # How they are installed: a file named after the version, or `cli.js` in the folder of the package.
    names |= set(re.findall(r"/(\w+)(?:-code)?/(?:versions/[^/]+|(?:dist/|bin/)?cli\.[cm]?js)$", program))
    return next((name for name in CLIENTS if name in names), None)


def agent_marker():
    """What shows that an agent runs this: a variable its client sets, or the client among the processes that
    started this one. It is a barrier and not a guarantee: a process can cut itself loose from both."""
    from ..accept import AGENT_MARKERS

    marker = next((name for name, _ in AGENT_MARKERS if os.environ.get(name)), None)
    if marker:
        return f"{marker} is set"
    processes, pid = _processes(), os.getpid()
    for _ in range(64):
        pid, *_ = processes.get(pid, (0,))
        if pid not in processes:
            return None
        if client := _client_process(*processes[pid][1:]):
            return f"started by {client}"
    return None


def _person(task, approver, *, origin, interactive):
    require(origin == "cli", "Decisions are recorded only from the local CLI by a person")
    require(interactive, "Decide from an interactive terminal. Agents cannot decide on their own requests.")
    marker = agent_marker()
    require(not marker, f"Refused inside an agent session ({marker}). Decide from your own terminal.")
    try:
        identity = clean_text(approver or getpass.getuser(), 80).strip()
    except (OSError, ImportError, KeyError) as exc:
        raise AtipSpecError("This system does not say who you are. Say it: --as NAME") from exc
    requester = f"{task['provider']}:{task['session']}"
    require(
        identity
        and re.fullmatch(r"[\w.@+-]{1,80}", identity)
        and identity.lower() not in PROVIDERS
        and identity != task["session"]
        and identity != requester,
        "The person deciding must be distinct from the requesting client session",
    )
    return identity, requester


def _record(db, task, request_, decision, identity, requester, note, *, method="cli", result=None):
    decision_id = uuid4().hex
    if decision == "approved":
        note = note or (request_.get("untested") or {}).get("reason")
    if decision == "approved":
        task["_note"] = task.get("_note") if any(map(request_.get, ("command", "no_tdd", "seen"))) else None  # what they asked to change is there
        task["specified"] = {**(task.get("specified") or {}), **(request_.get("spec") or {})}
        task["tdd"] = task.get("tdd", True) and not request_.get("no_tdd")
        for ref, its in (request_.get("seen") or {}).items():
            task.setdefault("_seen", {}).setdefault(ref, {}).update({ac: {"mark": mark, "stale": False} for ac, mark in its.items()})
        if request_.get("seen"):
            from .specs import looked

            looked(task)  # every view says it from now on
    body = {
        "level": request_.get("level"),
        "reason": request_.get("reason"),
        "proposed": {"action": request_.get("action"), "files": request_.get("files")},
        "review": request_.get("review") or [],
        **({"command": request_["command"], "only": request_["only"]} if request_.get("command") else {}),
        **{k: request_[k] for k in KEPT if k in request_},
        "method": method,
        "result": result,
    }
    db.execute(
        """INSERT INTO approvals(id,task_id,action,approver,requester,created,status,body,files,decision,note)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (decision_id, task["id"], request_["action"], identity, requester, timestamp(),
         "granted" if decision == "approved" else "closed", json.dumps(body), json.dumps(request_["files"]),
         decision, bounded(note or "") or None),
    )
    with tracking.scope(task):
        emit(db, "approval.resolved", decision=decision, approval=decision_id, approver=identity,
             action=request_["action"], level=request_.get("level"), granted=decision == "approved",
             method=method, confidence="OBSERVED" if method == "client-prompt" else "CONFIRMED")
    return decision_id


def _decide(db, key, decision, *, origin, interactive, approver=None, note=None, unasked=False):
    """``unasked``: a person can decide it whether or not the work waits for them."""
    task = tracking.required_task(db, key)
    request_ = pending(task)
    if unasked and not request_ and task["status"] not in tracking.TERMINAL and not task.get("rejected"):
        request_ = {"action": "edit", "level": task["risk"], "files": task["files"], "reason": task.get("reason")}
    require(request_, "No decision is pending for this task")
    assert request_ is not None
    identity, requester = _person(task, approver, origin=origin, interactive=interactive)
    decision_id = _record(db, task, request_, decision, identity, requester, note)
    task["approval"] = {**request_, "status": decision, "id": decision_id, "by": identity,
                        "note": bounded(note or "") or None}
    return task, decision_id, identity, requester


def go_on(db, task, phase):
    """The work continues, unless it is paused: then it waits for its resume."""
    paused = tracking.paused(task)
    tracking.set_status(db, task, "interrupted" if paused else "ready", reason=task["reason"] if paused else None,
                        phase=phase)


def _only_one(db):
    found = undecided(db)
    if not found and (left := [t["id"][:12] for t in tracking.open_tasks(db, limit=500) if any(
            c["name"] == "criterion" and c["status"] == "UNKNOWN" and c.get("required") for c in t.get("checks") or [])]):
        raise AtipSpecError("No decision is pending. There is something that only you can check: " + "".join(
            f"\n  atipspec approve --seen {key}" for key in left[:8]))
    require(found, "No decision is pending. List the tasks with: atipspec tasks")
    listed = "".join(f"\n  atipspec approve {t['id'][:12]}   {_proposal(pending(t))}" for t in found[:8])
    more = f"\n  +{len(found) - 8} more: atipspec tasks --status waiting_approval" if len(found) > 8 else ""
    require(len(found) == 1, f"{len(found)} decisions are pending. Read one with atipspec task show ID, then run "
                             f"its command:{listed}{more}")
    return found[0]["id"]


def approve(db, ws, key=None, *, origin, interactive, approver=None, note=None, no_tdd=False, seen=False, no_tests=None):
    from .lifecycle import withdraw
    from .specs import manual, outdated

    if not interactive or agent_marker():
        # The client is asking the person right now: its hook records the answer, never this command.
        asking = [t for t in undecided(db, key=key) if t["approval"].get("chat")] if origin == "cli" else []
        if asking:
            return {"task": asking[0]["id"], "decision": None, "message": f"{IN_CHAT} (task {asking[0]['id'][:12]})."}
    if no_tdd or seen or no_tests is not None:
        option = "--seen" if seen else "--no-tdd" if no_tdd else '--no-tests "WHY"'
        require(key, f"Say which task: atipspec approve {option} ID")
        task = tracking.required_task(db, key)
        _person(task, approver, origin=origin, interactive=interactive)
        if no_tests is not None:
            from .index import refresh

            refresh(db, ws)
            ask_untested(db, ws, task, no_tests)
        elif seen:
            ask_seen(task, *manual(db, ws, task), "cli")
        else:
            ask_no_tdd(task, "cli")
        tracking.persist(db, task)
    key = key or _only_one(db)
    task = tracking.required_task(db, key)
    if outdated(db, ws, task):
        _person(task, approver, origin=origin, interactive=interactive)
        withdraw(db, ws, task, revising=True)
        return {"task": task["id"], "decision": None, "message": OUTDATED}
    if not pending(task):
        with suppress(AtipSpecError):
            _, lines = manual(db, ws, task)
            return {"task": task["id"], "decision": None, "message": "\n".join([
                "Nothing waits for your decision, and only you can check this:", *lines,
                f"If you have, say it with: atipspec approve --seen {task['id'][:12]}"])}
    task, decision_id, identity, requester = _decide(
        db, key, "approved", origin=origin, interactive=interactive, approver=approver, note=note
    )
    go_on(db, task, "approved")
    if seen := task["approval"].get("seen"):
        said = [f"  {ac}: {clean_text((task.get('_agreed') or {}).get(ref, {}).get('criteria', {}).get(ac, {}).get('text', ''), 300)}"
                for ref, its in seen.items() for ac in its]
        return {"approval": decision_id, "task": task["id"], "decision": "approved", "message": "\n".join(
            [f"Checked by a person  task {task['id'][:12]}", *said, f"By          {identity}"])}
    return {"approval": decision_id, "task": task["id"], "goal": task["goal"], "title": naming.of(task), "command": task["approval"].get("command"), "decision": "approved", "action": task["approval"]["action"],
            "files": task["approval"]["files"], "approver": identity, "requester": requester}


def reject(db, _ws, key, *, origin, interactive, approver=None, note=None):
    task, *_ = _decide(db, key, "rejected", origin=origin, interactive=interactive, approver=approver, note=note)
    task["rejected"] = "rejected: " + (bounded(note or "") or "by a person")
    tracking.set_status(db, task, "blocked", reason=task["rejected"])
    return tracking.show(db, task["id"])


def changes(db, ws, key, *, note=None, **who):
    """Redirect the work: the client receives the person's note on its next turn or action."""
    return _send_back(db, key, "changes_requested", note, "Say which changes you want with --note", **who)


def redirect(db, ws, key, *, note=None, **who):
    """The person proposes an alternative or a new direction; the pending action is dropped."""
    return _send_back(db, key, "redirected", note, "Describe the alternative or new direction with --note", "new direction: ", **who)


def _send_back(db, key, decision, note, needed, before="", **who):
    require(isinstance(note, str) and note.strip(), needed)
    task, *_ = _decide(db, key, decision, note=note, **who)
    task["feedback"] = task["_note"] = before + bounded(note)
    go_on(db, task, decision.replace("_", "-"))
    return tracking.show(db, task["id"])


def scope(db, ws, key, *, origin, interactive, files, approver=None, note=None):
    """The person changes which files the task may touch; the work is evaluated again."""
    require(isinstance(files, list) and files, "Give the new scope with --file (repeatable)")
    require(len(files) <= DECLARED, f"Use at most {DECLARED} scoped paths")
    task = tracking.required_task(db, key)
    assessment(db, ws, {"goal": task["goal"], "action": "edit", "files": files, "factors": []})  # validates refs
    task, *_ = _decide(db, key, "scope_changed", origin=origin, interactive=interactive, approver=approver,
                       note=note or "scope: " + ", ".join(files), unasked=True)
    current = tracking.footprint(db)
    reservations = tracking.LocalReservations(db)
    reservations.release(task["id"])
    conflicts = reservations.claim(task["id"], {p: current.get(p) for p in files})
    require(not conflicts, tracking.reserved(db, conflicts))
    task.update(files=sorted(set(files)), **tracking.metadata(db, sorted(set(files))))
    task["feedback"] = task["_note"] = "scope changed by a person to: " + ", ".join(sorted(set(files))) + (
        f" ({bounded(note)})" if note else "")
    task["_observed"] = {**{p: current.get(p) for p in files}, **task.get("_observed", {})}
    go_on(db, task, "rescoped")
    return tracking.show(db, task["id"])


def cancel_pending(db, task, note, *, origin="cli", interactive=False):
    """Cancelling while a decision is pending is itself the person's decision, recorded as theirs."""
    request_ = pending(task)
    if task.get("rejected"):
        _person(task, None, origin=origin, interactive=interactive)  # only a person lifts a rejection
    if request_:
        identity, requester = _person(task, None, origin=origin, interactive=interactive)
        _record(db, task, request_, "cancelled", identity, requester, note)


def reopen(db, ws, key, *, origin, interactive, note=None):
    """A person returns a blocked, rejected or waiting task to work (the client cannot), from what there is now:
    ``accepted`` says what had changed."""
    from .render import _join

    task = tracking.required_task(db, key)
    _person(task, None, origin=origin, interactive=interactive)
    require(task["status"] in ("blocked", "waiting_approval", "failed", "interrupted"), "Nothing to reopen")
    task["approval"] = None
    task.pop("rejected", None)
    task.pop("exceeded", None)
    accepted = []
    if task.get("execution"):
        current, before, now = tracking.footprint(db), records.started(ws, task, db)["before"], tracking.revisions(db)
        depends = [p for p in tracking.difference(before, current) if p.split(":")[1] in task["dependencies"]]
        moved = [p for p in task["files"] if (task.get("_observed") or {}).get(p, before.get(p)) != current.get(p)]
        accepted = [p + " (deleted)" * (p not in current) for p in moved + depends] + [
            f"{repo} at {there.get('branch') or 'no branch,'} {there.get('revision')}"
            for repo in tracking.drifted(task, now) for there in [now.get(repo) or {}]]
        task["revisions"] = now
        task["_observed"] = {**task.get("_observed", {}), **{p: current.get(p) for p in task["files"]}}
        task["_before"] = {**task.get("_before", {}), **{p: {"sha": current.get(p), "revision": None} for p in depends}}
    with tracking.scope(task):
        emit(db, "task.reopened", note=clean_text(note or "", 120) or None)
        tracking.set_status(db, task, "ready", phase="reopened")
    return {"accepted": accepted, "message": f"Reopened    task {task['id'][:12]}: {naming.of(task)}\n"
            + _join("Accepted    ", accepted or ["nothing had changed"], 1500), **tracking.show(db, task["id"])}


def listing(db, task_id=None, limit=50):
    rows = db.execute("SELECT id,task_id,action,files,decision,approver,requester,created,status,note,body FROM approvals "
                      "WHERE task_id=coalesce(?,task_id) ORDER BY created DESC LIMIT ?", (tracking.resolve(db, task_id) or None, limit))
    return [{**{k: row[k] for k in row.keys() if k != "body"}, "files": json.loads(row["files"] or "[]"),  # noqa: SIM118 - a sqlite3.Row
             "about": _about(json.loads(row["body"] or "{}") or {})} for row in rows]


def _proposal(request_):
    """What is decided, in one line. Never the name of the task: whoever works on it can choose it."""
    if request_.get("command"):
        line = clean_command(request_["command"])  # its end can be the dangerous part
        return "run: " + (line if len(line) <= 180 else f"{line[:90]} [CUT: {len(line) - 170} characters. Read it whole] {line[-80:]}")
    if request_.get("spec") or request_.get("seen"):
        return clean_text(_about(request_), 160)
    return clean_text(_proposed(request_["action"], request_["files"], None, ""), 200)


def _about(body):
    """What a decision was about, in a few words."""
    if body.get("command"):
        return "run: " + clean_command(body["command"])
    for kind in ("spec", "seen"):
        if body.get(kind):
            return {"spec": "agree ", "seen": "checked "}[kind] + ", ".join(
                ref.split(":", 2)[2] + (f" ({', '.join(its)})" if kind == "seen" else "") for ref, its in body[kind].items())
    without = (body.get("untested") or {}).get("reason")
    return clean_text(f"to end without tests: {without}" if without else body.get("reason") or "", 200)
