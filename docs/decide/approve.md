# Approve, reject or change the rules

Your answer is recorded with what you approved. It is a record, not a signature.

## Approve in the chat { #chat }

<div class="chat">
<p class="ai"><b>Assistant</b> Priority customers are served first, in order of arrival within each group. Nobody is interrupted. Do we go with this specification?</p>
<p class="you"><b>You</b> Perfect, go ahead.</p>
<p class="ai"><b>Assistant</b> Accepted and saved. I begin.</p>
</div>

What you decide about the work, you say in the chat: a specification, work with risk that is done, to go on without tests first, to end without tests. You run nothing and copy nothing. Your yes counts when all of this is true:

- **You wrote it.** Claude Code writes down who sent each message. The report of another agent, a scheduled message or another session never count.
- **You had just been shown it, whole**, and the message ended with that question. For work with risk, that is what the tests say, what the risk is and what nobody reviewed. If something is missing, AtipSpec sends the assistant back to show it.
- **It is a yes and nothing more:** “yes”, “ok”, “perfect, go ahead”. “Yes, but in blue” is a change, and you are shown it again. Saying nothing is not a yes.
- **You can ask before you answer.** The assistant explains, says again what is done with your yes, and ends with the same question. If you want another thing, you are asked about that one.
- **What you saw is what there is.** If it changed since, you are asked again.

Your words, the date and that exact content are kept. `atipspec approvals` lists them.

### What still asks for permission { #permission }

Deleting, pushing, deploying, secrets, code that was just downloaded, the settings of AtipSpec or of your assistant, and a program that types in your terminal. Your client asks those, in its own window, and a yes in the chat does not answer them.

## Authorize sensitive code before it is written { #before }

They are four decisions, and one never stands for another:

| You decide | When | Where |
| --- | --- | --- |
| what is wanted: the specification | before the code | the chat |
| that some sensitive code is changed | before it is written, if a rule of the project asks for it | the chat |
| that an action runs: push, delete, deploy, secrets, settings | before it runs | the client's prompt, or your terminal. In [Codex](#codex), a push and a deletion in the chat |
| that the result is accepted | at the end, with its tests and its review, when something is still yours to decide | the chat |

A rule with the level `CRITICAL` asks before. `HIGH` lets it be written, and asks at the end. Put them in `.atipspec/workspace.json`:

```json
{"rules": [
  {"factor": "authentication", "level": "CRITICAL"},
  {"factor": "migration", "level": "CRITICAL"},
  {"path": "src/payments/**", "level": "CRITICAL"}
]}
```

<div class="chat">
<p class="ai"><b>Assistant</b> It changes sensitive code: app/login.py (authentication). Whoever fails five times waits a minute. Do you authorize this change?</p>
<p class="you"><b>You</b> Yes.</p>
</div>

- **With a specification it is one answer.** The proposal says which sensitive code it changes, and your yes is kept as two decisions.
- **It covers those files, for that reason, in that task.** Another file, another reason or another task asks again. If another client goes on with the task, it holds. If you send the work back, it holds no longer.
- **You are not asked again at the end, when all of it is checked.** The tests pass, another agent reviewed the code and its security, and what no test proves was looked at by who you chose. The record says that you authorized it before it was written, and never that you accepted the result. You are still asked at the end if something is left to check, if a program wrote that code, if AtipSpec finds a risk by itself (access, a migration, a secret) or if the rule is `HIGH`. That question says what you decide.
- **Nothing else asks.** A colour, a draft, the tests, a local server, `git add` and `git commit` go on.

The assistant writes with its editor, or names each file in its command. If a command does not say what it writes, it does not run: a script is written again with the editor, without asking you; a program that decides by itself what it writes, such as a generator, asks you for permission. That permission holds for that same command while no program or configuration that it may run changes. How sure this is with each client: [limits](../limits.md#before).

## Say no, or ask for a change { #change }

<div class="chat">
<p class="ai"><b>Assistant</b> The migration adds the column <code>email</code>. Do you accept this work as it is now?</p>
<p class="you"><b>You</b> No, call it <code>correo</code>.</p>
</div>

The assistant changes it and shows it to you again. If you no longer want the work, say so: the assistant undoes it, the task closes as discarded, and what you ask next has a task of its own.

## In Codex, and in other versions { #codex }

Codex does not say who wrote a message. AtipSpec takes your yes in the chat when it is in a session of yours, it is not from one of its agents and it answers what you had just been shown. The assistant cannot write to itself from a command: going on with a session with `codex exec` or `claude -p` asks for permission. If it uses a tool that schedules messages, the chat stops counting in that session. It is a record, and not a proof: see [limits](../limits.md).

This also works when Codex gives its permissions to another AI (`approvals_reviewer = "auto_review"`): what you write in the chat is yours.

So in Codex your yes in the chat is for what AtipSpec asks you there: the specification, the result, **the sensitive code that a rule wants authorized before**, **a push**, and **the deletion of files that are each named**. It is recorded as a yes in the chat of Codex, which does not say who writes: not as one of somebody known. If a program wrote "yes" in your session, AtipSpec would take it for yours. What stays the same: it counts only for a question that you were shown whole, only for what that question names, and the assistant can never answer it.

A push is a line that only pushes: `git push`, alone or with a remote and a branch, written with plain names and nothing else. A deletion is of files that the editor deletes, or that a line names one by one and that only deletes them; in a project with rules, such a line is still answered in your terminal. A yes to a deletion is for those files as they were shown, once, whether the assistant deletes them with its editor or with a plain `rm`, and lets nothing else of the same change through. You are not asked again for them when the work ends. If you write a no before they go, that yes no longer counts. Where Codex asks you itself ("Ask for approval"), nothing changes: it still does. Any other action is still answered where it is known that it is you: a push that rewrites or deletes what is there, a merge, a line that deletes what it does not name, a deploy, your settings:

- **Yes**: run the `atipspec approve` that it shows in another terminal window. Inside Codex, a command that you type is the assistant's, and it is refused.
- **No**: say it in the chat, and the assistant goes on without it.

That terminal takes every other yes too, if you prefer it. What the chat did not show you whole, it shows first.

To answer inside Codex, choose "Ask for approval" in its permissions. Before you are asked to delete a file that others need, the assistant is told to change it without deleting it.

If your client does not say who writes, as an earlier Claude Code, a yes in the chat is not recorded: the client asks you itself, once, with the whole question.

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

`atipspec approve` takes your yes for what you have read. What the chat did not show you whole, it shows first, with any sensitive code that the same yes authorizes; run it again to say yes. What it answers names that code.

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

Say “no tests first this time”. The assistant asks you in the chat, and your yes counts for that task. Each criterion still needs a passing test. To turn it off for everyone, see [configure](../configure.md).

If your client does not say who writes, or in a terminal:

```bash
atipspec approve --no-tdd 88bc8b530700
```

## Accept work without tests { #no-tests }

When nothing can test a change, say why it can end anyway. The assistant tells you what was not tested and asks you in the chat; your reason is kept with your yes. See [end without tests](../quality/tests.md#without).

## A rejection stands

A rejected task stays stopped until you reopen or cancel it. Finishing, resuming or a later call does not lift it. Full list of options: [CLI reference](../reference/cli.md#atipspec-task).
