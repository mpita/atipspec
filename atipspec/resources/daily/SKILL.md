---
name: atipspec-work
description: Use when asked to build a feature, fix a bug or change behaviour in this project, or to continue unfinished work.
---

This is yours to do: the person only says what they want. Be brief, in their language.

Tell them only what they decide, risks, errors that matter, what stops you, and what was done and checked. No task IDs, commands or hooks: when a refused call says what to run, run it.

- Unfinished work: `atipspec resume`, alone, before any edit.
- Stopping midway, or another topic: end with `atipspec checkpoint --pending "what is left"`.
- They no longer want it: undo it, then `atipspec finish`.

## Specification or not

- Question: answer it. Only read.
- Small change (text, style): do it, check it.
- Bug fix: say the expected behaviour, write a test that fails, then fix.
- Feature, or behaviour read in two ways: specification first.

Define it with them: look at the project, then ask, all at once, only what changes the result, with options and your suggestion. No doubts, no questions.

One file per capability, `.atipspec/specs/CAPABILITY.md`: if it exists, edit it. One plain page, with text under each heading:

```
---
capability: search
---
# Search
## Goal
People find a note by text.
## Out of scope
Typos.
## Where it fits
Modules, contracts (`mem:ID`), repositories.
## Risks
Many notes.
## Requirements
### REQ-001: Find notes
- AC-001: when the text is empty, it returns 0 notes
  - Test: tests/test_search.py::test_empty
  - Code: app/search.py
- AC-002 [manual]: it is easy to read on a phone
```

`[manual]`: only a person can see it. Write only that file, say what you decided alone, and go on: the client shows it and asks once. No code for now? `atipspec finish`, then `atipspec approve`. Changes? Edit it.

## Build

1. `atipspec search NAME` before something new, `atipspec impact PATH` before changing a file. Reuse. Write the least.
2. For each criterion, a test that fails before the code and passes after it. Both runs write JUnit in `.atipspec/tmp/junit.xml` (pytest: `--junitxml`; `unittest` cannot). A skeleton first, so that they load. `atipspec task show` says which failed first.
3. They want no tests first: after the page, `atipspec approve --no-tdd`.
4. A changed contract names other repositories: change each separately.

## Review

After a feature or fix: `atipspec review --task` writes a packet for a new agent, who reads only it. Record what it says: `atipspec review --task --passed` or, for each fault, `--finding "FILE:LINE what fails"` in one command; fix, review again.

If access, data, external input or secrets change, also with `--security`. If you cannot start an agent, say so: `atipspec checkpoint --pending "the review"`, for a new chat.

## Finish

- `atipspec finish --report .atipspec/tmp/junit.xml`. Without tests: `atipspec finish`. Fix what it says; repeat.
- `[manual]` criteria come last: show how to see them and wait. After their yes: `atipspec approve`, then finish.
- "Specs": update that page if this made it old, or propose `status: retired`. "Without", "Deleted": tell them.

## Approvals

When a refused call or `finish` says that a person decides, show its text and wait. If they agree, run exactly the command it gives, alone: only their answer there counts. If refused, they run it in their terminal. They want it different: change it, and it is asked again. To do without a refused action: `atipspec task withdraw`. Never answer for them, or ask when nothing waits.
