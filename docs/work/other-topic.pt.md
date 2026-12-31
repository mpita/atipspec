# Mudar de assunto

Você pode pedir outra coisa com uma funcionalidade pela metade.

<div class="chat">
<p class="you"><b>Você</b> O botão de reiniciar se confunde com o outro. Deixe-o mais discreto.</p>
<p class="ai"><b>Assistente</b> A busca fica aberta: falta escrever o código dela. Faço antes o botão.</p>
</div>

O assistente diz de que trabalho se trata **antes de mudar qualquer coisa**:

- **É outra coisa.** Ele diz o que fica aberto e o que falta, pausa e faz a outra como uma tarefa própria, no mesmo chat. Ninguém pergunta a você.
- **É o mesmo.** Continua ali.
- **Não sabe**, ou o novo toca nos arquivos do que está pausado. Pergunta a você no chat, e não muda nada até você responder.

Se não diz qual, o AtipSpec para a primeira mudança dele, também a que faz com um script, e pergunta a ele. Só o assistente pode reconhecer outro assunto, por isso alguma vez pode não perceber. Então a mudança entra na tarefa aberta.

O que foi pedido, aceito e testado do trabalho pausado é conservado, e o que você pediu depois não se mistura com ele. Para continuar, diga no chat; o assistente roda:

```bash
atipspec resume 7fa46d70577b
```

## Em outra sessão

Uma sessão nova que toca em algo pela metade não consegue saber se faz parte dele. Pergunta a você antes da mudança:

<div class="chat">
<p class="ai"><b>Assistente</b> Isto toca na busca, que está pela metade. Isto é à parte do que não está terminado?</p>
<p class="you"><b>Você</b> Sim.</p>
</div>

## Não é esquecido

Todo encerramento posterior cita a página inacabada:

```text
Specs       search.md is half done. If this is part of it: atipspec resume 7fa46d70577b. If nobody wants it: delete it or retire it (status: retired)
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  TITLE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```

## O que falta a uma página

Uma página está pronta quando uma tarefa que a mudou passa na conferência final. Até lá falta o seu acordo, um teste ou uma revisão, aconteça o que acontecer com a tarefa. Quem a editar depois herda o que falta.
