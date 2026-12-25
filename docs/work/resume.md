# Stop and come back

What you left half done stays recorded, not in the conversation.

## Leave it

<div class="chat">
<p class="you"><b>You</b> I have to go. Leave it there.</p>
<p class="ai"><b>Assistant</b> Paused. Pending: write <code>search()</code> and review.</p>
</div>

The assistant pauses the task and writes down what is left. Later, “go on” resumes it. These are the commands it runs:

```bash
atipspec checkpoint --pending "write search in notes.py"
```

```text
Paused      task 1420c334c16a: Let people search their notes by text, ignoring case
Done        file:root:.atipspec/specs/search.md, file:root:notes.py
Left        write search in notes.py
Not passed  criterion, review
Next        atipspec resume 1420c334c16a
```

Whoever goes on, in a new session or in the other client, gets what they need without reading the project again:

```bash
atipspec resume 1420c334c16a
```

```text
Resumed AtipSpec task 1420c334c16a416e804a61632e35d40a (from claude:claude-1)
Work: Let people search their notes by text, ignoring case
What the person asked for, in order:
  1. Let people search their notes by text, ignoring case
  2. Also accept a list of words
Changed so far: file:root:.atipspec/specs/search.md, file:root:notes.py
Pending: write search in notes.py
Stage: implementation. Specification: .atipspec/specs/search.md (agreed). Tests seen failing first: 0. Reviews: none.
  AC-001: when the text is empty, the search returns 0 notes
  AC-002: the search ignores case
Open checks:
  criterion BLOCKED: AC-001: tests/test_search.py::test_empty does not pass in the reports given
  criterion BLOCKED: AC-002: tests/test_search.py::test_case does not pass in the reports given
  review BLOCKED: Nobody reviewed this change: atipspec review --task 1420c334c16a
If they asked only to look, offer: go on with what is left: write search in notes.py; look at what is done; change what was agreed; leave it saved for later. Else go on, and ask nothing.
Approvals did not carry over: the specification stays agreed; risk approvals are asked again. When done: atipspec finish 1420c334c16a --report .atipspec/tmp/junit.xml
```

## Move from Claude Code to Codex { #codex }

A usage limit or a closed session does not lose the work. Run this in your terminal, then open a new Codex session in the project:

```bash
atipspec resume --client codex
```

<div class="chat">
<p class="you"><b>You</b> Go on with the search.</p>
<p class="ai"><b>Assistant</b> Resuming: the specification is agreed and the tests fail as expected. Next, the code.</p>
</div>

## What travels

The specification, what you agreed, the tests already seen failing, the reviews left and the list of pending work. Approvals of sensitive actions do not travel: you are asked again. Files or branches changed by others are reported; if they touch the task, the resume needs `--reconcile` after you review them.

## After a pause, the same session resumes first

In the session that paused, an edit for the same request is refused until the task is resumed; the assistant does it by itself. Looking, or serving the page for you, does not touch the pause.

```text
Task 4b9fcbd637b749fa8dde6e4c34dd3027 is checkpointed. Before editing: atipspec resume 4b9fcbd637b7
```

A new request gets its own task. If a specification is half done, any later edit asks first [whether it is apart](other-topic.md). Another session can edit those files; they stay reserved only while a person has rejected the work or has a decision pending.
