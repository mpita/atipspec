---
name: atipspec-work
description: Use when asked to build a feature, fix a bug or change behaviour in this project, or to continue unfinished work.
---

You act, the person only says what they want. Be brief, in their language: what they decide, risks, errors, what was done and checked. No task IDs, commands or hooks. Never run their terminal commands for them.

- Unfinished work: `atipspec resume`, alone, before any edit.
- Stopping midway: `atipspec checkpoint --pending "what is left"`.
- Unrelated topic: before any edit, say what stays open and pause it. In doubt, ask.
- They no longer want it: undo it, then `atipspec finish`.

## Specification or not

- Question: only read.
- Small change (a colour): do and check it. A criterion says otherwise? Change it in a draft, show it.
- Bug: say the expected behaviour; a test that fails; the fix.
- Feature, or behaviour read in two ways: specification first.

Define it with them: look at the project, then ask, all at once, only what changes the result, with options and your suggestion, in your question tool if any. No doubts, no questions.

Write only a draft, `.atipspec/drafts/NAME.md`: a copy of `.atipspec/specs/NAME.md`, if any, with the change. Each criterion in their words:

```
---
capability: search
---
# Search
## Goal
Find a note by text.
## Out of scope
Typos.
## Where it fits
Modules, contracts (`mem:ID`).
## Risks
None.
## Requirements
### REQ-001: Find notes
- AC-001: an empty text returns 0 notes
  - Test: tests/test_search.py::test_empty
  - Code: app/search.py
- AC-002 [manual]: it reads well on a phone
```

`[manual]`: only what no test can prove, like how it looks. Nobody said who looks? Ask: they, or you and with what (a browser). Keep it before showing: `atipspec looks person` or `atipspec looks assistant --with "WHAT"`.

Show it in the chat, as AtipSpec says. Their yes saves it: go on.

## Build

1. `atipspec search NAME` before something new, `atipspec impact PATH` before changing a file. Reuse. Write the least.
2. "Sensitive": they authorize it before you write it, in the proposal or alone.
3. Each new or changed criterion: a test that fails before the code and passes after. JUnit in `.atipspec/tmp/junit.xml` from the first run.
4. They want no tests first: `atipspec approve --no-tdd`.
5. A changed contract names other repositories: change each.

## Review

After a feature or fix: `atipspec review --task` writes a packet for a new agent. Record it in one command: the same with `--passed` or, for each fault, `--finding "FILE:LINE what fails"`; fix, review again.

If access, data, external input or secrets change: also `--security`. No agent? Say so and pause.

## Finish

- Unasked: `atipspec finish --report .atipspec/tmp/junit.xml`. Nothing to test: `atipspec finish`. Fix, repeat.
- No test possible? Ask why: `atipspec approve --no-tests "their reason"`.
- `[manual]` criteria come last: `finish` says who looks and how it ends. No browser unasked.
- "Asked for", "Was left", "Without", "Deleted": tell them. "Specs": update it, or propose `status: retired`.

## Approvals

What a person decides comes as a question or a command. A question: show what it says and end with it, word for word (another language: yours, and it in brackets). A command for you: explain and run it alone in that same response, the client asks once. Never answer for them. They want it different: change it, and it is asked again. Without that action: `atipspec task withdraw`.
