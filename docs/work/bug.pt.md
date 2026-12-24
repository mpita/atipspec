# Corrigir um bug

Diga o que deveria acontecer e o que acontece.

<div class="chat">
<p class="you"><b>Você</b> A busca falha com maiúsculas: 'te' deveria encontrar 'Tea'.</p>
<p class="ai"><b>Assistente</b> Criei um teste, vi falhar e corrigi. O revisor está olhando agora.</p>
</div>

## O que o assistente faz

Diz em uma linha o comportamento esperado, escreve um teste que falha, corrige o código e roda o teste de novo. Depois um agente novo revisa a mudança. Você só é perguntado se a correção for arriscada.

## Quando a revisão encontra algo

O achado reabre o trabalho e bloqueia o fim:

```text
failed  task 0512fc6ddcba  risk MODERATE  stage implementation
Failures (1)
  - The review found: notes.py:6 an empty note list with None text raises. Fix it and review again: atipspec review --task 0512fc6ddcba
Specs       search.md AC-001: notes.py changed and it did not: check it
```

O assistente não pode simplesmente aprovar essa mesma versão. Se achar que um achado não é real, precisa dizer por quê:

```text
AtipSpec: error: The change is the one with those findings. Fix it and review again; if they are not real, say why: atipspec review --task 0512fc6ddcba --passed --note "why"
```

## Depois da revisão

Qualquer edição posterior exige nova revisão:

```text
  - The work changed after its review: atipspec review --task 0512fc6ddcba
```
