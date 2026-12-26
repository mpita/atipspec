# Teams and several repositories

What the team shares travels through Git. What runs on your machine stays there.

## What to commit

`.atipspec/` (the ignored parts are already excluded), the client folders, `CLAUDE.md` and `AGENTS.md`. See [files](reference/files.md). A teammate runs `atipspec init` in their clone. Their approvals are their own.

After an update, one person runs `atipspec init` and commits the changes: any clone gives the same result. What a later version wrote, an earlier one leaves as it is.

If a command changes `workspace.json`, the next `finish` asks you. What a teammate's commit or another branch brings in it does not ask.

## Several repositories

Run `atipspec init` in the common folder, then register each one. The knowledge repository goes first:

```bash
atipspec workspace register project-context project-context --knowledge
atipspec workspace register identity-service identity-service --team backend
atipspec workspace register frontend frontend --depends identity-service
atipspec sync
atipspec impact repo:identity-service
```

A folder of one repository can be registered apart too: what a teammate changes in it is told by the history of the whole repository. A worktree made with `git worktree add` works as any other clone, with its own tasks. A repository that is not cloned stays visible as absent. To share the setup when the root is not in Git, see `atipspec workspace share` in the [reference](reference/cli.md#atipspec-workspace).

## Contracts between repositories

When a specification changes a contract, the question names the other repositories that use it. Each one is changed separately, with the contract as the boundary.

## Protect integration

Local checks are not a merge gate. Use protected branches, required reviews and CI. Your pipeline can [check the agreed criteria](company.md#ci) with its own test results. Guided delivery also has `merge-check`: see [teams and scale](teams.md).
