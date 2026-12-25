# Pedir uma mudança

Diga o que quer com as suas palavras. Você não registra nada nem copia IDs.

<div class="chat">
<p class="you"><b>Você</b> Já existe algo que busque nas notas?</p>
<p class="ai"><b>Assistente</b> Sim: <code>search</code> em <code>notes.py</code>, linhas 5 a 6, usado por dois testes.</p>
</div>

| Você pede | O que acontece | Perguntas |
|---|---|---|
| uma explicação ou revisão | o assistente lê e responde | 0 |
| corrigir texto, estilo ou nome | ele muda e confere | 0 |
| corrigir um bug | escreve um teste que falha, corrige e outro agente revisa | 0 |
| uma funcionalidade | uma página para concordar e vai até o fim | 1 |
| algo arriscado | pergunta antes do passo delicado | 1 |

## O resultado

Uma mudança pequena termina assim:

```text
passed  task 6fe95908a0a7  risk LOW  stage done
Not verified  behavioral tests SKIPPED
Next        nothing left to verify
```

Se o assistente escreveu algo novo e pulou a página, os testes ou a revisão, o fim diz isso. Não trava uma mudança pequena; numa funcionalidade, peça o que falta:

```text
passed  task 912a1b082e39  risk LOW  stage done
Without specification, new test, review. It adds booking.py. If this is a new feature, tell the person
Not verified  behavioral tests SKIPPED
Next        nothing else is required
```

Se mudar de ideia, diga: o trabalho é desfeito e encerrado. Veja [dizer não](../decide/approve.md#change).

## Reaproveitar antes de escrever

Antes de escrever algo novo, o assistente procura o que já existe. O AtipSpec responde a partir de um mapa local do código:

```text
search  function  notes.py:5-6
  used by:
    tests/test_search.py:11  Search.test_finds
    tests/test_search.py:14  Search.test_empty
```

```text
notes.py
Defines (2): add:1, search:5
Used by (1 files, 0 only by name):
  .atipspec/specs/search.md  Find notes
Tests (1):
  tests/test_search.py
```

## Se quiser conduzir

Diga no chat o que deixar de fora, quais arquivos não tocar ou quais testes rodar. Quando o AtipSpec precisa da sua resposta, ele pergunta; veja [o que você decide](../decide/questions.md).
