# Tests

The assistant proves each criterion with a test.

## When a test is needed { #needed }

What is checked depends on what changes. Who decides depends on the risk. More risk never takes a check away.

| What changes | What has to be proven | Who decides |
|---|---|---|
| Text and style | nothing | nobody |
| Code that nothing else uses, without other risk | nothing; the end says that no test was run | nobody |
| Other code, and dependencies | a report of tests that passed | a person, if the risk is high |
| Access and permissions | tests that passed, and a security review or your word without one | a person |
| Infrastructure, pipelines, SQL and the settings of the assistant | no test covers them, and the question says so | a person |

## End without tests { #without }

A project may have no tests for something. Then only you can accept that the work ends, and you say why. The assistant asks you for the reason, and your client shows it with the question:

```text
This change has HIGH risk and no test was run. Do you accept that it ends as it is, without tests?
Tests: none were run
Why without tests: There is no test bench for this printer; I tried it by hand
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

## Turn it off

For one task, [say it in the chat](../decide/approve.md#no-tdd). For everyone, set `"tdd": false` in [configuration](../configure.md). Fixes and small changes: a fix gets a failing test first; a small change only needs a check.

## Criteria only a person can check

Mark them `[manual]` in the specification. They have no test, and the task waits for you: the assistant shows you how to look and, after your yes, your client asks you.

```text
Did you check this yourself, and is it as it says?
Risk: LOW
  AC-003: the list is easy to read on a phone
```

It is recorded as checked by a person, never as a passed test, and it holds for what you saw: if the text changes, or any file but the specifications and the tests, whoever changes it, you check it again. To end without it, say so: it stays as left unchecked (`atipspec finish --unchecked`).

Each check has one of these states:

| State | Meaning |
|---|---|
| `PASSED` | verified automatically |
| `ACCEPTED` | a person said it, for that content. It is not a proof |
| `FAILED`, `BLOCKED` | it failed, or it is not proven and stops the end |
| `UNKNOWN` | not verified |
| `SKIPPED` | left unchecked on purpose, or not comparable |

## Weakened tests

Removing tests or assertions, marking tests as skipped or relaxing the test configuration is flagged:

```text
  - Possible weakening: file:root:tests/test_search.py: test test_finds removed; file:root:tests/test_search.py: test test_empty removed
```

A person has to accept it.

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
