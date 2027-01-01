# If something fails

Find the message you see. AtipSpec usually says the next step.

## `init` gave no assistant its hooks { #no-hooks }

Your client is older than supported, missing, or running on Windows:

```text
Only the AtipSpec workspace was prepared in /home/ana/notes: no assistant got its hooks.
  Claude Code: no hooks, nothing written for it. needs 2.1.295 or newer on Linux or macOS, found 2.0.0: update it, then run `atipspec init` again
  Codex: no hooks, nothing written for it. needs 0.173.0 or newer on Linux or macOS, found 0.100.0: update it, then run `atipspec init` again
```

```text
Only the AtipSpec workspace was prepared in /home/ana/notes: no assistant got its hooks.
No Claude Code or Codex on PATH. Install one, then run `atipspec init` again.
```

Update or install it, then run `atipspec init` again.

## Nothing is recorded

If you asked for a change and `atipspec tasks` is empty, the client did not load the hooks. Trust the folder and its hooks, restart the session and open it in the folder where you ran `init`. Check the client can find `atipspec` on its `PATH`. Then:

```bash
atipspec doctor
```

`doctor` checks this machine; it cannot confirm that the client loaded anything.

## It will not finish

Read the lines under `Failures`:

```text
failed  task 892a017a9151  risk MODERATE  stage review
Failures (1)
  - Nobody reviewed this change: atipspec review --task 892a017a9151
Checked  criterion x2, JUnit
```

```text
  - AC-001, AC-002: its test was not seen failing before. Run it without the code (what compiles is enough) and with it, or a person agrees: atipspec approve --no-tdd 937151ba4408
```

The assistant fixes these. If the line says a person decides, decide in the chat or with `atipspec approve`.

## «Write them with your editor» { #editor }

A rule of the project asks you before some code is written, and that command did not say which files it writes. The assistant does it with its editor, and you are asked only if one of them is sensitive. See [authorize sensitive code](decide/approve.md#before).

## Changes nobody can explain

A file was deleted while the task was open, or changed and is one that needs a person by what it is (access, infrastructure, a client's instructions), and no tool call of the assistant did it:

```text
  - Changed while this task was open, and nothing shows who changed them (1): file:root:tests/test_search.py (deleted). Revert them, or a person confirms that they…
```

Revert it, or confirm it is not part of this task. `taken out of Git` says that the file is still on disk and Git ignores it now.

Anything else that you or a program changed meanwhile asks nothing: `atipspec task show` names it as `Author unknown`. If it weakens a test, that is asked.

## The branch changed

The assistant can still read, but cannot edit:

```text
stale-reference: the branch changed, or a repository this task relies on, and its work belongs to what there was before. Reading still works. To go on here, the person reviews the change and runs this in their terminal: atipspec resume 0223e77e3dfd --reconcile --session s1 --client claude
```

Review the change, then run that line in your terminal.

## The task is paused

```text
Task 4b9fcbd637b749fa8dde6e4c34dd3027 is checkpointed. Before editing: atipspec resume 4b9fcbd637b7
```

Say “go on” to the assistant. See [stop and come back](work/resume.md).

Something it relies on changed during the pause. The assistant looks at it and runs that line:

```text
AtipSpec: error: Stale checkpoint: since the pause this changed: file:root:README.md. Look at it (git log, git diff). If the work still holds: atipspec resume 4b9fcbd637b7 --reconcile
```

## “Refused inside an agent session”

```text
AtipSpec: error: Refused inside an agent session (started by claude). Decide from your own terminal.
```

You tried to record a decision from a terminal that an assistant opened. Use your own terminal.

## No task, or several

```text
AtipSpec: error: No open task: nothing to finish. Closed ones: atipspec tasks
```

```bash
atipspec tasks
atipspec task show TASK_ID
```

## AtipSpec is reading the project { #no-index }

```text
AtipSpec is reading this project (4120 files to go), and goes on each time you call it. Repeat the same action.
```

This is a very large project, just cloned or after an update that reads files in another way. Reading works; changes wait. There is nothing for you to do: the assistant repeats the action, and each time there is less to read. `atipspec init` reads it all at once.

## Something is of a later version { #later }

```text
AtipSpec: error: .atipspec/workspace.json: The setting future is not known here: it may be of a later AtipSpec than this one (1.0.0). If a teammate uses it, update yours: uv tool install --upgrade atipspec. If not, correct it. Nothing runs until then
```

Update the program. See [compatibility](reference/compatibility.md).

## The file of tasks is damaged { #damaged }

```text
AtipSpec: error: Damaged operational state (.atipspec/state.db). It is never rebuilt automatically. A person sees the copies there are, and puts one back, with: atipspec workspace restore
```

Put back the latest copy, in your terminal. The damaged file is set aside, not deleted. See [your tasks when the program changes](reference/compatibility.md#copies).

## The project has instructions of an earlier version { #outdated }

The assistant tells you once in each session, after you update the program. Say yes, or run `atipspec init`. It keeps what you wrote and what you edited.

## A file it cannot analyse

A broken example, a bundle over 1 MB or a new syntax stops nobody but the task that changes it:

```text
  - AtipSpec cannot read what this work changed, so nothing in it was checked: file:root:static/vendor.js (content 3f1c2a9b8d10): too large for static analysis. Correct it, or a person accepts it as it is
```

Correct it, or accept it in the chat.

## A Git conflict in a specification { #conflict }

After a merge that nobody resolved, or with the same requirement written twice, `atipspec index` names the file and what is wrong in it:

```text
  ! file:root:.atipspec/specs/notes.md: unresolved Git conflict, line 17
  ! file:root:.atipspec/specs/notes.md: REQ-001 is written twice
```

Resolve it by hand, or ask the assistant: it can edit that file. When that changes what you had accepted, it shows it to you and commits it after your yes. Until then what you had accepted is in force, and what it wrote is a proposal, also if you cancel that task or go on with the other client. In a rebase that keeps the other side, it only tells you what stays out. The rest of the project goes on. Until then that specification cannot be agreed nor checked, and while Git has the merge half way no task finishes: once corrected, `git add` it. Marks inside a fenced block that were already committed are taken for an example. If both sides added a requirement, keep both with different IDs.

## The rules or the configuration cannot be read { #rules }

A file of `.atipspec/memory/` that is broken, in conflict or closed keeps the rules it gave last: those of the index or, without them, of its last 20 commits. If neither has them (a clone of one commit, a renamed file, a folder without Git) AtipSpec asks you about every change and says which file it is. A broken `workspace.json` or `local.json` stops everything, on purpose:

```text
Why: .atipspec/memory/pay.json: parse error: ... Its rules are not known: until it is corrected, a person decides on every change
AtipSpec: .atipspec/workspace.json: unresolved Git conflict, line 14. A person corrects it by hand: nothing runs until then
```

Correct that file by hand. No task finishes until then. A new file that never held a rule asks nothing.

## A damaged index

The index is derived data. Rebuilding it keeps tasks and approvals.

```bash
atipspec index --rebuild
```

## Start over with one client

```bash
atipspec disconnect claude
atipspec init
```
