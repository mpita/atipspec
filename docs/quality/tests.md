# Tests

The assistant proves each criterion with a test.

## When a test is needed { #needed }

What is checked depends on what changes. Who decides depends on the risk. More risk never takes a check away.

| What changes | What has to be proven | Who decides |
|---|---|---|
| Text and style | nothing | nobody |
| A comment, how the code is written, how a page looks, something new that nobody uses yet, and code that nothing else uses | nothing; the end says that no test was run | nobody |
| A function, a class or a value that another file already used, or what it uses inside. And dependencies | a report of tests that passed | a person, if the risk is high |
| Access and permissions | tests that passed, and a security review or your word without one | a person |
| Infrastructure, pipelines, SQL and the settings of the assistant | no test covers them, and the question says so | a person |

How many files use something asks for nothing by itself. `finish` says [what changed that others used](../reference/cli.md#what-a-change-alters), and who they are. When AtipSpec cannot tell what changed, it asks for the test.

## End without tests { #without }

A project may have no tests for something. Then only you can accept that the work ends, and you say why. The assistant asks you for the reason, and then whether you accept it, in the chat. In a client that does not say who writes, the client shows it:

```text
This change has HIGH risk and no test was run. Do you accept that it ends as it is, without tests?
Tests: none were run
Why without tests: There is no test bench for this printer; I tried it by hand
Changes what others use: print_ticket (shop/printer.py), used by 3 files: shop/till.py, shop/orders.py and 1 more
```

```bash
atipspec approve --no-tests "There is no test bench for this printer; I tried it by hand" 8c4c7ffbff78
```

- It is one question, together with the risk.
- It is kept as **accepted**, with your reason, never as a test that passed.
- It holds for what you saw: if the code changes, it is asked again.
- A test that fails is never accepted this way, also when nobody gives its report. Neither is a criterion of a specification without its test.
- The assistant cannot give itself this permission. A project or a company can [forbid it for everyone](../reference/configuration.md#atipspecworkspacejson).

## Tests first

For each new or changed criterion, AtipSpec must have seen its test fail and then pass, in the JUnit reports written during the task. If a criterion changes halfway, its test has to fail again. Without it the task does not finish:

```text
  - AC-001, AC-002: its test was not seen failing before. Run it without the code (what compiles is enough) and with it, or a person agrees: atipspec approve --no-tdd 937151ba4408
```

### A criterion that was already so { #already }

A criterion may say something that the code already does, so that it is not lost later. The code cannot make its test fail first, and nobody is asked to do without that. When that test passed before the code changed, in the same run in which the new tests of the work failed, `finish` tells the assistant to see it fail by itself, once and without touching the code: it runs it expecting the opposite, with its report, and puts it back. From then on it counts as any other test that was seen failing; `finish` tells it as `Already so`, and whoever reviews the change is given the list.

The report of the tests is asked for when you accept the specification, with the command when the project says how, so that the first run is the one that counts.

## Turn it off

For one task, [say it in the chat](../decide/approve.md#no-tdd). For everyone, set `"tdd": false` in [configuration](../configure.md). Fixes and small changes: a fix gets a failing test first; a small change only needs a check.

## A test that already passed

When a page changes what an earlier criterion asks for, its test still passes and proves nothing of the change. The assistant is told so as soon as you agree the page: it makes that test check what is new, and sees it fail before writing the code. If it cannot, you may agree to do without (`atipspec approve --no-tdd ID`).

## Criteria that no test can prove { #manual }

Mark them `[manual]` in the specification. Only what is seen belongs there, such as whether it reads well on a phone: a box that clears, or a label that appears, can have a test. If a page changes and nothing is marked, nobody looks at it: the proposal and the end tell you.

### Who looks at them

The assistant asks you **once in each project**, and keeps the answer:

| You say | What happens at the end |
|---|---|
| The assistant looks, and with what: a browser, or the browser tests that the project already has | It looks, leaves a picture or a report, and the work ends. Nobody asks you again |
| You look yourself | It tells you what to open, and asks you in the chat whether you checked it |

The proposal of each specification says it, so your yes covers it too. **What you chose only you change.** The assistant can give the look back to you at once, and it cannot take it, nor change with what it looks: if it keeps another thing (`atipspec looks assistant --with "Chrome"`), that is only what the next proposal says, with the words “It changes what you chose”, and your yes to it decides. Until then it stays as you chose. You can also change it yourself, in your terminal, with that same command. To look with a browser takes time and tokens, so nobody opens one without your word.

If what it sees is wrong, it fixes it and looks again. If it cannot look, or it depends on your taste, it asks you in the chat.

```bash
atipspec finish --checked "Chrome at 360 px: the list fits" --evidence .atipspec/tmp/phone.png
```

AtipSpec checks that the picture or the report is there, is not empty and is later than the last change. It cannot tell whether it shows what the assistant says.

Who checked each criterion is never mixed up:

| What happened | How it is recorded | Does it settle it? |
|---|---|---|
| A test passed | verified by a test | yes |
| You left it to the assistant, and it looked, with a picture or a report | checked by the assistant | yes |
| The assistant looked, and you had not left it to it | the assistant says how it checked it | no, you decide |
| You accept what the assistant says that it checked | accepted by a person | yes |
| You accept it as it is, and nobody says that they looked | accepted without checking | yes |
| You say that you looked yourself | checked by a person | yes |

None of them is ever a passed test. It holds for what there was: if the text changes, or any file but the specifications and the tests, whoever changes it, it is looked at again. To end without it, say so: it stays as left unchecked (`atipspec finish --unchecked`).

### What is kept of it { #kept }

The picture or the report that is named with `--evidence` is copied to `.atipspec/state/`, on this machine and out of Git, with who looked, how, when and at which files. Any session and any client sees it. Only those files are kept: at most 6 for each finish, of 5 MB, and no report that seems to hold a secret. **AtipSpec cannot see what is in a picture**: do not name one with personal data. The copies go after 90 days, or those that [`evidence_days`](../reference/configuration.md#atipspecworkspacejson) says; what was said stays.

If a later work changes one of those files, it is told as looked at before the last change. What you only accepted, and nobody looked at, is never told as looked at: the board, `finish`, `task show` and `impact` say that it was accepted without checking. Whoever looks again adds it, also when that task has ended: `atipspec finish TASK --checked "HOW" --evidence FILE`. It changes nothing of how it was accepted.

Each check has one of these states:

| State | Meaning |
|---|---|
| `PASSED` | verified automatically |
| `ACCEPTED` | a person said it, for that content. It is not a proof |
| `REVIEWED` | the assistant looked at it, as a person chose, for that content. It is not a proof |
| `FAILED`, `BLOCKED` | it failed, or it is not proven and stops the end |
| `UNKNOWN` | not verified |
| `SKIPPED` | left unchecked on purpose, or not comparable |

## Weakened tests

Removing tests or assertions, marking tests as skipped or relaxing the test configuration is flagged:

```text
  - Possible weakening: file:root:tests/test_search.py: test test_finds removed; file:root:tests/test_search.py: test test_empty removed
```

A person has to accept it. The test of a criterion that you changed or took out is accepted with the specification, if the proposal named it: in Python, JavaScript and TypeScript.

Deleting a whole test file is asked too, once, at the end. It is not when you had let it be deleted, when it only has another name and the same content, or when your yes to a proposal named all its tests. If the assistant spreads its tests over other files, you are asked: nobody else can tell that they still check the same. A helper of the tests is told, not asked.

Python, JavaScript and TypeScript tests are compared one by one. In Go, Java, Kotlin, C#, PHP, Ruby and Rust the lines are compared: fewer assertions, a weaker or constant one, fewer tests and new skips are flagged; renaming or moving a test is not. Any other change in those lines, and tests in another language, say `test strength SKIPPED` with the file, never that they passed. So does a file over 1 MB. Read them yourself.

## The report

The final check reads a JUnit XML file, usually `.atipspec/tmp/junit.xml`. Your test runner must be able to write one; Python's `unittest` does not. With pytest:

```bash
python3 -m pytest --junitxml .atipspec/tmp/junit.xml
```

```bash
atipspec finish --report .atipspec/tmp/junit.xml
```

A report older than the last change does not count. AtipSpec cannot tell who ran the tests, nor whether those of the report are about what changed. Your pipeline can [check the criteria with its own results](../company.md#ci).
