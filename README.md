# AtipSpec

Talk to your coding assistant; AtipSpec records what you agreed, asks before risky actions and checks the tests.

**Current version: 1.0.0rc1.** It is a release candidate. See the [release history](CHANGELOG.md).

It runs beside Claude Code and Codex, on your machine. It calls no model and needs no API key.
Python 3.11+ and Git, no third-party runtime dependencies, MIT licensed.

**Documentation** in [English](https://mpita.github.io/atipspec/), [Spanish](https://mpita.github.io/atipspec/es/) and [Portuguese](https://mpita.github.io/atipspec/pt/).

## Start

Daily work needs Claude Code 2.1.295+ or Codex 0.173.0+ on Linux or macOS.

```sh
uv tool install atipspec==1.0.0rc1
```

It is a release candidate on [PyPI](https://pypi.org/project/atipspec/): without the number you get 0.3.1, which has no daily work.

Then, at the root of your project:

```sh
atipspec init
```

Trust the folder and its hooks when your assistant asks, and say what you want to change.
[Install](docs/getting-started/installation.md) · [First change](docs/getting-started/quick-start.md) ·
[First feature](docs/getting-started/first-feature.md)

## What happens

- A small change or a bug fix needs no decision from you.
- A feature is one short specification that you agree before the code.
- A command it recognises that deletes, deploys, pushes or runs downloaded code asks you first. A changed access check is decided before the change is closed. It does not see what a script hides.
- Each new criterion needs a test seen failing and then passing, and another agent reviews the change.
- Code with risk needs tests as well as your yes. If there are none, only you can accept it, and it is never recorded as tested.
- Stop in one assistant and continue in the other: all you asked for goes with it.
- Your pipeline can check the agreed criteria with its own test results.

See [what you are asked](docs/decide/questions.md) and watch the work with `atipspec monitor --web --open`
([dashboard](docs/dashboard.md)).

**It is not a security boundary.** Read [what it does not guarantee](docs/limits.md) and
[privacy](docs/privacy.md).

## Advanced

- **Guided delivery:** approved scenarios, a plan, formal review and a merge gate, with
  `atipspec init --guided`. See [guided delivery](docs/flow/guided.md) and [teams](docs/teams.md).
- **MCP server:** optional; everything works without it. `atipspec connect claude` adds it.
- **Reference:** [CLI](docs/reference/cli.md), [files](docs/reference/files.md),
  [configuration](docs/reference/configuration.md), [compatibility](docs/reference/compatibility.md).
  `atipspec help --all` lists every command.
- **Companies:** [who answers for what](docs/company.md), and the check for your pipeline.

## Verify this checkout

```sh
python -m unittest discover -s tests -t . -v
python scripts/smoke_test.py             # exercises a non-editable installed CLI
```
