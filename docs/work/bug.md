# Fix a bug

Say what should happen and what happens instead.

<div class="chat">
<p class="you"><b>You</b> Search fails with capital letters: 'te' should find 'Tea'.</p>
<p class="ai"><b>Assistant</b> I added a test for it, saw it fail and fixed it. The reviewer is looking now.</p>
</div>

## What the assistant does

It states the expected behaviour in one line, writes a test that fails, fixes the code and runs the test again. Then a new agent reviews the change. You are not asked unless the fix is risky.

## When the review finds something

The finding opens the work again and blocks the end:

```text
failed  task 0512fc6ddcba  risk MODERATE  stage implementation
Failures (1)
  - The review found: notes.py:6 an empty note list with None text raises. Fix it and review again: atipspec review --task 0512fc6ddcba
Specs       search.md AC-001: notes.py changed and it did not: check it
```

The assistant cannot turn the same code into a pass. If it thinks a finding is not real, it has to say why:

```text
AtipSpec: error: The change is the one with those findings. Fix it and review again; if they are not real, say why: atipspec review --task 0512fc6ddcba --passed --note "why"
```

## After the review

Any later edit needs a new review:

```text
  - The work changed after its review: atipspec review --task 0512fc6ddcba
```
