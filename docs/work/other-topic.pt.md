# Mudar de assunto

Você pode pedir outra coisa com uma funcionalidade pela metade.

<div class="chat">
<p class="you"><b>Você</b> Aproveite e mude o título do readme.</p>
<p class="tool"><b>AtipSpec pergunta</b> Isto é à parte da busca, que não terminou?</p>
<p class="you"><b>Você</b> Sim.</p>
</div>

O assistente primeiro pausa a funcionalidade. Então, se o AtipSpec não sabe se o trabalho novo faz parte dela, o seu cliente pergunta. Se nada foi pausado e você já tinha concordado com a página, a mudança entra na mesma tarefa sem pergunta.

```text
Before going on: is this apart from .atipspec/specs/search.md, which is not finished?
Proposed: edit on README.md
Risk: LOW
Yes: it has nothing to do with that. It goes on by itself, and that waits as it is.
No: it is part of that. Go on there: atipspec resume 7fa46d70577b
```

## As suas duas respostas

Diga sim e o trabalho novo segue sozinho. Para dizer não, recuse a pergunta e peça ao assistente para continuar lá; ele executa:

```bash
atipspec resume 7fa46d70577b
```

## Não é esquecido

Todo encerramento posterior cita a página inacabada:

```text
Specs       search.md is half done. If this is part of it: atipspec resume 7fa46d70577b. If nobody wants it: delete it or retire it (status: retired)
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  OBJECTIVE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```

## O que falta a uma página

Uma página está pronta quando uma tarefa que a mudou passa na conferência final. Até lá falta o seu acordo, um teste ou uma revisão, aconteça o que acontecer com a tarefa. Quem a editar depois herda o que falta.
