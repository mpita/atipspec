# Design do AtipSpec

O AtipSpec separa a assistência de planejamento, as verificações técnicas
locais e a aceitação humana. Cada uma tem uma autoridade diferente e um
modo de falha diferente.

## Três ciclos de vida

O contrato de arquitetura define regras estruturais locais. As specs vivas
preservam os IDs de requisitos e critérios com escopo de capacidade ao longo
das mudanças. As entregas contêm a especificação proposta, tarefas,
mapeamentos de teste, evidência, revisão técnica, achados adiados e
aprovações. O arquivamento preserva um recibo de aceitação.

A CLI computa o estado a partir desses artefatos e do Git. Um registro
`task-done` é a declaração de progresso do assistente, não correção
semântica. Um código de saída de comando registra um resultado de execução,
não a cobertura completa de testes. Um ponteiro de prova de revisão é uma
alegação que o revisor técnico e a pessoa que aceita o resultado devem
avaliar.

## Aceitação local

A pessoa decide na conversa; o assistente registra a decisão com
`atipspec accept`. São três decisões: a proposta (cenários, abordagem,
testes e risco; a spec, para entregas antigas), o resultado revisado, e o
contrato com as decisões que o afetam, uma vez por projeto. O mecanismo
descrito abaixo não acrescenta nenhuma; o prompt de permissão do cliente
confirma a mesma decisão.

Cada decisão é apresentada por uma visão que imprime um **código de
aprovação**: `proposal <slug>`, `report <slug>` ou `proposal contract`. O
código são os primeiros 40 bits do sha256 do conteúdo em base32 de Crockford
(`XXXX-XXXX`), fácil de ler e de ditar; a digitação ignora maiúsculas e
minúsculas e o hífen. Não é um segredo. Ele vincula o registro à versão
apresentada: se o conteúdo mudou nesse meio-tempo, `accept --code` recusa
sem revelar o código atual. Faz o prompt de permissão do cliente mostrar o
que está sendo aprovado, e faz o assistente passar pela visão de
apresentação.

O registro armazena o hash do conteúdo aceito, digests por arquivo, o
código, quem (`--by`, um rótulo declarado que usa por padrão a identidade do
git), quando, e o **canal**: `terminal` quando alguém digitou o código no
prompt da CLI em um terminal interativo sem marcador de agente;
`client-permission` quando o Claude Code é o único marcador de agente, ele
não roda pelo Agent SDK nem por `claude -p` (que podem não carregar as
configurações do projeto, e cujos prompts vão para um programa), o
interpretador recebeu a linha de comando à qual sua regra de ask corresponde
(`atipspec accept` ou `python -m atipspec accept`) e a CLI encontrou intactas
as regras de permissão do AtipSpec em `.claude/settings.json`; `assistant`
caso contrário. O Claude Code passa seu marcador para todo processo que
inicia, então o marcador de outro agente ao lado do dele significa que esse
agente executou o comando, fora das regras do Claude Code. Os marcadores de
agente no ambiente (`CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`,
`COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT`) só podem rebaixar o
canal, nunca elevá-lo. O portão compara o hash com os arquivos a cada
execução, então uma mudança feita depois da aceitação, por um modelo ou por
qualquer pessoa, fica visível, nomeia o arquivo e devolve a entrega para a
pessoa. As entregas guiadas precisam do registro da proposta; um par de spec
e plano não o substitui. O registro do contrato,
`.atipspec/approvals/contract.json`, inclui no hash o contrato e cada decisão
que o afeta, sem suas linhas de status: uma decisão adicionada, editada ou
marcada como aceita à mão depois disso deixa a aceitação desatualizada. As
aprovações de entregas incluem `contract.md` inteiro no hash, então as
linhas de status que
`accept contract` escreve as deixam desatualizadas; `proposal contract`
nomeia essas aprovações antes que a pessoa decida. Os registros ficam fora
da impressão digital da árvore: eles vinculam conteúdo e informam o canal,
não a identidade. Uma aprovação é a decisão de uma pessoa, registrada como
tal; o AtipSpec nunca a apresenta como uma garantia criptográfica.

O que isso cobre: um assistente cooperativo, mas apressado, que registraria
uma aprovação por conta própria pelo caminho normal. Ele não consegue
fazê-lo sem o código, o registro diz como foi feito, e com as regras do
Claude Code o cliente pergunta à pessoa primeiro e nega às suas ferramentas
de edição os registros de aprovação e de evidência. O que não cobre: um
agente que se propõe a contornar as proteções, por exemplo escrevendo
arquivos a partir de um script ou apagando `review-rounds.json` com um
comando de shell, o que recomeça a contagem de rodadas a partir do
`review.md` na pasta, executando `atipspec accept` dentro de um script ou
programa que o Claude Code inicia, como um agente que não define nenhum dos
marcadores (a CLI vê apenas o próprio processo, então o registro ainda diz
`client-permission`), executando o comando em um terminal sem marcador de
agente e digitando ele mesmo o código, iniciando a sessão fora da raiz do
projeto para que as configurações não carreguem, ou por meio de
configurações gerenciadas ou hooks que respondem aos prompts de permissão.
Calcular o código nunca foi a barreira: ele vincula o conteúdo, não a
pessoa.

## O portão

`check` valida gramática, cobertura, os registros de aceitação da pessoa, o
escopo declarado, a forma dos critérios, os comandos/resultados exatos da
evidência, os testes nomeados por critério, a atualidade e as regras locais
do contrato. O sucesso é **checked**, e **accepted** quando a aceitação do
resultado atual pela pessoa está registrada. Como os arquivos candidatos são
editáveis pelo autor, isso não alega execução autenticada nem identidade
humana. `deliver` exige a aceitação registrada do resultado atual.

O portão falha fechado. O commit base, as regras do contrato e a atualidade
vêm do git, então sem git `check` é um erro, e não um aviso. Um plano deve
declarar um escopo mais estreito que o repositório (`strict_scope`), e
requisitos e critérios devem passar nas verificações de forma, de termos
vagos e de critério de adequação (`strict_criteria`); ambas estão ligadas em
projetos novos. Achados blocker e major devem ser corrigidos; só um achado
minor pode ser adiado, e critérios nunca. Valores de política inválidos param
todo comando antes que ele rode.

Na CI, `check` e `merge-check` rodam como portões comuns, sem credenciais:
confirmam que o branch contém o que foi aceito e como cada aprovação foi
registrada, não quem a deu. Quem pode fazer merge continua a cargo das
regras do próprio repositório, como revisões obrigatórias e branches
protegidos.

## Atualidade sem hashes circulares

A impressão digital de origem/especificação exclui os arquivos de evidência
da entrega, revisão, adiamento, aprovação e relatório. Esses arquivos
descrevem o candidato e não devem se invalidar recursivamente. A aceitação
do resultado resolve o problema de dependência restante: ela vincula a
árvore junto com a revisão e os termos de adiamento, e o portão exige
evidência atual para essa árvore. Mudar os arquivos excluídos, portanto,
invalida a aceitação mesmo quando o hash de origem permanece constante.

`deliver` altera a própria impressão digital da entrega (a pasta se move e a
spec viva a absorve), então o recibo também armazena `code_tree`: o hash de
tudo o que está fora de `.atipspec/`. Nada do que o AtipSpec escreve depois o
altera, e qualquer mudança de código o altera. `merge-check` o compara com o
head do branch antes do merge, e verifica que toda entrega aberta que o
branch toca está aceita: a lacuna entre a aceitação e o merge é fechada pelo
mesmo hash, não pela confiança no branch.

## Identidades duráveis

As specs vivas fazem merge por ID de requisito, mantendo os IDs de critério.
Títulos podem mudar sem mudar a identidade. `atipspec ids` dá a cada entrega
um prefixo aleatório curto que nenhum ID visível no checkout ou nas refs da
equipe usa, de modo que branches paralelos não colidem; os IDs numerados das
entregas antigas, alocados acima do máximo encontrado nos artefatos vivos,
ativos e arquivados, continuam válidos. A comparação de três vias detecta
edições concorrentes ao mesmo requisito ou colisões de posse de critério, e
`check` reporta IDs duplicados. Todo requisito e critério de aceitação
recebe um ID estável desde o início.

## Limites operacionais

As regras do contrato verificam caminhos, padrões, dependências e comandos
obrigatórios; elas não provam a correção arquitetural. Mapeamentos de teste
e ponteiros de prova precisam de revisão semântica. O Git exclui arquivos
ignorados das impressões digitais de origem, então mantenha as entradas de
build e os lockfiles rastreados e reproduza o ambiente de execução.
Relatórios são índices e resumos da evidência, não certificações.
Relatórios arquivados descrevem aceitação histórica. `merge-check` compara a
árvore de código inteira, então trazer o branch de destino para um branch
entregue, ou qualquer correção posterior, reabre a entrega: reverta o commit
de arquivamento e depois verifique, revise, aceite e entregue de novo. Traga
o branch de destino com um merge antes da verificação final; uma entrega por
branch mantém isso barato. O recibo é uma declaração no branch: uma edição
do seu `code_tree` aparece no diff do pull request. Pilotos relatam observações reais com fonte, tamanhos de amostra e
limitações; eles não inventam ROI.

## Limites arquiteturais aceitos

Quatro limites fazem parte do design; não são defeitos à espera de correção.
O AtipSpec não os contorna: ele rotula o que deixam sem prova, para que nada
seja apresentado como mais certo do que é. Os registros usam quatro rótulos:

| Rótulo | Significado |
|---|---|
| confirmed (confirmado) | Afirmado pela sua fonte: uma declaração, um manifesto, o sistema de arquivos, um import de Python que se resolve para um arquivo, uma contagem de tokens informada pelo cliente. |
| inferred (inferido) | Deduzido de um padrão: uma chamada resolvida pelo nome, um import ou uma chamada JS/TS, um prompt repetido, um arquivo atribuído à tarefa aberta. Servido como contexto opcional, nunca como instrução. |
| observed (observado) | Visto nesta máquina sem prova de quem o produziu: um evento de hook, uma sessão, uma decisão no aviso de permissões do cliente, um relatório de testes lido do disco (a tarefa que ele sustenta é `reported`). |
| unknown (desconhecido) | Não visto, ou um dos arquivos que um import poderia nomear. O desconhecido nunca aparece como zero, como aprovado nem como ausente. |

### Uma máquina; o conhecimento viaja pelo Git

Tarefas, sessões, turnos, aprovações e índice ficam em dois bancos SQLite
locais, e nenhuma outra máquina os vê: não há bloqueio, reserva nem
aprovação compartilhados entre máquinas. O conhecimento é compartilhado com
um commit (`atipspec workspace share` publica a configuração da equipe no
repositório de conhecimento); um colega o vê depois de fazer pull e indexar.

- Duas pessoas podem alterar os mesmos arquivos ao mesmo tempo. A colisão
  aparece no Git, não no AtipSpec, e uma aprovação dada numa máquina não
  existe em outra.
- Um repositório ausente deste checkout é informado como não verificado,
  nunca como compatível.
- Combinem quem trabalha em quê pelos seus tickets e branches.

### A integração protegida cabe à CI e ao repositório

A decisão de uma pessoa é imposta dentro dos hooks do cliente: uma ação
CRITICAL, ou um trabalho HIGH ao terminar, espera ali. Fora dos hooks (um
shell ou um cliente sem eles, um `git push` direto) o AtipSpec não impede
nada.

- Uma tarefa `completed` não prova que a integração foi revisada.
- Proteja o branch de destino com revisões obrigatórias e checks de CI
  obrigatórios.
- Um registro de decisão nomeia o canal por onde chegou, como «client
  permission prompt» (observado); ele não autentica a pessoa.
- O controle de acesso é reconhecido por padrões de texto, e o código baixado
  pelo que diz uma linha de shell. Uma verificação desativada de forma
  incomum, ou um script que baixa e executa algo por conta própria, não é
  visto: a revisão continua necessária.
- Ler os comandos evita acidentes e instruções injetadas comuns. Não é um
  isolamento: para isso existe o sandbox do cliente.
- `atipspec hook` é a via pela qual um cliente conta o que aconteceu, também
  uma aprovação no seu chat. O agente que escreve `atipspec hook` numa linha de
  comandos é parado, mas se o iniciar a partir de um programa próprio não se
  distingue do cliente: ambos descendem do mesmo processo.
- As regras de acesso escritas na linguagem de outro programa (nginx, XML como
  o do Spring Security, Firestore ou outras linguagens de políticas) não são
  analisadas: num caminho que nomeia o controle de acesso, qualquer alteração
  pergunta; noutro, nenhuma.
- O que um comando elimina, implanta ou envia é conhecido para os programas
  habituais; os outros são edições incertas. Não se vê um segredo lido sem ser nomeado nem
  um comando codificado. A [referência da CLI](reference/cli.md) enumera estes limites.
- De um programa que deixa outro rodando sem dizer isso na linha não se sabe que
  continua: o que mudar depois do fim é tomado como feito por uma pessoa. O que
  muda enquanto roda um conhecido vai para uma tarefa ou para o próximo `finish`.

### Relações JS/TS e Python podem ser inferidas

Um import de Python que se resolve para um arquivo, lido da árvore
sintática, é confirmado. Uma chamada Python resolvida pelo nome é inferida,
e também toda relação JS/TS: imports, declarações e chamadas são lidos por
padrão (as chamadas, só através de um import ou de uma declaração no mesmo
arquivo). Reflexão, injeção de dependências e chamadas através de outras
linguagens não são vistas: essas relações são desconhecidas.

Que arquivo um import nomeia é descoberto uma só vez, ao escrever o índice, e
todas as respostas usam essa ligação: `search`, `impact`, o risco de uma mudança
e o explorador. É um arquivo do projeto, uma biblioteca, ou não se sabe. Entre
dois arquivos o AtipSpec não escolhe, e um nome composto enquanto o programa roda
não se sabe: então ele guarda que arquivos poderia ser. A
[referência da CLI](reference/cli.md#what-an-import-names) diz o que ele segue.

- `atipspec graph` e `atipspec impact` dão a cada aresta a sua `evidence`.
  Trate uma aresta inferida como uma pista a verificar, e uma aresta ausente
  como desconhecida, não como independência.
- O impacto pode omitir um dependente ou nomear um que não depende da
  mudança.
- O intervalo de linhas das declarações JS/TS é deduzido da indentação, e aí os
  métodos de classe não são símbolos.
- `search` e `impact` acrescentam como `by name` arquivos indexados que escrevem um
  nome, portanto um uso que nenhuma ligação tem aparece mas não está provado; um
  arquivo com a sua própria definição do mesmo nome pode ficar de fora. De um módulo de
  JavaScript ou TypeScript não: só o usa quem toma o nome com um import, e uma palavra é
  outra coisa.
  Não são vistos os nomes montados em execução, as trocas de nome por atribuição
  nem os arquivos não indexados ou não lidos (a referência da CLI os lista).

### Relatórios JUnit sem procedência criptográfica

O AtipSpec lê JUnit XML e o vincula ao snapshot por digest. Ele não pode
provar qual processo escreveu o arquivo nem que os testes rodaram.

- Uma tarefa cujos testes vêm de um relatório é `reported`, não uma execução
  que o AtipSpec observou. Um relatório escrito à mão, ou pelo agente, é lido
  como um escrito por um runner de testes.
- A atualidade usa o horário de execução que o relatório declara e, se não
  houver, a data de modificação do arquivo; ambos vêm do arquivo, e `touch`
  muda o segundo. Um relatório sem horário de execução idêntico a um usado
  antes da última mudança é UNKNOWN.
- Para tudo o que condiciona a integração, rode os testes numa CI protegida.
