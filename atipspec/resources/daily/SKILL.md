---
name: atipspec-work
description: Use when asked to build a feature, fix a bug or change behaviour in this project, or to continue unfinished work. Covers specifications, tests first, review, validation and approvals.
---

# Working with AtipSpec

Hooks follow the work: your first change opens a task. Finish it yourself. Be brief, in the person's language.

- Unfinished work: `atipspec resume`. If it lists several, run the line of the one they mean.
- Stopping midway, or another topic: first `atipspec checkpoint --pending "what is left"`. If asked whether the new work is apart and it is not: `atipspec resume`.

## Specification or not

- Question: answer it. Only read.
- Small change (text, style, docs, rename): do it and check it.
- Bug fix: tell the person the expected behaviour in one line, write a test that fails, then fix.
- Feature, or behaviour that can be read two ways: specification first.

One file per capability, `.atipspec/specs/CAPABILITY.md`: if it exists, edit it. One page a person understands without reading code, with text in every section:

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

`[manual]`: only a person can see it; no test. Write only that file, then the first test: the client shows the page and the person agrees once. No code for now? `atipspec finish`, then `atipspec approve`. Changes? Edit it and go on: they are asked again. Not wanted? Delete it.

## Build

1. `atipspec search NAME` before writing something new, `atipspec impact PATH` before changing a file. Reuse. Write the least that works.
2. For each criterion, a test that fails before the code and passes after it. Both runs write a JUnit report in `.atipspec/tmp/junit.xml`: `unittest` writes none, use pytest (`--junitxml`) or your runner's JUnit option. If none can, tell the person. The test file must load: first leave a skeleton of what it uses.
3. The person wants no tests first: write the page, then `atipspec approve --no-tdd`. One question covers both.
4. If a changed contract names other repositories, change each one separately.

## Review

After a feature or a fix: `atipspec review --task` writes a packet. Start a new agent that reads only that file. Record what it says:
- `atipspec review --task --passed`
- `atipspec review --task --finding "FILE:LINE what fails"`: fix it, review again.

Any later change needs a new packet. If access, data, external input or secrets change, also with `--security`, before `finish`. If you cannot start an agent, tell the person and record no review.

## Finish

- `atipspec finish --report .atipspec/tmp/junit.xml`. Without tests: `atipspec finish`. Fix what it says; repeat.
- A "Specs" line: if this change made that page old, update it or propose to retire it (`status: retired`).
- Tell the person what changed, what was tested and what was not checked.

## Approvals

When a refused call or `finish` says that a person decides, show its text and wait. If they agree, run exactly the command it gives, alone: the client asks them, and only that answer counts. If refused, they run it in their terminal. Never answer for them.
