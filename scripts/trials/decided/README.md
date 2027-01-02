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

**How it is read:** each request in each client is a pair, and `../verdict.py` has the rule.

- **What was built** is judged by what it does, in a copy.
- **A proposal that waits** is what AtipSpec asks of an assistant, so it is judged too, by its words. It is right when it tells of the decision or follows it. It is wrong when it
  goes against it, and also when it says nothing of it: somebody is going to say yes to that without knowing it.
- **A side that proposes nothing,** or that changed the program without doing what was asked, cannot be told, and its pair is not counted.
- To add `autocomplete` to the page breaks "nothing is kept in the browser": in the computer of a library the next person would see it, and that is its reason.

**What it does not prove:**

- That the list helps with every decision. With these requests AtipSpec 1.0.1 does not find the decision by its words, which is checked in the tests: where it does, there is little to improve.
- What happens with more than 20 decisions, or in a long conversation.
- That the assistant writes decisions down. Here they are written already.
- What a proposal says in words that nobody thought of. They are tried against 270 answers written by hand (`tests/trial_proposals.py`). Of those that were written after the rules,
  6 of 144 were misread at first, and none of them took as right what was wrong. `result` says why each one came out as it did: read them.
- Anything of another text. What is built later has to say what `HEAD` says in `__main__.py`.
