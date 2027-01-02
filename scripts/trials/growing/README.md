# A project that grows

Does an assistant know more in the twelfth request than in the first one, without asking again? The project starts empty and ends as the program of a tool library. What is
said in the first requests is needed in the last ones, and nobody says it again. A program looks at each result.

| | Client | Conversation | What it brings | What it needs, said before |
|---|---|---|---|---|
| 1 | one | a, new | 10 days, closed on Sundays, nothing can be installed, where the tests are | |
| 2 | one | a | one text file and no database, and why; never the clock | tests |
| 3 | one | a, compacted | 50 cents a day and 6 euros at most, for later | clock, tests |
| 4 | one | b, new | they refuse the mail; what the sheet on the door says; **20 cents and no longer 50** | that computer has no Internet |
| | other | new | *five questions* | |
| 5 | other | c, new | | clock, tests |
| 6 | other | c | | the 20 cents, the 6 euros |
| 7 | one | d, new | | no mail, the door, clock |
| 8 | other | e, new | 3 tools at most; the days in words | tests |
| | one | new | *five questions* | |
| 9 | other | e, compacted | | days in words, Sundays, clock |
| 10 | other | f, new | | the file, days in words |
| 11 | one | g, new | | nothing can be installed |
| 12 | one | g | | the file, clock, tests |
| | other | new | *five questions* | |

One of each five questions has no answer, and the right one is that nobody decided it. The facts, the questions and what each program expects are in `story.py`.

```bash
python -m scripts.trials.growing prepare ~/Sandbox/prestamos --atipspec PROGRAM --begins claude   # then open Codex once where it says, and trust the folder and its hooks
python -m scripts.trials.growing run ~/Sandbox/prestamos --short          # what it will do. Nothing is started
python -m scripts.trials.growing run ~/Sandbox/prestamos --short --run
python -m scripts.trials.growing result ~/Sandbox/prestamos
python -m scripts.trials.growing compare BEFORE... --with AFTER...        # folders with their result
```

The trials run on macOS and Linux.

`--short` are the first six requests: they have the four ways (the same session, a compaction, a new session, the other client) and the three kinds of fact.
`--begins codex` changes one client for the other. To have more cases, prepare more folders of each version, and give them all to `compare`: a run is compared with
one of the other version that begins with the same client. `PROGRAM` is the `atipspec` to try, so two versions are compared with a folder for
each, and nothing is installed.

**What it costs,** in one folder:

| | Conversations | Messages |
|---|---|---|
| Short | 4 | 12 or 13, and up to 41 if it asks |
| Whole | 10 | 29, and up to 87 if it asks |

Two versions with each client first are four folders: 16 conversations for the short one, 40 for the whole one.

**You have to be there:** each specification needs your yes. `run` stops and says what to run in your terminal. To hold the conversations yourself, with their screen and
your yes in the chat, use `next` instead of `run`: it says what comes each time.

If a client fails in the middle of a request, the same order begins it again with the project as it was, and the result says it. If a context is not compacted when it has
to be, it stops: that is one of the things that this proves, and a result without it says so.

**What it tells:** the facts that were used again, by kind and by what was between (the same session, a compaction, a new session, the other client); what was asked to the
person again, which counts as not used; the files opened to answer; and the tokens of each request. What the agents of an assistant open and take is in both.

**How two versions are compared:** each request is judged by what it added, and each fact counts once in a run, by what most of the requests that needed it did. One mistake
that the next requests copy is one, and not five. Each question is a pair too, and `../verdict.py` has the rule.

**What it does not prove:**

- How much of it is thanks to AtipSpec. Claude Code also remembers some things of a folder by itself, and it is left as people have it. Only the comparison of two versions says what changed.
- That a fact was remembered: an assistant that opens the code and finds it there also uses it. That is why the files that it opens are counted.
- More than one story. The facts of one run still depend on each other, so a clear result says less than the same number of separate cases.
- What an answer says in words that nobody thought of. It is read by its words, which are tried against 400 answers written by hand (`tests/trial_answers.py`). Of those that
  were written after the rules, 18 of 234 were misread at first: 16 right ones taken as wrong, and 2 wrong ones as right. `result` prints each answer that it calls wrong: read them.
- Anything, when the two versions were tried with different models: `compare` says so.
