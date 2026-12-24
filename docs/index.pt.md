---
hide:
  - navigation
  - toc
---

<div class="hero" markdown>

# Converse com o seu assistente de código

<p class="lead">O AtipSpec pede o seu sim nos passos arriscados e não dá uma funcionalidade por pronta sem testes e revisão. Funciona ao lado do Claude Code e do Codex, roda na sua máquina e não chama nenhum modelo próprio.</p>

[Começar](getting-started/installation.md){ .md-button .md-button--primary }
[O que ele não garante](limits.md){ .md-button }

</div>

<div class="chat">
<p class="you"><b>Você</b> Deixe as pessoas buscarem nas notas.</p>
<p class="ai"><b>Assistente</b> Escrevi uma especificação de uma página. Leia antes de eu programar.</p>
<p class="tool"><b>AtipSpec pergunta</b> Concorda com a especificação antes do código? + uma busca devolve as notas que contêm o texto; + uma busca vazia não devolve nada; fora do escopo: erros de digitação.</p>
<p class="you"><b>Você</b> Sim.</p>
<p class="ai"><b>Assistente</b> Pronto. Os testes falharam primeiro e agora passam, e outro agente revisou a mudança.</p>
</div>

<p class="chat-note">Exemplo resumido e traduzido. O AtipSpec mostra a pergunta em inglês.</p>

## O que muda para você

<div class="grid cards" markdown>

- **O pequeno simplesmente acontece**

    Corrigir um texto ou renomear algo não pede pergunta nem especificação.

- **Uma funcionalidade é acordada uma vez**

    Você lê uma página curta antes de qualquer código e diz sim.

- **O risco para e pergunta**

    Apagar, fazer push ou publicar com um comando que ele reconhece pergunta antes. Enfraquecer um controle de acesso é decidido antes de fechar a mudança. O que um script esconde ele não vê.

- **O trabalho sobrevive ao chat**

    Pause, feche a sessão ou continue no outro assistente.

</div>

## Uma funcionalidade do começo ao fim

```mermaid
flowchart TD
    A([Você pede]) --> B[Especificação]
    B -->|você concorda| C[Primeiro o teste, depois o código]
    C --> D[Revisão por outro agente]
    D --> E([Pronto])
```

Você pede e concorda com a especificação; depois vêm o teste, o código, a revisão de outro agente e o fim.

Próximo: [instale uma vez](getting-started/installation.md) e [faça a primeira mudança](getting-started/quick-start.md).
