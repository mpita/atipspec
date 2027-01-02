# Referência da CLI

Os comandos de entrega guiada funcionam em qualquer diretório do projeto. O AtipSpec procura
`.atipspec/config.yaml` e valida esse arquivo exceto ao executar `init` (veja
[configuração](configuration.md)). Erros imprimem `AtipSpec: error: ...` e
saem com 1 (veja [códigos de saída](#codigos-de-saida)). O estado de uma
entrega é derivado: `status` e `check` o calculam a partir dos arquivos e do
git a cada execução. O que a CLI registra, ela escreve como arquivos no
repositório: registros de aprovação, `progress.json`, evidência,
`review-rounds.json`, o `run.json` do executor e o recibo do arquivamento
(veja [artefatos](artifacts.md)).

**Quem executa o quê.** Na conversa guiada, o assistente executa os comandos;
você aprova na conversa, e o assistente registra sua decisão com `accept`
(veja [três decisões humanas](../flow/guided.md#tres-decisoes-humanas)). Cada
seção diz quando um comando é da pessoa ou da CI.
`atipspec <command> --help` imprime as opções.

## Projeto

### `atipspec help`

```text
atipspec help [--all]
```

`atipspec --help` lista os comandos de uso diário. `--all` lista todos, agrupados. Cada um mantém
o seu `--help`.

**Sem ID de tarefa.** `task show`, `checkpoint`, `resume` e `finish` usam a tarefa da sessão de
cliente que os executa (`CLAUDE_CODE_SESSION_ID`, `CODEX_THREAD_ID`); fora de uma, a única tarefa
que se aplica: aberta e não pausada para `checkpoint` e `finish`; para `resume`, pausada, ou
qualquer aberta se nenhuma estiver pausada. `task show` também aceita uma pausada e, sem nenhuma
aberta, mostra a última. Com nenhuma ou várias, não escolhem: listam até cinco com o comando de
cada uma, mantendo as opções dadas, e nunca usam por conta própria a tarefa de outra sessão: só
`resume`, numa sessão que não tem nenhuma, continua a que ficou parada se houver uma só. Uma interrompida numa sessão que
ainda está ali é listada e não é tomada.

Onde `resume` continua: `--session` manda sempre (sem ID escolhe também a tarefa dessa sessão);
se não, com ou sem ID, a sessão de cliente que o executa, quando `--client` nomeia esse cliente
ou é omitido. A partir de um terminal, um resume sem ID continua na sessão que tinha a tarefa,
salvo se `--client` nomear outro cliente. As aprovações só valem na sessão que as pediu.

Sem ID, uma sessão com várias tarefas abertas recebe em `task show`, `checkpoint` e `finish` aquela
em que está a trabalhar. `resume ID` sem `--session` não tira, a partir de uma sessão de cliente que
o AtipSpec já viu, uma tarefa em que outra sessão ativa está a trabalhar: imprime a linha com
`--session` que a assume de propósito. Os comandos sugeridos mantêm o seu `--root`, e o objetivo de
cada tarefa fica numa linha de comentário própria.

`begin` não lê essas variáveis: sem `--session` abre uma sessão própria. Um agente sem hooks
passa-lhe `--client` e `--session`, ou indica depois o ID da tarefa.

### `atipspec workspace`

```text
atipspec workspace [--root DIR] discover
atipspec workspace init [--shared DIR]
atipspec workspace locate ID PATH
atipspec workspace share
atipspec workspace restore [COPY] [--json]
atipspec workspace register ID PATH [--team TEAM] [--depends ID] [--partial] [--knowledge] [--json]
atipspec workspace remember [JSON_FILE|-]
atipspec workspace index [--rebuild]
atipspec workspace status [--json]
atipspec workspace search QUERY [--limit N] [--history]
atipspec workspace graph ID [--direction in|out|both] [--depth D] [--limit N] [--relation TYPE] [--history]
atipspec workspace context GOAL [--ref ID] [--depth D] [--budget N] [--independent] [--restart] [--goal-changed] [--history]
atipspec workspace task GOAL [--file FILE] [--factor FACTOR] [--action ACTION] [--budget N] [--depth D] [--role ROLE] [--client CLIENT]
atipspec workspace begin GOAL --file FILE [--criterion TEST_ID] [--session ID] [--factor FACTOR] [--client CLIENT] [--budget N] [--depth D]
atipspec workspace finish [EXECUTION] [--report JUNIT] [--checked HOW [--evidence FILE] | --unchecked]
atipspec workspace verify [--report JUNIT]
atipspec workspace evidence SHA256
atipspec workspace handoff GOAL [--state JSON_FILE|-] [--file FILE] [--action ACTION] [--factor FACTOR] [--budget N] [--depth D]
atipspec workspace resume [TASK_ID|SHA256] [--client CLIENT] [--session ID] [--reconcile]
atipspec workspace provider claude|codex
atipspec workspace mcp
atipspec workspace events [--after SEQ]
atipspec workspace dashboard [--port PORT]
```

**Quebra scripts:** `atipspec workspace status` agora imprime um resumo (no máximo 1.500
caracteres), num terminal e por um pipe. Adicione `--json` para o registro completo, com todas as
tarefas (os eventos recentes e as sessões continuam limitados). Até agora um pipe recebia JSON.

**Quebra scripts:** `status`, `doctor`, `approvals`, `agents`, `index`, `sync`, `begin`, `checkpoint`, `resume`,
`connect`, `disconnect`, `workspace register` e todos os comandos `task` respondem agora em poucas linhas, num terminal
e por um pipe: o que aconteceu, o que falta e o próximo passo. Adicione `--json` para o mesmo registro de antes
(`status` usa `--format json`). `verify` sem uma entrega agora faz o mesmo. O resto do grupo `workspace` continua a
imprimir JSON, tal como `graph`, `context` e `review` sem `--task`.

Execute a partir da raiz do workspace ou coloque `--root` antes da operação. Apenas a
descoberta e a inicialização funcionam sem manifesto. A descoberta sugere limites. A
inicialização adiciona `.atipspec/workspace.json` e entradas de ignorado locais sem alterar as
aprovações guiadas. Guarde no Git o manifesto, a memória e os contratos. Dê aos repositórios
IDs permanentes e caminhos relativos dentro desta raiz. Registre primeiro o repositório de
conhecimento se for separado. As configurações partilhadas e as locais estão separadas. `workspace.json` contém o que a equipe
partilha: IDs de repositório, dependências, equipes, o repositório de conhecimento, regras,
orçamentos e a disposição relativa habitual. `.atipspec/local.json` contém o que é de uma
máquina e nunca é versionado (está em `.atipspec/.gitignore`): `paths` indica onde um repositório
vive aqui quando as suas pastas são outras, e `preferences` pode baixar `tokens`, `retention`,
`idle_seconds` e `budgets`. Uma preferência acima do valor da equipe não é aplicada e o `doctor`
avisa. As regras são só da equipe. Num workspace multirrepositório cuja raiz não está no Git,
`share` publica a configuração da equipe como `.atipspec/workspace.shared.json` no repositório de
conhecimento (o `workspace.json` da raiz é mantido como `workspace.json.before-share`); um segundo
desenvolvedor clona o repositório de conhecimento e os serviços de que precisa com qualquer
disposição, executa `init --shared DIR` com a cópia do conhecimento e `locate ID PATH` para cada
repositório cuja pasta seja outra. Os repositórios não clonados ficam ausentes, não inexistentes.

Repita as opções de equipe e dependência quando necessário. Um
checkout ausente mantém as suas relações declaradas. Marque a cobertura parcial explicitamente.

Passe a `remember` um objeto JSON por entidade. Atualizar o mesmo ID substitui a sua definição
em `.atipspec/memory/` no repositório de conhecimento; o Git mantém o histórico. Os exemplos
supõem os repositórios `api` e `web` registrados.

```json
{"id":"access","kind":"requirement","scope":"workspace","state":"current","text":"Display permissions","links":[{"type":"decided-by","to":"mem:display"}]}
```

```json
{"id":"display","kind":"decision","scope":"organization","state":"current","text":"Show names","reason":"Make permissions readable","links":[{"type":"specifies","to":"mem:list"}]}
```

```json
{"id":"list","kind":"contract","scope":"repo:api","state":"current","text":"List permissions","provider":"api","exports":{"list":"string[]"},"requires":{"web":{"list":"string[]"}},"source":"schema.json"}
```

```json
{"id":"guard","kind":"policy","scope":"organization","state":"current","text":"Protect exports","rules":[{"action":"export","level":"FORBIDDEN"},{"path":"infra/**","level":"HIGH"}]}
```

Executado por um assistente, `remember` não muda nem aposenta uma política ou uma restrição que esteja `current`: ele é instruído a escrever
esse arquivo com o seu editor, e a pessoa é perguntada antes.

Use `current`, `proposed`, `discarded`, `superseded`, `observed` ou `inferred` (deduzido, só
como contexto opcional). Os tipos incluem product, domain, component, behavior, requirement,
specification, business_rule, acceptance_criterion, risk, decision, architecture, constraint,
policy, contract, dependency e evidence. Para sinalizar um desacordo, dê a duas definições
vigentes a mesma chave `claim`. A fonte opcional de um contrato é relativa ao provedor: um mapa
JSON de operação para assinatura ou um documento OpenAPI 3.0 ou 3.1 em JSON ou YAML (YAML precisa
do opcional `uv tool install "atipspec[openapi]==1.0.1"`, lido com o carregador seguro). Do OpenAPI, cada
operação é identificada por `operationId` (ou `MÉTODO /caminho`) e a sua assinatura cobre método,
caminho, parâmetros, corpo do pedido e respostas; os `$ref` locais são resolvidos. Com
`"exports": {}` o documento é a declaração. Um documento é reconhecido pela versão `openapi`
ou `swagger` do seu primeiro nível, esteja onde estiver no arquivo. Swagger 2.0, referências a outros
arquivos ou URL, YAML sem PyYAML, callbacks, webhooks e links de resposta não são lidos, e
esquemas aninhados a mais de seis níveis só são comparados até essa profundidade; tudo isso
aparece como limites («OpenAPI coverage incomplete», «Not verified»), e o contrato nunca é então
dado como compatível. As
operações são nós do grafo que o documento fornece. Diferenças e requisitos de consumidores não
atendidos aparecem como problemas. O Markdown guiado é observado
independentemente da sua aprovação. A busca inclui o histórico apenas quando solicitado.

**Armazenamento.** Duas bases SQLite locais, ambas ignoradas pelo Git. `.atipspec/index.db` é
derivada: arquivos, grafo, busca e cache. Pode apagá-la ou reconstruí-la a qualquer momento. O
projeto é lido de novo sozinho, uma vez, quando uma versão lê os arquivos de outra forma, a versão
do Python muda ou o leitor de YAML é instalado; uma versão que não muda nada disso não lê nada de
novo. Um projeto de mais de 1.000 arquivos é lido em turnos curtos, e outras sessões trabalham entre
um e outro. `.atipspec/state.db` é operacional: tarefas, sessões, turnos, eventos, reservas,
aprovações, o que um comando encontrou antes de ser executado e o registro dos registros selados.
Uma reconstrução nunca a altera. Os checkpoints, execuções e evidências selados ficam em
`.atipspec/state/records/`, e cada um diz que versão o fez. Com um índice danificado, feche os
clientes e execute `atipspec index --rebuild`; uma página aberta de `monitor --web` também o diz.
Apenas os arquivos do índice são separados em `.atipspec/tmp/`. Uma `state.db` danificada nunca é
movida automaticamente.

`restore` lista as cópias de `state.db` feitas antes de uma versão mudar a forma dela, ou põe uma de
volta. Qualquer um pode listá-las; só uma pessoa num terminal põe uma de volta, e o que há ali agora é copiado antes. Veja
[compatibilidade](compatibility.md#copies).

Python usa extração AST. Os padrões e chamadas de JS/TS são aproximados. As outras linguagens
têm cobertura de arquivo. Arquivos acima de 1 MB recebem hash sem análise. Um arquivo que não
pode ser analisado, um documento que não pode ser lido ou um repositório que não está aqui só importam para a tarefa que os
muda ou depende deles; então você pode aceitar. Os IDs do grafo
incluem `repo:api`, `dir:api:src`, `file:api:src/users.py#Users.list` e `mem:access`. Use as
arestas de entrada para o impacto. A profundidade vai de 1 a 8, até 300 arestas. Os ciclos
cobrem apenas o subgrafo devolvido.

O contexto classifica as fontes em obrigatórias, diretamente relevantes, opcionais e
históricas. Quando as restrições e políticas em vigor não cabem inteiras, de cada uma é dado o começo, e as que mesmo assim não
cabem são contadas: o trabalho continua e o assistente é informado de onde lê-las. Se não cabe nem uma, ou se o repositório que as tem falta ou está incompleto, como em um
sparse checkout, nenhuma é dada e o seu assistente não pode fazer nada, nem sequer ler: aumente `tokens` ou traga o repositório inteiro. Com um `--budget` próprio você as recebe inteiras ou nada. O orçamento estima o texto a três bytes UTF-8 por token. Defina
`tokens` no manifesto ou reduza-o por pedido. As recomendações são CONTINUE, ISOLATE_RESEARCH,
DELEGATE, CHECKPOINT ou FRESH_CONTEXT; são sugestões. Através dos hooks, uma sessão
recebe cada entrada uma vez, e outra depois que o cliente compacta ou limpa a conversa. De uma muito longa chega com o pedido só o começo, com o nome do seu arquivo, e inteira com a primeira edição do trabalho de que ela trata. Os papéis são opcionais. Uma tarefa combina fatores
explícitos, caminhos do escopo e as regras aplicáveis mais estritas. LOW é executado de forma autônoma, MODERATE com os seus
testes, HIGH prepara a alteração e espera uma pessoa antes de a integrar ou da operação
sensível, CRITICAL espera uma pessoa antes da ação sensível e FORBIDDEN bloqueia.

**Risco.** O nome de uma pasta, por si só, não pergunta a ninguém. Um arquivo sob um caminho como
`auth/`, `permissions/` ou `security/` é HIGH apenas se for código ou configuração e o seu conteúdo,
antigo ou novo, tratar do controle de acesso, outro código o usar ou não puder ser lido. Em qualquer
outro arquivo, remover ou alterar uma verificação de acesso, ou adicionar algo que abre o acesso,
também é HIGH. Documentos, estilos e testes não contam pelo caminho (os testes enfraquecidos têm a
sua própria verificação). Migrações, SQL, infraestrutura, dependências, credenciais, regras do
workspace, configuração dos clientes, `AGENTS.md` e `CLAUDE.md` contam pelo tipo. Os sinais são
padrões de texto: podem não ver uma verificação escrita de forma incomum, e são avaliados de novo
com o conteúdo final no `finish`. Uma linha de shell que baixa código e o executa, em qualquer
forma, é CRITICAL (`remote-code`); só baixar, não. O trabalho que uma pessoa rejeitou, ou que espera
uma decisão, mantém a reserva dos seus arquivos enquanto está em pausa. Quem continua outro trabalho
em pausa e não verificado é comparado com o conteúdo anterior a esse trabalho. O mesmo vale para o que
mudou fora dos arquivos de uma tarefa ou não se sabe quem mudou, também depois de `resume --reconcile`,
até que responda por isso uma tarefa que se completa ou uma pessoa. Uma configuração do workspace que
um comando mudou é perguntada também no próximo trabalho, até que uma pessoa a aceite.

**De quem é uma alteração.** O trabalho é comparado com o último conteúdo pelo qual alguém respondeu: o que deixou uma tarefa
concluída ou uma pessoa, ou o que o Git trouxe de outros. O que um `git pull` ou o merge de uma branch remota traz não é de
ninguém daqui: não interrompe nenhuma tarefa nem conta contra nenhuma. Um teste ou uma verificação de acesso enfraquecidos aqui
continuam comparados com o que havia antes, mesmo que a tarefa seja pausada ou cancelada, a alteração seja confirmada ou um
formatador reescreva o arquivo. O merge de uma branch feita neste clone conta como trabalho feito aqui. Um commit é de outra
pessoa quando está em uma branch de um remoto e este clone não o fez, tanto para testes e verificações como para especificações.
Em um arquivo que os dois mudaram, só a sua parte conta como sua quando vem depois da deles (`git pull --rebase`, ou uma
alteração feita após o pull). Quando um merge junta as duas, tudo conta como seu e pergunta-se a uma pessoa, também se o que foi
enfraquecido é a parte deles. Uma pasta registrada dentro de um repositório maior segue o histórico dele. Contam como seus, e
pergunta-se a uma pessoa: um commit de outros trazido com `git cherry-pick`, `git merge --squash`, `git pull` de um endereço ou
`gh pr checkout`. O que uma pessoa aceitou em uma tarefa não é perguntado de novo em outra que estava aberta então, enquanto for
igual e essa outra não o tiver escrito; não deixa executar nenhuma ação. Quando uma tarefa que ainda não mudou nada passa para
outra branch, ela parte do que essa branch tem. Quando o que bloqueia uma tarefa vem de um trabalho anterior que ninguém
verificou, a mensagem nomeia essa tarefa. Se o registro do que havia quando uma tarefa começou se perder, a mensagem dá a saída:
`atipspec task cancel ID`.

Só o código conta: comentários, docstrings, formatação, a ordem dos imports, nomes de classe e estilos
não, nem uma verificação de acesso que passa inteira para outro arquivo da tarefa ou que só recusa mais.
As páginas e os componentes são julgados como qualquer outro arquivo, seja qual for a pasta: quem decide
quem pode fazer o quê é o servidor. Os modelos e as páginas que são executados no servidor contam como código. Uma aprovação cobre o conteúdo que a pessoa viu: se um arquivo que
precisa de decisão mudar depois, o `finish` pergunta de novo. O
trabalho que começou antes de uma atualização do AtipSpec não pode ser comparado, por isso pergunta e
diz isso.

**O que um comando faz.** Uma linha que escreve um arquivo é uma edição, também com uma opção de saída
como `curl -o`, `pytest --junitxml` ou `eslint --fix`; escrever em `.atipspec/tmp/` ou em `/dev/null`
não é. Também é classificado o que `sh -c`, `eval`, `timeout`, `sudo` ou `ssh` executam, e o `command`
de qualquer outra ferramenta. Descartar trabalho não confirmado (`git checkout .`, `git restore`,
`git stash drop`) é uma eliminação; `git checkout release/1.x` não é, salvo se um arquivo tiver esse
nome, nem `rm` de algo em `.atipspec/tmp/`, de um arquivo concreto da pasta temporária ou de qualquer coisa da pasta que o Claude Code dá a cada sessão para os seus arquivos (`scratchpad_dir`; o Codex não diz qual é a dele). Também não o é
eliminar o que um build volta a criar (`dist`, `node_modules`, `__pycache__`…) se o Git o ignorar. Em `dist`, `build`, `out`,
`target`, `coverage`, `htmlcov`, `bin`, `obj` e `_build` pergunta quando encontra algo que parece deixado por uma pessoa: uma base de dados,
um dump ou uma cópia, também compactados, um documento de escritório ou um PDF, uma chave ou um `.env`, outro checkout do Git, uma
pasta chamada `local`, ou um `.md` ou `.txt` que nenhuma ferramenta conhecida escreve. Também pergunta se um segundo não chega para
olhar. O que é igual a um arquivo que o Git guarda não conta. No primeiro nível de `bin` também conta um script: o que começa por `#!` ou termina em `.sh`, `.bash`, `.zsh`, `.fish`, `.py`, `.rb`, `.pl`, `.ps1`, `.js`, `.mjs`, `.ts`, `.bat`, `.cmd`, `.php`, `.lua` ou `.sql`. Os certificados e armazéns de chaves, `id_rsa`, os cadernos (`.ipynb`), `.psd` e `.blend` contam em qualquer lugar. Nada mais é reconhecido: uma imagem, ou um script noutro lugar, é eliminado sem perguntar. O texto de um
here-document são dados apenas se o ler um comando que só guarda ou mostra texto e nada o executar depois na
linha; a mensagem de `git` e `gh` também são dados. Enviar um arquivo para fora pergunta, também dentro de um
endereço ou como cópia (`scp`, `aws s3 cp`, `| ssh`); enviar dados para esta máquina, não, salvo se a linha definir um proxy (`http_proxy=…`). Uma linha que não se consegue ler pergunta
quando nomeia algo grave. Executar um arquivo que um comando anterior da sessão baixou (`curl`, `wget`, `scp`, `aws s3 cp`, `gsutil cp`…) ou
desempacotou de um download também pergunta,
e iniciar outro cliente de código também. Uma pasta nova que saiu de um arquivo compactado conta inteira, também depois de movida, exceto um
script que o agente escreve nela e executa pelo nome. Um download que falhou só é esquecido quando a sua linha dizia para onde ia o arquivo e ali não há nada. Os arquivos protegidos são reconhecidos sem distinguir maiúsculas
e através de curingas, chaves e variáveis. Quando um comando do qual não se esperava escrita alterou
arquivos e não havia nenhuma tarefa aberta, essas alterações recebem a sua própria tarefa quando o
comando, a resposta ou a sessão termina; o aviso diz que mudaram entretanto, não quem as fez. Um comando
que continua depois da sua chamada (a opção de segundo plano do cliente, `&`, `nohup`, `setsid`, `disown`, `docker … -d`), ou cujo
fim ninguém comunicou, é seguido até passar um dia sem sinais da sua sessão: o que ele muda, também `workspace.json`, vai para uma
tarefa ou para o `finish` seguinte, em qualquer sessão ou cliente. Quando um `finish` se completa, ou uma pessoa cancela a tarefa,
esse conteúdo é o novo ponto de partida. Se a
branch mudar antes de a tarefa ter alterado algum arquivo, o trabalho continua ali. Depois,
também continua numa branch nova que um comando da tarefa cria a partir do mesmo commit sem mudar mais nada
(`git switch -c`), salvo se tiver nome de branch partilhada (`main`, `release/…`) ou de uma que um remoto já
tem. Qualquer outra mudança de branch interrompe a edição seguinte, nunca uma leitura: a mensagem traz a linha
`atipspec resume … --reconcile` que a pessoa executa no seu terminal depois de revisar a mudança. Uma tarefa declara até 100 arquivos, e podem verificar-se até 5000 alterados pelos
seus comandos.

**Como um comando é lido.** Os comandos habituais estão numa tabela. Dos outros (uma shell, um interpretador, `ssh`, um
programa que não está na tabela) o AtipSpec não descobre o que fazem: são uma edição incerta e, se o texto que recebem nomeia
algo grave, como `rm` ou `terraform apply`, uma pessoa decide. O código dado a um interpretador conta apenas quando executa
comandos (`os.system`, `child_process`…), elimina arquivos, envia dados para fora ou nomeia um arquivo com credenciais. Conta também
quando o interpretador é iniciado de outra forma: com outras opções antes do código (`python3 -O -c …`, `node -r m -e …`,
`bash +e -c …`), com o código colado à opção (`python3 -c"…"`), dado a um módulo (`python3 -m timeit …`) ou através de um programa que
o inicia (`uv run -- python -c …`, `flock x python3 -c …`). Um `#` é com certeza um comentário no início de uma linha ou depois de um
espaço ou de uma tabulação. Em qualquer outro lugar, e dentro de um `${…}`, de um `((…))` ou de um padrão entre parênteses que continua
aberto, ou depois de `=~`, pode não ser um comentário para um shell: a linha é julgada das duas maneiras e conta a pior.

| O que acontece | Quando |
| --- | --- |
| É recusado | Um comando leria um arquivo com credenciais (`cat .env`, `cp .env x`, `python3 tool.py .env`), um código que nomeia um também usa a rede, ou a linha registraria uma decisão que é de uma pessoa, também repartida entre vários comandos (`alias a=atipspec; a approve`) |
| Pergunta-se a uma pessoa | Elimina, descarta trabalho não confirmado, implanta, migra, publica, integra (`git push`, `git pull`, `git fetch` de um endereço ou para um branch ou referência seus), move um branch à força (`git branch -f`), escreve ou elimina dentro de `.git/` sem o Git (ler ali não pergunta), muda onde está um remoto (`git config remote.origin.url …`), envia arquivos ou variáveis para fora, precisa de mais privilégios, executa o que foi baixado, inicia outro cliente de código ou altera os arquivos que governam o AtipSpec. Também quando o código de um script, ou um texto que `echo` escreve em um arquivo, nomeia um arquivo com credenciais: a pergunta diz `Why: names a file with credentials` |
| Segue | Lê, testa, compila, instala dependências ou edita os arquivos do projeto |

`echo .env >> .gitignore` também pergunta. Um código que só abre o arquivo para uma biblioteca (`load_dotenv(…)`, `dotenv_values(…)`, `config(…)`,
`verify=`, `cert=`) e usa a rede pergunta, não é recusado. Não perguntam: `git fetch origin feature/login`, formatar ou listar um arquivo
recém-baixado (`python3 -m json.tool`, `python3 -m zipfile -l`, `npx prettier --write`) nem copiar `.claude` para a pasta temporária. Eliminar
uma especificação com `rm` ou `git rm` é uma única pergunta.

**O que não se vê.** Isto evita acidentes. Não é uma fronteira de segurança, e estes comandos não perguntam a ninguém:

- Um segredo que a linha não nomeia: `grep -r PASSWORD .`, `tar czf - .`, `docker compose config`, uma biblioteca que
  carrega `.env` sozinha ou um nome montado aos pedaços. Nem um comando que o imprime: `gh auth token`,
  `kubectl get secret -o yaml`, `cat ~/.config/gh/hosts.yml`.
- Uma ferramenta, ou uma ordem de uma ferramenta, que não está na tabela: `redis-cli FLUSHALL`, `rclone copy`, `argocd app sync`,
  `mvn deploy`, `gradle publish`, `gem push`, `yarn npm publish`, `docker compose push`, `npm unpublish`,
  `aws ec2 terminate-instances`, `gh api -X DELETE`, `ssh` para outra máquina, `mail`, `kill`, `reboot`, `psql < arquivo.sql`…
- O que faz um script do projeto ou um pacote instalado: `bash deploy.sh`, `npm exec`, `pip install` de um endereço. Nem o
  código dado a um interpretador através de um deles (`bundle exec ruby -e …`), nem o que um módulo do Python traz e executa.
- Uma página de especificação escrita por um script que também esconde o commit. `git reflog expire`, `git reflog delete`, `git
  update-ref refs/remotes/…`, `GIT_REFLOG_ACTION=` (também com `export` ou `declare`), `core.logAllRefUpdates`, escrever dentro
  de `.git/` (também com `git log --output=`) e `git config` quando escreve onde está um remoto ou o que se envia a ele, `url.….insteadOf`,
  `push.default`, `branch.NOME.remote` ou `branch.NOME.pushRemote`, também para tirá-lo, perguntam quando a linha os nomeia. Também
  `git config -e`, um desses ajustes dado com `-c` a um fetch ou através de um alias criado na mesma linha, e uma opção do próprio
  `git` que o AtipSpec não conhece.
- Um ajuste do Git cujo nome a linha não diz inteiro (`git config "$K" …`), um dado com `GIT_CONFIG_COUNT`, ou o editor do Git
  que outro comando da linha define (`export EDITOR=…`).
- Um shell ao qual se diz para não ler comentários (`shopt -u interactive_comments`), e qualquer outra forma de escrever um que
  aqui não se conhece: a leitura de uma linha não é um shell.
- Um script, ou um processo em segundo plano, que falsifica o histórico local do Git: um teste enfraquecido nele pode passar por
  uma alteração de outra pessoa. O mesmo com o que volta do remoto como um commit que este clone não fez: o seu próprio pull
  request integrado com squash ou rebase, ou o que você publica de outro worktree que já não existe.
- O trabalho que se perde sem uma eliminação: `mv`, `truncate`, `: > arquivo`. O Git mostra-o se estava confirmado.
- Um comando codificado, ou construído por outro, na mesma linha. O mesmo com uma decisão escondida de propósito: `app?ove`,
  `${X#x}`, um texto codificado, ou um script escrito em uma chamada e executado em outra.

`tests/shell_lines/`, no repositório, tem as listas de comandos com o que se espera de cada um. Se precisar de mais, ligue o
sandbox do seu cliente: veja [Arquivos com segredos e o sandbox](../limits.md#sandbox).

**Ciclo de vida.** Uma sessão é uma conversa de um cliente. Um turno é um prompt e a sua
resposta. Um prompt nunca cria uma tarefa: quem a cria é a primeira edição de uma sessão sem
tarefa aberta, com o objetivo desse turno. Os prompts seguintes são turnos da mesma tarefa. O
que é enviado enquanto o cliente ainda trabalha espera como um turno próprio. O fim de uma
resposta deixa a tarefa `implemented` (alterações não verificadas) ou `waiting_input`; nunca a
conclui. Na primeira vez que ela deixa alterações sem conferir, o hook pede ao assistente que
continue e as confira; a pessoa só é avisada se ele não conferiu. Nada é dito quando a resposta
termina com uma pergunta para ela. Os estados são `created`, `ready`, `in_progress`, `waiting_input`, `waiting_approval`,
`blocked`, `implemented`, `verification_pending`, `verified`, `completed`, `failed`,
`interrupted` e `cancelled`. Apenas `finish` conclui uma tarefa, e só quando cada
verificação obrigatória passa ou uma pessoa a aceitou. ACCEPTED, SKIPPED e UNKNOWN nunca contam como aprovadas.

Begin registra uma linha de base de edição delimitada. Finish verifica o delta indexado, o
escopo, as dependências, os contratos, a solidez de cada teste, a atualidade dos relatórios e a
política atual. A partir de MODERATE, código ou dependências alterados exigem um relatório JUnit
posterior à última alteração, e os critérios nomeados também: veja [quando um teste é
necessário](../quality/tests.md#needed) e [o que uma mudança altera](#what-a-change-alters). Com risco, primeiro vem o relatório e depois a pessoa
decide, uma só vez. Sem relatório, só uma pessoa pode aceitar que a tarefa termine, com
[`approve --no-tests`](#atipspec-approve). Um comando de efeito incerto conta quando termina: se alterou arquivos que um
programa executa, a alteração é MODERATE enquanto continuarem alterados; se não alterou nada, ou
só texto, não acrescenta nada. Um relatório com testes que falharam mantém a tarefa aberta até
ser substituído por outro mais recente no mesmo caminho ou por um em que esses casos passem: não
basta omiti-lo nem a aprovação de uma pessoa. Uma ação CRITICAL, o trabalho HIGH no finish e um
finish cujos testes deixam de esperar um valor existente que o objetivo não menciona esperam em
`waiting_approval` a decisão de uma pessoa. A evidência vincula o snapshot e os resultados
importados por digest, sem autenticar a sua procedência. Handoff aceita listas chamadas `scope`,
`completed`, `pending`, `criteria`, `decisions`, `discarded`, `risks` e `evidence`. Resume
aceita o ID de uma tarefa aberta ou um checkpoint. Alterações no escopo da tarefa ou nas
decisões e contratos em que se apoiava param a retomada até que você as revise e passe
`--reconcile`. Uma aprovação nunca passa para outra sessão; a mesma sessão conserva as suas.

O servidor MCP por stdio expõe estas ferramentas, cada uma com um efeito declarado (`read` ou
`state`). Os relatórios XML devem estar em `.atipspec/tmp/`. A retenção de eventos padrão é
1.000. Em `.atipspec/workspace.json` defina `retention`, `idle_seconds`, `budgets` por tarefa e
`approvals` ([quando uma pessoa decide](configuration.md#atipspecworkspacejson)).
O contexto estimado e o consumo comunicado pelo provedor são registrados separadamente. O
consumo desconhecido fica como null.

`status search graph context task begin finish evidence resume tasks show agents review checkpoint`

```json
{"retention":1000,"idle_seconds":120,"budgets":{"tools":40,"retries":3,"seconds":900,"delegations":2,"estimated_tokens":8000,"tokens":12000,"cost":2.5}}
```

### `atipspec doctor`

```text
atipspec doctor [--root DIR] [--probe] [--json]
```

Uma linha por cada área que precisa de atenção (WARN, ERROR, NOT_CONFIGURED, UNAVAILABLE, UNSUPPORTED ou UNKNOWN),
primeiro os erros, e uma linha com as que estão OK: ambiente, dependências, workspace, configuração, permissões,
provedores, SQLite, índice, FTS, conhecimento, repositórios, memória, agentes, e se os arquivos que o `init` escreveu
são desta versão. `--json` acrescenta o detalhe de cada uma e as limitações conhecidas.
Um workspace saudável pode não ter clientes. A linha cli indica se o `atipspec` do PATH é a
instalação em uso; outra diferente no PATH (uma versão anterior) é um aviso. Sai com 1 apenas
quando a política obrigatória ou o armazenamento não podem ser usados.

### `atipspec connect`

```text
atipspec connect claude|codex [--root DIR] [--project] [--dry-run | --check | --disconnect] [--probe] [--json]
```

O `init` cobre o trabalho diário. O `connect` adiciona para um cliente os mesmos hooks, bloco e skill,
além do servidor MCP do projeto: use-o apenas se quiser MCP. O `disconnect` remove o que qualquer um
dos dois escreveu e mantém o que você adicionou ou editou, listado em `kept`. Num projeto guiado
(`.atipspec/config.yaml`), e para um cliente que se sabe não ter hooks (mais antigo que o
suportado, Windows ou desativados), o `connect` escreve um bloco neutro que se apoia nas
ferramentas MCP e não instala a skill `atipspec-work`. Sem `--probe` a versão não é verificada e o
bloco e a skill diários são escritos.

Pré-visualize, verifique, instale ou remova a integração do projeto. O projeto é o único
destino. Pré-visualize antes de escrever. Um conflito cancela todo o grupo de alterações. Apenas
a sondagem explícita executa o comando de versão do cliente. Sem uma versão verificada são
instaladas apenas as instruções e o MCP. Os hooks instalados por versões anteriores são
atualizados no lugar. O Claude Code recebe SessionStart, UserPromptSubmit, PreToolUse,
PostToolUse, Stop, Interrupt e SessionEnd; o Codex recebe também PostModelRequest, que comunica
o consumo de tokens, e executa SessionEnd e Interrupt com um limite de 3 segundos. Aprove o
servidor MCP do projeto e os hooks em cada cliente.

O que cada cliente permite ao AtipSpec, verificado para esta versão (`doctor` informa o estado real):

| Capacidade | Claude Code | Codex |
|---|---|---|
| Hooks (com `--probe` e uma versão compatível) | sim | sim, a partir da versão que o `doctor` indica |
| A pessoa decide no próprio aviso do cliente | sim, nos modos de permissões default, acceptEdits, plan e auto | só para aprovar, no modo default, com as regras que o `connect` instala (experimental) |
| A pessoa decide sobre o trabalho respondendo no chat | sim, quando anota quem enviou cada mensagem (visto na 2.1.358) | sim, numa sessão da pessoa; não diz quem escreveu |
| Decisões quando os avisos são omitidos (`bypassPermissions`, `dontAsk`, `claude -p`, Agent SDK) | só CLI | só CLI |
| Consumo de tokens | não informado | informado (PostModelRequest) |
| Custo, subagentes | não informado | não informado |
| Hooks de fim de sessão e interrupção | sem limite do AtipSpec | limite de 3 segundos |

O cliente informa que uma chamada foi executada, não quem a permitiu: uma decisão tomada no aviso
do cliente é registrada como «client permission prompt», nunca como uma identidade confirmada. Um
hook ou callback de permissões configurado no cliente pode responder a esse aviso; o AtipSpec não consegue distingui-lo.

O Codex pergunta através de `.codex/rules/atipspec.rules`, que `connect codex` instala junto com os
hooks e `disconnect codex` remove. As regras são um recurso experimental do Codex: ele só as lê num
projeto confiável e ao iniciar, por isso inicie uma sessão nova depois de conectar. Se o arquivo
faltar, tiver sido editado ou for posterior à sessão, ou se o modo de permissões não for o default,
o hook nega o comando e a pessoa aprova num terminal.

Os arquivos que o connect escreve não nomeiam nenhum caminho desta máquina, por isso a equipe pode
versioná-los: os hooks executam `atipspec hook CLIENTE` e o servidor MCP `atipspec workspace mcp`,
e ambos encontram o workspace a partir do diretório em que o cliente os lança. Nomeiam `atipspec`
quando o do PATH é esta instalação; caso contrário, nomeiam o caminho absoluto desta instalação,
o connect avisa e esses arquivos não devem ser versionados. O PreToolUse falha de forma segura em
ambos os clientes se o hook não puder ser executado (`onFailure: block`; Codex a partir de
0.173.0). O bloco, a skill e a regra levam a versão que os escreveu e uma marca do seu conteúdo:
qualquer clone sabe se alguém editou um deles. O próximo `init` ou `connect` atualiza os que ninguém
editou, mantém os outros e não toca no que uma versão posterior escreveu.

### `atipspec disconnect`

```text
atipspec disconnect claude|codex [--root DIR] [--dry-run] [--json]
```

Remove exatamente o que connect ou init adicionaram, usando o recibo local ou, num clone sem ele, as marcas do que o AtipSpec escreveu. De um arquivo editado
depois, só é removido o que o AtipSpec escreve; o que você editou permanece e aparece em `kept`, ou
como conflito quando não é possível separar. Num clone nada diz quem pediu que o Claude Code não leia arquivos com segredos: essas regras permanecem, e ele avisa. Se você apagou o bloco inteiro, é um conflito e nada é removido: execute `atipspec init` (num projeto guiado, `atipspec connect` com esse cliente) para repô-lo e depois desconecte. Os hooks negam a um agente que tente
executar este comando ou editar a partir de uma shell os arquivos de hooks do cliente.

### `atipspec hook`

```text
atipspec hook claude|codex [--root DIR]
```

A configuração gerada envia JSON pelo stdin. Cada chamada de ferramenta é classificada por uma
tabela de efeitos declarados; os comandos de shell são divididos como o shell faz, com as suas
aspas e substituições, e cada parte é classificada: um comando só é uma leitura quando todas são
leituras conhecidas. Ferramentas desconhecidas contam como edições de efeito incerto. As
ferramentas com caminho de arquivo só trabalham dentro do workspace; a exceção é ler as saídas
longas que o Claude Code guarda para essa mesma sessão. O adaptador pode negar chamadas
reconhecidas. Mantenha ativas as permissões nativas e a CI.

Quando uma sessão começa, o hook acrescenta, depois do contexto obrigatório e das tarefas abertas,
um mapa do projeto de no máximo 1500 caracteres. Se os arquivos do projeto são de uma versão anterior
ou posterior, diz isso uma vez na sessão, para que o assistente avise você. O mapa traz: pastas principais, pontos de entrada declarados,
como correm os testes e os comandos `search` e `impact`. Leva apenas nomes do índice, nunca
conteúdo de arquivos, e não se repete em cada pedido.

Quando o cliente compacta a conversa, as regras em vigor são ditas de novo, com o trabalho aberto: o que foi pedido, o que foi
acordado, o que mudou e o próximo passo.

Com cada pedido, também com trabalho aberto, o hook acrescenta até 8 coisas registradas que compartilham palavras com todo ele:
decisões, regras, contratos e especificações que a sessão não recebeu. São encontradas pelas palavras e não pelo significado: alguma
pode tratar de outra coisa, e pode faltar o que está escrito em um idioma diferente do pedido. Um rascunho é dado como o que é,
“Nobody accepted it”. A especificação aceita vai ao lado quando o pedido também trata dela. O mesmo vale para [o que foi decidido](artifacts.md#decisions). De uma página de
`.atipspec/decisions/` é dito que não consta o sim de uma pessoa, a menos que alguém tenha aceitado esse texto nesta máquina ou, com entrega guiada, tenha sido aceita com o
[contrato](../flow/contract.md) e continue como então. O que um hook
acrescenta à conversa é cortado em 9900 caracteres no Claude Code e em 9900 bytes no Codex, porque eles cortam os textos mais longos.

Um prompt é um turno da tarefa da sessão, não uma tarefa nova. O mesmo ID de turno com o mesmo
texto é um só envio; o Claude Code dá a um prompt que espera o ID da resposta em curso, por isso
o ID sozinho não decide. Sem um ID de turno do cliente, o mesmo prompt repetido em 10 segundos é
o mesmo envio e fica registrado como duplicado inferido. Depois de um turno que terminou o
trabalho (Stop) ou de um checkpoint, um pedido novo cuja primeira edição toca só arquivos sem
relação conhecida com a tarefa (nenhum arquivo partilhado, import, chamada, ligação declarada,
dependência de repositório nem contrato) abre a sua própria tarefa; o que estiver relacionado
continua na mesma tarefa como esclarecimento. A separação fica registrada como inferida.

### `atipspec sync`

```text
atipspec sync [--root DIR] [--rebuild] [--json]
```

Atualiza os arquivos locais e a memória. Este comando nunca contacta um remoto.

### `atipspec index`

```text
atipspec index [--root DIR] [--rebuild] [--json]
```

Alias de sync. Rebuild regenera o índice derivado; tarefas, aprovações e evidências são
mantidas.

### `atipspec search`

```text
atipspec search QUERY [--root DIR] [--limit N] [--history] [--json]
```

Procura nós vigentes e observados. Peça o histórico explicitamente para decisões retiradas. O
que só um rascunho de uma especificação diz é dado como tal, com o estado `proposed`. A
resposta, de no máximo 1500 caracteres, dá cada definição com esse nome exato como
`caminho:primeira-última` linha, com os arquivos e linhas que a usam, e depois algumas outras
correspondências. Um uso que tem uma ligação no índice é dado tal qual. Em JavaScript e TypeScript o import decide, e uma
palavra não é um uso: [mais abaixo](#who-takes-it) se diz como. De todo o resto, outros arquivos indexados que escrevam o
nome como palavra, fora linhas de comentário, são listados como `by name`: primeiro os que importam
o arquivo ou uma reexportação dele (também com o nome novo, se é exportado como outro), depois o
resto. Nem todos: para uma função ou classe (não um método), um arquivo que define o mesmo nome no
seu nível superior, ou que chama outra definição dele, e não importa nem o arquivo nem uma
reexportação, só é listado se escreve `.nome`. Um nome de Python que o arquivo também liga de outra
forma (um parâmetro, uma atribuição, um `def` ou `class` aninhado, `global`, dois imports diferentes)
não é tomado pelo import: o uso sai como `by name`. Um nome definido várias vezes mantém separados os usuários ligados de cada
definição. Quando uma definição se repete num arquivo (sobrecargas, uma propriedade e o seu setter),
o intervalo é o da última que roda e as outras vêm como `also at`. Sob `Could use it, by what they import` vêm os
lugares cujo import poderia ser esse arquivo, sem que ninguém possa saber lendo. `used by: no mention in the indexed files`
só é dito quando foi procurado: nenhum import é esse arquivo nem poderia ser, e nenhum outro arquivo indexado escreve um
nome que ele define nem o seu: com a extensão (e a pasta, quando vários têm esse nome) ou, se é um módulo de Python, no
começo de um texto ou fora do código, com as suas pastas (`apps.users.urls`). Também diz quando nada
corresponde e que arquivos não puderam ser analisados, e conta o que deixa de fora.

`--json` dá cada resultado com os campos anteriores mais `path`, `line`, `end`, `also` quando existe
e, nas definições, `used_by`, completo, `could_use`, com `path`, `line` e o que importa em `imports`
(`*` é o que só se sabe enquanto roda), e `not_looked_for`, o que se pode dizer quando não há nenhum;
`workspace search` continua a imprimir JSON.

Por MCP, `search` e `graph` cortam as listas longas `used_by`, `users`, `could_use`, `tests`, `tests_through`, `symbols`,
`criteria` e `decisions`:
`..._more` conta o que sobra e `all` é o comando que o imprime,
com os mesmos `--depth`, `--limit`, `--relation` e `--history`. As definições de um `search`
dividem 40 entradas de `used_by`.

Limites conhecidos desses usos:

- Só arquivos indexados são lidos. Não são lidos os ignorados, secretos ou ocultos, os de mais de
  1 MB ou que não sejam UTF-8, a prosa (`.md`, `.rst`, `.txt`, `.adoc`), `.atipspec/` nem os
  repositórios que não estão aqui.
- Um nome montado em execução (`getattr`, concatenação de cadeias, reflexão) não é visto.
- Uma troca de nome por atribuição (`alias = name`) ou por desestruturação de JavaScript
  (`{name: other}`) não é seguida: a linha que a faz é listada, os usos do nome novo não. Uma reexportação é seguida pelas
  instruções `import` e `export` e por `*`. De um arquivo com `exports` (CommonJS) que toma outro inteiro supõe-se que
  repassa o que escreve solto e ele mesmo não define.
- Só definições têm usuários: funções, classes, testes, operações e declarações `const` de JS/TS.
  Uma constante de módulo do Python ou um método de classe do JS não são; procure-os no texto.
- `by name` pode ser outra coisa que tem o mesmo nome.
- Cada arquivo listado `by name` é aberto para dizer a sua linha: um nome que milhares de arquivos escrevem demora mais.

#### Quem o toma, em JavaScript e TypeScript { #who-takes-it }

O que um módulo define só é usado por quem o toma com um import que chega a ele, também através de outros arquivos que o
repassam, sejam quantos forem: `export { Card } from "./Card"`, `export *`, com outro nome ou como `default`. É dado como certo, com a linha onde
o arquivo o usa. Quem escreve a mesma palavra e a toma de uma biblioteca ou de outro arquivo, ou de lugar nenhum, não é
listado. Se ninguém o toma, diz `no import takes it` ou, de um arquivo, `no file imports it`; desse arquivo é listado então
quem escreve o seu nome com a extensão, como a página que o carrega. Quem toma um arquivo inteiro e não escreve o nome, como
`lazy(() => import("./page"))`, fica em `Could use it`.

Fica como pista, `by name`:

- quando o import não diz o que toma (`import * as ui`, `import()` ou `require()` sem nomes) e o arquivo escreve o nome;
- quando o que o arquivo toma o leva dentro, e o arquivo escreve `.nome` ou `const { nome } = ...`: um objeto (`export const api = { load }`), o que
  uma função devolve, ou `Menu.Item = Item`. Também quando um `default` é feito com ele, como `connect(state)(Card)`, e o arquivo o chama assim;
- quando ninguém pode saber o que o seu import nomeia, e toma dali esse nome: um pacote que não diz onde está o seu código, um alias que só
  uma ferramenta de build conhece, ou um arquivo que o Git ignora;
- quando o arquivo o toma e também define algo com esse nome;
- quando nenhum import tem de dizê-lo: um script sem `import` nem `export`, um `.d.ts`, o que um módulo deixa em `window`, `globalThis` ou `global`, e o que
  a configuração de quem o executa nomeia com o seu arquivo (`handler: src/user.load`);
- quando um `package.json` pede uma ferramenta que importa por conta própria (Nuxt, `unplugin-auto-import`, `unplugin-vue-components`): quem o chama, ou o escreve como etiqueta.

#### O que um import nomeia { #what-an-import-names }

É descoberto ao escrever o índice. `search`, `impact`, `graph`, o risco de uma mudança e o explorador usam o que foi
guardado então. Quando um arquivo chega ou sai, ou muda um dos ajustes abaixo, só são lidos de novo os arquivos cujos
imports passam a significar outra coisa.

| O que é | Como é guardado | O que é seguido |
|---|---|---|
| Um arquivo do projeto | `file:REPOSITÓRIO:CAMINHO` | Em Python, primeiro a pasta onde começa o pacote de quem importa; depois, daí para cima, em cada pasta o que o seu `pyproject.toml` declara (`pythonpath` do pytest, `package-dir` e `packages.find.where` do setuptools) e a própria pasta; e por fim o único pacote com `__init__.py` que tem esse nome. Em JavaScript e TypeScript, o caminho relativo com as suas extensões, o `main` do `package.json` de uma pasta ou o seu `index`; `paths`, `baseUrl` e `extends` do `tsconfig.json` ou `jsconfig.json` mais próximo; e o que cada `package.json` do repositório exporta, de `dist/` (ou `dist/esm/`) à sua fonte: se não é encontrado, poderia ser o `index` de `src/`. De vários com o mesmo nome, o código vem antes de um `.vue`, e este antes de um `.json`. Sem `paths`, `@/` e `~/` são `src/` ou a pasta do `package.json`, se só uma delas tem o arquivo. Também `import()`, `require()` e `import_module()` com um texto fixo, e o script de `.vue`, `.svelte` e `.astro`. Depois, os outros repositórios do workspace |
| Uma biblioteca | `external:py:NOME`, `external:js:NOME` | A linguagem a tem, ou é pedida com esse nome pelo `pyproject.toml`, por um `requirements.txt` ou por um `package.json`; ou nenhuma pasta onde seria procurada tem uma, e todos os repositórios do workspace estão aqui |
| Não se sabe | `unresolved:REPOSITÓRIO:CAMINHO` | O arquivo não está no índice, há dois que poderiam ser (`x.ts` e `x.js`, ou um pacote numa pasta próxima e noutra que é declarada mais acima), ou parte do nome é composta enquanto roda, como em `import.meta.glob` e `require.context`. Em Python, também um módulo que só é encontrado se o programa começa na sua pasta: um de dentro do pacote de quem importa, ou um com o nome de uma biblioteca numa pasta que ninguém declara e que não tem `manage.py`. Os que poderia ser são ligados como `could-import`, com a evidência `unknown`, e contam para o risco |

Não são seguidos: outros nomes que só os ajustes de uma ferramenta de build dão (Vite, webpack), `imports` do
`package.json`, os ajustes que uma biblioteca tem (`extends` de um pacote), as pastas acrescentadas com `sys.path` ou
`PYTHONPATH`, `require.resolve`, nem um caminho relativo que sai do seu repositório. Quando outro arquivo
termina como o caminho escrito, ele é dado como um dos que poderia ser. Depois de apagar um arquivo, também é dado assim para
quem importa algo com o seu nome que ninguém pede. O `#` com que um alias começa é guardado como `%23`.

#### O que uma mudança altera { #what-a-change-alters }

Quantos arquivos usam outro não aumenta o risco: só ordena e explica. Cada arquivo que um trabalho mudou é comparado com
o que dava quando o trabalho começou, e um teste é pedido quando algo que outro arquivo já usava não é o que era.
`finish` diz isso em uma linha, e a pergunta de terminar sem testes também, no seu idioma:

```text
Alters      current (app/company.py), used by 21 files: app/bills.py, app/orders.py and 19 more
```

| Pede um teste | Não pede nada |
|---|---|
| Uma função, uma classe ou um valor que outro arquivo toma, ou o que usa dentro do seu arquivo | Um comentário, o que documenta o código, como ele é escrito e o aspecto de uma página (`class`, `className`, `style`, um bloco `<style>`) |
| O que um arquivo faz ao ser carregado, para todos os que o carregam. Também o que ele registra em outro lugar, e um import que o arquivo não usa | Algo novo que ninguém usa ainda: uma função, um valor, uma classe, ou um método de uma classe que não estende outra nem tem decoradores. A não ser que se registre em algum lugar |
| O que já não está ou tem outro nome, também se o trabalho mudou, moveu ou apagou quem o usava | O que nenhum outro arquivo usa |
| Um arquivo que foi apagado e que outros ainda nomeiam | Um tipo de TypeScript, e os tipos do que uma função recebe e devolve: não existem quando o programa roda |
| O que um teste usa | Aquilo de que só os testes são feitos (`conftest.py`, o que há em `tests/`, `__tests__/` ou `e2e/`), enquanto não verifique menos do que antes |
| As palavras de uma página: um título, o texto de um botão | |

Na dúvida o arquivo inteiro conta como mudado, e um teste é pedido se alguém o usa: quando não pode ser lido ou passa de 1 MB,
quando o que uma página diz parece um comentário (`image/*`), quando nem um commit nem o trabalho têm o que havia, quando um
módulo é entregue a outra coisa como um valor, e quando só se sabe ao executar qual arquivo é importado, ou qual dos seus
nomes. Se nada tem o que havia, a linha diz isso: `it cannot be told what changed in …`.

Python é lido com a sua própria gramática, e os tipos que declara contam, porque há programas que os leem. JavaScript e
TypeScript, pelas suas palavras e chaves, e o que ali não se entende é de todo o arquivo. Uma página de Vue, Svelte ou Astro é
uma coisa só, sem os seus comentários nem o seu aspecto. Uma mudança de mais de 20 arquivos precisa dos seus testes, mude o que mudar.

O que nenhum import mostra não é visto: o código em qualquer outra linguagem, uma página ou uma rota que um framework encontra
pela pasta, um comando que é chamado pelo nome e uma chamada pela rede. Também não se vê que um arquivo dê os seus valores em
outra ordem, nem o que documenta uma função quando uma ferramenta o mostra, como faz `--help`. O código que só código novo usa
não é pedido por si só.

### `atipspec graph`

O grafo, o relatório de impacto e o painel indicam com `proposed` as especificações em rascunho e os requisitos alterados. Um vínculo reflete o que a página declara. A aprovação é verificada separadamente. `impact` nomeia à parte os critérios que só o rascunho tem ou muda. `verify` avalia a versão aceita.

```text
atipspec graph ID [--root DIR] [--depth D] [--direction in|out|both] [--limit N] [--relation TYPE] [--history]
```

Segue por padrão as arestas de saída. Cada aresta indica o seu termo do vocabulário
(`relation`: implements, depends_on, requires, affects, consumes, provides, validates,
constrained_by, supersedes, owned_by, related_to; `contains` e `defines` são estrutura), se o
tipo guardado se lê ao contrário (`inverse`) e a sua `evidence`: confirmed (declarada,
manifesto, sistema de arquivos, import estático resolvido), inferred (uma chamada resolvida por
nome, um padrão JS/TS), external (uma biblioteca) ou unknown (falta uma ponta, ou é um dos arquivos que um import poderia nomear). `--relation` aceita um termo do vocabulário
ou um tipo guardado. Os repositórios são `owned_by` das equipes que o manifesto nomeia. As
chamadas JS/TS só são registradas através de imports ou declarações do mesmo arquivo.
Verifique a confiança e a cobertura antes de confiar numa chamada inferida. O que uma especificação nomeia como `Code:` é guardado
como `implemented-by`, do requisito ao código, e é `implements` lido ao contrário. `libraries` lista as bibliotecas a que se chega, e `unresolved` o que o índice não tem; uma
entidade que a memória ou uma decisão tem como proposta, inferida ou aposentada não está ali, e as suas ligações só são seguidas com `--history`. As de uma especificação em rascunho são seguidas.

### `atipspec impact`

```text
atipspec impact ID [--root DIR] [--depth D] [--direction in|out|both] [--limit N] [--relation TYPE] [--history] [--json]
```

Comece pelas arestas de entrada para identificar os consumidores afetados. `ID` é o ID de um nó ou
o caminho normal de um arquivo ou de uma pasta, relativo à pasta atual ou ao workspace (com vários repositórios,
também a um deles quando nenhum outro o tem); um caminho ambíguo lista os candidatos. `graph` aceita
o mesmo. A resposta, de no máximo 1500 caracteres, lista o que o arquivo define, os arquivos que o
usam com os nomes que usam, e os seus testes (`by name` quando só o nome do arquivo de teste os
liga). Além das ligações do grafo, lista quem toma com um import um nome que o arquivo define ou, quando não é um módulo de
JavaScript ou TypeScript, quem o escreve, `by name` e por último a não ser que o importe. Métodos só são listados onde o grafo os liga: use
`search Class.name`. De um arquivo sem nomes que o mapa leia (`.html`, `.css`), é listado quem escreve o nome do arquivo,
também `by name`. `--depth` só continua a partir de arquivos ligados ou que importam, e depois do primeiro passo
segue apenas as ligações do grafo. De um arquivo apagado continua a ser dito quem
o importa. Quando não encontra nenhum uso, diz por quê se não procurou: o que não está no índice, um documento, ou um programa
numa linguagem cujos imports não são lidos. `--json` dá
o registro do grafo mais `start`, `path`, `symbols`, `users`, `could_use`, `not_looked_for` (esse motivo, ou null), `tests` e, para um símbolo que o
arquivo já não tem, `missing_symbol`. Com `--direction out` imprime o registro do grafo. Valem os
limites de `search`.

**De uma pasta** (`atipspec impact src/prices/`, ou `.`) diz quem a usa de fora, e não o que se usa dentro:

- cada arquivo de fora, com os arquivos da pasta que usa, também quando os toma de outro arquivo de fora que os repassa (um
  `index.ts`, um `__init__.py`). Só contam os imports e as ligações, e nunca um nome sozinho;
- os testes que importam algo dela, também os que estão dentro, e depois os que chegam a ela através de outros arquivos (`through other files`);
- os critérios cujo `Code:` ou `Test:` nomeia um arquivo seu;
- o que se decidiu sobre ela: o ligado a ela, a algo de dentro ou a uma pasta em que está; o que a nomeia pelo seu caminho; e o que
  afeta (`affects`) uma dessas especificações. Diz quando não consta o sim de uma pessoa.

Das especificações e das decisões são lidas até 100 de cada, e o resto é contado. A pasta de um repositório registrado é o
repositório inteiro, e quem o usa são os outros. Em `--json` uma pasta tem também `inside` (quantos arquivos tem), `tests_through`,
`criteria`, `decisions` (`title`, `path` e `agreed`), `criteria_more`, `decisions_more` e, em cada usuário, `of`: o arquivo que usa. Aí
`not_looked_for` pode vir com usuários, quando uma parte da pasta está numa linguagem cujos imports não são lidos.

### `atipspec approve`

```text
atipspec approve [TASK_ID] [--root DIR] [--as NAME] [--note TEXT] [--no-tdd | --no-tests WHY | --seen] [--json]
```

Aprova a decisão que espera. No seu terminal, o ID só é necessário quando várias decisões esperam:
nesse caso, lista-as com o comando de cada uma. `atipspec task approve TASK_ID` é o mesmo.

No chat ninguém o executa: a pessoa lê o que decide sobre o trabalho, responde ali, e o AtipSpec registra. Veja
[qual resposta conta](../decide/approve.md#chat). Se o assistente o executa, ele é avisado do que mostrar e com qual pergunta terminar.

Para uma ação, e num cliente que não diz quem escreve, o agente executa exatamente `atipspec approve TASK_ID`, sozinho na
linha, e o cliente pergunta a você, uma vez. Se algo vem antes, o agente é avisado e ninguém é perguntado. O Claude Code mostra a pergunta no diálogo de permissões, e corta uma longa
depois de umas dez linhas: elas dizem quantos critérios são novos, mudam ou saem e começam por eles, e `atipspec task show` a dá inteira;
o Codex a mostra como mensagem e pergunta pelo comando. A sua resposta vale só para essa
chamada, essa pergunta e esse conteúdo: se algo mudou nesse meio-tempo, nada é aprovado. O
comando nunca registra nada sozinho quando um agente o executa, e é negado quando o cliente
não mostra os diálogos a uma pessoa. Qualquer outra resposta precisa do seu terminal. Também ali, se uma especificação não é a
que foi perguntada, nada é aprovado: a pergunta é retirada e feita de novo quando o trabalho continua.

O que só se [propõe decidir](artifacts.md#decisions) é perguntado do mesmo modo, com “Do you agree that this is decided?” no seu idioma. Quando é tudo o que a tarefa fez, o sim a termina.

`--no-tdd` pergunta se essa tarefa segue sem testes que falhem primeiro; cada critério ainda precisa de um que
passe. Se a especificação ainda não foi acordada, a mesma pergunta diz as duas coisas. A resposta não permite mais nada.

`--no-tests "WHY"` pergunta se a tarefa termina [sem testes](../quality/tests.md#without), como está agora, junto com o seu
risco. O AtipSpec a verifica antes: não se pergunta a ninguém enquanto um teste falha, falta entregar um relatório posterior à última alteração, falta a um
critério o seu teste ou há outra coisa a corrigir. O motivo é um texto entre aspas, de 10 caracteres ou mais e sem `$`, `` ` `` nem `\`. A verificação é registrada
como `ACCEPTED`, com o motivo, em `approvals`, na tarefa e em `exceptions` da sua evidência. Vale enquanto o conteúdo for o
mesmo, e ninguém pode fazer isso onde `allow_untested` é `false`.

`--seen` pergunta a uma pessoa se conferiu ela mesma o que a tarefa marca `[manual]`, e só a quem diz que o fez. `atipspec approve` sozinho
pergunta se ela o aceita, com o que o assistente diz que conferiu e como. As duas são registradas como `ACCEPTED` para esse texto e esse código, nunca como
teste que passou: a primeira como `checked by a person` (conferido por uma pessoa) e a segunda como `accepted by a person` (aceito). `--seen` não permite mais nada.
Num terminal, uma pergunta que ninguém mostrou ainda é mostrada primeiro, e o mesmo comando com o ID a responde.

O que você escrever depois retira a pergunta de uma ação que não foi executada (um push, uma exclusão): um sim ainda vale e,
com qualquer outra coisa, o trabalho segue e a ação é perguntada de novo se for tentada. A pergunta de uma especificação, e a
de terminar um trabalho com risco, ficam até os mesmos arquivos mudarem: isso retira a pergunta, não aprova nada e `finish` pergunta de novo.

No Codex, um sim só vale quando a sessão diz que uma pessoa responde (`approvals_reviewer = "user"`). Com o revisor automático dele, ou
quando não se sabe, o comando é negado e você decide no seu terminal.

Um sim a um comando cobre essa linha exata, que a pergunta mostra, e o que havia então no workspace: `git push --force`, outra
branch, `gh pr merge` ou o mesmo push depois de uma nova mudança perguntam de novo. A mesma linha sem mudanças, não.

Um terminal não conta como o de uma pessoa quando as variáveis de um agente estão definidas ou quando
o Claude Code ou o Codex estão entre os processos que o iniciaram. É uma barreira, não uma garantia:
um processo pode soltar-se de ambos. Um comando mostrado para uma decisão oculta só os seus segredos,
diz quantos caracteres oculta e avisa quando está cortado.

### `atipspec task`

```text
atipspec task [--root DIR] show [TASK_ID] [--root DIR] [--json]
atipspec task [--root DIR] assess GOAL [--file FILE] [--action ACTION] [--factor FACTOR] [--client CLIENT] [--role ROLE] [--budget N] [--depth D] [--json]
atipspec task [--root DIR] approve TASK_ID [--as NAME] [--note TEXT] [--json]
atipspec task [--root DIR] reject TASK_ID [--as NAME] [--note TEXT] [--json]
atipspec task [--root DIR] changes TASK_ID --note TEXT [--as NAME] [--json]
atipspec task [--root DIR] redirect TASK_ID --note TEXT [--as NAME] [--json]
atipspec task [--root DIR] scope TASK_ID --file FILE [--note TEXT] [--as NAME] [--json]
atipspec task [--root DIR] reopen TASK_ID [--note TEXT] [--json]
atipspec task [--root DIR] cancel TASK_ID [--reason TEXT] [--json]
atipspec task [--root DIR] withdraw [TASK_ID] [--json]
```

**Quebra scripts:** `task show` agora imprime um resumo (no máximo 1.200 caracteres), também por
um pipe. Adicione `--json` para o registro completo, com todas as verificações, arquivos e
pedidos. Enquanto houver uma decisão pendente, a sua pergunta é impressa por inteiro, mesmo acima
desse tamanho. Um comando muito longo é cortado na pergunta, que o diz e indica o comando que o
mostra completo.

Consulte uma tarefa com os seus turnos ou avalie uma ação proposta sem a executar. Quando é
precisa uma decisão, o AtipSpec dá ao cliente uma pergunta: primeiro o que se decide, em uma frase, e depois a ação
exata, o risco e o motivo, e o seu pedido. O que não diz nada (sem dependentes, sem decisões registradas) é omitido;
`task show --json` guarda-o em `approval.brief`, e a pergunta como foi feita em `approval.question`. No Claude Code a pessoa responde no próprio aviso de
permissões do cliente, sem sair dele (exceto se o cliente omitir esses avisos), e pode explicar
os seus motivos na conversa; o agente adapta-se. Nos dois clientes também pode aprovar no chat
([`atipspec approve`](#atipspec-approve)). Para qualquer outra resposta, e sempre que o cliente não
puder mostrar um aviso, a pessoa decide a partir de um terminal:
`approve` deixa continuar; `changes` devolve o trabalho com as alterações de `--note`;
`redirect` propõe uma alternativa ou uma nova direção; `scope` substitui os arquivos que a
tarefa pode tocar e o trabalho é avaliado de novo; `reject` para-o até `reopen` ou `cancel`: nem finish, nem retomar, nem uma chamada posterior do
cliente levantam uma rejeição. `reopen` aceita o que há agora: os arquivos, a branch e os
repositórios de que depende. Diz em duas linhas que tarefa continua e o que tinha mudado ou foi apagado; `--json` dá o
registro completo, com `accepted` no início. O
AtipSpec nunca interpreta um prompt nem uma mensagem do agente como a decisão da pessoa, e
os hooks negam estes comandos ao cliente, exceto a aprovação exata sobre a qual o próprio cliente
pergunta à pessoa. Uma decisão é um registro
simples da tarefa, do motivo, do risco, da ação proposta, da decisão, das alterações pedidas, de
quando e do resultado; não é uma assinatura, nem uma garantia, nem uma prova de identidade.
Cobre essa ação sobre esses arquivos, até esse risco, para a sessão que a pediu: arquivos novos,
um risco maior, outra ação ou outra sessão precisam de uma nova decisão; alterações menores
dentro dela, não. As expectativas de teste removidas depois da decisão são avaliadas de novo.
Quando não se sabe que arquivos um comando vai tocar, a decisão cobre apenas esse comando exato.
O Claude Code não comunica uma recusa: quando a sessão continua com outra coisa, o AtipSpec
retira a pergunta, não registra nenhuma decisão e volta a perguntar se a chamada se repetir.
Editar as fontes dos controles (entidades de política e restrição, configuração de hooks e MCP
do cliente) é CRITICAL: uma pessoa decide antes da alteração. Cancel fecha uma tarefa aberta e
libera os seus arquivos; cancelar uma tarefa que espera uma decisão, ou que foi rejeitada, também é uma decisão, por isso só
uma pessoa num terminal pode fazê-lo.

`withdraw` é para o assistente: dispensa uma ação que espera uma decisão e não foi executada, e segue. Não aprova nada, e a mesma ação
é perguntada de novo. Não serve para um trabalho já feito nem para uma especificação.

### `atipspec begin`

```text
atipspec begin GOAL --file FILE [--root DIR] [--client CLIENT] [--session ID] [--factor FACTOR] [--criterion TEST_ID] [--budget N] [--depth D] [--json]
```

Reserva de forma cooperativa os arquivos indicados. Repita a opção de arquivo ou critério para
adicionar caminhos ou IDs de casos JUnit obrigatórios. A resposta dá o risco com os seus fatores e como ler aquilo em que se apoia (`atipspec context ID`), e termina com o comando `finish` desta tarefa. `task assess` dá o mesmo sem a começar. Por
MCP, begin, checkpoint e resume pertencem à sessão cujo hook viu a chamada, seja qual for a
sessão que o agente escreva. O trabalho HIGH é preparado e decidido antes de integrar; o
CRITICAL é criado e espera a decisão de uma pessoa. Numa sessão que o AtipSpec já acompanha pelos hooks, este comando é recusado ao assistente: a tarefa dele já existe, e uma iniciada à mão seria outra, com um risco que o próprio assistente diz.

### `atipspec finish`

```text
atipspec finish [EXECUTION|TASK_ID] [--root DIR] [--report JUNIT] [--checked HOW [--evidence FILE] | --unchecked] [--json]
```

Com vários pedidos, ou um longo, o final tem uma linha `Asked for` que diz quantos foram. Se um checkpoint deixou algo pendente,
uma linha `Was left` o enumera. O assistente olha cada coisa e diz a você o que não está feito.

`--checked "HOW"` diz como o assistente conferiu o que está marcado `[manual]`: o que abriu e o que viu, em 10 caracteres ou mais. Diz-se dos
critérios que o texto nomeia (`AC-003`, `AC-SHOP-003`) ou, se não nomeia nenhum, de todos. Quando duas especificações do trabalho têm o mesmo
ID, nomeie a página na mesma frase, pelo arquivo ou pela capacidade: `AC-001 of fees.md: each row fits; AC-001 of queue.md: each row fits`.
Se ninguém pode saber qual é, nada é guardado e a resposta diz como dizê-lo. `--evidence FILE` nomeia uma captura ou um relatório do que viu, em
`.atipspec/tmp/` (repetível): precisa existir, não estar vazio e ser posterior à última mudança. Com os dois, o que a pessoa deixou para o assistente
ao aceitar a especificação fica resolvido como `REVIEWED`, e ninguém é perguntado. O que ela não deixou é mostrado, e ela decide.
Vale enquanto houver o mesmo.

Em uma tarefa que já terminou, `--checked` com `--evidence` acrescenta o que foi olhado depois, e o resumo diz `looked`. Veja [o que se guarda](../quality/tests.md#kept).

`--unchecked` termina embora ninguém tenha conferido o que está marcado `[manual]`: cada um fica como `SKIPPED`. Sem isso, a tarefa
espera por [`atipspec approve`](#atipspec-approve).

**Quebra scripts:** `finish` agora imprime um resumo (no máximo 900 caracteres), também por um
pipe: resultado, falhas, o que foi e o que não foi verificado, e o próximo passo.
Adicione `--json` para o recibo completo, com o seu ID e cada verificação. Os códigos de saída não mudam e `workspace finish`
continua a imprimir JSON.

Verifica escopo, dependências, desvio de contratos, solidez de cada teste, atualidade dos
relatórios e resultados obrigatórios, e deixa a tarefa em `completed`, `failed`, `blocked`,
`verification_pending` ou `waiting_approval`. Uma tarefa concluída fica fechada. Um trabalho desfeito, do qual não resta nada, é
`discarded`: a tarefa fica `cancelled`, o código de saída é 0 e o próximo pedido tem a sua própria tarefa. Numa tarefa
descoberta pelas suas edições, uma alteração que nenhuma chamada da sessão explica é nomeada
como de autor desconhecido, e só se pergunta se foi eliminada, enfraquece um teste ou precisa de uma pessoa pelo que é
(acesso, infraestrutura). Numa iniciada com begin fica fora do escopo e falha. Uma eliminação que uma pessoa autorizou antes de ser executada passa; qualquer outra
bloqueia a tarefa. Quando só resta algo que uma pessoa pode aceitar, o `finish` pergunta e ela responde no chat com
`atipspec approve ID`: essas alterações, uma eliminação, um teste enfraquecido, outra branch, uma dependência ou uma
configuração do workspace que mudou, um orçamento ou o que não foi possível verificar. A resposta cobre exatamente o que foi
mostrado, e o que aparecer depois é perguntado de novo. Serve para terminar a tarefa e não deixa executar nada: um push, um merge, uma
eliminação, uma implantação ou uma publicação são perguntados à parte. Se há muitos arquivos, vêm primeiro os que precisam de uma pessoa pelo que são. Um link que apareceu entretanto é nomeado: nada o segue nem o verifica. Os testes que falham e as alterações proibidas nunca são aceitos assim.
Um arquivo de código novo, ou uma função nova sem um teste novo, numa tarefa sem especificação dá uma linha
`Without specification, new test, review` com o que falta: informa e não para nada. `Deleted` nomeia o que foi apagado sem perguntar porque o
Git o guarda como estava.
`Authorized before it was written` nomeia o código sensível que uma pessoa autorizou antes da mudança, quando a regra que pede isso é a única coisa que o torna dela para decidir: o trabalho termina então sem outra pergunta, e essa verificação nunca diz que ela aceitou o resultado. `Already so` nomeia os critérios cujo teste passou antes de o código mudar, na execução em que falharam os testes novos. `Changed again, and nobody ever checked it` nomeia o que uma pessoa aceitou sem ninguém olhar, quando um trabalho posterior o muda.
O que uma pessoa aceitou não aparece como verificado: o resumo diz `Accepted by a person`, `Accepted by a person, no test proves it` para o que é `[manual]`, ou `Accepted by a person without a
review` na revisão de segurança, ou `without a test` com [`--no-tests`](#atipspec-approve), e essa verificação tem o estado `ACCEPTED`. Os recibos locais não provam a aceitação
funcional. Um relatório está desatualizado quando o seu arquivo ou a sua própria hora de
execução (`timestamp`) são anteriores à última alteração, por isso tocar num relatório antigo
não o renova. Uma hora sem fuso é lida como local ou UTC, a mais tardia que o arquivo permite: um relatório anterior à
alteração em não mais do que a sua diferença para UTC pode passar se alguém o tocou; um relatório idêntico a um usado antes da última alteração e sem hora de execução
não se distingue de um arquivo reutilizado e não é aceito como atual. Relatórios aprovados
deixam a tarefa em `reported`, não demonstrada: o AtipSpec não observa a execução. Cada
verificação indica a sua `basis`: determinística, heurística ou humana.

Quando a tarefa mudou os critérios de uma especificação, `finish` exige também que uma pessoa os tenha acordado, que
o [teste de cada um](artifacts.md#specscapabilitymd) tenha sido visto falhar e passe agora, e as revisões. O que a tarefa [propôs decidir](artifacts.md#decisions) pela primeira vez não detém nada: a tarefa termina, `Proposed` diz como se pergunta, e espera em uma tarefa própria
(`proposed` em `--json`). Se você já foi perguntado e não respondeu, ela diz isso e ninguém insiste. `Specs`
nomeia as especificações que esta mudança deixou para trás e as que estão pela metade, com como seguir cada uma, ou que
alguém apagou sem acordá-lo: é um aviso. Com vários repositórios diz de qual é, e `(+N more)` quando não cabem todas. Os comandos que um contrato exige com
`require-command` não são executados aqui: uma pessoa confirma que passaram.

### `atipspec tasks`

```text
atipspec tasks [--root DIR] [--status STATUS] [--json]
```

Lista as tarefas recentes, filtradas por um dos estados. Todo comando que aceita um ID de tarefa
aceita também os seus seis primeiros caracteres, ou mais, se só uma tarefa começar por eles. Uma tarefa cuja
especificação espera o seu acordo diz `to be agreed`; em `--json`, o seu `status` e o seu `stage`.

**Quebra scripts:** imprime uma tabela (no máximo 1.500 caracteres) também por um pipe; o que não
cabe é contado. Adicione `--json` para a lista completa.

### `atipspec agents`

```text
atipspec agents [--root DIR] [--json]
```

Lista as sessões observadas com os seus turnos. Uma sessão sem sinal durante `idle_seconds`
aparece como desconhecida, nunca como ativa.

### `atipspec approvals`

```text
atipspec approvals [--root DIR] [--task TASK_ID] [--json]
```

Lista as aprovações registradas com aprovador, sessão solicitante, expiração e estado.

### `atipspec title`

```text
atipspec title "NAME" [TASK_ID] [--root DIR] [--json]
```

Dá a uma tarefa o nome que todas as visões mostram antes do ID. Sem ele, o nome é o título da especificação que a tarefa escreve ou a
primeira frase do pedido: nenhum modelo é chamado. Se o pedido não foi registrado, o nome vem da especificação ou dos arquivos, e
`task show` diz isso. Um assistente só dá nome ao trabalho da sua própria sessão, e não enquanto uma pessoa decide sobre ele. A lista de
decisões pendentes diz o que cada uma permite, não o nome.

### `atipspec looks`

```text
atipspec looks [person|assistant] [--with WHAT] [--root DIR] [--json]
```

Guarda quem olha o que está marcado `[manual]` neste projeto, como a pessoa disse uma vez: ela, ou o assistente, e com quê. `WHAT` é um
nome, como `Chrome`: o que se viu vai em `atipspec finish --checked`. Sem
argumentos diz quem o faz agora. Guarda-se nesta máquina, cada sessão começa sabendo disso e `finish` diz como seguir. É o que propõe cada
especificação nova, e vale para ela quando uma pessoa a aceita: o assistente não pode conceder isso a si mesmo.

O que uma pessoa escolheu só ela muda. Executado pelo assistente, na primeira vez guarda o que ela disse. Depois que ela aceita uma proposta que diz isso, o assistente pode devolver a revisão a ela (`looks person`), e isso vale na hora; qualquer outra coisa que ele anote é uma proposta, que a próxima especificação mostra com as palavras “Muda o que você escolheu”, e que o sim dela decide. Executado por uma pessoa no terminal dela, muda na hora. `WHAT` é um nome de até três palavras: uma frase sobre o que olhar é recusada. O que ele responde está no idioma da pessoa.

### `atipspec checkpoint`

```text
atipspec checkpoint [TASK_ID] [--root DIR] [--pending WORK] [--json]
```

Interrompe a tarefa, libera as reservas e guarda o trabalho pendente, as referências e o
conteúdo dos seus arquivos. A lista de trabalho pendente mantém-se até ser declarada outra.
A resposta diz o que a detém, o que foi feito e o que mudou sem se saber por quem, o que falta, o que não passou e o
comando para continuar, na sessão de qualquer um dos dois clientes. Se ninguém disse o que falta, diz como fazê-lo.

### `atipspec resume`

```text
atipspec resume [TASK_ID|SHA256] [--root DIR] [--client CLIENT] [--session ID] [--reconcile] [--json]
```

Continua uma tarefa aberta, ou um checkpoint, noutra sessão ou cliente. Sem checkpoint, é tirado
um antes.
A resposta é o necessário para continuar sem voltar a ler o projeto, por esta ordem: o que a detém ou o que uma pessoa
tem de decidir, as alterações que pediu, os pedidos, os arquivos alterados, o trabalho pendente com os problemas da
revisão, os critérios acordados, as decisões em vigor, cada verificação aberta e o próximo passo. O primeiro pedido e o
último saem sempre inteiros. Se algo é cortado ou omitido, diz isso e dá o comando que o mostra. A sessão que a lê não a
recebe outra vez com a mensagem seguinte. Num terminal, `resume TASK_ID` deixa a tarefa na sessão que a tinha; se essa
terminou, na próxima sessão nova do cliente.
Alterações alheias são informadas; alterações nos arquivos, referências ou
dependências da tarefa exigem revisão e `--reconcile`, que torna o estado revisto a nova linha
de base fora dos arquivos próprios da tarefa,
salvo o que mudou ali enquanto estava aberta e por que ninguém responde. Use o novo ID de execução com finish. `task show`
de uma tarefa com checkpoint indica o que exige essa revisão e então sugere `--reconcile`. Os
handoffs antigos continuam legíveis.

De um terminal, `--client` sem `--session` deixa a tarefa para a próxima sessão nova desse cliente: a primeira que
edita a continua, se for a única tarefa que espera assim. As aprovações não são herdadas, e uma sessão que já estava
aberta não a toma.

Quando o cliente perguntou se uma mudança é à parte de uma funcionalidade pela metade e a pessoa diz que não, `resume`
volta a essa funcionalidade. A tarefa que perguntou é cancelada e os seus arquivos e pedidos passam com ela, a não ser que
tenha uma especificação ou uma revisão própria: então fica pausada como está.

### `atipspec monitor`

```text
atipspec monitor [--root DIR] [--once | --json] [--filter TEXT]
atipspec monitor [--root DIR] --web [--port PORT] [--open]
```

A vista de terminal lista tarefas, sessões, contagens de atenção e consumo. Selecione com as
setas ou j/k. Filtre com /, abra com Enter, consulte eventos com e, arquivos com f e evidência
com v. Role com [ e ] e saia com q. O modo web serve apenas em 127.0.0.1 e é só de leitura.
Abre no quadro (Board), em inglês: primeiro o que espera por uma pessoa (aprovações, acordos,
rejeições, orçamento esgotado, tarefas paradas, conflitos de conhecimento que bloqueiam `finish` e
decisões propostas), com o comando que responde ou, numa decisão, o arquivo e o valor a escrever; a que
afeta o contrato é aceita com ele (`atipspec proposal contract`) se o projeto usa a entrega guiada. Os
outros problemas do índice que bloqueiam `finish` (um arquivo que não se consegue analisar, uma
referência por resolver) aparecem à parte, fora dessa contagem. Depois uma coluna por etapa (Specification,
Implementation, Review, Validation, Done) com a sua contagem, e em quantas tarefas trabalha agora uma
sessão: ativa dentro de `idle_seconds`, com o turno aberto ou alterando algo depois de o fechar, e
sem esperar por si. Uma tarefa em pausa diz para pedir ao seu assistente que a continue; o comando
exato é dado por `atipspec task show`. A página só mostra o que já está registrado: não atualiza o
índice nem verifica se os arquivos mudaram depois (isso faz `atipspec index`). Uma tarefa ou uma
especificação que não se consegue ler diz isso no seu lugar e o resto continua visível. Uma evidência
anterior a uma mudança do workspace é mostrada com um aviso, e um critério cuja especificação mudou
depois da verificação não leva resultado. Sem índice, como num clone novo, a página diz para executar `atipspec index` e nada
do projeto. Cada cartão dá o pedido, o cliente, a pasta
do repositório se o workspace tiver vários, o risco se for alto, uma marca se falhou, está bloqueada
ou em pausa, e uma frase curta do que vem a seguir; só mostra um comando quando é a pessoa que o
executa. Ao abri-lo veem-se os critérios de cada especificação com os seus testes, as revisões, as
verificações e o que não foi verificado. Done mostra as cinco mais recentes e conta as restantes. As
tarefas por terminar são sempre servidas; as terminadas, apenas entre as 250 atualizadas por último,
e as canceladas não
aparecem. Em Advanced ficam Overview, Live activity, Execution flow, Workspace, Knowledge explorer,
Context inspector, Reviews, Quality, Usage e Settings & diagnostics. Atualiza por SSE, avisa quando
o servidor deixa de responder e segue o tema claro ou escuro do sistema enquanto não escolher um. Abra um navegador explicitamente ou use a URL
impressa: leva um token de acesso gerado a cada arranque e sem ele o dashboard não responde, por
isso outros usuários e processos desta máquina não o conseguem ler conhecendo a porta. O cookie que o guarda
leva o nome da porta, e assim pode haver dois painéis abertos num navegador. As bases de
dados e registros locais de `.atipspec/` só o seu proprietário os pode ler. O uso conta também os
possíveis ciclos (o mesmo pedido três vezes sem alterações), as consultas redundantes, as
recuperações que não entregaram nada novo e os arquivos relidos sem alterações.

### `atipspec init`

```text
atipspec init
atipspec init --workspace
```

`atipspec init` sem opções prepara o trabalho diário e não pergunta nada: o
workspace e, para o Claude Code e o Codex presentes no `PATH`, os hooks
(verificando a versão do cliente), o bloco curto em `CLAUDE.md` / `AGENTS.md`
e a skill `atipspec-work`, sem servidor MCP. Confere todos os arquivos antes de
escrever qualquer um, amplia os existentes, repetir não altera nada e o
`disconnect` desfaz por cliente. Um cliente que não pode ter hooks não recebe
bloco nem skill, e a saída diz o motivo (veja [trabalho
diário](../clients.md#trabalho-diario)). Em um projeto que já tem
`.atipspec/config.yaml`, gerencia a instalação guiada, como abaixo.
`--workspace` inicializa apenas o workspace.

```text
atipspec init --guided
atipspec init [--name NAME] [--language LANG] [--client ID]...
```

Entrega guiada, que se pede com `--guided` ou com qualquer uma destas opções. Cria `.atipspec/` com `config.yaml`, `contract.md`, `overview.md`,
`glossary.md`, as pastas `specs/`, `deliveries/`, `archive/`,
`decisions/`, `initiatives/`, a cópia do framework e as skills dos clientes
selecionados. Para o Claude Code, também mescla as regras de permissão do
AtipSpec em `.claude/settings.json` (veja [regras de permissão de
aprovação](../clients.md#regras-de-permissao-de-aprovacao)). Pergunta pelo
que as flags não fornecem quando executado em um terminal; caso contrário,
usa o nome da pasta, `en` e nenhum cliente. `--client` aceita `claude`,
`codex`, `cursor`, `github-copilot`, `antigravity` ou `gemini` e pode ser
repetido. `config.yaml` recebe todas as políticas escritas por extenso.
Fora de um repositório git, avisa: o portão
precisa do git e permanece vermelho sem ele. Também avisa quando o
repositório não tem `.gitignore`.

Em um projeto já inicializado: mostra o estado e, em um terminal, um menu
para adicionar ou remover clientes, atualizar o framework, ou mudar nome e
idioma. Com flags, aplica-as diretamente. Você o executa uma vez por
projeto.

### `atipspec install`

```text
atipspec install [--client ID]... [--update]
```

Instala o framework e as skills dos clientes informados sem sobrescrever
nada que seja diferente, e mescla as regras de permissão do Claude Code.
`--update` substitui os arquivos do framework e das skills que diferem da
versão instalada da CLI, remove os arquivos de `.atipspec/framework/` que essa
versão não instala (exceto os que o git ignora) e repara as regras de
permissão ausentes. Também
lista as políticas de `config.yaml` que diferem dos padrões desta versão ou
que não estão definidas, e nunca as edita. Sem `--client`, pergunta em um
terminal, ou usa os clientes já instalados com `--update`. Execute-o depois
de atualizar o AtipSpec.

### `atipspec status`

```text
atipspec status --workspace
```

Escolha o JSON do workspace quando houver entrega guiada.

```text
atipspec status [SLUG] [--format text|json|markdown]
```

Sem um slug: nome do projeto, branch, a aceitação do contrato (quem, quando,
canal, código e decisões, ou o que mudou desde então), uma linha
`approvals:` com o estado das regras de permissão do cliente, specs vivas,
cada entrega aberta com seu status derivado, dono, ticket (com seu link, veja
[tickets](../teams.md#tickets)), lead time (`open 5h`, ou `accepted after 5h`
quando seu resultado já foi aceito), aprovações registradas com seu canal e
próxima ação, um aviso acima de `max_age_hours`, avisos de sobreposição,
iniciativas com progresso, slugs entregues com seu lead time, e um aviso
quando `origin/HEAD` nomeia um branch de integração que não é main nem master
e `teams.json` não declara nenhum, porque um checkout de CI não o encontraria:
o aviso pede para declará-lo em `teams.json` (veja [quando a main
avança](../teams.md#quando-a-main-avanca)). Com um slug: o mesmo
relatório que `check`, seguido do ticket, das aprovações registradas com seu
canal, como o status do projeto as mostra, de `review N of M` quando
`atipspec review` já escreveu um pacote, e da próxima ação.

`--format json` imprime o mesmo estado como dados (`schema: 1`): cada entrega
aberta com seu slug, título, tipo, estado, o código de saída que `check`
daria, dono, ticket e `ticket_url`, tarefas, lead time, aprovações
registradas e próxima ação, as iniciativas, cada entrega arquivada com seu
dono, ticket e se seu recibo registra um resultado aceito, e
`integration_warning` (esse aviso, ou `null`); com um slug, a
entrada dessa entrega e suas verificações. `--format markdown` imprime as
entregas como tabelas (Delivery, Ticket, Owner, State, Next), para um pull
request ou um resumo de job. `status` sempre sai com 0; `check` e
`merge-check` são os portões.

### `atipspec audit`

```text
atipspec audit
```

Verifica todo o repositório contra as regras do contrato (dependências
sempre), a validade de cada spec viva e decisão, os tamanhos dos documentos
contra seus limites, sobreposições entre entregas abertas e os roadmaps das
iniciativas. Falha enquanto `.atipspec/framework/` não for o que a versão
instalada instala (um arquivo alterado, ausente, ou adicionado e não ignorado
pelo git): cada fase imprime ao agente essas regras e esses workflows, e
nenhuma aprovação de uma entrega os cobre, então
`atipspec install --update` os restaura. Avisa quando a aceitação do contrato não está registrada ou está
desatualizada, quando as regras de permissão do Claude Code estão ausentes ou
incompletas, nomeando as que faltam, e, como `status`, quando `origin/HEAD`
nomeia um branch de
integração que não é main nem master e `teams.json` não declara nenhum, e
aponta um `strict_scope: false` ou `strict_criteria: false`
mantido de um projeto mais antigo. Sai com 1 em caso de erros.

### `atipspec curate`

```text
atipspec curate
```

Regenera o bloco de índice de `overview.md`, relata os tamanhos dos
documentos contra seus limites e imprime o workflow do curate, que reescreve
a prosa (veja [curate](../flow/curate.md)).

## Entrega guiada

Os comandos de uma entrega na ordem em que o [fluxo
guiado](../flow/guided.md) os usa. Os comandos de fase (`spec`, `plan`,
`build`, e `explore` e `fix` mais abaixo) verificam o que a fase exige e
saem com 1 com uma linha nomeando a etapa faltante; caso contrário, imprimem
`Phase <name>: <title> (<slug>)`, o status derivado, o workflow da fase a
partir de `.atipspec/framework/workflows/`, as regras compartilhadas e a
saída de `atipspec context`. `--no-context` deixa o contexto de fora, para
reentrar em uma fase na mesma sessão. Veja [o que cada fase
exige](../flow/index.md#o-que-cada-fase-exige).

### `atipspec new`

```text
atipspec new SLUG --title TITLE [--capability NAME] [--impact NAME]...
                  [--owner WHO] [--ticket TICKET] [--initiative SLUG]
                  [--depends-on SLUG]... [--kind feature|fix]
                  [--branch | --worktree] [--branch-name NAME] [--reuse-branch]
```

Cria uma entrega guiada em `deliveries/SLUG/`: `spec.md` (`schema: 2`,
`status: draft`, `base` com o id completo do commit atual, `created`,
`change_id`, `requirements: []`, `risk: normal`), `plan.md`, `deferred.md` e
`baseline.json`, que registra esse commit. `check` e a proposta comparam a
spec viva da capacidade com a que esse commit tem, então `new` recusa enquanto
`specs/<capability>.md` tem mudanças sem commit: descarte-as ou, para fazê-las
na entrega, guarde-as à parte e escreva-as de novo quando `new` terminar; com
um commit próprio, fora de uma entrega, `merge-check` as bloqueia. O `spec.md` de uma feature tem `## Intent`, `## Out of scope` e `## Quality attributes`, as
duas últimas com `- None`; seus requisitos vão para `specs/<capability>.md`
(veja [artefatos](artifacts.md#specmd)). `--capability` nomeia essa spec viva
e tem o slug como padrão; `--impact` lista outras specs vivas ou seções do
contrato que a entrega toca. `--kind fix` cria um reparo de defeito guiado:
um `spec.md` com `## Defect` a preencher e `requirements` a apontar para o
requisito aceito que ele corrige na spec viva de `--capability`, um plano de
uma única tarefa cuja `## Final verification` lista os comandos obrigatórios
do contrato e um espaço reservado para o do teste de regressão, e
`atipspec fix` como sua fase (veja [fix](../flow/fix.md)).

`--owner` nomeia quem é o dono (obrigatório quando `teams.json` lista donos
para a capacidade). `--ticket` aceita uma chave como `PROJ-123`, um número de
issue como `#42`, ou uma URL https, e recusa qualquer outra coisa (veja
[tickets](../teams.md#tickets)). `--initiative` registra a entrega nesse
roadmap. `--depends-on` nomeia uma entrega cujo recibo aceito deve estar no
arquivamento antes que o check desta fique verde. `--branch` cria e muda para
`delivery/SLUG`; `--worktree` cria esse branch em `../<repo>-SLUG` e escreve a
entrega lá. `--branch-name` usa outro nome de branch com qualquer um dos
dois, e `--reuse-branch` muda para esse branch local existente em vez de
criá-lo; ambos precisam de `--branch` ou `--worktree`, e `--reuse-branch`
precisa de `--branch-name`.

Com `system` em `config.yaml`, `new` fixa o `contract.md` do repositório de
sistema, e seu `glossary.md` quando ele tem um, no `contracts.json` da
entrega, e imprime cada fixação; quando esse checkout não está disponível,
avisa e nomeia o comando `contract-pin` de que a proposta então precisa.
Recusa um slug existente e o slug `contract`, reservado para
`proposal contract` e `accept contract`.

### `atipspec spec`

```text
atipspec spec SLUG [--no-context]
```

Abre a fase spec: a entrevista, os requisitos e cenários na spec viva, e a
intenção da entrega. Recusa para uma entrega de fix (use `atipspec fix`), e
para uma entrega antiga enquanto a aceitação do contrato não estiver
registrada para seu conteúdo atual. Uma entrega guiada não precisa de mais
nada; `check` avisa enquanto o contrato não estiver aceito. Veja
[spec](../flow/spec.md).

### `atipspec ids`

```text
atipspec ids CAPABILITY [--legacy]
```

Imprime um prefixo de ID de requisito e de critério para uma entrega, como
`REQ-PRICING-7KQ2M-001` e `AC-PRICING-7KQ2M-001`: um token aleatório de cinco
caracteres que nenhum ID visível neste checkout usa (a spec viva, todas as
entregas e o arquivamento, e a spec viva em cada ref que `teams.json` lista),
e pede para numerar com ele os demais requisitos e critérios da entrega,
`-002`, `-003`. O assistente o executa uma vez por entrega. Dois branches que
sortearam o mesmo token antes que algum deles fosse publicado obtêm IDs
duplicados, que `check` reporta. IDs mais longos de versões anteriores
continuam válidos. `--legacy` imprime os próximos IDs numéricos a partir do
histórico local, o que não é seguro para trabalho concorrente (veja
[entregas antigas](legacy.md#ids)).

### `atipspec spec-bind`

```text
atipspec spec-bind SLUG --file PATH
```

Instala requisitos na spec viva da entrega guiada, `specs/<capability>.md`,
mantendo os demais que estão ali, lista seus IDs sob `requirements` em
`spec.md` e o devolve a draft; não aprova nada. Um documento com IDs de
requisito é vinculado como está. Um sem eles é importado quando tem uma
seção `Acceptance Criteria`: seu título vira um requisito e cada item
numerado ou com marcador, um de seus critérios, um cenário quando o item tem
passos `**When**` e `**Then**`. Os IDs importados são curtos e derivados da
capacidade e do título, de modo que importar o mesmo documento de novo dá os
mesmos IDs; um documento que já nomeie um requisito com outro título na spec
viva é recusado. O original é guardado em `sources/<sha256>.md` da entrega,
listado sob `sources` em `spec.md`, e `## Import review notes` em `spec.md`
lista o que a pessoa verifica antes de aprovar. Um documento em qualquer
outra forma é recusado, sem nada escrito. Uma remoção nunca é inferida de uma
importação. Recusa uma entrega antiga.

### `atipspec plan`

```text
atipspec plan SLUG [--no-context]
```

Abre a fase plan: abordagem, escopo, tarefas e verificação final. Uma entrega
guiada pode planejar antes de sua aprovação, assim que seus cenários
estiverem completos sem um achado de especificação bloqueante, sua intenção
estiver declarada, suas seções de fora do escopo e de qualidade estiverem
decididas (para um fix, seu defeito declarado e listados os requisitos que
ele corrige) e nenhuma pergunta estiver aberta. Uma entrega antiga precisa da
spec aceita para seu conteúdo atual. Veja [plan](../flow/plan.md).

### `atipspec proposal`

```text
atipspec proposal SLUG
atipspec proposal contract
```

Apresenta o que a pessoa aprova, com seu código de aprovação.
`proposal SLUG` mostra o escopo, os cenários, a abordagem, os testes e o diff
da especificação de uma entrega, com seu ticket e link, uma linha
`Kind: ... · Risk: ...` que diz o que o nível de risco pede ao portão, para
um fix uma linha `Corrects:` que diz se cada requisito que ele lista é um
requisito aceito, uma linha `Pinned contracts:` com cada contrato fixado de
outro repositório (nome, repositório, commit e caminho), uma linha
`Capability decisions` com as decisões aceitas sobre uma capacidade que
`context` e o pacote de revisão carregam (são marcadas aceitas na conversa,
sem código nem registro); o diff da especificação deixa de fora os
requisitos que o branch de integração trouxe (veja [quando a main
avança](../teams.md#quando-a-main-avanca)). Para
uma entrega antiga, incluído um fix criado antes da 0.3.0, a aprovação ainda
pendente (a spec; a spec e o plano juntos como uma só proposta quando uma
feature tem os dois prontos; ou o plano), ou que nenhuma está pendente (o
plano de um fix antigo, um plano com `approve_plan: false` ou um já aceito).
`proposal contract` mostra o contrato, suas regras, os achados do audit e as
decisões cujo `affects` nomeia `contract`, `contract:<section>` ou `*`, ou
está vazio (uma cujo Context ou Decision continua como no template não está
pronta para aprovação), e nomeia as aprovações atuais de entregas que registrá-lo
deixaria desatualizadas, porque as linhas de status que ele escreve entram no
hash delas. O código e o comando `accept` exato só aparecem quando `accept`
registraria esse conteúdo; caso contrário, a visão lista o que falta sob
"Not ready for approval". Abaixo deles, a visão de uma entrega diz com que
rigor os critérios são verificados (`Criteria check: strict` ou
`warnings only`, observando quando `criteria_syntax: free` desliga a
verificação de forma), o que a evidência e a revisão precisam
(`Evidence check:` com `require_proof` ou `risk: high` e se a revisão deve
vir de uma sessão isolada), uma linha `Policy changes since the base commit`
com cada política que `config.yaml` muda desde a base da entrega, e lista os
avisos da spec, do plano (como seu tamanho frente a `max_tasks`) e do
contrato (como uma aceitação que não está vigente) que o modelo resolve ou
nomeia ao apresentar. Apresentar não concede nada.

### `atipspec accept`

```text
atipspec accept SLUG proposal [--code CODE] [--by WHO]
atipspec accept SLUG result [--code CODE] [--by WHO]
atipspec accept SLUG spec [--code CODE] [--by WHO]     legacy deliveries
atipspec accept SLUG plan [--code CODE] [--by WHO]     legacy deliveries
atipspec accept contract [--code CODE] [--by WHO]
```

A pessoa aprova na conversa; o assistente então executa este comando com o
código do conteúdo que apresentou. O código é `XXXX-XXXX`: os primeiros 40
bits do sha256 do conteúdo em base32 de Crockford (dígitos e letras sem I, L,
O e U). A digitação ignora maiúsculas e minúsculas, espaços e o hífen, e lê
O, I e L como 0, 1 e 1. Quando o código não nomeia o conteúdo atual, o
comando não registra nada e diz que o conteúdo mudou, sem revelar o código
atual. Sem uma fase para uma entrega, recusa e nomeia as formas.

Em um terminal interativo sem marcador de agente no ambiente, a CLI sempre
pede para digitar o código no seu prompt; quando `--code` também é
informado, os dois devem coincidir. Em qualquer outro lugar, `--code` é
obrigatório. O registro informa o canal:

| Canal | Quando |
| --- | --- |
| `terminal` | o código foi digitado no prompt da CLI em um terminal interativo, sem marcador de agente |
| `client-permission` | o Claude Code é o único marcador de agente (`CLAUDECODE`, ou `AI_AGENT` nomeando o Claude Code), fora do Agent SDK e de `claude -p` (`CLAUDE_CODE_ENTRYPOINT` diferente de `sdk-*`), o interpretador recebeu a linha de comando à qual sua regra de ask corresponde (o `atipspec accept` instalado ou `python -m atipspec accept`), `.claude/settings.json` mantém intactas as regras do AtipSpec, e nenhum hook de `.claude/settings.json` nem de `.claude/settings.local.json` pode responder à pergunta para Bash, de modo que o Claude Code, em uma sessão aberta na raiz do projeto, pergunta à pessoa primeiro |
| `assistant` | qualquer outra coisa: um agente sem essas regras, regras alteradas, um cliente sem mecanismo de permissão, o marcador de outro agente ao lado do marcador do Claude Code (o Claude Code passa seu marcador para os agentes que inicia), o Claude Code executado pelo Agent SDK ou por `claude -p`, `python -m atipspec.cli`, `python -m atipspec.__main__` ou `python -c`, a CI. Registrado, com um aviso |

O canal é o que o próprio processo do comando declara, não uma prova de
quem aprovou; a CLI vê apenas esse processo:

- `client-permission` diz que as regras estão neste projeto, não que a
  sessão as carregou nem que a CLI viu a pessoa confirmar. O Claude Code só
  as lê em uma sessão aberta na raiz do projeto, a pasta que contém
  `.claude/settings.json`: uma sessão aberta em uma pasta pai ou em outro
  repositório que entra no projeto com `cd`, como fazem algumas sessões de
  workflows e de subagentes, não pergunta e mesmo assim registra
  `client-permission`. O mesmo vale para um script ou programa que o Claude
  Code inicia e que executa `atipspec accept` por conta própria, incluindo
  um agente que não define nenhum dos marcadores, embora a regra do Claude
  Code tenha perguntado apenas sobre o script. Depois de registrá-lo,
  `accept` imprime uma nota com a raiz.
- `terminal` diz que o código foi digitado em um terminal sem marcadores de
  agente. Um agente pode remover seus marcadores e responder ao prompt a
  partir de um pseudoterminal que ele cria, então este canal não é mais
  forte que os outros.
- Um registro escrito à mão em `approvals/` é lido como um que a CLI
  escreveu.

Os marcadores de agente (`CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`,
`COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT`) só rebaixam o canal.
Nenhum canal autentica quem aprovou: uma aprovação é a decisão da pessoa,
registrada com o caminho que o comando seguiu, não uma garantia
criptográfica.

O que cada forma faz:

- `proposal` valida cenários, plano, contrato, base e coordenação e recusa
  perguntas abertas; define `status: ready` e escreve
  `approvals/local-proposal.json` (entregas antigas: também
  `local-spec.json` e `local-plan.json`, com o código de uma visão que
  apresentou a proposta, não a spec ou o plano sozinhos).
- `result` exige um check local verde e escreve
  `approvals/local-result.json`; `deliver` o exige.
- `spec` recusa em entregas guiadas, e enquanto um requisito não tiver
  critério ou uma pergunta estiver aberta; caso contrário, define
  `status: ready` e registra o hash de `spec.md` e do contrato.
- `plan` recusa em entregas guiadas; exige uma spec aceita e um plano sem
  erros, e registra o hash da spec, do plano e do contrato.
- `contract` valida as regras, define `status: accepted` em `contract.md` e
  em cada decisão que `proposal contract` listou, e escreve
  `.atipspec/approvals/contract.json` com seus hashes. As aprovações de
  entregas que incluíram no hash as linhas de status anteriores ficam
  desatualizadas; ele as nomeia.

`--by` é um rótulo declarado que usa por padrão o `user.email` do git; o
assistente só o passa com o nome que o usuário deu. Os registros armazenam o
hash e seu `subject_version`, o digest de cada parte, o código, quem, quando,
o commit e o canal.

`check` compara o hash registrado com os arquivos: depois de qualquer edição,
a entrega volta a ser draft (ou o plano fica não aceito), com uma pendência
que nomeia os arquivos, ou os requisitos da spec viva, que mudaram, até que a
pessoa aprove o conteúdo alterado e ele seja registrado de novo. Incorporar o
branch de integração não é uma edição desse tipo (veja [quando a main
avança](../teams.md#quando-a-main-avanca)).

### `atipspec build`

```text
atipspec build SLUG [--no-context]
```

Abre a fase build e nomeia a próxima tarefa: a primeira não registrada com
`task-done` (ou, em uma entrega antiga, sem um marcador de commit), ou diz
que todas as tarefas estão completas. Uma entrega guiada precisa da proposta
aceita para seu conteúdo atual; uma antiga, de um plano com tarefas, aceito
quando `approve_plan` está ativo. Recusa enquanto o plano, a spec, a base, a
definição do contrato ou a coordenação com outras entregas tiver um erro ou
uma etapa pendente; um arquivo que viola uma regra do contrato é o que o
build corrige, então não recusa por isso. Veja [build](../flow/build.md).

### `atipspec task-done`

```text
atipspec task-done SLUG TASK --note TEXT
```

Registra que uma tarefa do plano está implementada, com a nota: o que mudou.
Escreve `progress.json` na pasta da entrega, com a hora, o hash do acordo
aprovado e o da tarefa sem seu título, e imprime a próxima ação. Recusa antes
da aprovação, ou enquanto o plano, a spec, a definição do contrato, a base ou
a coordenação tiver um erro, para uma tarefa desconhecida e para uma nota
vazia. Um registro é progresso, não verificação: `verify` e a revisão
verificam o trabalho. Ele continua válido enquanto o acordo aprovado e a
tarefa, exceto seu título, permanecerem inalterados. Nenhum commit é
necessário.

### `atipspec verify`

```text
atipspec verify [--report JUNIT|FOLDER]... [--json]
```

Sem identificador de entrega, olha o que este checkout tem: os seus registros e contratos e, critério por critério, o que os
relatórios comprovam das suas especificações. É para um [pipeline](../company.md#ci): não executa nenhum comando e não precisa de
tarefa nem de ajustes do AtipSpec, só do repositório. Uma pasta é cada `.xml` que está diretamente dentro dela.

#### O que é cada critério { #criteria }

| Estado | Significado | Código de saída |
|---|---|---|
| `PASSED` | cada teste que ele nomeia passou, em cada resultado | 0 |
| `MANUAL` | uma pessoa o confere: é listado, nunca dado como aprovado | 0 |
| `FAILED` | um dos seus testes falhou | 1 |
| `SKIPPED` | um dos seus testes não foi executado, embora o relatório o nomeie | 2 |
| `NOT_RUN` | nenhum relatório que conta tem o seu teste | 2 |
| `AMBIGUOUS` | os resultados podem ser de testes com o mesmo nome em outros arquivos, ou em outra classe ou grupo do mesmo, e não dizem de qual | 2 |
| `GONE` | o teste que ele nomeia já não está no código | 2 |
| `NO_TEST` | não nomeia nenhum teste e não está marcado `[manual]` | 2 |
| `ABSENT` | o seu teste está num repositório que não está neste checkout | 2 |

Qualquer outro teste dos relatórios que falhou também dá 1. Também dão 2: uma especificação que não pode ser lida ou não tem
critérios, um repositório do workspace que não está aqui e um relatório com um `problem`: `missing`, `invalid`, `empty`, `stale`
(os seus testes foram executados antes do último commit ou antes de uma alteração posterior dos arquivos, ou o Git o guarda e ele não tem data) ou `incomplete` (diz ter
mais testes do que tem). De um relatório `incomplete`, contam os testes que ele tem; os outros não comprovam nada. Uma especificação retirada é contada e não é olhada. `lost_code` nomeia
o código que um critério cita e que já não existe, e não muda nenhum código de saída. O que não pôde ser olhado também dá 2, como um documento
OpenAPI em YAML onde o PyYAML não está instalado: o texto o lista em `Not checked`, e `--json` em `limits`. Um rascunho nunca é julgado: a especificação é o que foi aceito.

Os nomes dos testes são comparados junto com o seu arquivo. Quando um executor não o escreve e dois arquivos têm um teste com esse
nome, use um formato de relatório que escreva o arquivo, ou deixe cada relatório na pasta do seu pacote. Com vários repositórios, um
relatório comprova os do repositório em cuja pasta está; um só para todos precisa nomear a pasta de cada teste. Quando um arquivo tem
dois testes com o mesmo nome, escreva a classe ou o grupo na especificação: `tests/fees.test.js::late fees::adds a day`. Nenhum relatório
diz em qual branch foi executado: depois de mudar de branch, execute os testes de novo.

`--json` imprime o registro: `result` (`passed`, `partial` ou `failed`), e `criteria` com `summary`, `reports` e
`specifications`. A parte de `criteria` é a mesma para os mesmos arquivos. Se não foi possível olhar nada, como uma pasta em que o Git
não confia dentro de um contêiner, `result` é `error`, `error` diz por quê e o código de saída é 2.

```text
atipspec verify SLUG [--task Tn]... [--timeout SECONDS]
```

Executa, a partir da raiz do projeto e através do shell, os comandos da
`## Final verification` do plano uma vez para o candidato finalizado, ou, em
um plano sem ela, os comandos Verify de cada tarefa; `--task` executa apenas
os comandos próprios das tarefas nomeadas, uma verificação de
desenvolvimento. Imprime a cauda da saída de cada comando e escreve
`evidence/<task or FINAL>-<time>.json` com os comandos, os códigos de saída,
os logs completos da saída e a impressão digital da árvore de trabalho.
`--timeout` limita cada comando (padrão de 1800 segundos). Sai com 1 quando um
comando falha ou os comandos alteraram a árvore, o que torna essa evidência
desatualizada na hora. Requer git. Não precisa de aprovação; execute-o no
candidato finalizado, depois da aprovação da proposta.

Com um `Report:`, o caminho deve ser um que o git ignore, como
`.atipspec/tmp/junit.xml`. `verify` apaga esse arquivo antes de os comandos
rodarem e o lê depois: um relatório ausente (`test report not found`) ou um
modificado antes da exclusão (`predates this verification`, com dois
segundos de tolerância) reprova a evidência, assim como um teste que falhou
nele. A evidência registra a cópia do relatório com `fresh: true`.

### `atipspec review`

```text
atipspec review
```

Sem identificador de entrega liste problemas e tarefas para revisão.

```text
atipspec review --task [ID] [--security] [--passed | --finding TEXT] [--minor TEXT] [--note TEXT]
```

A revisão da mudança de uma tarefa do workspace, a desta sessão se não houver ID. Sozinha, escreve em
`.atipspec/tmp/` o que um agente novo lê: a especificação, ou o pedido, e o diff. Com um resultado, registra-o para
esse conteúdo:

- `--passed`: nada a corrigir na mudança tal como o pacote a mostrou: depois de outra edição, escreva-o de novo. Depois de achados sobre o mesmo conteúdo precisa de `--note` com o motivo.
- `--finding "ARQUIVO:LINHA o que falha"`, repetível: o trabalho fica aberto de novo.
- `--minor TEXT`: uma nota que não detém nada.
- `--security`: a revisão de segurança, obrigatória quando uma especificação muda junto com acessos, dados,
  entradas externas ou segredos. Com especificação, detectam-se alguns poucos sinais de entradas externas e de segredos
  escritos no código; peça-a quando algo escapar.

Uma mudança posterior a deixa vencida. Quem revisou é o que o agente declara: o AtipSpec não demonstra que foi
outro.

```text
atipspec review SLUG [--out FILE]
```

Recusa, sem escrever nada, enquanto uma tarefa não estiver completa, a
evidência estiver ausente ou desatualizada, ou o contrato for violado. Caso
contrário, conta a revisão e escreve o pacote do revisor em
`.atipspec/tmp/SLUG-review-packet.md` (ou em `--out`): rubrica, contrato, as
specs vivas na lista de impact, as decisões aceitas que as afetam, spec,
plano, deferred, resumo da evidência, arquivos fora do `scope` do plano, o
diff contra a base (limitado a 200 KB, com `--stat` quando truncado) e
arquivos não rastreados; depois imprime `review N of M` e o workflow de
review. Uma revisão é contada cada vez que o pacote é de um candidato
diferente do candidato do pacote anterior, contando a primeira, diga o que
disser `review.md`: uma revisão que passou também conta, já que a CLI não
consegue distinguir os vereditos de um revisor de vereditos editados depois.
Quando as `review_rounds` revisões já foram contadas para o acordo aprovado atual e o
candidato mudou de novo, recusa, sem contar nada, e pede para apresentar
`atipspec check SLUG` ao usuário: mudar a proposta, aumentar `review_rounds`
ou parar; `check` o reporta como erro até lá. Um pacote que não pode ser
montado não conta nada. `check` considera apenas a revisão do último pacote
contado: um `review.md` escrito sem executar `review` fica esperando por ele.
A contagem fica em `review-rounds.json`, que a CLI escreve a partir de
`accept <slug> proposal`; sem ele, `review` recusa em uma entrega guiada
criada desde a 0.3.0, e começa no próximo pacote em uma criada antes da
0.3.0, cujo `review.md` nomeia uma
árvore da impressão digital anterior. O diff mostra o conteúdo
armazenado: sem filtro textconv, e um arquivo de texto que um atributo local
marca como binário, ou texto UTF-8 com um byte NUL, é mostrado como texto,
cada NUL como `␀`; um byte que não é UTF-8 aparece como `�`. Um revisor em
uma sessão isolada lê o pacote e escreve `review.md` (veja
[review](../flow/review.md)).

### `atipspec check`

```text
atipspec check SLUG [--json]
```

O portão. Sai com 0 quando verde, 1 com erros, 2 incompleto. Veja [como
funciona](../getting-started/how-it-works.md#o-portao) para os níveis.
Imprime o status derivado, cada achado e a próxima ação; `--json` imprime o
mesmo relatório como dados. Falha fechado: sem git é um erro (o commit base,
as regras do contrato e a atualidade da evidência vêm do git), assim como
um `.atipspec/framework/` que não é o que a versão instalada instala (veja
[`audit`](#atipspec-audit)), que bloqueia a proposta, as tarefas, o build e
a revisão até `atipspec install --update`. Nunca executa os testes:
julga a evidência que `verify` escreveu e a revisão que o revisor escreveu.
Um veredito PASS precisa de um ponteiro que ele consiga resolver, e
`review.md` precisa de `reviewer:` e declara sua `session:` (veja
[review](../flow/review.md#o-que-o-portao-verifica-em-reviewmd)). O nível de
`risk` no `spec.md` de uma entrega muda o que ele pede (veja
[risco](../flow/spec.md#risco)). Mostra o lead time da entrega, de sua
criação até a aceitação de seu resultado, e avisa, sem bloquear, quando ele
passa de `max_age_hours`. Em uma entrega guiada em draft também lista o que
ainda falta à proposta no plano e no contrato, e seus avisos; quando não falta
nada, seu único todo é apresentar a proposta para aprovação. Verde é
`checked`, e `accepted` quando a aceitação do resultado atual está
registrada.

### `atipspec report`

```text
atipspec report SLUG [--format json|markdown|html] [--out FILE]
```

O dossiê de aceitação que o assistente apresenta para a aceitação do
resultado: status, o código de aprovação do resultado enquanto a entrega está
`checked`, o tipo, o risco e o lead time, a
matriz de rastreabilidade com cada veredito e aquilo a que seu ponteiro foi
resolvido, o revisor e a sessão da revisão (com um aviso quando
compartilhada), `Revisão N de M` depois que `atipspec review` contou uma
revisão, aprovações, verificações, evidência, e as mudanças desde o commit
base: todo arquivo alterado exceto a própria pasta da entrega, com seu
status, as linhas adicionadas e removidas e se está fora do `scope` do plano,
e o diff desses arquivos, incluídos `config.yaml`, o contrato e as decisões,
como armazenados, igual ao do pacote. Compara a base com a árvore candidata à
qual a evidência, a revisão e a aceitação do resultado estão vinculadas,
incluídos os arquivos não rastreados. Um arquivo listado como `binary` não
tem texto no diff, e o dossiê nomeia os arquivos binários que o candidato
adiciona ou altera: inspecione-os no repositório antes de aceitar. Também
nomeia, como o pacote de revisão, os arquivos alterados que configuram como
os testes rodam e informam (`conftest.py`, `pytest.ini`, `pyproject.toml`,
`package.json`, `jest.config.*` e similares), cuja mudança pode alterar o que
a evidência diz. Os formatos JSON e HTML mantêm até 200 KB de diff, o markdown (o padrão) até
50 KB; um diff mais longo é cortado, com seu tamanho completo e sha256 e a
base a partir da qual inspecionar o resto. O recibo arquivado guarda os
arquivos e o tamanho e o sha256 do diff, não seu texto. `--out` escreve fora
do repositório, sob `.atipspec/tmp/` ou em `reports/` da entrega, de modo que
uma exportação não altera nada que a aceitação vincula. O relatório de uma
entrega arquivada lê seu recibo.

### `atipspec deliver`

```text
atipspec deliver SLUG
```

Exige um check verde e a aceitação humana do resultado atual, o registro que
`accept SLUG result` escreve. Mescla os requisitos
na spec viva da capacidade por ID, escreve o recibo `reports/acceptance.json`
com `code_tree`, o hash de tudo o que está fora de `.atipspec/`,
`living_spec`, o digest da spec viva que escreveu, e `living_requirements`, o
texto de cada requisito que lista como escrito ali, define
`status: delivered`, move a pasta para `archive/` e nomeia `merge-check` como
o passo anterior ao merge. Não faz commit, push nem merge.

### `atipspec merge-check`

```text
atipspec merge-check --base REF [--format text|markdown]
```

O portão de um branch antes do seu merge em `REF` (um branch ou commit, como
`origin/main`), executado pelo assistente antes de pedir o merge e pelo job
de CI do pull request. Encontra as entregas que o branch altera desde sua
base de merge com `REF`, nas pastas de `deliveries/` e `archive/` cujo nome
é um slug, lista cada uma com seu estado e ticket (uma tabela em Markdown,
com o link do ticket) e bloqueia quando:

- uma entrega aberta não está `accepted`;
- uma entrega arquivada no branch tem um recibo sem resultado aceito ou sem
  `code_tree` (entregue antes da 0.3.0), ou seu `code_tree` difere do código
  no head: qualquer mudança fora de `.atipspec/` depois de `deliver`, inclusive
  trazer o branch de destino (merge ou rebase). Nomeia os arquivos alterados
  quando a árvore aceita ou o commit de arquivamento está disponível, e diz
  como seguir: reabrir a entrega revertendo o commit que a arquivou, e
  verificá-la, revisá-la, aceitá-la e entregá-la de novo (reverter os arquivos
  só serve para uma mudança do próprio branch), e trazer o branch de destino
  antes de `deliver` da próxima vez. Também bloqueia um recibo que mudou depois do
  commit que o arquivou; um removido e adicionado de novo, a menos que o
  commit anterior tenha a entrega aberta, como depois de reverter o commit de
  arquivamento para reabri-la, ou que um arquivamento anterior tenha
  adicionado esse mesmo recibo; e um cujo `code_tree` nem o commit de
  arquivamento nem o anterior contêm. Assim, reescrever `code_tree` depois de
  uma mudança do código aparece, mas um recibo não é autenticado: um
  histórico reescrito de forma coerente, ou uma reabertura feita à mão (sua
  pasta em `archive/` removida e a entrega restaurada em um commit, e depois
  arquivada de novo com um recibo escrito à mão), ainda passa: o `merge-check`
  detecta desvios, não autentica quem aceitou;
- o branch altera ou remove uma entrega arquivada antes dele;
- o branch altera uma spec viva em `specs/` por outro caminho que não
  `deliver` (o `living_spec` do recibo) ou a proposta aprovada de
  uma entrega guiada aberta. Também compara cada requisito: o head o mantém
  como a base de merge o tinha, como a última entrega arquivada no branch que
  o lista o escreveu (o texto que o `living_requirements` do seu recibo
  registra, tal como o commit que a arquivou o adicionou), ou como uma
  entrega guiada aberta o lista, de modo que um recibo não responde por um
  requisito que sua entrega não listou, nem por uma edição posterior de um que
  ela listou, nem por uma edição posterior do recibo;
- um fix guiado arquivado no branch, ou aberto nele, lista um requisito que a
  spec viva não continha na base de merge e que nenhuma entrega anterior do
  branch escreveu: um fix corrige um requisito aceito;
- o branch altera o contrato, ou uma decisão que o afeta, e a aceitação do
  contrato não está atual;
- o branch altera um arquivo fora de `.atipspec/` que nenhuma entrega que ele
  arquiva ou deixa aberta cobre e que `exempt_paths` não cobre. Uma entrega
  cobre os arquivos que seu dossiê mostra: os que mudaram entre seu commit
  base e o head, e os que o branch de integração alterou e o branch tem de
  outra forma, inclusive devolvidos a como a base os tinha (veja [quando a
  main avança](../teams.md#quando-a-main-avanca)), exceto os que o branch já
  tinha alterado antes dessa base. O dossiê de uma entrega aberta é o do
  head, que a aceitação do seu resultado vincula: quando a entrega devolve o
  que o branch de integração alterou, essa aceitação nomeia a base de merge,
  então integrar o branch de novo a anula. O de uma entrega arquivada é o que
  ela tinha ao ser entregue, como o seu recibo o lista, menos os arquivos que o
  branch de destino alterou depois do commit que a arquivou, cuja mudança o
  branch desfaz. O código commitado antes de `atipspec new`,
  ou alterado em um arquivo que a entrega altera de novo, fica fora, assim
  como uma mudança de um branch de destino que não é o de integração, ou de
  qualquer branch sem ref de integração, que o branch devolve a como a base a
  tinha, e todo código de um branch que não toca nenhuma entrega ou só remove
  alguma. Uma entrega arquivada no branch cujo commit base não está no
  histórico de `HEAD`, como em um clone raso ou após um squash ou um rebase
  do branch, também bloqueia: sem ele, o `merge-check` não consegue saber
  quais arquivos a entrega cobre, e diz que não procurou código fora das
  entregas. `exempt_paths`,
  uma lista de globs, é lido do `config.yaml` em `REF`, nunca do branch, de
  modo que um branch não pode isentar as próprias mudanças: a pessoa decide
  quais arquivos não precisam de entrega e adiciona os globs antes no branch
  de destino. Não contam os arquivos do cliente que só contêm o que o
  AtipSpec instala, como uma skill desta versão ou um `.claude/settings.json`
  ao qual só foram adicionadas suas regras;
- a árvore de trabalho difere de `HEAD`: ele julga o head commitado;
- `.atipspec/framework/` não é o que a versão do AtipSpec que executa
  `merge-check` instala (veja [`audit`](#atipspec-audit));
- `.atipspec/` não está na raiz do repositório git.

A linha de cada entrega entregue ou aceita nomeia o canal que `accept`
declarou para cada aprovação local: como o comando rodou, não quem aprovou.
Um branch que não toca nenhuma entrega está pronto, a menos que altere uma
spec viva, o contrato ou um arquivo fora de `.atipspec/` que `exempt_paths`
não cobre; o resultado lista os arquivos que `exempt_paths` deixou passar, e
avisa quando o branch altera `exempt_paths`, que nenhuma aprovação inclui no
hash. Também avisa, sem bloquear, quando o branch relaxa em relação a `REF`
uma política do `config.yaml` entre `strict_scope`, `strict_criteria`,
`criteria_syntax`, `review_rounds`, `max_tasks`, `max_requirements`,
`max_age_hours`, `require_proof` e `require_isolated_review`, listada como a proposta lista suas
mudanças de políticas, por exemplo `review_rounds 3 → 99`, porque toda
entrega iniciada depois do merge as herda e nenhuma proposta as lista; e
quando adiciona, altera ou remove `overview.md`, `glossary.md` ou uma
decisão, nomeada com o status de cada decisão, porque o agente as lê como
contexto em cada fase e nenhuma aprovação de uma entrega as cobre; e quando
altera `adapter.json`, que nomeia o programa que `atipspec run` executa e se
suas revisões contam como isoladas, ou `teams.json`. Quando o
branch altera o contrato ou uma decisão que o afeta, o resultado mostra a
aceitação do contrato com o canal que `accept contract` declarou. Não executa nenhum comando do candidato, apenas git
e leituras de arquivos, de modo que um job de pull request o executa sem
credenciais. `--format markdown` imprime o resultado para um resumo de job de
CI. Sai com 0 pronto, 1 bloqueado. O job de CI do pull request o executa
(veja [pull requests](../teams.md#pull-requests)).

### `atipspec ship`

```text
atipspec ship SLUG
```

O guia do modo ship: nomeia a próxima fase em que a entrega pode entrar, por
quê, o ponto de parada que vem a seguir (a aprovação da proposta, ou a da
spec para uma entrega antiga, antes do build; a aceitação do resultado antes
de `deliver`) e o comando a executar. A fase que ele nomeia sempre cumpre
seus próprios pré-requisitos. Veja [modo ship](../flow/index.md#modo-ship).

### `atipspec context`

```text
atipspec context GOAL --workspace [--ref ID] [--depth D] [--budget N] [--history]
```

Recupere contexto delimitado mesmo em um projeto guiado.

```text
atipspec context SLUG [--out FILE] [--summary]
                 [--role guide|analyst|designer|tester|implementer|reviewer] [--task Tn]
```

Imprime o material da entrega com um resumo de tamanho contra
`context_budget`: o contrato, a visão geral, o glossário, as specs vivas na
lista de impact, as decisões aceitas que as afetam e os próprios arquivos da
entrega, nunca `archive/`. `--out` o escreve em um arquivo; `--summary`
imprime apenas os tamanhos. `--role` adiciona a instrução desse papel,
ajustada ao `risk` da entrega, como o executor a envia; `--task` limita o
material a essa tarefa e aos requisitos que ela cobre. Os comandos de fase
imprimem sua saída.

## Outras entregas

### `atipspec explore`

```text
atipspec explore SLUG [--no-context]
```

Abre a fase explore para uma entrega que já existe: o modelo escreve um
`brief.md` de uma página com o problema, o que existe, opções e uma
recomendação, e para. Veja [explore](../flow/explore.md).

### `atipspec fix`

```text
atipspec fix SLUG [--no-context]
```

Abre a fase fix de uma entrega criada com `--kind fix`: reproduzir o defeito,
corrigir o requisito aceito que ele quebra com um critério de regressão,
planejar uma tarefa, apresentar a proposta. Recusa em uma entrega que não é
um fix, e em um fix criado antes da 0.3.0 enquanto a aceitação do contrato
não estiver registrada para seu conteúdo atual. Veja [fix](../flow/fix.md).

### `atipspec migrate`

```text
atipspec migrate SLUG [--apply]
```

Mostra, como um diff, como uma entrega antiga se torna uma guiada, e não
escreve nada: seus requisitos passam para `specs/<capability>.md`, `spec.md`
os lista sob `requirements` sem seu cabeçalho vazio `## Requirements`, e
recebe `schema: 2`, `status: draft` e um novo `baseline.json`. `--apply` o
escreve depois de fazer backup dos originais e dos registros de aprovação em
`.atipspec/migrations/<digest>/`. Não é uma aprovação: a entrega volta a
draft e precisa ter sua proposta aprovada. Um fix antigo mantém seu fluxo até
ser entregue: `migrate` o recusa. Veja [entregas antigas](legacy.md).

## Contrato e decisões

### `atipspec contract`

```text
atipspec contract
```

Abre a fase contract: imprime o workflow, as regras e o `contract.md` atual.
Nunca recusa. O assistente então apresenta `atipspec proposal contract` e
registra sua aprovação com `atipspec accept contract --code <code>`. Veja
[contract](../flow/contract.md).

### `atipspec decision`

```text
atipspec decision SLUG --title TITLE [--affects NAME]...
```

Cria `decisions/DEC-nnn-SLUG.md` com status `proposed`. `--affects` recebe
nomes de capacidades, `contract`, `contract:<section>` ou `*`; sem ele, a
decisão afeta tudo. Uma decisão que afeta o contrato, ou tudo, é aceita com o
contrato: `atipspec accept contract` define seu status; nunca o edite à mão.

### `atipspec initiative`

```text
atipspec initiative SLUG --title TITLE
```

Cria `initiatives/SLUG/roadmap.md`; `new --initiative SLUG` lista uma entrega
nele.

## Automação

### `atipspec run`

```text
atipspec run SLUG [--resume] [--retry-interrupted] [--budget SECONDS] [--timeout SECONDS] [--max-rounds N]
```

Executa uma entrega guiada aprovada através do adaptador de processo
configurado e imprime seu estado como JSON; veja [o adaptador de
execução](execution-adapter.md). Precisa da proposta aceita para seu conteúdo
atual; caso contrário, registra `awaiting_approval` e para; nunca aceita
nada. `--budget` limita os segundos decorridos para esta versão aprovada
(padrão de 900), `--timeout` cada chamada ao adaptador ou comando de
verificação (padrão de 300). `--max-rounds` limita as correções automáticas;
tem como padrão `review_rounds` em `config.yaml` menos um, porque cada
correção é revisada de novo, e não pode excedê-lo. As revisões que o executor
pede contam como `atipspec review` as conta, e ele para em `needs_decision` quando elas se esgotam.
`--resume` continua depois que você resolveu uma decisão ou falha reportada;
`--retry-interrupted` tenta de novo depois que você inspecionou uma mutação
de agente interrompida. Sai com 0 quando o estado é `ready_for_acceptance` ou
`accepted`, e com 2 para qualquer outro estado. Recusa uma entrega antiga. O
executor precisa de
um sistema POSIX (Linux, macOS ou WSL) para encerrar os processos de um adaptador; em outros
sistemas, recusa antes de ler a entrega ou escrever qualquer coisa, e a
entrega continua na conversa guiada, que tem as mesmas fases e o mesmo
portão.

### `atipspec adapter`

```text
atipspec adapter
```

Imprime, como JSON, o que o adaptador em `.atipspec/adapter.json` declara e o
que o executor fornece: se a revisão roda isolada, checkpoints, que não é um
serviço em segundo plano, e que as métricas de tokens e de custo não estão
disponíveis. Recusa quando nenhum adaptador está configurado.

## Equipes

### `atipspec team`

```text
atipspec team [--fetch] [--json]
```

O quadro: toda entrega aberta do checkout de trabalho e de cada ref que
`teams.json` lista (um `*` no final pega toda ref que corresponde a ele), com
seu status, dono, ticket, ref, capacidade, requisitos e dependências. Lê
apenas refs locais; sua primeira linha diz quando o repositório fez fetch
pela última vez. `--fetch` primeiro faz fetch de cada remote que uma entrada
`refs/remotes/<remote>/...` nomeia, sem pedir credenciais (git e ssh rodam
sem um terminal nem um programa askpass); um remote que falha recebe um aviso
e o quadro mostra o que foi buscado por último. `--json` imprime o quadro
como dados, com o `ticket_url` de cada ticket. Veja [o
quadro](../teams.md#o-quadro-atipspec-team).

### `atipspec contract-pin`

```text
atipspec contract-pin SLUG NAME --repository NAME --ref REV --path PATH
```

Fixa o arquivo `PATH` do checkout de outro repositório, nomeado em
`repositories` de `teams.json` (`system` tem como padrão `system` em
`config.yaml`), no commit para o qual `REV` resolve, no `contracts.json` da
entrega sob `NAME` com seu digest, e imprime esse commit. O contexto da
entrega lê o arquivo desse commit; `check` recusa uma fixação que nomeia um
branch ou uma tag, ou cujo conteúdo difere de seu digest. `contracts.json`
faz parte do que a aprovação da proposta inclui no hash, então fixar de novo
a anula. Veja [vários repositórios](../teams.md#varios-repositorios).

## Pilotos

### `atipspec pilot`

```text
atipspec pilot init NAME
atipspec pilot record NAME --delivery SLUG --cohort baseline|atipspec --source SOURCE --collector WHO
                      [--lead-hours H] --human-review-minutes M --rework-minutes M
                      --escaped-defects N --criteria-total N --criteria-tested N --observation-days N
atipspec pilot report NAME
```

`pilot init` cria um protocolo vazio de avaliação no mundo real em
`.atipspec/pilots/NAME/`. `pilot record` adiciona uma observação completa e
com fonte; valores desconhecidos não são inseridos como zero. Para a coorte
`atipspec`, `--lead-hours` pode ser omitido: é lido do recibo arquivado da
entrega, ou dos registros arquivados com ela, e a observação o indica em
`lead_hours_origin`; nunca é estimado. A coorte `baseline` precisa dele
medido. `pilot report` compara as coortes registradas, com tamanhos de
amostra, medianas e limitações, e sinaliza janelas de observação desiguais.

## Códigos de saída

| Código | Significado |
| --- | --- |
| 0 | concluído; para `check`, verde; para `merge-check`, pronto; para `run`, `ready_for_acceptance` ou `accepted` |
| 1 | erro; para `check` e `audit`, vermelho; para `merge-check`, bloqueado; para `verify`, um comando falhou ou alterou a árvore |
| 2 | `check`: incompleto, resta trabalho; `run`: qualquer estado exceto `ready_for_acceptance` e `accepted` |
| 130 | cancelado pelo teclado |

## Ambiente

| Variável | Efeito |
| --- | --- |
| `GITHUB_TOKEN`, `GITLAB_TOKEN` | `verify` os remove dos comandos que executa, junto com toda variável `ATIPSPEC_`, `SSH_AUTH_SOCK`, `GIT_ASKPASS`, os tokens dos jobs de CI (`CI_JOB_TOKEN`, `ACTIONS_RUNTIME_TOKEN`) e o token de solicitação OIDC (`ACTIONS_ID_TOKEN_REQUEST_TOKEN`) |
| `NO_COLOR`, `TERM=dumb` | desligam as cores na saída do terminal |
| marcadores de agente e `CLAUDE_CODE_ENTRYPOINT` | decidem o canal que `accept` registra; veja [ambiente](configuration.md#ambiente) |
