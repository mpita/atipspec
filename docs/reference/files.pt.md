# O que cada arquivo guarda

Tudo fica no seu projeto. Isto é o trabalho diário; a [entrega guiada tem mais](layout.md).

```mermaid
flowchart LR
    subgraph G["No Git"]
      S[".atipspec/specs/<br>o que o produto faz"]
      W[".atipspec/workspace.json<br>ajustes da equipe"]
    end
    subgraph L["Só na sua máquina"]
      DB[".atipspec/state.db<br>tarefas, aprovações"]
      IX[".atipspec/index.db<br>mapa do código"]
    end
    S --> IX
```

Especificações e ajustes vão para o Git; tarefas e o mapa do código ficam na sua máquina.

| Caminho | Guarda | Git |
|---|---|---|
| `.atipspec/specs/` | uma página por capacidade | sim |
| `.atipspec/memory/` | decisões e contratos que você registra | sim |
| `.atipspec/workspace.json` | repositórios, regras, `approvals`, `tdd` | sim |
| `.atipspec/local.json` | onde ficam os seus repositórios | não |
| `.atipspec/state.db`, `.atipspec/state/` | tarefas, pedidos, aprovações, pontos de controle, evidências | não |
| `.atipspec/index.db` | o mapa do código, reconstruível | não |
| `.atipspec/tmp/` | relatórios de teste e pacotes de revisão | não |
| `CLAUDE.md`, `AGENTS.md` | um bloco curto | sim |
| `.claude/`, `.codex/`, `.agents/` | hooks, a skill e as regras do cliente | sim |

## Reconstruir ou apagar

`index.db` é reconstruído com `atipspec index --rebuild`. Apagar `state.db` ou `state/` perde tarefas e aprovações.
