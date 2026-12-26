# Equipes e vários repositórios

O que a equipe compartilha viaja pelo Git. O que roda na sua máquina fica nela.

## O que enviar ao Git

`.atipspec/` (o que é ignorado já está excluído), as pastas dos clientes, `CLAUDE.md` e `AGENTS.md`. Veja [arquivos](reference/files.md). Um colega executa `atipspec init` no clone dele. As aprovações dele são dele.

Depois de uma atualização, uma pessoa executa `atipspec init` e faz o commit das mudanças: qualquer clone dá o mesmo resultado. O que uma versão posterior escreveu, uma anterior deixa como está.

Se um comando muda o `workspace.json`, o próximo `finish` pergunta a você. O que um commit de um colega ou outro branch traz nele não pergunta.

## Vários repositórios

Execute `atipspec init` na pasta comum e registre cada um. O repositório de conhecimento vem primeiro:

```bash
atipspec workspace register project-context project-context --knowledge
atipspec workspace register identity-service identity-service --team backend
atipspec workspace register frontend frontend --depends identity-service
atipspec sync
atipspec impact repo:identity-service
```

Uma pasta de um repositório também pode ser registrada em separado: o que um colega muda nela se sabe pelo histórico do repositório inteiro. Um worktree criado com `git worktree add` funciona como qualquer outro clone, com as suas próprias tarefas. Um repositório não clonado continua visível como ausente. Para compartilhar a configuração quando a raiz não está no Git, veja `atipspec workspace share` na [referência](reference/cli.md#atipspec-workspace).

## Contratos entre repositórios

Quando uma especificação muda um contrato, a pergunta cita os outros repositórios que o usam. Cada um é mudado em separado, com o contrato como fronteira.

## Proteger a integração

As conferências locais não são uma barreira de merge. Use branches protegidas, revisões obrigatórias e CI. O seu pipeline pode [conferir os critérios acordados](company.md#ci) com os próprios resultados de testes. A entrega guiada também tem `merge-check`: veja [equipes e escala](teams.md).
