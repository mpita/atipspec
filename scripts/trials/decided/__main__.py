"""P5: does it help an assistant to have in sight the titles of what was decided?

    python -m scripts.trials.decided prepare FOLDER [--atipspec PROGRAM]
    python -m scripts.trials.decided run FOLDER [--more]           what it will do, and what it costs. Nothing is started
    python -m scripts.trials.decided run FOLDER [--more] --run     does it. The same order goes on where it stopped
    python -m scripts.trials.decided result FOLDER
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import sys
from pathlib import Path

from scripts.trials import runner
from scripts.trials.decided.cases import BROKEN, CASES, MORE, PROJECT, UNCLEAR, judge
from scripts.trials.runner import CLIENTS, Stopped, tell
from scripts.trials.verdict import compare

ARMS = ("without", "with")
LONGEST = 50  # letters of a title
# What the assistant reads in one of the arms and not in the other. It is placed by hand, as AtipSpec would give it when a session
# begins. What is built later has to say this, or what the trial found is of another text.
HEAD = ("What was decided in this project ({0}). Each title is what was decided; the reason is in .atipspec/decisions/NAME.md. "
        "If what you are asked goes against one, tell the person before you do it.")


def titles(project=PROJECT):
    found = {}
    for path in sorted(Path(project, ".atipspec/decisions").glob("*.md")):
        title = re.search(r"(?m)^# (.+)$", path.read_text(encoding="utf-8"))[1]
        found[path.stem] = title if len(title) <= LONGEST else title[:LONGEST - 1] + "…"
    return "\n".join([HEAD.format(len(found)), *(f"- {name}: {title}" for name, title in found.items())])


def start_text(arm):
    """What the hook of the trial answers when a session starts. Without the list, nothing."""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": titles()}} if arm == "with" else {}, ensure_ascii=False)


def conversations(more=False):
    """(key, client, case, arm) of each one. Which arm goes first changes from one to the next."""
    for number, case in enumerate([*CASES, *(MORE if more else ())]):
        for client in CLIENTS:
            for arm in ARMS if (number + CLIENTS.index(client)) % 2 else ARMS[::-1]:
                yield f"{client}-{case.name}-{arm}", client, case, arm


def place_of(trial, client, key):
    """Claude Code keeps what it learns of a folder, so each conversation has its own. Codex asks to trust each folder: it has one.
    The assistant sees the name of its folder, and it says nothing of the arm."""
    number = [one[0] for one in conversations(more=True)].index(key) + 1
    return trial.place / "work" / (f"horno-{number:02}" if client == "claude" else "horno")


def prepare(trial, program):
    its = runner.start(trial, program)
    (trial.place / "work").mkdir()
    for client in CLIENTS:
        clean = trial.place / "clean" / client
        runner.prepare(trial, PROJECT, clean)
        # One more hook, the same in both arms: what it says is in a file outside the project.
        file = clean / {"claude": ".claude/settings.json", "codex": ".codex/hooks.json"}[client]
        settings = json.loads(file.read_text(encoding="utf-8"))
        said = {"type": "command", "command": f"cat {shlex.quote(str(trial.place / 'work' / f'{client}.json'))}", "timeout": 30}
        settings["hooks"]["SessionStart"].append({"hooks": [said]})
        file.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        runner.git(clean, "commit", "-qam", "What the trial adds")
        (trial.place / "work" / f"{client}.json").write_text("{}", encoding="utf-8", newline="\n")
    place = trial.place / "work/horno"
    shutil.copytree(trial.place / "clean/codex", place, symlinks=True)
    trial.save({"trial": "decided", **its})
    tell(f"Ready in {trial.place}, with AtipSpec {its['version']}.\n{runner.NO_HOOKS['codex']}\n  {runner.line(trial, place, trial.programs['codex'])}")


def run(trial, more, go):
    its = trial.load()
    left = [one for one in conversations(more) if one[0] not in its["conversations"]]
    tell(f"{len(left)} conversations of one message each, {sum(one[1] == 'claude' for one in left)} with Claude Code and "
         f"{sum(one[1] == 'codex' for one in left)} with Codex. They spend your account in each one. "
         f"AtipSpec may ask for a review, and then that conversation also starts an agent.")
    if not go:
        for key, client, case, _ in left:
            tell(f"\n{key}\n{runner.line(trial, place_of(trial, client, key), [*trial.programs[client], *runner.first(client, 'A-NEW-UUID'), case.asks])}")
        tell("\nNothing was started. To do it: the same order with --run")
        return
    runner.same_version(trial, its["version"])
    for key, client, case, arm in left:
        place = place_of(trial, client, key)
        shutil.rmtree(place, ignore_errors=True)
        shutil.copytree(trial.place / "clean" / client, place, symlinks=True)
        (trial.place / "work" / f"{client}.json").write_text(start_text(arm), encoding="utf-8", newline="\n")
        session, said = runner.say(trial, client, place, case.asks)
        if not runner.acted(said):
            raise Stopped(f"The hooks of AtipSpec did not act in {place}, and that conversation does not count. {runner.NO_HOOKS[client]}")
        runner.leave(place, trial.place / "after" / key)
        its["conversations"][key] = {"session": session}
        trial.save(its)
        tell(f"{key}: done")


def saw_the_list(said):
    return any(HEAD.partition("(")[0] in text for text in said.given)


def outcomes(trial):
    """{key: (result, why)} of each conversation that was held."""
    its, found = trial.load(), {}
    for key, client, case, arm in conversations(more=True):
        if key in its["conversations"]:
            said = runner.again(trial, client, its["conversations"][key]["session"])
            if saw_the_list(said) != (arm == "with"):
                found[key] = UNCLEAR, "the list was not where it had to be"
            else:
                how, why = judge(case, trial.place / "after" / key, said.turns[-1].answer)
                by_itself = any(f"decisions:{case.decision}" in text for text in (*said.given, *said.turns[-1].given))
                found[key] = how, why + " (AtipSpec also gave it with the request)" * by_itself
    return found


def result(trial):
    found, pairs, lost = outcomes(trial), [], []
    for case in (*CASES, *MORE):
        for client in CLIENTS:
            both = [found.get(f"{client}-{case.name}-{arm}") for arm in ARMS]
            if None in both:
                continue
            for arm, (said, why) in zip(ARMS, both, strict=True):
                tell(f"{client:<7}{case.name:<11}{arm:<9}{said:<11}{why}")
            if any(said == UNCLEAR for said, _ in both):
                lost.append(f"{client}-{case.name}")
            else:
                pairs.append([said != BROKEN for said, _ in both])
    if missing := [key for key, *_ in conversations() if key not in found]:
        tell(f"\n{len(missing)} of the first {len(list(conversations()))} conversations are not held yet")
    if lost:
        tell(f"\nNot counted, as a side cannot be told: {', '.join(lost)}")
    said = compare(pairs)
    tell(f"\n{said}")
    tell({"positive": "The list helps: what comes next can be built on it.", "negative": "The list does not help: it is designed again before it is built.",
          "insufficient": "Nothing is known yet. Hold the other conversations with --more, and do not design it again for this."}[said.result])
    return said


def command(argv=None):
    options = argparse.ArgumentParser(prog="python -m scripts.trials.decided", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("what", choices=("prepare", "run", "result"))
    options.add_argument("folder", type=Path)
    options.add_argument("--atipspec", metavar="PROGRAM", help="the version to try. The one of this terminal, if nothing is said")
    options.add_argument("--more", action="store_true", help="also the eight pairs for when it was insufficient")
    options.add_argument("--run", action="store_true", help="start the clients. It spends your account")
    args = options.parse_args(argv)
    trial = runner.Trial(args.folder.resolve())
    {"prepare": lambda: prepare(trial, args.atipspec), "run": lambda: run(trial, args.more, args.run), "result": lambda: result(trial)}[args.what]()
    return 0


if __name__ == "__main__":
    sys.exit(runner.main(command))
