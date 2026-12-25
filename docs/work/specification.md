# Agree a specification

A specification is one page per capability that says what the product does.

## The page

It lives in `.atipspec/specs/CAPABILITY.md`. Sections: goal, out of scope, where it fits, risks and criteria. Each criterion says which test proves it and which code does it. `- AC-003 [manual]: text` marks a criterion only a person can check; it has no test.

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

## First, the doubts { #define }

Before writing the page, the assistant looks at the project and asks you, once and all together, only what changes the result, with options and a suggestion. If nothing is in doubt, it asks nothing.

<div class="chat">
<p class="you"><b>You</b> Let people search their notes.</p>
<p class="ai"><b>Assistant</b> One thing changes the result: should it find “Tea” when they type “tea”? I suggest yes.</p>
<p class="you"><b>You</b> Yes.</p>
</div>

## The question

Writing the page asks nothing. The first change to another file does:

<div class="chat">
<p class="you"><b>You</b> Let people search their notes.</p>
<p class="ai"><b>Assistant</b> I wrote the specification. Your client will show it and ask before I write tests.</p>
</div>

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

In a question, `+` is new, `~` changed (with `before:`), `-` removed and `|` another line of the page. `[manual: no test]` is a criterion only a person checks; `[names no test]` or `[names no code]`, one that does not say which.

## In Codex { #codex }

Codex cannot ask about a file edit. AtipSpec refuses the edit with the same text and these instructions. The assistant shows it to you and runs the approval command; Codex asks you about that command (its rules are an experimental feature).

```text
Show this to the person and wait for their answer. If they agree, run exactly this, alone: atipspec approve 0fbf255be3a6
The client then asks them, and only that answer counts: you must not decide for them.
If they ask for a change, edit the page: it is asked again.
If it is refused, they decide in their terminal: atipspec task approve|changes|redirect|scope|reject|cancel 0fbf255be3a6
```

## Changing it later

You are asked again only when what the page asks for changes, and you see only that. Changes to the goal, the risks or the links to tests and code are not asked.

```text
Specification: .atipspec/specs/search.md (changed: criteria 1 changed)
  ~ AC-001: when the text is 'Tea', a search shall return the note 'Tea', whatever its case (REQ-001: Find notes)
    before: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
Where it fits: `notes.py`, used by the command line. It changes no contract.
```

## If you want something else

Say it in the chat. The assistant edits the page and you are asked again. A page you never agreed and do not want can simply be deleted.

## Good to know

A dangerous action is never part of this answer: it is asked first and on its own. A page too long to show whole is sent back to be shortened. If it changes a contract used by other repositories, the question names them.
