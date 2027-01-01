# Se algo falhar

Procure a mensagem que você vê. O AtipSpec costuma dizer o próximo passo.

## `init` não colocou hooks em nenhum assistente { #no-hooks }

O seu cliente é mais antigo que o suportado, não existe ou roda no Windows:

```text
Only the AtipSpec workspace was prepared in /home/ana/notes: no assistant got its hooks.
  Claude Code: no hooks, nothing written for it. needs 2.1.295 or newer on Linux or macOS, found 2.0.0: update it, then run `atipspec init` again
  Codex: no hooks, nothing written for it. needs 0.173.0 or newer on Linux or macOS, found 0.100.0: update it, then run `atipspec init` again
```

```text
Only the AtipSpec workspace was prepared in /home/ana/notes: no assistant got its hooks.
No Claude Code or Codex on PATH. Install one, then run `atipspec init` again.
```

Atualize ou instale e execute `atipspec init` de novo.

## Nada é registrado

Se você pediu uma mudança e `atipspec tasks` vem vazio, o cliente não carregou os hooks. Confie na pasta e nos hooks, reinicie a sessão e abra-a na pasta onde executou `init`. Confira se o cliente acha `atipspec` no `PATH`. Depois:

```bash
atipspec doctor
```

`doctor` confere esta máquina; não confirma que o cliente carregou algo.

## Não termina

Leia as linhas sob `Failures`:

```text
failed  task 892a017a9151  risk MODERATE  stage review
Failures (1)
  - Nobody reviewed this change: atipspec review --task 892a017a9151
Checked  criterion x2, JUnit
```

```text
  - AC-001, AC-002: its test was not seen failing before. Run it without the code (what compiles is enough) and with it, or a person agrees: atipspec approve --no-tdd 937151ba4408
```

Isso o assistente resolve. Se a linha disser que uma pessoa decide, decida no chat ou com `atipspec approve`.

## «Escreva-os com o editor» { #editor }

Uma regra do projeto pergunta a você antes de escrever certo código, e esse comando não dizia quais arquivos escreve. O assistente faz com o editor dele, e só se pergunta a você se algum é sensível. Veja [autorizar código sensível](decide/approve.md#before).

## Mudanças que ninguém explica

Com a tarefa aberta, um arquivo foi apagado, ou mudou um que precisa de uma pessoa pelo que é (acesso, infraestrutura, instruções de um cliente), e nenhuma chamada do assistente fez isso:

```text
  - Changed while this task was open, and nothing shows who changed them (1): file:root:tests/test_search.py (deleted). Revert them, or a person confirms that they…
```

Reverta ou confirme que não faz parte da tarefa. `taken out of Git` diz que o arquivo continua no disco e que agora o Git o ignora.

O resto que você ou um programa mudar enquanto isso não pergunta nada: `atipspec task show` o nomeia como `Author unknown`. Se enfraquece um teste, isso é perguntado.

## A branch mudou

O assistente ainda lê, mas não edita:

```text
stale-reference: the branch changed, or a repository this task relies on, and its work belongs to what there was before. Reading still works. To go on here, the person reviews the change and runs this in their terminal: atipspec resume 0223e77e3dfd --reconcile --session s1 --client claude
```

Revise a mudança e execute essa linha no seu terminal.

## A tarefa está pausada

```text
Task 4b9fcbd637b749fa8dde6e4c34dd3027 is checkpointed. Before editing: atipspec resume 4b9fcbd637b7
```

Diga “continue” ao assistente. Veja [parar e retomar](work/resume.md).

Algo de que ela depende mudou durante a pausa. O assistente olha e executa essa linha:

```text
AtipSpec: error: Stale checkpoint: since the pause this changed: file:root:README.md. Look at it (git log, git diff). If the work still holds: atipspec resume 4b9fcbd637b7 --reconcile
```

## “Refused inside an agent session”

```text
AtipSpec: error: Refused inside an agent session (started by claude). Decide from your own terminal.
```

Você tentou registrar uma decisão num terminal aberto por um assistente. Use o seu próprio terminal.

## Nenhuma tarefa, ou várias

```text
AtipSpec: error: No open task: nothing to finish. Closed ones: atipspec tasks
```

```bash
atipspec tasks
atipspec task show TASK_ID
```

## O AtipSpec está lendo o projeto { #no-index }

```text
AtipSpec is reading this project (4120 files to go), and goes on each time you call it. Repeat the same action.
```

É um projeto muito grande, recém-clonado ou depois de uma atualização que lê os arquivos de outra forma. Ler funciona; as mudanças esperam. Você não precisa fazer nada: o assistente repete a ação, e a cada vez há menos para ler. `atipspec init` lê tudo de uma vez.

## Algo é de uma versão posterior { #later }

```text
AtipSpec: error: .atipspec/workspace.json: The setting future is not known here: it may be of a later AtipSpec than this one (1.0.0). If a teammate uses it, update yours: uv tool install --upgrade atipspec. If not, correct it. Nothing runs until then
```

Atualize o programa. Veja [compatibilidade](reference/compatibility.md).

## O arquivo das tarefas está danificado { #damaged }

```text
AtipSpec: error: Damaged operational state (.atipspec/state.db). It is never rebuilt automatically. A person sees the copies there are, and puts one back, with: atipspec workspace restore
```

Ponha de volta a cópia mais recente, no seu terminal. O arquivo danificado é posto de lado, não apagado. Veja [as suas tarefas quando o programa muda](reference/compatibility.md#copies).

## O projeto tem instruções de uma versão anterior { #outdated }

O assistente avisa uma vez em cada sessão, depois que você atualiza o programa. Diga sim, ou execute `atipspec init`. Isso mantém o que você escreveu e o que você editou.

## Um arquivo que não pode ser analisado

Um exemplo quebrado, um arquivo gerado de mais de 1 MB ou uma sintaxe nova só param a tarefa que o muda:

```text
  - AtipSpec cannot read what this work changed, so nothing in it was checked: file:root:static/vendor.js (content 3f1c2a9b8d10): too large for static analysis. Correct it, or a person accepts it as it is
```

Corrija, ou aceite no chat.

## Um conflito do Git em uma especificação { #conflict }

Depois de um merge que ninguém resolveu, ou com o mesmo requisito escrito duas vezes, `atipspec index` diz o arquivo e o que há de errado nele:

```text
  ! file:root:.atipspec/specs/notes.md: unresolved Git conflict, line 17
  ! file:root:.atipspec/specs/notes.md: REQ-001 is written twice
```

Resolva à mão ou peça ao assistente: ele pode editar esse arquivo. Se isso muda o que você tinha aceitado, ele mostra e faz o commit depois do seu sim. Até lá continua valendo o que você tinha aceitado, e o que ele escreveu é uma proposta, também se você cancelar essa tarefa ou continuar com o outro cliente. Em um rebase que fica com a outra parte, só diz o que fica de fora. O resto do projeto continua. Até lá essa especificação não pode ser acordada nem verificada, e enquanto o Git tiver o merge pela metade nenhuma tarefa termina: depois de corrigir, faça `git add`. Marcas dentro de um bloco de código que já estejam em um commit são tomadas por um exemplo. Se cada lado adicionou um requisito, mantenha os dois com identificadores diferentes.

## Não é possível ler as regras ou a configuração { #rules }

Um arquivo de `.atipspec/memory/` quebrado, em conflito ou sem permissão mantém as últimas regras que deu: as do índice ou, se ele não as tem, as dos seus últimos 20 commits. Se não estão em nenhum dos dois (um clone de um só commit, um arquivo renomeado, uma pasta sem Git), o AtipSpec pergunta a você sobre cada mudança e diz qual é o arquivo. Um `workspace.json` ou `local.json` quebrado para tudo, de propósito:

```text
Why: .atipspec/memory/pay.json: parse error: ... Its rules are not known: until it is corrected, a person decides on every change
AtipSpec: .atipspec/workspace.json: unresolved Git conflict, line 14. A person corrects it by hand: nothing runs until then
```

Corrija esse arquivo à mão. Até lá nenhuma tarefa termina. Um arquivo novo que nunca teve uma regra não pergunta nada.

## Índice danificado

O índice é dado derivado. Reconstruir mantém tarefas e aprovações.

```bash
atipspec index --rebuild
```

## Recomeçar com um cliente

```bash
atipspec disconnect claude
atipspec init
```
