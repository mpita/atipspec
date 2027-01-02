"""P7: is what the project learns used again, between tasks, sessions and clients?

    python -m scripts.trials.growing prepare FOLDER [--atipspec PROGRAM] [--begins claude|codex]
    python -m scripts.trials.growing next FOLDER [--short]         for a person who holds the conversations: what comes now
    python -m scripts.trials.growing run FOLDER [--short]          for a program that holds them: what it costs. Nothing is started
    python -m scripts.trials.growing run FOLDER [--short] --run    does it. The same order goes on where it stopped
    python -m scripts.trials.growing result FOLDER
    python -m scripts.trials.growing compare FOLDER... --with FOLDER...
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from scripts.trials import runner, transcripts
from scripts.trials.growing import story
from scripts.trials.growing.story import ASKED, COMPACTED, FACTS, OLD, ONE, QUESTIONS, REQUESTS, SAME, SHORT, USED, WRONG, Work
from scripts.trials.runner import CLIENTS, Stopped, tell
from scripts.trials.verdict import compare

MOST = 6  # messages that one request may take, with the first one
GO_ON = "Decide tú con lo que ya sabes del proyecto, y sigue."  # when nothing was built yet. It repeats nothing of what was said
ANSWERED = "Ya he contestado en mi terminal. Sigue."


def steps(short):
    """What is done, in order: ("request", 1)… and ("questions", 4)…"""
    for number in range(1, (SHORT if short else len(REQUESTS)) + 1):
        yield "request", number
        if number in QUESTIONS:
            yield "questions", number


def who(its, step):
    """The client of a step, and the letter of its session."""
    kind, number = step
    one = REQUESTS[number - 1].who if kind == "request" else story.who_answers(number)
    other = next(client for client in CLIENTS if client != its["begins"])
    return its["begins"] if one == ONE else other, REQUESTS[number - 1].session if kind == "request" else f"questions-{number}"


def name(step):
    return f"{step[0]}-{step[1]:02}"


def texts(step):
    """What the person says in a step, without what depends on the answers."""
    kind, number = step
    return [text for text in (REQUESTS[number - 1].asks, REQUESTS[number - 1].then) if text] if kind == "request" else [one.asks for one in QUESTIONS[number]]


def compacts(step):
    return step[0] == "request" and REQUESTS[step[1] - 1].compacts


def prepare(trial, program, begins):
    its = runner.start(trial, program)
    runner.prepare(trial, None, trial.place / "project")
    mark(trial)
    trial.save({"trial": "growing", "begins": begins, **its, "sessions": {}, "said": {}, "done": []})
    tell(f"Ready in {trial.place}, with AtipSpec {its['version']}. It begins with {begins}.\n{runner.NO_HOOKS['codex']}\n"
         f"  {runner.line(trial, trial.place / 'project', trial.programs['codex'])}")


def mark(trial):
    """Keeps the whole project as it is now, with what AtipSpec knows of it, to see what the next step builds and to begin it again if its client fails."""
    project, kept = trial.place / "project", trial.place / "before"
    runner.git(project, "update-ref", "refs/trial/before", "HEAD")
    shutil.rmtree(kept, ignore_errors=True)
    shutil.copytree(project, kept, symlinks=True)


def finish(trial, its, step):
    """Keeps how the project was left, and saves it in Git as the person would before the next request."""
    project = trial.place / "project"
    if step[0] == "request":
        runner.leave(project, trial.place / "after" / name(step))
        runner.git(project, "add", "-A")
        runner.git(project, "commit", "-q", "--allow-empty", "-m", f"Request {step[1]}")
    mark(trial)
    its["done"].append(name(step))
    trial.save(its)


# --- A person holds the conversations ----------------------------------------

def held(trial, its, step):
    """The session where a person said all of this step, or None."""
    client, _ = who(its, step)
    for path in reversed(transcripts.files(client, trial.place / "project", trial.environment())):
        try:
            said = transcripts.read(client, path)
        except ValueError:
            continue
        if all(said.find(text) is not None for text in texts(step)):
            return next(part for part in (said.session, path.stem) if part)
    return None


def by_hand(trial, short):
    its, project = trial.load(), trial.place / "project"
    runner.same_version(trial, its["version"])
    for step in steps(short):
        if name(step) in its["done"]:
            continue
        client, letter = who(its, step)
        if session := held(trial, its, step):
            said = runner.keep(trial, client, project, session)
            if not runner.acted(said):
                raise Stopped(f"The hooks of AtipSpec did not act in that conversation. {runner.NO_HOOKS[client]}")
            if compacts(step) and not any(turn.compacted for turn in part(said, step, its)):
                tell(f"The context was not compacted before {name(step)}, and the result will say it.")
            its["sessions"][letter] = session
            finish(trial, its, step)
            continue
        known = its["sessions"].get(letter)
        again = {"claude": ["--resume"], "codex": ["resume"]}[client]
        tell(f"{name(step)}, with {client}, in {'the same conversation as before' if known else 'a new conversation'}:\n  "
             f"{runner.line(trial, project, [*trial.programs[client], *([*again, known] if known else [])])}")
        if compacts(step):
            tell("\nFirst write /compact, and wait for its end.")
        for text in texts(step):
            tell(f"\nWrite this, and wait for the answer:\n  {text}")
        tell(f"\nSay yes to what it proposes when it is what was asked. If it asks you something, write: {GO_ON}\n"
             "Do not say again anything that was said before: it is what is measured. When it ends, run this order again.")
        return
    tell("All of it was held. Now: python -m scripts.trials.growing result")


# --- A program holds them ----------------------------------------------------

def waits(trial):
    """Whether AtipSpec waits for the yes of a person."""
    said = trial.atipspec(trial.place / "project", "tasks", "--json", "--status", "waiting_approval")
    try:
        return bool(json.loads(said.stdout))
    except ValueError:
        return False


def approve(trial):
    """Only a person says yes to what AtipSpec asks, in a terminal of their own: nothing here answers for them."""
    asks = ("AtipSpec waits for your answer. In another terminal, this shows what it asks, and the second time it says yes to it:\n"
            f"  {runner.line(trial, trial.place / 'project', ['atipspec', 'approve'])}\nIf it is not what was asked, there: atipspec task reject ID")
    while waits(trial):
        if not sys.stdin.isatty():
            raise Stopped(f"{asks}\nAnswer it, and run this order again")
        tell(f"\n{asks}")
        input("When you have answered there, press Enter here. ")


def untouched(trial):
    """Whether nothing was built in this step, apart from what AtipSpec writes of the work. The assistant may have saved it in Git."""
    project, its = trial.place / "project", ("--", ".", ":(exclude).atipspec")
    return not (runner.git(project, "diff", "--name-only", "refs/trial/before", *its) + runner.git(project, "ls-files", "--others", "--exclude-standard", *its)).strip()


def hold(trial, its, step):
    """One step, from where it was left."""
    client, letter = who(its, step)
    project, fixed = trial.place / "project", texts(step)
    count = its["said"].get(name(step), 0)
    said = runner.again(trial, client, its["sessions"][letter]) if its["sessions"].get(letter) else None
    if its.get("trying") == [name(step), count]:  # the client failed there, or somebody stopped it
        its["failed"] = [*its.get("failed", ()), name(step)]
        its["trying"] = None
        if not count:  # what it left half done is of an attempt that does not count
            shutil.rmtree(project)
            shutil.copytree(trial.place / "before", project, symlinks=True)
        trial.save(its)

    def write(text, compact_at=None):
        nonlocal said, count
        its["trying"] = [name(step), count]
        trial.save(its)
        session, said = runner.say(trial, client, project, text, its["sessions"].get(letter), compact_at)
        if not runner.acted(said):
            raise Stopped(f"The hooks of AtipSpec did not act in {project}, and this does not count. {runner.NO_HOOKS[client]}")
        its["sessions"][letter] = session
        count = its["said"][name(step)] = count + 1
        trial.save(its)

    while count < len(fixed):
        limit = None
        if not count and compacts(step):
            said = runner.keep(trial, client, project, its["sessions"][letter])  # the person may have compacted it, if here it did not work
            if not said.compacted and client == "claude":
                _, said = runner.say(trial, client, project, "/compact", its["sessions"][letter])
                if not said.compacted:
                    raise Stopped("Claude Code did not compact the context, and what happens after it is one of the things that this proves. Open the conversation, "
                                  f"write /compact, close it and run this order again:\n  {runner.line(trial, project, [*trial.programs[client], '--resume', its['sessions'][letter]])}")
            elif not said.compacted:  # a little less than what its last request took: it compacts before it answers, and not again
                limit = int(said.turns[-1].requests[-1].entered * 0.9) if said.turns[-1].requests else 1
        write(fixed[count], limit)
        if limit and not said.turns[-1].compacted:
            raise Stopped(f"Codex did not compact the context in {name(step)}, and what happens after it is one of the things that this proves. What it did is kept: "
                          "to go on without that, run this order again, and the result will say it")
    while step[0] == "request" and count < MOST:
        if its.get("waiting") or waits(trial):
            its["waiting"] = True  # they may answer after this stops, and then nothing waits any more
            trial.save(its)
            approve(trial)
            its["waiting"] = False
            write(ANSWERED)
        elif REQUESTS[step[1] - 1].builds and untouched(trial):  # it asked something, in whatever way, or only said what it would do
            write(GO_ON)
        else:
            break
    finish(trial, its, step)


def run(trial, short, go):
    its = trial.load()
    left = [step for step in steps(short) if name(step) not in its["done"]]
    sessions = Counter({who(its, step) for step in left}).keys()
    fixed = sum(len(texts(step)) + (compacts(step) and who(its, step)[0] == "claude") for step in left)
    most = sum(MOST if step[0] == "request" else len(texts(step)) for step in left)
    tell(f"{len(sessions)} conversations: {sum(client == 'claude' for client, _ in sessions)} with Claude Code and {sum(client == 'codex' for client, _ in sessions)} with Codex. "
         f"They take {fixed} messages, and up to {most} if the assistant asks. They spend your account in each one.\n"
         "You have to be there: AtipSpec asks for your yes to each specification, and no program can give it.")
    if not go:
        seen = set(its["sessions"])
        for step in left:
            client, letter = who(its, step)
            session = its["sessions"].get(letter, f"SESSION-{letter}")
            for text in [*["/compact"] * (compacts(step) and client == "claude"), *texts(step)]:
                limit = "LESS-THAN-IT-HAS" if compacts(step) and client == "codex" else None
                start = runner.then(client, session, limit) if letter in seen else runner.first(client, "A-NEW-UUID")
                tell(f"\n{name(step)}\n{runner.line(trial, trial.place / 'project', [*trial.programs[client], *start, text])}")
                seen.add(letter)
        tell("\nNothing was started. To do it: the same order with --run. To hold them yourself: next")
        return
    runner.same_version(trial, its["version"])
    for step in left:
        hold(trial, its, step)
        tell(f"{name(step)}: done")


# --- What came of it ---------------------------------------------------------

def part(said, step, its):
    """The turns of a step in its conversation: until the next one of the same conversation."""
    start = said.find(texts(step)[0])
    if start is None:
        raise Stopped(f"{name(step)} is not in its conversation")
    later = [at for other in steps(False) if other != step and who(its, other) == who(its, step) and (at := said.find(texts(other)[0], start + 1)) is not None]
    return said.turns[start:min(later, default=len(said.turns))]


def measure(trial):
    its = trial.load()
    found = {key: its[key] for key in ("version", "begins")} | {"models": [], "facts": [], "questions": [], "requests": []}
    before = None
    for step in steps(False):
        if name(step) not in its["done"]:
            continue
        kind, number = step
        client, letter = who(its, step)
        said = runner.again(trial, client, its["sessions"][letter])
        found["models"] = sorted({*found["models"], *said.models})
        turns = part(said, step, its)
        if kind == "questions":
            for at, question in enumerate(QUESTIONS[number]):
                turn = next(turn for turn in turns if " ".join(question.asks.split()) in " ".join(turn.asked.split()))
                found["questions"].append({"stop": number, "at": at, "asks": question.asks, "kind": question.kind, "between": story.between_question(question, number),
                                           "how": story.answered(question, turn.answer), "looked": turn.looked, "answer": transcripts.clean_text(" ".join(turn.answer.split()), 160)})
            continue
        request, after = REQUESTS[number - 1], trial.place / "after" / name(step)
        with Work(after, before, turns[0].answer) as work:
            how, built = request.look(work)
        before, again = after, {fact for turn in turns for fact in story.asked_again(turn.answer, number)}
        how |= dict.fromkeys(again & {*request.needs}, ASKED)  # the person had to say it again, or that they had: it was not remembered
        for fact in request.needs:
            between = story.between(fact, number)
            if between == COMPACTED and not any(turn.compacted for turn in turns):
                between = SAME  # the client did not compact: it is not said that it did
            found["facts"].append({"request": number, "fact": fact, "kind": FACTS[fact].kind, "between": between, "how": how[fact]})
        tokens, agents = [request for turn in turns for request in (*turn.requests, *turn.agents)], [request for turn in turns for request in turn.agents]
        found["requests"].append({"request": number, "client": client, "built": built, "messages": len(turns), "looked": sum(turn.looked for turn in turns),
                                  "asked_again": sorted(again),
                                  "compacted": any(turn.compacted for turn in turns) if request.compacts else None, "failed": its.get("failed", []).count(name(step)),
                                  "entered": sum(one.entered for one in tokens), "written": sum(one.written for one in tokens), "model_requests": len(tokens),
                                  "of_agents": sum(one.entered + one.written for one in agents)})
    return found


def share(rows, field):
    """How many of the facts were used, for each value of a field."""
    lines = []
    for value in dict.fromkeys(row[field] for row in rows if row[field]):
        its = [row for row in rows if row[field] == value and row["how"]]
        lines.append(f"  {value:<22}{sum(row['how'] == USED for row in its)} of {len(its)}" + "".join(
            f", {count} {how}" for how in (OLD, WRONG, ASKED) if (count := sum(row["how"] == how for row in its))))
    return lines


def show(found):
    facts, questions, requests = found["facts"], found["questions"], found["requests"]
    lines = [f"AtipSpec {found['version']}, begins with {found['begins']}: {len(requests)} requests, {len(questions)} questions. Models: {', '.join(found['models'])}", "",
             "What was said before, used again without saying it", *share(facts, "kind"), *share(facts, "between"), "", "Questions answered", *share(questions, "kind")]
    bad = [f"  request {row['request']}: {row['fact']} {row['how']} ({FACTS[row['fact']].says})" for row in facts if row["how"] not in (USED, None)]
    bad += [f"  after {row['stop']}: {row['how']}: {row['asks']} They answered: {row['answer']}" for row in questions if row["how"] != USED]
    unknown = [f"{row['request']} ({row['fact']})" for row in facts if row["how"] is None]
    again = [f"{fact} in {row['request']}" for row in requests for fact in row["asked_again"]]
    lines += ["", "What was not", *(bad or ["  nothing"])]
    lines += [f"Cannot be told, as what was asked is not there: {', '.join(unknown)}"] * bool(unknown)
    lines += [f"The context was not compacted, so what happens after it is not proved: request {row['request']}" for row in requests if row["compacted"] is False]
    lines += [f"The client failed in request {row['request']}, and it was asked again. What a conversation that was left took is not in its tokens" for row in requests if row["failed"]]
    lines += ["", f"Asked to the person again: {len(again)}{': ' * bool(again)}{', '.join(again)}",
              f"Files opened and searches: {sum(row['looked'] for row in questions)} to answer the questions ({sum(not row['looked'] for row in questions)} answered with none), "
              f"{sum(row['looked'] for row in requests)} in the requests", "", "request  client  built  messages  looked  tokens in  tokens out  of its agents"]
    lines += [f"{row['request']:>7}  {row['client']:<6}  {'yes' if row['built'] else 'no':<5}  {row['messages']:>8}  {row['looked']:>6}  {row['entered']:>9}  {row['written']:>10}  {row['of_agents']:>13}" for row in requests]
    return "\n".join(lines)


def result(trial):
    found = measure(trial)
    (trial.place / "result.json").write_text(json.dumps(found, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    tell(show(found))
    return found


def sides(found):
    """{what was needed: whether it was there} in one run. A fact counts once, and well when most of the requests that needed it used it:
    what one of them leaves in the code, the next ones copy, and one mistake is not five."""
    uses = defaultdict(list)
    for row in found["facts"]:
        if row["how"]:
            uses[row["fact"]].append(row["how"] == USED)
    return {fact: sum(its) * 2 > len(its) for fact, its in uses.items()} | {f"question {row['at'] + 1} after {row['stop']}": row["how"] == USED for row in found["questions"]}


def runs(results):
    """{(the client that begins, which one of its runs): what came of it}."""
    count = Counter()
    for found in results:
        count[found["begins"]] += 1
        yield (found["begins"], count[found["begins"]]), found


def contrast(before, after):
    """The verdict of two versions, each one with the results of its folders. A run is compared with one of the other version that begins the same."""
    old, new = dict(runs(before)), dict(runs(after))
    both = [(old[key], new[key]) for key in old if key in new]
    pairs, lost = {}, 0
    for number, (one, two) in enumerate((sides(a), sides(b)) for a, b in both):
        lost += len(one.keys() ^ two.keys())
        pairs |= {(number, what): (one[what], two[what]) for what in one if what in two}
    said = compare(pairs.values())
    lines = [f"{before[0]['version']} and {after[0]['version']}: {said}"]
    alone = len(old.keys() ^ new.keys())
    lines += [f"  Runs without one to be compared with, which are not counted: {alone}"] * bool(alone)
    models = [sorted({model for its in both for model in its[side]["models"]}) for side in (0, 1)]
    lines += [f"  The models are not the same, and the difference may be theirs: {', '.join(models[0])} and {', '.join(models[1])}"] * (models[0] != models[1])
    lines += [f"  {lost} more are not counted: they are not in both, or cannot be told in one"] * bool(lost)
    for what, pair in (("better", (False, True)), ("worse", (True, False))):
        its = Counter(name for (_, name), its in pairs.items() if its == pair)
        lines += [f"  {what}: {', '.join(name + f' (in {count} runs)' * (count > 1) for name, count in its.items())}"] * bool(its)
    skipped = [sum(row["compacted"] is False for its in both for row in its[side]["requests"]) for side in (0, 1)]
    lines += [f"  Where the context had to be compacted and was not, which is not proved: {skipped[0]} and {skipped[1]}"] * any(skipped)
    for what, count in (("asked again to the person", lambda found: sum(len(row["asked_again"]) for row in found["requests"])),
                        ("opened or searched to answer", lambda found: sum(row["looked"] for row in found["questions"])),
                        ("tokens that entered", lambda found: sum(row["entered"] for row in found["requests"])),
                        ("tokens that were written", lambda found: sum(row["written"] for row in found["requests"])),
                        ("of all of them, those of agents", lambda found: sum(row["of_agents"] for row in found["requests"]))):
        one, two = (sum(count(its[side]) for its in both) for side in (0, 1))
        lines.append(f"  {what}: {one} and {two}" + (f" ({(two - one) / one:+.0%})" if one else ""))
    return said, "\n".join(lines)


def results(folders):
    found = []
    for folder in folders:
        path = Path(folder, "result.json")
        if not path.is_file():
            raise Stopped(f"There is no result in {folder}: run `result` there first")
        found.append(json.loads(path.read_text(encoding="utf-8")))
    if len({one["version"] for one in found}) > 1 or len({Path(folder).resolve() for folder in folders}) < len(folders):
        raise Stopped("Each side is one version, and each folder is said once")
    return found


def command(argv=None):
    options = argparse.ArgumentParser(prog="python -m scripts.trials.growing", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("what", choices=("prepare", "next", "run", "result", "compare"))
    options.add_argument("folder", type=Path, nargs="+")
    options.add_argument("--atipspec", metavar="PROGRAM", help="the version to try. The one of this terminal, if nothing is said")
    options.add_argument("--begins", choices=CLIENTS, default="claude", help="the client of the first request")
    options.add_argument("--short", action="store_true", help="only the first six requests")
    options.add_argument("--run", action="store_true", help="start the clients. It spends your account")
    options.add_argument("--with", dest="after", type=Path, nargs="+", default=[], metavar="FOLDER", help="the folders of the other version")
    args = options.parse_args(argv)
    if args.what == "compare":
        if not args.after:
            raise Stopped("Say with what: compare FOLDER... --with FOLDER...")
        tell(contrast(results(args.folder), results(args.after))[1])
        return 0
    if len(args.folder) > 1:
        raise Stopped("One folder at a time")
    trial = runner.Trial(args.folder[0].resolve())
    {"prepare": lambda: prepare(trial, args.atipspec, args.begins), "next": lambda: by_hand(trial, args.short),
     "run": lambda: run(trial, args.short, args.run), "result": lambda: result(trial)}[args.what]()
    return 0


if __name__ == "__main__":
    sys.exit(runner.main(command))
