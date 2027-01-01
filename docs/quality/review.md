# Review and security

A second agent looks at the change before it counts as done.

## How it works

AtipSpec writes a packet with the specification, or your request, what is decided in the project, and the diff. A new agent reads only that file, and reports what goes against a decision even if it works. The assistant records the result:

```text
Packet      .atipspec/tmp/review-892a017a9151.md (3 files)
Next        start a new agent that reads only that file, then record what it says: atipspec review --task 892a017a9151 --passed
Or          atipspec review --task 892a017a9151 --finding "FILE:LINE what fails"
```

## Findings

A finding reopens the work; a later edit needs another review. See [fix a bug](../work/bug.md).

## When AtipSpec requires it

When the task wrote a specification, AtipSpec does not finish it without a review. In a fix or change without one, the skill asks the assistant to review, and nothing blocks if it does not. If your assistant cannot start another agent, it says so and leaves the work paused: open a new chat and ask it to review and finish.

## Security review

<div class="chat">
<p class="you"><b>You</b> Review the security of this too.</p>
<p class="ai"><b>Assistant</b> A second new agent is reading the change for security only.</p>
</div>

A feature that touches access, data, external input or secrets also needs a security review. A short list of signs finds the usual ones (`request.`, `subprocess`, a password in the code); others it misses, and then the assistant has to ask for it. When a change needs your decision, the question says that no security review was recorded, and your yes covers that:

```text
This change has HIGH risk. Do you accept it as it is now?
Open: no security review of this change (authorization) was recorded. To have one first: atipspec review --task 8c4c7ffbff78 --security
Proposed: integrate on notes.py
Covers: ending this task as it is now. A push, a merge or any other action is asked on its own
Risk: HIGH (authorization)
Why: notes.py: 1 access check removed or changed [726ff4aa]
```

After that yes, the summary does not list it as checked:

```text
Accepted by a person without a review  security review
```

## What it does not prove

The assistant says that another agent reviewed. AtipSpec checks which content was reviewed, and whether the assistant started another agent after it prepared the review: not what that agent read. An agent that begins with the whole conversation is no other reader, and in Codex it begins so unless it is told otherwise. If it started none that counts, the review is told as its own (“the assistant reviewed it itself”), you see it in the summary, and it does not stand in for your look at the end of [sensitive code](../decide/approve.md#before). You are never asked to review the code yourself.
