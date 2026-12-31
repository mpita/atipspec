# Aprovar, rejeitar ou mudar as regras

A sua resposta fica registrada com o que você aprovou. É um registro, não uma assinatura.

## Aprovar no chat { #chat }

<div class="chat">
<p class="ai"><b>Assistente</b> Os clientes prioritários passam primeiro, por ordem de chegada dentro de cada grupo. Ninguém é interrompido. Aprovamos esta especificação?</p>
<p class="you"><b>Você</b> Perfeito, pode avançar.</p>
<p class="ai"><b>Assistente</b> Aceita e salva. Vou começar.</p>
</div>

O que você decide sobre o trabalho, diz no chat: uma especificação, um trabalho com risco já feito, continuar sem testes primeiro, terminar sem testes. Não executa nem copia nada. O seu sim conta quando tudo isto se cumpre:

- **Foi você quem escreveu.** O Claude Code anota quem enviou cada mensagem. O relatório de outro agente, uma mensagem programada ou outra sessão nunca contam.
- **Tinham acabado de mostrar tudo a você**, e a mensagem terminava com essa pergunta. Num trabalho com risco, isso é o que dizem os testes, qual é o risco e o que ninguém revisou. Se falta algo, o AtipSpec manda o assistente mostrar.
- **É um sim e nada mais:** “sim”, “ok”, “perfeito, pode avançar”. “Sim, mas em azul” é uma mudança, e é mostrada outra vez. Não responder não é um sim.
- **Você pode perguntar antes de responder.** O assistente explica, repete o que será feito com o seu sim e termina com a mesma pergunta. Se você quiser outra coisa, a pergunta é sobre ela.
- **O que viu é o que há.** Se mudou depois, pergunta-se outra vez.

Ficam guardadas as suas palavras, a data e esse conteúdo exato. `atipspec approvals` lista-os.

### O que continua a pedir permissão { #permission }

Apagar, enviar, implantar, os segredos, o código recém-baixado, as configurações do AtipSpec ou do seu assistente, e um programa que escreva no seu terminal. Isso pergunta o seu cliente, na sua própria janela, e um sim no chat não o responde.

## Autorizar código sensível antes de escrevê-lo { #before }

São quatro decisões, e nenhuma vale por outra:

| Você decide | Quando | Onde |
| --- | --- | --- |
| o que se quer: a especificação | antes do código | o chat |
| que se mude um código sensível | antes de escrevê-lo, se uma regra do projeto pede | o chat |
| que se faça uma ação: enviar, apagar, publicar, segredos, configurações | antes de fazê-la | a janela do cliente, ou o seu terminal. No [Codex](#codex), enviar e apagar respondem-se no chat |
| que se aceita o resultado | no final, com seus testes e sua revisão, quando ainda há algo para decidir | o chat |

Uma regra com o nível `CRITICAL` pergunta antes. `HIGH` deixa escrever e pergunta no final. Coloque-as em `.atipspec/workspace.json`:

```json
{"rules": [
  {"factor": "authentication", "level": "CRITICAL"},
  {"factor": "migration", "level": "CRITICAL"},
  {"path": "src/payments/**", "level": "CRITICAL"}
]}
```

<div class="chat">
<p class="ai"><b>Assistente</b> Muda código sensível: app/login.py (autenticação). Quem errar cinco vezes espera um minuto. Você autoriza esta mudança?</p>
<p class="you"><b>Você</b> Sim.</p>
</div>

- **Com uma especificação é uma só resposta.** A proposta diz qual código sensível muda, e o seu sim é guardado como duas decisões.
- **Vale para esses arquivos, por esse motivo e nessa tarefa.** Outro arquivo, outro motivo ou outra tarefa é perguntado de novo. Se outro cliente continua a tarefa, ela se mantém. Se você devolve o trabalho, deixa de valer.
- **Você não é perguntado de novo no final, quando tudo está verificado.** Os testes passam, outro agente revisou o código e a segurança dele, e o que nenhum teste prova foi olhado por quem você escolheu. O registro diz que você autorizou antes de escrever, e nunca que aceitou o resultado. Você continua sendo perguntado no final se falta algo para verificar, se esse código foi escrito por um programa, se o AtipSpec vê um risco por conta própria (acesso, uma migração, um segredo) ou se a regra é `HIGH`. Essa pergunta diz o que você decide.
- **Nada mais pergunta.** Uma cor, um rascunho, os testes, um servidor local, `git add` e `git commit` seguem em frente.

O assistente escreve com o editor dele, ou nomeia cada arquivo no comando. Se um comando não diz o que escreve, ele não é executado: um script é escrito de novo com o editor, sem perguntar a você; um programa que decide sozinho o que escreve, como um gerador, pede permissão. Essa permissão vale para esse mesmo comando enquanto não mudar nenhum programa nem configuração que ele possa executar. Até onde é seguro com cada cliente: [limites](../limits.md#before).

## Dizer que não, ou pedir uma mudança { #change }

<div class="chat">
<p class="ai"><b>Assistente</b> A migração adiciona a coluna <code>email</code>. Você aceita este trabalho como está agora?</p>
<p class="you"><b>Você</b> Não, chame de <code>correio</code>.</p>
</div>

O assistente muda-o e mostra-o outra vez. Se já não quer o trabalho, diga: o assistente desfaz, a tarefa fecha como descartada e o que pedir a seguir tem a sua própria tarefa.

## No Codex, e noutras versões { #codex }

O Codex não diz quem escreveu uma mensagem. O AtipSpec toma o seu sim do chat quando está numa sessão sua, não vem de um dos seus agentes e responde ao que tinham acabado de mostrar a você. O assistente não pode escrever a si mesmo com um comando: continuar uma sessão com `codex exec` ou `claude -p` pede permissão. Se usar uma ferramenta que programa mensagens, o chat deixa de contar nessa sessão. É um registro, e não uma prova: ver [limites](../limits.md).

Também funciona quando o Codex dá as suas permissões a outra IA (`approvals_reviewer = "auto_review"`): o que escreve no chat é seu.

Então, no Codex, o seu sim no chat vale para o que o AtipSpec pergunta ali: a especificação, o resultado, **o código sensível que uma regra pede para autorizar antes**, **enviar**, e **apagar arquivos, cada um com o seu nome**. Fica registrado como um sim no chat do Codex, que não diz quem escreve: não como o de alguém conhecido. Se um programa escrevesse «sim» na sua sessão, o AtipSpec o tomaria como seu. O que não muda: só conta para uma pergunta que foi mostrada inteira, só para o que essa pergunta nomeia, e o assistente nunca pode respondê-la.

Enviar é um comando que só envia: `git push`, sozinho ou com um remoto e um ramo, escrito com nomes simples e nada mais. Apagar é de arquivos que o editor apaga, ou que um comando nomeia um a um e que só os apaga; num projeto com regras, esse comando continua sendo respondido no seu terminal. Um sim a um apagamento vale para esses arquivos tal como foram mostrados, uma vez, quer o assistente os apague com o editor ou com um `rm` simples, e não deixa passar mais nada da mesma mudança. Quando o trabalho termina, você não é perguntado de novo por eles. Se você escrever um não antes de serem apagados, esse sim deixa de valer. Onde o próprio Codex pergunta a você («Ask for approval») nada muda: ele continua perguntando. Qualquer outra ação continua sendo respondida onde se sabe que é você: um envio que reescreve ou apaga o que há, uma fusão, um comando que apaga sem nomear cada arquivo, uma publicação, as suas configurações:

- **Sim**: execute em outra janela de terminal o `atipspec approve` que ela mostra. Dentro do Codex, um comando que você digita é do assistente, e é recusado.
- **Não**: diga no chat, e o assistente continua sem fazer isso.

Esse terminal também aceita qualquer outro sim, se você preferir. O que o chat não mostrou inteiro, ele mostra primeiro.

Para responder dentro do Codex, escolha «Ask for approval» nas permissões dele. Antes de perguntar a você se um arquivo de que outros precisam é apagado, o assistente é avisado de que pode mudá-lo sem apagá-lo.

Se o seu cliente não diz quem escreve, como um Claude Code anterior, um sim no chat não é registrado: pergunta o próprio cliente, uma vez, com a pergunta inteira.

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

`atipspec approve` aceita o seu sim sobre o que você leu. O que o chat não mostrou inteiro ele mostra primeiro, com o código sensível que esse mesmo sim autoriza; execute de novo para dizer sim. A resposta dele cita esse código.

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

Diga “desta vez sem teste primeiro”. O assistente pergunta a você no chat, e o seu sim vale para essa tarefa. Cada critério ainda precisa de um teste que passe. Para desligar para todos, veja [configurar](../configure.md).

Se o seu cliente não diz quem escreve, ou num terminal:

```bash
atipspec approve --no-tdd 88bc8b530700
```

## Aceitar um trabalho sem testes { #no-tests }

Quando nada consegue testar uma mudança, diga por que ela pode terminar mesmo assim. O assistente diz o que não foi testado e pergunta a você no chat; o seu motivo fica guardado com o seu sim. Veja [terminar sem testes](../quality/tests.md#without).

## A rejeição permanece

Uma tarefa rejeitada fica parada até você reabri-la ou cancelá-la. Terminar, retomar ou uma chamada posterior não a levantam. Todas as opções: [referência da CLI](../reference/cli.md#atipspec-task).
