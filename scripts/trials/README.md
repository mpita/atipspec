# Trials with the real clients

What only the real Claude Code and Codex can say. Each trial is in its folder, with what it proves and what it costs:

- [`decided/`](decided/README.md): does it help to have in sight the titles of what was decided?
- [`growing/`](growing/README.md): is what a project learns used again, between tasks, sessions and clients?

Nothing is started without `--run`, and before it each trial says how many conversations it takes. They spend the account of a person.

## Common to both

- `verdict.py`: what a comparison says. Positive, negative or insufficient, with a rule that was written before any run.
- `transcripts.py`: reads what happened from the file that each client keeps of a conversation. Written for Claude Code 2.1.358 and Codex 0.180.0.
- `runner.py`: prepares clean copies, says the exact command of each conversation and, with `--run`, holds them.
- `left.py`: uses what an assistant left, in a copy.

## What needs a person

| | A program can do it | Only a person |
|---|---|---|
| Messages that ask for work | Yes: `claude -p` and `codex exec` | |
| Trust the folder and its hooks in Codex | | Once in each trial |
| Say yes to a specification | | In their terminal, with `atipspec approve` |

AtipSpec takes a yes in the chat only from a person. Claude Code says that a program drives a session (`CLAUDE_CODE_ENTRYPOINT` is `sdk-cli` in `claude -p`), and Codex
says that a session is of `codex exec` (`source`). In neither of them does a yes count, whatever is written. So no trial writes one: it stops, and it says what to run in a
terminal. `tests/test_trials.py` proves it with simulated clients.

## What was not seen yet

These come from what is known of each client, and no real one was started to check them. The first conversation with each client shows the first two, and the trial stops if
they fail:

- that `claude -p` and `codex exec` run the hooks of the project and write them in their file, as the sessions with a screen do;
- the order of the options of `codex exec`, and that it goes on with a session with `resume`;
- that `claude -p --resume ID "/compact"` compacts, and that Codex does it with `model_auto_compact_token_limit`. If a compaction is not in the file of the
  conversation, its facts are counted as of the same session.
