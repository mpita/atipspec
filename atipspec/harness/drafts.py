"""What a specification will say if a person accepts it: `.atipspec/drafts/<capability>.md`, out of Git.

The specification in `.atipspec/specs/` is always the last one that they accepted. While there is a draft of it, this program
works with the draft in its place: what it asks for, what is left and what was agreed are said of the same reference. When a
person accepts it, the draft is what the specification says, and it is gone."""

from __future__ import annotations

import json
import os
import re
from contextlib import suppress
from pathlib import Path

from ..errors import AtipSpecError
from ..gitrepo import conflict, git
from ..trust import digest, read_regular
from .workspace import atomic, local

FOLDER, SPECS = ".atipspec/drafts", ".atipspec/specs"
DRAFT = re.compile(rf"{re.escape(FOLDER)}/([^/]+\.md)")
KEPT = ".atipspec/state/pages"  # what each specification said before the action that runs
RUNNING = f"{KEPT}/running.json"  # the ones that were named by the actions of a response that is not over
HEADS = f"{KEPT}/heads.json"  # what Git was bringing in each repository before the action that runs


def page(name, root=None):
    """The specification that this path is a draft of, or the same path. With ``root``, as it is called there: two names that only
    differ in their capitals are one specification, and on many disks one file."""
    match = DRAFT.fullmatch(name)
    return _called(root, match[1]) if match else name


def _called(root, name):
    """The specification of this name, with the capitals that it has already."""
    for folder in (SPECS, FOLDER) if root else ():
        with suppress(OSError):
            same = [other for other in sorted(os.listdir(root / folder)) if other.casefold() == name.casefold()]
            if same:
                return f"{SPECS}/{name if folder == SPECS and name in same else same[0]}"
    return f"{SPECS}/{name}"


def _all_of(root, name):
    """Every draft of this specification, the one that was written last first."""
    with suppress(OSError):
        return sorted((entry for entry in os.scandir(root / FOLDER) if entry.name.endswith(".md") and entry.is_file(follow_symlinks=False)
                       and _called(root, entry.name) == name), key=lambda e: (-e.stat().st_mtime_ns, e.name != name.rpartition("/")[2]))
    return []


def held(root):
    """The specifications that have a draft in this repository: {its path: that of the draft}."""
    folder = root / FOLDER
    if not folder.is_dir() or folder.is_symlink():
        return {}
    names = {_called(root, entry.name) for entry in os.scandir(folder) if entry.name.endswith(".md") and entry.is_file(follow_symlinks=False)}
    return {name: f"{FOLDER}/{its[0].name}" for name in sorted(names) if (its := _all_of(root, name))}


def place(root, name):
    """The file that says what a path of the project says now."""
    return local(root, held(root).get(name, name) if name.startswith(SPECS + "/") else name)


def ready(root):
    """The folder of the drafts, that Git never takes. Whoever has something else with that name works without them."""
    with suppress(OSError, ValueError, AtipSpecError):
        if (root / ".atipspec").is_dir() and not (ignore := local(root, f"{FOLDER}/.gitignore")).is_file():
            atomic(ignore, b"*\n")


def aside(ws, ref, why):
    """Keep what the specification says before another text takes its place: where it is, "" when there is none, or None when it
    cannot be kept."""
    _, repo, name = ref.split(":", 2)
    path = local(ws.repository(repo), name)
    if not path.is_file():
        return ""
    kept = _aside(ws, path.stem, why, read_regular(path))
    return kept and kept.relative_to(ws.root).as_posix()


def in_git(root, name, said):
    """Whether Git has this content in any way: added, committed or put away."""
    blob = git(root, "hash-object", "--stdin", f"--path={name}", data=said).stdout.decode().strip()
    return not blob or not git(root, "cat-file", "-e", blob).returncode


def back(ws, ref, kept):
    """The specification says again what is kept there, or it goes when there was none."""
    _, repo, name = ref.split(":", 2)
    path = local(ws.repository(repo), name)
    said = read_regular(local(ws.root, kept)) if kept else None
    if (copy := local(ws.root, f"{KEPT}/{repo}/{path.name}")).parent.is_dir():
        copy.unlink(missing_ok=True) if said is None else atomic(copy, said)
    path.unlink() if said is None else atomic(path, said)


def accept(ws, ref):
    """What the draft says is what the specification says from now on. Returns whether there was one."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    draft = held(root).get(name)
    if not draft:
        return False
    source = local(root, draft)
    said = read_regular(source)
    atomic(local(root, name), said)
    if (copy := local(ws.root, f"{KEPT}/{repo}/{name.rpartition('/')[2]}")).parent.is_dir():
        atomic(copy, said)  # an action of another session may be running: what they accepted meanwhile is no change of it
    source.unlink()
    for other in _all_of(root, name):  # an earlier idea with other capitals: nobody was shown it
        _aside(ws, Path(other.name).stem, "earlier-draft", read_regular(Path(other.path)))
        Path(other.path).unlink()
    return True


def under(ws, refs):
    """What the specifications say now where a draft of these waits: who accepts it takes its place, and has to have seen it."""
    found = {}
    for ref in sorted(refs):
        _, repo, name = ref.split(":", 2)
        root = ws.repository(repo)
        if name in held(root):
            path = local(root, name)
            found[ref] = digest(read_regular(path)) if path.is_file() else None
    return found


def _pages(ws):
    for repo in ws.repos:
        root = ws.repository(repo)
        if root.is_dir():
            yield repo, root


def _running(ws):
    """The specifications that the actions that did not end yet named, or None when there is no such action."""
    with suppress(OSError, ValueError, AtipSpecError):
        path = local(ws.root, RUNNING)
        return set(json.loads(read_regular(path))) if path.is_file() else None
    return None


def keep(ws, asks, named):
    """Remember what each specification says before an action that may write it, and which ones it names. One that never said
    that it ended may have written what it named before it failed: that is set aside first. What changed between two actions, and
    none named, is of a person. Without ``asks`` nothing is moved: the client of this session asks by itself, or it is not known
    yet. Returns what was moved."""
    before = _running(ws)
    moved = set_aside(ws, asks, before) if before and asks else []
    for repo, root in _pages(ws):
        ready(root)
        folder, there = local(ws.root, f"{KEPT}/{repo}"), root / SPECS
        now = {p.name: p for p in there.glob("*.md") if p.is_file() and not p.is_symlink()} if there.is_dir() else {}
        for name, path in now.items():
            if not asks and f"file:{repo}:{SPECS}/{name}" in (before or ()):
                continue  # another session is writing it, and what it said before is what counts
            with suppress(OSError, ValueError, AtipSpecError):
                said, copy = read_regular(path), folder / name
                if not copy.is_file() or read_regular(copy) != said:
                    atomic(copy, said)
        for copy in folder.glob("*.md") if folder.is_dir() else ():
            if copy.name not in now:
                copy.unlink(missing_ok=True)
    if asks:
        atomic(local(ws.root, RUNNING), json.dumps(sorted({*named, *(before or ())})).encode())
        atomic(local(ws.root, HEADS), json.dumps({repo: _heads(root) for repo, root in _pages(ws)}).encode())
    return moved


def ended(ws):
    """The response is over: what the actions left is known, and what changes from now on is of a person."""
    left = _running(ws) or set()
    (ws.root / RUNNING).unlink(missing_ok=True)
    return left


def clashes(ws, ref):
    """Whether this specification has a conflict of Git to resolve."""
    _, repo, name = ref.split(":", 2)
    with suppress(OSError, ValueError, AtipSpecError):
        return bool(conflict(read_regular(local(ws.repository(repo), name)).decode("utf-8", "replace")))
    return False


def _heads(root):
    """What Git is bringing here: it stopped in a merge, a rebase, a cherry-pick or a revert. One of these may stay after it ended."""
    found, heads = [], ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
    for name in git(root, "rev-parse", *(word for head in heads for word in ("--git-path", head))).stdout.decode("utf-8", "replace").splitlines():
        with suppress(OSError):
            found.append(f"{name.rpartition('/')[2]} {(root / name).read_text(encoding='utf-8').strip()}")
    return found


def _of_git(root, name, said, before=()):
    """Whether Git has this content already: it was committed, or it is what a merge, another branch or a stash brought back. What
    was only added to the next commit, maybe by the action that wrote it, does not come from Git, unless that action made Git stop while
    it brings something (it was bringing ``before`` something else, or nothing): then it is what Git made of both sides."""
    made = git(root, "hash-object", "--stdin", f"--path={name}", data=said)
    blob = made.stdout.decode().strip()
    if made.returncode or not blob or git(root, "cat-file", "-e", blob).returncode:
        return False
    added = git(root, "ls-files", "-s", "--", name).stdout.decode().split()
    if blob not in added:
        return True
    return blob in git(root, "log", "--all", "-m", "--format=", "--raw", "--no-abbrev", "--", name).stdout.decode().split() or blob in _made(root, name, {*_heads(root)} - {*before})


def _made(root, name, heads):
    """What Git made of this file with what it brings, when it stopped at another one. Git keeps it (AUTO_MERGE): that is asked first, as to
    do the merge again gives something else with a name that changed, an option or lines that end in another way. An older Git, or another
    way to merge, keeps nothing: so it is done again too, and only a clean result of what is here, of what comes and of what both had is trusted.
    A revert is only done again: it can begin from what was added and not committed, and then what Git keeps has that."""
    import tempfile

    if not heads:
        return []
    revert = any(head.startswith("REVERT_HEAD ") for head in heads)
    found = [] if revert else git(root, "rev-parse", "-q", "--verify", f"AUTO_MERGE:./{name}").stdout.decode().split()
    for kind, _, commit in (head.partition(" ") for head in heads):
        both = git(root, "merge-base", "HEAD", commit).stdout.decode().strip() if kind == "MERGE_HEAD" else f"{commit}^"
        if not both or not commit:
            continue
        sides = ("HEAD", commit, f"{commit}^") if kind == "REVERT_HEAD" else ("HEAD", both, commit)
        with tempfile.TemporaryDirectory() as folder:
            for at, side in enumerate(sides):
                source = git(root, "show", f"{side}:./{name}")
                if source.returncode:
                    break
                (Path(folder) / str(at)).write_bytes(source.stdout)
            else:
                merged = git(root, "merge-file", "-p", *(str(Path(folder) / str(at)) for at in range(3)))
                if not merged.returncode:
                    found += git(root, "hash-object", "--stdin", data=merged.stdout).stdout.decode().split()
    return found


def _unstage(root, name, said, was):
    """The next commit takes what they had accepted, and not what was moved to the draft, if it was already added to it."""
    made = git(root, "hash-object", "--stdin", f"--path={name}", data=said).stdout.decode().strip()
    if made and made in git(root, "ls-files", "-s", "--", name).stdout.decode().split():
        git(root, "add", "--", name) if was is not None else git(root, "rm", "-q", "--cached", "--", name)


def set_aside(ws, asks, named=None, edited=()):
    """What an action wrote in a specification is a draft until a person accepts it: it goes to its draft, and the specification
    says what it said. ``named``: only these, when others may be of the person. What Git brought stays, and so do a conflict that
    is being resolved and one with another name. ``asks`` says whether two contents ask for something
    else that nobody accepted: a link that changed is no matter for them. ``edited``: these were written with an
    editor, and nothing of them comes from Git, whatever it has. What was in the draft, and a copy of what moves, are
    kept in the folder of temporary files. Returns the references."""
    found, heads = [], {}
    with suppress(OSError, ValueError, AtipSpecError):
        heads = json.loads(read_regular(local(ws.root, HEADS)))
    for repo, root in _pages(ws):
        folder, there = local(ws.root, f"{KEPT}/{repo}"), root / SPECS
        for path in sorted(there.glob("*.md")) if there.is_dir() else ():
            name, ref = f"{SPECS}/{path.name}", f"file:{repo}:{SPECS}/{path.name}"
            if named is not None and ref not in named or path.is_symlink():
                continue
            with suppress(OSError, ValueError, AtipSpecError):
                said, copy = read_regular(path), folder / path.name
                was = read_regular(copy) if copy.is_file() else None
                if said == was or any(conflict((text or b"").decode("utf-8", "replace")) for text in (was, said)) or not asks(ref, was, said):
                    continue
                kept = {other.name: read_regular(other) for other in folder.glob("*.md")}
                if said in kept.values() or was is None and any(not (there / other).exists() for other in kept) or ref not in edited and _of_git(root, name, said, heads.get(repo, ())):
                    continue
                draft = held(root).get(name, f"{FOLDER}/{path.name}")
                if name in held(root) and (earlier := read_regular(local(root, draft))) != said:
                    _aside(ws, path.stem, "earlier-draft", earlier)
                ready(root)
                _aside(ws, path.stem, "written", said)
                atomic(local(root, draft), said)
                if was is None:
                    path.unlink()
                else:
                    atomic(path, was)
                _unstage(root, name, said, was)
                found.append(ref)
    return found


def _aside(ws, stem, why, data):
    """Keep a text where nothing of the project is lost, without taking the place of another one."""
    folder = local(ws.root, ".atipspec/tmp")
    for n in range(1, 100):
        path = folder / f"{stem}.{why}{f'-{n}' if n > 1 else ''}.md"
        if not path.exists() or read_regular(path) == data:
            atomic(path, data)
            return path
    return None


def keeps(ws, ref):
    """Whether what this draft says has a place aside, and it is there: to drop it loses nothing."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    draft = held(root).get(name)
    return bool(draft and _aside(ws, name.rpartition("/")[2].removesuffix(".md"), "cancelled-draft", read_regular(local(root, draft))))


def drop(ws, ref):
    """The work that proposed it was cancelled: its draft is no proposal any more, and what it said is kept aside. Returns where."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    draft = held(root).get(name)
    if not draft:
        return None
    source = local(root, draft)
    kept = _aside(ws, name.rpartition("/")[2].removesuffix(".md"), "cancelled-draft", read_regular(source))
    if kept:
        source.unlink()
    return kept and kept.relative_to(ws.root).as_posix()
