# Concordar uma especificação

Uma especificação é uma página por capacidade que diz o que o produto faz.

## A página

Fica em `.atipspec/specs/CAPABILITY.md`. Seções: objetivo, fora do escopo, onde se encaixa, riscos e critérios. Cada critério diz qual teste o comprova e qual código o faz. `- AC-003 [manual]: texto` marca um critério que nenhum teste comprova; [uma pessoa o aceita](../quality/tests.md#manual).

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

## A proposta { #proposal }

O assistente escreve um rascunho e o mostra a você no chat, com frases normais. O que você aceitou antes fica como está: o que `.atipspec/specs/` pede só muda com o seu sim.

<div class="chat">
<p class="you"><b>Você</b> Quero que se possa buscar nas notas.</p>
<p class="ai"><b>Assistente</b> Isto é o que proponho. Buscar “Chá” encontra a nota “Chá”. Uma busca vazia não encontra nada. Erros de ortografia ficam de fora. Aprovamos esta especificação?</p>
<p class="you"><b>Você</b> Que encontre também “chá”.</p>
<p class="ai"><b>Assistente</b> Adicionado: encontra com maiúsculas ou sem elas. Aprovamos esta especificação?</p>
<p class="you"><b>Você</b> Sim, pode começar.</p>
<p class="ai"><b>Assistente</b> Aceita e salva. Começo pelos testes.</p>
</div>

- O rascunho é `.atipspec/drafts/CAPABILITY.md`. O Git nunca o pega.
- O AtipSpec confere que mostraram a você todos os critérios, quais não têm teste, o que é tirado e quem olha o resto. O que fica de fora é dado assim ao assistente, para que não o mostre a você como algo que será feito. Se uma página muda e ninguém vai olhá-la, a proposta diz isso, e você pode responder que você a olha ou que o assistente a olhe. Depois disso, a uma mensagem posterior basta terminar com a pergunta. Se algo disso muda, é mostrado outra vez.
- Um rascunho é a especificação inteira com a mudança. Se deixa de fora algo que você tinha aceitado, o assistente é avisado antes de você ver, uma vez, e devolve isso ao lugar, a não ser que você tenha pedido. O que você lê como “Deixa de ser pedido” vai embora com o seu sim.
- Quando um critério muda ou vai embora, o teste que ele tinha sobra. Você o lê na proposta, com o nome, e o seu sim vale também para removê-lo: não perguntam de novo no fim. Vale para esse teste e para nenhum outro. Se não está claro qual é, ele não é nomeado e perguntam a você no fim.
- O que você aceitou conta também antes do commit. Voltar ao que o último commit tem é uma mudança como qualquer outra: mostram a você o que vai embora. O mesmo se a especificação muda de nome; e um rascunho que escreve duas vezes um número é devolvido.
- Com o seu sim, o próprio AtipSpec salva a especificação, guarda as suas palavras com esse conteúdo exato, e o assistente continua sozinho.
- Se o assistente escrever direto na especificação, o AtipSpec passa isso para o rascunho e devolve o que você tinha aceitado. O que você escrever ali à mão fica, e o que o Git trouxer também. Se você salvar enquanto roda um comando do assistente, pode ir também para o rascunho: fica uma cópia em `.atipspec/tmp/` e você é avisado.
- Antes não se escreve código. Se o assistente tentar, ele é avisado de que primeiro precisa mostrar a proposta.

Veja [qual resposta conta](../decide/approve.md#chat).

## Num cliente que não diz quem escreve { #codex }

O próprio cliente pergunta, uma vez, e mostra primeiro os critérios. Para mudá-los, responda não e escreva no chat o que quer. É igual num terminal, com `atipspec approve`:

```text
Do you agree the specification before the code is written? To change it: answer no, and write in the chat what you want.
Specification: .atipspec/specs/search.md (new, 2 criteria)
  + AC-001: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001: Find notes)
  + AC-002: when the text is empty, a search shall return 0 notes (REQ-001)
  | ### REQ-001: Find notes
  | Out of scope: Spelling mistakes.
Goal: People find a note by its text.
Where it fits: `notes.py`, used by the command line. It changes no contract.
Risks: Slow with many notes.
AtipSpec task 892a017a9151
```

Numa pergunta, `+` é novo, `~` mudado (com `before:`), `-` tirado e `|` outra linha da página. `[manual: no test]` é um critério que nenhum teste comprova; `[names no test]` ou `[names no code]`, um que não diz qual.

## Mudar depois

Só pergunta de novo quando muda o que a página pede, e você vê só isso. Mudanças no objetivo, nos riscos ou nos links para testes e código não são perguntadas.

```text
Specification: .atipspec/specs/search.md (changed: criteria 1 changed)
  ~ AC-001: when the text is 'Tea', a search shall return the note 'Tea', whatever its case (REQ-001: Find notes)
    before: when the text is 'Tea', a search shall return the note 'Tea' (REQ-001)
Where it fits: `notes.py`, used by the command line. It changes no contract.
```

## Se quiser outra coisa

Diga. Qualquer resposta que não seja um simples sim é uma mudança: o assistente muda o rascunho e o mostra outra vez.

Se você não a quer, diga só isso: «não, deixa», «não quero». O AtipSpec tira o rascunho e, se não há mais nada feito, fecha o trabalho. O rascunho fica guardado em `.atipspec/tmp/`. Se ele já tinha escrito o teste disso, é avisado para desfazê-lo, e o trabalho não termina enquanto estiver ali, a não ser que você o aceite. Com outras palavras, quem faz isso é o assistente: apaga o rascunho e termina.

### Se você já tinha dito que sim

Diga também, e só isso: «não, deixa», «já não quero». Se você escrever isso antes de o assistente terminar de responder ao seu sim, e nada mais mudou, o AtipSpec devolve a especificação a como estava, retira o que você autorizou com ela e fecha o trabalho, sem perguntar nada a você. O texto que você tinha aceitado fica guardado em `.atipspec/tmp/`.

O AtipSpec faz isso quando você escreve, e o assistente não pode fazê-lo por conta própria. Se ele já terminou de responder ou perguntou algo, se há código, se você adicionou a especificação ao Git ou se a aceitou mais de uma vez, o assistente desfaz a parte dele e mostra o que sai, com as palavras «Deixa de ser pedido», para você aceitar. Um «não» sozinho não basta: pode responder a outra coisa. O que já não consta como excluído é mostrado com «Antes dizia que ficava de fora».

## Vale saber

Uma ação perigosa nunca faz parte dessa resposta: é perguntada antes e separadamente. Uma página longa demais para mostrar inteira é devolvida para ser encurtada. Se muda um contrato usado por outros repositórios, a pergunta os nomeia.
