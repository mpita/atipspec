# Privacy

AtipSpec runs on your machine. It has no service of its own, calls no model and needs no API key.

## What stays local

Tasks, the requests you typed, approvals, checkpoints and evidence live under `.atipspec/`, in files that Git ignores and only you can read. Each request is kept whole, up to 12,000 characters, so that nothing you asked for is lost when another session or assistant goes on. Common secrets in it are redacted first. Do not rely on that for every secret: a password written in a sentence (`the password is …`) is not recognised, it is stored with your request and reaches whoever resumes the task. Do not type it in the chat.

Your clients keep each session in a file of their own, and AtipSpec reads a little of it, on your machine. In Claude Code, who sent each of the last messages, to know that a yes is yours. In Codex, whether the session is that of a person and who answers its questions. It keeps nothing of that file. When a response ends, its client sends the last message to the hook: AtipSpec looks at whether it showed you what you decide and at how it ends, and does not keep it.

When you decide, the words of your answer are kept with the decision. The pictures and reports that show [what no test proves](quality/tests.md#kept) are copied there too, for 90 days.

## What you commit

Specifications, team settings and knowledge in `.atipspec/` are meant for Git. Check them like any other file. See [files](reference/files.md).

## What leaves your machine

AtipSpec sends nothing. Your assistant sends what it reads to its provider, under that provider's terms. AtipSpec does not change that.

## Dashboard

It listens only on 127.0.0.1 and asks for the token it prints.

## This website

No analytics and no cookies of its own. Pages with diagrams load the drawing library, Mermaid, from unpkg.com, and the header reads the repository's public counters from GitHub.
