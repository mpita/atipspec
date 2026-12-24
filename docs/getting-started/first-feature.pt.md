# Sua primeira funcionalidade

Uma funcionalidade é um acordo, e depois o assistente vai até o fim.

```mermaid
flowchart TD
    A[Você pede] --> B[Especificação]
    B --> C{Concorda?}
    C -->|mude| B
    C -->|sim| F[Teste falhando e código]
    F --> G[Revisão]
    G --> H[Pronto]
```

Você pede; a especificação muda até você concordar; depois vêm o teste que falha, o código, a revisão e o fim.

## 1. Peça

<div class="chat">
<p class="you"><b>Você</b> Deixe as pessoas buscarem nas notas.</p>
<p class="ai"><b>Assistente</b> Aqui está a especificação. Dois critérios; erros de digitação ficam fora.</p>
</div>

O assistente escreve uma página por capacidade em `.atipspec/specs/`. Dá para ler sem ler código.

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

## 2. Concorde uma vez

Antes de mudar outro arquivo, o seu cliente mostra isto e pergunta:

```text
Do you agree the specification before the code is written?
Proposed: edit on .atipspec/specs/search.md, tests/test_search.py
Risk: LOW
Situation: Let people search their notes
Specification: .atipspec/specs/search.md (new)
Goal: People find a note by its text.
Where it fits: `notes.py`, used by the command line. It changes no contract.
Risks: Slow with many notes.
  + AC-001: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
  + AC-002: when the text is empty, a search shall return 0 notes (REQ-001: Find notes)
  | ### REQ-001: Find notes
  | Out of scope: Spelling mistakes.
AtipSpec task 892a017a9151
```

!!! note "Se você usa o Codex"

    O AtipSpec recusa a edição em vez de perguntar. O assistente mostra este texto e você aprova com `atipspec approve ID`. Veja [no Codex](../work/specification.md#codex).

## 3. Testes primeiro

Para cada critério o assistente escreve um teste, executa, vê falhar, escreve o código e vê passar. Você não faz nada. [Mais](../quality/tests.md).

## 4. Outro agente revisa

Se ele tentar terminar sem revisão, o AtipSpec recusa:

```text
failed  task 892a017a9151  risk MODERATE  stage review
Failures (1)
  - Nobody reviewed this change: atipspec review --task 892a017a9151
Checked  criterion x2, JUnit
```

```text
Packet      .atipspec/tmp/review-892a017a9151.md (3 files)
Next        start a new agent that reads only that file, then record what it says: atipspec review --task 892a017a9151 --passed
Or          atipspec review --task 892a017a9151 --finding "FILE:LINE what fails"
```

## 5. Terminar

Depois da revisão e dos testes passando:

```text
passed  task 892a017a9151  risk MODERATE  stage done
Checked  criterion x2, review, JUnit
Next        nothing left to verify
```

## O que você ganha

O código, um teste por critério, uma revisão e uma página que diz o que a funcionalidade faz. Faça commit quando quiser; o AtipSpec não faz commit, push nem merge por você.

Próximo: [pedir mudanças](../work/change.md) ou [mudar a especificação](../work/specification.md).
