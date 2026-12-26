# O que não é garantido

O AtipSpec evita acidentes e deixa registro. **Não é uma fronteira de segurança.** Para isso use o sandbox do cliente, um contêiner, branches protegidas e CI.

## Só vê o que o cliente envia

Só as chamadas de ferramentas que chegam aos hooks. Um cliente sem hooks, ou com eles desligados, não é observado. Os comandos são lidos, não isolados.

## Segredos por caminhos indiretos

Ler pelo nome um arquivo de credenciais é recusado. Um script que nomeia um pergunta a você e, se você aceitar, pode lê-lo; é recusado quando o mesmo código também usa a rede. Isto não se vê: `grep -r PASSWORD .`, `tar czf - .`, `docker compose config`, uma biblioteca que carrega `.env` sozinha, ou um nome montado em pedaços. O `init` também acrescenta regras em `.claude/settings.json` para que as ferramentas do Claude Code não leiam `.env`, `.env.local`, `.env.development`, `.env.production`, `.env.test`, `.envrc`, `.netrc`, `.npmrc`, `.pypirc`, `~/.aws`, `~/.gnupg`, `~/.git-credentials`, `~/.kube/config` nem `~/.docker/config.json`. Os hooks também recusam `~/.ssh` e outros arquivos `.env.*`, como `.env.staging` (modelos como `.env.example` podem ser lidos). Para o Codex não se gravam regras assim; os hooks recusam os mesmos arquivos. `atipspec disconnect claude` remove só as regras que o AtipSpec acrescentou, e o `init` não repõe nesse clone uma que você apagou.

## Ferramentas fora da lista

Muitos comandos rodam sem perguntar. Alguns:

- Publicam ou fazem deploy: `mvn deploy`, `gradle publish`, `gem push`, `yarn npm publish`, `docker compose push`, `npm unpublish`, `argocd app sync`.
- Mudam, apagam ou enviam algo para outro lugar: `aws ec2 terminate-instances`, `gh api -X DELETE`, `redis-cli FLUSHALL`, `rclone copy`, `psql < arquivo.sql`, `mail` e `ssh` para outra máquina, a não ser que a linha cite algo grave, como `rm`.
- Param coisas aqui: `kill`, `reboot`.
- Imprimem um segredo: `gh auth token`, `kubectl get secret -o yaml`, `cat ~/.config/gh/hosts.yml`.

## Um script esconde os passos

`bash deploy.sh`, `npm exec` ou `pip install` de um endereço fazem o que fizerem. Também: um comando codificado ou montado na mesma linha, e trabalho perdido sem apagar (`mv`, `truncate`, `: > arquivo`). O Git mostra se estava num commit.

## Pastas de build

Apagar `dist`, `build`, `out`, `target` e parecidas que o Git ignora só pergunta se algo dentro parece de uma pessoa: um banco de dados, um documento, uma chave. Imagens ou JSON escritos à mão são apagados sem pergunta.

## Comandos que continuam rodando

O que muda enquanto um comando ainda pode escrever não é ponto de partida de ninguém, em nenhuma sessão nem cliente: vai para uma tarefa ou para o próximo `finish`. Vale para um em segundo plano (`&`, `nohup`, `docker … -d`, ou deixado lá pelo seu cliente) e para um cujo fim ninguém comunicou. O que está em segundo plano é observado até passar um dia sem sinais da sessão; o que não comunicou o fim é esquecido quando a resposta termina, se não mudou nada. Duas coisas não são vistas: um programa que deixa outro rodando sem dizer isso na linha, e o que você muda à mão sem tarefa aberta nem nada rodando, que é onde começa o próximo trabalho.

O que você ou um programa muda com uma tarefa aberta é nomeado e não perguntado, a menos que apague um arquivo, enfraqueça um teste ou mude algo que sempre precisa de uma pessoa, como o acesso ou a infraestrutura. Um sim a um push ou a outro comando vale mesmo que um servidor ou você escreva arquivos antes de ele rodar, se o commit e a branch são os mesmos; qualquer outra coisa que o assistente rode ou edite antes o retira.

## Quem fez não é comprovado

O assistente diz que outro agente revisou; o AtipSpec confere qual conteúdo, não quem. Uma aprovação é um registro, não uma assinatura: um hook ou função do cliente pode responder ao diálogo, e o AtipSpec não distingue. A verificação do terminal é uma barreira, não uma garantia: um processo solto do seu cliente, por exemplo no próprio `tmux`, parece seu. Um comando que esconde `approve` de propósito (`app?ove`, `${X#x}`, um texto codificado, um script escrito em uma chamada e executado em outra) não é reconhecido. Um relatório de testes não prova quem os rodou, nem que os testes tratam do que mudou: fora de uma especificação, basta qualquer relatório cujos testes passaram. Também não diz em qual branch eles rodaram.

## Testes em outras linguagens

Só Python, JavaScript e TypeScript são lidos teste a teste. Em Go, Java, Kotlin, C#, PHP, Ruby e Rust comparam-se linhas: não se vê que testes fiquem de fora pelo grupo (`@Tag`, `[Trait]`, `#[Group]`), nem o que `#[should_panic]` espera, e juntar vários testes em uma tabela pergunta.

## Sem comprovação no uso diário

Esta versão foi testada com sessões de cliente simuladas. Uma candidata anterior foi usada uma vez com o Claude Code e o Codex reais; esta não foi validada com sessões reais no trabalho do dia a dia. Aprovar no chat pelo Codex depende das regras dele, um recurso experimental, e de um ajuste que o Codex escreve no arquivo da sessão, num formato que pode mudar: se o AtipSpec não consegue lê-lo, você decide no seu terminal.

## Quando uma resposta termina sem conferência

O AtipSpec pede uma vez ao assistente que confira o que mudou, e só avisa você se ele não conferiu. Isso depende de como cada cliente continua uma resposta, e não o testamos com os clientes reais nesta versão. Se o assistente termina com uma pergunta para você, nada é dito.

## Sinais, não análise

A detecção de acesso, segredos e entrada externa usa listas curtas de sinais. Detecta links quebrados entre especificação e código; não um texto errado. A linha que diz o que falta a uma funcionalidade procura arquivos novos e nomes novos de funções ou classes: não nota uma escrita dentro de uma função que já existia.

## Entre clones e máquinas

Uma funcionalidade deixada pela metade aqui e terminada por outra pessoa no clone dela pode ainda parecer pela metade aqui. A coordenação é por máquina; a equipe compartilha pelo Git. Um commit é de um colega quando está em uma branch de um remoto do Git e não foi feito aqui. O seu próprio pull request, integrado lá com squash ou rebase, volta como um dos deles. Os que chegam de outro jeito (`git cherry-pick`, `git merge --squash`, um pull de uma pasta ou de um endereço solto, `gh pr checkout`) contam como seus, e ele pergunta. Também pergunta quando um merge junta a sua alteração e a deles no mesmo teste ou verificação. Esse histórico é local: um script ou um processo em segundo plano que o falsifique pode fazer um teste enfraquecido parecer a alteração de um colega, ou pular o acordo de uma especificação. A integração em branches protegidas depende das regras do repositório.

## Ligar o sandbox { #sandbox }

Um sandbox limita onde os comandos escrevem e o que alcançam na rede. O AtipSpec não o liga. Não testamos todos os fluxos do AtipSpec dentro de um.

**Claude Code.** Digite `/sandbox` e escolha um modo, ou coloque isto nas suas configurações. Funciona em macOS, Linux e WSL2 (no Linux exige `bubblewrap` e `socat`):

```json
{
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false
  }
}
```

Os comandos ainda podem ler quase todos os arquivos; negue mais com `sandbox.credentials`. A [documentação](https://code.claude.com/docs/en/sandboxing) diz que também não é uma fronteira de segurança e recomenda um contêiner ou máquina virtual para isolar o Claude Code.

**Codex.** `workspace-write` restringe edições ao espaço de trabalho e deixa a rede desligada por padrão. Configure em `config.toml` ou use `--sandbox workspace-write`:

```toml
sandbox_mode = "workspace-write"
approval_policy = "on-request"
```

Veja as páginas de [sandbox](https://learn.chatgpt.com/docs/sandboxing) e [aprovações](https://learn.chatgpt.com/docs/agent-approvals-security).
