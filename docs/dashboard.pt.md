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

Sem navegador:

```bash
atipspec monitor
```

## Ler

Primeiro, o que espera por você, com o comando que responde. Depois uma coluna por etapa: Specification, Implementation, Review, Validation, Done. Cada tarefa tem um nome: o título da especificação que ela escreve ou a primeira frase do seu pedido. Abra um cartão para ler o que foi pedido, qual assistente trabalha nela, o que está feito, o que falta, os riscos e cada critério: verificado por um teste, conferido por uma pessoa ou sem verificar. Os identificadores, as verificações e os comandos estão em Technical details.

Para dar outro nome a uma tarefa:

```bash
atipspec title "Clientes prioritários"
```

## Só mostra o que foi registrado

Não decide, executa nem edita nada, e não confere se os arquivos mudaram. Num clone novo, execute antes `atipspec index`. As visões técnicas ficam em Advanced.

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
