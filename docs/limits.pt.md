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

`bash deploy.sh`, `npm exec` ou `pip install` de um endereço fazem o que fizerem. Um que escreve os seus arquivos sem nomeá-los na linha só é visto quando termina, e não antes: se a especificação ainda não estava aprovada, esse comando se adiantou à sua resposta, e o seguinte espera por ela. Também: um comando codificado ou montado na mesma linha, e trabalho perdido sem apagar (`mv`, `truncate`, `: > arquivo`). O Git mostra se estava num commit.

## Código sensível, antes de escrevê-lo { #before }

Uma [regra que pergunta antes](decide/approve.md#before) se baseia no que cada chamada diz que escreve. Isto é o que vale, sem nada mais:

| O que escreve o arquivo | Claude Code | Codex |
| --- | --- | --- |
| O editor, ou um patch | Não é executado até você autorizar, no chat | Igual. O Codex não diz quem escreve no chat dele: o seu sim ali fica registrado como isso |
| Um comando que nomeia seus arquivos | Igual | Igual |
| Código na linha que não os diz | Não é executado. O assistente usa o editor dele | Igual |
| Um programa que os decide: um gerador, um formatador, `./script` | Pede permissão, para esse comando exato, e outra vez se mudar um programa ou uma configuração que ele possa executar. Um sim o deixa escrever em qualquer arquivo | Igual, na pergunta dele ou no seu terminal |
| Testes, compilações e servidores com o nome de costume (`npm test`, `pytest`, `npm run build`, `make test`) | São executados. Se algum escreve um arquivo sensível, isso é visto quando termina, e nada mais é escrito até você decidir | Igual |
| Uma ferramenta que não chega aos hooks, um programa que já estava em execução, ou você | É visto depois, ou no final | Igual |

Em `usage.context`, `decisions` conta as perguntas feitas e resolvidas, e as ações recusadas. Uma pergunta que é mostrada outra vez é a mesma, e uma resposta pode valer para várias. `mean_ms` é o tempo que levou para perguntar ou recusar, sem contar o início do programa. `measured.cache_reports` conta os relatórios que distinguem entradas com e sem cache. Os tokens de cache já fazem parte da entrada.

Restaurar um arquivo não é ter perguntado antes, e por isso o AtipSpec não o apresenta assim. O que um código abre, em um arquivo que não dizia nada de acessos, é conhecido pelo conteúdo: só o editor o diz antes. Para fechar o resto use o que o sistema impõe: [o sandbox](#sandbox), um contêiner, ou `CODEOWNERS` no seu repositório. Sobre um programa iniciado com `node -r` ou `ruby -r` não se pergunta: o que ele escreve é visto quando termina.

Quando você já autorizou esse código e o trabalho está verificado, não se pede que você o aceite no final: os testes, e as revisões do código e da segurança dele feitas por outros agentes, ocupam o lugar do seu olhar. O AtipSpec sabe sobre qual conteúdo foi cada revisão, e não o quão bem foi lida. Se você quer ver cada mudança assim antes que termine, dê à regra o nível `HIGH`: então ela é aceita no final.

## Pastas de build

Apagar `dist`, `build`, `out`, `target` e parecidas que o Git ignora só pergunta se algo dentro parece de uma pessoa: um banco de dados, um documento, uma chave. Imagens ou JSON escritos à mão são apagados sem pergunta.

## Comandos que continuam rodando

O que muda enquanto um comando ainda pode escrever não é ponto de partida de ninguém, em nenhuma sessão nem cliente: vai para uma tarefa ou para o próximo `finish`. Vale para um em segundo plano (`&`, `nohup`, `docker … -d`, ou deixado lá pelo seu cliente) e para um cujo fim ninguém comunicou. O que está em segundo plano é observado até passar um dia sem sinais da sessão; o que não comunicou o fim é esquecido quando a resposta termina, se não mudou nada. Duas coisas não são vistas: um programa que deixa outro rodando sem dizer isso na linha, e o que você muda à mão sem tarefa aberta nem nada rodando, que é onde começa o próximo trabalho. Também não é visto o que uma linha muda depois do `finish` ou do `checkpoint` que está nessa mesma linha.

O que você ou um programa muda com uma tarefa aberta é nomeado e não perguntado, a menos que apague um arquivo, enfraqueça um teste ou mude algo que sempre precisa de uma pessoa, como o acesso ou a infraestrutura. Um sim a um push ou a outro comando vale mesmo que um servidor ou você escreva arquivos antes de ele rodar, se o commit e a branch são os mesmos; qualquer outra coisa que o assistente rode ou edite antes o retira.

## Quem fez não é comprovado

O assistente diz que outro agente revisou; o AtipSpec confere qual conteúdo, não quem. Uma aprovação é um registro, não uma assinatura: um hook ou função do cliente pode responder ao diálogo, e o AtipSpec não distingue. A verificação do terminal é uma barreira, não uma garantia: um processo solto do seu cliente, por exemplo no próprio `tmux`, parece seu. Um comando que esconde `approve` de propósito (`app?ove`, `${X#x}`, um texto codificado, um script escrito em uma chamada e executado em outra) não é reconhecido. Um relatório de testes não prova quem os rodou, nem que os testes tratam do que mudou: fora de uma especificação, basta qualquer relatório cujos testes passaram. Também não diz em qual branch eles rodaram.

Que foi você quem escreveu um sim sabe-se pelo que o Claude Code anota no arquivo da sessão sobre quem enviou cada mensagem. Nenhum documento dele diz isso, e pode mudar: sem isso, o próprio cliente pergunta. O Codex não diz: um programa que controle a sua sessão pela interface dele, e não com um comando do assistente, pareceria você. Se o seu editor escreve algo dele antes do que você envia, o seu sim chega com isso e não conta como um sim: dê-o no seu terminal.

No Codex, isso vale para qualquer sim no chat dele: a uma especificação, a um resultado, ao código sensível, a um envio e a um apagamento. Cada um fica registrado como um sim no chat do Codex, e nunca como seu com certeza. Ao assistente são recusadas as formas de decidir por você que o AtipSpec consegue ler num comando: o próprio comando dele, e o código escrito no comando que carregue este programa, nas formas de iniciar um interpretador que o AtipSpec lê. Um programa que ele escreva e depois execute, ou um código iniciado de uma forma que o AtipSpec não lê, não é visto, e poderia fabricar esse sim. Isso vale para qualquer lugar onde você responda, também o seu terminal: é uma barreira, não uma prova. E o AtipSpec lê o comando de um envio, não os ajustes do Git. Ao assistente pergunta-se antes de escrever um que mude o que um envio manda ou para onde; mas um ajuste que já estava lá, no repositório ou na sua própria configuração do Git, pode fazer o mesmo comando fazer mais do que diz, onde quer que você responda. Se isso não basta para um projeto, responda no seu terminal, ou escolha «Ask for approval» no Codex. Que o assistente olhou algo sabe-se porque há um arquivo recente, não pelo que ele mostra.

Uma especificação que você aceitou só muda com o seu sim quando o assistente a propõe em um rascunho ou a escreve com o editor dele. Uma linha de terminal que a escreve e faz o commit ao mesmo tempo não é executada. O que o Git traz fica no lugar e conta como a especificação a partir daí: o que vem de um remoto não é perguntado, e o que foi feito neste clone (uma branch que é mesclada, um stash, um cherry-pick) é. O que ele deixa misturado e sem commit, como fazem `git merge --squash`, `git cherry-pick -n` ou `git stash pop`, pode ir para o rascunho: o seu assistente é avisado e nada se perde. Uma página também é tomada por trazida pelo Git quando um programa a escreve e faz o commit sem que a linha diga: faça commit do que você aceita.

Tudo isso vale também para [o que foi decidido](reference/artifacts.md#decisions), e mais duas coisas. O seu sim fica registrado nesta máquina: em outro clone, o AtipSpec diz que não consta nenhum. E sabe-se o que cada decisão diz, não se algo vai contra ela: isso só pode ver quem a lê.

## Testes em outras linguagens

Só Python, JavaScript e TypeScript são lidos teste a teste. Em Go, Java, Kotlin, C#, PHP, Ruby e Rust comparam-se linhas: não se vê que testes fiquem de fora pelo grupo (`@Tag`, `[Trait]`, `#[Group]`), nem o que `#[should_panic]` espera, e juntar vários testes em uma tabela pergunta.

Um teste que foi visto falhando mostra que pode falhar, e não que falha pelo motivo certo: o de um critério que [já se cumpria](quality/tests.md#already) falha porque o assistente o fez esperar o contrário. Quem revisa a mudança recebe a lista desses.

## Sem comprovação no uso diário

Enquanto era feita, esta versão foi usada em testes curtos com o Claude Code e o Codex reais, sempre em cópias de um mesmo projeto pequeno, e o que eles mostraram foi corrigido. Ninguém a usou ainda no trabalho diário, nem uma equipe. O resto foi testado com sessões simuladas, que repetem o que cada cliente escreve de verdade: uma sessão simulada não é uma real. Se o AtipSpec não consegue saber quem escreve, o cliente pergunta a você.

## Quando uma resposta termina sem conferência

O AtipSpec pede uma vez ao assistente que confira o que mudou, e só avisa você se ele não o fez. Se o assistente pede que você aceite algo sem ter mostrado tudo, o AtipSpec o manda uma vez mostrar. Depende de como cada cliente continua uma resposta.

## Sinais, não análise

A detecção de acesso, segredos e entrada externa usa listas curtas de sinais. Detecta links quebrados entre especificação e código; não um texto errado. A linha que diz o que falta a uma funcionalidade procura arquivos novos e nomes novos de funções ou classes: não nota uma escrita dentro de uma função que já existia.

Quem usa um arquivo vem do que os outros importam, em Python, JavaScript e TypeScript. Quando lendo não se pode saber, porque parte do nome é composta enquanto o programa roda ou porque há dois arquivos que poderiam ser, é contado como algo que poderia usá-lo. O que só uma ferramenta de build, a reflexão ou uma chamada pela rede une não é visto. Em JavaScript e TypeScript, quem recebe algo sem nenhum import, por uma ferramenta que o AtipSpec não conhece, não é nomeado. A [referência](reference/cli.md#what-an-import-names) diz o que é seguido.

Um arquivo é lido de novo quando mudam o seu tamanho ou as suas datas. No Windows não se vê um programa que escreve outro texto do mesmo comprimento e volta a pôr a data anterior.

Um teste é pedido quando uma mudança altera algo que outro arquivo já usava. Um comentário ou algo novo que ninguém usa ainda não o pedem, e o código que nenhum outro arquivo importa também não, mesmo que um framework o encontre pela pasta ou alguém o chame pelo nome. [O que uma mudança altera](reference/cli.md#what-a-change-alters) diz o que é visto e o que não é. Que um teste passe não diz que ele verifica o que mudou.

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
