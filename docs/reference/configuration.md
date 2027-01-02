# Configuration

`.atipspec/config.yaml`, written by `init`:

```yaml
name: shop
language: es
approve_plan: true
review_rounds: 3
context_budget: 800
strict_scope: true
criteria_syntax: ears
strict_criteria: true
max_requirements: 5
max_tasks: 8
max_age_hours: 8
require_proof: false
require_isolated_review: false
exempt_paths: []
```

| Key | Default | Meaning |
| --- | --- | --- |
| `name` | folder name | project name, shown by `status` |
| `language` | `en` | language the model writes artifacts in; `en`, `es` and `pt` also drive the criterion lint, the section names the parser accepts and the acceptance dossier. Another code works with the English tables, and `audit` says so |
| `approve_plan` | `true` | legacy deliveries only: `atipspec build` refuses until the plan's own approval is recorded (`accept <slug> plan`). A guided delivery approves its plan with the proposal, whatever this says |
| `review_rounds` | `3` | how many reviews a delivery gets per approved agreement, the first included, whatever the reviews said; the outputs say `review N of M`. `atipspec review` and `atipspec run` count them and stop once they are used up; less one, it is also the default and the most `--max-rounds` allows. A guided proposal's approval covers it; in a legacy delivery no approval does. See [review rounds](../flow/review.md#review-rounds) |
| `context_budget` | `800` | lines; `atipspec context` warns above it |
| `strict_scope` | `true` | a plan must declare its `scope`, and globs that together match every path (`**`, `**/*`, `*` with `*/**`) declare none; a changed file outside it is an error. With `false`, a file outside a declared scope is a warning and an empty scope is allowed |
| `criteria_syntax` | `ears` | `ears` reports criterion statements that do not start with a trigger or carry a shall; `free` turns only that check off |
| `strict_criteria` | `true` | the strict specification checks are errors and block the proposal: the EARS form, vague terms in requirements, criteria and scenario steps, and the number in a quality attribute's criterion. With `false` they are warnings. The advice on concrete values and measurement methods is a warning either way; see [writing criteria](spec-quality.md) |
| `max_requirements` | `5` | `check` warns when a spec has more requirements: a delivery should fit in a working day |
| `max_tasks` | `8` | `check` warns when a plan has more tasks |
| `max_age_hours` | `8` | `check`, `status` and the dossier warn when a delivery's lead time is longer than this: wall-clock hours from its creation (`created`, written by `new`) to the acceptance of its result, or to now until then. A warning, never a block |
| `require_proof` | `false` | `true`: every criterion under `Tests:` needs a `Proof:` entry naming its test, and the verification that runs it a `Report:`; a missing one is an error that blocks the proposal. See [build](../flow/build.md) |
| `require_isolated_review` | `false` | `true`: a review with `session: shared`, or none, is an error instead of a warning, as it already is for `risk: high` |
| `exempt_paths` | `[]` | globs of files outside `.atipspec/` that a branch may change with no delivery covering them, such as `["docs/**", "*.md"]`: `**` crosses directories, `*` and `?` do not. `merge-check` reads them from the target branch's `config.yaml` (the `--base` revision), never from the branch it judges, so a branch cannot exempt its own changes, and warns on a branch that changes them. The user decides it. No approval hashes it. See [merge-check](cli.md#atipspec-merge-check) |
| `system` | unset | path to a checkout of the system repository. `atipspec new` pins its `contract.md`, and its `glossary.md` when it has one, at the checkout's current commit in the guided delivery's `contracts.json`, and that delivery's context reads them from there; legacy deliveries read the checkout as it is. See [several repositories](../teams.md#several-repositories) |

Only `name` and `language` are managed by `atipspec init`; edit the rest by
hand. `init --language en` on an existing project keeps the other keys.

Every command but `init` validates the policies first and stops with
`Invalid .atipspec/config.yaml: <key> must be ...`: booleans are `true` or
`false`, numbers are positive whole numbers (`max_age_hours` may have a
fraction, such as `7.5`), `criteria_syntax` is `ears` or `free`,
`exempt_paths` is a list of globs. A key left out takes its default.

Defaults apply only where a key is missing. Projects created before 0.3.0 have
`strict_scope: false`, `strict_criteria: false` and `max_age_hours: 48`
written out and keep them; `audit` notes the first two, and `install --update`
lists every policy that differs from this version's defaults without editing
the file. `config.yaml`, all but `exempt_paths`, is part of what
a guided proposal's approval hashes: change it when no guided delivery is
between its proposal and its result, or present those proposals again.

## `.atipspec/teams.json`

Optional, written by hand: the refs the team board reads, the owners of each
capability, the other repositories contracts are pinned from, the integration
branch and the address of the ticket tracker. See [team
configuration](../teams.md#team-configuration). A guided proposal's approval
hashes only the owners of its capability and `integration`, so adding refs,
repositories or `ticket_url` voids no approval.

## `.atipspec/adapter.json`

Optional, written by hand: the process adapter `atipspec run` calls, as
`{"schema": 1, "name": ..., "command": [...], "isolated_review": false}`. The
command is an argv array, not shell code. A guided proposal's approval hashes
the file. See [the execution adapter](execution-adapter.md).

## `.atipspec/.gitignore`

Created by `init`; ignores `tmp/`, where review packets are written and where
a plan's JUnit `Report:` belongs, such as `.atipspec/tmp/junit.xml`.
Everything else under `.atipspec/` is meant to be committed: the contract,
the living specs, the deliveries with their evidence and reviews, the
archive.

## `.atipspec/workspace.json`

Written by `atipspec workspace init`: the [agent
workspace](cli.md#atipspec-workspace). `approvals` says when a person decides:

| Value | Effect |
| --- | --- |
| `"risk"` (default) | when the risk is HIGH or CRITICAL |
| `"all"` | on every task as well: one decision before its first edit or action with an effect, which covers the whole task and not one file. What the risk asks about keeps its own decision. Reading and analysing ask nobody |

`tdd` says whether each new or changed criterion needs a test seen failing before its code: `true` (default) or
`false`. An agent cannot edit this file alone, but it can ask you for [one task](cli.md#atipspec-approve).

`allow_untested` says whether a person can accept that a work [ends without tests](../quality/tests.md#without), with a reason:
`true` (default) or `false`. A rule can forbid it too, with `"allow_untested": false`, for what it matches; it cannot allow it.
Such a rule is about how a work ends, so it takes no `action` such as `deploy`.

`rules` raises the risk of what matches. Each one has a `level` and, optionally, `path`, `action`, `factor` and `allow_untested`:

```json
{"rules": [{"path": "src/payments/**", "level": "HIGH", "allow_untested": false}]}
```

The level says when a person decides:

| `level` | When |
| --- | --- |
| `HIGH` | at the end: the change is written, and they accept it with its tests |
| `CRITICAL` | [before it is written](../decide/approve.md#before). At the end too, when something is left for them to decide |
| `FORBIDDEN` | never: no client writes it |

`factor` is what a change is about, wherever it is: `authentication`, `authorization`, `security`, `migration`, `infrastructure`, `dependencies` or `architecture`. `dependencies` is a manifest, and also a file that others use, [whatever is changed in it](cli.md#what-a-change-alters). A rule only raises what is asked; it lowers nothing.

`evidence_days` says how long the pictures and reports of [what no test proves](../quality/tests.md#kept) are kept: 90 by default. A person can only ask for fewer, in `.atipspec/local.json`: `{"preferences": {"evidence_days": 30}}`.

A value, a setting or a rule that this version does not know is an error: see [compatibility](compatibility.md). All of this
belongs to the team configuration: `.atipspec/local.json` cannot change it.

## `.codex/rules/atipspec.rules`

Written by `atipspec connect codex` and removed by `atipspec disconnect codex`. Its rules make
Codex ask before `atipspec approve` and `atipspec task approve`. Rules are an experimental feature
of Codex. The file is protected like the client's hook configuration; do not edit it. See
[`atipspec connect`](cli.md#atipspec-connect).

## `.claude/settings.json`

Written or merged by `init` and `install` when Claude Code is a client: `ask`
rules for `Bash(*atipspec accept *)` and for `Edit` on `.github/workflows/**`,
`.gitlab-ci.yml` and `.claude/settings*.json`, and `deny` rules for `Edit` on
the approval, evidence, review round (`review-rounds.json`) and archive
records. Every other key and entry is kept.
See [approval permission rules](../clients.md#approval-permission-rules).

## Environment

| Variable | Effect |
| --- | --- |
| `NO_COLOR` | disables colors in the terminal output |
| `TERM=dumb` | same |
| `GITHUB_TOKEN`, `GITLAB_TOKEN` | `verify` removes them, the SSH agent and the CI job and OIDC tokens from the commands it runs |
| `CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`, `COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT` | set by coding agents; `accept` never records channel `terminal` while one is set, nor `client-permission` while one names an agent other than Claude Code (values `0`, `false`, `no` and `off` are ignored) |
| `CLAUDE_CODE_ENTRYPOINT` | set by Claude Code; `sdk-ts` and `sdk-py` (the Agent SDK) and `sdk-cli` (`claude -p`) make `accept` record channel `assistant` |

## Keys from earlier versions

`trust` belonged to the cryptographic acceptance that AtipSpec no longer has. It is not part of the
configuration and is never written. Without it everything works normally. `trust: optional` blocks
nothing; `atipspec doctor` reports it as obsolete. `trust: required` stops `check`, `accept`,
`deliver`, `merge-check` and the workspace operations that accept or integrate work (`finish`,
`task approve` and integration actions through the hooks) with a migration message; queries,
diagnostics, indexing and context keep working. Review the change with your team and delete the
line yourself: AtipSpec never edits it, and nothing replaces it.
