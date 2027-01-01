# AtipSpec em uma empresa

O AtipSpec trabalha na máquina de quem desenvolve e no Git. Encaixa-se ao lado das ferramentas, dos pipelines e das políticas que você já tem, e não toma o lugar de nenhum deles.

## Quem responde pelo quê

| O AtipSpec garante | O AtipSpec facilita | A empresa decide |
|---|---|---|
| O que foi acordado fica escrito ao lado do código | O seu pipeline confere isso com os **seus** resultados de testes | Quem é cada pessoa: identidade, login único |
| O sim de uma pessoa nunca conta como um teste que passou | Regras de risco por caminho, compartilhadas no Git | Quem pode fazer merge, deploy e publicar |
| Pergunta antes das ações perigosas que reconhece | Registros em JSON com uma forma estável | Branches protegidas e revisões obrigatórias |
| Funciona sem rede, sem servidor e sem telemetria | Um comando para atualizar, uma versão para todos | Análise de segurança e isolamento |
| Diz o que não sabe | Sair: `disconnect` remove só o que ele escreveu | Retenção, auditoria e conformidade |
| | | O provedor de IA e os termos dele |

Não é uma fronteira de segurança, e um registro local não prova quem fez algo. Leia [o que não é garantido](limits.md).

## Conferir os critérios acordados no seu pipeline { #ci }

As especificações estão no repositório, então qualquer pipeline pode conferi-las. Execute os seus testes como sempre, escreva um relatório JUnit e depois:

```bash
atipspec verify --report .atipspec/tmp/junit.xml
```

```text
partial  4 of 5 criteria proven by 1 reports, in 2 specifications
Not proven (1)
  - .atipspec/specs/loans.md AC-002 NOT_RUN: tests/test_loans.py::test_no_days
For a person to check (1)
  - .atipspec/specs/loans.md AC-006: the list is easy to read on a phone
```

Não executa nenhum dos seus comandos, não precisa de credenciais e não lê nada da máquina onde o trabalho foi feito. Os mesmos arquivos dão a mesma resposta.

| Código de saída | Significado |
|---|---|
| 0 | Cada critério com um teste está comprovado. Os que só uma pessoa confere são listados, nunca contados como aprovados |
| 1 | Um teste falhou |
| 2 | Algo não está comprovado: um resultado ausente, pulado, antigo, quebrado ou ambíguo, um critério sem teste, ou algo que não pôde ser olhado, como um documento OpenAPI em YAML sem PyYAML. O texto diz qual |

Você escolhe o que detém uma entrega: use o código de saída, ou leia `criteria.summary` de `--json`. Este deixa passar um critério cujo teste não foi executado, e para em qualquer outra coisa:

```bash
atipspec verify --report .atipspec/tmp/junit.xml --json > criteria.json
```

```bash
jq -e '.result != "failed" and (.criteria.summary | .GONE + .NO_TEST + .AMBIGUOUS + .SKIPPED + .ABSENT + .unreadable + .unusable_reports + .absent_repositories == 0)' criteria.json
```

Os passos para o GitHub Actions; em qualquer outro pipeline, os mesmos dois comandos:

```yaml
- run: python -m pytest --junitxml .atipspec/tmp/junit.xml
- run: pipx run atipspec==1.0.0 verify --report .atipspec/tmp/junit.xml
  if: always()
```

Execute-o onde a branch não possa mudá-lo, e exija-o nas regras do seu repositório. O que ele precisa de cada relatório está na [referência](reference/cli.md#criteria).

## Regras para todos { #rules }

Coloque-as em `.atipspec/workspace.json` ou, com vários repositórios, no repositório de conhecimento. Ninguém pode mudá-las só na própria máquina: `local.json` não as contém.

```json
{
  "allow_untested": false,
  "rules": [
    {"path": "src/payments/**", "level": "HIGH"},
    {"path": "infra/**", "level": "CRITICAL"}
  ]
}
```

`HIGH` pergunta no final, com os testes; `CRITICAL` pergunta [antes de escrever](decide/approve.md#before), e no final só quando ainda há algo para decidir. O que isso vale com cada cliente está em [limites](limits.md#before).

`allow_untested: false` diz que nenhum trabalho termina sem testes, seja quem for que o aceite. Numa regra, vale só para aquilo a que a regra se aplica. Veja [configuração](reference/configuration.md#atipspecworkspacejson).

## Guardar os registros de que você precisa { #records }

As tarefas, as decisões e as evidências ficam em cada máquina. Se o seu processo precisa delas, copie-as para onde você guarda os registros:

```bash
atipspec tasks --json
atipspec task show TASK_ID --json
atipspec approvals --json
```

Elas dizem o que foi pedido, o que foi verificado, o que uma pessoa aceitou sem verificação e por quê, e que versão fez cada registro. Não provam a identidade: isso cabe ao seu repositório e ao seu pipeline. A forma dessas saídas é [estável dentro de uma versão maior](reference/compatibility.md).

## Ajustes que a sua empresa administra { #managed }

Se a sua empresa só deixa rodar os próprios hooks (`allowManagedHooksOnly` no Claude Code), os do AtipSpec não atuam e o `init` não consegue ver isso. Ele diz `not seen acting yet` (ainda não foram vistos atuando) até o cliente comunicar algo; `atipspec doctor` também o diz. Instalar os hooks para todos a partir dos ajustes administrados não é suportado nesta versão: numa pasta sem AtipSpec, eles recusariam todas as ações.

## Versões

Instale uma só versão para a equipe. Um projeto diz qual delas escreveu os seus arquivos, e o assistente avisa você quando a sua é mais antiga ou mais nova. Veja [atualizar](getting-started/installation.md#atualizar).
