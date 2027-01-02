# Compatibilidade

A partir da 1.0.0, o AtipSpec segue o [versionamento semântico](https://semver.org).

## O que continua igual dentro da 1.x

- **O que você escreve:** especificações, `.atipspec/decisions/`, `.atipspec/memory/`, `workspace.json`, `local.json` e entregas guiadas. Uma versão posterior lê todos.
- **Os comandos e as opções** da [referência da CLI](cli.md), e os seus códigos de saída. O texto que imprimem pode mudar: os scripts usam `--json`.
- **Os campos destas saídas JSON:** `verify`, `finish`, `task show`, `tasks`, `approvals`, `doctor` e `status --format json`. Campos novos podem aparecer.
- **O que aconteceu na sua máquina:** tarefas, decisões, pontos de controle e evidências continuam depois de uma atualização.

## O que pode mudar

O índice, os arquivos internos de `.atipspec/state/` e `.atipspec/tmp/`, os textos e os nomes das verificações internas, os sinais que encontram um risco, e os hooks, blocos e skills que o `init` escreve e atualiza.

## Colegas com versões diferentes

Um projeto funciona com várias versões 1.x ao mesmo tempo. O que uma posterior escreveu nunca é desfeito por uma anterior. Se um arquivo usa algo que a sua versão não conhece, o AtipSpec para e diz isso, porque continuar poderia ser continuar sem uma regra:

```text
AtipSpec: error: .atipspec/workspace.json: The setting future is not known here: it may be of a later AtipSpec than this one (1.0.1). If a teammate uses it, update yours: uv tool install --upgrade atipspec. If not, correct it. Nothing runs until then
```

[O que foi decidido](artifacts.md#decisions) é uma página de texto que a 1.0 também lê. Ali é dado ao assistente como decidido, seja quem for que o escreveu, e o assistente pode mudá-lo sem perguntar a ninguém: a 1.1 diz então que não consta nenhum sim a esse texto. O que espera em `.atipspec/drafts/` nunca está no Git, por isso não chega a nenhum colega.

Numa mesma máquina, use uma só versão: duas que leem os arquivos de formas diferentes leem o projeto inteiro de novo cada vez que a outra trabalha.

## As suas tarefas quando o programa muda { #copies }

Se uma versão guarda as suas tarefas de outra forma, ela faz antes uma cópia, em `.atipspec/state/copies/`, confere-a e atualiza as tarefas num só passo. Se for interrompida no meio, ou não houver espaço para a cópia, nada muda.

Para ver as cópias, ou pôr uma de volta:

```bash
atipspec workspace restore
atipspec workspace restore 20270110T091500-before-update-3f2a1b.db
```

Só uma pessoa põe uma de volta, no terminal dela. O que havia também é copiado. Para voltar a uma versão anterior, ponha a cópia de volta e instale essa versão antes de abrir o seu assistente.

Uma tarefa que começou com uma versão 1.x pode terminar com outra, anterior ou posterior. Só se perde um aviso quando a 1.0 termina uma tarefa que a 1.1 começou: que o código de uma especificação mudou e a página dela não. Esse aviso nunca parou uma tarefa. E se a [mudança de algo decidido](artifacts.md#decisions) espera o seu sim, a 1.0 a toma por uma especificação não terminada: pergunta se o trabalho é à parte de `.atipspec/specs/NAME.md`, um arquivo que não existe. Diga que sim: o rascunho fica como estava, para quando você voltar.

## Versões anteriores

Os projetos da 0.3.1 funcionam: execute `atipspec install --update` num guiado. Os projetos das versões candidatas da 0.5.0 e da 1.0.0 funcionam: execute `atipspec init`. As versões de desenvolvimento que nunca foram publicadas não são lidas; se uma deixou um índice, ele é guardado em `.atipspec/tmp/`.
