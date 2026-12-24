# Configure

The defaults work. These are the settings people change.

## Questions and tests

Add these keys to `.atipspec/workspace.json`; do not replace what `init` wrote:

```json
{
  "approvals": "risk",
  "tdd": true
}
```

`approvals`: `"risk"` (default) or `"all"`. `tdd`: `true` (default) or `false`. The assistant cannot edit this file alone. All keys: [configuration reference](reference/configuration.md#atipspecworkspacejson).

## Only on your machine

`.atipspec/local.json` is never committed. It says where repositories live for you and holds your budget preferences, which may only make the team's limits stricter. It cannot change `approvals`, `tdd` or rules.

## Language

The assistant answers in your language. AtipSpec's own texts are in English.

## MCP server (optional)

Everything works without it. To add it for one client:

```bash
atipspec connect claude --dry-run
atipspec connect claude
```

## Guided delivery

For approved scenarios, plan and formal review: `atipspec init --guided`. See [guided delivery](flow/guided.md).
