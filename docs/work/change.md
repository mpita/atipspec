# Ask for a change

Say what you want in your own words. You do not register anything or copy an ID.

<div class="chat">
<p class="you"><b>You</b> Is there already something that searches notes?</p>
<p class="ai"><b>Assistant</b> Yes: <code>search</code> in <code>notes.py</code>, lines 5 to 6, used by two tests.</p>
</div>

| You ask for | What happens | Questions |
|---|---|---|
| an explanation or a review | the assistant reads and answers | 0 |
| a text fix, style or rename | it changes and checks it | 0 |
| a bug fix | it writes a failing test, fixes it, and another agent reviews | 0 |
| a feature | one page to agree, then it goes to the end | 1 |
| something risky | it asks before the sensitive step | 1 |

## The result

A small change ends like this:

```text
passed  task 6fe95908a0a7  risk LOW  stage done
Not verified  behavioral tests SKIPPED
Next        nothing left to verify
```

If the assistant wrote something new and skipped the page, the tests or the review, the end says so. It does not stop a small change; for a feature, ask for what is missing:

```text
passed  task 912a1b082e39  risk LOW  stage done
Without specification, new test, review. It adds booking.py. If this is a new feature, tell the person
Not verified  behavioral tests SKIPPED
Next        nothing else is required
```

If you change your mind, say it: the work is undone and closed. See [say no](../decide/approve.md#change).

## Reuse before writing

Before it writes something new, the assistant looks for what exists. AtipSpec answers from a local map of your code:

```text
search  function  notes.py:5-6
  used by:
    tests/test_search.py:11  Search.test_finds
    tests/test_search.py:14  Search.test_empty
```

```text
notes.py
Defines (2): add:1, search:5
Used by (1 files, 0 only by name):
  .atipspec/specs/search.md  Find notes
Tests (1):
  tests/test_search.py
```

## If you want to steer

Say what to leave out, which files not to touch or which tests to run, in the chat. When AtipSpec needs your answer it asks; see [what you decide](../decide/questions.md).
