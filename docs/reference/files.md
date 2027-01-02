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
| `.atipspec/decisions/` | [what was decided](artifacts.md#decisions), one page for each thing | yes |
| `.atipspec/drafts/` | what is proposed and you have not accepted yet: specifications and, in `decisions/`, what is decided | no |
| `.atipspec/memory/` | decisions and contracts you record with `atipspec workspace remember` | yes |
| `.atipspec/workspace.json` | repositories, rules, `approvals`, `tdd` | yes |
| `.atipspec/local.json` | where repositories are for you | no |
| `.atipspec/state.db`, `.atipspec/state/` | tasks, requests, approvals, checkpoints, evidence | no |
| `.atipspec/state/copies/` | copies of your tasks, made before an update changes their form | no |
| `.atipspec/index.db` | the code map, rebuildable | no |
| `.atipspec/tmp/` | test reports and review packets | no |
| `CLAUDE.md`, `AGENTS.md` | a short block | yes |
| `.claude/`, `.codex/`, `.agents/` | hooks, the skill and the client's rules | yes |

## Rebuild or delete

`index.db` holds only what can be read again: AtipSpec updates it by itself, and you can delete it at any time. Deleting `state.db` or `state/` loses your tasks and approvals. An update that changes `state.db` [makes a copy first](compatibility.md#copies).

## What each task keeps

How your project was when it began, to say later what changed: about 120 bytes for each file, some 50 for each specification, and 12 more for each `Code` link in it. It does not copy your specifications, because the commit where it began has them. Where there is no commit yet, it copies them: make the first one before you write many.
