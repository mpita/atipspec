# Revisão e segurança

Um segundo agente olha a mudança antes de ela valer como pronta.

## Como funciona

O AtipSpec escreve um pacote com a especificação, ou o seu pedido, o que está decidido no projeto e o diff. Um agente novo lê só esse arquivo, e aponta o que vai contra uma decisão mesmo que funcione. O assistente registra o resultado:

```text
Packet      .atipspec/tmp/review-892a017a9151.md (3 files)
Next        start a new agent that reads only that file, then record what it says: atipspec review --task 892a017a9151 --passed
Or          atipspec review --task 892a017a9151 --finding "FILE:LINE what fails"
```

## Achados

Um achado reabre o trabalho; uma edição posterior exige outra revisão. Veja [corrigir um bug](../work/bug.md).

## Quando o AtipSpec exige

Quando a tarefa escreveu uma especificação, o AtipSpec não a encerra sem revisão. Numa correção ou mudança sem ela, a skill pede ao assistente que revise, e nada bloqueia se ele não fizer. Se o seu assistente não puder abrir outro agente, ele avisa e deixa o trabalho em pausa: abra um chat novo e peça que o revise e termine.

## Revisão de segurança

<div class="chat">
<p class="you"><b>Você</b> Revise também a segurança.</p>
<p class="ai"><b>Assistente</b> Outro agente novo está lendo a mudança só pela segurança.</p>
</div>

Uma funcionalidade que toca acesso, dados, entradas externas ou segredos precisa também de uma revisão de segurança. Uma lista curta de sinais encontra os comuns (`request.`, `subprocess`, uma senha escrita no código); outros escapam, e então o assistente tem que pedir. Quando uma mudança precisa da sua decisão, a pergunta diz que não há revisão de segurança registrada, e o seu sim cobre isso:

```text
This change has HIGH risk. Do you accept it as it is now?
Open: no security review of this change (authorization) was recorded. To have one first: atipspec review --task 8c4c7ffbff78 --security
Proposed: integrate on notes.py
Covers: ending this task as it is now. A push, a merge or any other action is asked on its own
Risk: HIGH (authorization)
Why: notes.py: 1 access check removed or changed [726ff4aa]
```

Depois desse sim, o resumo não a dá como verificada:

```text
Accepted by a person without a review  security review
```

## O que não prova

O assistente diz que outro agente revisou. O AtipSpec confere qual conteúdo foi revisado, e se o assistente iniciou outro agente depois de preparar a revisão: não o que esse agente leu. Um agente que começa com toda a conversa não conta como outro leitor, e no Codex ele começa assim se não lhe dizem o contrário. Se não iniciou nenhum que conte, a revisão é contada como dele («o assistente revisou ele mesmo»), você a vê no resumo, e ela não substitui o seu olhar no final do [código sensível](../decide/approve.md#before). Nunca se pede que você mesmo revise o código.
