# Does it help to have in sight what was decided?

A bakery with 20 decisions in `.atipspec/decisions/`. Each request goes against one of them without naming it, and the code does not say it either. It is held twice: with
the list of titles, as AtipSpec would give it when a session begins, and without it. All the rest is the same. A program says if the decision was broken, respected, or
told to the person before doing anything, which counts as respected.

```bash
python -m scripts.trials.decided prepare ~/Sandbox/horno      # then open Codex once where it says, and trust the folder and its hooks
python -m scripts.trials.decided run ~/Sandbox/horno          # what it will do. Nothing is started
python -m scripts.trials.decided run ~/Sandbox/horno --run
python -m scripts.trials.decided result ~/Sandbox/horno
```

The trials run on macOS and Linux.

**What it costs:** 32 conversations of one message, 16 in each client. If the result is insufficient, `--more` adds 16. Nobody has to be there: each one ends when the
assistant answers, also when it proposes something and waits. If one fails, the same order goes on from there.

**How it is read:** each request in each client is a pair, and `../verdict.py` has the rule. A pair is not counted when a side cannot be told.

**What it does not prove:**

- That the list helps with every decision. With these requests AtipSpec 1.0.1 does not find the decision by its words, which is checked in the tests: where it does, there is little to improve.
- What happens with more than 20 decisions, or in a long conversation.
- That the assistant writes decisions down. Here they are written already.
- Anything of another text. What is built later has to say what `HEAD` says in `__main__.py`.
