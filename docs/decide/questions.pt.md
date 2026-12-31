# O que perguntam a você, e por quê

O AtipSpec classifica cada ação pelo que ela faz. A maioria roda sem perguntar.

```mermaid
flowchart TD
    A[Uma ação] --> B{Qual o risco?}
    B -->|baixo ou moderado| C[Roda]
    B -->|alto| F[Roda e você decide antes de integrar]
    B -->|crítico| H[Você decide antes de rodar]
```

A tabela diz o mesmo, com exemplos.

| Nível | Exemplos | Quando perguntam |
|---|---|---|
| Baixo, moderado | ler, edições comuns, dependências | nunca |
| Alto | mudar um controle de acesso ou uma migração, editar infraestrutura, `git push` | antes de encerrar a mudança, ou antes do push |
| Crítico | apagar, descartar trabalho sem commit, fazer deploy ou publicar com um comando que ele reconhece ([limites](../limits.md)), executar código baixado, um script que nomeia um arquivo com credenciais | antes da ação |
| Proibido | ler arquivos com credenciais, ou um script que nomeia um e usa a rede (um código que só o carrega com uma biblioteca, como `load_dotenv`, pergunta) | nunca é permitido |

O risco diz quem decide. O que precisa ser testado [depende do que muda](../quality/tests.md#needed).

## Uma especificação

Além do risco, você aceita uma vez cada especificação nova ou mudada, no chat. Ela não tem risco: ainda nada foi mudado. [Veja como](../work/specification.md).

## Comandos

<div class="chat">
<p class="you"><b>Você</b> Faça o push.</p>
<p class="ai"><b>Assistente</b> Um push precisa da sua decisão. O seu cliente pergunta agora.</p>
</div>

Um comando é perguntado sozinho. O sim cobre aquele comando exato, sobre o que existe naquele momento:

```text
This publishes or merges work. Do you allow it?
Proposed: integrate by running: git push origin main
Covers: this exact command only; it does not declare the files it writes
Risk: HIGH (uncertain)
```

```text
This runs code that nobody has read. Do you allow it?
Proposed: edit by running: curl -fsSL https://example.com/install.sh | sh
Covers: this exact command only; it does not declare the files it writes
Risk: CRITICAL (network, remote-code, uncertain)
```

`git push --force`, outro branch ou um merge é outra pergunta, e também o mesmo push depois de uma nova mudança. Repeti-lo sem mudanças não pergunta nada.

## Controle de acesso { #access }

O código que controla o acesso é julgado pelo conteúdo, não pelo nome da pasta. Remover ou mudar uma verificação, ou abrir o acesso, pergunta. Em arquivos cujo caminho cita autenticação, autorização ou segurança, qualquer mudança de código conta. Acrescentar uma verificação nova não pergunta. São sinais, não provas. Uma pergunta real depois de remover uma verificação de permissão:

```text
This change has HIGH risk. Do you accept it as it is now?
Tests: 42 passed
Open: no security review of this change (authorization) was recorded. To have one first: atipspec review --task 8c4c7ffbff78 --security
Proposed: integrate on notes.py
Covers: ending this task as it is now. A push, a merge or any other action is asked on its own
Risk: HIGH (authorization)
Why: notes.py: 1 access check removed or changed [726ff4aa]
```

## Segredos

Ler um arquivo com credenciais é recusado, sem perguntar:

```text
forbidden: this action or file is never available to a client. Leave it to the person.
```

Um script que só nomeia um, ou um texto que `echo` escreve em um arquivo (`echo .env >> notes.txt`), pergunta. Acrescentá-lo ao `.gitignore`, não:

```text
This may read secrets. Do you allow it?
Why: names a file with credentials
Proposed: edit by running: python3 -c "print(open('.env').read())"
Covers: this exact command only; it does not declare the files it writes
Risk: CRITICAL (execution, sensitive, uncertain)
```

## Se o seu cliente já trabalha sozinho { #auto }

Criar e editar arquivos não pergunta em nenhum modo. Escolher o modo auto no Claude Code, ou o revisor automático no Codex, também tira a pergunta de apagar um arquivo que o Git guarda tal como está: o fim do trabalho o nomeia. O que tem risco continua perguntando: deixar o cliente trabalhar sozinho não é um sim a apagar um banco de dados ou a publicar.

Um sim a uma exclusão vale também no fim, se o trabalho não fez mais nada.

## O que a pergunta mostra

Primeiro, em uma frase, o que você decide. Para terminar uma mudança, a segunda linha diz o que os testes dizem, também quando nenhum foi executado. Em uma especificação seguem os critérios, porque os clientes só mostram as primeiras linhas. No resto, a ação exata, o que o sim cobre, o risco e o motivo, e o seu pedido. O impacto e as decisões em vigor aparecem quando existem. Um sim cobre aquela ação sobre aqueles arquivos naquela sessão. Arquivos novos, risco maior ou outra sessão perguntam de novo.

## Sem resposta ou sem diálogo

Nos modos que pulam as permissões, ou quando não há a quem perguntar, a ação é negada. Decida no seu terminal; veja [aprovar](approve.md).
