---
name: atipspec-work
description: Use when asked to build a feature, fix a bug or change behaviour in this project, or to continue unfinished work.
---

# Working with AtipSpec

All of this is yours to do: the person only says what they want. Be brief, in their language.

Tell them only what they decide, risks, errors that affect the result, what stops you, and what was done and checked. No task IDs, commands or hooks: when a refused call says what to run, run it.

- Unfinished work: `atipspec resume`, alone and before any edit. If several, run the line of the one they mean.
- Stopping midway, or another topic: end with `atipspec checkpoint --pending "what is left"`. If asked whether the new work is apart and it is not: `atipspec resume`.

## Specification or not

- Question: answer it. Only read.
- Small change (text, style, docs): do it, check it.
- Bug fix: say the expected behaviour, write a test that fails, then fix.
- Feature, or behaviour that can be read two ways: specification first.

One file per capability, `.atipspec/specs/CAPABILITY.md`: if it exists, edit it. One page anybody understands, with these headings and text in each:

```
---
capability: search
---
# Search
## Goal
People find a note by its text.
## Out of scope
Spelling mistakes.
## Where it fits
Modules, limits, contracts (`mem:ID`), repositories.
## Risks
Slow with many notes.
## Requirements
### REQ-001: Find notes
- AC-001: when the text is empty, the search returns 0 notes
  - Test: tests/test_search.py::test_empty
  - Code: app/search.py
- AC-002 [manual]: the list is easy to read on a phone
```

`[manual]`: only a person can see it. Write only that file, say what you added on your own, and go on: the client shows the page and asks once. No code for now? `atipspec finish`, then `atipspec approve`. Changes? Edit. Unwanted? Delete it.

## Build

1. `atipspec search NAME` before something new, `atipspec impact PATH` before changing a file. Reuse. Write the least that works.
2. For each criterion, a test that fails before the code and passes after it. Both runs write JUnit in `.atipspec/tmp/junit.xml`: pytest (`--junitxml`) or your runner's option; `unittest` has none. First write a skeleton of what they use, so that they load. `atipspec task show` says which failed first.
3. If they want no tests first: after the page, `atipspec approve --no-tdd`.
4. If a changed contract names other repositories, change each one separately.

## Review

After a feature or a fix: `atipspec review --task` writes a packet. A new agent reads only it. Record what it says:
- `atipspec review --task --passed`
- `atipspec review --task --finding "FILE:LINE what fails"`: fix it, review again.

If access, data, external input or secrets change, also with `--security`. If you cannot start an agent, say so and leave it for a new chat: `atipspec checkpoint --pending "the review"`.

## Finish

- `atipspec finish --report .atipspec/tmp/junit.xml`. Without tests: `atipspec finish`. Fix what it says; repeat.
- `[manual]` criteria come last: show how to see them and wait. After their yes: `atipspec approve`, then finish.
- A "Specs" line: update that page if this made it old, or propose `status: retired`.

## Approvals

When a refused call or `finish` says that a person decides, show its text and wait. If they agree, run exactly the command it gives, alone: only what they answer there counts. If refused, they run it in their terminal. Never answer for them, or ask when nothing waits.
