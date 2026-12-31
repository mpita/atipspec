# Privacidade

O AtipSpec roda na sua máquina. Não tem serviço próprio, não chama nenhum modelo e não precisa de chave de API.

## O que fica local

As tarefas, os pedidos que você digitou, aprovações, pontos de controle e evidências ficam em `.atipspec/`, em arquivos que o Git ignora e só você pode ler. Cada pedido é guardado inteiro, até 12.000 caracteres, para que nada do que você pediu se perca quando outra sessão ou outro assistente continua. Os segredos comuns nele são ocultados antes. Não conte com isso para todo segredo: uma senha escrita numa frase (`a senha é …`) não é reconhecida, fica guardada com o seu pedido e chega a quem retomar a tarefa. Não a escreva no chat.

Os seus clientes guardam cada sessão em um arquivo deles, e o AtipSpec lê um pouco dele, na sua máquina. No Claude Code, quem enviou cada uma das últimas mensagens, para saber que um sim é seu. No Codex, se a sessão é de uma pessoa e quem responde às perguntas dele. Não guarda nada desse arquivo. Quando uma resposta termina, o cliente envia a última mensagem ao hook: o AtipSpec olha se ela mostrou a você o que você decide e como termina, e não a guarda.

Quando você decide, as palavras da sua resposta ficam guardadas com a decisão. As capturas e os relatórios que mostram [o que nenhum teste prova](quality/tests.md#kept) também são copiados ali, por 90 dias.

## O que vai para o Git

Especificações, ajustes da equipe e conhecimento de `.atipspec/` são para o Git. Revise como qualquer arquivo. Veja [arquivos](reference/files.md).

## O que sai da sua máquina

O AtipSpec não envia nada. O seu assistente envia o que lê ao provedor dele, nos termos desse provedor. O AtipSpec não muda isso.

## Painel

Escuta só em 127.0.0.1 e exige o token que imprime.

## Este site

Sem analytics e sem cookies próprios. Páginas com diagramas carregam a biblioteca de desenho, Mermaid, de unpkg.com, e o cabeçalho lê os contadores públicos do repositório no GitHub.
