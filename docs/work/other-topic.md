# Change the subject

You can ask for something else while a feature is half done.

<div class="chat">
<p class="you"><b>You</b> Also, change the title of the readme.</p>
<p class="tool"><b>AtipSpec asks</b> Is this apart from the search, which is not finished?</p>
<p class="you"><b>You</b> Yes.</p>
</div>

The assistant pauses the feature first. Then, when AtipSpec cannot tell whether the new work belongs to it, your client asks. If nothing was paused and you had already agreed the page, the change goes into the same task without a question.

```text
Before going on: is this apart from .atipspec/specs/search.md, which is not finished?
Proposed: edit on README.md
Risk: LOW
Yes: it has nothing to do with that. It goes on by itself, and that waits as it is.
No: it is part of that. Go on there: atipspec resume 7fa46d70577b
```

## Your two answers

Say yes and the new work goes on by itself. To say no, refuse the question and tell the assistant to continue there; it runs:

```bash
atipspec resume 7fa46d70577b
```

## It is not forgotten

Every later finish names the unfinished page:

```text
Specs       search.md is half done. If this is part of it: atipspec resume 7fa46d70577b. If nobody wants it: delete it or retire it (status: retired)
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  OBJECTIVE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```

## What a page still lacks

A page is finished when a task that changed it passes the final check. Until then it lacks your agreement, a test or a review, whatever happens to the task. Whoever edits it next inherits what is missing.
