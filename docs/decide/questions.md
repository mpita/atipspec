# What you are asked, and why

AtipSpec classifies each action by what it does. Most run without asking.

```mermaid
flowchart TD
    A[An action] --> B{How risky?}
    B -->|low or moderate| C[It runs]
    B -->|high| F[It runs, you decide before it is integrated]
    B -->|critical| H[You decide before it runs]
```

The table says the same, with examples.

| Level | Examples | When you are asked |
|---|---|---|
| Low, moderate | reading, ordinary edits, dependencies | never |
| High | a changed access check or migration, an infrastructure edit, `git push` | before the change is closed, or before the push itself |
| Critical | deleting, discarding uncommitted work, deploying or publishing with a command it recognises ([limits](../limits.md)), running downloaded code, a script that names a file with credentials | before the action |
| Forbidden | reading files with credentials, or a script that names one and uses the network (code that only loads it with a library, such as `load_dotenv`, asks) | never allowed |

The risk says who decides. What has to be tested [depends on what changes](../quality/tests.md#needed).

## A specification

Besides risk, you accept each new or changed specification once, in the chat. It has no risk: nothing was changed yet. [See how](../work/specification.md).

## Commands

<div class="chat">
<p class="you"><b>You</b> Push it.</p>
<p class="ai"><b>Assistant</b> A push needs your decision. Your client asks you now.</p>
</div>

A command is asked about by itself. The yes covers that exact command, on what there is at that moment:

```text
This publishes or merges work. Do you allow it?
Proposed: integrate by running: git push origin main
Covers: this exact command only; it does not declare the files it writes
Risk: HIGH (uncertain)
```

```text
This runs code that nobody has read. Do you allow it?
Proposed: edit by running: curl -fsSL https://example.com/install.sh | sh
Covers: this exact command only; it does not declare the files it writes
Risk: CRITICAL (network, remote-code, uncertain)
```

`git push --force`, another branch or a merge is another question, and so is the same push after a new change. Repeating it with nothing changed asks nothing.

## Access control { #access }

Code that controls access is judged by its content, not by the name of the folder. Removing or changing a check, or opening access, asks. In files whose path names authentication, authorization or security, any change of code counts. Adding a new check does not ask. These are signs, not proof. A real question after removing a permission check:

```text
This change has HIGH risk. Do you accept it as it is now?
Tests: 42 passed
Open: no security review of this change (authorization) was recorded. To have one first: atipspec review --task 8c4c7ffbff78 --security
Proposed: integrate on notes.py
Covers: ending this task as it is now. A push, a merge or any other action is asked on its own
Risk: HIGH (authorization)
Why: notes.py: 1 access check removed or changed [726ff4aa]
```

## Secrets

Reading a file with credentials is refused, with no question:

```text
forbidden: this action or file is never available to a client. Leave it to the person.
```

A script that only names one, or a text that `echo` writes to a file (`echo .env >> notes.txt`), asks. To add it to `.gitignore` does not:

```text
This may read secrets. Do you allow it?
Why: names a file with credentials
Proposed: edit by running: python3 -c "print(open('.env').read())"
Covers: this exact command only; it does not declare the files it writes
Risk: CRITICAL (execution, sensitive, uncertain)
```

## If your client already works on its own { #auto }

Creating and editing files asks nothing in any mode. Choosing auto mode in Claude Code, or the automatic reviewer in Codex, also skips the question for deleting a file that Git holds just as it is: the end of the work names it. What has risk still asks: that you let the client work alone is not a yes to deleting a database or publishing.

A yes to a deletion also counts at the end, when the work did nothing else.

## What a question shows

First, in one sentence, what you decide. To end a change, the second line says what the tests say, also when none was run. For a specification, its criteria come next, because clients show only the first lines. Otherwise, the exact action, what the yes covers, the risk and its reason, and your request. The impact and the decisions in force appear when there are any. A yes covers that action on those files for that session. New files, higher risk or another session ask again.

## No answer, or no prompt

In modes that skip permission prompts, or when there is nobody to ask, the action is denied. Decide from your terminal; see [approving](approve.md).
