# Painel

Veja o que espera por você sem ler um log. É local e só de leitura.

## Abrir

```bash
atipspec monitor --web --open
```

O endereço impresso traz um token novo a cada início. Só atende a sua máquina (127.0.0.1). Deixe o terminal aberto. Se a porta estiver ocupada (`address already in use`), escolha outra:

```bash
atipspec monitor --web --port 8790
```

Pode haver vários abertos ao mesmo tempo no mesmo navegador, cada um com a sua porta.

Sem navegador:

```bash
atipspec monitor
```

## Ler

Primeiro, o que espera por você: o que você decide e onde responde. Só está ali quando já perguntaram a você, e some assim que você responde. Um comando aparece só quando o terminal é o único caminho. Depois, uma coluna por fase: Especificação, Implementação, Revisão, Validação e Concluído. Cada cartão diz quem é esperado: “Revise a proposta de especificação”, “Escreve o código”, “O seu assistente vai olhar”. Um risco alto é um aviso só enquanto alguém tem que decidir; depois fica na página da tarefa e em Avançado. Uma tarefa que terminou com algo sem conferir, aceito sem ninguém olhar, ou olhado antes da última mudança, diz isso, e não aparece como toda verificada. Uma ação que só espera uma permissão, como enviar, está no que espera por você e não entre o trabalho.

Cada tarefa tem um nome: o título da nova especificação que ela escreve, ou o que você pediu. Um “sim” ou um “pode seguir” nunca dá nome a uma tarefa, e o que você combinou antes no chat vai com ela. Abra um cartão para ler o que foi pedido, qual assistente trabalha nela, o que está feito, o que falta, os riscos e cada critério que ela adicionou ou mudou: provado por um teste, conferido pelo assistente, aceito ou conferido por uma pessoa, ou sem conferir. Os que já estavam na página ficam à parte. Os identificadores, as conferências e os comandos estão em Detalhes técnicos.

Fala o idioma em que você escreve: português, inglês ou espanhol. Só se guarda qual é, nunca o seu texto. As telas de Avançado estão em inglês.

Para dar outro nome a uma tarefa:

```bash
atipspec title "Clientes prioritários"
```

## Só mostra o que foi registrado

Não decide, executa nem edita nada, e não confere se os arquivos mudaram. Num clone novo, execute antes `atipspec index`. As visões técnicas ficam em Advanced.

O explorador de conhecimento (Knowledge explorer) desenha no máximo 40 coisas em volta da que você escolhe, e diz quantas há. As decisões, regras e requisitos ficam antes dos arquivos e símbolos, e o próximo antes do distante. Uma linha contínua está confirmada: alguém a declarou, ou foi lida assim no projeto. Uma tracejada é inferida por um nome ou um padrão. Uma pontilhada é desconhecida: o índice não tem uma das suas pontas.

## No terminal

```bash
atipspec tasks
atipspec task show
```

```text
  TASK         STATUS                RISK      CLIENT  TURNS  TITLE
✔ 50a24008feea completed             LOW       claude      1  Change the title of the readme
‖ 7fa46d70577b interrupted           LOW       claude      2  Let people search their notes
```
