# What it does not guarantee

AtipSpec avoids accidents and keeps a record. **It is not a security boundary.** Use your client's sandbox, a container, protected branches and CI for that.

## It sees what the client sends

Only tool calls that reach its hooks. A client without hooks, or with hooks off, is not watched. Commands are read, not sandboxed.

## Secrets by indirect paths

Reading a credentials file by name is refused. A script that names one asks you, and if you agree it can read it; it is refused when the same code also uses the network. These are not seen: `grep -r PASSWORD .`, `tar czf - .`, `docker compose config`, a library that loads `.env` by itself, or a name put together piece by piece. `init` also adds rules to `.claude/settings.json` so Claude Code's own tools do not read `.env`, `.env.local`, `.env.development`, `.env.production`, `.env.test`, `.envrc`, `.netrc`, `.npmrc`, `.pypirc`, `~/.aws`, `~/.gnupg`, `~/.git-credentials`, `~/.kube/config` or `~/.docker/config.json`. The hooks also refuse `~/.ssh` and other `.env.*` files such as `.env.staging` (templates such as `.env.example` can be read). Codex has no such rules written; its hooks refuse the same files. `atipspec disconnect claude` removes only the rules AtipSpec added, and `init` does not put back one you deleted in that clone.

## Tools that are not on the list

Many commands run without asking. Some of them:

- They publish or deploy: `mvn deploy`, `gradle publish`, `gem push`, `yarn npm publish`, `docker compose push`, `npm unpublish`, `argocd app sync`.
- They change, delete or send something elsewhere: `aws ec2 terminate-instances`, `gh api -X DELETE`, `redis-cli FLUSHALL`, `rclone copy`, `psql < file.sql`, `mail`, and `ssh` to another machine, unless its line names something grave such as `rm`.
- They stop things here: `kill`, `reboot`.
- They print a secret: `gh auth token`, `kubectl get secret -o yaml`, `cat ~/.config/gh/hosts.yml`.

## Scripts hide their steps

`bash deploy.sh`, `npm exec` or `pip install` of an address do what they do. One that writes your files without naming them on its line is seen when it ends, and not before: if the specification was not agreed yet, that command got ahead of your answer, and the next one waits for it. Also: a command encoded or built on the same line, and work lost without a deletion (`mv`, `truncate`, `: > file`). Git shows that if it was committed.

## Sensitive code, before it is written { #before }

A [rule that asks before](decide/approve.md#before) is about what each call says that it writes. This is what it is worth, with nothing on top:

| What writes the file | Claude Code | Codex |
| --- | --- | --- |
| The editor, or a patch | It does not run until you authorize it, in the chat | The same. Codex does not say who writes in its chat: your yes there is kept as that |
| A command that names its files | The same | The same |
| Code on the line that does not say them | It does not run. The assistant uses its editor | The same |
| A program that decides them: a generator, a formatter, `./script` | It asks for permission, for that exact command, and again if a program or configuration that it may run changes. A yes lets it write in any file | The same, in its prompt or in your terminal |
| Tests, builds and servers with a usual name (`npm test`, `pytest`, `npm run build`, `make test`) | They run. If one writes a sensitive file it is seen when it ends, and nothing else is written until you decide | The same |
| A tool that does not reach the hooks, a program that was already running, or yourself | It is seen later, or at the end | The same |

Under `usage.context`, `decisions` counts the questions that were asked and resolved, and the actions that were refused. A question that is shown again is the same one, and one answer can cover several. `mean_ms` is how long it took to ask or to refuse, without the start of the program. `measured.cache_reports` counts reports that distinguish cached from uncached input. Cached tokens are already part of input.

To restore a file is not to have asked before, so AtipSpec does not offer it as such. What code opens, in a file that said nothing of access, is known by its content: only the editor says it before. To close the rest, use what the system enforces: [the sandbox](#sandbox), a container, or `CODEOWNERS` in your repository. A program started with `node -r` or `ruby -r` is not asked about: what it writes is seen when it ends.

Once you authorized that code and the work is checked, you are not asked to accept it at the end: the tests, and the reviews of its code and its security by other agents, take the place of your look. AtipSpec knows which content each review was about, and not how well it was read. If you want to see every such change yourself before it ends, give the rule the level `HIGH`: it is then accepted at the end.

## Build folders

Deleting `dist`, `build`, `out`, `target` and similar folders that Git ignores asks only if something inside looks like a person's: a database, a document, a key. Images or JSON written by hand are deleted without a question.

## Commands left running

What changes while a command can still write is nobody's starting point, in any session or client: it goes to a task or to the next `finish`. This counts for one in the background (`&`, `nohup`, `docker … -d`, or left there by your client) and for one whose end was never reported. One in the background is watched until a day passes with no sign of its session; one without a known end is forgotten when the response stops, if it changed nothing. Two things are not seen: a program that leaves another one running without saying so on its line, and what you change by hand with no task open and nothing running, which is where the next work starts. Neither is what a line changes after the `finish` or the `checkpoint` that is in that same line.

What you or a program change while a task is open is named and not asked, unless it deletes a file, weakens a test or changes something that always needs a person, such as access or infrastructure. A yes to a push or another command holds although a server or you write files before it runs, if the commit and the branch are the same; anything else that the assistant runs or edits first takes it back.

## Who did it is not proven

The assistant says another agent reviewed; AtipSpec checks which content, not who. An approval is a record, not a signature: a client hook or callback can answer the prompt, and AtipSpec cannot tell. The terminal check is a barrier, not a guarantee: a process cut loose from its client, such as one in its own `tmux`, looks like yours. A command that hides `approve` on purpose (`app?ove`, `${X#x}`, an encoded text, a script written in one call and run in another) is not recognised. A test report does not prove who ran it, nor that its tests are about what changed: any report whose tests passed is enough outside a specification. It does not say on which branch they ran either.

That you wrote a yes is known from what Claude Code writes in the file of the session about who sent each message. No document of it says so, and it may change: without it, the client asks you itself. Codex does not say it: a program that drives your session through its own interface, and not through a command of the assistant, would look like you. If your editor writes something of its own before what you send, your yes arrives with it and is not taken as one: give it in your terminal.

In Codex, that holds for every yes in its chat: to a specification, to a result, to sensitive code, to a push and to a deletion. Each one is recorded as a yes in the chat of Codex, and never as yours for sure. The assistant is refused the ways to decide for you that AtipSpec can read on a line: its own command, and code on the line that loads this program, in the ways to start an interpreter that AtipSpec reads. A program that it writes and then runs, or code started in a way that AtipSpec does not read, is not seen, and could make that yes. That is so for any place where you answer, your terminal included: it is a barrier, and not a proof. And AtipSpec reads the line of a push, not the settings of Git. The assistant is asked before it writes one that changes what a push sends or where; but a setting that was already there, in the repository or in your own configuration of Git, can make the same line do more than it says, wherever you answer it. If that is not enough for a project, answer in your terminal, or choose "Ask for approval" in Codex. That the assistant looked at something is known from a file that exists and is recent, not from what it shows.

A specification that you accepted changes only with your yes when the assistant proposes it in a draft or writes it with its editor. A line of a shell that writes it and commits it at once does not run. What Git brings stays in its place and counts as the specification from then on: what comes from a remote is not asked, and what was made in this clone (a branch that is merged, a stash, a cherry-pick) is. What it leaves mixed and without a commit, as `git merge --squash`, `git cherry-pick -n` or `git stash pop` do, may go to the draft: your assistant is told, and nothing is lost. A page counts as one that Git brought also when a program writes it and commits it without the line saying so: commit what you accept.

All of that is so for [what was decided](reference/artifacts.md#decisions) too, and two things more. Your yes to it is recorded on this machine: in another clone AtipSpec says that no yes is on record. And it is known what each decision says, not whether something goes against it: nobody but whoever reads it can tell.

## Tests in other languages

Only Python, JavaScript and TypeScript are read test by test. In Go, Java, Kotlin, C#, PHP, Ruby and Rust lines are compared: to leave tests out by their group (`@Tag`, `[Trait]`, `#[Group]`) is not seen, nor is what `#[should_panic]` expects, and joining several tests in a table asks.

That a test was seen failing shows that it can fail, and not that it fails for the right reason: the test of a criterion that [was already so](quality/tests.md#already) fails because the assistant made it expect the opposite. Whoever reviews the change is given the list of those.

## Not proven in daily use

While it was being made, this version was used in short runs with the real Claude Code and Codex, always on copies of one small project, and what they showed was corrected. Nobody has used it in their daily work yet, and no team has. The rest is tested with simulated sessions, that repeat what each client really writes: a simulated session is not a real one. If AtipSpec cannot tell who writes, the client asks you.

## When a response ends without a check

AtipSpec asks the assistant once to check what it changed, and tells you only if it did not. If the assistant asks you to accept something without having shown it whole, AtipSpec sends it back once to show it. It relies on how each client continues a response.

## Signs, not analysis

Access, secret and external-input detection use short lists of signs. Broken links between specification and code are detected; wrong text is not. The line that says what a feature lacks looks for new files and new names of functions or classes: one written inside a function that was there is not noticed.

Who uses a file comes from what the others import, in Python, JavaScript and TypeScript. When that cannot be known by reading, because part of the name is put together while the program runs or there are two files that it could be, it is told as something that could use it. What only a build tool, reflection or a call through the network joins is not seen. In JavaScript and TypeScript who gets something with no import, by a tool that AtipSpec does not know, is not named. The [reference](reference/cli.md#what-an-import-names) says what is followed.

A file is read again when its size or its dates change. On Windows, a program that writes another text of the same length and puts the earlier date back is not seen.

A test is asked for when a change alters something that another file already used. A comment or something new that nobody uses yet asks for none, and neither does code that no other file imports, although a framework finds it by its folder or somebody calls it by its name. [What a change alters](reference/cli.md#what-a-change-alters) says what is seen and what is not. That a test passed does not say that it checks what changed.

## Across clones and machines

A feature left half done here and finished by someone in their clone may still look half done here. Coordination is per machine; teams share through Git. A commit is a teammate's when a branch of a Git remote has it and it was not made here. Your own pull request, integrated there by squash or rebase, comes back as one of theirs. Commits that arrive another way (`git cherry-pick`, `git merge --squash`, a pull from a folder or a bare address, `gh pr checkout`) count as yours, and it asks. It also asks when a merge joins your change and theirs in the same test or check. That history is local: a script or a background process that forges it can make a weakened test look like a teammate's change, or skip the agreement of a specification. Integration into protected branches is up to your repository rules.

## Turn on the sandbox { #sandbox }

A sandbox limits what commands can write and reach on the network. AtipSpec does not turn it on. We have not tested every AtipSpec flow inside one.

**Claude Code.** Type `/sandbox` and pick a mode, or put this in your settings. It runs on macOS, Linux and WSL2 (Linux needs `bubblewrap` and `socat`):

```json
{
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false
  }
}
```

Commands can still read most files; deny more with `sandbox.credentials`. Its [own documentation](https://code.claude.com/docs/en/sandboxing) says it is not a security boundary either, and recommends a container or virtual machine to isolate Claude Code itself.

**Codex.** `workspace-write` keeps edits inside the workspace and the network off by default. Set it in `config.toml` or pass `--sandbox workspace-write`:

```toml
sandbox_mode = "workspace-write"
approval_policy = "on-request"
```

See the [sandboxing](https://learn.chatgpt.com/docs/sandboxing) and [approvals](https://learn.chatgpt.com/docs/agent-approvals-security) pages.
