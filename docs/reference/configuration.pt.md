# Configuração

`.atipspec/config.yaml`, escrito por `init`:

```yaml
name: shop
language: es
approve_plan: true
review_rounds: 3
context_budget: 800
strict_scope: true
criteria_syntax: ears
strict_criteria: true
max_requirements: 5
max_tasks: 8
max_age_hours: 8
require_proof: false
require_isolated_review: false
exempt_paths: []
```

| Chave | Padrão | Significado |
| --- | --- | --- |
| `name` | nome da pasta | nome do projeto, exibido por `status` |
| `language` | `en` | idioma em que o modelo escreve os artefatos; `en`, `es` e `pt` também orientam o lint de critérios, os nomes de seção que o parser aceita e o dossiê de aceitação. Outro código funciona com as tabelas em inglês, e `audit` avisa isso |
| `approve_plan` | `true` | apenas entregas antigas: `atipspec build` recusa até que a aprovação própria do plano seja registrada (`accept <slug> plan`). Uma entrega guiada aprova seu plano com a proposta, diga o que disser esta chave |
| `review_rounds` | `3` | quantas revisões uma entrega tem por acordo aprovado, contando a primeira, digam o que disserem as revisões; as saídas dizem `review N of M`. `atipspec review` e `atipspec run` as contam e param quando se esgotam; menos um, também é o padrão e o máximo que `--max-rounds` permite. A aprovação de uma proposta guiada a cobre; em uma entrega antiga, nenhuma aprovação a cobre. Veja [rodadas de revisão](../flow/review.md#rodadas-de-revisao) |
| `context_budget` | `800` | linhas; `atipspec context` avisa acima disso |
| `strict_scope` | `true` | um plano deve declarar seu `scope`, e globs que juntos correspondem a todo caminho (`**`, `**/*`, `*` com `*/**`) não declaram nenhum; um arquivo alterado fora dele é um erro. Com `false`, um arquivo fora de um escopo declarado é um aviso e um escopo vazio é permitido |
| `criteria_syntax` | `ears` | `ears` reporta declarações de critério que não começam com um gatilho nem trazem um shall; `free` desliga apenas essa verificação |
| `strict_criteria` | `true` | as verificações estritas da especificação são erros e bloqueiam a proposta: a forma EARS, termos vagos em requisitos, critérios e passos de cenário, e o número no critério de um atributo de qualidade. Com `false`, são avisos. A recomendação de valores concretos e de métodos de medição é um aviso em qualquer caso; veja [escrever critérios](spec-quality.md) |
| `max_requirements` | `5` | `check` avisa quando uma spec tem mais requisitos: uma entrega deve caber em um dia de trabalho |
| `max_tasks` | `8` | `check` avisa quando um plano tem mais tarefas |
| `max_age_hours` | `8` | `check`, `status` e o dossiê avisam quando o lead time de uma entrega é maior que isso: horas de relógio desde sua criação (`created`, escrito por `new`) até a aceitação de seu resultado, ou até agora enquanto isso não acontece. Um aviso, nunca um bloqueio |
| `require_proof` | `false` | `true`: todo critério sob `Tests:` precisa de uma entrada `Proof:` que nomeie seu teste, e a verificação que o executa, de um `Report:`; a falta de um é um erro que bloqueia a proposta. Veja [build](../flow/build.md) |
| `require_isolated_review` | `false` | `true`: uma revisão com `session: shared`, ou sem sessão, é um erro em vez de um aviso, como já é com `risk: high` |
| `exempt_paths` | `[]` | globs de arquivos fora de `.atipspec/` que um branch pode alterar sem que nenhuma entrega os cubra, como `["docs/**", "*.md"]`: `**` atravessa diretórios, `*` e `?` não. `merge-check` os lê do `config.yaml` do branch de destino (a revisão `--base`), nunca do branch que julga, de modo que um branch não pode isentar as próprias mudanças, e avisa em um branch que os altera. Quem decide é a pessoa. Nenhuma aprovação o inclui no hash. Veja [merge-check](cli.md#atipspec-merge-check) |
| `system` | não definido | caminho para um checkout do repositório de sistema. `atipspec new` fixa seu `contract.md`, e seu `glossary.md` quando ele tem um, no commit atual do checkout, no `contracts.json` da entrega guiada, e o contexto dessa entrega os lê dali; as entregas antigas leem o checkout como está. Veja [vários repositórios](../teams.md#varios-repositorios) |

Apenas `name` e `language` são gerenciados por `atipspec init`; edite o
restante à mão. `init --language en` em um projeto existente mantém as outras
chaves.

Todo comando, exceto `init`, valida as políticas primeiro e para com
`Invalid .atipspec/config.yaml: <key> must be ...`: booleanos são `true` ou
`false`, números são inteiros positivos (`max_age_hours` pode ter fração,
como `7.5`), `criteria_syntax` é `ears` ou `free`, `exempt_paths` é uma
lista de globs. Uma chave omitida assume seu padrão.

Os padrões só se aplicam onde falta uma chave. Projetos criados antes da
0.3.0 têm `strict_scope: false`, `strict_criteria: false` e
`max_age_hours: 48` escritos por extenso e os mantêm; `audit` aponta os dois
primeiros, e `install --update` lista toda política que difere dos padrões
desta versão sem editar o arquivo. `config.yaml`, exceto `exempt_paths`, faz
parte do que a aprovação de uma proposta guiada inclui no hash: altere-o
quando nenhuma entrega guiada estiver entre sua proposta e seu resultado, ou
apresente essas propostas de novo.

## `.atipspec/teams.json`

Opcional, escrito à mão: as refs que o quadro da equipe lê, os donos de cada
capacidade, os outros repositórios de onde os contratos são fixados, o branch
de integração e o endereço do rastreador de tickets. Veja [configuração da
equipe](../teams.md#configuracao-da-equipe). A aprovação de uma proposta
guiada inclui no hash apenas os donos de sua capacidade e `integration`,
então adicionar refs, repositórios ou `ticket_url` não anula nenhuma
aprovação.

## `.atipspec/adapter.json`

Opcional, escrito à mão: o adaptador de processo que `atipspec run` chama,
como `{"schema": 1, "name": ..., "command": [...], "isolated_review": false}`.
O comando é um array argv, não código de shell. A aprovação de uma proposta
guiada inclui o arquivo no hash. Veja [o adaptador de
execução](execution-adapter.md).

## `.atipspec/.gitignore`

Criado por `init`; ignora `tmp/`, onde os pacotes de revisão são escritos e
onde fica o `Report:` JUnit de um plano, como `.atipspec/tmp/junit.xml`. Todo
o resto sob `.atipspec/` deve ser commitado: o contrato, as specs vivas, as
entregas com suas evidências e revisões, o arquivamento.

## `.atipspec/workspace.json`

Escrito por `atipspec workspace init`: o [workspace de
agentes](cli.md#atipspec-workspace). `approvals` diz quando uma pessoa decide:

| Valor | Efeito |
| --- | --- |
| `"risk"` (padrão) | quando o risco é HIGH ou CRITICAL |
| `"all"` | além disso, em cada tarefa: uma decisão antes da primeira edição ou ação com efeito, que cobre a tarefa inteira e não um arquivo. O que o risco pergunta mantém a sua própria decisão. Ler e analisar não perguntam |

`tdd` diz se cada critério novo ou alterado precisa de um teste visto falhar antes do seu código: `true` (padrão) ou
`false`. Um agente não pode editar este arquivo sozinho, mas pode pedir a você para
[uma tarefa](cli.md#atipspec-approve).

`allow_untested` diz se uma pessoa pode aceitar que um trabalho [termine sem testes](../quality/tests.md#without), com um motivo:
`true` (padrão) ou `false`. Uma regra também pode proibir isso, com `"allow_untested": false`, para aquilo a que ela se aplica; não pode permitir.
Uma regra assim trata de como um trabalho termina, por isso não aceita uma `action` como `deploy`.

`rules` eleva o risco daquilo a que se aplica. Cada regra tem um `level` e, opcionalmente, `path`, `action`, `factor` e `allow_untested`:

```json
{"rules": [{"path": "src/payments/**", "level": "HIGH", "allow_untested": false}]}
```

O nível diz quando uma pessoa decide:

| `level` | Quando |
| --- | --- |
| `HIGH` | no final: a mudança é escrita, e ela a aceita com os testes |
| `CRITICAL` | [antes de escrevê-la](../decide/approve.md#before). Também no final, quando ainda há algo para decidir |
| `FORBIDDEN` | nunca: nenhum cliente a escreve |

`factor` é do que trata uma mudança, esteja onde estiver: `authentication`, `authorization`, `security`, `migration`, `infrastructure`, `dependencies` ou `architecture`. `dependencies` é um manifesto, e também um arquivo que outros usam, [mude nele o que mudar](cli.md#what-a-change-alters). Uma regra só aumenta o que se pede; não diminui nada.

`evidence_days` diz por quanto tempo se guardam as capturas e os relatórios do [que nenhum teste prova](../quality/tests.md#kept): 90 por padrão. Uma pessoa só pode pedir menos, em `.atipspec/local.json`: `{"preferences": {"evidence_days": 30}}`.

Um valor, um ajuste ou uma regra que esta versão não conhece é um erro: veja [compatibilidade](compatibility.md). Tudo isto
pertence à configuração da equipe: `.atipspec/local.json` não pode alterá-lo.

## `.codex/rules/atipspec.rules`

Escrito por `atipspec connect codex` e removido por `atipspec disconnect codex`. As suas regras
fazem o Codex perguntar antes de `atipspec approve` e `atipspec task approve`. As regras são um
recurso experimental do Codex. O arquivo é protegido como a configuração de hooks do cliente; não o
edite. Veja [`atipspec connect`](cli.md#atipspec-connect).

## `.claude/settings.json`

Escrito ou mesclado por `init` e `install` quando o Claude Code é um cliente:
regras `ask` para `Bash(*atipspec accept *)` e para `Edit` sobre
`.github/workflows/**`, `.gitlab-ci.yml` e `.claude/settings*.json`, e regras
`deny` para `Edit` sobre os registros de aprovação, de evidência, de rodadas de revisão
(`review-rounds.json`) e do arquivamento. Toda outra chave e entrada é
mantida. Veja [regras de permissão de
aprovação](../clients.md#regras-de-permissao-de-aprovacao).

## Ambiente

| Variável | Efeito |
| --- | --- |
| `NO_COLOR` | desabilita cores na saída do terminal |
| `TERM=dumb` | o mesmo |
| `GITHUB_TOKEN`, `GITLAB_TOKEN` | `verify` os remove, junto com o agente SSH e os tokens dos jobs de CI e de OIDC, dos comandos que executa |
| `CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`, `COPILOT_CLI`, `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT` | definidas pelos agentes de programação; `accept` nunca registra o canal `terminal` enquanto uma delas estiver definida, nem `client-permission` enquanto uma delas nomear um agente diferente do Claude Code (os valores `0`, `false`, `no` e `off` são ignorados) |
| `CLAUDE_CODE_ENTRYPOINT` | definida pelo Claude Code; `sdk-ts` e `sdk-py` (o Agent SDK) e `sdk-cli` (`claude -p`) fazem `accept` registrar o canal `assistant` |

## Chaves de versões anteriores

`trust` pertencia à aceitação criptográfica que o AtipSpec já não tem. Não faz parte da
configuração e nunca é escrita. Sem ela tudo funciona normalmente. `trust: optional` não bloqueia
nada; `atipspec doctor` indica-a como obsoleta. `trust: required` para `check`, `accept`,
`deliver`, `merge-check` e as operações do workspace que aceitam ou integram trabalho (`finish`,
`task approve` e as ações de integração através dos hooks) com uma mensagem de migração; as
consultas, o diagnóstico, a indexação e o contexto continuam a funcionar. Reveja a mudança com a
sua equipe e apague você a linha: o AtipSpec nunca a altera e nada a substitui.
