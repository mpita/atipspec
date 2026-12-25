# Concordar uma especificação

Uma especificação é uma página por capacidade que diz o que o produto faz.

## A página

Fica em `.atipspec/specs/CAPABILITY.md`. Seções: objetivo, fora do escopo, onde se encaixa, riscos e critérios. Cada critério diz qual teste o comprova e qual código o faz. `- AC-003 [manual]: texto` marca um critério que só uma pessoa confere; não tem teste.

```markdown
---
capability: search
---
# Search

## Goal

People find a note by its text.

## Out of scope

Spelling mistakes.

## Where it fits

`notes.py`, used by the command line. It changes no contract.

## Risks

Slow with many notes.

## Requirements

### REQ-001: Find notes

- AC-001: when the text is 'Tea', a search shall return the note 'Tea'
  - Test: tests/test_search.py::Search::test_finds
  - Code: notes.py
- AC-002: when the text is empty, a search shall return 0 notes
  - Test: tests/test_search.py::Search::test_empty
  - Code: notes.py
```

## Antes, as dúvidas { #define }

Antes de escrever a página, o assistente olha o projeto e pergunta a você, uma vez e tudo junto, só o que muda o resultado, com opções e uma sugestão. Se não há dúvidas, não pergunta nada.

<div class="chat">
<p class="you"><b>Você</b> Deixe as pessoas buscarem nas notas.</p>
<p class="ai"><b>Assistente</b> Uma coisa muda o resultado: deve encontrar “Chá” se digitarem “chá”? Sugiro que sim.</p>
<p class="you"><b>Você</b> Sim.</p>
</div>

## A pergunta

Escrever a página não pergunta nada. A primeira mudança em outro arquivo, sim:

<div class="chat">
<p class="you"><b>Você</b> Deixe as pessoas buscarem nas notas.</p>
<p class="ai"><b>Assistente</b> Escrevi a especificação. O seu cliente vai mostrá-la e perguntar antes de eu escrever os testes.</p>
</div>

```text
Do you agree the specification before the code is written?
Risk: LOW
Specification: .atipspec/specs/search.md (new, 2 criteria)
  + AC-001: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
  + AC-002: when the text is empty, a search shall return 0 notes (REQ-001)
  | ### REQ-001: Find notes
  | Out of scope: Spelling mistakes.
Goal: People find a note by its text.
Where it fits: `notes.py`, used by the command line. It changes no contract.
Risks: Slow with many notes.
Proposed: edit on .atipspec/specs/search.md, tests/test_search.py
Situation: Let people search their notes
AtipSpec task 892a017a9151
```

Numa pergunta, `+` é novo, `~` alterado (com `before:`), `-` removido e `|` outra linha da página. `[manual: no test]` é um critério que só uma pessoa confere; `[names no test]` ou `[names no code]`, um que não diz qual.

## No Codex { #codex }

O Codex não consegue perguntar sobre a edição de um arquivo. O AtipSpec recusa a edição com o mesmo texto e estas instruções. O assistente mostra a você e executa o comando de aprovação; o Codex pergunta sobre esse comando (as regras dele são um recurso experimental).

```text
Show this to the person and wait for their answer. If they agree, run exactly this, alone: atipspec approve 0fbf255be3a6
The client then asks them, and only that answer counts: you must not decide for them.
If they ask for a change, edit the page: it is asked again.
If it is refused, they decide in their terminal: atipspec task approve|changes|redirect|scope|reject|cancel 0fbf255be3a6
```

## Mudar depois

Só pergunta de novo quando muda o que a página pede, e você vê só isso. Mudanças no objetivo, nos riscos ou nos links para testes e código não são perguntadas.

```text
Specification: .atipspec/specs/search.md (changed: criteria 1 changed)
  ~ AC-001: when the text is 'Tea', a search shall return the note 'Tea', whatever its case (REQ-001: Find notes)
    before: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
Where it fits: `notes.py`, used by the command line. It changes no contract.
```

## Se quiser outra coisa

Diga no chat. O assistente edita a página e você é perguntado de novo. Uma página que você nunca aprovou e não quer pode ser simplesmente apagada.

## Vale saber

Uma ação perigosa nunca faz parte dessa resposta: é perguntada antes e separadamente. Uma página longa demais para mostrar inteira é devolvida para ser encurtada. Se muda um contrato usado por outros repositórios, a pergunta os nomeia.
