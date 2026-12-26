# Approve, reject or change the rules

Your answer is recorded with what you approved. It is a record, not a signature.

## Approve in the chat { #chat }

<div class="chat">
<p class="ai"><b>Assistant</b> This change removes a permission check, so I need your decision. Do you want it?</p>
<p class="you"><b>You</b> Yes, approve it.</p>
</div>

Say you agree. The assistant runs exactly one command, alone, and your client asks you; only your answer to that prompt counts. Claude Code shows its first ten lines or so, which say how many criteria are new, changed or removed and begin with them, and `atipspec task show` has it whole; Codex shows it as a message and then asks about the command.

```bash
atipspec approve 8c4c7ffbff78
```

If you answer with anything else, nothing is approved and the work goes on: a push or a deletion is asked again if it is tried. The question of a specification, or of work with risk, stays until you decide or ask for a change.

## Say no, or ask for a change { #change }

<div class="chat">
<p class="ai"><b>Assistant</b> The migration adds the column <code>email</code>. Do you accept it as it is?</p>
<p class="you"><b>You</b> No, call it <code>correo</code>.</p>
</div>

The assistant changes it and the question goes away. That is never a yes: at the end you are asked again, about what there is then. If you no longer want the work, say so: the assistant undoes it, the task closes as discarded, and what you ask next has a task of its own.

## In Codex, only when you answer { #codex }

Codex can give its questions to another AI (“Approve for me”, `approvals_reviewer = "auto_review"`). AtipSpec does not take that yes as yours: approve in your terminal, or choose “Ask for approval” in Codex. It does the same when it cannot tell who answers.

## Decide from your terminal { #terminal }

Use this to reject, ask for changes, redirect or change the scope, or when the client cannot ask. A terminal opened by an assistant does not count:

```bash
atipspec tasks
atipspec task show
atipspec approve
atipspec task changes TASK_ID --note "Use a feature flag"
atipspec task reject TASK_ID --note "Not this sprint"
```

```text
AtipSpec: error: Refused inside an agent session (started by claude). Decide from your own terminal.
```

## Ask to approve everything { #all }

By default AtipSpec asks only when there is risk. To be asked on every task, say so, or add the key to `.atipspec/workspace.json`; do not replace the file (the assistant cannot edit it alone):

```json
{"approvals": "all"}
```

```text
This project asks before every change. Do you allow it?
Proposed: edit on README.md
Covers: this whole task, except what needs its own decision
Risk: LOW
```

## Skip the tests-first rule { #no-tdd }

Say “no tests first this time”. The assistant asks for it and your client asks you. Each criterion still needs a passing test. To turn it off for everyone, see [configure](../configure.md).

```bash
atipspec approve --no-tdd 88bc8b530700
```

```text
Do you agree to go on in this task without tests that fail first (each criterion still needs one that passes)?
```

## Accept work without tests { #no-tests }

When nothing can test a change, say why it can end anyway. The assistant asks for it with your reason and your client asks you. See [end without tests](../quality/tests.md#without).

```bash
atipspec approve --no-tests "WHY" 88bc8b530700
```

## A rejection stands

A rejected task stays stopped until you reopen or cancel it. Finishing, resuming or a later call does not lift it. Full list of options: [CLI reference](../reference/cli.md#atipspec-task).
