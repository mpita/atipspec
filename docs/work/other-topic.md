# Change the subject

You can ask for something else while a feature is half done.

<div class="chat">
<p class="you"><b>You</b> The reset button looks like the other one. Make it quieter.</p>
<p class="ai"><b>Assistant</b> The search stays open: its code is not written yet. I do the button first.</p>
</div>

The assistant says which work it is **before it changes anything**:

- **It is another thing.** It tells you what stays open and what it lacks, pauses it and does the other as a task of its own, in the same chat. Nobody asks you.
- **It is the same.** It goes on there.
- **It cannot tell**, or the new work touches the files of the paused one. It asks you in the chat, and changes nothing until you answer.

If it does not say which, AtipSpec stops its first change, also one made with a script, and asks it. Only the assistant can recognise another subject, so it may miss one. Then the change goes into the task that is open.

What was asked, accepted and tested of the paused work is kept, and what you asked afterwards is not mixed with it. To go on, say so in the chat; the assistant runs:

```bash
atipspec resume 7fa46d70577b
```

## In another session

A new session that touches what is half done cannot tell whether it is part of it. It asks you before the change:

<div class="chat">
<p class="ai"><b>Assistant</b> This touches the search, which is half done. Is this apart from what is not finished?</p>
<p class="you"><b>You</b> Yes.</p>
</div>

## It is not forgotten

Every later finish names the unfinished page:

```text
Specs       search.md is half done. If this is part of it: atipspec resume 7fa46d70577b. If nobody wants it: delete it or retire it (status: retired)
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  TITLE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```

## What a page still lacks

A page is finished when a task that changed it passes the final check. Until then it lacks your agreement, a test or a review, whatever happens to the task. Whoever edits it next inherits what is missing.
