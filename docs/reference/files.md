# What each file keeps

Everything is in your project. This is for daily work; [guided delivery has more](layout.md).

```mermaid
flowchart LR
    subgraph G["Committed to Git"]
      S[".atipspec/specs/<br>what the product does"]
      W[".atipspec/workspace.json<br>team settings"]
    end
    subgraph L["Only on your machine"]
      DB[".atipspec/state.db<br>tasks, approvals"]
      IX[".atipspec/index.db<br>code map"]
    end
    S --> IX
```

Specifications and settings go to Git; tasks and the code map stay on your machine.

| Path | Holds | Git |
|---|---|---|
| `.atipspec/specs/` | one page per capability | yes |
| `.atipspec/memory/` | decisions and contracts you record | yes |
| `.atipspec/workspace.json` | repositories, rules, `approvals`, `tdd` | yes |
| `.atipspec/local.json` | where repositories are for you | no |
| `.atipspec/state.db`, `.atipspec/state/` | tasks, requests, approvals, checkpoints, evidence | no |
| `.atipspec/index.db` | the code map, rebuildable | no |
| `.atipspec/tmp/` | test reports and review packets | no |
| `CLAUDE.md`, `AGENTS.md` | a short block | yes |
| `.claude/`, `.codex/`, `.agents/` | hooks, the skill and the client's rules | yes |

## Rebuild or delete

`index.db` can be rebuilt with `atipspec index --rebuild`. Deleting `state.db` or `state/` loses your tasks and approvals.
