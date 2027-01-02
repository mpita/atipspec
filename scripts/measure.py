"""What AtipSpec costs and what it gives: one command measures it again, and says whether it is better or worse than it was.

    python scripts/measure.py                          this code
    python scripts/measure.py --code PATH              the code of another checkout
    python scripts/measure.py --against FILE           and compares it with a kept record. Ends with 1 if something is over its limit
    python scripts/measure.py --keep FILE              and keeps the record, without what depends on the machine: its times
    python scripts/measure.py --record FILE            shows a kept record, and compares it with --against. Nothing is measured
    python scripts/measure.py --sizes                  and how long the hooks take in large projects (scripts/scale.py, minutes)

Nothing here is a real project or a real client. Five measures:

1. Delivered tokens: what the hooks tell the assistant in the conversations of tests/everyday.py, and the text that is always there.
2. Real tokens: what a client says that it used. Nothing here starts a client, so it is not measured: see real_tokens.
3. Quality of the context: 72 requests and, for each one, which of 48 records matter (tests/data/requests.json).
4. Time of the hooks, in those conversations.
5. Questions to the person, in those conversations: each one with its cause, and whether it was needless: see needless. Those that AtipSpec
   has, and those that it sends the assistant to ask in its own words. What a real assistant asks by itself is not known here."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUESTS = ROOT / "tests/data/requests.json"
CLIENTS = ("claude", "codex")
ANSWERED, NOTHING, TOGETHER = "already answered", "nothing new", "could go with the one before"
ALONE = "to end without tests"  # these questions have a count of their own, and no limit
TITLE = 50  # letters of a record, up to its last whole word, that say what it is about: where the lists of the plan were cut
LONGER_START = 3000  # characters: the room of a list of titles
NO_COST = 1.01  # one more in a hundred is a sentence


def prepare(code):
    """In each process: ``atipspec`` is that of ``code``, and ``tests`` that of here."""
    for name in list(os.environ):
        if name.startswith(("CLAUDE", "CODEX", "AI_AGENT", "GIT_")):  # whoever runs this may be an assistant
            del os.environ[name]
    sys.path[:] = [path for path in sys.path if Path(path or ".").resolve() not in (ROOT, ROOT / "scripts")]
    sys.path.insert(0, str(code))
    sys.dont_write_bytecode = True  # nothing is written in the other checkout
    import atipspec

    if Path(atipspec.__file__).resolve().parents[1] != Path(code):
        raise SystemExit(f"There is no atipspec in {code}")
    sys.path[0] = str(ROOT)  # ``atipspec`` is loaded, and its modules come from where it is


# 5. Questions to the person


def needless(question, before):
    """Why this question was not needed, or None. ``before`` are those of the same conversation, in order.

    * ANSWERED: they had said yes or no to the same thing, and what it is about holds the same. The same thing is the same cause
      and, of a specification, the same lines; of the end of a work, the same files with the same content; of an action, the same
      line or the same files to delete, with the project (or those files) as it was; of what the assistant asks in its own words, what it was
      told to ask, with the project as it was. An answer about another thing settles nothing.
    * NOTHING: all that a yes would accept was accepted already, by them or by who published it, although never in one question: each line
      of the page, each file with its content. An action is always new, and so is what the assistant asks in its own words.
    * TOGETHER: since they answered the one before, and what they let run ended, no file of the project changed and they wrote nothing
      else: it was known then that this would be asked. How a work ends is no part of this if that answer let its files be written."""
    if any(other["about"] == question["about"] and other["answer"] != "another thing" for other in before):
        return ANSWERED
    if not question["news"]:
        return NOTHING
    return TOGETHER if before and question["same_moment"] else None


def conversation(given):
    """One everyday conversation with one client: what reached the assistant and the person, and what each hook took."""
    from atipspec.harness.context import Budget
    from tests.everyday import Everyday

    name, client = given
    had = Everyday(client).have(name)
    told = Budget.estimate
    return {
        "name": name, "client": client,
        "tokens": sum(told(text) for _, text in had.texts), "tokens_when_stopped": sum(map(told, had.stops)), "tokens_in_usage": had.tokens,
        "sessions": had.sessions, "start_characters": max((len(text) for event, text in had.texts if event == "SessionStart"), default=0),
        "requests": len(had.asked), "request_tokens": sum(map(told, had.asked)),
        "questions": [{"cause": its["cause"], "how": its["how"], "answer": its["answer"], "needless": needless(its, had.reached[:n])}
                      for n, its in enumerate(had.reached)],
        "stuck": had.stuck and re.sub(r"\b[0-9a-f]{12,64}\b", "ID", had.stuck), "left_open": had.left_open,
        "times": had.times, "measured": had.measured,
    }


# 3. Quality of the context


def quality(_):
    """Of what matters for each request, what arrives with it or is in sight since the start of the session, and how much of what arrives
    is of use. By language, and what arrives when nothing should is of no use.

    A record arrives when its whole text does, and it is in sight when its title is: see TITLE. Its identifier alone says nothing that can be
    followed: it is only one more thing that arrives."""
    from atipspec.harness.context import Budget
    from atipspec.harness.hooks import handle_hook
    from atipspec.harness.memory import remember
    from atipspec.harness.service import execute
    from atipspec.harness.workspace import Workspace

    given = json.loads(REQUESTS.read_text(encoding="utf-8"))
    flat = lambda text: " ".join(text.casefold().split())
    found, begins, came = {}, 0, 0
    with tempfile.TemporaryDirectory() as folder:
        ws = Workspace.initialize(Path(folder).resolve())
        for its in given["records"]:
            remember(ws, {"id": its["id"], "kind": its["kind"], "state": "current", "text": its["text"], "scope": "workspace", "links": [],
                          **({"reason": its["reason"]} if its["reason"] else {})})
        execute(ws, "index")

        def told(session, event, **more):
            reply = handle_hook(ws, "claude", {"session_id": session, "hook_event_name": event, "cwd": str(ws.root), **more})
            return reply.get("hookSpecificOutput", {}).get("additionalContext", "")

        for asked in given["requests"]:
            start = told(asked["id"], "SessionStart", source="startup")
            begins, start = max(begins, len(start)), flat(start)
            text = told(asked["id"], "UserPromptSubmit", prompt=asked["text"], prompt_id=asked["id"])
            came += Budget.estimate(text)
            named = {its["id"] for its in given["records"] if re.search(rf"\bmem:{re.escape(its['id'])}(?![\w-])", text)}
            text = flat(text)
            arrives = {its["id"] for its in given["records"] if flat(its["text"]) in text}
            seen = {its["id"] for its in given["records"] if f"{flat(its['text'])} "[:TITLE + 1].rpartition(" ")[0] in start}
            matters, useful = set(asked["must"]), {*asked["must"], *asked["ok"]}
            its = found.setdefault(asked["language"], Counter(matters=0, arrives=0, in_sight=0, either=0, arrived=0, useful=0))
            its.update(matters=len(matters), arrives=len(matters & arrives), in_sight=len(matters & seen), either=len(matters & (arrives | seen)),
                       arrived=len(arrives | named), useful=len(useful & arrives))
    return {"languages": {name: dict(its) for name, its in sorted(found.items())}, "start_characters": begins, "request_tokens": came, "requests": len(given["requests"])}


# 1, 2 and 4


def fixed(_):
    """The version, and the tokens of the text that a connected client always has: see ``permanent`` in atipspec/harness/usage.py."""
    from atipspec import __version__
    from atipspec.harness.usage import permanent

    return {"version": __version__, "tokens": permanent()["total_tokens"]}


def real_tokens(told):
    """What the clients said that they used in these conversations (``measured`` of usage.py), or None. It is never worked out from a text.

    The simulated clients say nothing. What reads the conversations of a trial with real ones puts its figure in ``real_tokens`` of a kept record,
    as {"tokens": N, "conversations": N}. With --record and --against it is compared with that of the same trial in the other one."""
    tokens = [its["tokens"] for its in told if its["reports"]]
    return {"tokens": sum(tokens), "conversations": len(tokens)} if tokens else None


def launch(code, times=5):
    """Seconds that the client waits for a hook that has nothing to do: a process of Python that loads AtipSpec."""
    line = f"import sys; sys.path.insert(0, {str(code)!r}); import atipspec.harness.lifecycle; from atipspec.cli import main; sys.exit(main(['hook', 'claude']))"
    took = []
    with tempfile.TemporaryDirectory() as folder:
        for _ in range(times):
            began = time.perf_counter()
            subprocess.run([sys.executable, "-P", "-B", "-c", line], input=b"{}", cwd=folder, capture_output=True, check=False)
            took.append(time.perf_counter() - began)
    return statistics.median(took)


def spread(took):
    """The one in the middle, the one that 95 of each 100 do not pass and the worst, in seconds."""
    took = sorted(took)
    at = lambda share: round(took[math.ceil(share * len(took)) - 1], 3)
    return {"p50": at(.5), "p95": at(.95), "worst": at(1), "hooks": len(took)}


def measure(code, jobs):
    """The record of what runs in ``code``. Only ``times`` depends on the machine."""
    start = launch(code)  # before the rest, which would delay it
    prepare(code)
    from tests.everyday import CONVERSATIONS

    talks = [(name, client) for name in CONVERSATIONS for client in CLIENTS]
    with ProcessPoolExecutor(jobs, mp_context=get_context("spawn"), initializer=prepare, initargs=(code,)) as pool:
        its, context = pool.submit(fixed, None), pool.submit(quality, None)
        had = list(pool.map(conversation, talks))
        its, context = its.result(), context.result()
    took = [one for talk in had for one in talk.pop("times")]
    return {"version": its["version"], "fixed_tokens": its["tokens"], "real_tokens": real_tokens([talk.pop("measured") for talk in had]), "quality": context, "conversations": had,
            "times": {"launch": round(start, 3), "all": spread([seconds for _, seconds in took]),
                      **{event: spread([seconds for name, seconds in took if name == event]) for event in dict.fromkeys(name for name, _ in took)}}}


def sizes(code, out):
    """How long the hooks take in large projects: scripts/scale.py makes them and says it, with its own limits. Returns whether it is inside them."""
    script = ROOT / "scripts/scale.py"
    if not script.is_file():
        print("Large projects: not measured, scripts/scale.py is not here", file=out, flush=True)
        return True
    return subprocess.run([sys.executable, str(script), "--part", "events", "--limits"], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(code), "PYTHONDONTWRITEBYTECODE": "1"}, stdout=out, check=False).returncode == 0


# What changed


def figures(record, names):
    """The numbers that are compared. What each session costs and how many questions there are, of the conversations called ``names``. What no
    conversation should have, of them all."""
    talks = record["conversations"]
    had = [talk for talk in talks if (talk["name"], talk["client"]) in names]
    asked = [its["cause"] for talk in had for its in talk["questions"]]
    total = Counter()
    for its in record["quality"]["languages"].values():
        total.update(its)
    why = Counter(its["needless"] for talk in talks for its in talk["questions"])
    times = record.get("times")
    real = record.get("real_tokens")
    return {
        "fixed": record["fixed_tokens"],
        "start": max(talk["start_characters"] for talk in had),
        "start_with_records": record["quality"]["start_characters"],
        "session": each(had, "tokens"),
        "request": round(sum(talk["request_tokens"] for talk in had) / sum(talk["requests"] for talk in had), 1),
        "asked": round(record["quality"]["request_tokens"] / record["quality"]["requests"], 1),
        "real": real and round(real["tokens"] / real["conversations"]),
        "reached": round(100 * total["either"] / total["matters"], 1),
        "useful": round(100 * total["useful"] / total["arrived"], 1) if total["arrived"] else None,
        "p95": times and round(times["launch"] + times["all"]["p95"], 3),
        "worst": times and round(times["launch"] + times["all"]["worst"], 3),
        "questions": sum(cause != ALONE for cause in asked), "alone": asked.count(ALONE),
        ANSWERED: why[ANSWERED], NOTHING: why[NOTHING], TOGETHER: why[TOGETHER],
        "stuck": sum(bool(talk["stuck"] or talk["left_open"]) for talk in talks),
        "conversations": len(talks),
    }


OVER = "over the limit"
AS_IT_WAS = f"{OVER}, as it was"
GONE = "look at which"  # fewer questions are better only if those that are gone were needless


def compare(was, now):
    """Each measure of both records: {"what", "was", "now", "said", "limit", "where"}. ``said`` is better, the same, worse or over the limit,
    and ``where`` says in which conversations.

    The limits are those of part 6.4 of the plan. What the kept record did not meet either says whether it is as it was, better or worse."""
    before, after = ({(talk["name"], talk["client"]): talk for talk in record["conversations"]} for record in (was, now))
    names = before.keys() & after.keys()
    if not names:
        raise SystemExit("The records have no conversation in common")
    old, new = figures(was, names), figures(now, names)
    missing = [f"not in the new record: {talk}" for talk in titles(before.keys() - after.keys())]
    grown = [pair for pair in names if after[pair]["start_characters"] > before[pair]["start_characters"] + LONGER_START]
    rises = [pair for pair in names if asked(after[pair]) > asked(before[pair])]
    gone = {alone: [its for pair in sorted(names) for its in no_longer(before[pair], after[pair]) if (its[0] == ALONE) == alone] for alone in (False, True)}
    better_context = new["reached"] > old["reached"]
    rows = []

    def row(key, what, limit, inside, *, more=False, near=0.0, where=(), gone=(), none="not measured"):
        """``inside``: whether a record is inside the limit, given its figures. ``more``: the more the better. ``near``: the share that is no change.
        ``gone``: the questions that are no longer asked. ``none``: why there is no figure."""
        a, b = old[key], new[key]
        way = None if a is None or b is None else "the same" if abs(b - a) <= near * abs(a) else "better" if (b > a) == more else "worse"
        if b is None:
            said = none
        elif not inside(new):
            said = OVER if a is None or inside(old) else AS_IT_WAS if way == "the same" else f"{OVER}, and {way}"
        elif way != "worse" and any(not needless for _, _, needless in gone):
            said = ("fewer: " if b < a else "not the same: ") + GONE
        else:
            said = way or "inside the limit"
        rows.append({"what": what, "was": a, "now": b, "said": said, "limit": limit,
                     "where": [*where, *(f"no longer asked: {cause}, in {talk}" + ". It was needless" * needless for cause, talk, needless in gone)]})

    row("fixed", "text that is always there, tokens", "no more", lambda its: its["fixed"] <= old["fixed"])
    row("start", "start of a session, characters", "3,000 more", lambda its: its is old or not grown, where=[f"more in: {talk}" for talk in titles(grown)])
    row("start_with_records", "the same, with 48 records, characters", "3,000 more", lambda its: its["start_with_records"] <= old["start_with_records"] + LONGER_START)
    for key, what in (("session", "told in each session, tokens"), ("request", "told with each request, tokens"), ("asked", "told with each of the 72 requests, tokens")):
        row(key, what, "no more, but for a better context", lambda its, key=key: its[key] <= old[key] * NO_COST or better_context)
    row("real", "used by the client, tokens", "10 % more", lambda its: old["real"] is None or its["real"] <= old["real"] * 1.1)
    row("reached", "of what matters, there, %", "80 at least", lambda its: its["reached"] >= 80, more=True)
    row("useful", "of what arrives, of use, %", "no less", lambda its: old["useful"] is None or its["useful"] >= old["useful"], more=True, none="nothing arrives")
    row("p95", "95 of each 100 hooks, seconds", "1", lambda its: its["p95"] is None or its["p95"] <= 1, near=.2)
    row("worst", "the slowest hook, seconds", "5", lambda its: its["worst"] is None or its["worst"] <= 5, near=.2)
    row("questions", "questions to the person", "no more in any conversation", lambda its: its is old or not rises, where=[f"more in: {talk}" for talk in titles(rises)], gone=gone[False])
    for why, limit, inside in ((ANSWERED, "none", lambda its: not its[ANSWERED]), (NOTHING, "none", lambda its: not its[NOTHING]), (TOGETHER, "", lambda its: True)):
        row(why, f"needless: {why}", limit, inside, where=[f"now in: {talk}" for talk in titles((Counter(having(now, why)) - Counter(having(was, why))).elements())])
    row("alone", f"questions {ALONE}", "", lambda its: True, gone=gone[True])
    row("stuck", "conversations that did not end", "no more", lambda its: its["stuck"] <= old["stuck"])  # with fewer steps there are fewer questions
    row("conversations", "conversations", "none is left out", lambda its: its is old or not missing, more=True, where=missing + [f"only in the new record: {talk}" for talk in titles(after.keys() - before.keys())])
    return rows


def titles(pairs):
    return sorted(title(*pair) for pair in pairs)


def title(name, client):
    return f"{name.replace('_', ' ')}, {client}"


def asked(talk):
    """How many questions a conversation had, but for those with a count of their own."""
    return sum(its["cause"] != ALONE for its in talk["questions"])


def having(record, why):
    """The conversation of each question that was needless for this reason."""
    return [(talk["name"], talk["client"]) for talk in record["conversations"] for its in talk["questions"] if its["needless"] == why]


def no_longer(before, after):
    """(cause, conversation, whether it was needless) of each question that a conversation had and has no more."""
    count = lambda talk: Counter(its["cause"] for its in talk["questions"])
    needed = lambda talk: Counter(its["cause"] for its in talk["questions"] if not its["needless"])
    lost = needed(before) - needed(after)
    return [(cause, title(before["name"], before["client"]), n >= lost[cause]) for cause, many in (count(before) - count(after)).items() for n in range(many)]


# For who reads it


def table(record):
    names = {(talk["name"], talk["client"]) for talk in record["conversations"]}
    its, had = figures(record, names), record["conversations"]
    out = [f"AtipSpec {record['version']}", "", "1. Delivered tokens",
           f"   always there          {its['fixed']:>7}", f"   in each session       {its['session']:>7}   of them, {each(had, 'tokens_when_stopped')} when something is stopped. usage.py counts {each(had, 'tokens_in_usage')}",
           f"   with each request     {its['request']:>7}   and {its['asked']} with each of the 72 of the quality, where there are 48 records",
           f"   start of a session    {its['start']:>7}   characters at most, and {its['start_with_records']} with the 48 records", "",
           "2. Real tokens           " + (f"{its['real']:>7}   in each conversation" if its["real"] else "not measured"), "",
           f"3. Quality of the context{'matters':>9}{'arrives':>9}{'in sight':>10}{'either':>8}{'of use, of what arrives':>26}"]
    total = Counter()
    for found in record["quality"]["languages"].values():
        total.update(found)
    for name, found in (*record["quality"]["languages"].items(), ("all", total)):
        out.append(f"   {name:<22}{found['matters']:>9}{found['arrives']:>9}{found['in_sight']:>10}{share(found['either'], found['matters']):>8}"
                   f"{found['useful']:>14} of {found['arrived']:<4}{share(found['useful'], found['arrived']):>5}")
    if times := record.get("times"):
        out += ["", f"4. Time of the hooks, in seconds. To start one takes {times['launch']}, which is not in these:",
                f"   {'':<20}{'hooks':>7}{'p50':>8}{'p95':>8}{'worst':>8}"]
        out += [f"   {name:<20}{took['hooks']:>7}{took['p50']:>8}{took['p95']:>8}{took['worst']:>8}" for name, took in times.items() if name != "launch"]
    out += ["", f"5. Questions to the person: {its['questions'] + its['alone']} in {len(had)} conversations, {sum(its[why] for why in (ANSWERED, NOTHING, TOGETHER))} needless"]
    for name in dict.fromkeys(talk["name"] for talk in had):
        of = {talk["client"]: [f"{q['cause']} [{q['how']}]" + (f"  NEEDLESS: {q['needless']}" if q["needless"] else "") for q in talk["questions"]]
              + [f"IT DID NOT END: {str(talk['stuck'] or talk['left_open'])[:200]}"] * bool(talk["stuck"] or talk["left_open"]) for talk in had if talk["name"] == name}
        out.append(f"   {name.replace('_', ' ')}")
        for client, lines in {"both": of[CLIENTS[0]]}.items() if len(of) == len(CLIENTS) and len({str(lines) for lines in of.values()}) == 1 else of.items():
            out += [f"      {client:<8}{line}" for line in lines or ["nothing"]]
    out += ["", "   by cause"] + [f"   {count:>4}  {cause}" for cause, count in Counter(q["cause"] for talk in had for q in talk["questions"]).most_common()]
    return "\n".join(out)


def each(had, key):
    """Of each session."""
    return round(sum(talk[key] for talk in had) / sum(talk["sessions"] for talk in had), 1)


def share(part, whole):
    return f"{100 * part / whole:.0f}%" if whole else "-"


def changes(was, now, rows):
    shown = lambda value: "-" if value is None else str(value)
    out = [f"{f'{now} against {was}':<48}{'was':>9}{'now':>9}   {'':<28}limit"]
    for its in rows:
        out.append(f"   {its['what']:<45}{shown(its['was']):>9}{shown(its['now']):>9}   {its['said']:<28}{its['limit']}")
        out += [f"      {where}" for where in its["where"]]
    out.append("")
    for what, found in (("Over the limit, new or worse", lambda said: said in (OVER, f"{OVER}, and worse")), ("Over the limit already, and no worse", lambda said: said in (AS_IT_WAS, f"{OVER}, and better")),
                        ("Questions that are gone", lambda said: said.endswith(GONE))):
        those = [its["what"] for its in rows if found(its["said"])]
        out.append(f"{what}: {'; '.join(those) or 'none'}")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--code", type=Path, default=ROOT, metavar="PATH", help="a checkout whose atipspec is measured (default: this one)")
    parser.add_argument("--against", type=Path, metavar="FILE", help="a kept record to compare with")
    parser.add_argument("--keep", type=Path, metavar="FILE", help="write the record there, without its times")
    parser.add_argument("--record", type=Path, metavar="FILE", help="a kept record to show and compare, and nothing is measured")
    parser.add_argument("--json", action="store_true", help="print the record, and the comparison if there is one, as JSON")
    parser.add_argument("--sizes", action="store_true", help="measure large projects as well")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="conversations at the same time (default: %(default)s)")
    options = parser.parse_args(argv)
    if not (options.code / "atipspec/__init__.py").is_file():
        parser.error(f"there is no atipspec in {options.code}")
    if options.record and (options.keep or options.sizes or options.code != ROOT):
        parser.error("--record measures nothing: it goes only with --against and --json")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    was, now = (json.loads(file.read_text(encoding="utf-8")) if file else None for file in (options.against, options.record))  # before the minutes that the rest takes
    began = time.monotonic()
    now = now or measure(options.code.resolve(), options.jobs)
    rows = compare(was, now) if was else []
    if options.keep:
        kept = {key: its for key, its in now.items() if key != "times"}
        options.keep.write_text(json.dumps(kept, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    if options.json:
        print(json.dumps({**now, "against": rows} if was else now, indent=1))
    else:
        print(table(now) + f"\n\nMeasured in {time.monotonic() - began:.0f} s" * (not options.record))
        if was:
            print("\n" + changes(was["version"], now["version"], rows))
    sys.stdout.flush()
    inside = sizes(options.code.resolve(), sys.stderr if options.json else sys.stdout) if options.sizes else True
    return int(not inside or any(its["said"].startswith(OVER) for its in rows))


if __name__ == "__main__":
    sys.exit(main())
