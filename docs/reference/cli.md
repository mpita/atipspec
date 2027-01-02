# CLI reference

Guided delivery commands run from anywhere inside the project. AtipSpec finds the root by
looking for `.atipspec/config.yaml`. Guided commands except `init` validate that file (see
[configuration](configuration.md)). Errors print `AtipSpec:
error: ...` and exit 1 (see [exit codes](#exit-codes)). The state of a
delivery is derived: `status` and `check` compute it from the files and git on
every run. What the CLI records, it writes as files in the repository:
approval records, `progress.json`, evidence, `review-rounds.json`, the runner's
`run.json` and the archive's receipt (see [artifacts](artifacts.md)).

**Who runs what.** In the guided conversation the assistant runs the commands;
you approve in the conversation, and the assistant records your decision with
`accept` (see [three human decisions](../flow/guided.md#three-human-decisions)).
Each section says when a command is the human's or CI's. `atipspec <command>
--help` prints the options.

## Project

### `atipspec help`

```text
atipspec help [--all]
```

`atipspec --help` lists the daily commands. `--all` lists every command, grouped. Each one keeps
its own `--help`.

**Without a task ID.** `task show`, `checkpoint`, `resume` and `finish` take the task of the
client session that runs them (`CLAUDE_CODE_SESSION_ID`, `CODEX_THREAD_ID`); outside one, the
only task that fits: open and not paused for `checkpoint` and `finish`; for `resume`, paused, or
any open one when none is paused. `task show` also takes a paused one and, with nothing open, the
latest. With none or several they choose nothing and list up to five with the command for each,
keeping the options you gave, and they never take the task of another session on their own: only
`resume`, in a session that has none, goes on with the one that stopped if there is just one. One that was interrupted
in a session that is still there is listed, not taken.

Where `resume` goes on: `--session` always wins (without an ID it also picks the task that
session holds); else, with or without an ID, the client session that runs it, when `--client`
names that client or is absent. From a terminal, a resume without ID stays in the session that
held the task, unless `--client` names another one. Approvals stand only in the session that
asked for them.

Without an ID, a session that holds several open tasks gets the one it is working on for
`task show`, `checkpoint` and `finish`. `resume ID` without `--session` does not take a task that
another live session is working on from a client session AtipSpec has seen: it prints the line
with `--session` that takes it on purpose. Suggested commands keep your `--root`, and the goal of
each task is on a comment line of its own.

`begin` does not read those variables: without `--session` it opens a session of its own. An
agent without hooks passes `--client` and `--session` to it, or gives the task ID later.

### `atipspec workspace`

```text
atipspec workspace [--root DIR] discover
atipspec workspace init [--shared DIR]
atipspec workspace locate ID PATH
atipspec workspace share
atipspec workspace restore [COPY] [--json]
atipspec workspace register ID PATH [--team TEAM] [--depends ID] [--partial] [--knowledge] [--json]
atipspec workspace remember [JSON_FILE|-]
atipspec workspace index [--rebuild]
atipspec workspace status [--json]
atipspec workspace search QUERY [--limit N] [--history]
atipspec workspace graph ID [--direction in|out|both] [--depth D] [--limit N] [--relation TYPE] [--history]
atipspec workspace context GOAL [--ref ID] [--depth D] [--budget N] [--independent] [--restart] [--goal-changed] [--history]
atipspec workspace task GOAL [--file FILE] [--factor FACTOR] [--action ACTION] [--budget N] [--depth D] [--role ROLE] [--client CLIENT]
atipspec workspace begin GOAL --file FILE [--criterion TEST_ID] [--session ID] [--factor FACTOR] [--client CLIENT] [--budget N] [--depth D]
atipspec workspace finish [EXECUTION] [--report JUNIT] [--checked HOW [--evidence FILE] | --unchecked]
atipspec workspace verify [--report JUNIT]
atipspec workspace evidence SHA256
atipspec workspace handoff GOAL [--state JSON_FILE|-] [--file FILE] [--action ACTION] [--factor FACTOR] [--budget N] [--depth D]
atipspec workspace resume [TASK_ID|SHA256] [--client CLIENT] [--session ID] [--reconcile]
atipspec workspace provider claude|codex
atipspec workspace mcp
atipspec workspace events [--after SEQ]
atipspec workspace dashboard [--port PORT]
```

**Breaking for scripts:** `atipspec workspace status` now prints a summary (at most 1,500
characters), in a terminal and through a pipe. Add `--json` for the whole record, with every task
(recent events and sessions stay bounded). Up to now a pipe printed JSON.

**Breaking for scripts:** `status`, `doctor`, `approvals`, `agents`, `index`, `sync`, `begin`, `checkpoint`, `resume`,
`connect`, `disconnect`, `workspace register` and every `task` command now answer in a few lines, in a terminal and
through a pipe: what happened, what is missing and the next step. Add `--json` for the same record as before (`status`
takes `--format json`). `verify` without a delivery does the same now. The rest of the `workspace` group keeps printing JSON, and so do `graph`, `context`
and `review` without `--task`.

Run from the workspace root or put `--root` before the operation. Only discovery and
initialization work without a manifest. Discovery suggests boundaries. Initialization adds
`.atipspec/workspace.json` and local ignore entries without changing guided approvals. Keep the
manifest, memory and contracts in Git. Give repositories permanent IDs and relative paths
inside this root. Register the knowledge repository first if separate. Repeat team and
dependency flags as needed. An absent checkout retains its declared relationships. Mark partial
coverage explicitly.

Shared and local settings are separate. `workspace.json` holds what the team shares: repository
IDs, dependencies, teams, the knowledge repository, rules, budgets and the usual relative layout.
`.atipspec/local.json` holds what belongs to one machine and is never versioned (it is in
`.atipspec/.gitignore`): `paths` says where a repository lives here when your folders differ,
and `preferences` may lower `tokens`, `retention`, `idle_seconds` and `budgets`. A preference
above the team value is not applied and `doctor` warns. Rules belong to the team only. In a
multi-repository workspace whose root is not in Git, `share` publishes the team configuration as
`.atipspec/workspace.shared.json` in the knowledge repository (the root `workspace.json` is kept
as `workspace.json.before-share`); a second developer clones the knowledge repository and the
services they need in any layout, runs `init --shared DIR` with the knowledge checkout, and
`locate ID PATH` for each repository whose folder differs. Repositories not cloned are absent,
not missing.

Pass one JSON object per entity to `remember`. Updating the same ID replaces its definition
under `.atipspec/memory/` in the knowledge repository; Git keeps the history. These examples
assume registered `api` and `web` repositories.

```json
{"id":"access","kind":"requirement","scope":"workspace","state":"current","text":"Display permissions","links":[{"type":"decided-by","to":"mem:display"}]}
```

```json
{"id":"display","kind":"decision","scope":"organization","state":"current","text":"Show names","reason":"Make permissions readable","links":[{"type":"specifies","to":"mem:list"}]}
```

```json
{"id":"list","kind":"contract","scope":"repo:api","state":"current","text":"List permissions","provider":"api","exports":{"list":"string[]"},"requires":{"web":{"list":"string[]"}},"source":"schema.json"}
```

```json
{"id":"guard","kind":"policy","scope":"organization","state":"current","text":"Protect exports","rules":[{"action":"export","level":"FORBIDDEN"},{"path":"infra/**","level":"HIGH"}]}
```

Run by an assistant, `remember` does not change or retire a policy or a constraint that is `current`: it is told to write that file
with its editor, and the person is asked before.

Use `current`, `proposed`, `discarded`, `superseded`, `observed` or `inferred` (deduced, served
only as optional context). Kinds include product, domain, component, behavior, requirement,
specification, business_rule, acceptance_criterion, risk, decision, architecture, constraint,
policy, contract, dependency and evidence. To flag disagreement, give two current definitions the
same `claim` key. The optional contract source is provider-relative: either a JSON map of
operation to signature, or an OpenAPI 3.0 or 3.1 document in JSON or YAML (YAML needs the optional
`uv tool install "atipspec[openapi]==1.0.1"`, read with the safe loader). From OpenAPI, each operation is
keyed by `operationId` (or `METHOD /path`) and its signature covers method, path, parameters,
request body and responses; local `$ref` are resolved. With `"exports": {}` the document is the
declaration. A document is recognized by the `openapi` or `swagger` version at its top level,
wherever it is in the file. Swagger 2.0, references to other files or URLs, YAML without PyYAML, callbacks,
webhooks and response links are not read, and schemas nested deeper than six levels are compared
only down to that depth; all appear as limits ("OpenAPI coverage incomplete", "Not verified"),
and the contract is then never reported as compatible. Operations become graph nodes the
document provides. Differences and unmet consumer requirements appear as issues. Guided Markdown is observed independently of its approval gate.
Search includes history only on request.

**Storage.** Two local SQLite databases, both ignored by Git. `.atipspec/index.db` is derived:
files, graph, search and cache. Delete or rebuild it at any time. It is read again by itself, once, when a version reads files in
another way, the version of Python changes or the reader of YAML is installed; a version that changes nothing of that reads
nothing again. A project of more than 1,000 files is read in short turns, and other sessions work between two of them.
`.atipspec/state.db` is operational: tasks, sessions, turns, events, reservations, approvals, what a command found before it
ran, and the registry of sealed records. A rebuild never touches it. Sealed checkpoints, executions and evidence live under
`.atipspec/state/records/`, and each one says which version made it. For a damaged index, close clients and run
`atipspec index --rebuild`; a page of `monitor --web` that is open says so too. Only the index files are set aside under
`.atipspec/tmp/`. A damaged `state.db` is never moved automatically.

`restore` lists the copies of `state.db` that were made before a version changed its form, or puts one back. Anybody
can list them; only a person at a terminal puts one back, and what is there now is copied first. See [compatibility](compatibility.md#copies).

Python uses AST extraction. JS/TS patterns and calls are approximate. Other languages have file
coverage. Files above 1 MB are hashed without parsing. A file that cannot be analysed, a document that
cannot be read or a repository that is not here only matters to a task that changes it or depends on it; then you can accept it. Graph IDs include `repo:api`,
`dir:api:src`, `file:api:src/users.py#Users.list` and `mem:access`. Use incoming edges for
impact. Depth is 1–8, up to 300 edges. Cycles cover the returned subgraph only.

Context sorts sources into mandatory, directly relevant, optional and historical. When the constraints and policies in force do
not fit whole, each one is given by how it begins, and those that still do not fit are counted: the work goes on and the
assistant is told where to read them. When not even one fits, or the
repository that has them is absent or partial, as in a sparse checkout, none is given and your assistant can do nothing, not even read: raise `tokens`, or bring the whole repository. With a `--budget` of your own you get them whole or nothing. The
budget estimates the text payload at three UTF-8 bytes per token. Set `tokens` in the manifest
or reduce it per request. Recommendations are CONTINUE, ISOLATE_RESEARCH, DELEGATE, CHECKPOINT
or FRESH_CONTEXT; they are suggestions. Through hooks, a session receives an entry once, and again after its client compacts
or clears the conversation. A very long one comes with the request only by how it begins, with the name of its file, and whole with the first edit of the work that it is about. Roles are optional. A task combines explicit factors, scoped paths and the strictest
applicable rules. LOW runs autonomously, MODERATE runs with its tests, HIGH
prepares the change and waits for a person before it is integrated or before the sensitive
operation, CRITICAL waits for a person before the sensitive action, and FORBIDDEN blocks.

**Risk.** A folder name alone asks nobody. A file under a path such as `auth/`, `permissions/` or
`security/` is HIGH only when it is code or configuration and its old or new content deals with
access control, other code uses it, or its content cannot be read. In any other file, removing or
changing an access check, or adding something that opens access, is HIGH as well. Documents,
styles and tests do not count by their path (weakened tests have their own check). Migrations,
SQL, infrastructure, dependencies, credentials, workspace rules, client configuration, `AGENTS.md`
and `CLAUDE.md` count by their kind. The signs are text patterns: they can miss a check written in
an unusual way, and they are evaluated again with the final content at `finish`. A shell line that
downloads code and runs it, in any form, is CRITICAL (`remote-code`); downloading alone is not.
Work a person rejected, or that waits for a decision, keeps its files reserved while it is paused.
Whoever goes on from other paused, unverified work is compared with the content before that work. The same
holds for what changed outside the files of a task, or that nobody knows who changed, also after
`resume --reconcile`, until a task that completes, or a person, answers for it. A workspace configuration that a command
changed is asked in the next work too, until a person accepts it.

**Whose a change is.** Work is compared with the last content that somebody answered for: what a completed task or a person
left, or what Git brought from others. What a `git pull` or a merge of a remote branch brings belongs to nobody here: it stops
no task and counts against none. A test or an access check weakened here stays compared with what there was before, although its
task is paused or cancelled, the change is committed or a formatter rewrites the file. The merge of a branch made in this clone
counts as work done here. A commit is somebody else's when a branch of a remote has it and this clone did not make it, for
tests, checks and specifications alike. In a file that both changed, only your part counts as yours when it comes after theirs
(`git pull --rebase`, or a change made after the pull). When a merge joins the two, all of it counts as yours and a person is
asked, also when the weaker part is theirs. A folder registered inside a bigger repository follows the history of that one.
These count as yours, and a person is asked: a commit of others brought by `git cherry-pick`, `git merge --squash`, `git pull`
of an address or `gh pr checkout`. What a person accepted in a task is not asked again in another one that was open then, while
it is the same and that one did not write it; it lets no action run. When a task that has changed nothing yet moves to another
branch, it starts from what that branch has. When what blocks a task comes from earlier work that nobody verified, the message
names that task. If the record of what there was when a task started is lost, the message gives the way out: `atipspec task
cancel ID`.

Only code counts: comments, docstrings, formatting, the order of imports, class names and styles do
not, and neither does an access check that moves whole to another file of the task or that only refuses
more. Pages and components are judged as any other file, whatever their folder: the server decides
who may do what. Templates and pages that run on the server count as code. An approval covers the content the person saw: when a file that needs a decision
changes after it, `finish` asks again. Work that
started before an update of AtipSpec cannot be compared, so it asks and says so.

**What a command does.** A line that writes a file is an edit, also through an output option such
as `curl -o`, `pytest --junitxml` or `eslint --fix`; writing to `.atipspec/tmp/` or `/dev/null` is not.
What `sh -c`, `eval`, `timeout`, `sudo` or `ssh` runs is classified too, and so is the `command` of any
other tool. Discarding uncommitted work (`git checkout .`, `git restore`, `git stash drop`) is a
deletion; `git checkout release/1.x` is not, unless a file has that name, and neither is `rm` of
something in `.atipspec/tmp/`, of one named file of the temporary folder or of anything in the folder that Claude Code gives each session for its files (`scratchpad_dir`; Codex does not say which is its own). Neither is what a build
makes again (`dist`, `node_modules`, `__pycache__`…) while Git ignores it. In `dist`, `build`, `out`, `target`, `coverage`,
`htmlcov`, `bin`, `obj` and `_build` it asks when it finds something that a person seems to have left: a database, a dump
or a copy, also compressed, an office document or a PDF, a key or an `.env`, another Git checkout, a folder named `local`, or a `.md` or
`.txt` that no known tool writes. It also asks when a second is not enough to look. What is the same as a file that Git keeps
does not count. In the first level of `bin` a script counts too: what starts with `#!` or ends in `.sh`, `.bash`, `.zsh`, `.fish`, `.py`, `.rb`, `.pl`, `.ps1`, `.js`, `.mjs`, `.ts`, `.bat`, `.cmd`, `.php`, `.lua` or `.sql`. Certificates and key stores, `id_rsa`, notebooks (`.ipynb`), `.psd` and `.blend` count anywhere. Nothing else is recognised: an image, or a script elsewhere, is deleted without a question.
The text of a here-document
is data only when a command that just keeps or shows text reads it, and nothing runs it later on the line; the
message of `git` and `gh` is data too. Sending a file elsewhere asks, also inside an address or as a copy
(`scp`, `aws s3 cp`, `| ssh`); sending data to this machine does not, unless the line sets a proxy (`http_proxy=…`). A line that cannot be read asks when it names something grave.
Running a file that an earlier command of the session downloaded (`curl`, `wget`, `scp`, `aws s3 cp`, `gsutil cp`…) or unpacked from a download asks too, and so does starting
another coding client. A new folder that came out of an archive counts whole, also after it is moved, except a
script that the agent writes in it and runs by its name. A download that failed is forgotten only when its line said where the file was going and nothing is there. Protected files are recognised whatever their case, and through wildcards, braces and
variables. When a command that was not expected to write changed files and no task was open, those
changes get their own task when it ends, or at the end of the response or the session; the notice says
that they changed meanwhile, not who made them. A command that goes on after its call (the background option of the client,
`&`, `nohup`, `setsid`, `disown`, `docker … -d`), or whose end was never reported, is followed until a day passes with no sign of
its session: what it changes, `workspace.json` included, goes to a task or to the next `finish`, in any session or client. Once a
`finish` completes, or a person cancels the task, that content is the new start. A branch switched before the task has changed any file
is where its work goes on. Later, so is a new branch that a command of the task creates from the same
commit without changing anything else (`git switch -c`), unless it is named like a shared one (`main`,
`release/…`) or like a branch that a remote has. Any other switch stops the next
edit, never a read: the message carries the `atipspec resume … --reconcile` line that the person runs
in their terminal after reviewing the change. A task declares up
to 100 files, and up to 5000 that its commands changed can be verified.

**How a command is read.** The usual commands are in a table. Of the rest (a shell, an interpreter, `ssh`, a program that
is not in the table) AtipSpec does not work out what they do: they are an uncertain edit, and when the text they are given
names something grave, such as `rm` or `terraform apply`, a person decides. The code given to an interpreter counts only when it runs
commands (`os.system`, `child_process`…), deletes files, sends data elsewhere or names a file with credentials. It also counts when the
interpreter is started in another way: with other options before the code (`python3 -O -c …`, `node -r m -e …`, `bash +e -c …`), with the
code glued to its option (`python3 -c"…"`), given to a module (`python3 -m timeit …`) or through a program that starts it
(`uv run -- python -c …`, `flock x python3 -c …`). A `#` is a comment for sure at the start of a line or after a space or a tab. Anywhere
else, and within a `${…}`, a `((…))` or a pattern in parentheses that is still open, or after `=~`, it may be no comment for a shell: the
line is judged both ways, and the worst one counts.

| What happens | When |
| --- | --- |
| It is refused | A command would read a file with credentials (`cat .env`, `cp .env x`, `python3 tool.py .env`), code that names one also uses the network, or the line would record a decision that belongs to a person, also when it is divided among several commands (`alias a=atipspec; a approve`) |
| A person is asked | It deletes, discards uncommitted work, deploys, migrates, publishes, integrates (`git push`, `git pull`, `git fetch` of an address or into a branch or a reference of yours), moves a branch by force (`git branch -f`), writes or deletes inside `.git/` without Git (to read there asks nobody), changes where a remote is (`git config remote.origin.url …`), sends files or variables elsewhere, needs more privileges, runs what was downloaded, starts another coding client or changes the files that govern AtipSpec. Also when the code of a script, or a text that `echo` writes to a file, names a file with credentials: the question says `Why: names a file with credentials` |
| It goes on | It reads, tests, builds, installs dependencies or edits the files of the project |

`echo .env >> .gitignore` asks too. Code that only opens the file for a library (`load_dotenv(…)`, `dotenv_values(…)`, `config(…)`, `verify=`,
`cert=`) and uses the network asks, and is not refused. These ask nobody: `git fetch origin feature/login`, to format or list a file that was just
downloaded (`python3 -m json.tool`, `python3 -m zipfile -l`, `npx prettier --write`) and to copy `.claude` to the temporary folder. To delete
a specification with `rm` or `git rm` is one question.

**What is not seen.** This avoids accidents. It is not a security boundary, and these commands ask nobody:

- A secret that the line does not name: `grep -r PASSWORD .`, `tar czf - .`, `docker compose config`, a library that
  loads `.env` by itself, or a name put together piece by piece. Nor a command that prints one: `gh auth token`,
  `kubectl get secret -o yaml`, `cat ~/.config/gh/hosts.yml`.
- A tool, or an order of a tool, that is not in the table: `redis-cli FLUSHALL`, `rclone copy`, `argocd app sync`,
  `mvn deploy`, `gradle publish`, `gem push`, `yarn npm publish`, `docker compose push`, `npm unpublish`,
  `aws ec2 terminate-instances`, `gh api -X DELETE`, `ssh` to another machine, `mail`, `kill`, `reboot`, `psql < file.sql`…
- What a script of the project or an installed package does: `bash deploy.sh`, `npm exec`, `pip install` of an address. Nor the
  code given to an interpreter through one of them (`bundle exec ruby -e …`), or what a module of Python brings and runs.
- A page of specification written by a script that also hides its commit. `git reflog expire`, `git reflog delete`, `git
  update-ref refs/remotes/…`, `GIT_REFLOG_ACTION=` (also with `export` or `declare`), `core.logAllRefUpdates`, a write inside
  `.git/` (also with `git log --output=`) and `git config` when it writes where a remote is or what is pushed to it, `url.….insteadOf`,
  `push.default`, `branch.NAME.remote` or `branch.NAME.pushRemote`, also to take it away, do ask when the line names them. So do
  `git config -e`, one of those settings given with `-c` to a fetch or through an alias made on the same line, and an option of `git`
  itself that AtipSpec does not know.
- A setting of Git whose name the line does not say whole (`git config "$K" …`), one given through `GIT_CONFIG_COUNT`, or the editor
  of Git that another command of the line sets (`export EDITOR=…`).
- A shell that is told not to read comments (`shopt -u interactive_comments`), and any other way to write one that is not known
  here: the reading of a line is not a shell.
- A script, or a process in the background, that forges Git's local history: a test weakened in it can pass as somebody else's
  change. The same for what comes back from the remote as a commit that this clone did not make: your own pull request
  integrated by squash or rebase, or what you push from another worktree that is gone.
- Work lost without a deletion: `mv`, `truncate`, `: > file`. Git shows it if it was committed.
- A command that is encoded, or built by another one, on the same line. The same for a decision that is hidden on purpose: `app?ove`,
  `${X#x}`, an encoded text, or a script written in one call and run in another.

`tests/shell_lines/` in the repository has the lists of commands with what is expected of each one. If you need more, turn on the
sandbox of your client: see [Files with secrets and the sandbox](../limits.md#sandbox).

**Lifecycle.** A session is one client conversation. A turn is one prompt and its response. A
prompt never creates a task: the first edit of a session without an open task does, from that
turn's objective. Later prompts are turns of the same task. One sent while the client is still
working waits as its own turn. The end of a response leaves the task `implemented` (changes, not
verified) or `waiting_input`; it never completes it. The first time that it leaves changes without a check, the hook asks the
assistant to go on and check them; the person is told only if it did not. Nothing is said when the response ends with a question
for them. Task states are `created`, `ready`,
`in_progress`, `waiting_input`, `waiting_approval`, `blocked`, `implemented`,
`verification_pending`, `verified`, `completed`, `failed`, `interrupted` and `cancelled`. Only
`finish` completes a task, and only when every mandatory check passes or a person accepted it. ACCEPTED, SKIPPED and
UNKNOWN never count as passed.

Begin records a scoped edit baseline. Finish checks the indexed delta, scope, dependencies,
contracts, test strength per test, report freshness and current policy. From MODERATE on, changed code or
dependencies require a JUnit report newer than the last change, and so do named criteria: see [when a test is
needed](../quality/tests.md#needed) and [what a change alters](#what-a-change-alters). With risk, the report comes first and then the person decides, once. Without one, only a
person can accept that it ends, with [`approve --no-tests`](#atipspec-approve). A command with uncertain effects
counts when it ends: if it changed files that a program runs, the change is MODERATE while they
stay changed; if it changed nothing, or only text, it adds nothing. A report with failed tests
keeps the task open until a newer report at the same path, or one where those cases pass,
replaces it: neither leaving it out nor a person's approval does. A CRITICAL action, HIGH work
at finish, and a finish whose tests stop expecting an existing value the objective does not
mention wait in `waiting_approval` for a person's decision. Evidence binds the snapshot and
imported results by digest without authenticating their provenance. Handoff accepts lists named
`scope`, `completed`, `pending`, `criteria`, `decisions`, `discarded`, `risks` and `evidence`.
Resume takes an open task ID or a checkpoint. Changes inside the task's scope or to the
decisions and contracts it relied on stop the resumption until you review them and pass
`--reconcile`. An approval never passes to another session; the same session keeps its own.

The stdio MCP server exposes these tools, each with a declared effect (`read` or `state`). XML
reports must be under `.atipspec/tmp/`. The default event retention is 1,000. In
`.atipspec/workspace.json` set `retention`, `idle_seconds`, per-task `budgets` and `approvals`
([when a person decides](configuration.md#atipspecworkspacejson)). Estimated
context and provider-reported usage are recorded separately. Unknown usage stays null.

`status search graph context task begin finish evidence resume tasks show agents review checkpoint`

```json
{"retention":1000,"idle_seconds":120,"budgets":{"tools":40,"retries":3,"seconds":900,"delegations":2,"estimated_tokens":8000,"tokens":12000,"cost":2.5}}
```

### `atipspec doctor`

```text
atipspec doctor [--root DIR] [--probe] [--json]
```

One line per area that needs attention (WARN, ERROR, NOT_CONFIGURED, UNAVAILABLE, UNSUPPORTED or UNKNOWN), errors first,
and one line that names the ones that are OK: environment, dependencies, workspace, configuration, permissions,
providers, SQLite, index, FTS, knowledge, repositories, memory, agents, and whether the files that `init` wrote are of this version. `--json` adds the detail of each one and the
known limitations.
A healthy workspace
can have no clients. The cli line says whether the `atipspec` on PATH is the installation in use;
another one on PATH (an older version) is a warning. Exit 1 only when mandatory policy or storage
is unusable.

### `atipspec connect`

```text
atipspec connect claude|codex [--root DIR] [--project] [--dry-run | --check | --disconnect] [--probe] [--json]
```

`init` covers daily work. `connect` adds the same hooks, block and skill for one client, plus the
project MCP server: run it only if you want MCP. `disconnect` removes what either wrote and keeps
what you added or edited, listing it under `kept`. In a guided project (`.atipspec/config.yaml`),
and for a client known to have no hooks (older than supported, Windows, or disabled), `connect`
writes a neutral block that relies on the MCP tools and does not install the `atipspec-work` skill.
Without `--probe` the version is not verified and the daily block and skill are written.

Preview, check, install or remove the project integration. The project is the only target.
Preview before writing. A conflict cancels the group of edits. Only the explicit probe runs the
client version command. Without a verified version, install instructions and MCP alone. Hooks
installed by earlier versions are upgraded in place. Claude Code receives SessionStart,
UserPromptSubmit, PreToolUse, PostToolUse, Stop, Interrupt and SessionEnd; Codex also receives
PostModelRequest, which carries token usage, and runs SessionEnd and Interrupt with a 3-second
limit. Approve the project MCP server and hooks in each client.

What each client lets AtipSpec do, as verified for this release (`doctor` reports the live state):

| Capability | Claude Code | Codex |
|---|---|---|
| Hooks (with `--probe` and a supported version) | yes | yes, from the version `doctor` names |
| Person decides in the client's own prompt | yes, in the default, acceptEdits, plan and auto permission modes | only to approve, in the default mode, through the rules `connect` installs (experimental) |
| Person decides about the work by answering in the chat | yes, when it writes who sent each message (seen in 2.1.358) | yes, in a session of the person; it does not say who wrote |
| Decisions when prompts are bypassed (`bypassPermissions`, `dontAsk`, `claude -p`, Agent SDK) | CLI only | CLI only |
| Token usage | not reported | reported (PostModelRequest) |
| Cost, subagents | not reported | not reported |
| Session end and interrupt hooks | not time-limited by AtipSpec | 3-second limit |

The client reports that a call ran, not who allowed it: a decision taken in the client's prompt
is recorded as "client permission prompt", never as a confirmed identity. A permission hook or
callback the client is configured with can answer that prompt; AtipSpec cannot tell.

Codex asks through `.codex/rules/atipspec.rules`, which `connect codex` installs together with the
hooks and `disconnect codex` removes. Rules are an experimental feature of Codex: it reads them
only in a trusted project and when it starts, so start a new session after connecting. If the file
is missing, was edited or is newer than the session, or the permission mode is not the default one,
the hook denies the command and the person approves in a terminal.

The files connect writes name no path of this machine, so a team can commit them: hooks run
`atipspec hook CLIENT` and the MCP server `atipspec workspace mcp`, and both find the workspace
from the directory the client runs them in. They name `atipspec` when the one on PATH is this
installation; otherwise they name this installation's absolute path, connect says so, and those
files should stay out of version control. PreToolUse fails closed in both clients if the hook
cannot run (`onFailure: block`; Codex from 0.173.0). The block, the skill and the rule carry the version that wrote them and a
mark of their content: any clone knows whether somebody edited one. The next `init` or `connect` updates those nobody edited,
keeps the others, and leaves alone what a later version wrote.

### `atipspec disconnect`

```text
atipspec disconnect claude|codex [--root DIR] [--dry-run] [--json]
```

Remove exactly what connect or init added, using the local receipt or, in a clone without one, the marks of what AtipSpec wrote. From a file edited afterwards
only what AtipSpec writes is removed; what you edited of it stays and is listed under `kept`, or as
a conflict when the two cannot be told apart. In a clone nothing says who asked Claude Code not to read files with secrets: those rules stay, and it says so. If you deleted the whole block it is a conflict and nothing is removed: run `atipspec init` (in a guided project, `atipspec connect` with that client) to put it back, then disconnect. Hooks deny an agent that tries to run this command or to edit the client's hook files from a shell.

### `atipspec hook`

```text
atipspec hook claude|codex [--root DIR]
```

The generated configuration sends JSON on stdin. Each tool call is classified by a declared
effect table; shell commands are split as the shell does, with their quotes and substitutions,
and every part is classified: a command is a read only when all of them are known reads. Unknown
tools count as edits with uncertain effects. Tools with a file path work inside the workspace
only; the exception is reading the long outputs Claude Code saves for that same session. The
adapter can deny recognized tool calls. Keep native permissions and CI enabled.

When a session starts, the hook adds a project map of at most 1500 characters after the mandatory
context and the open tasks. If the files of the project are of an earlier or a later version, it says so once in the session, for the assistant to
tell you. The map has: main folders, declared entry points, how tests run and the `search`
and `impact` commands. It holds names from the index only, never file content, and is not repeated
on each prompt.

When the client compacts the conversation, the rules in force are told again, with the open work: what was asked, what was agreed,
what changed and the next step.

With each request, also when there is work open, the hook adds up to 8 recorded things that share words with all of it: decisions,
rules, contracts and specifications that the session was not told. They are found by their words and not by their meaning: one may be
about something else, and what is written in another language than the request may be missing. A draft is given as what it is, “Nobody
accepted it”. The specification that is accepted comes beside it when the request is about that one too. The same goes for [what was decided](artifacts.md#decisions). A page of `.atipspec/decisions/`
is said to have no yes of a person on record, unless one accepted that text on this machine or, with guided delivery, it was accepted with the
[contract](../flow/contract.md) and is as it was then. What a hook
adds to the conversation is cut at 9900 characters in Claude Code and at 9900 bytes in Codex, because they cut longer texts.

A prompt is a turn of the session's task, not a new task. The same turn ID with the same text is
one submission; Claude Code gives a prompt that waits the ID of the running response, so the ID
alone does not decide. Without a client turn ID, the same prompt again within 10 seconds is the
same submission, recorded as an inferred duplicate. After a turn that finished the work (Stop)
or a checkpoint, a new request whose first edit touches only files with no known relation to the
task (no shared file, import, call, declared link, repository dependency or contract) starts its
own task; anything related stays in the same task as a clarification. The split is recorded as
inferred.

### `atipspec sync`

```text
atipspec sync [--root DIR] [--rebuild] [--json]
```

Refresh local files and memory. This command never contacts a remote.

### `atipspec index`

```text
atipspec index [--root DIR] [--rebuild] [--json]
```

Alias of sync. Rebuild regenerates the derived index; tasks, approvals and evidence are kept.

### `atipspec search`

```text
atipspec search QUERY [--root DIR] [--limit N] [--history] [--json]
```

Find current and observed nodes. Request history explicitly for retired decisions. What only a draft
of a specification says is given as that, with the state `proposed`. The answer, at
most 1500 characters, gives each definition of that exact name as `path:first-last` line with the
files and lines that use it, then a few other matches. A use that a link of the index has is given as it is.
In JavaScript and TypeScript an import decides, and a word is no use: [below](#who-takes-it) it says how. Of anything
else, other indexed files that write the name as a word, comment lines aside, are listed as `by name`:
first those that import the file or a re-export of it (under the new name too, when it is exported
as another), then the rest. Not every one of them: for a function or class (not a method), a file that
defines the same name at its top level, or calls another definition of it, and imports neither the
file nor a re-export of it, is listed only if it writes `.name`. A Python name that a file also binds
another way (a parameter, an assignment, a nested `def` or `class`, `global`, two different imports)
is not taken for the import: the use is `by name`. A name defined several times keeps each definition's linked users apart.
When a definition is repeated in a file (overloads, a property and its setter), the line range is the
last one that runs and the others follow as `also at`. Under `Could use it, by what they import` are the
places whose import could be that file and nobody can know by reading. `used by: no mention in the indexed files`
is said only when it was looked for: no import is that file or could be it, and no other indexed file writes a name that it
defines, nor its own: with its extension (and its folder, when several have that name) or, of a module of Python, at the
start of a text or outside of code, with its folders (`apps.users.urls`). It also says when nothing matches and which
files could not be analysed, and it counts what it leaves out.

`--json` gives every hit with the earlier fields plus `path`, `line`, `end`, `also` when there is one
and, for definitions, `used_by`, whole, `could_use`, with the `path`, the `line` and what it `imports`
(`*` is what is known only while it runs), and `not_looked_for`, what can be said when there is none of them;
`workspace search` keeps printing JSON.

Over MCP, `search` and `graph` cut long `used_by`, `users`, `could_use`, `tests`, `tests_through`, `symbols`, `criteria`
and `decisions` lists: `..._more` counts what is left and `all` is the command that prints it, with the same `--depth`, `--limit`,
`--relation` and `--history`. The definitions of one `search` share 40 `used_by` entries.

Known limits of these uses:

- Only indexed files are read. Ignored, secret and hidden files, files over 1 MB or not UTF-8, prose
  (`.md`, `.rst`, `.txt`, `.adoc`), `.atipspec/` and repositories that are not here are not.
- A name built at run time (`getattr`, string concatenation, reflection) is not seen.
- A rename that happens by assignment (`alias = name`) or by JavaScript destructuring
  (`{name: other}`) is not followed: the line that does it is listed, the uses of the new name are not. A re-export is followed through
  `import` and `export` statements and `*`. A file with `exports` (CommonJS) that takes another one whole is
  taken to hand on what it writes on its own and does not define.
- Only definitions have users: functions, classes, tests, operations and JS/TS `const` declarations.
  A Python module constant or a JS class method is not one; search the text for it.
- `by name` can be another thing that happens to share the name.
- Each file that is listed `by name` is opened to say its line: a name that thousands of files write takes longer.

#### Who takes it, in JavaScript and TypeScript { #who-takes-it }

What a module defines is used only by who takes it with an import that reaches it, also through other files that hand
it on, however many they are: `export { Card } from "./Card"`, `export *`, with another name or as `default`. It is given as sure, with the line
where the file uses it. Who writes the same word and takes it from a library or from another file, or from nowhere, is not
listed. If nobody takes it, it says `no import takes it` or, of a file, `no file imports it`; of that file, what writes its
name with its extension is listed then, as the page that loads it. Who takes a whole file and does not write the name, as
`lazy(() => import("./page"))`, is under `Could use it`.

It stays as a hint, `by name`:

- when the import does not say what it takes (`import * as ui`, `import()` or `require()` with no names) and the file writes the name;
- when what the file takes has it inside, and the file writes `.name` or `const { name } = ...`: an object (`export const api = { load }`), what a
  function returns, or `Menu.Item = Item`. Also when a default is made of it, as `connect(state)(Card)`, and the file calls it by that name;
- when nobody can know what its import names, and it takes that name from there: a package that does not say where its source is, an alias
  that only a build tool knows, or a file that Git ignores;
- when the file takes it and also defines something with that name;
- when no import has to say it: a script with no `import` nor `export`, a `.d.ts`, what a module leaves in `window`, `globalThis` or `global`, and what
  the settings of what runs it name with its file (`handler: src/user.load`);
- when a `package.json` asks for a tool that imports by itself (Nuxt, `unplugin-auto-import`, `unplugin-vue-components`): who calls it, or writes it as a tag.

#### What an import names { #what-an-import-names }

It is worked out when the index is written. `search`, `impact`, `graph`, the risk of a change and the explorer
use what was stored then. When a file comes or goes, or one of the settings below changes, only the files whose
imports mean something else are read again.

| What it is | How it is stored | What is followed |
|---|---|---|
| A file of the project | `file:REPOSITORY:PATH` | In Python, first the folder where the package of who imports starts; then, from there upwards, in each folder what its `pyproject.toml` declares (`pythonpath` of pytest, `package-dir` and `packages.find.where` of setuptools) and the folder itself; and then the only package with `__init__.py` that has that name. In JavaScript and TypeScript, the relative path with its extensions, the `main` of the `package.json` of a folder or its `index`; `paths`, `baseUrl` and `extends` of the nearest `tsconfig.json` or `jsconfig.json`; and what each `package.json` of the repository exports, from `dist/` (or `dist/esm/`) to its source: if that is not found, it could be the `index` of `src/`. Of several with one name, the code goes before a `.vue`, and that before a `.json`. With no `paths`, `@/` and `~/` are `src/` or the folder of `package.json`, if only one of them has the file. Also `import()`, `require()` and `import_module()` with a fixed text, and the script of `.vue`, `.svelte` and `.astro`. Then the other repositories of the workspace |
| A library | `external:py:NAME`, `external:js:NAME` | The language has it, or `pyproject.toml`, a `requirements.txt` or a `package.json` asks for it with that name; or no folder where it would be looked for has one, and all the repositories of the workspace are here |
| Not known | `unresolved:REPOSITORY:PATH` | The file is not in the index, there are two that it could be (`x.ts` and `x.js`, or a package in a near folder and in one that is declared above), or part of the name is put together while it runs, as in `import.meta.glob` and `require.context`. In Python also a module that is found only if the program starts in its folder: one inside of the package of who imports, or one with the name of a library in a folder that nobody declares and has no `manage.py`. Those that it could be are linked as `could-import`, with the evidence `unknown`, and they count for the risk |

Not followed: other names that only the settings of a build tool give (Vite, webpack), `imports` of `package.json`,
settings that a library has (`extends` of a package), folders added with `sys.path` or `PYTHONPATH`,
`require.resolve`, and a relative path that leaves its repository. When another file ends like
the path that is written, it is given as one that it could be. After a file is deleted, so is it for who imports
something with its name that nobody asks for. A `#` that an alias starts with is stored as `%23`.

#### What a change alters { #what-a-change-alters }

How many files use another one raises no risk: it only orders and explains. Each file that a work changed is compared
with what it gave when the work started, and a test is asked for when something that another file already used is not
what it was. `finish` says it in one line, and so does the question about ending without tests, in your language:

```text
Alters      current (app/company.py), used by 21 files: app/bills.py, app/orders.py and 19 more
```

| It asks for a test | It asks for nothing |
|---|---|
| A function, a class or a value that another file takes, or what it uses inside of its file | A comment, what documents the code, how it is written, and how a page looks (`class`, `className`, `style`, a `<style>` block) |
| What a file does when it is loaded, for all those that load it. What it registers somewhere else is of these, and so is an import that the file does not use | Something new that nobody uses yet: a function, a value, a class, or a method of a class that extends no other and has no decorator. Not if it registers itself somewhere |
| What is gone or has another name, also when the work changed, moved or deleted who used it | What no other file uses |
| A file that was deleted and that others still name | A type of TypeScript, and the types of what a function takes and gives back: they are gone when the program runs |
| What a test uses | What only tests are made of (`conftest.py`, what is in `tests/`, `__tests__/` or `e2e/`), as long as it checks no less than it did |
| The words of a page: a title, the text of a button | |

In a doubt the whole file counts as altered, and a test is asked for as long as somebody uses it: when it cannot be read
or is larger than 1 MB, when what a page says looks like a comment (`image/*`), when neither a commit nor the work has what
it held, when a module is given to something else as a value, and when which file is imported, or which of its names, is
only known while it runs. When nothing has what it held, the line says so: `it cannot be told what changed in …`.

Python is read by its own grammar, and the types that it declares count, as programs read them. JavaScript and TypeScript are
read by their words and brackets, and what is not understood there belongs to the whole file. A page of Vue, Svelte or Astro is
one thing, without its comments and its look. A change of more than 20 files needs its tests whatever it alters.

What no import shows is not seen: code in any other language, a page or a route that a framework finds by its folder, a
command that is called by its name, and a call through the network. Neither is that the values of a file are given in
another order, nor what documents a function when a tool shows it, as `--help` does. The code that only new code uses is
not asked for by itself.

### `atipspec graph`

The graph, impact report and dashboard mark draft specifications and changed requirements as `proposed`. A link describes what the page declares. It does not establish approval. `impact` names apart the criteria that only the draft has or changes. `verify` checks the accepted version.

```text
atipspec graph ID [--root DIR] [--depth D] [--direction in|out|both] [--limit N] [--relation TYPE] [--history]
```

Follow outgoing edges by default. Each edge states its vocabulary term (`relation`: implements,
depends_on, requires, affects, consumes, provides, validates, constrained_by, supersedes,
owned_by, related_to; `contains` and `defines` are structure), whether the stored type reads the
other way (`inverse`), and its `evidence`: confirmed (declared, manifest, file system, resolved
static import), inferred (a call resolved by name, a JS/TS pattern), external (a library) or unknown (one end
missing, or one of the files that an import could name).
`--relation` accepts a vocabulary term or a stored type. Repositories are `owned_by` the teams
the manifest names. JS/TS calls are recorded only through imports or declarations in
the same file. Check confidence and coverage before relying on an inferred call. What a specification names as `Code:` is stored
as `implemented-by`, from the requirement to the code, and is `implements` read the other way. `libraries` lists those that are reached, and `unresolved` what the index
does not have; an entity that the memory or a decision has as proposed, inferred or retired is not in it, and its links are followed only with `--history`. Those of a draft specification are followed.

### `atipspec impact`

```text
atipspec impact ID [--root DIR] [--depth D] [--direction in|out|both] [--limit N] [--relation TYPE] [--history] [--json]
```

Start with incoming edges to identify affected consumers. `ID` is a node ID or the plain path of a file or of
a folder, relative to the current folder or to the workspace (with several repositories, also to one of
them when no other has it); an ambiguous path lists the candidates. `graph` takes the same.
The answer, at most 1500 characters, lists what the file defines, the files that use it with the
names they use, and its tests (`by name` when only the test file's name links them). Besides the
graph's links, it lists who takes by an import a name the file defines or, when it is no JavaScript or TypeScript
module, who writes it, `by name` and last unless it imports the file. Methods are listed only where the graph links them: use `search Class.name`. For a file with no names that the map
reads (`.html`, `.css`), what writes the name of the file is listed, also `by name`. `--depth`
goes on from linked and importing files, and past the first step follows the graph's links only. A file that was deleted
is still told with who imports it. When no use is found it says why if it was not looked for: what is not in the index, a document, or a
program in a language whose imports are not read. `--json` gives the graph record plus `start`, `path`,
`symbols`, `users`, `could_use`, `not_looked_for` (that reason, or null), `tests` and, for a symbol the file no longer has, `missing_symbol`. With
`--direction out` it prints the graph record. The limits of `search` apply.

**Of a folder** (`atipspec impact src/prices/`, or `.`) it says who uses it from outside, and not what is used inside:

- each file from outside, with the files of the folder that it uses, also when it takes them from another file outside that hands them on
  (an `index.ts`, an `__init__.py`). Only imports and links count, and never a name alone;
- the tests that import something of it, also those that are in it, and then those that get to it `through other files`;
- the criteria whose `Code:` or `Test:` names a file of it;
- what was decided about it: what is linked to it, to something in it or to a folder that it is in; what names it by its path; and what
  `affects` one of those specifications. It says when no yes of a person is on record.

The specifications and the decisions are read up to 100 of each, and the rest is counted. The folder of a registered repository is the
whole repository, and who uses it are the others. In `--json` a folder also has `inside` (how many files it has), `tests_through`,
`criteria`, `decisions` (`title`, `path` and `agreed`), `criteria_more`, `decisions_more` and, in each user, `of`: the file that it uses. There
`not_looked_for` can come with users, when a part of the folder is in a language whose imports are not read.

### `atipspec approve`

```text
atipspec approve [TASK_ID] [--root DIR] [--as NAME] [--note TEXT] [--no-tdd | --no-tests WHY | --seen] [--json]
```

Approve the decision that waits. At your terminal the ID is needed only when several decisions
wait: then it lists them with the command of each one. `atipspec task approve TASK_ID` is the same.

In the chat nobody runs it: the person reads what they decide about the work, answers there, and AtipSpec records it. See
[which answer counts](../decide/approve.md#chat). If the assistant runs it, it is told what to show and with which question to end.

For an action, and in a client that does not say who writes, the agent runs exactly `atipspec approve TASK_ID`, alone on
its line, and the client asks you, once. If something comes first, the agent is told, and nobody is asked. Claude Code shows the question in its permission prompt, a long one cut
after some ten lines: they say how many criteria are new, changed or removed and begin with them, and `atipspec task show` has it whole;
Codex shows it as a message and asks about the command. Your answer counts only for that
call, that question and that content: if any of them changed meanwhile, nothing is approved. The
command never records anything by itself when an agent runs it, and it is denied when the client
is not showing its prompts to a person. Any other answer needs your terminal. There too, if a specification is not the
one that was asked about, nothing is approved: the question is withdrawn and asked again when the work goes on.

What is only [proposed to be decided](artifacts.md#decisions) is asked in the same way, with “Do you agree that this is decided?”. When it is all that the task did, the yes ends it.

`--no-tdd` asks whether that task goes on without tests that fail first; each criterion still needs one that
passes. If its specification is not agreed yet, the same question asks both things. The answer lets nothing else through.

`--no-tests "WHY"` asks whether the task ends [without tests](../quality/tests.md#without), as it is now, together with its risk. AtipSpec
verifies it first: nobody is asked while a test fails, a report from after the last change was not given, a criterion lacks its own test or something else is to be corrected. The reason is text
between quotes, of 10 characters or more and without `$`, `` ` `` or `\`. The check is recorded as `ACCEPTED`, with the reason, in `approvals`, in the task and
in `exceptions` of its evidence. It holds while the content is the same, and nobody can where `allow_untested` is `false`.

`--seen` asks a person whether they checked themselves what the task marks `[manual]`, and only for who says so. `atipspec approve` alone asks whether
they accept it, with how the assistant says that it checked it. Both are recorded as `ACCEPTED` for that text and that code, never as a passed test: the
first one as `checked by a person`, and the second one as `accepted by a person`. `--seen` lets nothing else through.
At a terminal, a question that nobody showed you yet is shown first, and the same command with the ID answers it.

A yes to a command covers that exact line, shown in the question, and what there was in the workspace then: `git push --force`,
another branch, `gh pr merge` or the same push after a new change ask again. The same line with nothing changed does not.

What you write next takes back the question of an action that has not run (a push, a deletion): a yes still counts, and with
anything else the work goes on and the action is asked again if it is tried. The question of a specification, and the one
of ending work with risk, stay until the same files are changed: that takes the question back, approves nothing and `finish` asks again.

In Codex, a yes counts only when the session says that a person answers (`approvals_reviewer = "user"`). With its automatic
reviewer, or when it is not known, the command is denied and you decide in your terminal.

A terminal does not count as a person's when an agent's variables are set or when Claude Code or
Codex is among the processes that started it. This is a barrier, not a guarantee: a process can cut
itself loose from both. A command shown for a decision hides only its secrets and says how many
characters are hidden, and it says when it is cut.

### `atipspec task`

```text
atipspec task [--root DIR] show [TASK_ID] [--root DIR] [--json]
atipspec task [--root DIR] assess GOAL [--file FILE] [--action ACTION] [--factor FACTOR] [--client CLIENT] [--role ROLE] [--budget N] [--depth D] [--json]
atipspec task [--root DIR] approve TASK_ID [--as NAME] [--note TEXT] [--json]
atipspec task [--root DIR] reject TASK_ID [--as NAME] [--note TEXT] [--json]
atipspec task [--root DIR] changes TASK_ID --note TEXT [--as NAME] [--json]
atipspec task [--root DIR] redirect TASK_ID --note TEXT [--as NAME] [--json]
atipspec task [--root DIR] scope TASK_ID --file FILE [--note TEXT] [--as NAME] [--json]
atipspec task [--root DIR] reopen TASK_ID [--note TEXT] [--json]
atipspec task [--root DIR] cancel TASK_ID [--reason TEXT] [--json]
atipspec task [--root DIR] withdraw [TASK_ID] [--json]
```

**Breaking for scripts:** `task show` now prints a summary (at most 1,200 characters), through a
pipe too. Add `--json` for the whole record, with every check, file and request. While a decision
is pending, its question is printed whole, even past that size. A very long command is cut in the
question, which says so and names the command that shows all of it.

Inspect one task with its turns, or evaluate a proposed action without executing it. When a
decision is needed, AtipSpec gives the client a question: first what is decided, in one sentence, then the exact
action, the risk and why, and your request. What says nothing (no dependents, no decision recorded) is left out;
`task show --json` keeps it in `approval.brief`, and the question as asked in `approval.question`. In Claude Code the person answers in the client's own
permission prompt, without leaving it (not when the client bypasses permission prompts), and can
explain their reasons in the conversation; the agent adapts. In both clients they can also approve
in the chat ([`atipspec approve`](#atipspec-approve)). For any other answer, and whenever the client
cannot show a prompt, the person decides from a terminal: `approve` lets
the work continue; `changes` sends it back with the modifications in `--note`; `redirect`
proposes an alternative or a new direction; `scope` replaces the files the task may touch, also when nothing waits for them, and
the work is evaluated again; `reject` stops it until `reopen` or `cancel`: finishing, resuming or a later call of the client
does not lift a rejection. `reopen` accepts what there is now: the files, the branch and the repositories it depends
on. It says in two lines which task goes on and what had changed or was deleted; `--json` gives the whole record, with
`accepted` first. AtipSpec never takes
an agent's message, nor one that no person wrote, as the person's decision, and hooks deny the client these commands,
except the exact approval that the client itself asks the person about. A decision is a simple record of the task, the reason it was needed,
its risk, the proposed action, the decision, the requested changes, when and the result; it is
not a signature, a guarantee or proof of identity. It covers that action on those files, up to
that risk, for the session that asked: new files, a higher risk, another action or another
session need a new decision, minor changes within it do not. Test expectations removed after the
decision are evaluated again. When nobody knows which files a command will touch, the decision
covers that exact command only. Claude Code does not report a refusal: when the session goes on
with something else, AtipSpec withdraws the question, records no decision and asks again if the
call is repeated. Editing the sources of the controls (policy and constraint entities, client
hook and MCP configuration) is CRITICAL: a person decides before the change. Cancel closes an
open task and releases its files; cancelling a task that waits for a decision, or that was
rejected, is a decision too, so only a person at a terminal can do it.

`withdraw` is for the assistant: it does without an action that waits for a decision and did not run, and goes on. It approves
nothing, and the same action is asked again. It does not apply to work that is already done, nor to a specification.

### `atipspec begin`

```text
atipspec begin GOAL --file FILE [--root DIR] [--client CLIENT] [--session ID] [--factor FACTOR] [--criterion TEST_ID] [--budget N] [--depth D] [--json]
```

Reserve the listed files cooperatively. Repeat the file or criterion option to add paths or
required JUnit case IDs. The answer gives the risk with its factors and how to read each thing it relies on (`atipspec context ID`), and ends with the `finish` command of this task. `task assess` gives the same without starting it. Through MCP, begin, checkpoint
and resume belong to the session whose hook saw the call, whatever session the agent writes.
HIGH work is prepared and decided before integration; CRITICAL work is created and waits for a
person's decision. In a session that AtipSpec already follows through its hooks, the assistant is refused this command: its task is there, and one begun by hand would be another, with a risk that the assistant says.

### `atipspec finish`

```text
atipspec finish [EXECUTION|TASK_ID] [--root DIR] [--report JUNIT] [--checked HOW [--evidence FILE] | --unchecked] [--json]
```

With several requests, or a long one, the end has a line `Asked for` with how many there were. If a checkpoint left something pending, a
line `Was left` lists it. The assistant looks at each thing and tells you what is not done.

`--checked "HOW"` says how the assistant checked what is marked `[manual]`: what it opened and what it saw, in 10 characters or more. It is said of
the criteria that the text names (`AC-003`, `AC-SHOP-003`) or, if it names none, of all. When two specifications of the work have the same
ID, name the page in the same sentence, by its file or its capability: `AC-001 of fees.md: each row fits; AC-001 of queue.md: each row fits`.
If nobody can tell which one it is, nothing is kept and the answer says how to say it. `--evidence FILE` names a picture or a report of what it saw, in
`.atipspec/tmp/` (repeatable): it has to be there, not be empty and be later than the last change. With both, what the person left to the assistant
when they accepted the specification is settled as `REVIEWED`, and nobody is asked. What they did not leave to it is shown to them, and they decide.
It holds while the same is there.

Of a task that ended, `--checked` with `--evidence` adds what was looked at later, and the summary says `looked`. See [what is kept](../quality/tests.md#kept).

`--unchecked` ends although nobody checked what is marked `[manual]`: each one stays as `SKIPPED`. Without it, the task waits for
[`atipspec approve`](#atipspec-approve).

**Breaking for scripts:** `finish` now prints a summary (at most 900 characters), through a pipe
too: result, failures, what was and was not checked, and the next step. Add
`--json` for the whole receipt, with its ID and every check. Exit codes are unchanged, and `workspace finish` still prints
JSON.

Check scope, dependencies, contract drift, per-test strength, report freshness and required
results, then set the task to `completed`, `failed`, `blocked`, `verification_pending` or
`waiting_approval`. A completed task stays closed. Work that was undone, with nothing left of it, is
`discarded`: the task is `cancelled`, the exit code is 0 and what is asked next has a task of its own. In a task discovered from its edits, a change
that no call of the session explains is named as of unknown author, and is asked only if it is
deleted, weakens a test or needs a person by what it is (access, infrastructure). In one started with begin it is outside the scope and fails. A deletion a person authorized before
it ran passes; any other blocks the task. When all that is left is something that a person can accept, `finish` asks for it
and they answer in the chat with `atipspec approve ID`: those changes, a deletion, a weakened test, another branch, a
dependency or a workspace configuration that changed, a budget, or what could not be verified. The answer covers exactly
what was shown, and what appears later is asked again. It serves to end the task and
lets nothing run: a push, a merge, a deletion, a deployment or a publication is asked on its own. With many files, the ones that
need a person by what they are go first. A link that appeared meanwhile is named: nothing follows or verifies it. Failed tests and forbidden changes are never accepted this way.
A new file of code, or a new function in a file without a new test, in a task without a specification gives a line
`Without specification, new test, review` with what is missing: it informs and stops nothing. `Deleted` names what was deleted without a
question because Git holds it as it was.
`Authorized before it was written` names the sensitive code that a person authorized before the change, when the rule that asks for it is all that makes it theirs to decide: the work then ends without another question, and that check never says that they accepted the result. `Already so` names the criteria whose test passed before the code changed, in the run in which the new tests failed. `Changed again, and nobody ever checked it` names what a person accepted without anybody looking, when a later work changes it.
What a person accepted is not listed as checked: the summary says `Accepted by a person`, `Accepted by a person, no test proves it` for what is `[manual]`, or `Accepted by a person without a
review` for the security review, or `without a test` with [`--no-tests`](#atipspec-approve), and that check has the status `ACCEPTED`. Local receipts cannot prove
functional acceptance. A report is stale when its file or its own run time (`timestamp`) is
older than the latest change, so touching an old report does not refresh it. A run time
without a time zone is read as local time or UTC, the latest that the file allows: a report from up to your UTC offset
before the change can pass if somebody touched it; a report identical
to one used before the latest change, with no run time, cannot be told from a reused file and is
not accepted as fresh. Passing reports make a task `reported`, not proven: AtipSpec does not
observe the run. Each check states its `basis`: deterministic, heuristic or human.

When the task changed the criteria of a specification, `finish` also requires that a person agreed them, that the
[test of each one](artifacts.md#specscapabilitymd) was seen failing and passes now, and the reviews. What the task [proposed to decide](artifacts.md#decisions) for the first time stops nothing: the task ends, `Proposed` says how it is asked, and it waits in a task of its own
(`proposed` in `--json`). If you were asked already and did not answer, it says so and nobody insists. `Specs` names
the specifications that this change left behind and those that are half done, with how to go on with each one, or that somebody
deleted without agreeing it: a warning. With several repositories it says which one, and `(+N more)` when they do not all fit. Commands that a contract requires with
`require-command` are not run here: a person confirms that they passed.

### `atipspec tasks`

```text
atipspec tasks [--root DIR] [--status STATUS] [--json]
```

List recent tasks, filtered by one of the task states. Every command that takes a task ID also
takes its first six or more characters when only one task starts with them. A task whose specification waits for you says `to be agreed`;
in `--json`, its `status` and its `stage`.

**Breaking for scripts:** it prints a table (at most 1,500 characters) through a pipe too; what
does not fit is counted. Add `--json` for the whole list.

### `atipspec agents`

```text
atipspec agents [--root DIR] [--json]
```

List observed sessions with their turns. A session without a signal for `idle_seconds` is
shown as unknown, never as active.

### `atipspec approvals`

```text
atipspec approvals [--root DIR] [--task TASK_ID] [--json]
```

List recorded approvals with approver, requesting session, expiry and status.

### `atipspec title`

```text
atipspec title "NAME" [TASK_ID] [--root DIR] [--json]
```

Give a task the name that every view shows before its ID. Without it, the name is the heading of the specification that the task writes, or
the first sentence of the request: no model is called. If the request was not recorded, the name comes from the specification or the
files, and `task show` says so. An assistant names only the work of its own session, and not while a person is deciding about it. The
list of decisions that wait says what each one allows, not the name.

### `atipspec looks`

```text
atipspec looks [person|assistant] [--with WHAT] [--root DIR] [--json]
```

Keep who looks at what is marked `[manual]` in this project, as the person said once: they do, or the assistant, and with what. `WHAT` is a
name, such as `Chrome`: what was seen goes in `atipspec finish --checked`. Without
arguments it says who does now. It is kept on this machine, each session starts knowing it, and `finish` says how to go on. It is what each new
specification proposes, and it counts for that one once a person accepts it: the assistant cannot give it to itself.

What a person chose only they change. Run by the assistant, the first time it keeps what they said. After they accepted a proposal that says it, the assistant can give the look back to them (`looks person`), which holds at once; anything else that it keeps is a proposal, which the next specification shows with the words “It changes what you chose”, and which their yes decides. Run by a person in their terminal, it changes at once. `WHAT` is a name of up to three words: a sentence about what to look at is refused. What it answers is in the language of the person.

### `atipspec checkpoint`

```text
atipspec checkpoint [TASK_ID] [--root DIR] [--pending WORK] [--json]
```

Interrupt the task, release reservations and save pending work, references and the content of
its files. The pending list stays until another one is declared.
The answer says what stops it, what was done, what changed without anyone known to have done it, what is left, what did not pass and the
command that goes on, in the session of either client. If nobody said what is left, it says how to.

### `atipspec resume`

```text
atipspec resume [TASK_ID|SHA256] [--root DIR] [--client CLIENT] [--session ID] [--reconcile] [--json]
```

Continue an open task, or a checkpoint, in another session or client. Without a checkpoint one
is taken first.
The answer is what is needed to go on without reading the project again, in this order: what stops it or what a person
has to decide, the changes they asked for, the requests, the files changed, the pending work with the review findings,
the criteria agreed, the decisions in force, each check that is open and the next step. The first and the latest request
are always whole. Whatever is cut or left out is said, with the command that shows it. The session that reads it is not
told the same again with its next message. From a terminal, `resume TASK_ID` leaves the task with the session that had
it; if that one ended, with the next new session of the client.
Unrelated changes are reported; changes to the task's files, references or dependencies need
review and `--reconcile`, which makes the reviewed state the new baseline outside the task's own
files, but for what changed there while it was open and nobody answers for. Use the new execution ID for finish. `task show` of a checkpointed task names what needs
that review and then suggests `--reconcile`. Legacy handoffs remain readable.

From a terminal, `--client` without `--session` leaves the task for the next new session of that client: the first
one that edits goes on with it, if it is the only task waiting that way. Approvals do not carry over, and a session
that was already open does not take it.

When the client asked whether a change is apart from a feature left half done and the person says that it is not,
`resume` goes back to that feature. The task that asked is cancelled and its files and requests go with it, unless it has
a specification or a review of its own: then it is paused as it is.

### `atipspec monitor`

```text
atipspec monitor [--root DIR] [--once | --json] [--filter TEXT]
atipspec monitor [--root DIR] --web [--port PORT] [--open]
```

The terminal view lists tasks, sessions, attention counts and usage. Select with arrows or j/k.
Filter with /, open with Enter, inspect events with e, files with f and evidence with v. Scroll
with [ and ] and quit with q. Web mode serves only 127.0.0.1 and is read-only. It opens on the
board: first what waits for a person (approvals, agreements, rejections, an exceeded budget, stopped
tasks, knowledge conflicts that block `finish` and proposed decisions), with the command that answers
it or, for a decision, the file and the value to set; one that affects the contract is accepted with
it (`atipspec proposal contract`) if the project uses guided delivery. Other index problems that block `finish` (a file
that does not parse, an unresolved reference) are listed apart, outside that count. Then one column
per stage (Specification, Implementation, Review, Validation, Done) with its count, and how many tasks a session is working on now: active within `idle_seconds`, with its turn open
or changing something after it ended, and not waiting for you. A paused task says to ask your assistant to continue it;
`atipspec task show` gives the exact command. The page only shows what is already recorded: it does
not refresh the index or check whether files changed since (`atipspec index` does). A task or a
specification that cannot be read says so in its own place, and the rest is still shown. An evidence
record made before the workspace changed is shown with a notice, and a criterion whose specification changed since the check
has no result. Without an index, as in a new clone, the page says to run `atipspec index` and nothing of the project.
A card gives the request, the client, the repository folder when the workspace has several, a high
risk, a failed, blocked or paused mark and a short sentence of what happens next; it shows a command
only when you are who runs it. Opening it shows the criteria of each specification with their tests,
the reviews, the checks and what was not verified. Done lists the five most recent and counts the
rest. Unfinished tasks are always served; finished ones only among the 250 tasks updated last, and
cancelled tasks are left out. Under Advanced are Overview, Live activity, Execution flow,
Workspace, Knowledge explorer, Context inspector, Reviews, Quality, Usage and Settings &
diagnostics. It updates over SSE, says when the server stops answering and follows the light or
dark theme of the system until you choose one. Open a browser explicitly or use the printed URL:
it carries an access token generated at each start, and the dashboard answers nothing without it,
so other users and processes of this machine cannot read it by knowing the port. The cookie that keeps
it has the name of the port, so two dashboards can be open in one browser. The local
databases and records under `.atipspec/` are readable by their owner only. Usage also counts
suspected loops (the same request three times with nothing changed), redundant queries,
retrievals that delivered nothing new and files read again although unchanged.

### `atipspec init`

```text
atipspec init
atipspec init --workspace
```

`atipspec init` alone prepares daily work and asks nothing: the workspace and,
for Claude Code and Codex on `PATH`, hooks (probing the client version), the
short block in `CLAUDE.md` / `AGENTS.md` and the `atipspec-work` skill, without
an MCP server. It checks every file before writing any, extends the existing
ones, changes nothing when repeated, and `disconnect` undoes it per client. A client that cannot
have hooks gets no block and no skill, and the output says why (see
[daily work](../clients.md#daily-work)). On a project that already has
`.atipspec/config.yaml` it manages the guided setup, as below. `--workspace`
initializes only the workspace.

```text
atipspec init --guided
atipspec init [--name NAME] [--language LANG] [--client ID]...
```

Guided delivery, asked for with `--guided` or any of these options. Creates `.atipspec/` with `config.yaml`, `contract.md`, `overview.md`,
`glossary.md`, the folders `specs/`, `deliveries/`, `archive/`,
`decisions/`, `initiatives/`, the framework copy and the selected clients'
skills. For Claude Code it also merges the AtipSpec permission rules into
`.claude/settings.json` (see [approval permission rules](../clients.md#approval-permission-rules)).
Asks for what the flags do not provide when run in a terminal; uses
the folder name, `en` and no client otherwise. `--client` takes `claude`,
`codex`, `cursor`, `github-copilot`, `antigravity` or `gemini` and repeats.
`config.yaml` gets every policy written out.
Outside a git repository it warns: the gate needs git and stays red without
it. It also warns when the repository has no `.gitignore`.

On an initialized project: shows the state and, in a terminal, a menu to add
or remove clients, update the framework, or change name and language. With
flags it applies them directly. You run it once per project.

### `atipspec install`

```text
atipspec install [--client ID]... [--update]
```

Installs the framework and the given clients' skills without overwriting
anything that differs, and merges the Claude Code permission rules. `--update`
replaces framework and skill files that differ from the installed CLI version,
removes the files under `.atipspec/framework/` that version does not install
(but those git ignores), and repairs missing permission rules. It also lists the policies in
`config.yaml` that differ from this version's defaults or are not set, and
never edits them. Without `--client` it asks in a terminal, or targets the
already installed clients with `--update`. Run it after upgrading AtipSpec.

### `atipspec status`

```text
atipspec status --workspace
```

Select workspace JSON when guided delivery is installed.

```text
atipspec status [SLUG] [--format text|json|markdown]
```

Without a slug: project name, branch, the contract's acceptance (who, when,
channel, code and decisions, or what changed since), an `approvals:` line with
the state of the client permission rules, living specs, every open delivery
with its derived status, owner, ticket (with its link, see
[tickets](../teams.md#tickets)), lead time (`open 5h`, or `accepted after 5h`
once its result is accepted), recorded approvals with their channel and next
action, a warning above `max_age_hours`, overlap warnings, initiatives with
progress, delivered slugs with their lead time, and a warning when
`origin/HEAD` names an integration branch other than main or master and
`teams.json` declares none, since a CI checkout would not find it: the warning
asks to declare it in `teams.json` (see [when main
moves](../teams.md#when-main-moves)). With a slug: the same
report as `check`, then the ticket, the recorded approvals with their channel,
as the project's status shows them, `review N of M` once `atipspec review`
has written a packet, and the next action.

`--format json` prints the same state as data (`schema: 1`): each open
delivery with its slug, title, kind, state, the exit code `check` would give,
owner, ticket and `ticket_url`, tasks, lead time, recorded approvals and next
action, the initiatives, each archived delivery with its owner, ticket and
whether its receipt records an accepted result, and `integration_warning`
(that warning, or `null`); with a slug, that delivery's
entry and its checks. `--format markdown` prints the deliveries as tables
(Delivery, Ticket, Owner, State, Next), for a pull request or a job summary.
`status` always exits 0; `check` and `merge-check` are the gates.

### `atipspec audit`

```text
atipspec audit
```

Checks the whole repository against the contract's rules (dependencies
always), the validity of every living spec and decision, document sizes
against their caps, overlaps between open deliveries, and initiative
roadmaps. Fails while `.atipspec/framework/` is not what the installed
version installs (a file changed, missing, or added and not ignored by git):
every phase prints those rules and workflows to the agent, and no delivery's
approval covers them, so `atipspec install --update` restores them. Warns
when the contract's acceptance is unrecorded or outdated,
when the Claude Code permission rules are missing or incomplete, naming the
ones missing, and, as
`status` does, when `origin/HEAD` names an integration branch other than main
or master and `teams.json` declares none, and notes a
`strict_scope: false` or `strict_criteria: false` kept from an older project.
Exit 1 on errors.

### `atipspec curate`

```text
atipspec curate
```

Regenerates the index block of `overview.md`, reports document sizes against
their caps and prints the curate workflow, which rewrites the prose (see
[curate](../flow/curate.md)).

## Guided delivery

The commands of a delivery in the order the [guided
flow](../flow/guided.md) uses them. The phase commands (`spec`, `plan`,
`build`, and `explore` and `fix` below) check what the phase requires and exit
1 with one line naming the missing step; otherwise they print `Phase <name>:
<title> (<slug>)`, the derived status, the phase's workflow from
`.atipspec/framework/workflows/`, the shared rules and the output of
`atipspec context`. `--no-context` leaves the context out, for re-entering a
phase in the same session. See [what each phase
requires](../flow/index.md#what-each-phase-requires).

### `atipspec new`

```text
atipspec new SLUG --title TITLE [--capability NAME] [--impact NAME]...
                  [--owner WHO] [--ticket TICKET] [--initiative SLUG]
                  [--depends-on SLUG]... [--kind feature|fix]
                  [--branch | --worktree] [--branch-name NAME] [--reuse-branch]
```

Creates a guided delivery in `deliveries/SLUG/`: `spec.md` (`schema: 2`,
`status: draft`, `base` the full id of the current commit, `created`,
`change_id`, `requirements: []`, `risk: normal`), `plan.md`, `deferred.md` and
`baseline.json`, which records that commit. `check` and the proposal compare
the capability's living spec with the one that commit holds, so `new`
refuses while `specs/<capability>.md` has changes not committed: discard them,
or, to make them in the delivery, set them aside and write them back once
`new` has run; committed on their own, outside a delivery, `merge-check`
blocks them. A feature's
`spec.md` has `## Intent`, `## Out of scope` and `## Quality attributes`, the
last two with `- None`; its requirements go to `specs/<capability>.md` (see
[artifacts](artifacts.md#specmd)). `--capability` names that living spec and
defaults to the slug; `--impact` lists other living specs or contract
sections it touches. `--kind fix` creates a guided defect repair: a `spec.md`
with `## Defect` to fill and `requirements` to point at the accepted
requirement it corrects in the `--capability` living spec, a one-task plan
whose `## Final verification` lists the contract's required commands and a
placeholder for the regression test's, and `atipspec fix` as its phase (see
[fix](../flow/fix.md)).

`--owner` names who owns it (required when `teams.json` lists owners for the
capability). `--ticket` takes a key such as `PROJ-123`, an issue number such
as `#42`, or an https URL, and refuses anything else (see
[tickets](../teams.md#tickets)). `--initiative` registers the delivery in that
roadmap. `--depends-on` names a delivery whose accepted receipt must be in the
archive before this one's check turns green. `--branch` creates and switches
to `delivery/SLUG`; `--worktree` creates that branch in `../<repo>-SLUG` and
writes the delivery there. `--branch-name` uses another branch name with
either, and `--reuse-branch` switches to that existing local branch instead of
creating it; both need `--branch` or `--worktree`, and `--reuse-branch` needs
`--branch-name`.

With `system` in `config.yaml`, `new` pins the system repository's
`contract.md`, and its `glossary.md` when it has one, in the delivery's
`contracts.json`, and prints each pin; when that checkout is not available it
warns and names the `contract-pin` command the proposal then needs. It
refuses an existing slug and the slug `contract`, reserved for `proposal
contract` and `accept contract`.

### `atipspec spec`

```text
atipspec spec SLUG [--no-context]
```

Opens the spec phase: the interview, the requirements and scenarios in the
living spec, and the delivery's intent. Refuses for a fix delivery (use
`atipspec fix`), and for a legacy delivery while the contract's acceptance is
not recorded for its current content. A guided delivery needs nothing else;
`check` warns while the contract is not accepted. See [spec](../flow/spec.md).

### `atipspec ids`

```text
atipspec ids CAPABILITY [--legacy]
```

Prints a requirement and criterion ID prefix for one delivery, such as
`REQ-PRICING-7KQ2M-001` and `AC-PRICING-7KQ2M-001`: a random five-character
token no ID this checkout can see uses (the living spec, every delivery and
archive, and the living spec at each ref `teams.json` lists), and asks to
number the delivery's further requirements and criteria with it, `-002`,
`-003`. The assistant runs it once per delivery. Two branches that drew the
same token before either was published get duplicate IDs, which `check`
reports. Longer IDs from earlier versions stay valid. `--legacy` prints the
next numeric IDs from the local history, which is not safe for concurrent
work (see [legacy deliveries](legacy.md#ids)).

### `atipspec spec-bind`

```text
atipspec spec-bind SLUG --file PATH
```

Installs requirements in the guided delivery's living spec,
`specs/<capability>.md`, keeping the others there, lists their IDs under
`requirements` in `spec.md` and sets it back to draft; it approves nothing. A
document with requirement IDs is bound as it is. One without them is imported
when it has an `Acceptance Criteria` section: its title becomes a requirement
and each numbered or bulleted item one of its criteria, a scenario when the
item has `**When**` and `**Then**` steps. Imported IDs are short and derived
from the capability and the title, so importing the same document again gives
the same IDs; one that already names a requirement with another title in the
living spec is refused. The original is kept in the delivery's
`sources/<sha256>.md`, listed under `sources` in `spec.md`, and
`## Import review notes` in `spec.md` lists what the human checks before
approving. A document in any other form is refused, with nothing written. A
removal is never inferred from an import. It refuses a legacy delivery.

### `atipspec plan`

```text
atipspec plan SLUG [--no-context]
```

Opens the plan phase: approach, scope, tasks and final verification. A guided
delivery may plan before its approval, once its scenarios are complete without
a blocking specification finding, its intent is stated, its out-of-scope and
quality sections are decided (for a fix, its defect stated and the
requirements it corrects listed) and no question is open. A legacy delivery
needs its spec accepted for its current content. See [plan](../flow/plan.md).

### `atipspec proposal`

```text
atipspec proposal SLUG
atipspec proposal contract
```

Presents what the human approves, with its approval code. `proposal SLUG`
shows the scope, scenarios, approach, tests and specification diff of a
delivery, with its ticket and link, a `Kind: ... · Risk: ...` line that says what the risk level
asks of the gate, for a fix a `Corrects:` line that says whether each
requirement it lists is an accepted one, a `Pinned contracts:` line with each
contract pinned from another repository (name, repository, commit and path),
a `Capability decisions` line with the accepted decisions about a capability
that `context` and the review packet load (they are marked accepted in the
conversation, with no code or record); the specification diff leaves out the
requirements the integration branch brought (see [when main
moves](../teams.md#when-main-moves)). For a legacy delivery, a fix
created before 0.3.0 included, the approval still pending (the spec, the spec
and plan together as one proposal when a feature has both ready, or the plan),
or that none is (a legacy fix's plan, a plan with `approve_plan: false` or one
already accepted). `proposal contract` shows the contract, its rules, the
audit findings and the decisions whose `affects` names `contract`,
`contract:<section>` or `*`, or is empty (one whose Context or Decision is
still the template's is not ready for approval), and names the current delivery
approvals that recording it would leave outdated, because the status lines it
writes are part of what they hash. The code and the exact `accept` command
appear only when `accept` would record that content; otherwise the view lists
what is missing under "Not ready for approval". Below them, a delivery's view says how strictly the criteria
are checked (`Criteria check: strict` or `warnings only`, noting when
`criteria_syntax: free` turns the form check off), what the evidence and the
review need (`Evidence check:` with `require_proof` or `risk: high` and
whether the review must come from an isolated session), a `Policy changes
since the base commit` line with each policy `config.yaml` changes since the
delivery's base, and lists the warnings of the spec, the plan (such as its
size against `max_tasks`) and the contract (such as an acceptance that is not
current) that the model resolves or names when presenting. Presenting
grants nothing.

### `atipspec accept`

```text
atipspec accept SLUG proposal [--code CODE] [--by WHO]
atipspec accept SLUG result [--code CODE] [--by WHO]
atipspec accept SLUG spec [--code CODE] [--by WHO]     legacy deliveries
atipspec accept SLUG plan [--code CODE] [--by WHO]     legacy deliveries
atipspec accept contract [--code CODE] [--by WHO]
```

The human approves in the conversation; the assistant then runs this command
with the code of the content it presented. The code is `XXXX-XXXX`: the first
40 bits of the content's sha256 in Crockford base32 (digits and letters without
I, L, O and U). Typing ignores case, spaces and the hyphen, and reads O, I and L
as 0, 1 and 1. When the code does not name the current content, the command
records nothing and says the content changed, without revealing the current
code. Without a phase for a delivery it refuses and names the forms.

In an interactive terminal with no agent marker in the environment, the CLI
always asks to type the code at its prompt; when `--code` is also given, both
must match. Everywhere else `--code` is required. The record states the
channel:

| Channel | When |
| --- | --- |
| `terminal` | the code was typed at the CLI prompt in an interactive terminal, with no agent marker |
| `client-permission` | Claude Code is the only agent marker (`CLAUDECODE`, or `AI_AGENT` naming Claude Code), outside the Agent SDK and `claude -p` (`CLAUDE_CODE_ENTRYPOINT` not `sdk-*`), the interpreter received the command line its ask rule matches (the installed `atipspec accept` or `python -m atipspec accept`), `.claude/settings.json` holds the AtipSpec rules intact, and no hook in `.claude/settings.json` or `.claude/settings.local.json` can answer the prompt for Bash, so Claude Code, in a session opened at the project root, asks the human first |
| `assistant` | anything else: an agent without those rules, altered rules, a client without a permission mechanism, another agent's marker next to Claude Code's (Claude Code passes its marker to the agents it starts), Claude Code run through the Agent SDK or `claude -p`, `python -m atipspec.cli`, `python -m atipspec.__main__` or `python -c`, CI. Recorded, with a warning |

The channel is what the command's own process declares, not proof of who
approved; the CLI sees only that process:

- `client-permission` says the rules are in this project, not that the
  session loaded them or that the CLI saw the human confirm. Claude Code reads
  them only in a session opened at the project root, the folder that holds
  `.claude/settings.json`: a session opened in a parent folder or another
  repository that enters the project with `cd`, as some workflow and
  subagent sessions do, is not asked and still records `client-permission`.
  So does a script or program that Claude Code starts and that runs
  `atipspec accept` itself, including an agent that sets none of the
  markers, although Claude Code's rule asked only about the script. After
  recording it, `accept` prints a note with the root.
- `terminal` says the code was typed in a terminal without agent markers. An
  agent can unset its markers and answer the prompt from a pseudo-terminal it
  creates, so this channel is not stronger than the others.
- A record written by hand under `approvals/` reads like one the CLI wrote.

Agent markers (`CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`,
`COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT`) only lower the
channel. No channel authenticates who approved: an approval is the person's
decision, recorded with the path the command took, not a cryptographic
guarantee.

What each form does:

- `proposal` validates scenarios, plan, contract, base and coordination and
  refuses open questions; it sets `status: ready` and writes
  `approvals/local-proposal.json` (legacy deliveries: also
  `local-spec.json` and `local-plan.json`, with the code of a view that
  presented the proposal, not the spec or the plan alone).
- `result` requires a green local check and writes
  `approvals/local-result.json`; `deliver` requires it.
- `spec` refuses on guided deliveries, while a requirement has no criterion or
  a question is open; otherwise it sets `status: ready` and records the hash of
  `spec.md` and the contract.
- `plan` refuses on guided deliveries; it requires an accepted spec and a plan
  without errors, and records the hash of spec, plan and contract.
- `contract` validates the rules, sets `status: accepted` in `contract.md` and
  in each decision `proposal contract` listed, and writes
  `.atipspec/approvals/contract.json` with their hashes. Delivery approvals
  that hashed the previous status lines become outdated; it names them.

`--by` is a declared label that defaults to git's `user.email`; the assistant
passes it only with the name the user gave. Records store the hash and its
`subject_version`, the digest of each part, the code, who, when, the commit
and the channel.

`check` compares the recorded hash with the files: after any edit the
delivery is a draft again (or the plan is unaccepted), with a todo that names
the files, or the requirements of the living spec, that changed, until the
human approves the changed content and it is recorded again. Taking in the
integration branch is not such an edit (see [when main
moves](../teams.md#when-main-moves)).

### `atipspec build`

```text
atipspec build SLUG [--no-context]
```

Opens the build phase and names the next task: the first one not recorded
with `task-done` (or, in a legacy delivery, without a commit marker), or that
every task is complete. A guided delivery needs its proposal accepted for its
current content; a legacy one a plan with tasks, accepted when `approve_plan`
is on. It refuses while the plan, the spec, the base, the contract's
definition or the coordination with other deliveries has an error or a
pending step; a file that breaks a contract rule is what the build fixes, so
it does not refuse for it. See [build](../flow/build.md).

### `atipspec task-done`

```text
atipspec task-done SLUG TASK --note TEXT
```

Records that a task of the plan is implemented, with the note: what changed.
It writes `progress.json` in the delivery folder, with the time, the hash of
the approved agreement and of the task without its title, and prints the next
action. It refuses before the approval, or while the plan, the spec, the
contract's definition, the base or the coordination has an error, for an
unknown task and for an empty note. A record is progress, not verification:
`verify` and the review check the work. It stays valid while the approved
agreement and the task, its title aside, are unchanged. No commit is needed.

### `atipspec verify`

```text
atipspec verify [--report JUNIT|FOLDER]... [--json]
```

Without a slug, look at what this checkout has: its records and contracts and, criterion by criterion, what the reports prove
of its specifications. It is for a [pipeline](../company.md#ci): it runs no command, and needs no task and no settings of
AtipSpec, only the repository. A folder is every `.xml` directly inside it.

#### What each criterion is { #criteria }

| State | Meaning | Exit code |
|---|---|---|
| `PASSED` | every test that it names passed, in every result | 0 |
| `MANUAL` | a person checks it: it is listed, never passed | 0 |
| `FAILED` | one of its tests failed | 1 |
| `SKIPPED` | one of its tests did not run although the report names it | 2 |
| `NOT_RUN` | no report that counts has its test | 2 |
| `AMBIGUOUS` | the results could be of tests with the same name in other files, or in another class or group of the same one, and do not say which | 2 |
| `GONE` | the test that it names is no longer in the code | 2 |
| `NO_TEST` | it names no test and is not marked `[manual]` | 2 |
| `ABSENT` | its test is in a repository that is not in this checkout | 2 |

Any other test of the reports that failed gives 1 too. These give 2 as well: a specification that cannot be read or has no criteria, a
repository of the workspace that is not here, and a report with a `problem`: `missing`, `invalid`, `empty`, `stale` (its tests ran
before the last commit or before a later change of the files, or Git keeps it and it has no date) or `incomplete` (it says more tests than it has). Of an `incomplete` report,
the tests that it has count; the others prove nothing. A retired specification is counted and not looked at. `lost_code` names the code that a criterion cites and is
no longer there, and changes no exit code. What could not be looked at gives 2 as well, such as an OpenAPI document in YAML where
PyYAML is not installed: the text lists it under `Not checked`, and `--json` in `limits`. A draft is never judged: the specification is what was accepted.

The names of the tests are matched with their file. When a runner does not write it and two files have a test with that name, use a
reporter that writes the file, or leave each report in the folder of its package. With several repositories, a report proves
those of the repository whose folder it is in; one for all has to name the folder of each test. When a file has two tests with one name,
write its class or group in the specification: `tests/fees.test.js::late fees::adds a day`. No report says on which branch it ran: after you change branches, run
the tests again.

`--json` prints the record: `result` (`passed`, `partial` or `failed`), and `criteria` with `summary`, `reports` and
`specifications`. The part of `criteria` is the same for the same files. If nothing could be looked at, such as a folder that Git
does not trust in a container, `result` is `error`, `error` says why, and the exit code is 2.

```text
atipspec verify SLUG [--task Tn]... [--timeout SECONDS]
```

Runs, from the project root through the shell, the plan's `## Final
verification` commands once for the finished candidate, or, in a plan without
one, each task's Verify commands; `--task` runs only the named tasks' own
commands, a development check. It prints each command's output tail and
writes `evidence/<task or FINAL>-<time>.json` with the commands, exit codes,
full output logs and the fingerprint of the working tree. `--timeout` limits
each command (default 1800 seconds). Exit 1 when a command fails or the
commands changed the tree, which makes that evidence stale at once. Requires
git. It needs no approval; run it on the finished candidate, after the
proposal's approval.

With a `Report:`, the path must be one git ignores, such as
`.atipspec/tmp/junit.xml`. `verify` deletes that file before the commands run
and reads it afterwards: a missing report (`test report not found`) or one
modified before the deletion (`predates this verification`, with two seconds
of tolerance) fails the evidence, as does a failed test in it. The evidence
records the report's copy with `fresh: true`.

### `atipspec review`

```text
atipspec review
```

Without a slug, list workspace issues and tasks needing review.

```text
atipspec review --task [ID] [--security] [--passed | --finding TEXT] [--minor TEXT] [--note TEXT]
```

The review of the change of a workspace task, the one of this session without an ID. Alone, it writes in
`.atipspec/tmp/` what a new agent reads: the specification, or the request, and the diff. With a result, it records
it for that content:

- `--passed`: nothing to fix, in the change as its packet showed it: after another edit, write the packet again. After findings on the same content it needs `--note` with the reason.
- `--finding "FILE:LINE what fails"`, repeatable: the work is open again.
- `--minor TEXT`: a note that stops nothing.
- `--security`: the security review, required when a specification changes together with access, data, external input or secrets.
  With a specification, a few signs of external input and of secrets written in the code are detected; ask for it when they miss one.

A change after the review makes it out of date. Who reviewed is what the agent says: AtipSpec does not prove that it
was another one.

```text
atipspec review SLUG [--out FILE]
```

Refuses, without writing anything, while a task is not complete, evidence is
missing or stale, or the contract is violated. Otherwise counts the review
and writes the reviewer packet to `.atipspec/tmp/SLUG-review-packet.md`
(or `--out`): rubric, contract, the living specs in the impact list, the
accepted decisions affecting them, spec, plan, deferred, evidence summary,
files outside the plan's `scope`, the diff against the base (capped at 200 KB,
with `--stat` when truncated) and untracked files; then prints `review N of M`
and the review workflow. A review is counted each time the packet is for
another candidate than the previous packet's, the first included, whatever
`review.md` says: a review that passed counts too, since the CLI cannot tell a
reviewer's verdicts from ones edited afterwards. Once `review_rounds` reviews
are counted for the current approved agreement and the candidate changed again,
it refuses, counting nothing, and asks to present `atipspec check SLUG` to the
user: change the proposal, raise `review_rounds` or stop; `check` reports it as
an error until then. A packet that cannot be built counts nothing.
`check` takes only the review of the last packet counted: a `review.md`
written without running `review` waits for it. The count is in
`review-rounds.json`, which the CLI writes from `accept <slug> proposal` on;
without it, `review` refuses in a guided delivery created since 0.3.0, and
starts at the next packet in one created before 0.3.0, whose `review.md` names a tree of the earlier fingerprint. The diff
shows the stored content: no
textconv filter, and a text file that a local attribute marks as binary, or
UTF-8 text with a NUL byte, is shown as text, each NUL as `␀`; a byte that is
not UTF-8 shows as `�`. A reviewer in an isolated session reads the packet
and writes `review.md` (see [review](../flow/review.md)).

### `atipspec check`

```text
atipspec check SLUG [--json]
```

The gate. Exit 0 green, 1 errors, 2 incomplete. See
[how it works](../getting-started/how-it-works.md#the-gate) for the levels.
It prints the derived status, each finding and the next action; `--json`
prints the same report as data. It fails closed: without git it is an error
(the base commit, contract rules and evidence freshness come from git), and
so is a `.atipspec/framework/` that is not what the installed version installs (see
[`audit`](#atipspec-audit)), which blocks the proposal, the tasks, the build
and the review until `atipspec install --update`. It never runs the
tests: it judges the evidence `verify` wrote and the review the reviewer wrote.
A PASS verdict needs a pointer it can resolve, and `review.md` needs
`reviewer:` and declares its `session:` (see
[review](../flow/review.md#what-the-gate-checks-in-reviewmd)). The `risk` level
in a delivery's `spec.md` changes what it asks (see [risk](../flow/spec.md#risk)).
It shows the delivery's lead time, from its creation to the acceptance of its
result, and warns, without blocking, when it is above `max_age_hours`. In a
guided draft it also lists what the proposal still lacks in the plan and the
contract, and their warnings; when nothing is missing, its one todo is to
present the proposal for approval. Green
is `checked`, and `accepted` once the current result's acceptance is
recorded.

### `atipspec report`

```text
atipspec report SLUG [--format json|markdown|html] [--out FILE]
```

The acceptance dossier the assistant presents for the result's acceptance:
status, the result's approval code while the delivery is `checked`, the kind, the risk and the lead time, the traceability matrix with each
verdict and what its pointer resolved to, the reviewer and the review's
session (with a warning when shared), `Review N of M` once `atipspec review`
has counted a review, approvals, checks, evidence, and the changes from the
base commit: every changed file but the delivery's own folder, with its
status, lines added and removed and whether it is outside the plan's `scope`,
and the diff of those files, `config.yaml`, the contract and decisions
included, as stored, like the packet's. It compares the base with the
candidate tree the evidence, review and result acceptance are bound to,
untracked files included. A file listed as `binary` has no text in the diff,
and the dossier names the binary files the candidate adds or changes: inspect
them in the repository before you accept. It also names, as the review packet
does, the changed files that configure how the tests run and report
(`conftest.py`, `pytest.ini`, `pyproject.toml`, `package.json`, `jest.config.*`
and the like), whose change can alter what the evidence says. The JSON and HTML formats keep up to
200 KB of diff, markdown (the default) up to 50 KB; a longer diff is cut, with
its full size and sha256 and the base to inspect the rest from. The archived
receipt keeps the files and the diff's size and sha256, not its text. `--out`
writes outside the repository, under `.atipspec/tmp/` or in the delivery's
`reports/`, so an export changes nothing the acceptance binds. An archived
delivery's report reads its receipt.

### `atipspec deliver`

```text
atipspec deliver SLUG
```

Requires a green check and the human's acceptance of the current result,
the record `accept SLUG result` writes. Merges the
requirements into the capability's living spec by ID, writes the receipt
`reports/acceptance.json` with `code_tree`, the hash of everything outside
`.atipspec/`, `living_spec`, the digest of the living spec it wrote, and
`living_requirements`, the text of each requirement it lists as written
there, sets `status: delivered`, moves the folder to `archive/` and names
`merge-check` as the step before merging. It does not commit, push or merge.

### `atipspec merge-check`

```text
atipspec merge-check --base REF [--format text|markdown]
```

The gate for a branch before it merges into `REF` (a branch or commit, such
as `origin/main`), run by the assistant before asking for the merge and by
the pull request's CI job. It finds the deliveries the branch changes since its merge
base with `REF`, in the folders under `deliveries/` and `archive/` named as
a slug, lists each with its state and ticket (a table in Markdown, with the
ticket's link), and blocks when:

- an open delivery is not `accepted`;
- a delivery archived in the branch has a receipt without an accepted result
  or without `code_tree` (delivered before 0.3.0), or its `code_tree` differs
  from the code at the head: any change outside `.atipspec/` after `deliver`,
  taking the target branch in (merge or rebase) included. It names the changed
  files when the accepted tree or the archiving commit is available, and says
  how to go on: reopen the delivery by reverting the commit that archived it,
  then verify, review, accept and deliver it again (reverting the files helps
  only with a change of the branch itself), and take the target branch in
  before `deliver` next time. It also blocks a receipt that changed after the commit
  that archived it; one removed and added again, unless the commit before
  holds the delivery open, as after reverting the archive commit to reopen
  it, or an earlier archive added that same receipt; and one whose
  `code_tree` neither the archiving commit nor the one before it holds. So
  rewriting `code_tree` after a change of the code shows, but a receipt is not
  authenticated: a history rewritten coherently, or a reopening faked by hand
  (the archive removed and the delivery restored in one commit, then archived
  again with a receipt written by hand), still passes: `merge-check` detects
  drift, it does not authenticate who accepted;
- the branch changes or removes a delivery archived before it;
- the branch changes a living spec in `specs/` other than through `deliver`
  (the receipt's `living_spec`) or an open guided delivery's approved
  proposal. It compares each requirement too: the head holds it as the merge
  base had it, as the last delivery archived in the branch that lists it wrote
  it (the text its receipt's `living_requirements` records, as the commit
  that archived it added it), or as an open guided delivery lists it, so a
  receipt does not vouch for a requirement its delivery did not list, nor for
  a later edit of one it did, nor for a later edit of the receipt;
- a guided fix archived in the branch, or open in it, lists a requirement that
  the living spec did not hold at the merge base and that no earlier delivery
  of the branch wrote: a fix corrects an accepted requirement;
- the branch changes the contract, or a decision that affects it, and the
  contract's acceptance is not current;
- the branch changes a file outside `.atipspec/` that no delivery it archives
  or leaves open covers, and that `exempt_paths` does not match. A delivery
  covers the files its dossier shows: those that changed between its base
  commit and the head, and those the integration branch changed that the
  branch holds otherwise, put back as the base had them included (see [when
  main moves](../teams.md#when-main-moves)), except those the branch had
  changed before that base. An open delivery's dossier is the one at the
  head, which the acceptance of its result binds: when the delivery puts back
  what the integration branch changed, that acceptance names the merge base,
  so taking the branch in again voids it. An archived delivery's is the one it
  was delivered with, as its receipt lists it, less the files the target branch changed after the
  commit that archived it, which the branch takes back. Code committed before
  `atipspec new`, or changed in a file the delivery changes again, is outside
  it, and so is a change of a
  target branch that is not the integration branch, or of any branch without
  an integration ref, that the branch puts back as the base had it, and any
  code in a branch that touches no delivery or only removes one. A delivery
  archived in the branch whose base commit is not in the history of `HEAD`,
  as in a shallow clone or after a squash or a rebase of the branch, blocks
  too: without it, `merge-check` cannot tell which files the delivery covers,
  and it says that it did not look for code outside the deliveries.
  `exempt_paths`, a list of globs, is read from
  `config.yaml` at `REF`, never from the branch, so a branch cannot exempt its
  own changes: the user decides which files need no delivery, and adds the
  globs on the target branch first. Client files that hold only what AtipSpec
  installs, such as a skill of this version or `.claude/settings.json` with
  only its rules added, do not count;
- the working tree differs from `HEAD`: it judges the committed head;
- `.atipspec/framework/` is not what the AtipSpec version running
  `merge-check` installs (see [`audit`](#atipspec-audit));
- `.atipspec/` is not at the top of the git repository.

Each delivered or accepted delivery's line names the channel `accept`
declared for each local approval: how the command ran, not who approved. A
branch that touches no delivery is ready unless it changes a living spec, the
contract or a file outside `.atipspec/` that `exempt_paths` does not match;
the result lists the files `exempt_paths` let through, and warns when the
branch changes `exempt_paths`, which no approval hashes. It also warns,
without blocking, when the branch relaxes against `REF` a policy of
`config.yaml` among `strict_scope`, `strict_criteria`, `criteria_syntax`,
`review_rounds`, `max_tasks`, `max_requirements`, `max_age_hours`,
`require_proof` and `require_isolated_review`, listed as the proposal lists its policy changes, such as
`review_rounds 3 → 99`, since every delivery started after the merge takes
them and no proposal lists them; and when it adds, changes or removes `overview.md`,
`glossary.md` or a decision, named with each decision's status, since the
agent reads them as context in every phase and no delivery's approval covers
them; and when it changes `adapter.json`, which names the program `atipspec
run` executes and whether its reviews count as isolated, or `teams.json`. When the branch changes the contract or a decision that affects it, the
result shows the contract's acceptance with the channel `accept contract`
declared. It runs no command
from the candidate, only git and file reads,
so a pull-request job runs it without credentials. `--format markdown` prints
the result for a CI job summary. Exit 0 ready, 1 blocked. The pull request's
CI job runs it (see [pull requests](../teams.md#pull-requests)).

### `atipspec ship`

```text
atipspec ship SLUG
```

Ship mode's guide: names the next phase the delivery can enter, why, the stop
point that follows (the proposal's approval, or the spec's for a legacy
delivery, before building; the result's acceptance before `deliver`) and the
command to run. The phase it names always passes its own prerequisites. See
[ship mode](../flow/index.md#ship-mode).

### `atipspec context`

```text
atipspec context GOAL --workspace [--ref ID] [--depth D] [--budget N] [--history]
```

Retrieve scoped context even in a guided project.

```text
atipspec context SLUG [--out FILE] [--summary]
                 [--role guide|analyst|designer|tester|implementer|reviewer] [--task Tn]
```

Prints the material for the delivery with a size summary against
`context_budget`: the contract, the overview, the glossary, the living specs
in the impact list, the accepted decisions that affect them and the
delivery's own files, never the archive. `--out` writes it to a file;
`--summary` prints only the sizes. `--role` adds that role's instruction,
adjusted to the delivery's `risk`, as the runner sends it; `--task` limits the
material to that task and the requirements it covers. The phase commands print
its output.

## Other deliveries

### `atipspec explore`

```text
atipspec explore SLUG [--no-context]
```

Opens the explore phase for a delivery that exists: the model writes a
one-page `brief.md` with the problem, what exists, options and a
recommendation, and stops. See [explore](../flow/explore.md).

### `atipspec fix`

```text
atipspec fix SLUG [--no-context]
```

Opens the fix phase of a delivery created with `--kind fix`: reproduce the
defect, correct the accepted requirement it breaks with a regression
criterion, plan one task, present the proposal. Refuses on a delivery that is
not a fix, and on a fix created before 0.3.0 while the contract's acceptance is
not recorded for its current content. See [fix](../flow/fix.md).

### `atipspec migrate`

```text
atipspec migrate SLUG [--apply]
```

Shows how a legacy delivery becomes a guided one, as a diff, and writes
nothing: its requirements move to `specs/<capability>.md`, `spec.md` lists
them under `requirements` without its empty `## Requirements` heading, and
gets `schema: 2`, `status: draft` and a new `baseline.json`. `--apply` writes
it after backing up the originals and the approval records in
`.atipspec/migrations/<digest>/`. It is not an approval: the delivery returns
to draft and needs its proposal approved. A legacy fix keeps its flow until
it is delivered: `migrate` refuses it. See [legacy deliveries](legacy.md).

## Contract and decisions

### `atipspec contract`

```text
atipspec contract
```

Opens the contract phase: prints the workflow, the rules and the current
`contract.md`. It never refuses. The assistant then presents `atipspec proposal
contract` and records your approval with `atipspec accept contract --code
<code>`. See [contract](../flow/contract.md).

### `atipspec decision`

```text
atipspec decision SLUG --title TITLE [--affects NAME]...
```

Creates `decisions/DEC-nnn-SLUG.md` with status `proposed`. `--affects`
takes capability names, `contract`, `contract:<section>` or `*`; without it the
decision affects everything. A decision that affects the contract or
everything is accepted with the contract: `atipspec accept contract` sets its
status; never edit it by hand.

### `atipspec initiative`

```text
atipspec initiative SLUG --title TITLE
```

Creates `initiatives/SLUG/roadmap.md`; `new --initiative SLUG` lists a
delivery in it.

## Automation

### `atipspec run`

```text
atipspec run SLUG [--resume] [--retry-interrupted] [--budget SECONDS] [--timeout SECONDS] [--max-rounds N]
```

Executes an approved guided delivery through the configured process adapter
and prints its state as JSON; see [the execution
adapter](execution-adapter.md). It needs the proposal accepted for its
current content, otherwise it records `awaiting_approval` and stops; it never
accepts anything. `--budget` limits the elapsed seconds for this approved
version (default 900), `--timeout` each adapter call or verification command
(default 300). `--max-rounds` limits the automatic corrections; it defaults to
`review_rounds` in `config.yaml` less one, as each correction is reviewed
again, and cannot exceed it. The reviews the runner asks for count as
`atipspec review` counts them, and it stops at
`needs_decision` once they are used up. `--resume` continues after you
resolved a reported decision or failure; `--retry-interrupted` retries after
you inspected an interrupted agent mutation. Exit 0 when the state is
`ready_for_acceptance` or `accepted`, 2 for any other state. It refuses a
legacy delivery. The runner
needs a POSIX system (Linux, macOS or WSL) to stop an adapter's processes; elsewhere it
refuses before it reads the delivery or writes anything, and the delivery
continues in the guided conversation, which has the same phases and the same
gate.

### `atipspec adapter`

```text
atipspec adapter
```

Prints, as JSON, what the adapter in `.atipspec/adapter.json` declares and
what the runner provides: whether the review runs isolated, checkpoints, that
it is no background service, and that token and cost metrics are unavailable.
Refuses when no adapter is configured.

## Teams

### `atipspec team`

```text
atipspec team [--fetch] [--json]
```

The board: every open delivery of the working checkout and of each ref
`teams.json` lists (a `*` at the end takes every ref it matches), with its
status, owner, ticket, ref, capability, requirements and dependencies. It
reads local refs only; its first line says when the repository last fetched.
`--fetch` first fetches each remote a `refs/remotes/<remote>/...` entry names,
without prompting for credentials (git and ssh run without a terminal or an
askpass program); a remote that fails gets a warning and the board shows what
it fetched last. `--json` prints the board as data, with each ticket's
`ticket_url`. See [the board](../teams.md#the-board-atipspec-team).

### `atipspec contract-pin`

```text
atipspec contract-pin SLUG NAME --repository NAME --ref REV --path PATH
```

Pins the file `PATH` of another repository's checkout, named in `teams.json`
`repositories` (`system` defaults to `system` in `config.yaml`), at the commit
`REV` resolves to, in the delivery's `contracts.json` under `NAME` with its
digest, and prints that commit. The delivery's context reads the file from
that commit; `check` refuses a pin that names a branch or a tag, or whose
content differs from its digest. `contracts.json` is part of what the
proposal's approval hashes, so pinning again voids it. See [several
repositories](../teams.md#several-repositories).

## Pilots

### `atipspec pilot`

```text
atipspec pilot init NAME
atipspec pilot record NAME --delivery SLUG --cohort baseline|atipspec --source SOURCE --collector WHO
                      [--lead-hours H] --human-review-minutes M --rework-minutes M
                      --escaped-defects N --criteria-total N --criteria-tested N --observation-days N
atipspec pilot report NAME
```

`pilot init` creates an empty real-world evaluation protocol in
`.atipspec/pilots/NAME/`. `pilot record` adds one sourced, complete
observation; unknown values are not entered as zero. For the `atipspec`
cohort, `--lead-hours` may be omitted: it is read from the delivery's archived
receipt, or from the records archived with it, and the observation says so in
`lead_hours_origin`; it is never estimated. The `baseline` cohort needs it
measured. `pilot report` compares the recorded cohorts, with sample sizes,
medians and limitations, and flags unequal observation windows.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | done; for `check`, green; for `merge-check`, ready; for `run`, `ready_for_acceptance` or `accepted` |
| 1 | error; for `check` and `audit`, red; for `merge-check`, blocked; for `verify`, a command failed or changed the tree |
| 2 | `check`: incomplete, work remains; `run`: any state but `ready_for_acceptance` and `accepted` |
| 130 | cancelled from the keyboard |

## Environment

| Variable | Effect |
| --- | --- |
| `GITHUB_TOKEN`, `GITLAB_TOKEN` | `verify` removes them from the commands it runs, with every `ATIPSPEC_` variable, `SSH_AUTH_SOCK`, `GIT_ASKPASS`, the CI job tokens (`CI_JOB_TOKEN`, `ACTIONS_RUNTIME_TOKEN`) and the OIDC request token (`ACTIONS_ID_TOKEN_REQUEST_TOKEN`) |
| `NO_COLOR`, `TERM=dumb` | turn off colors in the terminal output |
| agent markers and `CLAUDE_CODE_ENTRYPOINT` | decide the channel `accept` records; see [environment](configuration.md#environment) |
