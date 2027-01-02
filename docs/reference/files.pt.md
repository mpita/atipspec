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
| `.atipspec/decisions/` | [o que foi decidido](artifacts.md#decisions), uma página para cada coisa | sim |
| `.atipspec/drafts/` | o que se propõe e você ainda não aceitou: especificações e, em `decisions/`, o que se decide | não |
| `.atipspec/memory/` | decisões e contratos que você registra com `atipspec workspace remember` | sim |
| `.atipspec/workspace.json` | repositórios, regras, `approvals`, `tdd` | sim |
| `.atipspec/local.json` | onde ficam os seus repositórios | não |
| `.atipspec/state.db`, `.atipspec/state/` | tarefas, pedidos, aprovações, pontos de controle, evidências | não |
| `.atipspec/state/copies/` | cópias das suas tarefas, feitas antes de uma atualização mudar a forma delas | não |
| `.atipspec/index.db` | o mapa do código, reconstruível | não |
| `.atipspec/tmp/` | relatórios de teste e pacotes de revisão | não |
| `CLAUDE.md`, `AGENTS.md` | um bloco curto | sim |
| `.claude/`, `.codex/`, `.agents/` | hooks, a skill e as regras do cliente | sim |

## Reconstruir ou apagar

`index.db` só guarda o que pode ser lido de novo: o AtipSpec o atualiza sozinho, e você pode apagá-lo a qualquer momento. Apagar `state.db` ou `state/` perde as suas tarefas e aprovações. Uma atualização que muda `state.db` [faz antes uma cópia](compatibility.md#copies).

## O que cada tarefa guarda

Como o seu projeto estava quando ela começou, para dizer depois o que mudou: uns 120 bytes por arquivo, uns 50 por especificação e mais 12 por link `Code` que ela tenha. Não copia as suas especificações, porque o commit em que ela começou as tem. Onde ainda não há nenhum commit, copia-as: faça o primeiro antes de escrever muitas.
