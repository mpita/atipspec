# Release history

## 1.0.1 — It does not forget, and it does not make up a yes

Corrections of 1.0.0, found by using it on copies of real projects. No new command, option or file, and nothing to learn. Teammates with 1.0.0 go on as they are, with one exception: when the rules in force no longer fit whole (some 30 of two hundred characters), 1.0.0 still refuses
their edits, and whoever has 1.0.1 is no longer stopped before that. Update them too.

**To update:** install it. There is nothing to run in your projects; each one is read again once, by itself.

What your assistant is told:

- **After a long conversation is compacted, the rules of the project are told again**, with the open work: what was asked, what was agreed, what changed and the next step. Until now they were taken as told, once for
  the whole session, and of the open work only its name and how to go on with it came back.
- **What was decided about a request arrives also when there is work open**, and also when the request begins with a greeting: only its first line was read, and only without work open.
- **Common words no longer bring everything.** “Make the button blue” announced decisions that had nothing to do with a button. In a set of 72 invented requests over 48 records, what arrives is about half of the text and of the noise, and it finds 49% of
  what matters where 1.0.0 found 38% (in Portuguese, about the same as before). It still looks for words: a request in another language than the record may not find it.
- **A session is no longer told a draft that nobody accepted as if it was the specification.** Another session received it as agreed. Now it is told as a proposal, with what is accepted beside it when the request is about that too, and `atipspec search`
  says what is only in a draft. `atipspec impact`, `atipspec graph` and the dashboard label draft content as proposed. A decision keeps its recorded acceptance when unrelated contract text changes.
- **“Approved by a person” is only said when somebody did.** A page that the assistant wrote alone in `.atipspec/decisions/` was announced to the next session as a decision that only a person could change.
- **Many rules no longer stop the work.** With 60 of ordinary length none arrived and every edit was refused. Now each one is told by how it begins, those that do not fit are counted, and the work goes on. When the repository that has them is not whole here, as in a sparse checkout, nothing is edited, as before, and a yes in the window of Claude Code no longer lets through a file that you guard or a deletion.
- **`atipspec workspace remember` no longer changes a rule in force without asking you.** Run by the assistant, it rewrote, retired or replaced a constraint, and you were asked only when it was already changed. Now it is told to use its editor, and you are
  asked before. A script that does not say what it writes is still seen only when it ends.
- **A specification is not committed before you accept it.** When a command wrote one and committed it at once you were asked, but until you answered it counted as the accepted one, as if Git had brought it, and it stayed there if you said no. Now that
  command does not run, and your assistant is told to do it in two: what you have to accept waits as a draft. When your assistant resolves a conflict of Git in one and that changes what you had accepted, you are asked, also when it did it in the line of the merge, and it commits after your yes. Until then what you had accepted is what counts, and what it wrote is told as a proposal, in the context, the graph, the dashboard and `atipspec verify`. To cancel that task, or to go on with the other client, is no yes: whoever goes to commit it asks you. It never commits one with the marks of a conflict. And a page that Git merges well while another file has a conflict stays merged: it went to the draft, and the merge commit left out what your teammate had written.
- **What you accept is saved also when a teammate changed the same specification.** With a work open and their change already pulled, your yes to the next draft was told as accepted, but the page stayed as it was until `atipspec finish`, and a commit before that
  went without it. You were also told as new, or as gone, what your teammate had in force. Now you are shown what the draft changes, and your yes changes the page.
- **What a rule forbids, no program does with a yes.** With a rule that forbids a change, a program that does not say what it writes was asked about, and a yes let it write there too. Now it does not run. And new code about who gets in, in a file that said
  nothing of it, goes through the editor of the assistant, as it did where there was some already: a command does not show it before. In tests, builds and servers with a usual name nothing changes.
- **Whoever reviews a change knows what is decided**, and reports what goes against it even if it works.

What it checks and shows:

- **`atipspec verify` judges what was accepted, and never a draft.** On the machine of whoever wrote it, a draft that took out a criterion nobody had proved turned its answer from 2 to 0. In a pipeline there are no drafts, so nothing changes there.
- **What the assistant says that it saw is kept for the criterion that it names, and for no other.** With two specifications in one work, a note about `AC-001` was written on the `AC-001` of both, and one about `AC-SHOP-001` on every criterion that a person
  checks. If two pages have it and the note does not say which, nothing is kept and the answer says how to say it.
- **A work ends when its note is only about its own criteria.** `atipspec finish --checked` was refused when the same change made old what somebody had looked at in another page.
- **A requirement such as `REQ-SHOP-002` that a draft leaves out is told**, as `REQ-002` was.
- **`atipspec verify` says why it is partial.** With an OpenAPI document in YAML and without PyYAML it ended with 2, and the reason was only in `--json`. The exit codes are the same.
- **The settings of a guided project are no contract.** `.atipspec/config.yaml` was read as an OpenAPI document, and `atipspec verify` ended with 2.
- **A title about tokens or passwords is no secret.** `atipspec search` printed the decision “Sessions not tokens” as “Sessions not [redacted]”. A value written beside its name (`password: ...`) is still hidden. Under a title that names a secret, what follows is
  hidden only if it is one word or its first word has a digit: write no secret in a decision.
- **The Knowledge explorer no longer leaves out what was agreed.** It drew the first 40 things by their ID, so requirements, decisions and even the entity that you had chosen went. Now files and symbols are left out before knowledge, and it says how many of how many it draws.
- **A link that somebody declared is drawn as confirmed.** What a specification or a decision declares about code, tests and other pages was dashed, as if it had been guessed. Solid is confirmed, dashed is inferred and dotted is unknown.
- **`atipspec graph ID --relation implements` finds the code that a specification names**, and an entity that is only proposed is no longer called an unresolved reference.
- **`atipspec status --json` counts what was asked**: under `usage.context`, the decisions that were requested, resolved and denied, how long AtipSpec took to ask, and the input tokens with and without cache when the client says them.
- **Two dashboards can be open at once in the same browser.** Opening the second one closed the first.
- **The source package no longer has the tests.** It is the code that `pip` and `uv` install, and nothing changes for who installs it. Among the examples of the tests there are lines that download code and run it, which AtipSpec has to recognise
  before they run, and a scanner can take them for real. They are in the repository, where those examples are no longer written as they are run: `c·url`.

## 1.0.0 — You talk, and you decide

The first stable version with daily work. You say what you want to Claude Code or Codex; AtipSpec records what you agreed, asks before what is risky, in the chat, and checks the tests before
the work ends. From here on it follows [semantic versioning](docs/reference/compatibility.md): what is said there stays the same within 1.x.

**To update:** from a candidate, install it and run `atipspec init` in each project. From 0.3.1, `atipspec install --update` in each guided project: guided delivery goes on, and `atipspec init --workspace` adds daily work to it.
From 0.3.1, `atipspec verify` without a delivery prints a summary now: add `--json` for the record.

**If you come from 0.3.1**, what is new is in the candidates below: [daily work](#050rc1--daily-work-with-your-assistant), [who decides and what is tested](#100rc1--ready-to-evolve), and
[decisions in the chat](#100rc2--one-question-for-each-decision).

**What to know before you rely on it.** It was used many times with the real Claude Code and Codex, on copies of one small project, and not yet in anybody's daily work. It avoids accidents and keeps a record; it is no security
boundary. What it does not see is in the [limits](docs/limits.md).

Since 1.0.0rc2:

- **What a specification leaves out is given to the assistant as that.** It was in the same list as what will be done, without a word: “Coupons.” could read as one more thing that you were accepting. Now it is “Out of scope: Coupons.”, in your
  language. What your yes needs does not change.
- **A yes counts for a line that begins with “>”**, as “>10 MB files are refused”. It was never taken as shown when it was, and “10 MB” was.
- **A short message in Spanish without its accents (“algo mas?”) is no longer taken for Portuguese**: the proposal was shown again in that language.

## 1.0.0rc2 — One question for each decision

What the first real use of 1.0.0rc1 with Claude Code showed. A person asked for a feature, and answered nine times where three were enough;
the code was written before the page was agreed; and one answer was recorded as something that they had not said. That
conversation is now a test, with the same kind of commands, and so is the second one.

**To update:** install it, and run `atipspec init` in each project (in a guided one of 0.3.1, `atipspec install --update`). The instructions of the assistant change.

- **The page is agreed before the code, also when the assistant writes with scripts.** It was only asked for changes made with the editor, and
  Claude Code prefers scripts in its auto mode. A script that hides which file it writes is seen when it ends, and nothing else is written until
  you answer.
- **You are asked what the work lacks, and not what somebody remembered to ask.** `atipspec approve` said that no decision waited while nobody had agreed the page:
  nobody had asked yet, or the question was lost because the assistant copied a picture.
- **One question for each decision, in your client.** The instructions told the assistant to ask in the chat first. All that you decide at the end is one
  question.
- **Who checked what no test proves is never mixed up.** The assistant says how it looked (`atipspec finish --checked "HOW"`), and that settles nothing; you
  accept it, or you say that you looked yourself. Before, to accept it was recorded as if you had looked.
- **Fewer false alarms.** Writing the page with a script is no dangerous action, the folder that Claude Code gives a session for its files can be read and cleaned, and to stop
  a server of the session asks nobody.
- **Tests adapted without losing anything ask nothing, also outside of Git.** What they held before was lost when AtipSpec asked something just before the change.
- **A task is called by what you asked for.** A “yes”, a choice or the report of a subagent no longer names it, and none of them is kept as a request of yours.
- **The monitor says who is waited for**, and counts only the criteria of that task.

### What the second real use showed

The same conversation again, with Claude Code and then with Codex: five answers instead of three, and a work that nobody could end. Its lines are tests too.

- **You are shown the page, and never the script that writes it.** A script that wrote the page and read it on the same line was asked as something impossible to undo.
  Before the question, the assistant says in the chat what the page asks for; and the question says how to change it: answer no, and write what you want.
- **What you are told to approve in a terminal can be approved there.** With the automatic reviewer of Codex, the question was taken back when the response
  ended, and the command answered that nothing was pending. Now it waits until you answer.
- **An earlier criterion that now asks for more no longer blocks the work.** Its test passed already, so it could never be seen failing. The assistant is told, when you
  agree the page, to make that test check what is new.
- **Another topic gets a task of its own.** With something unfinished, the assistant is told what it is; if you ask for something else it tells you, pauses that and
  does the other. In doubt, it asks you.
- **You say once who looks at what no test proves.** You, or the assistant and with what (`atipspec looks`). Nobody opens a browser otherwise.
- **To clean the temporary profile of a browser asks nothing.** It holds links to other folders, and `rm` does not follow them.
- **A yes to a line that also ends the work is recorded.** It was kept as not answered.
- Nobody is told that the work is not checked while the reviewer is still working, nor that a page changed during a pause when it did not.

### What you decide is said in the chat

The third real use, with Claude Code: three answers until the end of the feature, and windows of permission for things that are no permission. The conversation that the person expected is
a test now, in both clients and in each permission mode.

- **You accept a specification by answering in the chat.** It is shown there in normal sentences; “perfect, go ahead” accepts it, and anything else is a change. The same for
  work with risk that is done, and to go on or to end without tests. Nobody runs `atipspec approve`, and no window asks about a command.
- **Nobody else can say that yes.** AtipSpec looks at who wrote it, as Claude Code keeps it, and at whether they had just been shown all of it, as it is now. The report of an agent, a
  scheduled message, another session or a yes to another question approve nothing. In Codex, which does not say who writes, there are more conditions and a [limit](docs/limits.md).
- **The specification is saved after you accept it, and not before.** Until then it is a draft, `.atipspec/drafts/`, out of Git, and what you had accepted stays as it was. What the assistant writes
  directly in the specification is moved there; what you write by hand, or Git brings, stays.
- **What you leave to the assistant ends without asking you again.** It leaves a picture or a report (`atipspec finish --checked "HOW" --evidence FILE`), and it is kept as checked by the
  assistant, never by you. It cannot give this to itself: it is part of the proposal that you accept.
- **The assistant says which work it is before it changes anything**, also with a script. What you asked for afterwards is no longer kept with the paused work.
- **A specification has no risk.** It said `MODERATE` when it was written with a script, and nothing had changed. What a change reaches, and what was not known before a command ran, are no longer called
  risk. No check and no permission was taken away.
- **The monitor says what you decide, where you answer and in your language**: English, Spanish or Portuguese. So do the windows of permission. Commands are in the technical details.
- To type in a terminal or a window as if it were you (`tmux send-keys`, `osascript`) needs your permission: what you write in the chat decides now.
- The source package has the data that its tests need, except those of the documentation.

### Less in the way, and at the right moment

The fourth real use, with Claude Code and with Codex: three windows about ordinary scripts, one question too many, and a `git add` that nobody could go past. Its lines are a test, with the ones of before.

- **A command answers for what it does.** One that only reads the specification is not blamed for what another one of the same line writes, and a pattern of text is no path. `git add`, `git commit` and
  `git restore --staged` of any file ask nothing: they change no file. To take work away still asks.
- **The danger of a command does not stay with the work.** Once it ended, the risk is that of what it changed, with the editor or with a script. What a command wrote without saying it still needs a test.
- **Sensitive code can be authorized before it is written.** A rule of the project with the level `CRITICAL`, for a path or for what it is about (`migration`, `authentication`…), asks before, in the chat in
  Claude Code. With a specification it is one answer, and two decisions are kept. It never accepts the result. Before, a rule by path asked about any command, and one by factor was told only at the end.
  [What it is worth with each client](docs/limits.md#before) is written down. **In a project with such a rule**, a command that does not say what it writes no longer runs.
- **The end says all that you have to read**, so the question comes once, and an assistant with something left to look at does that first.
- **What was looked at is kept**: a copy of the picture out of Git, for `evidence_days` (90), that any session sees. It says when it is older than the last change, and it can be added after a task ended.
- **What a client shows you is short and in your language**, also in Codex when only your terminal can answer: it says so at once.
- **The monitor warns of a risk only while you decide on it**, says when a finished task has something unchecked, and does not list a push as work. A request such as “now set a limit” is called by the requirement that it changed.

### What Codex does when it is the real one

The fifth real use: good with Claude Code, and not with Codex. Its two sessions are a test, with the same slips.

- **A yes to delete a file is about that file.** The question named every file of the work, and so did the permission: another one could be deleted with it. In both clients.
- **You are not asked for a deletion that nobody needs.** Codex deletes a file to write it again. It is told first that it can change it; if it insists, you are asked, with how to say yes and how to say no. For what is only answered in
  your terminal, you are told once that a yes in the chat does not count.
- **A yes to a specification is no longer lost.** A draft called `QUEUE.md` is the one of `queue.md`. What a specification lacks is told to the assistant as it writes it, and nobody is asked for a yes that cannot be kept.
- **A note after the end opens no work.** What an editor writes in `.atipspec/tmp/` is nobody's work, as with a command. A file that Git ignores no longer stops the rest of a work.
- **What belongs to another work stays there**: what was seen in the browser is not said again in the next proposal, and what nobody looked at before is only in the advanced view.
- **What Codex writes in the specification is a draft until you accept it**, as with Claude Code. A patch wrote it in its place, and a no did not take it back. An accepted specification does not go away with a move either.
- **To give a file another name is no deletion.** With the same content, `finish` no longer asks who authorized it. A deletion goes in a patch of its own, so your yes lets nothing else through.
- **After your yes to the settings of the assistant, the rest of the work goes on.** Each new change of those settings is asked.
- **Refusals are in your language**, all of them, also after a short request such as “delete that file”.

### Where you are, you answer

The seventh real use. With Claude Code it went as it was meant to: one yes for each work, no question at the end after the sensitive code was
authorized, and what was already so settled without asking and without touching the code. With Codex it did not: to authorize sensitive code and to push
sent the person to their terminal, in the middle of a conversation that was in the chat.

- **In Codex, your yes in the chat is also for sensitive code, for a push and for deleting files that are each named.** Until now it was for the
  specification and the result. It counts for a question that you were shown whole and for what it names, and the assistant can never answer it. **This lowers a guarantee, and it is told as that**:
  Codex does not say who wrote a message, so the record says “the chat of Codex, that does not say who writes”, and not that it was you. Claude Code does
  not change, nor does a Codex that asks you itself. A push that rewrites or deletes what is there, a line that does more than push or delete what it
  names and every other action are still answered in your terminal, which takes any other yes too. Such a line is plain words and
  nothing that a shell reads in its own way, and a yes to a deletion is for those files as they were, once.
- **A task is not begun by hand in a session that is followed.** An assistant found `atipspec begin` in the help and opened a second task, with a risk
  that it said itself. The command refuses it there, however it is called, with what to do.
- **A yes with words that only confirm is a yes**: “sí, todo comprobado”. What is kept of it is what the question asked, and no more: to whether you
  accept the work, it is not a check of yours.
- **A review is told as what it was.** When the assistant started no other agent after it prepared the review, it is kept as its own, you read it in
  the summary, and it does not stand in for your look at the end of sensitive code. You are never asked to review the code.
- **What you have to look at comes with its words at the first time**, so that the assistant does not say it in its own and show it twice.
- The line that sends you to a terminal says that it is another window: inside the assistant, a command that you type is the assistant's.
- **The settings of Git that change what a push sends, or where, are asked before they are written**, as the address of a remote already was: what
  a remote pushes and to where, the rewriting of addresses, `push.default` and a few more. With them set, a line that read `git push origin` rewrote a
  branch and deleted another one. A line of `git config` is a line that writes unless to read is the first thing it says: `--get` further on may be
  the value of another option, and an empty value is a value. The ordinary ones (`user.name`, `push.autoSetupRemote`) and `git push -u` ask nobody,
  as before.

### What is shown is what was decided

The sixth real use. The authorization before the code worked with both clients: the sensitive file was not touched before the yes. What was around each
decision did not. Its sessions are a test, and so are six rules that hold in both clients and at each moment: what is shown is what is recorded, no yes
is lost, what you chose only you change, nothing is asked whose answer changes nothing, sensitive code does not change before it is authorized, and the
assistant grants itself nothing.

- **Accepted is never told as looked at.** The board, `finish`, `task show` and `impact` said “looked at” of what you had only accepted. One place
  says now who settled each criterion that no test proves, and all of them read it: checked by you, by the assistant, accepted as the assistant says, or
  accepted without anybody looking.
- **What you chose only you change.** An assistant changed who looks at what no test proves, by itself. It can give the look back to you; anything else
  that it keeps is a proposal, which the next specification shows as a change of what you chose, or which you make yourself in your terminal. What it looks
  with is a name, and not a sentence.
- **A yes is not lost when the response had already gone on.** How a response ends is judged with a count of its own, and no longer with what the
  client says of other notices. A response that ends with a question of AtipSpec is one that your yes can answer, or it is corrected before you read it.
  When that is not possible you are told then, and again when you answer.
- **A criterion that was already so asks nothing.** The code cannot make its test fail first. When that test passed before the code, in the run in
  which the new tests failed, nobody is asked to do without it: the assistant is told to see it fail by itself, expecting the opposite and without
  touching the code, and whoever reviews the change is given the list. The report of the tests is asked for when you accept the specification.
- **After you authorized sensitive code, you are not asked to accept it again when all of it is checked**: tests, review, security review, and what
  no test proves looked at by who you chose. The record says that it was authorized before, and never that the result was accepted. You are still asked if
  something is left to check, if a program wrote that code, if AtipSpec finds a risk by itself or if the rule is `HIGH`; and that question says what you
  decide. **This changes when a `CRITICAL` rule asks you**: before, also at the end.
- **In Codex the proposal says that your yes authorizes the sensitive code too**, and both decisions are kept. What you read in your terminal, for what is
  still answered there, is in your language, and it shows you first what the chat did not show whole, with the code that your yes authorizes. Code that
  was written already when you authorized it is still accepted at its end.
- **The same proposal is the same however it is written**: with its paths as code, with other quotes, brackets or marks. A sign that may change what
  it says, as a minus before a number or a comparison, still counts.
- **Smaller things.** What `atipspec looks` answers is in your language. The notice of unchecked work waits for each agent that still works, by its name. A task is
  not named “I want that…” when the specification says what it adds. A draft written by a script that names it on its line is read as one. The instructions
  prefer the tool of the client that asks with options.

### What the assistant is told, and when

The seventh real use, with Codex. The yes in the chat worked for each decision. What the assistant was told around them was wrong, came late, or was not there.

- **A reviewer that Codex starts is seen.** Codex gives that tool a name with the group before it (`collaborationspawn_agent`), and it was not known: the work was told as
  reviewed by who wrote it, and sensitive code was asked about once more at its end. An agent that begins with the whole conversation is no other
  reader. In Codex that is how it begins unless `fork_turns` is `none`, and the packet of the review says so.
- **`finish` says what was done without**: that no other agent read the change, and that nobody looked at a page that changed.
- **A proposal that changes a page says when nobody is to look at it.** It is one line and no question: you can answer that you will, or that the assistant should.
- **You can say no after a yes.** “No, leave it”, before the assistant ends its response to your yes and with nothing else changed: AtipSpec puts the specification back as it was and takes away what you authorized with
  it, as it saves it with your yes. Only your words do it, and the assistant has no command for it. In any other case what goes is shown to you as
  “No longer asked for”: before, a removal had the same lines as the proposal that you had accepted.
- **“No, leave it” to a proposal takes it out and closes the work.** The eighth real use, with Codex: no code changed, but the work stayed open, the assistant
  tried two commands that are not for that and told the person that it was theirs to close. With other words, what the assistant runs says how it ends.
- **A work is called as you asked for it**, and not as you answered a doubt of the assistant about it.
- **A specification that says again what it said is no change.** `finish` told a work of which nothing was left as done.
- **A draft with the name of another one says where it goes.** The instructions gave a real name as the example, and it was copied.
- **The board says “Accepted, and nothing written yet”** of a work that stopped there, and not that a review is missing.

### A command says the same, however it is written

A review of how a command is read found old gaps: lines that ran without a question because of the way they were written. They are closed, and
nothing that asked before asks less. The lines are in `tests/shell_lines/`.

- **An option of `git` itself no longer hides what it does.** `git --attr-source HEAD push --force origin main` ran without a question, because that
  option takes a value and it was read as the subcommand. All the options of `git` that take one are known now, and one that AtipSpec does not know
  asks.
- **A command after a `#` that is no comment is seen.** For a shell a `#` starts a comment only at the start of a word: `true \ # ; git push --force`
  runs the push. A `#` is a comment for sure at the start of a line or after a space or a tab. Anywhere else, and within a `${…}`, a `((…))` or a
  pattern in parentheses that is still open, or after `=~`, the line is judged both ways, and the worst one counts; such a line takes about
  twice as long to read. A comment at the start of a line or after a space asks nothing, whatever it says.
- **The code of an interpreter is read in more ways to start it**: with options before it (`python3 -O -c …`, `node -r m -e …`, `bash +e -c …`), glued
  to its option (`python3 -c"…"`), given to a module (`python3 -m timeit …`) or through a program that starts it (`uv run -- python -c …`,
  `flock x python3 -c …`, an image called `python`). What it deletes or brings asks, and code that loads this program is refused, as before for
  the usual form. `uv run`, `poetry run` and `pipenv run` with options that are not known here are read for what they start: `uv run -- rm -rf src` asks.
- **The settings of Git that are asked before they are written, in more ways**: through an alias made on the same line (`git -c alias.c=config c …`),
  given with `-c` to a fetch, with an editor (`git config -e`), and with a name that the shell spells out of `{a,b}`. The remote of a branch
  (`branch.NAME.remote`) and what it merges are among them now. The editor of Git set with `EDITOR=` or `VISUAL=` on the line is read as a command.
- **What asks now and did not**: `git config branch.NAME.remote …` and `branch.NAME.merge …`, `git config -e`, the address of a remote or what it brings given with `-c` to
  `git fetch` (`git -c remote.origin.url=… fetch origin`), an option of `git` that is not known, and what is said to a module of Python, which is read as code:
  `python3 -m pydoc shutil.rmtree` asks, and `python3 -m pydoc atipspec.harness.…` is refused. A `#` right after `;`, `|`, `&` or a parenthesis is
  judged both ways too, and so is a comment inside a third line of those, which asks. To read a setting asks nobody.
- **What is still not seen** is in the [reference](docs/reference/cli.md): a setting whose name the line does not say whole (`git config "$K" …`),
  code given to an interpreter through `bundle exec` or `npm exec`, and a shell that is told not to read comments. It avoids accidents; it is no
  security boundary.

### A draft is a copy, and a doubt is a doubt

The ninth real use, with Codex. To say no to a proposal worked each time. One proposal left out twelve criteria that nobody had asked to take out, and AtipSpec gave
them to the assistant as lines to show.

- **A draft that leaves out what you had accepted is not shown before the assistant looks at it again.** Criteria, a part of the page with nothing in it, or the tests and the
  code that a criterion named: it is told which ones, once, and puts them back unless you asked for that. You are asked nothing more.
- **What Codex asks with its own tool is a doubt, however its message ends**: the work is called as what you asked for, and your request and your answer go with it. So it is when
  you choose an answer with the keys, which arrives in another form. An answer chosen there accepts no proposal.
- **What your editor or the application writes before your words is not your request**, and never names a work. A yes with something before it is no yes, as until now, and you are told so.
- To ask you something, to wait or to know the time is no change of the project, also in Codex.
- A requirement with another title is told as that, with the title that it had, and not as one that is gone.

### What they accepted changes only with their yes, whatever a draft does with it

The tenth real use, with Codex and Claude Code. What was asked was asked well, and two things were not asked. The ways to change a specification are a test now, 18 of
them, in both clients, with and without a commit.

- **To go back to the last commit is a change of what you accepted.** A specification that you had accepted and not committed lost a rule with nobody asked: the draft said again what Git
  has, and that was taken for nothing. Any draft is compared now with what you accepted.
- **A criterion with a number that is written already is seen.** The second one hid the first: the assistant was told nothing, and the end of the work could save it.
- **Another name for the specification is shown before it is saved.**
- **A yes is for once.** What you accepted, and is not there any more, is shown again when somebody proposes it again.
- **What was written for a proposal that you do not want is undone.** After a “no”, a test of it stayed, failed, and the work was told as done.
- **A question about sensitive code is not lost because the assistant ran its tests meanwhile.** It was told to ask you, and then that nothing waited for you.
- **The assistant is told where sensitive code is authorized**: in the proposal, or when it edits. It looked for a command, was refused, and asked you in its own words, so you answered twice.
- To write a draft with what a commit has (`git show HEAD:… > …`) asks nobody.

### One yes for a rule that goes, and a no that is heard

The eleventh real use, with Codex and Claude Code.

- **The test of a rule that you change or take out goes with the same yes.** The proposal names it, and the end of the work does not ask you again. It is for that test alone: any other one
  that disappears or checks less is asked as before, and so is that one when another criterion uses it, or when you had not been shown its name.
- **After your “no”, Claude Code undoes the test that it had written for that.** There it is known who wrote a message only when the response ends, and that notice was lost: you were asked
  whether to take it out.

### What changes after a command of AtipSpec is seen, and a test file does not go in silence

The twelfth real use, with Codex and Claude Code.

- **A change made in the same line as a command of AtipSpec is seen.** The assistant noted a finding of the review and corrected it in one line. That change was of nobody: the reviewers did not
  have it, and the work could end.
- **Deleting a whole test file is always asked, once.** It was not when the work had changed something else before. You are not asked when you had let it go, or when it has another name and the same
  content: both were asked before, some twice. When its tests are spread over other files, you are asked once.
- **The proposal names the test that goes also when the assistant took it out first**, and when the new test has a name that is a piece of another one. You were asked again at the end.
- What you changed during a pause is not taken for a change of the assistant when it resumes the work in the same line in which it changes something.

### A yes to delete a file is given once

The thirteenth real use, with Codex and Claude Code.

- **Who let a file go is not asked for it again.** Codex asked with a patch, got the yes in the chat and deleted the file with `rm`: AtipSpec did not see that it was the same thing, and asked again when the work ended.
  Your yes is for that file as you read it, once, however it is deleted. If it changed since, or you wrote a no before it went, you are asked. When a test file goes, the tests that the work leaves have to be run.
- **`node --check` opens no window.** It reads the syntax of a file and runs nothing. With `--import`, `--require` or a variable that loads code, it is asked as before.

### You can ask before you answer

The fourteenth real use, with Codex and Claude Code.

- **A question of yours does not take the decision away.** Somebody asked which file would go before they said yes. Nobody could say yes after that, the assistant was sent to end the work, and it ended with the file
  there. Now it answers you, says again in one line what is done with your yes, and asks the same. It is so for what is stopped until you decide: to delete, to push and sensitive code. If you want another thing (“only one
  of them”, “to another branch”), it tries that one, and you are asked that.
- **More ways to say no are heard**: “never”, “keep it”, “nunca”, “guárdalo”, “melhor manter”, when that is the message. After a yes, they take it back while the file is still there.
- **What you decide is shown together, the first time.** In Spanish and Portuguese the assistant was told to “show it whole” with only the line that was missing: it pasted a file, and then showed each line alone. It is
  given every line now, also when the work ends, and files have the name that you know. When you look at something yourself and a test went too, the end of the work says the right question.
- **To check the syntax of many files opens no window**, when what names them only lists files: `find`, `git ls-files`, `git diff --name-only`, `rg --files`, or `ls` with a pattern.
  Several of them together too, as in “those that have changed and the new ones”: `{ git diff --name-only; git ls-files --others; } | …`.

## 1.0.0rc1 — Ready to evolve

Candidate of the first stable version. It fixes what stood between daily work and a promise of
[compatibility](docs/reference/compatibility.md): updates, tests that depend on the change, and checks that a company can use. It was
tested with simulated clients; it has to be used with the real Claude Code and Codex before 1.0.0.

**To update:** install it, and run `atipspec init` in each project (in a guided one, `atipspec install --update`). Projects of 0.3.1 and of the
0.5.0 candidates go on with their tasks, decisions and memory.

### What is tested, and who decides

- **More risk no longer asks for less.** A change of high risk ended with a yes and without a test, while one of moderate risk needed
  them, and touching one riskier file took the need away from the whole task. Now what is checked depends on what changes, and who decides on
  the risk. Code and dependencies need tests; infrastructure, SQL and pipelines do not, and the question says that no test covers them.
- **What you are asked says what was tested**, in its second line, also when nothing was.
- **Only you can end work without tests, and you say why:** `atipspec approve --no-tests "WHY"`. It is one question with that of the risk. It
  is recorded as accepted, never as passed; it is asked again if the code changes, and a test that fails is never accepted. Before, moderate work without tests
  could only be cancelled.
- **A project or a company can forbid it** with `allow_untested: false`, for everything or in a rule for some paths.

### Updating

- **The index looks after itself.** It is read again when a version reads files in another way, and only then: nobody has to remember it, and a
  version that changes texts reads nothing. 0.5.0rc3 did not see the `.mjs`, `.cjs`, `.mts` and `.cts` of a project with an older index, nor a
  contract in YAML after installing its reader.
- **A large project is not stopped.** With more than 3,000 files, after an update every change was refused with "no index here yet". Now it is read in short
  turns, by itself, and other sessions work meanwhile.
- **The index can really be deleted.** It held what a command found before it ran, among other things: without it, a weakened test was not noticed.
- **Your tasks are copied before their file is updated.** The copy is checked, an update that stops half way changes nothing, and
  `atipspec workspace restore` puts a copy back.
- **`init` gives the same result in every clone.** A teammate's clone kept the old skill and said that it was not from AtipSpec. What you edited stays, and what a
  later version wrote is not taken back. `disconnect` works in a clone too, and names what stays.
- **You are told when a project is behind**, once in a session, by your assistant. A setting of a later version says so, instead of asking you to correct it.
- **Each record says which version made it.**

### Companies

- **`atipspec verify --report` checks the agreed criteria in any pipeline**, with your own test results: a missing, skipped, old, incomplete or ambiguous one is not
  proven, nor does another test with the same name. It answers by exit code and in JSON. It said `passed` although a criterion named a test that did not exist.
  **Breaking for scripts:** without a delivery it prints a summary; add `--json` for the record.
- New pages: [AtipSpec in a company](docs/company.md) and [compatibility](docs/reference/compatibility.md).

### You only talk

- **All you asked for goes with the work.** Of a request of several lines only the first one was kept, and whoever went on had to ask you again. It is kept
  whole, up to 12,000 characters, on your machine and without its secrets.
- **Nobody has to ask for the check.** When a response ends with changes that nobody checked, AtipSpec tells the assistant, once. You are told only if it
  did not, and not when it ends with a question for you.
- **What was left is said at the end.** What a checkpoint left pending disappeared when the work ended.
- **After a no, the work goes on.** If you ask for a test instead of ending without one, the assistant can write it at once.
- **You are not told of what passes by itself**, such as another command that has the database.

### Removed

- What was only for development builds that were never published: their index, their instructions and the hooks with `--root`. If one left an
  index, it is kept in `.atipspec/tmp/`.

## 0.5.0rc3 — You can change your mind

Release candidate. What a simulation of daily use found in 0.5.0rc2: a person who says no or changes their mind, and an assistant that
asked too much or said too little. The corrections were tested with simulated clients.

- **You can say no in the chat, or ask for a change.** Work that waited for your decision could only be approved, or answered in a
  terminal. Now the assistant changes the same files, the question goes away and you are asked again at the end. It is never a yes.
- **In Codex, only a person approves.** With its automatic reviewer another AI could answer, and the yes was recorded as yours. It is
  refused, and you decide in your terminal or choose "Ask for approval". The same when it is not known who answers.
- **What a feature lacks is said.** New code without a specification, a new test or a review ended with "nothing left to verify". Now
  `finish` names what is missing. It stops nothing.
- **Work you no longer want can be dropped.** Once it is undone it closes as `discarded`. It stayed `failed`, and the next request was
  recorded under its name.
- **`.mjs`, `.cjs`, `.mts` and `.cts` are analysed** like `.js` and `.ts`: `search` said that their functions did not exist. Who imports
  them counts for the risk now, so a change that others use asks for a test report, as in `.js`.
- **One deletion, one question.** Your yes to delete a file with risk also counts at the end, if the work did nothing else.
- **Fewer false questions.** Reading the database of AtipSpec, adding `.env` to `.gitignore` and `make -n` ask nothing. In the auto mode of
  Claude Code, or with the automatic reviewer of Codex, deleting a file that Git holds as it is runs, and the end names it.
- **A refused action does not stop the assistant.** In Codex it blocked every edit until your next message. `atipspec task withdraw` does
  without it, and approves nothing.
- **The specification is defined with you.** Before the page, the assistant asks once, with options, only what changes the result.
- **Clearer messages.** A change that the assistant's own command made is not "of nobody knows who"; a page that nobody agreed is
  `to be agreed`, not `implemented`; the end of a turn gives you no command to run; `task show` says when your agreement is missing.
- **A logo of its own,** in the dashboard, the browser tab and the documentation.

**For scripts:** `finish` can answer `discarded`, with exit code 0; `tasks` and `task show` print `to be agreed` where `status` in `--json` is
still `implemented` or `waiting_input`.

## 0.5.0rc2 — What the first real run showed

Release candidate. The first whole run with the real Claude Code and Codex went from the request to the end, with a hand over between
them. These are the corrections of what got in the way. They were tested with simulated clients.

- **A task has a name.** The heading of the specification that it writes, or the first sentence of the request, the same in every view, in
  the evidence and for the next assistant. `atipspec title` changes it. No model is called.
- **A pasted request is kept.** The mark that Claude Code writes around it took its place as the objective, and hid it from the search for
  risk and context.
- **What only a person can check is recorded.** A task with `[manual]` criteria waits for you; your yes in the chat makes them `ACCEPTED`,
  for that text and that code, and never `PASSED`. `finish --unchecked` ends without it and leaves them `SKIPPED`.
- **Fewer questions.** Making the folder `.atipspec/specs` asks nothing. `task show` and `impact` say which tests prove each criterion: an
  assistant had asked five times to read the database for it.
- **You see what you agree.** The question of a specification begins with its criteria, and says how many there are.
- **`impact` sees who loads a file** it does not analyse (`.mjs`, `.html`, `.css`): it said that nobody mentions it.
- **A pause stays.** A command that AtipSpec does not know, in the line that paused the task or after it, reopened it or was refused.
- **Less noise.** The assistant solves by itself what AtipSpec answers, and `approve` with nothing to decide says to go on. After a page is
  written, the notice says that it waits for you, not to run `finish`. `approvals` says what each one was about.
- **Choices when you ask to stop,** taken from the state of the work: go on, look at it, change what was agreed or leave it saved.
- **A finish that waits for a person says `waiting`,** not `failed`, and the end of the turn does not ask to finish again.
- **The board** shows every column at any width, and says first what was asked, who works on it, what is done, what is left and the risks. IDs and checks are apart.
- **Work that ended has nothing pending.** What was left stays in its checkpoints.
- **Several sessions at once.** Reading while another session closed the database could fail with "Unsafe database path".
- The pages install from PyPI.

**For scripts:** `finish` with `[manual]` criteria that nobody checked no longer passes by itself; `tasks` says `TITLE` where it said
`OBJECTIVE`; `resume` has a second line with the name; the first word of `finish` is `waiting` when only a person's look is missing.

## 0.5.0rc1 — Daily work with your assistant

Release candidate. Daily work was tested on Linux and macOS with simulated clients; sessions with the real Claude Code and
Codex are still to be repeated before 0.5.0. There was no 0.4 release.

AtipSpec now also follows daily work in Claude Code and Codex: you talk, it
asks you about what is risky and says what was checked before calling something finished. Guided delivery stays,
without signatures.

### Updating from 0.3.x

Do this in order:

1. **Deliver what is already accepted.** The framework files change in step 5, so the evidence and the review of
   open deliveries become stale, and so does a result that was accepted and not delivered.
2. **Take the signatures out of your CI.** `sync-approvals`, `approval-subject`, `attest`, `enterprise-init` and the
   options `--policy`, `--policy-sha256` and `--number` are gone, and a command that uses them fails.
   `ATIPSPEC_TRUST_POLICY`, `ATIPSPEC_POLICY_SHA256` and `ATIPSPEC_PR_NUMBER` do nothing. Keep `check` and
   `merge-check` as gates, and approve with `accept`.
3. **Install this version.**
4. **Delete the `trust` line of `.atipspec/config.yaml`.** With `trust: required`, `check`, `accept`, `deliver` and
   `merge-check` stop until you delete it. `trust: optional` does nothing.
5. **Run `atipspec install --update` in each guided project.** Until then `audit`, `check` and `merge-check` fail. It
   replaces the framework and skill files that you customized: look at them first.
6. **Review your scripts.** Two commands mean something else:
   - `atipspec init` alone prepares daily work. For a guided project use `atipspec init --guided`, or give `--client`,
     `--name` or `--language` as before. A project that has `.atipspec/config.yaml` stays guided.
   - `atipspec approve` no longer signs a phase: it answers a question of daily work.

Daily work is optional in a guided project: `atipspec init --workspace`, then `atipspec connect claude --probe` (or
`codex`). It needs Claude Code 2.1.295 or Codex 0.173.0, or newer, on Linux or macOS.

### If you used a development build (0.4.0rc1)

- **These print a short text, also through a pipe; add `--json` for the record:** `tasks`, `task …`, `finish`, `search`,
  `impact`, `workspace status`, `workspace register`, `doctor`, `approvals`, `agents`, `index`, `sync`, `begin`,
  `checkpoint`, `resume`, `connect` and `disconnect`. `status` takes `--format json`.
- The text of `finish` no longer has the ID of its evidence: `--json` does.
- `init` alone no longer creates a guided project, as above.
- What a person accepted has the status `ACCEPTED` in `checks` and `quality`, where it used to say `PASSED`.
- Hooks that named a program in a folder with spaces are updated in place, instead of getting a second copy.
- The index is made again on first use. Tasks and approvals stay; work in progress may ask for a decision once.

### Daily work

- **One install.** `atipspec init` adds hooks, a short block in `CLAUDE.md` / `AGENTS.md` and one skill, and asks
  nothing. `atipspec disconnect` removes what it wrote and keeps what you added. The MCP server is optional:
  `atipspec connect`.
- **Small things stay small.** Questions and reads open no task. The first edit does, and `finish` closes it.
- **Features start from a page.** One specification per capability in `.atipspec/specs/`. You agree it once in your
  client, and again only for what changes in it. A page left half done is named at every `finish`.
- **Tests first.** Each new criterion needs a test seen failing and then passing. `approve --no-tdd` lifts it for one task,
  and `"tdd": false` in `workspace.json` for the project.
- **Review by another agent.** `review --task` prepares what to read and records the result for that content;
  `--security` when access, data, external input or secrets change.
- **Go on anywhere.** `checkpoint` and `resume` carry the work to another session, from Claude Code to Codex or back.

### What you are asked

- **By risk.** Reading, ordinary edits and tests ask nothing. Deleting, publishing, deploying, `git push` or changing who
  has access do. Reading a file with credentials by its name is refused.
- **In the chat.** Your client shows the question; you can also run `atipspec approve` in your terminal. A yes covers that
  exact action on what there is then. It holds while a server or you go on writing, and not after anything else that the
  assistant does. `"approvals": "all"` asks once for every task.
- **Not a security boundary.** [What it does not guarantee](docs/limits.md) lists what runs without a question.

### What `finish` says

- **What was checked, apart from what was accepted.** What you accept without a check is never listed as checked: it says
  `Accepted by a person`, or `Accepted by a person without a review` when nobody reviewed the security.
- **Weaker tests.** It compares each test with what there was before: removed, skipped, with fewer assertions or another
  expected value. In Python, JavaScript and TypeScript one by one; in Go, Java, Kotlin, C#, PHP, Ruby and Rust by their
  lines. A file that could not be compared is named, and then the check is never `PASSED`.
- **Old reports do not count.** A JUnit report must be newer than the last change, and a failed test is never accepted.
- **What others change is not yours.** What a `git pull` brings does not count against your task. What you or a program
  change while a task is open is named, and asked only if it deletes a file, weakens a test or touches access or
  infrastructure.
- **A broken file stops only itself.** An unresolved Git conflict, a requirement written twice or a file that cannot be
  read is named, and the rest goes on. The work that changes it is not checked until it is fixed.
- **Rules that cannot be read still hold.** They are taken from the index or from the last commits of the file. If they
  are in neither, a person decides on every change, and the question names the file. A broken `workspace.json` or
  `local.json` stops everything and says so. What a rule forbids is never asked.

### Finding code

- `search` says where each thing is and who uses it; `impact` says what a change of a file touches and its tests. A session
  starts with a short map of the project.
- Several repositories: declared dependencies, and contracts from OpenAPI 3.0 and 3.1 (YAML needs `atipspec[openapi]`).
  `workspace share` lets a team version the configuration while each person keeps their own folders.

### Board

- `atipspec monitor --web` shows, only on your machine, what waits for you, the stage of each task, its criteria and its
  checks. It only reads.

### Guided delivery

- `accept` is the only approval, and it keeps the way in which it was given. A blocker or major finding of a review is
  always fixed: the signed exception that deferred one is gone.

## 0.3.1 — Windows

- `atipspec migrate --apply` works on Windows: it takes the checkout lock with
  `msvcrt` there instead of refusing. `atipspec run` stays POSIX only, since
  it stops an adapter by its process group, and its message and the
  documentation now give that reason.
- CI runs the suite and the smoke test green on `windows-latest` with Python
  3.11 and 3.13. There each test module runs in its own process
  (`scripts/run_tests.py`), as every git and Python process starts slowly on
  Windows, and the job has 45 minutes.
- Tests that assumed Linux: a git repository with read-only objects is
  removed through a helper, a test leaves its temporary checkout before
  removing it, and where git checks a link out as a plain file (Git for
  Windows by default) the archived receipt is expected to be refused for
  that.
- The trusted evidence workflow template pins `atipspec==0.3.1`. Projects need
  no update: the framework and the skills are those of 0.3.0.

## 0.3.0 — Human approval, a gate that fails closed and coherent documentation

- Human approval without self-approval. `atipspec proposal <slug>`,
  `atipspec report <slug>` (for a checked result) and the new
  `atipspec proposal contract` print an approval code, `XXXX-XXXX`: the first
  40 bits of the presented content's sha256 in Crockford base32. `atipspec
  accept` needs it (`--code`) and refuses, without revealing the current code,
  when the content changed after it was presented. In an interactive terminal
  with no agent marker, the CLI always asks to type the code.
- Every local approval record states its channel: `terminal` (the code was
  typed at the CLI prompt in a terminal without agent markers),
  `client-permission` (Claude Code ran `atipspec accept` itself with this
  project's rules intact and no hook in its project settings that can answer
  the prompt for Bash) or `assistant` (nothing asked the human; recorded with
  a warning). Agent
  markers (`CLAUDECODE`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`, `COPILOT_CLI`,
  `CURSOR_AGENT`, `GEMINI_CLI`, `AI_AGENT`) only lower the channel: another
  agent's marker next to Claude Code's, Claude Code run through the Agent SDK
  or `claude -p`, or a command line its rule does not match (`python -m
  atipspec.cli`, `python -m atipspec.__main__`, `python -c`), records
  `assistant`. The CLI sees only its own process, so a script, or an agent
  without a marker, that Claude Code starts and that runs `atipspec accept`
  still records `client-permission`; so does a session opened outside the
  project root that enters it with `cd`, which loads no project rules
  (`accept` prints a note with the root); and an agent can unset its markers
  and answer the prompt from a pseudo-terminal, which records `terminal`. A
  channel describes how the command ran, not who approved. `status`,
  `report`, the archived receipt and `merge-check` show it.
- `init` and `install` merge Claude Code permission rules into the shared
  `.claude/settings.json`: ask before `Bash(*atipspec accept *)` and before
  `Edit` on `.github/workflows/**`, `.gitlab-ci.yml` and
  `.claude/settings*.json`, and deny `Edit` on approval, evidence and archive
  records. The merge keeps every other entry;
  a file that is not plain JSON is left alone and the rules are printed. `audit`
  warns when they are missing, `install --update` repairs them, and removing the
  client removes only them. Other clients get no rules yet; their channel is
  `assistant`.
- Guided deliveries require the current proposal record: `accept <slug> spec`
  and `accept <slug> plan` are refused for them, and a spec and plan pair no
  longer substitutes for the proposal. `check`, `build`, `deliver` and `run`
  messages point to `atipspec proposal <slug>` and `accept <slug> proposal
  --code <code>`.
- The contract's acceptance is recorded in `.atipspec/approvals/contract.json`
  with the hash of `contract.md` and of each decision that affects it. `accept
  contract --code <code>` sets the contract and those decisions to `accepted`.
  A decision added, edited or marked accepted by hand afterwards leaves the
  acceptance outdated: legacy deliveries, fixes created before 0.3.0 included,
  cannot start, a contract change
  inside a delivery stays red, and `context` leaves that decision out. A
  decision without `affects` affects everything and is accepted with the
  contract too. Guided deliveries only get a warning while the contract is not
  accepted. Delivery approvals hash `contract.md` whole, so the status lines
  `accept contract` writes leave them outdated: `proposal contract` names them
  before the human decides, and `accept contract` names them again. A decision
  whose Context or Decision is still the template's is not ready for approval.
  The slug `contract` is reserved.
- Approval records also store per-file digests, so drift messages name the
  file that changed instead of "spec.md or the contract".
- Rules, workflows, skills and templates describe the protocol: present the
  view with its code, wait for explicit approval, run `accept --code` with that
  code, treat the client's permission prompt as the same approval, report the
  channel, and never write approval, evidence or archive records or a status by
  hand. The templates no longer say a person runs `accept`.
- The gate fails closed. Without git, `check` is an error instead of a warning,
  so the gate stays red (before, only fabricated evidence turned it green), and
  a result acceptance never binds a missing tree. `forbid-pattern` reads a file
  that is not UTF-8 as Latin-1 instead of skipping it, ignores a UTF-8 byte
  order mark, and a file it cannot read is a violation.
- New projects are strict: `strict_scope` and `strict_criteria` default to
  `true`. A plan must declare a `scope`, and globs that together match every
  path (`**`, `**/*`, `*` with `*/**`) declare none; that is an error that blocks the proposal, and
  a file outside the scope is an error. The skills and permission rules
  AtipSpec installs do not count as outside the scope while they hold only its
  content. Criteria outside the EARS or scenario form, or with vague terms,
  are errors.
- `config.yaml` is validated before every command but `init`: booleans,
  positive whole numbers, `criteria_syntax: ears|free` and the new `trust:
  optional|required`; `max_age_hours` may have a fraction, as before.
  `strict_scope: no` used to read as true; it now stops with a message naming
  the key. `init` writes every key, `trust: optional` included.
- `trust: required` makes the external trust policy mandatory: without
  `--policy` or `ATIPSPEC_TRUST_POLICY`, `check` is red, local `accept` is
  disabled except for the contract, `deliver` refuses and `run` does not start.
- `deliver` stores `code_tree` in the receipt: the hash of everything outside
  `.atipspec/`, which later AtipSpec bookkeeping never changes.
- New `atipspec merge-check --base <ref> [--format text|markdown]`: before the
  merge, every delivery the branch touches must be `accepted` (or `verified`
  under a policy), and every delivery the branch archived must have a receipt
  whose `code_tree` is the head's code, so a change after `deliver` blocks the
  merge and the message names the files. It also blocks a branch that rewrites
  or removes an earlier archive, changes a living spec outside `deliver` (the
  receipt records the digest of the one it wrote in `living_spec`) or changes
  the accepted contract without its new acceptance, a dirty working tree, a
  project below the repository root, and a missing policy when the head, the
  target branch or the merge base sets `trust: required`. With a policy, even
  without `trust: required`, a locally accepted receipt blocks, and a trusted
  one counts only when the delivery passes its trusted check again at the
  commit before the archive commit, with the files archived with it (in
  provider mode, the pull request's reviews of that commit or of the head
  with the same marker lines), that commit holds the code at the head and the
  living spec is what `deliver` writes from it; `contract.md` and the
  decisions that affect it change only in such a delivery (`contract.md`
  through a decision engineering approves), and a draft contract is accepted
  only with one checked with it. It runs no candidate command.
- `github-local.yml` and `gitlab-local.yml` from `enterprise-init` now run
  `merge-check` on the branch head with full history, as the pull request's
  check: a draft delivery fails the job. They no longer run `verify`; the
  project's tests belong in their own job. They install the pinned verifier
  from outside the checkout with `python -I -m pip`, so a `pip/` package or a
  wheel the candidate commits is never loaded, and the GitLab job compares with
  the target branch's tip. The GitHub job writes the result to the job summary.
- `install --update` lists the policies in `config.yaml` that differ from this
  version's defaults, without editing it; `audit` notes a `strict_scope: false`
  or `strict_criteria: false` kept from an older project.
- The lint reads requirements and scenarios, not only criterion statements. A
  requirement's title and the lines that state it, and a scenario's title and
  every step, get the vague-term check; 0.2.0 let every scenario through. `Why:`
  and `Observed:` paragraphs (and their Spanish and Portuguese labels), with the
  list under them up to a blank line, a criterion or another label, and the
  title of a `[remove]` requirement are not read; the text after an `Acceptance
  criteria:` label and an indented list item under a criterion are. The strict
  check does not read text in quotes or backticks, so quoting the literal
  interface text is the way out of a false positive; a quote that holds a vague
  term gets a warning instead and is not a concrete value. A token with a colon
  inside (`theme:slow-unresponsive`) and a cardinality (`many-to-many`) no
  longer match; a hyphenated compound (`fast-loading`) and Markdown emphasis
  (`_quickly_`) do. A scenario with Spanish or Portuguese step words is also
  read with that language's terms.
- In a guided delivery, a requirement that differs in `specs/` from the living
  spec at the delivery's base commit, added, edited, deleted or marked `[remove]`, but is not
  listed under `requirements` is an error at every risk level: `check` reads
  only the listed ones, the approval hashes only them, and `merge-check`
  blocks it. The same goes for a requirement changed in another capability's
  living spec, which the proposal shows as a diff. What the integration
  branch brought or a delivery archived in the branch after the base wrote,
  as its receipt records, and what another open delivery lists, is not the
  delivery's change; what a merge of any other branch brings is. A committed
  change gets a message that does not assume the delivery made it. A change
  of the living spec's text outside its requirements, before the first one
  or under a heading that ends one, of its frontmatter, or of an HTML comment
  or fenced code in a requirement the delivery does not list, is a warning:
  no approval of the proposal covers it, only the acceptance of the result,
  which binds the whole tree. Where the integration branch changed that
  text, it is compared with the merge base.
- `base` in `spec.md` must be the full id of a commit in the history of
  `HEAD`, the head `new` recorded in `baseline.json`: a name such as `HEAD` or
  a later commit is an error, since it hid committed work from the scope
  check, the comparison of `specs/` and the dossier's diff, and so is an
  earlier one, which compared a fix with requirements not yet accepted. A
  delivery migrated from a legacy one keeps its earlier base, not later than
  that head. When a rebase rewrote the base, the error says to restore that
  history and take in the target branch with a merge.
- `merge-check` compares living specs requirement by requirement: each one is
  at the head as the merge base had it, as the last delivery archived in the
  branch that lists it wrote it, or as an open guided delivery lists it. A
  receipt no longer vouches for a requirement its delivery did not list, such
  as one deleted or rewritten in a commit before the delivery started. The
  receipt records `living_requirements`, the text of each requirement the
  delivery lists as `deliver` wrote it, so a later edit shows in `check` and
  `merge-check` even when the delivery left the living spec as it was or its
  text was never committed whole (two deliveries before one commit). Both
  read the receipt and the archived `spec.md` as the commit that archived the
  delivery added them, so an edit of the receipt afterwards vouches for
  nothing; one not committed yet counts while `HEAD` holds that delivery
  open. Locally a receipt is a file that could be written by hand and
  committed; with a trust policy, `merge-check` takes each requirement's text
  from what `deliver` writes at the commit the delivery was delivered from,
  and only for the deliveries it authenticates. An archive folder whose name
  is not a slug is no delivery: neither `check` nor `merge-check` reads it.
- The vague-term tables grow in English, Spanish and Portuguese: `correctly`,
  `properly`, `as expected`, `as intended`, `works well`, `appropriately`,
  `relevant`, `usually`, `correctamente`, `adecuadamente`, `funciona bien`,
  `lo antes posible`, `corretamente`, `funciona bem`, `sem problemas`, the
  missing plural and feminine forms, and more. `mínimo` alone left the Spanish
  and Portuguese lists, since "a minimum of 12" is precise; `lo mínimo`, `al
  mínimo`, `mínimo posible` and their Portuguese forms replace it.
- Quality attributes need a fit criterion. Each criterion of a quality
  attribute states a number in its outcome (a strict finding; the 95 of `p95`
  does not count) and says how it is measured (a warning). In a guided
  delivery, `## Quality attributes` names the requirements of the change that
  state a limit, one `- REQ-...: limit` line each; a line that names none is a
  todo before the proposal is approved and an error afterwards. A legacy
  delivery keeps them under its `## Quality attributes` heading.
- Every other criterion whose outcome names no concrete value (a number,
  quoted text, a path, an address or a capitalized name) gets a warning: "then
  the discount is applied" does, "then the total is 27.00" does not. It is a
  heuristic, so it never becomes an error.
- A criterion statement may continue on indented lines; 0.2.0 read only its
  first line.
- `atipspec new` writes `## Intent`, `## Out of scope` and `## Quality
  attributes` into a guided `spec.md`, the last two with `- None`, with
  instructions in comments, and lists them in `baseline.json`. Until the
  proposal is approved, an empty Intent (`TBD`, `TODO` or `...` count as empty),
  an Out of scope or Quality attributes section with no item, or one of those
  sections deleted, is a todo that blocks `proposal` and `accept proposal`; once
  the proposal is approved for its current content it is a warning. Approved
  means a local record of that content: writing `status: ready` by hand lifts
  nothing, and selecting a trust policy does not change that for `proposal` and
  `accept proposal`. A delivery created without those sections only gets a
  warning.
- `proposal` shows how strictly the criteria are checked, `Criteria check:
  strict` or `warnings only (strict_criteria: false in config.yaml)`, notes
  when `criteria_syntax: free` leaves the form unchecked, and lists the
  specification warnings below the approval code.
- The spec workflow asks at most three questions per round, with another
  round while a consequential decision is open; 0.2.0 said "a short round"
  and its documentation five. It recovers the 0.1.0 interview list (actor and
  trigger, happy path, failure paths, data, out of scope, quality attributes
  with a number and how it is measured, conflicts) and asks for requirements
  that meet INVEST, a concrete value in each THEN and a fit criterion for each
  quality attribute. The documentation examples follow the lint, and the
  "Writing criteria" reference lists every check with its scope and level.

- A JUnit report counts only when the run wrote it. `verify` deletes the file
  named in `Report:` before the commands run; afterwards it must exist and be
  modified after that deletion (two seconds of tolerance), or the evidence
  fails with `test report not found` or `predates this verification`. In 0.2.0
  a report planted at that path, or left by an earlier run, passed. The path
  must be one git ignores, such as `.atipspec/tmp/junit.xml`: anything else
  fails `verify` and is a plan error in `check` that blocks the proposal. The
  evidence records the report's path and `fresh: true`; evidence with a report
  but no such mark asks to verify again, and `attest` refuses it.
- New `require_proof` policy, `false` by default and written by `init`: with
  `true` in `config.yaml` or in the trust policy, every criterion under
  `Tests:` needs a `Proof:` entry and its verification a `Report:`, an error
  that blocks the proposal. The trust policy's value cannot be lifted by the
  project. A Proof entry that names several test cases counts as passed only
  when all of them passed; 0.2.0 took the first.
- Review pointers must resolve. A PASS names a test that passed in the current
  evidence's report, a `path:line` or `path:line-line` that exists in a file
  of the candidate, outside `.atipspec/` and `.git` (whatever the case of the
  name where the file system ignores it) and not ignored by git, or in the
  delivery's evidence logs, ignored or not, as
  `evidence/logs/<file>.log:<line>`, or a `path::test` whose file holds that
  name as a word; a `[manual]` criterion may instead describe what was done
  and observed in three words or more.
  `PASS. ok` is an error, and so is a `review.md` without `reviewer:`. While
  the review is stale its pointers are not judged, and while the evidence is
  not current an unresolved one is a todo, since the test it names may be in
  the next run. The dossier shows what each pointer resolved to, a
  `path::test` as a name found in a file. A pointer keeps its leading dot:
  0.2.0 read `PASS. .atipspec/...` as `atipspec/...`.
- `review.md` declares `session: isolated|shared`; a review without it counts
  as shared. A shared review is a warning, and an error with `risk: high` or
  the new `require_isolated_review: true` (in `config.yaml` or the trust
  policy); another value is an error. `atipspec run` stops at
  `needs_decision` before the review when isolation is required and the
  adapter does not declare `isolated_review`, and fails a review that claims
  `isolated` from such an adapter. Rules, workflows, skills and templates say
  "a reviewer in an isolated session" instead of "a fresh context", and tell
  the reviewer to write `shared` when it saw the author's conversation.
- `review_rounds` is applied; 0.2.0 documented it, but nothing read it. It is
  how many reviews a delivery gets per approved agreement, the first included
  (default 3). `atipspec review` counts a review each time it writes a packet
  for another candidate than the last packet's, whatever `review.md` says,
  since the CLI cannot tell a reviewer's verdicts from ones edited
  afterwards; a packet that cannot be built counts nothing. Once
  `review_rounds` reviews are counted and the candidate changed again, it
  refuses, counting nothing, and asks to present `atipspec check` to the
  user. `check` reports the used-up reviews as an error, and takes only the
  review of the last packet `review` counted: a review written without
  running `review` is a todo that asks for it, so skipping the command counts
  no review less. The dossier shows the count. The
  count lives in `review-rounds.json`, written by the CLI, left out of the
  fingerprint and covered by a new Claude Code `deny` rule for its edit tools,
  not for a shell command; without the file, `review` starts again from the
  `review.md` in the folder, as the first review, in a delivery approved
  under a trust policy, and from the next packet in one created before 0.3.0,
  whose `review.md` names a tree of the earlier fingerprint. It starts again
  with a new approved proposal (or spec, for legacy deliveries, where no
  approval covers `review_rounds`). `review`, `status <slug>` and the dossier say `review N of
  M`. `atipspec run` counts its reviews too and stops at `needs_decision`
  once they are used up; `run --max-rounds` now defaults to `review_rounds`
  less one, as each correction is reviewed again, instead of 2, and cannot
  exceed it.
- The dossier shows the code: `report` lists every file changed since the
  base commit (the delivery's own folder aside) with its status, lines and
  whether it is outside the plan's scope, and the diff of those files, so a
  change to `config.yaml`, the contract or a decision shows too, computed on
  the candidate tree that the evidence, the review and the result acceptance
  are bound to. The diff, there and in the review packet, shows the stored
  content: no textconv filter, and a text file that a local attribute marks as
  binary, or UTF-8 text with a NUL byte, which git alone shows as binary, is
  shown as text, each NUL as `␀`; a byte that is not UTF-8 shows as `�`
  instead of stopping `report`, `deliver` and `review` with an error. The
  dossier names the binary files the candidate adds or changes, to inspect
  before accepting. JSON and HTML keep up to 200 KB of diff,
  markdown up to 50 KB, with the full diff's size and sha256 when cut. It also
  shows the reviewer and the session, with a warning when shared. The archived
  receipt keeps the files and the diff's size and sha256, not its text;
  receipts written before keep rendering.
- Renaming a task no longer invalidates its work. Task completion is bound to
  the task without its title, and the fingerprint that evidence, reviews,
  attestation, the result acceptance and the runner compare reads each task
  heading of a delivery plan reduced to its id (`### T1:`), so a renamed task
  leaves them current, in a fresh clone such as CI too. Records keep one
  tree.
- A test report tracked by git fails with a message that says so and how to
  untrack it.
- `proposal` shows an `Evidence check:` line: whether Proof is required and
  whether the review must come from an isolated session.

- `risk` in a guided delivery's `spec.md` now changes the gate; in 0.2.0 it
  only chose the runner's roles, so its "checks scaled to risk" did not reach
  `check` or the review. `low`: a criterion whose test named in `Proof:` passed
  in the current evidence needs no reviewer verdict (`review.md` is still
  required, a `FAIL` still blocks and a criterion that is not under `Tests:`,
  such as a `[manual]` one, still needs its verdict), and removing a
  requirement (marked `[remove]` or deleted from `specs/`), even a listed one,
  or changing `contract.md` is an error; the
  requirements compared are those `specs/` held at the delivery's base
  commit. `normal`: as before. `high`: the plan declares a
  `scope` and a file outside it is an error even with `strict_scope: false`,
  every criterion under `Tests:` names its test in `Proof:` with a `Report:`
  (an error that blocks the proposal), and the review comes from an isolated
  session. The level is part of what the proposal's approval hashes, so the
  human approves it with the proposal and changing it voids that approval; no
  approval is added. `proposal` shows `Kind: ... · Risk: ...` with what the
  level asks, `check` notes it, the review packet states it and the dossier
  shows it, with `NOT NEEDED` and the reason for each criterion `low` takes
  from its named test. A value other than the three is an error.
- `atipspec new --kind fix` creates a guided fix (`schema: 2`), approved with
  one proposal and without an accepted contract, like a feature. Its
  `spec.md` states the defect under `## Defect` (`Observed:` and `Expected:`
  required, `Reproduction:` advised) and lists under `requirements` the
  accepted requirement it corrects in `specs/<capability>.md`, where the model
  adds the regression criterion or rewrites the one that let the defect
  through. A requirement that `specs/<capability>.md` did not hold at the
  delivery's base commit, nor received since through the integration branch
  or a delivery archived in the branch after the base, is an error, unless no living spec
  held a requirement (an info); neither the working file nor `baseline.json`
  changes that list, and the capability is the one `spec.md` names. A fix
  removes no requirement and adds, changes or deletes none it does not list,
  in its capability or in another one's living spec, and at least one
  criterion of the corrected requirements goes under `Tests:`. `merge-check`
  blocks a fix whose requirement was not in the living spec at the merge base
  nor written by an earlier delivery of the branch. Its plan has one task and
  a `## Final verification` with the contract's commands and a placeholder for
  the command that runs the regression test. The living spec gets only the corrected behavior; in 0.2.0 a fix
  added a new requirement with the defect's story to it. `proposal` shows
  `Corrects: REQ-... (accepted requirement)`. The flow takes about ten
  commands: `new`, `fix`, `proposal`, `accept proposal`, `task-done`,
  `verify`, `review`, `report`, `accept result`, `deliver`. The fix workflow
  no longer asks for a `[<slug>:T1]` commit or a trust policy to deliver.
- Lead time: wall-clock hours from a delivery's creation (`created`, written
  by `new`) to the acceptance of its result, or to now until then.
  `max_age_hours` defaults to 8 instead of 48, and its warning, which only
  `status` showed, is now in `check`, and so in the dossier's checks, from the
  draft on; below the limit `check` shows the lead time as an info. The clock
  stops when the result is accepted. `status` shows each
  open delivery's lead time and each delivered one's. The dossier and the
  receipt carry `kind`, `risk` and `lead_time`; under a policy, the lead time
  in `check`, `status`, the dossier and the receipt ends at the latest signed
  acceptance. `pilot record` no longer requires
  `--lead-hours` for the `atipspec` cohort: it reads them from the archived
  receipt, or from the records archived with a 0.2.x delivery, records
  `lead_hours_origin`, and refuses rather than estimate. The `baseline`
  cohort still needs them measured.
- `atipspec run` with `risk: high` or `require_isolated_review` and an adapter
  without `isolated_review` stops at `needs_decision` before calling any role,
  instead of after the implementation.
- The working-tree fingerprint keeps the git index's time on the temporary
  copy it hashes from, so a file rewritten with the same size in the second
  the index was written is read again instead of taken from the index: before,
  evidence or a review could be bound to the file's previous content, and
  `verify` could call its own run stale.
- A path with characters git quotes, such as `src/reset/café.py`, is read as
  written: before, the scope check took it for a file outside every glob, and
  the contract check and the audit left it out.

- Integrating another delivery no longer voids an open one's approval. A
  guided proposal's approval (subject version 2) hashes of its capability's
  living spec only each requirement the delivery lists, apart; of
  `teams.json` only the capability's owners and `integration`, under a trust
  policy too; and of `spec.md` everything but `status` and `ticket`. A
  requirement it does not list is not part of the approval: `check` and
  `merge-check` block a change of one. In 0.2.0 a merge of main voided every
  open approval of the capability. The same holds for `task-done` records,
  signed approvals and review round counts; drift messages name the part that
  changed, such as `.atipspec/specs/auth.md REQ-001`. What the integration
  branch brought is not the delivery's change, as in the diff of a pull
  request: the files and the requirements that changed between the commit
  where the delivery's base meets that branch and the merge base of `HEAD`
  with it, a file only while the delivery has not changed it since, whether
  main merged, squashed or rebased the other deliveries. Changing a file
  main brought since, putting it back as the base had it included, in the
  index or not, is the delivery's change: it counts in the scope, the review
  packet and the dossier show it against that merge base, as a pull
  request's diff does, and `check` warns when the delivery undoes there, in
  whole or in part, what main changed, read from the two diffs: a line main
  added that the delivery takes out or rewrites, or one main took out that
  the delivery puts back where it was, or anywhere when main left no such
  line in the file. The integration branch is `integration` in
  `teams.json`, or the first of `refs/remotes/origin/HEAD`, `origin/main` and
  `origin/master` that resolves; under a trust policy only the policy's new
  `integration` key.
  Without a ref nothing is attributed, nor when main holds the delivery's own
  folder. `check` and the proposal's diff compare the living spec with what
  main holds, and the files the integration branch brought are neither
  outside the plan's scope nor in the review packet's or the dossier's diff,
  which list them apart. A change main made outside a delivery, such as a
  hotfix, counts as brought too, as in a pull request's diff.
- Records carry `subject_version`: local approvals, `task-done` records,
  signed approvals, review round counts and runner checkpoints. One without it
  is compared with the version 1 subject it was made for, and a provider
  review that carries a version 1 marker still counts.
- `atipspec ids <capability>` prints a short prefix, `REQ-AUTH-7KQ2M-001`: a
  five-character Crockford base32 token, shared by the requirement and its
  criterion, that no ID in the living spec, the deliveries, the archive or
  the refs of `teams.json` uses, and asks to number the delivery's further IDs
  with it (`-002`, `-003`). 0.2.0 printed a 32-character token. Its IDs stay
  valid. The spec workflow and template say to run it once per delivery.
- `new --ticket` takes a key (`SHOP-12`), an issue number (`#42`) or an https
  URL and refuses free text. With `ticket_url` in `teams.json` (`{ticket}`
  where the key goes) the ticket is a link in `status`, `team`, the proposal,
  the dossier (`ticket_url` in its JSON; an HTML link only to https) and
  `merge-check`. It is not part of the proposal's approval.
- `merge-check` lists each delivery the branch touches with its state and
  ticket, a table in `--format markdown`, so the pull request's check shows
  them. The deliver skill tells the agent, when the user asks for a pull
  request, to put the ticket and `atipspec report <slug> --format markdown`
  in its description.
- `status --format json|markdown`: the project's state as data, or tables for
  a pull request; `status` still exits 0.
- `system:` in `config.yaml` works with guided deliveries: `new` pins the
  system repository's `contract.md`, and its `glossary.md`, with
  `contract-pin`, and their context reads them from that commit. 0.2.0
  refused every guided proposal while `system` was set. Without the pin,
  `check` names the `contract-pin` command; `contract-pin --repository system`
  needs no `teams.json` entry. The proposal lists the pinned contracts.
- `teams.json` accepts `refs` ending in `*` (`refs/remotes/origin/delivery/*`),
  `integration` and `ticket_url`; `atipspec team --fetch` fetches the remotes
  those refs name without prompting for credentials, and the board says when
  the repository last fetched. Reading the refs never fetches. `teams.json`,
  `team`, `contract-pin` and `ids` are now documented.
- Correction of 0.2.0, whose migration tooling no command reached:
  `spec-bind` now imports a document with an `Acceptance Criteria` section,
  keeps the original in the delivery's `sources/`, adds
  `## Import review notes` and refuses a generated ID that names another
  requirement. The new `atipspec migrate <slug> [--apply]` shows how a legacy
  delivery becomes a guided one and writes it with backups; it approves
  nothing and refuses legacy fixes.

- Provider mode attests evidence only from a trusted workflow outside the
  candidate repository. In a pull request GitHub runs the workflows the pull
  request carries, so 0.2.0's evidence workflow, which had to live in the
  candidate repository, could be rewritten by the change it attested. The
  policy's `[attestation] signer_workflow` must now name a workflow of another
  repository of the same organization, compared without case, and
  `signer_digest` pins its commit; `owner` becomes optional and must match the
  repository's organization when set, and `[provider] kind` must be `github`.
  A policy that breaks any of these does not load, and says why. The worker
  runs `gh attestation verify` with `--repo`, `--signer-workflow`,
  `--signer-digest`, `--source-ref refs/pull/<number>/merge` and
  `--deny-self-hosted-runners` (`allow_self_hosted_runners = true` lifts the
  last one), fails closed without the PR number, and requires each evidence
  record's `head` to be the commit it checked out.
- `enterprise-init` replaces `github-evidence.yml` with
  `github-evidence-trusted.yml`, the reusable workflow for the trusted
  repository, and `github-evidence-caller.yml`, which each candidate
  repository runs on `pull_request` at the pinned commit. 0.2.0's workflow
  checked out the merge commit, kept the evidence committed to the branch and
  attested every `evidence/*.json`, so a committed record could be attested.
  The trusted workflow checks out the pull request's head and deletes the
  committed evidence (`atipspec.verify.clear_evidence`); a `produce` job runs
  the Verify commands without an OIDC token or attestation permission, and an
  `attest` job, which runs no candidate command, attests only the records
  `atipspec.attestation.records_to_attest` accepts: one passing record per
  verified task of each active delivery, written on that head and tree. It
  downloads them by the artifact's ID, since a job the pull request adds to
  the caller can replace an artifact of the same name in the run.
  `ADOPTION.md` gives the worker's commands, which take only the `evidence/`
  folders of the run attempt's artifact, `atipspec-evidence-<attempt>`, since
  the caller can upload others to the same run, and says what an attestation
  does not prove: code under test can fake its own results while it runs. For
  ssh mode it says to clear the committed evidence before the producer
  verifies and before the collector restores its records, since `attest`
  signs the record that finished last.
- In ssh mode the product approver confirms the delivery owner:
  `atipspec approve <slug> spec` needs `--owner`, the `owner` `spec.md`
  declares, and signs it with the approval; `--owner` is refused in other
  phases. A spec approval that confirms no owner, or another one, does not
  count, and `check` and `verify --policy` name the command. 0.2.0 excluded
  from the later phases whatever owner the author wrote. In both modes the
  later phases exclude the owner whatever the case: an owner written
  `Engineering` is the identity or account `engineering`. Under a policy the
  owner is written in ASCII letters, digits, `_`, `.`, `@` and `-`, as
  identities are: `check` and `approve` refuse one that only reads as an
  identity, with a Cyrillic letter or an invisible character in it.
- Windows. AtipSpec reads CRLF line endings as LF wherever it hashes a file or
  checks a signature: an approval's subject, signed approvals and evidence
  records, command output logs, test report copies and the installed skills it
  compares with its own. What is approved, accepted or verified in a checkout
  with `core.autocrlf` (the Git for Windows default) no longer looks changed
  on Linux or macOS, nor the other way round, and neither does the copy of a
  report a test tool on Windows wrote with CRLF, which git commits with LF.
  Every text file AtipSpec reads or writes, and the output of `git`, `gh` and
  the Verify commands, is UTF-8, and what it writes uses LF;
  `tests/test_portability.py` checks the package for it. On a pipe the CLI
  writes UTF-8 whatever the code page, so a spec with `→` no longer ends in an
  encoding error. Evidence and the receipt record paths with `/`. A plan's
  `Report` is refused on every platform when Windows reads it as absolute or
  outside the project (`/x`, `C:\x`, `..\x`). Outside POSIX, `atipspec run`
  refuses before it reads the delivery or writes anything and says to use
  Linux, macOS or WSL, or the guided conversation. CI runs the suite and the
  smoke test on `windows-latest` with Python 3.11 and 3.13, and on Linux the
  suite again with text written as Windows writes it, CRLF where no newline is
  named (`python -m tests.windows_text`). On every platform the suite's
  repositories check text out with CRLF, as Git for Windows does by default.

- The documentation describes the guided flow the code runs. The new page
  "Guided delivery, end to end" (`flow/guided.md`, in the navigation) follows
  one change through the three human decisions, every command the assistant
  runs, what the CLI checks and which files each step writes. The quick start,
  the spec, plan, build, review and deliver pages, how it works, the home
  page, clients, teams, design and the artifacts, configuration and layout
  references teach the guided format: requirements and scenarios in
  `specs/<capability>.md`, the proposal, `task-done`, the final verification
  and the result's acceptance. The embedded `spec.md` format, `accept
  spec|plan`, `approve_plan`, commit markers, `ids --legacy` and `migrate`
  moved to the new "Legacy deliveries" reference, and the execution adapter
  page into Reference. The CLI reference has a section for each of the 38
  commands with every option, who runs it, what it writes, when it refuses
  and its exit codes, and an environment table.
- Corrected claims of the 0.2.0 documentation that the code did not hold: a
  task is done when a commit carries `[slug:Tn]` (only in a legacy delivery;
  guided deliveries record it with `task-done`), "git is the state machine",
  `deliver` requires a trust policy (without one it requires the recorded
  acceptance of the result), stop point 2 is the merge (it is the result's
  acceptance; the merge follows the repository's policy), a person runs
  `accept` and the model never does (the assistant records the human's
  decision), the contract is required to start every delivery (only legacy
  ones), and the quick start's `### REQ-001` in a guided `spec.md`, which
  `check` rejects.
- `tests/test_docs.py` keeps the documentation with the code: every command
  and option that the English pages, README, CONTRIBUTING, the installed
  framework and skills and the CLI's own messages cite exists; the CLI
  reference covers every command and option; every page is in the navigation;
  the versions in `pyproject.toml`, the package, README, the CHANGELOG and the
  installation banner agree; `config.yaml`'s reference lists every key; a list
  of retired claims stays out of the English pages and the installed text;
  and the Spanish and Portuguese pages translate every page, and only
  those, with the same commands and options and the same CLI reference.
- `atipspec new` writes a guided `spec.md` from the installed
  `templates/spec.md`, which now is the guided spec (`schema: 2`,
  `requirements`, `risk`) with a comment on the format of `specs/`; the
  template taught the embedded format, which `new` no longer creates. Its
  `plan.md` says where the IDs of `Covers:` and `Tests:` come from instead of
  showing `REQ-001` and `AC-001`.
- CLI messages name what the guided flow needs. A guided draft without
  requirements asks to write them in `.atipspec/specs/<capability>.md` and
  list their IDs, or to run `spec-bind`, instead of `### REQ-001` in
  `spec.md`, and one that lists IDs the living spec lacks gets only the
  error that names them; a requirement without criteria asks for a scenario there; a
  guided plan without tasks asks for Tests or Manual and a final
  verification. A problem in a living spec names that file and line, in
  `check` and `audit`, instead of `spec.md line N`. The final verification's
  evidence is judged once, after the tasks, so a task still to record comes
  first in `Next:` and a missing or stale run is reported once. `ship` names
  the real stop points: the proposal's approval before building and the
  result's acceptance before `deliver`. `task-done` prints the record it
  wrote, relative to the project, and the next action. `deliver`'s help says
  it archives an accepted delivery; `team --json` and `contract-pin`'s
  arguments have help, and `review`'s says that each changed candidate counts
  a round, whether its review passed or not. Without git, `check` and `init`
  say the base commit, contract rules and evidence freshness need it.
- The installed rules and spec workflow say to leave a legacy delivery's
  embedded requirements in place and convert one only with `atipspec migrate`
  when the user asks; the build workflow says commit markers count only in
  legacy deliveries; the umbrella skill lists `ids`, `spec-bind`,
  `task-done`, `report` and `merge-check`.
- Closing review. `check --json` works again (a set in the report broke it).
  `merge-check` reads paths with `-z`, so a decision or living spec whose name
  git quotes is judged; locally it also blocks a receipt changed after its
  archive commit, one removed and added again, unless a revert of the archive
  commit reopened the delivery in between or an earlier archive added that
  receipt, and one whose code neither its archive commit nor that commit's
  parent holds. A local receipt is still not authenticated: a history
  rewritten coherently, or a reopening faked by hand, passes, and only a trust
  policy checks the delivery again. `merge-check` shows the channel `accept`
  declared for each approval, which is not who approved, and blocks code a
  branch changes that no delivery it archives or leaves open changed after
  its base commit, also when it only removes deliveries, unless
  `exempt_paths` on the target branch exempts it (see the closing decisions
  below). Without `integration` in `teams.json`, the
  integration branch is the first of `origin/HEAD`, `origin/main` and
  `origin/master` that resolves, so a CI checkout without `origin/HEAD` hashes
  approvals as the developer's clone does when that branch is main or master;
  for another name, set `integration`, and `status` and `audit` warn when
  `origin/HEAD` names one and `integration` is not set.
  `accept <slug> proposal` starts the review round count, and a count deleted
  afterwards makes `review` refuse and `check` fail until the human decides.
  `ship` stops when the rounds are used up. A guided draft's `check` lists
  what the plan and the contract still lack, and the proposal shows the plan's
  and the contract's warnings, the policies `config.yaml` changes since the
  base and the capability decisions the implementation follows. Without git, a
  guided draft's `check` is red and `new` warns. `require-command` accepts the
  command followed by more arguments, but not by a control operator, a
  redirection or a command substitution, such as `|| true` or `| tail -1`,
  that can hide its failure, nor, on Windows, by a `cmd.exe` metacharacter;
  arguments that narrow the run still count. Verify
  commands no longer get the SSH agent, CI job tokens or OIDC request tokens.
  A blocker finding's message no longer suggests a deferral that only a trust
  policy allows; a guided spec without `schema: 2` is an error; a hook in the
  project's Claude Code settings that can answer the prompt lowers the channel
  to `assistant`; build and explore print the rules without the approval
  protocol, and the rules on approval records, statuses and commits are now
  among those every phase prints.
- Closing simplification. What the integration branch brought is attributed
  with the merge base alone, as a pull request's diff does: the receipts of
  the deliveries main integrated no longer have to vouch for it, so a merge, a
  squash or a rebase on main, a fresh clone or a CI checkout attribute alike,
  and a hotfix main made outside a delivery is accepted with the rest of main.
  The proposal's approval hashes only the requirements the delivery lists,
  and a requirement changed without being listed is an error at every risk
  level instead of a warning, as `merge-check` blocks it. A receipt records
  the text of each requirement `deliver` wrote, which `check` and
  `merge-check` compare with, and only the deliveries archived in the branch
  count; the proposal no longer asks the human to check merges or the commit
  that last changed the living spec. `merge-check` follows the full history
  when it looks for the commits that added a receipt, so a receipt a merge
  takes from another branch is judged like one removed and added again. The
  warning about an integration branch a CI checkout would not find also asks
  to declare it in the trust policy that judges the merge.
- Closing decisions. `merge-check` blocks a branch that changes files outside
  `.atipspec/` that no delivery archived in it or open at its head covers,
  instead of warning. A delivery covers the files its dossier shows: those
  that changed between its base commit and the head, and those the
  integration branch changed that the branch holds otherwise, but not those
  the branch had changed before that base, so code committed before `atipspec
  new` is outside it, in a file the delivery changes again too, and so is a
  change of a target branch other than the integration branch that the
  branch puts back as the base had it. The dossier is the one the human
  accepted: when a delivery puts back what the integration branch changed,
  the acceptance of its result also hashes the merge base its dossier shows
  those files against, so taking that branch in again afterwards voids it,
  even with the tree kept (`git merge -s ours`); an archived delivery covers
  the files its receipt lists (under a policy, those its dossier shows at the
  commit it was delivered from), less those the target branch changed after
  the commit that archived it, which the branch takes back, whatever
  `integration` the branch names afterwards. A delivery archived in the branch
  whose base commit is not in the history of `HEAD`, as after a squash of the
  branch, blocks with that commit named, and the result says it did not look
  for code outside the deliveries. Only the files
  that `exempt_paths`, a new list of globs in `config.yaml` (empty by default,
  written by `init` and validated by every command), matches pass, and client
  files that hold only what AtipSpec installs. It reads the list from the
  target branch (`--base`), never from the branch it judges, so a branch
  cannot exempt itself; the result lists the files it let through, and warns
  when the branch changes `exempt_paths`. Which files need no delivery is the
  user's decision: the rules tell the agent to change `exempt_paths` only when
  the user asks, and no approval hashes it, so setting it on main sends no
  open delivery's proposal back to draft. The Claude
  Code rules also ask before `Edit` on `.github/workflows/**`, `.gitlab-ci.yml`
  and `.claude/settings*.json`, so the agent does not change the CI that runs
  `merge-check`, or the rules themselves, without the human; `audit` and the
  rules' state check them, and `audit` names the rules missing.
  `review_rounds` counts every review, the first included (default 3), and
  every output says `review N of M`. One fingerprint, with the task titles of
  every delivery plan reduced to their ids, replaces the pair of trees
  (`tree_without_titles`, `packet_tree_without_titles`), so a recorded tree
  holds exactly while the fingerprint is the same. `check` and the proposal
  compare a delivery's living spec with the one its base commit holds, at
  every kind and risk, and `new` refuses to start while that living spec has
  changes not committed; a delivery created before 0.3.0 still compares with
  its `baseline.json`. `require-command` does not count, on Windows, a line
  with a `cmd.exe` metacharacter (`&`, `|`, `<`, `>`, `^`, `%`, a double
  quote) after the command, as `cmd.exe` reads quotes otherwise than sh.
- Closing trial. The framework in `.atipspec/framework/`, whose rules and
  workflows every phase prints to the agent, must hold what the installed
  version installs, as the client skills do: a file changed, missing, or
  added and not ignored by git is an error in `audit`, in `check`, where it
  blocks the proposal, the tasks, the build and the review, and in
  `merge-check`, until `atipspec install --update`, which now also removes
  the framework files the version does not install; the rules tell the agent
  never to edit it. `merge-check` shows more without blocking more: it warns
  when the branch relaxes a policy of `config.yaml` against the target branch
  (`strict_scope`, `strict_criteria`, `criteria_syntax`, `review_rounds`,
  `max_tasks`, `max_requirements`, `max_age_hours`, `require_proof`,
  `require_isolated_review`, `trust`),
  listed as the proposal lists its policy changes, and when it adds, changes
  or removes `overview.md`, `glossary.md` or a decision, with each decision's
  status, since the agent reads them as context and no delivery's approval
  covers them, and when it changes `adapter.json` (the program `atipspec run`
  executes, and whether its reviews count as isolated) or `teams.json`; when the branch changes the contract or a decision that
  affects it, the result shows the contract's acceptance and its channel. A
  delivered branch that takes the target branch in is told to reopen the
  delivery (revert its archive commit, then verify, review, accept and
  deliver it again) and to take the target branch in before `deliver`,
  instead of reverting the files, which blocked again; the error for code
  outside any delivery is two sentences; `new`, with the living spec changed
  and not committed, says to discard the changes or make them in the
  delivery, no longer to commit them, which `merge-check` blocks; `status
  <slug>` shows the recorded approvals with their channel; and a guided
  draft with nothing missing asks only to present the proposal. The client
  page no longer says that the `ask` rules for the CI and the settings stop
  redirections: with Claude Code 2.1.296 in `acceptEdits` mode, a Bash command
  the settings allow wrote to `.github/workflows/` with a redirection without
  asking, so the protection that holds is `merge-check`. `enterprise.md` and
  `ADOPTION.md` suggest an `exempt_paths` list to start from, and say that
  each entry is code no human approves in a delivery.

### Updating to 0.3.0

Install the new package and run `atipspec install --update` in each project: it
refreshes the framework and skills and merges the Claude Code permission rules
into `.claude/settings.json`. Until then, local approvals are recorded with
channel `assistant`, `audit` warns, and `audit`, `check` and `merge-check`
fail on the framework, which must be the installed version's; pin the same
version in the CI that runs `merge-check`. Customized framework files are
replaced, and files added to the framework are removed. Scripts that ran `atipspec accept`
without a terminal must pass `--code` with the code `proposal` or `report`
shows. Guided deliveries approved only with `accept spec` and `accept plan`
return to draft: present `atipspec proposal <slug>` and approve once. Records
written by 0.2.x stay valid while their content does not change and show
`channel not recorded`. A contract accepted in 0.2.x by its status alone shows
as accepted without a record: present `atipspec proposal contract` once and
record `accept contract --code <code>`; until then legacy deliveries, fixes
created before 0.3.0 included, cannot enter `spec` or `fix`, `merge-check` blocks a branch that changes the
contract or a decision that affects it, and `context` loads contract decisions
by their status as before. A contract still in draft has no accepted decisions:
`context` leaves out those that affect it, or that have no `affects`, until
its acceptance is recorded. `install --update` rewrites the framework files and
`.claude/settings.json`, which are part of the tree hash: as after any change
to the tree, the evidence and review of a delivery in progress become stale,
and a result accepted but not yet delivered must be presented again. Deliver
accepted results before updating.

Guided drafts created with 0.2.0 have an empty `## Intent`, which now blocks
their proposal: fill it before presenting them, and add `## Out of scope` and
`## Quality attributes` (`- None` when nothing applies) to clear the warnings.
For a delivery whose proposal is already approved, and not changed since,
an empty Intent and those sections are only warnings, and no approval becomes
outdated: the lint reads the files, it changes none. Settle them the next time
that proposal changes; editing `spec.md` only for them voids its approval.
Projects that keep `strict_criteria: false` see the new lint findings as
warnings.

For each open delivery: run `atipspec verify <slug>` again if its plan uses a
`Report:`, after moving that report to a path git ignores, such as
`.atipspec/tmp/junit.xml` (in a guided delivery that edits the approved plan,
so the proposal is presented again). Run `atipspec review <slug>` again if its
`review.md` has pointers that are not a test of the report, a `path:line` or a
`path::test`, or has no `reviewer:`; the reviewer now also declares
`session: isolated|shared`, and a review without it is a warning (an error
with `risk: high`). `require_proof` and `require_isolated_review` are `false`
unless set, so they change nothing until a project or its trust policy turns
them on; `install --update` lists them as not set. `install --update` also
adds the `deny` rule for `review-rounds.json` and the `ask` rules for the CI
workflows and the Claude Code settings; until then `audit` reports the Claude
Code rules as partial, naming the missing ones, and approvals record channel
`assistant`. The fingerprint now leaves the task titles of every plan out, so
the trees 0.2.x recorded no longer match: a delivery in progress runs
`atipspec verify <slug>` and `atipspec review <slug>` again and, if its result
was accepted, presents `atipspec report <slug>` for the result's acceptance
again. Its reviews are counted from the first packet `atipspec review` writes
after the update: the `review.md` written before names a tree of the earlier
fingerprint, never this candidate, so it is not counted. `review_rounds` now counts
every review, the first included: a `config.yaml` that 0.2.x wrote with
`review_rounds: 2` allows two reviews, one fewer than the default 3, and
`install --update` lists it; raise it when no guided delivery is between its
proposal and its result. A `run --max-rounds` above `review_rounds` less one
is now an error. A guided proposal's
approval is hashed in version 2 from now on; records written before keep
their version 1 hash and stay valid until their content changes, as before.

A fix created before 0.3.0 (no `schema: 2` in its `spec.md`) keeps its legacy
flow until it is archived: the contract's acceptance to start, its embedded
requirement, `accept <slug> spec` and no plan acceptance; the new fix workflow
says so. Fixes already archived keep the requirement they added to the living
spec; clean it with a delivery when it matters. A delivery, legacy ones
included, that set `risk: high` by hand now needs a declared scope, a `Report:`
and a `Proof:` entry for every criterion under `Tests:` (configure the test
command to write JUnit XML, such as
`pytest --junitxml .atipspec/tmp/junit.xml`) and an isolated review; one with
`risk: low` stops needing verdicts for criteria its named tests prove, and
cannot remove a requirement. `check` notes the level. Projects keep the `max_age_hours: 48`
that `init` wrote, and `install --update` lists it; to adopt 8, edit
`config.yaml` when no guided delivery is between its proposal and its result,
since the proposal's approval hashes that file. Receipts written before keep
rendering without kind, risk or lead time.

Every command but `init` now stops on a `config.yaml` value 0.2.x ignored or
misread: a boolean written as `no` or `yes`, `review_rounds: 0`, or a word
where a number goes. The message names the key; set a valid value.

Existing projects keep `strict_scope: false` and `strict_criteria: false`,
which `init` wrote out. To adopt the strict values, set both to `true` when no
guided delivery is between its proposal and its result: `config.yaml` is part
of what a proposal's approval hashes. A plan with `scope: []` in a strict
project needs its scope, and its approval again. Replace a copied
`github-local.yml` or `gitlab-local.yml` with the new examples
(`atipspec enterprise-init --out <new directory>`) and run the project's tests
in their own job. `merge-check` blocks a branch that changes code with no
delivery, or with code it committed before `atipspec new`: before you
require its job, list in `exempt_paths`, in the target branch's
`config.yaml`, the files no delivery needs to govern, such as `"docs/**"`
(`install --update` lists the key as not set). The pull request that adds or
replaces the workflow file is such a change: merge it before you require the
job, and make a later change to that file, such as a new pin, in a delivery,
or list that file alone in `exempt_paths` first if the user decides it needs
none; `.github/**` would let a branch change every workflow with no delivery.
No approval hashes
`exempt_paths`, so setting it voids no open proposal; a branch that takes the
change in verifies and reviews again, as after any change main brings. `atipspec new`
refuses while the capability's living spec has changes not committed: discard
them, or set them aside and write them back in the new delivery; committed on
their own, outside a delivery, `merge-check` blocks them. Before relying on `merge-check`, merge the branches that
already archive a delivery with 0.2.x, or revert their archive commit and
deliver again: their receipts have no `code_tree`. After `deliver`, change no
code on the branch and do not bring the target branch into it; bring it in
before the final verification. Organizations with a trust policy add `trust:
required` to `.atipspec/config.yaml`, protect it with CODEOWNERS, and run
`merge-check --policy` on the protected worker; commit the archive on its own
right after `deliver`, since `merge-check` checks the delivery again at the
commit before the archive commit. A worker that already passes a policy to
`merge-check` without `trust: required` now blocks locally accepted receipts.

So that integrating another delivery does not void open approvals, work with
one branch per delivery and, when the integration branch is neither main nor
master, set `integration` in `teams.json`, such as
`"refs/remotes/origin/develop"`: a CI checkout has no `origin/HEAD`, so
without it CI finds another branch, or none, and `status` and `audit` warn
about it; under a trust policy add `integration` to the policy. Approvals made
before the update still hash the living spec whole:
taking main in voids them once, and the next approval uses version 2. In an
open guided delivery, a requirement changed in `specs/` without being listed
is an error at every risk level: list it under `requirements` in the delivery
that writes it, or restore it, before presenting the proposal. With
`system:` set, pin the system contract in each open guided delivery once:
`atipspec contract-pin <slug> system-contract --repository system --ref HEAD
--path contract.md` (and `system-glossary` with `--path glossary.md`), which
voids its proposal's approval. Scripts that passed free text to `new
--ticket` pass a key, an issue number or an https URL; tickets already in
`spec.md` are shown as they are.

Organizations in provider mode: create a repository of the organization for
the evidence workflow, protect it, and, if it is private or internal, open its
Actions access to the organization's repositories; copy
`github-evidence-trusted.yml` there as `.github/workflows/atipspec-evidence.yml`
with `ATIPSPEC_PACKAGE` and the actions pinned; set `signer_workflow` to it and
`signer_digest` to that commit in the policy, drop `owner` or leave it as the
organization, and pin the policy's new SHA-256. Until then the policy does not
load and the gate fails closed. In each candidate repository replace
`.github/workflows/atipspec-evidence.yml` with `github-evidence-caller.yml`
calling the same commit, and on the protected worker delete the committed
evidence and download the latest successful run's artifact before `check` or
`deliver` (`ADOPTION.md`). Organizations in ssh mode: for each open delivery
the product approver signs the spec again with `atipspec approve <slug> spec
--owner <owner> ...`. On Windows nothing needs doing; an approval made there
with CRLF files before the update shows as changed once and is approved
again.

Run `atipspec install --update` also to get the guided `templates/spec.md`,
the updated rules, spec and build workflows and the umbrella skill; deliveries
already created keep their `spec.md`. Scripts that read the path `task-done`
printed now get `AtipSpec: T1 of <slug> recorded as implemented (progress, not
verification) in <path relative to the project>` and a `Next:` line. Two
pages of the site moved: `/execution-adapter/` is now
`/reference/execution-adapter/`, and the Spanish guided page `/es/guided-flow/`
becomes `/es/flow/guided/`.

## 0.2.0 — Guided workflow and conversational approval

- Human approval stays in the assistant conversation. The agent presents the
  agreement and offers approval, changes or cancellation using the client's
  selector when available, or a plain reply. After explicit confirmation, it
  records acceptance and continues; the user need not run approval commands or
  edit statuses. Contract approval can include the listed architecture decisions.
- Guided deliveries combine behavior, implementation approach and test strategy
  in one reviewable proposal. `atipspec proposal <slug>` presents the agreement
  and specification diff; `accept <slug> proposal` records approval of its content.
  The reviewed result requires separate human acceptance with `accept <slug> result`.
  Changed agreements require renewed approval.
- New feature deliveries reference canonical requirements in `.atipspec/specs/`.
  `spec-bind` installs complete requirements and their delivery references without
  creating empty capability documents. Scenarios support GIVEN/WHEN/THEN, AND/BUT,
  manual criteria and invariants, including Spanish and Portuguese step words.
- `task-done` records implementation progress without requiring a commit per task.
  Shared final verification runs against the finished candidate; targeted task
  checks remain available during development. Local result acceptance permits
  archiving without signatures. External trust policies retain their authenticated
  acceptance requirements; commit, push, merge and deployment follow repository policy.
- Guided skills define responsibilities for the guide, analyst, designer, tester,
  implementer and reviewer, with checks scaled to risk and explicit disclosure
  when independent review is unavailable. (Corrected in 0.3.0: in 0.2.0 `risk`
  only chose the roles and instructions of `context --role` and `run`; no gate
  check depended on it until 0.3.0.)
- An optional POSIX process runner supports configured execution adapters,
  checkpoints, budgets, bounded correction rounds and explicit recovery after
  interruption. It requires proposal approval and does not approve results itself.
  It is a foreground runner, not an installed background service; live coding-client
  integration still requires a wrapper and validation.
- Team coordination adds capability ownership, concurrent identifiers and
  integration checks. Migration tooling converts legacy embedded deliveries,
  which remain supported. (Corrected in 0.3.0: no command reached the
  migration code in 0.2.0; 0.3.0 adds `spec-bind` imports and
  `atipspec migrate`.)
- Updated workflows, skills, CLI guidance and documentation to consistently
  distinguish the human's decision from the agent's recording of that decision.
  (Corrected in 0.3.0: the spec templates still said a person runs `accept`,
  several pages that the model never runs it, and most pages taught the 0.1.0
  flow; see the 0.3.0 notes.)

### Updating existing projects

Install the new package, then run `atipspec install --update` in each project to
refresh its framework and installed skills. The agent can perform this update.
Inspect customizations first: the update replaces framework and skill files that
differ from the package. Reload cached client skills or start a fresh session.
Local acceptance detects content drift; it does not authenticate human identity.

## 0.1.0 — First release

Initial version of AtipSpec, prepared for new projects.

- One command, one skill and one workflow per phase. `atipspec explore|spec|plan|build <slug>`
  check what the phase requires and refuse with one line while a step is missing;
  otherwise they print the workflow, the shared rules (`framework/rules.md`) and the
  context. `review` refuses until every task is committed with fresh evidence;
  `contract` and `curate` print their workflow; `ship` names the next phase.
- `atipspec accept <slug> spec|plan` and `atipspec accept contract`: a person
  accepts, the command sets the status and records a hash of the accepted content,
  and `check` sends the delivery back to draft when the spec or the contract changes
  afterwards. The model never sets `ready` or `accepted` and never runs `accept`.
  `atipspec build` refuses until the plan is accepted when `approve_plan` is on.
- `init` warns when the repository has no `.gitignore`, because untracked build
  caches change the working tree and make evidence stale.
- Trusted acceptance in two modes: an SSH mode using an external organization
  policy, signed CI evidence and content-bound human approvals by role; and a
  provider mode (`schema = 2`, `mode = "provider"`) where the protected worker
  reads product, engineering and QA approvals live from the PR or MR and verifies
  each CI evidence record with a GitHub artifact attestation through a pinned
  `gh` — no human, CI or collector key to enroll. `check`, `deliver` and `report`
  take `--number` or `ATIPSPEC_PR_NUMBER`. `enterprise-init` writes the provider
  policy example and the evidence workflow.
- Read-only GitHub and GitLab approval adapters, including revocation checks.
- Stable requirement and acceptance-criterion IDs with test/evidence mapping.
- Acceptance dossiers in JSON, Markdown and HTML.
- Languages: English primary, Spanish and Portuguese supported. `language` in
  `config.yaml` drives the criterion lint, the section names and empty markers the
  parser accepts, and the acceptance dossier's labels; `init` offers the three;
  `audit` warns about a language without tables. The documentation site builds in
  the three languages with a switcher and English fallback for untranslated pages.
- Evidence per criterion: a task can name the JUnit XML its commands write
  (`Report:`) and the test that proves each criterion (`Proof:`). `verify` copies
  the report with its hash and records every test case; `check` fails when a named
  test did not run or did not pass; altering the copy is detected; the packet and
  the dossier show the tests per criterion.
- `atipspec new --kind fix` and the `fix` phase: a defect gets a spec with one
  regression criterion, a one-task plan with the contract's required commands
  prefilled, no interview and no plan acceptance; evidence, review and the gate
  are unchanged. `status` marks such deliveries `[fix]`.
- Deliveries are sized for a working day: `check` warns above `max_requirements`
  (5) and `max_tasks` (8), `status` shows how long each delivery has been open and
  warns above `max_age_hours` (48), and `new` records `created` with the time.
- Specs follow the industry's shape: criteria in EARS or scenario form with
  concrete values (`check` warns about other forms and about vague terms, in
  English and Spanish; `criteria_syntax` and `strict_criteria` tune it), a
  `[manual]` mark for criteria a person observes that the plan must respect,
  `## Assumptions` the user confirms at acceptance, `## Quality attributes`
  with numbers, and `Why:` lines. Every criterion must be mapped under `Tests:`
  or `Manual:` before `atipspec build` starts.
- The review packet includes the living specs in the impact list and the accepted
  decisions affecting them, so a reviewer can see conflicts with existing behavior;
  the diff is capped at 200 KB with a `--stat` summary when truncated.
- Plans declare `scope`, the globs of files their tasks may change. `check` warns
  about touched files outside it, deletions included (`strict_scope: true` makes
  it an error) and the packet lists them for the reviewer.
- Enterprise policy and CI examples, an adoption guide, and MIT licensing.
- Pilot protocols and sourced measurements for comparing real deliveries.

Organization trust, protected CI and real-world pilots require configuration
in the adopting organization. This entry describes the initial codebase;
publication to a package registry is a separate release operation.
