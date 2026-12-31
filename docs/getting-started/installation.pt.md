# Instalar uma vez

Você instala o programa uma vez por máquina e prepara cada projeto uma vez. Depois é só conversar.

## O que você precisa

- Python 3.11 ou mais novo, Git e [uv](https://docs.astral.sh/uv/) (ou pip num ambiente virtual).
- Claude Code 2.1.295 ou mais novo, ou Codex 0.173.0 ou mais novo.
- Um executor de testes que saiba escrever um relatório JUnit, como pytest ([por quê](../quality/tests.md)).
- Linux ou macOS. No Windows os assistentes não recebem hooks, então o trabalho diário não está disponível.

## Instalar o programa

A partir do [PyPI](https://pypi.org/project/atipspec/1.0.0rc2/):

```bash
uv tool install atipspec==1.0.0rc2
atipspec --version
```

É uma versão candidata, então peça-a pelo número. Sem o número você recebe a 0.3.1, a última estável, que não inclui o trabalho diário.

Se os seus contratos são arquivos OpenAPI em YAML, adicione o extra que os lê. Para JSON não é preciso nada:

```bash
uv tool install "atipspec[openapi]==1.0.0rc2"
```

`uv tool install` coloca `atipspec` no seu `PATH`. Os hooks do assistente executam o comando por esse nome, então o cliente precisa enxergá-lo. Se o seu terminal não o encontrar, execute `uv tool update-shell` e abra um novo. Se preferir um ambiente virtual, instale com `python -m pip install atipspec==1.0.0rc2` e ative-o antes de abrir o cliente.

## Preparar um projeto

Execute na raiz do seu projeto:

```bash
atipspec init
```

```text
AtipSpec is ready in /home/ana/notes.
  Claude Code: hooks (not seen acting yet), instructions (CLAUDE.md), skill
  Codex: hooks (not seen acting yet), instructions (AGENTS.md), skill
First time: trust this folder and its hooks when your assistant asks. Restart a session that was already open.
Next: open your assistant here and say what you want to change.
```

Não pergunta nada. Acrescenta hooks (comandos que o assistente executa antes e depois de cada ação), um bloco curto em `CLAUDE.md` / `AGENTS.md` e uma skill; nunca substitui os seus arquivos. Repetir não muda nada. [O que ele grava](../clients.md#trabalho-diario).

Um projeto que só conservou `.atipspec/specs/` é preparado como qualquer outro, e as suas especificações ficam como estão. Na primeira vez, `init` diz numa linha quantas não nomeiam nenhum código nem teste que ainda exista.

## Confiar nos hooks { #trust }

Na primeira vez, o assistente pede que você confie na pasta e nos hooks. Diga sim e reinicie uma sessão que já estava aberta. Abra o assistente na pasta onde executou `init`.

!!! note "Se você usa o Codex"

    No chat você responde o que decide sobre o trabalho, um push simples e a exclusão de arquivos nomeados um a um. O Codex não consegue perguntar sobre nenhuma outra ação: o AtipSpec a recusa e você a aprova no seu terminal com `atipspec approve ID`. Veja [no Codex](../decide/approve.md#codex).

`init` só diz `ready` quando não conhece nada que desligue os hooks. Ele não vê se você confiou neles, nem se [a sua empresa](../company.md#managed) os desliga, por isso acrescenta `not seen acting yet` (ainda não foram vistos atuando) até o seu assistente responder pela primeira vez. Se `atipspec tasks` vier vazio depois de uma mudança pequena, veja [Se algo falhar](../troubleshooting.md#no-hooks).

## Atualizar

Instale a versão nova da mesma forma, com o número:

```bash
uv tool install --force atipspec==1.0.0rc2
```

Os seus projetos continuam funcionando. Se um deles tem instruções da versão anterior, o seu assistente avisa uma vez e pergunta: diga sim, ou execute `atipspec init` ali. Isso mantém o que você escreveu e o que você editou, e dá o mesmo resultado em todos os clones. O que cada versão mantém está em [compatibilidade](../reference/compatibility.md).

## Remover

`atipspec disconnect claude` ou `atipspec disconnect codex` remove o que o AtipSpec gravou e mantém o que você acrescentou ou editou.

## Opcional: entrega guiada { #guided }

Um modo avançado com cenários, plano e revisão formal aprovados, com uma skill por fase. A maior parte do trabalho não precisa disso. Veja [entrega guiada](../flow/guided.md). O banner da instalação mostra a versão:

```bash
atipspec init --guided
```

```text
  spec-driven delivery with a deterministic gate · v1.0.0rc2
```

Ele pergunta o nome do projeto, o idioma dos documentos e os seus clientes.
