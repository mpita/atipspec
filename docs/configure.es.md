# Configurar

Los valores por defecto sirven. Estos son los ajustes que se suelen cambiar.

## Preguntas y pruebas

Añade estas claves a `.atipspec/workspace.json`; no sustituyas lo que escribió `init`:

```json
{
  "approvals": "risk",
  "tdd": true
}
```

`approvals`: `"risk"` (por defecto) o `"all"`. `tdd`: `true` (por defecto) o `false`. El asistente no puede editar este archivo por su cuenta. Todas las claves: [referencia de configuración](reference/configuration.md#atipspecworkspacejson).

## Solo en tu máquina

`.atipspec/local.json` nunca se sube a Git. Dice dónde están tus repositorios y guarda tus preferencias de presupuesto, que solo pueden endurecer los límites del equipo. No puede cambiar `approvals`, `tdd` ni las reglas.

## Idioma

El asistente contesta en tu idioma. Los textos de AtipSpec están en inglés.

## Servidor MCP (opcional)

Todo funciona sin él. Para añadirlo a un cliente:

```bash
atipspec connect claude --dry-run
atipspec connect claude
```

## Entrega guiada

Para escenarios, plan y revisión formal aprobados: `atipspec init --guided`. Ver [entrega guiada](flow/guided.md).
