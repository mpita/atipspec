# Parar e retomar

O que você deixa pela metade fica registrado, não na conversa.

## Deixar

<div class="chat">
<p class="you"><b>Você</b> Preciso ir. Deixe aí.</p>
<p class="ai"><b>Assistente</b> Pausado. Falta: escrever <code>search()</code> e revisar.</p>
</div>

O assistente pausa a tarefa e anota o que falta. Depois, “continue” a retoma. Estes são os comandos que ele executa:

```bash
atipspec checkpoint --pending "write search in notes.py"
```

```text
Paused      task 1420c334c16a: Let people search their notes by text, ignoring case
Done        file:root:.atipspec/specs/search.md, file:root:notes.py
Left        write search in notes.py
Not passed  criterion, review
Next        atipspec resume 1420c334c16a
```

Quem continua, numa sessão nova ou no outro cliente, recebe o necessário sem voltar a ler o projeto:

```bash
atipspec resume 1420c334c16a
```

```text
Resumed AtipSpec task 1420c334c16a416e804a61632e35d40a (from claude:claude-1)
Work: Let people search their notes by text, ignoring case
What the person asked for, in order:
  1. Let people search their notes by text, ignoring case
  2. Also accept a list of words
Changed so far: file:root:.atipspec/specs/search.md, file:root:notes.py
Pending: write search in notes.py
Stage: implementation. Specification: .atipspec/specs/search.md (agreed). Tests seen failing first: 0. Reviews: none.
  AC-001: when the text is empty, the search returns 0 notes
  AC-002: the search ignores case
Open checks:
  criterion BLOCKED: AC-001: tests/test_search.py::test_empty does not pass in the reports given
  criterion BLOCKED: AC-002: tests/test_search.py::test_case does not pass in the reports given
  review BLOCKED: Nobody reviewed this change: atipspec review --task 1420c334c16a
If they asked only to look, offer: go on with what is left: write search in notes.py; look at what is done; change what was agreed; leave it saved for later. Else go on, and ask nothing.
Approvals did not carry over: the specification stays agreed; risk approvals are asked again. When done: atipspec finish 1420c334c16a --report .atipspec/tmp/junit.xml
```

## Passar do Claude Code para o Codex { #codex }

Um limite de uso ou uma sessão fechada não perde o trabalho. Execute no seu terminal e abra uma sessão nova do Codex no projeto:

```bash
atipspec resume --client codex
```

<div class="chat">
<p class="you"><b>Você</b> Continue a busca.</p>
<p class="ai"><b>Assistente</b> Retomando: a especificação está acordada e os testes falham como esperado. Agora o código.</p>
</div>

## O que vai junto

A especificação, o que você concordou, os testes já vistos falhando, as revisões que faltam e o trabalho pendente. As aprovações de ações delicadas não vão junto: são perguntadas de novo. Arquivos ou branches mudados por outros são informados; se tocarem a tarefa, retomar pede `--reconcile` depois que você revisar.

## Depois da pausa, a mesma sessão retoma antes de editar

Na sessão que pausou, uma edição para o mesmo pedido é recusada até retomar a tarefa; o assistente faz isso sozinho. Olhar, ou servir a página para você, não mexe na pausa.

```text
Task 4b9fcbd637b749fa8dde6e4c34dd3027 is checkpointed. Before editing: atipspec resume 4b9fcbd637b7
```

Um pedido novo recebe a sua própria tarefa. Se há uma especificação pela metade, qualquer edição posterior pergunta antes [se é à parte](other-topic.md). Outra sessão pode editar esses arquivos; eles só ficam reservados se uma pessoa rejeitou o trabalho ou tem uma decisão pendente.
