# AtipSpec design

AtipSpec separates planning assistance, local technical checks, and human
acceptance. Each has a different authority and a different failure mode.

## Three lifetimes

The architecture contract defines local structural rules. Living specs preserve
capability-scoped requirement and criterion IDs across changes. Deliveries hold
the proposed specification, tasks, test mappings, evidence, technical review,
deferred findings and approvals. Archival preserves an acceptance receipt.

The CLI computes state from these artifacts and Git. A `task-done` record is
the assistant's declaration of progress, not semantic correctness. A command
exit code records an execution result, not complete test coverage. A review proof pointer is a claim
that the technical reviewer and the person who accepts the result must assess.

## Local acceptance

The human decides in the conversation; the assistant records the decision
with `atipspec accept`. There are three decisions: the proposal (scenarios,
approach, tests and risk; the spec, for legacy deliveries), the reviewed
result, and the contract with the decisions that affect it, once per project.
None is added by the mechanism below; the client's permission prompt confirms
the same decision.

Each decision is presented by a view that prints an **approval code**:
`proposal <slug>`, `report <slug>` or `proposal contract`. The code is the first
40 bits of the content's sha256 in Crockford base32 (`XXXX-XXXX`), easy to read
and dictate; typing ignores case and the hyphen. It is not a secret. It binds
the record to the version presented: if the content changed in between,
`accept --code` refuses without revealing the current code. It makes the
client's permission prompt show what is being approved, and it makes the
assistant go through the presentation view.

The record stores the hash of the accepted content, per-file digests, the code,
who (`--by`, a declared label that defaults to git's identity), when, and the
**channel**: `terminal` when someone typed the code at the CLI prompt in an
interactive terminal with no agent marker; `client-permission` when Claude Code
is the only agent marker, it does not run through the Agent SDK or `claude -p`
(which may not load the project's settings, and whose prompts go to a program),
the interpreter received the command line its ask rule matches (`atipspec
accept` or `python -m atipspec accept`) and the CLI found its AtipSpec
permission rules intact in `.claude/settings.json`; `assistant` otherwise.
Claude Code passes its marker to every process it starts, so another agent's
marker next to it means that agent ran the command, outside Claude Code's
rules. Agent markers in the environment (`CLAUDECODE`, `CODEX_SANDBOX`,
`CODEX_THREAD_ID`, `COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT`) can
only lower the channel, never raise it. The gate compares the hash with the
files on every run, so a change made after the acceptance, by a model or by
anyone, is visible, names the file, and sends the delivery back to the person.
Guided deliveries need the proposal record; a spec and plan pair does not
replace it.
The contract's record, `.atipspec/approvals/contract.json`, hashes the contract
and each decision that affects it without their status lines: a decision added,
edited or marked accepted by hand afterwards leaves the acceptance outdated.
Delivery approvals hash `contract.md` whole, so the status lines `accept contract` writes leave them outdated; `proposal
contract` names those approvals before the human decides.
Records live outside the tree fingerprint: they bind content and state the
channel, not identity. An approval is a person's decision, recorded as such;
AtipSpec never presents it as a cryptographic guarantee.

What this covers: a cooperative but hasty assistant that would record an
approval on its own through the normal path. It cannot do so without the code,
the record says how it was made, and with the Claude Code rules the client asks
the person first and denies its edit tools the approval and evidence records.
What it does not cover: an agent that sets out to bypass the protections, for
example by writing files from a script or deleting `review-rounds.json` with a
shell command, which restarts the round count from the `review.md` in the
folder, by running `atipspec accept` inside a
script or program Claude Code starts, such as an agent that sets none of the
markers (the CLI sees only its own process, so the record still says
`client-permission`), by running the command in a terminal without an agent
marker and typing the code itself, by starting the session outside the project
root so the settings do not load, or through managed settings or hooks that
answer permission prompts. Computing the code was never the barrier: it
binds the content, not the person.

## The gate

`check` validates grammar, coverage, the person's acceptance records, the
declared scope, the form of the criteria, exact evidence commands/results, the
tests named per criterion, freshness and local contract rules. Success is
**checked**, and **accepted** once the person's acceptance of the current
result is recorded. Because candidate files are author-editable, it does not
claim authenticated execution or human identity. `deliver` requires the
recorded acceptance of the current result.

The gate fails closed. The base commit, contract rules and freshness come
from git, so without git `check` is an error rather than a warning. A plan must
declare a scope narrower than the repository (`strict_scope`), and
requirements and criteria must pass the form, vague-term and fit-criterion
checks (`strict_criteria`); both are on for new projects. Blocker and major
findings must be fixed; only a minor finding can be deferred, and criteria
never. Invalid policy values stop every command before it runs.

In CI, `check` and `merge-check` run as ordinary gates, without credentials:
they confirm that the branch holds what was accepted and how each approval was
recorded, not who gave it. Who may merge stays with the repository's own
rules, such as required reviews and protected branches.

## Freshness without circular hashes

The source/specification fingerprint excludes delivery evidence, review,
deferral, approval and report files. Those files describe the candidate and
must not recursively invalidate themselves. The result's acceptance solves the
remaining dependency problem: it binds the tree together with the review and
the deferral terms, and the gate requires evidence fresh for that tree.
Changing excluded files therefore invalidates the acceptance even when the
source hash stays constant.

`deliver` changes the delivery's own fingerprint (the folder moves and the
living spec absorbs it), so the receipt also stores `code_tree`: the hash of
everything outside `.atipspec/`. Nothing AtipSpec writes afterwards changes it,
and any code change does. `merge-check` compares it with the branch head
before the merge, and checks that every open delivery the branch touches is
accepted: the gap between the acceptance and the merge is closed by the same
hash, not by trust in the branch.

## Durable identities

Living specs merge by requirement ID, keeping criterion IDs. Titles can change
without changing identity. `atipspec ids` gives each delivery a short random
prefix no ID visible in the checkout or the team's refs uses, so parallel
branches do not collide; the numbered IDs of legacy deliveries, allocated
above the maximum found in living, active and archived artifacts, stay valid.
Three-way comparison detects concurrent edits to the same requirement or
criterion ownership collisions, and `check` reports duplicate IDs. Every
requirement and acceptance criterion receives a stable ID from the start.

## Operational limits

Contract rules check paths, patterns, dependencies and required commands; they
do not prove architectural correctness. Test mappings and proof pointers need
semantic review. Git excludes ignored files from source fingerprints, so keep
build inputs and lockfiles tracked and reproduce the execution environment.
Reports are indexes and summaries of the evidence, not certifications.
Archived reports describe historical acceptance. `merge-check` compares the
whole code tree, so bringing the target branch into a delivered branch, or any
later fix, reopens the delivery: revert the archive commit, then verify,
review, accept and deliver again. Bring in the target branch with a merge
before the final verification; one delivery per branch keeps that cheap. The
receipt is a declaration in the branch: an edit to its `code_tree` shows in the
pull request's diff. Pilots report actual sourced
observations with sample sizes and limitations; they do not invent ROI.

## Accepted architectural limits

Four limits are part of the design, not defects waiting for a fix. AtipSpec
does not work around them: it labels what they leave unproven, so nothing is
presented as more certain than it is. Records use four labels:

| Label | Meaning |
|---|---|
| confirmed | Stated by its source: a declaration, a manifest, the file system, a Python import that resolves to a file, a token count the client reports. |
| inferred | Deduced from a pattern: a call resolved by name, a JS/TS import or call, a repeated prompt, a file attributed to the open task. Served as optional context, never as an instruction. |
| observed | Seen on this machine without proof of who produced it: a hook event, a session, a decision in the client's permission prompt, a test report read from disk (a task it supports is `reported`). |
| unknown | Not seen, or one of several files that an import could name. Unknown is never shown as zero, as passed or as absent. |

### One machine; knowledge travels through Git

Tasks, sessions, turns, approvals and the index live in two local SQLite
databases, and no other machine sees them: there is no lock, reservation or
approval shared between machines. Knowledge is shared by committing it
(`atipspec workspace share` publishes the team configuration in the knowledge
repository); a teammate sees it after pulling and indexing.

- Two people can change the same files at the same time. The collision shows
  in Git, not in AtipSpec, and an approval given on one machine does not
  exist on another.
- A repository absent from this checkout is reported as not verified, never
  as compatible.
- Agree who works on what through your tickets and branches.

### Protected integration belongs to CI and the repository

A person's decision is enforced inside the client's hooks: a CRITICAL action,
or HIGH work at finish, waits there. Outside the hooks (a shell or a client
without them, a direct `git push`) AtipSpec stops nothing.

- A `completed` task does not prove that the integration was reviewed.
- Protect the target branch with required reviews and required CI checks.
- A decision record names the channel it came through, such as "client
  permission prompt" (observed); it does not authenticate the person.
- Access control is recognised by text patterns, and downloaded code by what
  one shell line says. A check disabled in an unusual way, or a script that
  downloads and runs something by itself, is not seen: review still matters.
- Reading commands prevents accidents and common injected instructions. It is
  not isolation: the client's sandbox is for that.
- `atipspec hook` is how a client reports what happened, an approval in its
  chat included. An agent that writes `atipspec hook` on a command line is
  stopped, but one that starts it from inside a program of its own cannot be
  told from the client: both descend from the same process.
- Access rules written in the language of another program (nginx, XML such as
  Spring Security, Firestore or other policy languages) are not analysed: in a
  path that names access control any change of them asks, elsewhere none does.
- What a command deletes, deploys or sends is known for the usual programs; others are
  uncertain edits. A secret read without naming it, or a command that is encoded, is not seen.
  The [CLI reference](reference/cli.md) lists these limits.
- A program that leaves another one running without saying so on its line is not
  known to go on: what it changes after its end is taken as done by a person. What
  changes while a known one runs goes to a task or to the next `finish`.

### JS/TS and Python relations can be inferred

A Python import that resolves to a file, read from the syntax tree, is
confirmed. A Python call resolved by name is inferred, and so is every JS/TS
relation: imports, declarations and calls are read by pattern (calls only
through an import or a declaration in the same file). Reflection, dependency
injection and calls through other languages are not seen: those relations are
unknown.

Which file an import names is worked out once, when the index is written, and
every answer uses that link: `search`, `impact`, the risk of a change and the
explorer. It is a file of the project, a library, or not known. Between two
files AtipSpec does not choose, and a name that is put together while the
program runs is not known: then it keeps which files it could be. The
[CLI reference](reference/cli.md#what-an-import-names) says what it follows.

- `atipspec graph` and `atipspec impact` give every edge its `evidence`.
  Treat an inferred edge as a lead to check, and a missing edge as unknown,
  not as independence.
- Impact can miss a dependent, or name one that does not depend on the
  change.
- Line ranges of JS/TS declarations are judged by indentation, and class methods
  are not symbols there.
- `search` and `impact` add `by name` indexed files that write a name, so a use that
  no link has is listed but not proven; a file with a definition of the
  same name of its own can be left out. Of a JavaScript or TypeScript module they
  do not: only who takes the name by an import uses it, and a word is another thing. Names built at run time,
  renames by assignment and files that are not indexed or not read are not seen
  (the CLI reference lists them).

### JUnit reports without cryptographic provenance

AtipSpec reads JUnit XML and binds it to the snapshot by digest. It cannot
prove which process wrote the file, or that the tests ran.

- A task whose tests come from a report is `reported`, not an execution
  AtipSpec observed. A report written by hand, or by the agent, is read like
  one a test runner wrote.
- Freshness uses the run time the report states, otherwise the file's
  modification time; both come from the file, and `touch` changes the second.
  A report without a run time that is identical to one used before the latest
  change is UNKNOWN.
- For anything that gates integration, run the tests in protected CI.
