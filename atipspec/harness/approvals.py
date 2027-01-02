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

A decision about the work (what a specification says, how it ends) happens in the chat, where the client says who wrote
each message: see chat.py and answered_by_word. One about an action, and every one where the client does not say it, in the
permission prompt of the client (see resolved_in_client and answered_in_chat), which only a person can let run. All of them,
in the local CLI too, typed by a person at an interactive terminal. The CLI records nothing for an agent's shell, whatever
the command, and what an agent says is never the person's decision.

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
from . import chat, drafts, naming, records, tracking, words as say
from .effects import _names_secret, _words
from .policy import DECLARED, OF_ACTION, assessment, told_apart
from .reach import named, told
from .store import RUNNING, bounded, clean_command, clean_text, emit, get, printable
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
        "unsaid": "may change files that you authorize before, without saying which",
        "governance": "changes the rules of this project or of your assistant",
        "typing": "writes in a terminal or a window as if it were you", "destructive": "may delete or overwrite work", "irreversible": "may be impossible to undo"}


def _title(risk, reason):
    """What is decided, in one sentence for somebody who does not know AtipSpec."""
    if risk.get("beside"):
        return f"Before going on: {reason}"
    if risk.get("own"):
        return "Did you check this yourself, and is it as it says?"
    if risk.get("spec") or risk.get("no_tdd"):
        said = reason.removeprefix("agree ").replace("before the code", "before the code is written", 1)
        return f"Do you agree {said.replace('go on in', 'to go on in', 1)}?"
    ends, risky = "accepts" in risk, risk["level"] in RANKS[2:] and not risk.get("authorized_before")  # that risk was theirs to take before
    if risk.get("untested"):
        return ((f"This change has {risk['level']} risk and no test was run" if risky else "No test was run for this change")
                + ". Do you accept that it ends as it is, without tests?")
    if risk.get("seen"):
        said = {how for its in (risk.get("how") or {}).values() for how in its.values()}
        by = ("the assistant says that it checked what no test can" if said and None not in said else
              "no test can check part of this" + ", and nobody says that they did" * (said <= {None}))
        high = f"This change has {risk['level']} risk, and " if risky else ""
        return f"{high}{by if high else by[:1].upper() + by[1:]}. Do you accept it as it is now?"
    signs = {risk["action"], *risk.get("factors", ())} - {OF_ACTION.get(risk["action"])}  # which would say it twice
    said = "" if ends else ", and ".join(means for sign, means in SAYS.items() if sign in signs)
    why = ("This project asks before every change" if risk.get("whole") else f"This {said}" if said else
           f"This change has {risk['level']} risk" if risky or not ends and risk["level"] in RANKS[2:] else "This needs your decision")
    return f"{why}. " + ("Do you accept it as it is now?" if ends else "Do you allow it?")


def _proposed(action, files, command, key):
    named = ", ".join(files[:6]) + (f" and {len(files) - 6} more" if len(files) > 6 else "")
    if not command:
        return f"{action} on {named or 'the whole workspace: no file is known yet'}"
    return f"{action}{RUNNING}{fitted(command, WHOLE, key)}\nCovers: this exact command only; it does not declare the files it writes" + (
        f" (files already in the task: {named})" if named else "")


# What a person decides when they accept, at its end, a work that has a risk: it is said to them, and not left to be guessed.
DECIDES = "What you decide: whether the result is good as it is now. With your yes it is closed; with anything else, it is changed."
# A client offers a yes and a no: this says what to do with anything else.
CORRECT = "To change it: answer no, and write in the chat what you want."
ALTERS, MAY_ALTER = ("Changes what others use: ", "May change what others use: ")  # the second, when nothing tells what changed
OPTIONS = "Options: approve; ask for changes; propose an alternative or redirect; change the scope; reject; cancel."


def brief(task, risk, files, reason, command=None):
    """What a person needs to decide, in the order the agent and every view present it: the action and its risk go
    before any text that can be long, so that nothing hides them. Whole, for the record, and as it is asked: what is
    decided goes first, and what says nothing is left out."""
    files = tracking.delicate(files, risk)
    current = [r["id"] for r in task.get("references") or [] if r.get("kind") in ("decision", "contract", "policy",
                                                                                  "constraint") and not r["id"].startswith("draft:")]
    current += [c for c in task.get("contracts") or [] if c not in current]
    key, level = task["id"], risk["level"]
    why = [*(risk.get("because") or []), *(risk.get("review") or [])]
    beside = risk.get("beside")
    # One line, of the least that it covers: two would contradict each other.
    decides = chat.kind(risk) == "decision"
    covers = ("ending this task as it is now. A push, a merge or any other action is asked on its own" if "accepts" in risk else
              "that it is decided. It lets nothing be done" if decides else
              "what the specification asks for. An action of HIGH or CRITICAL risk is asked on its own" if risk.get("spec") and not beside else
              "this whole task, except what needs its own decision" if risk.get("whole") else "")
    proposed = f"Proposed: {_proposed(risk['action'], files, command, key)}"
    repos, contracts, uses = (risk.get(k) or [] for k in ("repositories", "contracts", "affected"))
    reached = (risk.get("reached") or {}) if risk.get("untested") else {}  # with tests that pass, they are who answers for it
    alters = (MAY_ALTER if all(its.get("unknown") for its in reached.values()) else ALTERS) + told(reached) if reached else ""
    uses = [] if alters else uses  # that line says who uses what changed, and how many use the file is another number
    whole = [
        f"AtipSpec needs a person's decision on task {key}: {fitted(clean_text(reason or 'authorization-required', 10**6), 600, key)}",
        *([f"Tests: {risk['tests']}"] if risk.get("tests") else []),
        *([f"Why without tests: {fitted(clean_text(risk['untested']['reason'], 10**6), 400, key)}"] if risk.get("untested") else []),
        *([fitted(clean_text(alters, 10**6), 430, key)] if alters else []),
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
        f"Impact: repositories {', '.join(repos) or '-'}; contracts {', '.join(contracts) or '-'}" + f"; {len(uses)} dependents" * (not alters),
        f"Situation: {fitted(clean_text(naming.objective(task), 10**6), 300, key)}",
        f"Current decisions and contracts: {', '.join(current[:6]) or 'none recorded for these files'}",
        *(risk.get("consumers") or []),
        OPTIONS,
    ]
    # The checks that wait for the answer, but the one that only says that a person has to give it.
    alone = ("before integration", "review and approve it")
    open_ = [c for c in risk.get("open") or [] if not c["detail"].endswith(alone)]
    said = f"{', '.join(c['name'] for c in open_)}: " * (len(open_) > 1) + "; ".join(c["detail"] for c in open_)
    calm = risk.get("spec") or risk.get("no_tdd") or risk.get("own")
    if not (calm or beside or "open" in risk or reason == "authorization-required"):
        said = reason or ""  # what else stops it
    empty = ("Options: ",) + ("Covers: what",) * (not risk.get("whole")) if calm else ()
    empty += ("Proposed: ",) * bool(risk.get("own"))
    if risk["action"] != "deploy":  # it leaves the project: what is not known of it is said as well
        empty += ("Impact: ",) * (not contracts and not uses and len(repos) < 2)
        empty += ("Current decisions",) * (not current)
    action, mark, scope = proposed.rpartition("\nCovers: ")  # the command stays as it is
    # Risk is of an action, or of a change that a person has to look at for it. What a specification asks for has none, and what a
    # change reaches is said as what it is.
    its, risky = told_apart({*(risk.get("factors") or ())} - ({"dependencies"} - {*(risk.get("relations") or ())} if alters else set())), RANKS.index(level) >= RANKS.index("HIGH") and not ("accepts" in risk and risk.get("authorized_before"))
    about_work = calm or beside or "accepts" in risk
    if about_work:
        said_risk = [f"Risk: {level}" + (f" ({', '.join(its['danger'])})" if its["danger"] else "")] * risky
        said_risk += [f"It reaches: {'; '.join(its['reach'])}"] * bool(its["reach"] and not calm and not beside)
    else:
        said_risk = [f"Risk: {level}" + (f" ({', '.join(risk['factors'])})" if risk.get("factors") else "")]
    plain = {f"Risk: {level} ({', '.join(risk.get('factors') or []) or 'no extra factors'})": "\n".join(said_risk),
             **({} if calm else {f"Covers: {covers} (this workspace asks on every task)": f"Covers: {covers}"}),
             OPTIONS: "Options: approve; ask for changes; propose an alternative; reject; cancel.",
             proposed: action + mark + scope.replace("file:root:", "")}
    return "\n".join(whole), "\n".join([
        fitted(clean_text(_title(risk, reason), 10**6), 600, key) + f" {CORRECT}" * bool(risk.get("spec") and not beside),
        *(proof := [line for line in whole[1:4] if line.startswith(("Tests: ", "Why without tests: ", ALTERS, MAY_ALTER))]),
        *([f"Open: {fitted(clean_text(said.replace('file:root:', ''), 10**6), 600, key)}"] if said else []),
        *(said for line in whole[1:] if line not in proof and not line.startswith(empty) and (said := plain.get(line, line))),
        *([CORRECT] if "accepts" in risk and not risk.get("spec") else []),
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
# ``seen``: what no test proves, as it was. ``own``: the person says that they looked themselves; without it they only accept it.
# ``how``: how the assistant said that it checked each one. ``looks``: who looks at what no test proves, as they were told.
# ``also``: what is decided with it, when that was waiting too: the texts, and the lines that they read.
# ``words``: what they wrote. ``shown``: when they were shown it. ``removes``: the tests that go with what they no longer ask for.
KEPT = ("whole", "content", "accepts", "spec", "no_tdd", "seen", "own", "how", "unreviewed", "unrun", "snapshot", "revisions", "untested",
        "looks", "words", "shown", "authorizes", "verified", "factors", "held", "removes", "also")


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
        **{k: risk[k] for k in ("must", "outside", "decided") if (risk or {}).get(k)},
        **({"alters": [word for word in named(risk.get("reached") or {}) if word in asked]} if (risk or {}).get("untested") else {}),
        "via": via,
        "call": call,
        "requested": timestamp(),
    }
    if task.get("chat") and chat.kind(task["approval"]):
        task["approval"]["via"] = "chat"
    return task["approval"]


def must_tell(task):
    """The same as `must_show`, as the assistant is given it."""
    return chat.told(must_show(task), task["approval"].get("outside"), task.get("chat") or task.get("speaks"), task["approval"].get("decided"))


def must_show(task):
    """What a person has to have read to decide this: each thing that a specification asks for, or the files that make the end of a
    work theirs to accept and what no test proves of it."""
    asks = task["approval"]
    if asks.get("must"):
        return asks["must"]
    if asks.get("in_chat"):  # their yes is to that line as it is written, or to each of those files
        return [asks["command"]] if asks.get("command") else [path.split(":", 2)[2] for path in asks["files"]]
    # The same facts that the window of a client shows, in its words: what the tests say, what is open, why it has a risk and with
    # which reason it ends. In its own ones the assistant can explain them, and not leave them out.
    asked = question(asks).split("\n")
    facts = [said.partition(" [CUT: ")[0] for line, said in zip(asked, say.question("\n".join(asked), task.get("speaks")).split("\n"), strict=True)
             if line.startswith(("Tests: ", "Why without tests: ", ALTERS, MAY_ALTER, "Open: ", "Risk: ", "Why: ")) and not (line.startswith("Tests: ") and asks.get("own"))]
    files = [name for path in asks["files"] if not (name := path.split(":", 2)[2]).startswith(".atipspec/")]
    delicate = [name for name in files if f"file:root:{name}" in (asks.get("content") or {})]
    named = delicate or files[:3] * (not asks.get("seen") and "accepts" in asks)
    agreed = task.get("_agreed") or {}
    ends = [say.say(DECIDES, task.get("chat") or task.get("speaks"))] if "accepts" in asks and asks.get("level") in RANKS[2:] and not asks.get("untested") and not asks.get("own") else []
    return [*ends, *facts, *(name for name in named if not any(name in fact for fact in facts)),
            *(text for ref, its in (asks.get("seen") or {}).items() for ac in its
              if (text := agreed.get(ref, {}).get("criteria", {}).get(ac, {}).get("text"))), *(asks.get("also") or {}).get("must", ())]


def lacks(task, message):
    """What they had to read and is not in the message. What a change alters can be said in any words, with its names and its files."""
    lines = tuple(say.say(line, lang) for line in (ALTERS, MAY_ALTER) for lang in ("en", "es", "pt"))
    words = task["approval"].get("alters")
    return [text for text in message.lacks(must_show(task)) if not (words and text.startswith(lines)) or message.lacks(words)]


def says(asks, lang):
    """The line that says what is done with a yes to this action, whole: nobody writes it who is telling them about another thing."""
    if asks.get("command"):
        return say.say("Run: {0}", lang, asks["command"])
    return say.say("Delete: {0}", lang, ", ".join(path.split(":", 2)[2] for path in asks["files"]))


def granted(db, task_id, requester=None):
    """What a person approved in a task and still holds, the latest first; only what this ``requester`` asked, if it is given."""
    return db.execute("SELECT id,approver,action,files,body FROM approvals WHERE task_id=? AND requester=coalesce(?,requester) "
                      "AND decision='approved' AND status='granted' ORDER BY created DESC,rowid DESC", (task_id, requester))


def programs(db, ws, line):
    """One value for all that a command of the project may run, as it is now, with the files that the line names and Git ignores."""
    from .quality import PROGRAM
    from .writes import DEFINES, said

    known = tracking.footprint(db)
    found = {ref: sha for ref, sha in known.items() if PROGRAM.search(ref) or DEFINES.search(ref) or "." not in ref.rpartition("/")[2].rpartition(":")[2]}
    for name in {f"{folder}/{word}" for word in re.findall(r"[\w./@+-]*[\w@+-]", line) for folder in said(line).folders or ("",)}:
        with suppress(OSError, ValueError):
            if (place := ws.root / name.lstrip("/")).is_file() and f"file:root:{name.lstrip('/')}" not in known:
                found[name] = digest(place.read_bytes())
    return digest(canonical(found))


def let_run(db, ws, task, extra):
    """Whether a person already let this same thing run in this task, in a project that asks what a program writes: that command, with the
    files that it names as they were. Of a tool, that same call: its name says nothing of what it writes."""
    if not task or not extra.get("command"):
        return False
    if not extra.get("told") and (task.get("_ran") or {}).get(extra["command"]) != programs(db, ws, extra["command"]):
        return False  # something of what it may run changed since
    return any("unsaid" in (body.get("factors") or ()) and (body.get("command") == extra["command"] if not extra.get("told") else body.get("only") == extra.get("request")) for row in granted(db, task["id"]) for body in [json.loads(row["body"] or "{}")])


def program(db, task, call):
    """The permission by which this call, that did not say what it writes, just ran."""
    return next((dict(row) for row in granted(db, task["id"]) if (body := json.loads(row["body"] or "{}")).get("only") == call and "unsaid" in (body.get("factors") or ())), None)


def let(db, task, call):
    """Whether a person let this very line run, in the window of the client or from their terminal, having read which one it is."""
    return bool(task and call) and (any(asked and (asked.get("call"), asked.get("via")) == (call, "client-prompt") for asked in (task.get("approval"), *(task.get("_asked") or ())))
                                    or any(json.loads(row["body"] or "{}").get("only") == call for row in granted(db, task["id"])))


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
        if any(map(body.get, ("no_tdd", "spec"))) or body.get("seen") and "accepts" not in body or acting and "accepts" in body:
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


def resolved_in_client(db, task, call, *, prompted=True, use=None):
    """Record what happened to a call we asked about in the client's own permission prompt.

    The client reports that the call ran, not who allowed it. It counts as the decision only when
    the client was still in a mode that shows the prompt to a person; it is recorded as answered in
    the client's prompt, never as a confirmed identity. A call that ran while the client showed no
    prompt is recorded as unconfirmed and the task keeps waiting for a person."""
    # Several calls can wait for their own prompt at once: any of them may be the one that ran.
    asked = [r for r in (pending(task), *reversed(task.get("_asked") or [])) if r]
    # The same line may run again later, when nobody has to be asked: that answers no question that was taken back.
    request_ = next((r for r in asked if r.get("via") == "client-prompt" and r.get("call") == call and (
        r is pending(task) or not use or r.get("use") in (None, use))), None)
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


def about_work(question):
    """Whether it asks about the work as it is, or how to go on with it, and not about an action."""
    return "accepts" not in question and any(question.get(kind) for kind in ("seen", "spec", "no_tdd", "verified"))


def undecided(db, *, provider=None, session=None, key=None):
    """The tasks that wait for a decision, newest first."""
    return [t for t in tracking.open_tasks(db, limit=500)
            if pending(t) and (key or "") == t["id"][:len(key or "")]
            and (provider is None or (t["provider"], t["session"]) == (provider, session))]


def _seen(db, task):
    """What a person decides on: the question and the content of the files it is about."""
    question = {k: v for k, v in task["approval"].items() if k not in ("chat", "told", "said", "heard", "again", "read")}
    current = tracking.footprint(db)
    files = {p: current.get(p) for p in {*question["files"], *task["files"]}}
    return digest(canonical({"question": question, "files": files, "execution": task["execution"]}))


def show_in_chat(db, task, call):
    """The client is about to show this question: remember which one, and in which call."""
    task["approval"].pop("unread", None)
    task["approval"]["chat"] = {"call": call, "seen": _seen(db, task)}
    task["_shown"] = shows(task["approval"])


def shows(question):
    """What a question is about, to know whether they were already asked that: once they said no, nobody insists."""
    return digest(canonical({key: question.get(key) for key in ("spec", "accepts", "seen")}))


def proposal(task):
    """What a person was shown of a question: when it is the same, they do not have to read it whole again."""
    return digest(canonical([shows(task["approval"]), must_show(task)]))


BY_WORD = "a person, in the chat"
# Claude Code says who wrote each message. Codex says that the session is that of a person, and not who wrote in it: a yes there
# is kept as what it is, and never as one of somebody known.
UNSIGNED = "the chat of Codex, that does not say who writes"


def told_in_chat(db, ws, task):
    """The assistant just showed them this question and ended with it: a yes that comes next answers what there is now."""
    task["approval"]["told"] = {"seen": _seen(db, task), "under": drafts.under(ws, task["approval"].get("spec") or ()), "at": timestamp()}
    task["_proposed"], task["_shown"] = proposal(task), shows(task["approval"])


def answered_by_word(db, ws, task, words):
    """A person wrote ``words``, a yes, to what they had just been shown. Returns the reason when nothing is approved."""
    told = task["approval"].pop("told", {})
    task["approval"].pop("said", None)
    if not told or told["seen"] != _seen(db, task) or told["under"] != drafts.under(ws, task["approval"].get("spec") or ()):
        task.pop("_proposed", None)
        return "what they were shown is not what there is now"
    request_ = {**task["approval"], "words": clean_text(words, 120), "shown": told["at"]}
    by = BY_WORD if task["provider"] == "claude" else UNSIGNED
    decision_id = _record(db, task, request_, "approved", by, f"{task['provider']}:{task['session']}",
                          None if request_.get("untested") else f"«{request_['words']}»", method="chat")
    task["approval"] = {**request_, "status": "approved", "id": decision_id, "by": by}
    return None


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


def ask_spec(task, asked, via="client-prompt"):
    """Ask a person to agree a page as it is now. It says what is wanted, and lets nothing sensitive through."""
    _asks(task, "spec")
    request(task, action="edit", level=task["risk"], files=task["files"], via=via, reason=asked["reason"], risk=asked)
    task.update(status="waiting_approval", reason=asked["reason"])


def stale(db, ws, task):
    """Whether what a person was asked to accept at the end of the work is not what there is now, with the files that changed since."""
    from .coordinator import unrelated_changes
    from .deciding import apart

    wants = (pending(task) or {}).get("accepts")
    if wants is None:
        return False
    current = tracking.footprint(db)
    now = set(tracking.difference(records.started(ws, task, db)["before"], current))
    new = now - wants.keys() - set(unrelated_changes(db, task, current, ws)) - apart(task, now)
    for (other,) in db.execute("SELECT DISTINCT task_id FROM approvals WHERE task_id!=?", (task["id"],)):
        new -= accepted(db, other, current)
    return bool(new) or any(current.get(path) != sha for path, sha in wants.items())


def ask_seen(task, seen, lines, via="client-prompt"):
    """Ask a person whether they checked what only a person can see. It says something of the work and allows nothing."""
    _asks(task, "seen")
    request(task, action="edit", level=task["risk"], files=task["files"], via=via, reason="what only a person can check",
            risk={"seen": seen, "own": True, "specification": lines})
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


def taken_back(db, task, words):
    """They no longer want what they had just approved: its decisions stay in the record, with what they said after them."""
    given = (task.get("approval") or {}).get("id")
    db.execute("UPDATE approvals SET status='revoked', body=json_set(body,'$.given_up',json('true')), note=trim(coalesce(note,'') || ' ' || ?) WHERE task_id=? AND (id=? OR json_extract(body,'$.with')=?)",
               (f"→ «{clean_text(words, 80)}»", task["id"], given, given))


def no_longer(db, task, words):
    """They write something that may be a no after they let files go, and one is still there: to delete it is asked again."""
    for row in granted(db, task["id"]):
        held = json.loads(row["body"] or "{}").get("held") or {}
        if row["action"] == "delete" and set(held) - set(task.get("authorized_deletions") or ()):
            db.execute("UPDATE approvals SET status='revoked', note=trim(coalesce(note,'') || ' ' || ?) WHERE id=?", (f"→ «{clean_text(words, 80)}»", row["id"]))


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
    require(interactive, "Decide from an interactive terminal. Agents cannot decide on their own requests. "
            "A command typed inside the assistant is the assistant's: use a terminal window of your own.")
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
    task.pop("_sent_back", None)  # that question is answered: the next one is corrected from its first time
    if decision != "approved" and not request_.get("command"):
        task.pop("_authorized", None)  # they want it another way: what they had authorized was for the other
    if decision == "approved":
        note = note or (request_.get("untested") or {}).get("reason")
    if decision == "approved":
        task["_note"] = task.get("_note") if any(map(request_.get, ("command", "no_tdd", "seen"))) else None  # what they asked to change is there
        task["specified"] = {**(task.get("specified") or {}), **(request_.get("spec") or {}), **(request_.get("also") or {}).get("spec", {})}
        task.pop("_unwanted", None)  # what they want now is this
        for key in ("authorized_deletions", "_back"):  # one that came back, and goes again with this yes
            if request_.get("held") and task.get(key):
                task[key] = [ref for ref in task[key] if ref not in request_["held"]]
        task["tdd"] = task.get("tdd", True) and not request_.get("no_tdd")
        looks = request_.get("looks") or {}
        for ref in request_.get("spec") or {}:  # they were told so, and accepted it. What was left before and is not said now is theirs
            left = {**(task.pop("_delegated", None) or {}), ref: (looks.get("of") or {}).get(ref) if looks.get("by") == "assistant" else None}
            if left := {page: its for page, its in left.items() if its}:  # and nothing at all when they left it nothing
                task["_delegated"] = left
            task["_looks_with"] = looks.get("with")
        if looks and request_.get("spec"):
            from .specs import chose

            chose(db, looks)  # they read who looks in what they accept: it is their choice, and only they change it
        for ref, its in (request_.get("seen") or {}).items():
            task.setdefault("_seen", {}).setdefault(ref, {}).update({ac: {
                "mark": mark, "stale": False, "by": "person" if request_.get("own") or "accepts" not in request_ else "accepted",
                "how": ((request_.get("how") or {}).get(ref) or {}).get(ac)} for ac, mark in its.items()})
        if request_.get("authorizes"):
            pages = sorted(request_.get("spec") or {})
            # What the page that they accept now does not say any more is authorized no longer.
            held = {ref: its for ref, its in (task.get("_authorized") or {}).items() if not pages or its.get("spec") not in pages}
            # What was written already when they said yes was not authorized before: that yes takes it as it is, and its end is theirs.
            late = {ref for ref in set(request_["authorizes"]) & set(task.get("changed") or ()) if not (was := (task.get("_authorized") or {}).get(ref)) or was.get("after")}
            task["_authorized"] = {**held, **{ref: {
                "why": sorted({*(held.get(ref) or {}).get("why", ()), *why}), "at": timestamp(), "by": identity, "approval": decision_id,
                **({"spec": pages[0]} if pages else {}), **({"after": True} if ref in late else {})} for ref, why in request_["authorizes"].items()}}
        elif request_.get("spec"):
            task["_authorized"] = {ref: its for ref, its in (task.get("_authorized") or {}).items() if its.get("spec") not in request_["spec"]}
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
    if decision == "approved" and request_.get("spec") and request_.get("authorizes"):
        # They answered once, and they are two decisions: what is wanted, and that this sensitive code is changed for it.
        db.execute("INSERT INTO approvals(id,task_id,action,approver,requester,created,status,body,files,decision,note) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
            uuid4().hex, task["id"], "edit", identity, requester, timestamp(), "closed", json.dumps({
                "level": "CRITICAL", "authorizes": request_["authorizes"], "with": decision_id, "method": method,
                **{k: request_[k] for k in ("words", "shown") if k in request_}}), json.dumps(sorted(request_["authorizes"])), decision, bounded(note or "") or None))
    with tracking.scope(task):
        emit(db, "approval.resolved", decision=decision, approval=decision_id, approver=identity,
             action=request_["action"], level=request_.get("level"), granted=decision == "approved",
             method=method, confidence="CONFIRMED" if method == "cli" else "OBSERVED")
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


def _to_read(db, task, *then):
    """What a person reads in their terminal before they answer: the question, what else their yes decides, and how to answer it, in
    their language."""
    from .specs import sensitive, tests_go

    lang, key, asks = get(db, "language", "en"), task["id"][:12], task["approval"]
    more = sensitive(asks["authorizes"], lang, accepting=True) if asks.get("authorizes") else []  # the same yes authorizes it: they read which code
    more += tests_go(asks.get("removes"), lang)
    return (f"{say.question(question(asks), lang)}\n\n" + "".join(f"{line}\n\n" for line in more)
            + "\n".join(say.say(text, lang, f"atipspec approve {option}{key}") for text, option in then))


AGAIN, ACCEPT, LOOKED = "If you agree, run it again: {0}", "If you accept it: {0}", "If you looked at it yourself, before: {0}"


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
    if not found:
        from .specs import pending as unagreed

        waits = [t["id"] for t in tracking.open_tasks(db, limit=500) if unagreed(t) and t["status"] in ("implemented", "waiting_input")]
        if len(waits) == 1:
            return waits[0]
    require(found, "No decision is pending. List the tasks with: atipspec tasks")
    listed = "".join(f"\n  atipspec approve {t['id'][:12]}   {_proposal(pending(t))}" for t in found[:8])
    more = f"\n  +{len(found) - 8} more: atipspec tasks --status waiting_approval" if len(found) > 8 else ""
    require(len(found) == 1, f"{len(found)} decisions are pending. Read one with atipspec task show ID, then run "
                             f"its command:{listed}{more}")
    return found[0]["id"]


def approve(db, ws, key=None, *, origin, interactive, approver=None, note=None, no_tdd=False, seen=False, no_tests=None):
    from .deciding import ended
    from .lifecycle import withdraw
    from .specs import follow, manual, outdated, pending as unagreed, question as asks, save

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
        task["approval"]["read"] = True  # it is what they wrote themselves
        tracking.persist(db, task)
    named, key = key, key or _only_one(db)
    task = tracking.required_task(db, key)
    waits = pending(task) or {}
    # What is asked in the chat they have read only if a response showed all of it. Else their terminal shows it, once, before it takes their yes.
    unshown = waits.get("via") == "chat" and not waits.get("told") and not waits.get("read")
    if waits.pop("unread", None) or unshown or not named and waits.get("seen") and "accepts" in waits:
        _person(task, approver, origin=origin, interactive=interactive)  # nobody answers what they were not shown
        waits["read"] = True
        tracking.persist(db, task)
        if not pending(task).get("seen"):
            return {"task": task["id"], "decision": None, "message": _to_read(db, task, (AGAIN, ""))}
        return {"task": task["id"], "decision": None, "message": _to_read(db, task, (ACCEPT, ""), (LOOKED, "--seen "))}
    if not pending(task) and unagreed(task) and task.get("execution") and not tracking.paused(task):
        # Nobody asked it yet. In a terminal nobody saw it either: it is shown, and the answer is another command.
        _person(task, approver, origin=origin, interactive=interactive)
        asked = asks(db, ws, task, follow(db, ws, task, records.started(ws, task, db), tracking.footprint(db)))
        require("missing" not in asked, asked.get("missing"))
        ask_spec(task, asked, "cli")
        task["approval"]["read"] = True
        tracking.persist(db, task)
        return {"task": task["id"], "decision": None, "message": _to_read(db, task, (AGAIN, ""))}
    if not pending(task) and tracking.lacks_failing_first(task) and not tracking.paused(task):
        _person(task, approver, origin=origin, interactive=interactive)
        ask_no_tdd(task, "cli")
        task["approval"]["read"] = True
        tracking.persist(db, task)
        return {"task": task["id"], "decision": None, "message": _to_read(db, task, (AGAIN, ""))}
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
        step = next(iter(tracking.next_step(task)), "")
        require(False, "No decision is pending for this task" + (f": {step.say}. Your assistant goes on with it" if getattr(step, "say", "") else ""))
    task, decision_id, identity, requester = _decide(
        db, key, "approved", origin=origin, interactive=interactive, approver=approver, note=note
    )
    saved = save(ws, task)
    go_on(db, task, "approved")
    ended(db, ws, task)
    if (seen := task["approval"].get("seen")) and task["approval"].get("own"):
        said = [f"  {ac}: {clean_text((task.get('_agreed') or {}).get(ref, {}).get('criteria', {}).get(ac, {}).get('text', ''), 300)}"
                for ref, its in seen.items() for ac in its]
        return {"approval": decision_id, "task": task["id"], "decision": "approved", "message": "\n".join(
            [f"Checked by a person  task {task['id'][:12]}", *said, f"By          {identity}"])}
    # What their yes authorized, as it was: before that code was written, or when it was written already.
    given, lang = {ref: (task.get("_authorized") or {}).get(ref, {}) for ref in task["approval"].get("authorizes") or ()}, get(db, "language", "en")
    also = [say.say(text, lang, ", ".join(sorted(ref.split(":", 2)[2] for ref in refs))) for text, refs in (
        ("Authorized before it was written: {0}", [ref for ref, its in given.items() if not its.get("after")]),
        ("Authorized as it is now, written already: {0}", [ref for ref, its in given.items() if its.get("after")])) if refs]
    return {"approval": decision_id, "task": task["id"], "goal": task["goal"], "title": naming.of(task), "command": task["approval"].get("command"), "decision": "approved", "action": task["approval"]["action"],
            "files": task["approval"]["files"], "approver": identity, "requester": requester, **({"saved": saved} if saved else {}),
            **({"authorized": "\n            ".join(also)} if also else {})}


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
                      "WHERE task_id=coalesce(?,task_id) ORDER BY created DESC,rowid DESC LIMIT ?", (tracking.resolve(db, task_id) or None, limit))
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
    if body.get("spec"):
        from .specs import let_go_names

        return "agree " + ", ".join(ref.split(":", 2)[2] for ref in body["spec"]) + (
            ", and authorize before it is written: " + ", ".join(ref.split(":", 2)[2] for ref in body["authorizes"]) if body.get("authorizes") else "") + (
            ", and take out the tests of what changes: " + ", ".join(let_go_names(body["removes"])) if body.get("removes") else "")
    if body.get("authorizes"):  # a decision before the code was written: it says nothing of how the work ended
        return "authorize before it is written: " + ", ".join(ref.split(":", 2)[2] for ref in body["authorizes"])
    if body.get("seen"):  # of an earlier version, that they accepted something was not told apart: it is left as it was said
        said = "checked " if body.get("own") or "accepts" not in body else "accepted without a test "
        named = said + ", ".join(f"{ref.split(':', 2)[2]} ({', '.join(its)})" for ref, its in body["seen"].items())
        rest = str(body.get("reason") or "").partition("; and no test can check ")[0]
        return clean_text(named + (f"; {rest}" if "; and no test can check " in str(body.get("reason")) else ""), 300)
    without = (body.get("untested") or {}).get("reason")
    return clean_text(f"to end without tests: {without}" if without else body.get("reason") or "", 200)
