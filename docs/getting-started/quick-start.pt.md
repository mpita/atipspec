# Sua primeira mudança

Abra o Claude Code ou o Codex no projeto e peça algo pequeno.

<div class="chat">
<p class="you"><b>Você</b> Corrija o título do readme.</p>
<p class="ai"><b>Assistente</b> Troquei <code># Notes</code> por <code># My notes</code>. Nada mais a conferir.</p>
</div>

## O que acontece por baixo

A primeira edição do assistente abre uma tarefa. Ao terminar, ele pede ao AtipSpec que a confira. Esta é a resposta real:

```text
passed  task 6fe95908a0a7  risk LOW  stage done
Not verified  behavioral tests SKIPPED
Next        nothing left to verify
```

`Not verified` é o que o AtipSpec não conseguiu conferir. Um readme não tem testes, então ele avisa em vez de dá-los como aprovados. Nada foi perguntado.

## Confira você

`atipspec tasks` lista o que foi feito. `atipspec task show` mostra o detalhe de uma tarefa.

Nestas páginas, os blocos do AtipSpec são saídas reais (às vezes linhas e IDs longos são cortados). As frases do assistente são exemplos.

Próximo: [sua primeira funcionalidade](first-feature.md).
