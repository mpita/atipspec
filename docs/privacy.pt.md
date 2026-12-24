# Privacidade

O AtipSpec roda na sua máquina. Não tem serviço próprio, não chama nenhum modelo e não precisa de chave de API.

## O que fica local

As tarefas, os pedidos que você digitou, aprovações, pontos de controle e evidências ficam em `.atipspec/`, em arquivos que o Git ignora e só você pode ler. Segredos comuns num prompt são ocultados antes de virar objetivo de tarefa. Não conte com isso para todo segredo: uma senha escrita numa frase (`a senha é …`) não é reconhecida, fica guardada com o seu pedido e chega a quem retomar a tarefa. Não a escreva no chat.

## O que vai para o Git

Especificações, ajustes da equipe e conhecimento de `.atipspec/` são para o Git. Revise como qualquer arquivo. Veja [arquivos](reference/files.md).

## O que sai da sua máquina

O AtipSpec não envia nada. O seu assistente envia o que lê ao provedor dele, nos termos desse provedor. O AtipSpec não muda isso.

## Painel

Escuta só em 127.0.0.1 e exige o token que imprime.

## Este site

Sem analytics e sem cookies próprios. Páginas com diagramas carregam a biblioteca de desenho, Mermaid, de unpkg.com, e o cabeçalho lê os contadores públicos do repositório no GitHub.
