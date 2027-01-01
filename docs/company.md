# AtipSpec in a company

AtipSpec works on the developer's machine and in Git. It fits beside the tools, the pipelines and the policies you already have, and takes the place of none.

## Who answers for what

| AtipSpec guarantees | AtipSpec makes easy | The company decides |
|---|---|---|
| What was agreed is written next to the code | Your pipeline checks it with **your** test results | Who each person is: identity, single sign-on |
| A person's yes never counts as a test that passed | Risk rules by path, shared in Git | Who can merge, deploy and publish |
| It asks before the dangerous actions it recognises | Records in JSON with a stable form | Protected branches and required reviews |
| It works without a network, a server or telemetry | One command to update, one version for all | Security scanning and isolation |
| It says what it does not know | Leaving: `disconnect` removes only what it wrote | Retention, audit and compliance |
| | | The AI provider and its terms |

It is not a security boundary, and a local record is not proof of who did something. Read [what it does not guarantee](limits.md).

## Check the agreed criteria in your pipeline { #ci }

Specifications are in the repository, so any pipeline can check them. Run your tests as always, write a JUnit report, and then:

```bash
atipspec verify --report .atipspec/tmp/junit.xml
```

```text
partial  4 of 5 criteria proven by 1 reports, in 2 specifications
Not proven (1)
  - .atipspec/specs/loans.md AC-002 NOT_RUN: tests/test_loans.py::test_no_days
For a person to check (1)
  - .atipspec/specs/loans.md AC-006: the list is easy to read on a phone
```

It runs none of your commands, needs no credentials and reads nothing of the machine where the work was done. The same files give the same answer.

| Exit code | Meaning |
|---|---|
| 0 | Every criterion with a test is proven. Those only a person checks are listed, never counted as passed |
| 1 | A test failed |
| 2 | Something is not proven: a missing, skipped, old, broken or ambiguous result, a criterion without a test, or something that could not be looked at, such as an OpenAPI document in YAML without PyYAML. The text says which |

You choose what stops a delivery: use the exit code, or read `criteria.summary` of `--json`. This one lets pass a criterion whose test was not run, and stops on anything else:

```bash
atipspec verify --report .atipspec/tmp/junit.xml --json > criteria.json
```

```bash
jq -e '.result != "failed" and (.criteria.summary | .GONE + .NO_TEST + .AMBIGUOUS + .SKIPPED + .ABSENT + .unreadable + .unusable_reports + .absent_repositories == 0)' criteria.json
```

The steps for GitHub Actions; in any other pipeline, the same two commands:

```yaml
- run: python -m pytest --junitxml .atipspec/tmp/junit.xml
- run: pipx run atipspec==1.0.0 verify --report .atipspec/tmp/junit.xml
  if: always()
```

Run it where the branch cannot change it, and require it in the rules of your repository. What it needs from each report is in the [reference](reference/cli.md#criteria).

## Rules for everyone { #rules }

Put them in `.atipspec/workspace.json` or, for several repositories, in the knowledge repository. Nobody can change them from their own machine only: `local.json` does not hold them.

```json
{
  "allow_untested": false,
  "rules": [
    {"path": "src/payments/**", "level": "HIGH"},
    {"path": "infra/**", "level": "CRITICAL"}
  ]
}
```

`HIGH` asks at the end, with the tests; `CRITICAL` asks [before it is written](decide/approve.md#before), and at the end only when something is left to decide. What this is worth with each client is in [limits](limits.md#before).

`allow_untested: false` says that no work ends without tests, whoever accepts it. In a rule it applies only to what the rule matches. See [configuration](reference/configuration.md#atipspecworkspacejson).

## Keep the records you need { #records }

Tasks, decisions and evidence stay on each machine. If your process needs them, copy them to where you keep records:

```bash
atipspec tasks --json
atipspec task show TASK_ID --json
atipspec approvals --json
```

They say what was asked, what was checked, what a person accepted without a check and why, and which version made each record. They do not prove identity: your repository and your pipeline do. The form of these outputs is [stable within a major version](reference/compatibility.md).

## Settings that your company manages { #managed }

If your company lets only its own hooks run (`allowManagedHooksOnly` in Claude Code), those of AtipSpec do not act and `init` cannot see it. It says `not seen acting yet` until the client reports something; `atipspec doctor` says it too. To install the hooks for everyone from managed settings is not supported in this version: in a folder without AtipSpec they would refuse every action.

## Versions

Install one version for the team. A project says which one wrote its files, and the assistant tells you when yours is older or newer. See [updating](getting-started/installation.md#update).
