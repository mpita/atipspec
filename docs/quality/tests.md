# Tests

The assistant proves each criterion with a test.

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
| `ACCEPTED` | a person said it, for that content |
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

A report older than the last change does not count. AtipSpec cannot tell who ran the tests. Protect integration with your CI.
