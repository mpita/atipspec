# Configurar

Os padrões servem. Estes são os ajustes que se costuma mudar.

## Perguntas e testes

Acrescente estas chaves a `.atipspec/workspace.json`; não substitua o que o `init` gravou:

```json
{
  "approvals": "risk",
  "tdd": true,
  "allow_untested": true
}
```

`approvals`: `"risk"` (padrão) ou `"all"`. `tdd`: `true` (padrão) ou `false`. `allow_untested`: `true` (padrão), uma pessoa pode aceitar que um trabalho [termine sem testes](quality/tests.md#without), ou `false`, ninguém pode. O assistente não pode editar esse arquivo sozinho. Todas as chaves: [referência de configuração](reference/configuration.md#atipspecworkspacejson).

## Só na sua máquina

`.atipspec/local.json` nunca vai para o Git. Diz onde ficam os seus repositórios e guarda as suas preferências de orçamento, que só podem endurecer os limites da equipe. Não pode mudar `approvals`, `tdd`, `allow_untested` nem as regras.

## Idioma

O assistente responde no seu idioma. Os textos do AtipSpec são em inglês.

## Servidor MCP (opcional)

Tudo funciona sem ele. Para adicionar a um cliente:

```bash
atipspec connect claude --dry-run
atipspec connect claude
```

## Entrega guiada

Para cenários, plano e revisão formal aprovados: `atipspec init --guided`. Veja [entrega guiada](flow/guided.md).
