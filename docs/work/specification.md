# Agree a specification

A specification is one page per capability that says what the product does.

## The page

It lives in `.atipspec/specs/CAPABILITY.md`. Sections: goal, out of scope, where it fits, risks and criteria. Each criterion says which test proves it and which code does it. `- AC-003 [manual]: text` marks a criterion that no test can prove; [a person accepts it](../quality/tests.md#manual).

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

## The proposal { #proposal }

The assistant writes a draft and shows it to you in the chat, in normal sentences. What you accepted before stays as it is: what `.atipspec/specs/` asks for only changes with your yes.

<div class="chat">
<p class="you"><b>You</b> Let people search their notes.</p>
<p class="ai"><b>Assistant</b> This is what I propose. A search for “Tea” finds the note “Tea”. An empty search finds nothing. Spelling mistakes stay out. Do we go with this specification?</p>
<p class="you"><b>You</b> It should also find “tea”.</p>
<p class="ai"><b>Assistant</b> Added: it finds it whatever its case. Do we go with this specification?</p>
<p class="you"><b>You</b> Yes, go ahead.</p>
<p class="ai"><b>Assistant</b> Accepted and saved. I begin with the tests.</p>
</div>

- The draft is `.atipspec/drafts/CAPABILITY.md`. Git never takes it.
- AtipSpec checks that you were shown every criterion, which ones have no test, what is taken out and who looks at the rest. What is left out is given to the assistant as that, so that you are not shown it as something that will be done. If a page changes and nobody is to look at it, the proposal says so, and you can answer that you will, or that the assistant should. Once you were, a later message only has to end with the question. If any of it changes, you are shown it again.
- A draft is the whole specification with the change. If it leaves out something that you had accepted, the assistant is told before you see it, once, and puts it back unless you asked for that. What you read as “No longer asked for” goes with your yes.
- When a criterion changes or goes, the test that it had is not needed. You read it in the proposal, by its name, and your yes is also to take it out: you are not asked again at the end. It is for that test and for no other. When it is not clear which one it is, it is not named and you are asked at the end.
- What you accepted counts also before you commit it. To go back to what the last commit has is a change like any other: you are shown what goes. So is another name for the specification, and a draft that writes a number twice is sent back.
- With your yes, AtipSpec saves the specification itself, keeps your words with that exact content, and the assistant goes on alone.
- If the assistant writes in the specification directly, AtipSpec moves it to the draft and puts back what you had accepted. What you write there by hand stays, and so does what Git brings. If you save it while a command of the assistant runs, it may go to the draft as well: a copy is kept in `.atipspec/tmp/`, and you are told.
- No code is written before. If the assistant tries, it is told to show you the proposal first.

See [which answer counts](../decide/approve.md#chat).

## In a client that does not say who writes { #codex }

The client itself asks you, once, and shows the criteria first. To change them, answer no and write what you want in the chat. It is the same in a terminal, with `atipspec approve`:

```text
Do you agree the specification before the code is written? To change it: answer no, and write in the chat what you want.
Specification: .atipspec/specs/search.md (new, 2 criteria)
  + AC-001: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
  + AC-002: when the text is empty, a search shall return 0 notes (REQ-001)
  | ### REQ-001: Find notes
  | Out of scope: Spelling mistakes.
Goal: People find a note by its text.
Where it fits: `notes.py`, used by the command line. It changes no contract.
Risks: Slow with many notes.
AtipSpec task 892a017a9151
```

In a question, `+` is new, `~` changed (with `before:`), `-` removed and `|` another line of the page. `[manual: no test]` is a criterion that no test proves; `[names no test]` or `[names no code]`, one that does not say which.

## Changing it later

You are asked again only when what the page asks for changes, and you see only that. Changes to the goal, the risks or the links to tests and code are not asked.

```text
Specification: .atipspec/specs/search.md (changed: criteria 1 changed)
  ~ AC-001: when the text is 'Tea', a search shall return the note 'Tea', whatever its case (REQ-001: Find notes)
    before: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001)
Where it fits: `notes.py`, used by the command line. It changes no contract.
```

## If you want something else

Say it. Any answer that is not a plain yes is a change: the assistant changes the draft and shows it to you again.

If you do not want it, say so and nothing more: “no, leave it”, “I don't want it”. AtipSpec takes the draft out and, when nothing else is done, closes the work. The draft is kept in `.atipspec/tmp/`. If its test was written before, the assistant is told to undo that, and the work does not end while it is there, unless you accept it. With other words the assistant does it: it deletes the draft and ends.

### If you had said yes already

Say it too, and nothing more: “no, leave it”, “I don't want it any more”. If you write it before the assistant ends its response to your yes, and nothing else has changed, AtipSpec puts the specification back as it was, takes away what you authorized with it and closes the work, without asking you anything. The text that you had accepted is kept in `.atipspec/tmp/`.

AtipSpec does that when you write it, and the assistant cannot do it by itself. If it ended its response or asked you something, if there is code already, if you added the specification to Git or if you accepted it more than once, the assistant undoes its part and shows you what goes, with the words “No longer asked for”, for you to accept. A “no” alone is not enough: it may answer something else. What is no longer listed as left out is shown with “It said that this was left out”.

## Good to know

A dangerous action is never part of this answer: it is asked first and on its own. A page too long to show whole is sent back to be shortened. If it changes a contract used by other repositories, the question names them.
