---
hide:
  - navigation
  - toc
---

<div class="hero" markdown>

# Talk to your coding assistant

<p class="lead">AtipSpec asks for your yes on risky steps and does not call a feature done without tests and review. It runs beside Claude Code and Codex, on your machine, and calls no model of its own.</p>

[Get started](getting-started/installation.md){ .md-button .md-button--primary }
[What it does not guarantee](limits.md){ .md-button }

</div>

<div class="chat">
<p class="you"><b>You</b> Let people search their notes.</p>
<p class="ai"><b>Assistant</b> I wrote a one-page specification. Read it before I write code.</p>
<p class="tool"><b>AtipSpec asks</b> Agree the specification before the code? + a search returns the notes that contain the text; + an empty search returns nothing; out of scope: spelling mistakes.</p>
<p class="you"><b>You</b> Yes.</p>
<p class="ai"><b>Assistant</b> Done. The tests failed first and pass now, and another agent reviewed the change.</p>
</div>

<p class="chat-note">Shortened example. AtipSpec's real question is longer; your assistant words its own sentences.</p>

## What changes for you

<div class="grid cards" markdown>

- **Small changes just happen**

    A text fix or a rename needs no question and no specification.

- **A feature is agreed once**

    You read one short page before any code is written, and say yes.

- **Risk stops and asks**

    Deleting, pushing or deploying with a command it recognises asks you first. Weakening an access check is decided before the change is closed. It does not see what a script hides.

- **Work survives the chat**

    Pause, close the session, or continue in the other assistant.

</div>

## A feature, start to end

```mermaid
flowchart TD
    A([You ask]) --> B[Specification]
    B -->|you agree| C[Test first, then code]
    C --> D[Review by another agent]
    D --> E([Done])
```

You ask and agree the specification; then come the test, the code, another agent's review and the end.

Next: [install it once](getting-started/installation.md), then [make a first change](getting-started/quick-start.md).
