# Especificações vivas

Uma página por capacidade, junto do código e mudada com ele.

## Uma capacidade, uma página

Mudar uma funcionalidade edita a página dela na mesma tarefa. O Git guarda as versões antigas; o assistente lê só a atual.

## Quando fica para trás

Se um critério perde o teste ou o código, o resumo final avisa e o assistente propõe atualizar ou aposentar a página:

```text
Specs       search.md: AC-002 lost tests/test_search.py::Search::test_empty: update it or retire it (status: retired)
```

Se o código citado mudou e a página não, ele só pede para conferir. São avisos, e detectam links quebrados, não significado.

## Aposentar

Uma página com `status: retired` não é mais entregue ao assistente. Nada apaga uma sem perguntar. Para listar as páginas cujos links não levam a nada:

```bash
atipspec workspace status
```

## Páginas que já existiam

Uma página que já estava no Git, ou que chegou com commits de um colega, não pergunta nada até ser mudada aqui, e então só sobre essa mudança.
