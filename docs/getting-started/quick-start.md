# Your first change

Open Claude Code or Codex in the project and ask for something small.

<div class="chat">
<p class="you"><b>You</b> Fix the title of the readme.</p>
<p class="ai"><b>Assistant</b> Changed <code># Notes</code> to <code># My notes</code>. Nothing else to check.</p>
</div>

## What happens underneath

The assistant's first edit opens a task. When it finishes, it asks AtipSpec to check it. This is the real answer:

```text
passed  task 6fe95908a0a7  risk LOW  stage done
Not verified  behavioral tests SKIPPED
Next        nothing left to verify
```

`Not verified` means what AtipSpec could not check. A readme has no tests, so it says so instead of calling them passed. You were asked nothing.

## Check it yourself

`atipspec tasks` lists what was done. `atipspec task show` gives the detail of one task.

In these pages, AtipSpec's blocks are real output (long lines and IDs are sometimes cut). The assistant's sentences are examples.

Next: [your first feature](first-feature.md).
