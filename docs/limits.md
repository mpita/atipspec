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

`bash deploy.sh`, `npm exec` or `pip install` of an address do what they do. Also: a command encoded or built on the same line, and work lost without a deletion (`mv`, `truncate`, `: > file`). Git shows that if it was committed.

## Build folders

Deleting `dist`, `build`, `out`, `target` and similar folders that Git ignores asks only if something inside looks like a person's: a database, a document, a key. Images or JSON written by hand are deleted without a question.

## Commands left running

What changes while a command can still write is nobody's starting point, in any session or client: it goes to a task or to the next `finish`. This counts for one in the background (`&`, `nohup`, `docker … -d`, or left there by your client) and for one whose end was never reported. One in the background is watched until a day passes with no sign of its session; one without a known end is forgotten when the response stops, if it changed nothing. Two things are not seen: a program that leaves another one running without saying so on its line, and what you change by hand with no task open and nothing running, which is where the next work starts.

What you or a program change while a task is open is named and not asked, unless it deletes a file, weakens a test or changes something that always needs a person, such as access or infrastructure. A yes to a push or another command holds although a server or you write files before it runs, if the commit and the branch are the same; anything else that the assistant runs or edits first takes it back.

## Who did it is not proven

The assistant says another agent reviewed; AtipSpec checks which content, not who. An approval is a record, not a signature: a client hook or callback can answer the prompt, and AtipSpec cannot tell. The terminal check is a barrier, not a guarantee: a process cut loose from its client, such as one in its own `tmux`, looks like yours. A command that hides `approve` on purpose (`app?ove`, `${X#x}`, an encoded text, a script written in one call and run in another) is not recognised. A test report does not prove who ran it, nor that its tests are about what changed: any report whose tests passed is enough outside a specification. It does not say on which branch they ran either.

## Tests in other languages

Only Python, JavaScript and TypeScript are read test by test. In Go, Java, Kotlin, C#, PHP, Ruby and Rust lines are compared: to leave tests out by their group (`@Tag`, `[Trait]`, `#[Group]`) is not seen, nor is what `#[should_panic]` expects, and joining several tests in a table asks.

## Not proven in daily use

This version was tested with simulated client sessions. An earlier candidate was used once with the real Claude Code and Codex; this one has not been validated with real ones in everyday work. Approving in the chat from Codex relies on its rules, an experimental feature, and on a setting that Codex writes in the file of the session, in a format that can change: if AtipSpec cannot read it, you decide in your terminal.

## When a response ends without a check

AtipSpec asks the assistant once to check what it changed, and tells you only if it did not. It relies on how each client continues a response, and we have not tried it with the real ones in this version. If the assistant ends with a question for you, nothing is said.

## Signs, not analysis

Access, secret and external-input detection use short lists of signs. Broken links between specification and code are detected; wrong text is not. The line that says what a feature lacks looks for new files and new names of functions or classes: one written inside a function that was there is not noticed.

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
