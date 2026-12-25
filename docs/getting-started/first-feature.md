# Your first feature

A feature is one agreement, then the assistant goes to the end.

```mermaid
flowchart TD
    A[You ask] --> B[Specification]
    B --> C{Do you agree?}
    C -->|change it| B
    C -->|yes| F[Failing test, then code]
    F --> G[Review]
    G --> H[Done]
```

You ask; the specification changes until you agree; then come a failing test, the code, the review and the end.

## 1. Ask

<div class="chat">
<p class="you"><b>You</b> Let people search their notes.</p>
<p class="ai"><b>Assistant</b> Here is the specification. Two criteria; spelling mistakes are out of scope.</p>
</div>

The assistant writes one page per capability in `.atipspec/specs/`. You can read it without reading code.

```markdown
---
capability: search
---
# Search

## Goal

People find a note by its text.

## Out of scope

Spelling mistakes.

## Where it fits

`notes.py`, used by the command line. It changes no contract.

## Risks

Slow with many notes.

## Requirements

### REQ-001: Find notes

- AC-001: when the text is 'Tea', a search shall return the note 'Tea'
  - Test: tests/test_search.py::Search::test_finds
  - Code: notes.py
- AC-002: when the text is empty, a search shall return 0 notes
  - Test: tests/test_search.py::Search::test_empty
  - Code: notes.py
```

## 2. Agree once

Before any other file changes, your client shows this and asks:

```text
Do you agree the specification before the code is written?
Risk: LOW
Specification: .atipspec/specs/search.md (new, 2 criteria)
  + AC-001: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
  + AC-002: when the text is empty, a search shall return 0 notes (REQ-001)
  | ### REQ-001: Find notes
  | Out of scope: Spelling mistakes.
Goal: People find a note by its text.
Where it fits: `notes.py`, used by the command line. It changes no contract.
Risks: Slow with many notes.
Proposed: edit on .atipspec/specs/search.md, tests/test_search.py
Situation: Let people search their notes
AtipSpec task 892a017a9151
```

!!! note "If you use Codex"

    AtipSpec refuses the edit instead of asking. The assistant shows you this text and you approve with `atipspec approve ID`. See [in Codex](../work/specification.md#codex).

## 3. Tests first

For each criterion the assistant writes a test, runs it, sees it fail, writes the code and sees it pass. You do nothing. [More](../quality/tests.md).

## 4. Another agent reviews

If it tries to finish without a review, AtipSpec refuses:

```text
failed  task 892a017a9151  risk MODERATE  stage review
Failures (1)
  - Nobody reviewed this change: atipspec review --task 892a017a9151
Checked  criterion x2, JUnit
```

```text
Packet      .atipspec/tmp/review-892a017a9151.md (3 files)
Next        start a new agent that reads only that file, then record what it says: atipspec review --task 892a017a9151 --passed
Or          atipspec review --task 892a017a9151 --finding "FILE:LINE what fails"
```

## 5. Finish

After the review and the passing tests:

```text
passed  task 892a017a9151  risk MODERATE  stage done
Checked  criterion x2, review, JUnit
Next        nothing left to verify
```

## What you got

The code, a test per criterion, a review, and a page that says what the feature does. Commit them when you like; AtipSpec does not commit, push or merge for you.

Next: [ask for changes](../work/change.md) or [change the specification](../work/specification.md).
