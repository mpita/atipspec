# Compatibility

From 1.0.0 on, AtipSpec follows [semantic versioning](https://semver.org).

## What stays the same within 1.x

- **What you write:** specifications, `.atipspec/decisions/`, `.atipspec/memory/`, `workspace.json`, `local.json` and guided deliveries. A later version reads them all.
- **Commands and options** in the [CLI reference](cli.md), and their exit codes. The text they print can change: scripts use `--json`.
- **Fields of these JSON outputs:** `verify`, `finish`, `task show`, `tasks`, `approvals`, `doctor` and `status --format json`. New fields can appear.
- **What happened on your machine:** tasks, decisions, checkpoints and evidence go on after an update.

## What can change

The index, the internal files under `.atipspec/state/` and `.atipspec/tmp/`, the texts and the names of internal checks, the signs that find a risk, and the hooks, blocks and skills that `init` writes and updates.

## Teammates with different versions

A project works with several 1.x versions at once. What a later one wrote is never taken back by an earlier one. If a file uses something that your version does not know, AtipSpec stops and says so, because going on could mean going on without a rule:

```text
AtipSpec: error: .atipspec/workspace.json: The setting future is not known here: it may be of a later AtipSpec than this one (1.0.1). If a teammate uses it, update yours: uv tool install --upgrade atipspec. If not, correct it. Nothing runs until then
```

[What was decided](artifacts.md#decisions) is a page of text that 1.0 reads as well. There it is given to the assistant as decided, whoever wrote it, and the assistant can change it without asking anybody: 1.1 then says that no yes to that text is on record. What waits in `.atipspec/drafts/` is never in Git, so no teammate gets it.

On one machine, use one version: two that read files in different ways read the whole project again each time the other works.

## Your tasks when the program changes { #copies }

If a version keeps your tasks in another form, it makes a copy first, in `.atipspec/state/copies/`, checks it, and updates them in one step. If it is stopped half way, or there is no room for the copy, nothing changes.

To see the copies, or put one back:

```bash
atipspec workspace restore
atipspec workspace restore 20270110T091500-before-update-3f2a1b.db
```

Only a person puts one back, in their terminal. What there was is copied too. To go back to an earlier version, put the copy back, and install that version before you open your assistant.

A task that began with one 1.x version can end with another one, earlier or later. Only one notice is lost when 1.0 ends a task that 1.1 began: that the code of a specification changed and its page did not. It never stopped a task. And if the [change of something that was decided](artifacts.md#decisions) waits for your yes, 1.0 takes it for a specification that is not finished: it asks whether the work is apart from `.atipspec/specs/NAME.md`, a file that is not there. Say that it is: the draft stays as it was, for when you come back.

## Earlier versions

Projects of 0.3.1 work: run `atipspec install --update` in a guided one. Projects of the release candidates of 0.5.0 and 1.0.0 work: run `atipspec init`. Development builds that were never published are not read; if one left an index, it is kept in `.atipspec/tmp/`.
