# Install once

You install the program once per machine and set up each project once. After that you only talk.

## What you need

- Python 3.11 or newer, Git, and [uv](https://docs.astral.sh/uv/) (or pip in a virtual environment).
- Claude Code 2.1.295 or newer, or Codex 0.173.0 or newer.
- A test runner that can write a JUnit report, such as pytest ([why](../quality/tests.md)).
- Linux or macOS. On Windows the assistants get no hooks, so daily work is not available.

## Install the program

From [PyPI](https://pypi.org/project/atipspec/1.0.0rc2/):

```bash
uv tool install atipspec==1.0.0rc2
atipspec --version
```

It is a release candidate, so ask for it by its number. Without the number you get 0.3.1, the last stable version, which has no daily work.

If your contracts are OpenAPI files in YAML, add the extra that reads them. JSON needs nothing:

```bash
uv tool install "atipspec[openapi]==1.0.0rc2"
```

`uv tool install` puts `atipspec` on your `PATH`. The assistant's hooks run the command by that name, so the client must see it. If your shell does not find it, run `uv tool update-shell` and open a new terminal. If you prefer a virtual environment, install with `python -m pip install atipspec==1.0.0rc2` and activate it before you start the client.

## Set up a project

Run this at the root of your project:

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

It asks nothing. It adds hooks (commands your assistant runs before and after each action), a short block in `CLAUDE.md` / `AGENTS.md` and one skill; it never replaces your files. Running it again changes nothing. [What it writes](../clients.md#daily-work).

A project that only kept `.atipspec/specs/` is set up as usual, and its specifications stay as they are. The first time, `init` says in one line how many of them name no code or test that is still there.

## Trust the hooks { #trust }

The first time, your assistant asks you to trust the folder and its hooks. Say yes, and restart a session that was already open. Open the assistant in the folder where you ran `init`.

!!! note "If you use Codex"

    You answer in the chat what you decide about the work, a plain push and the deletion of files that are each named. Codex cannot ask about any other action: AtipSpec refuses it, and you approve it in your terminal with `atipspec approve ID`. See [in Codex](../decide/approve.md#codex).

`init` prints `ready` only when it knows of nothing that turns the hooks off. It cannot see whether you trusted them, or whether [your company](../company.md#managed) turns them off, so it adds `not seen acting yet` until your assistant answers for the first time. If `atipspec tasks` is empty after a small change, see [If something fails](../troubleshooting.md#no-hooks).

## Update

Install the new version the same way, with its number:

```bash
uv tool install --force atipspec==1.0.0rc2
```

Your projects go on working. If one has instructions of the earlier version, your assistant tells you once and asks: say yes, or run `atipspec init` there. It keeps what you wrote and what you edited, and gives the same result in every clone. What each version keeps is in [compatibility](../reference/compatibility.md).

## Remove

`atipspec disconnect claude` or `atipspec disconnect codex` removes what AtipSpec wrote and keeps what you added or edited.

## Optional: guided delivery { #guided }

An advanced mode with approved scenarios, plan and formal review, with one skill per phase. Most work does not need it. See [guided delivery](../flow/guided.md). The banner of its setup shows the version:

```bash
atipspec init --guided
```

```text
  spec-driven delivery with a deterministic gate · v1.0.0rc2
```

It asks for the project name, the language of the documents and your clients.
