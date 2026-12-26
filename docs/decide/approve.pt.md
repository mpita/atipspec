# Aprovar, rejeitar ou mudar as regras

A sua resposta fica registrada com o que você aprovou. É um registro, não uma assinatura.

## Aprovar no chat { #chat }

<div class="chat">
<p class="ai"><b>Assistente</b> Esta mudança remove uma verificação de permissão, então preciso da sua decisão. Você quer?</p>
<p class="you"><b>Você</b> Sim, aprove.</p>
</div>

Diga que concorda. O assistente executa exatamente um comando, sozinho, e o seu cliente pergunta; só vale a sua resposta a esse diálogo. O Claude Code mostra as primeiras dez linhas, mais ou menos, que dizem quantos critérios são novos, mudam ou saem e começam por eles, e `atipspec task show` a dá inteira; o Codex mostra como mensagem e depois pergunta sobre o comando.

```bash
atipspec approve 8c4c7ffbff78
```

Se você responder outra coisa, nada é aprovado e o trabalho segue: um push ou uma exclusão é perguntado de novo se for tentado. A pergunta de uma especificação, ou de um trabalho com risco, fica até você decidir ou pedir uma mudança.

## Dizer não, ou pedir uma mudança { #change }

<div class="chat">
<p class="ai"><b>Assistente</b> A migração acrescenta a coluna <code>email</code>. Você a aceita como está?</p>
<p class="you"><b>Você</b> Não, chame-a de <code>correo</code>.</p>
</div>

O assistente muda e a pergunta desaparece. Isso nunca é um sim: no fim você é perguntado de novo, sobre o que houver então. Se não quer mais o trabalho, diga: o assistente o desfaz, a tarefa é encerrada como descartada e o próximo pedido tem a sua própria tarefa.

## No Codex, só quando você responde { #codex }

O Codex pode entregar as perguntas dele a outra IA (“Approve for me”, `approvals_reviewer = "auto_review"`). O AtipSpec não toma esse sim como seu: aprove no seu terminal, ou escolha “Ask for approval” no Codex. Faz o mesmo quando não consegue saber quem responde.

## Decidir no terminal { #terminal }

Use para rejeitar, pedir mudanças, redirecionar ou mudar o escopo, ou quando o cliente não consegue perguntar. Um terminal aberto por um assistente não conta:

```bash
atipspec tasks
atipspec task show
atipspec approve
atipspec task changes TASK_ID --note "Use a feature flag"
atipspec task reject TASK_ID --note "Not this sprint"
```

```text
AtipSpec: error: Refused inside an agent session (started by claude). Decide from your own terminal.
```

## Pedir para aprovar tudo { #all }

Por padrão o AtipSpec só pergunta quando há risco. Para perguntar em cada tarefa, diga, ou acrescente a chave a `.atipspec/workspace.json`; não substitua o arquivo (o assistente não pode editá-lo sozinho):

```json
{"approvals": "all"}
```

```text
This project asks before every change. Do you allow it?
Proposed: edit on README.md
Covers: this whole task, except what needs its own decision
Risk: LOW
```

## Pular o teste primeiro { #no-tdd }

Diga “desta vez sem teste primeiro”. O assistente pede e o seu cliente pergunta a você. Cada critério ainda precisa de um teste que passe. Para desligar para todos, veja [configurar](../configure.md).

```bash
atipspec approve --no-tdd 88bc8b530700
```

```text
Do you agree to go on in this task without tests that fail first (each criterion still needs one that passes)?
```

## Aceitar um trabalho sem testes { #no-tests }

Quando nada consegue testar uma mudança, diga por que ela pode terminar mesmo assim. O assistente pede isso com o seu motivo e o seu cliente pergunta a você. Veja [terminar sem testes](../quality/tests.md#without).

```bash
atipspec approve --no-tests "WHY" 88bc8b530700
```

## A rejeição permanece

Uma tarefa rejeitada fica parada até você reabri-la ou cancelá-la. Terminar, retomar ou uma chamada posterior não a levantam. Todas as opções: [referência da CLI](../reference/cli.md#atipspec-task).
