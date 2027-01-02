"""What a specification, or a decision, will say if a person accepts it: `.atipspec/drafts/<capability>.md` and
`.atipspec/drafts/decisions/<name>.md`, out of Git.

The page in `.atipspec/specs/`, or in `.atipspec/decisions/`, is always the last one that they accepted. While there is a draft of it, this
program works with the draft in its place: what it asks for, what is left and what was agreed are said of the same reference. When a
person accepts it, the draft is what the page says, and it is gone. A specification and a decision with the same name are two pages:
whatever is kept of one has its folder in its name. Where guided delivery is followed, a decision is accepted with the contract, and it is no page here.

What the assistant writes to resolve a conflict of Git is a proposal as well, and the only one that is in the page itself, as Git needs it
there: what is in force meanwhile is what Git has. Whoever wants to know what waits asks `waits`, and what is in force, `agreed`: where
a text is, or the work that wrote it, say neither."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
from contextlib import suppress
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

from ..errors import AtipSpecError
from ..gitrepo import conflict, git
from ..trust import digest, read_regular
from . import decisions
from .workspace import HALF, atomic, file_stamp, local, require

FOLDER, SPECS, DECISIONS = ".atipspec/drafts", ".atipspec/specs", ".atipspec/decisions"
PAGE = re.compile(rf"file:([^:]+):({re.escape(SPECS)}|{re.escape(DECISIONS)})/[^/]+\.md")
DRAFTS = {SPECS: FOLDER, DECISIONS: f"{FOLDER}/decisions"}  # where those of each kind of page are
DRAFT = re.compile(rf"{re.escape(FOLDER)}/(decisions/)?([^/]+\.md)")
KEPT = ".atipspec/state/pages"  # what each specification said before the action that runs
COPIES = {SPECS: KEPT, DECISIONS: ".atipspec/state/decisions"}  # and each decision, that may have the same name
STAMPS = f"{KEPT}/stamps.json"  # how each page and its copy were when they said the same: while they are so, nobody reads them again
RUNNING = f"{KEPT}/running.json"  # the ones that were named by the actions of a response that is not over
HEADS = f"{KEPT}/heads.json"  # what Git was bringing in each repository before the action that runs
RESOLVED = f"{KEPT}/resolved.json"  # the ones with a conflict of Git that the assistant resolved, as it left each one


def guided(root):
    """Whether guided delivery is followed in this repository: there a decision has another form, and is accepted with the contract."""
    return (root / ".atipspec/config.yaml").is_file()


def homes(root):
    """The folders of this repository where there is a page that a person accepts by itself."""
    return (SPECS,) if guided(root) else (SPECS, DECISIONS)


def is_page(ws, ref):
    """Whether a file is a page that a person accepts by itself: a specification or what was decided."""
    its = PAGE.fullmatch(ref)
    return bool(its) and (its[2] == SPECS or its[1] in ws.repos and not guided(ws.repository(its[1])))


def is_decision(ref):
    """Whether a page says what was decided, and not what the product does."""
    return ref.split(":", 2)[2].startswith(DECISIONS + "/")


def draft_of(name):
    """Where the draft of a page goes, when there is none yet."""
    home, _, last = name.rpartition("/")
    return f"{DRAFTS[home]}/{last}"


def page(name, root=None):
    """The page that this path is a draft of, or the same path. With ``root``, as it is called there: two names that only
    differ in their capitals are one page, and on many disks one file."""
    match = DRAFT.fullmatch(name)
    if not match or match[1] and root and guided(root):
        return name
    return _called(root, DECISIONS if match[1] else SPECS, match[2])[match[2]]


def _called(root, home, *names):
    """The page of each of these names, with the capitals that it has already. What there is in the folders is looked at once for all."""
    found = {}
    for folder in (home, DRAFTS[home]) if root else ():
        same = {}
        with suppress(OSError):
            for other in sorted(os.listdir(root / folder)):
                same.setdefault(other.casefold(), []).append(other)
        for name in names:
            if name not in found and (its := same.get(name.casefold())):
                found[name] = f"{home}/{name if folder == home and name in its else its[0]}"
    return {name: found.get(name, f"{home}/{name}") for name in names}


def _every(root):
    """The drafts of each page of this repository, the one that was written last first: {its path: [the names of its drafts]}."""
    found = {}
    for home in homes(root):
        written, folder = {}, root / DRAFTS[home]
        for entry in os.scandir(folder) if folder.is_dir() and not folder.is_symlink() else ():
            if entry.name.endswith(".md") and entry.is_file(follow_symlinks=False):
                with suppress(FileNotFoundError):  # it was removed meanwhile
                    written[entry.name] = entry.stat().st_mtime_ns
        pages = _called(root, home, *written) if written else {}
        for name in sorted(written, key=lambda name: (-written[name], f"{home}/{name}" != pages[name])):
            found.setdefault(pages[name], []).append(name)
    return found


_KNOWN = ContextVar("drafts", default=None)  # {repository: what held() says of it}, while something that writes none of them is worked out


def still(work):
    """For what asks many times which pages have a draft, and writes none: the folders are looked at once until it ends."""
    @wraps(work)
    def once(*args, **more):
        if _KNOWN.get() is not None:
            return work(*args, **more)
        known = _KNOWN.set({})
        try:
            return work(*args, **more)
        finally:
            _KNOWN.reset(known)
    return once


def held(root):
    """The pages that have a draft in this repository: {its path: that of the draft}."""
    if (known := _KNOWN.get()) is not None and root in known:
        return {**known[root]}
    found = {} if (root / FOLDER).is_symlink() else {page: f"{DRAFTS[page.rpartition('/')[0]]}/{names[0]}" for page, names in sorted(_every(root).items())}
    if known is not None:
        known[root] = {**found}
    return found


def place(root, name):
    """The file that says what a path of the project says now."""
    return local(root, held(root).get(name, name) if name.startswith((SPECS + "/", DECISIONS + "/")) else name)


def ready(root):
    """The folder of the drafts, that Git never takes. Whoever has something else with that name works without them."""
    with suppress(OSError, ValueError, AtipSpecError):
        if (root / ".atipspec").is_dir() and not (ignore := local(root, f"{FOLDER}/.gitignore")).is_file():
            atomic(ignore, b"*\n")
        if (root / FOLDER).is_dir() and not guided(root):  # who writes the first one with a program finds its folder
            (root / DRAFTS[DECISIONS]).mkdir(exist_ok=True)


def _stem(name):
    """How what is kept of a page is called: a decision says that it is one."""
    return "decision-" * name.startswith(DECISIONS + "/") + name.rpartition("/")[2].removesuffix(".md")


def _copies(ws, repo, home):
    """The folder with what each page of a repository said before the action that runs."""
    return local(ws.root, f"{COPIES[home]}/{repo}")


def _copy(ws, repo, name):
    home, _, last = name.rpartition("/")
    return _copies(ws, repo, home) / last


def aside(ws, ref, why):
    """Keep what the specification says before another text takes its place: where it is, "" when there is none, or None when it
    cannot be kept."""
    _, repo, name = ref.split(":", 2)
    path = local(ws.repository(repo), name)
    if not path.is_file():
        return ""
    kept = _aside(ws, _stem(name), why, read_regular(path))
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
    if (copy := _copy(ws, repo, name)).parent.is_dir():
        copy.unlink(missing_ok=True) if said is None else atomic(copy, said)
    path.unlink() if said is None else atomic(path, said)


def accept(ws, ref):
    """What the draft says is what the page says from now on. Returns whether there was one."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    draft = held(root).get(name)
    if not draft:
        return False
    source = local(root, draft)
    said = decisions.accepted(read_regular(source)) if name.startswith(DECISIONS + "/") else read_regular(source)
    atomic(local(root, name), said)
    if (copy := _copy(ws, repo, name)).parent.is_dir():
        atomic(copy, said)  # an action of another session may be running: what they accepted meanwhile is no change of it
    source.unlink()
    if _conflict(git(root, "show", f":./{name}").stdout) and not _conflict(_page_at(root, name, "HEAD")):  # it was added with the marks while it waited
        git(root, "add", "--", name)
    for other in _every(root).get(name, ()):  # an earlier idea with other capitals: nobody was shown it
        path = source.parent / other
        _aside(ws, _stem(name), "earlier-draft", read_regular(path))
        path.unlink()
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


def _homes(ws):
    """The same, once for each folder of pages."""
    for repo, root in _pages(ws):
        for home in homes(root):
            yield repo, root, home


def _running(ws):
    """The specifications that the actions that did not end yet named, or None when there is no such action."""
    with suppress(OSError, ValueError, AtipSpecError):
        path = local(ws.root, RUNNING)
        return set(json.loads(read_regular(path))) if path.is_file() else None
    return None


def _files(folder):
    """The pages that are in a folder: {name: path}."""
    with suppress(OSError):
        return {entry.name: Path(entry.path) for entry in os.scandir(folder) if os.path.normcase(entry.name).endswith(".md") and entry.is_file(follow_symlinks=False)}
    return {}


def _known(ws):
    """The stamps of each page and of its copy, of when they said the same: {specification: [that of the page, or nothing when its date does not
    say yet that it is the same, that of the copy]}."""
    with suppress(OSError, ValueError, AtipSpecError):
        its = json.loads(read_regular(local(ws.root, STAMPS)))
        return its if isinstance(its, dict) else {}
    return {}


def _stamps(path, copy):
    with suppress(OSError):
        return [file_stamp(os.lstat(path)), file_stamp(os.lstat(copy))]
    return None


def _settled(stamp):
    """Whether what changes this file from now on gives it another date for sure, also where a disk counts in seconds."""
    return time.time_ns() - max(map(int, stamp.split(":")[1:3])) > 2 * 10**9


def _copied(page, copy):
    """Copy a page where there is no copy of it. Returns the stamps of both, or nothing when it was written a moment ago or cannot be read."""
    try:
        stamp = file_stamp(os.lstat(page))  # before it is read: what changes meanwhile has another one
        with open(page, "rb") as stream:
            said = stream.read()
    except OSError:
        return None  # it was removed meanwhile, or nobody can open it
    with open(copy, "wb") as stream:
        stream.write(said)
    return [stamp, file_stamp(os.lstat(copy))] if _settled(stamp) else None


def _copy_all(there, names, folder):
    """The first time all the pages are copied at once: to a folder of their own, that takes its name when they are all in it. If one cannot be
    written there is none of them, as half a copy would say another thing. Returns the stamps of each one, or nothing when another session
    did it meanwhile."""
    from concurrent.futures import ThreadPoolExecutor

    found = {}
    with suppress(OSError, AtipSpecError):
        require(not any(part.is_symlink() for part in (there, *there.parents)), f"Symlink refused: {there}")
        folder.parent.mkdir(parents=True, exist_ok=True)
        half = tempfile.mkdtemp(prefix=HALF, dir=folder.parent)
        with ThreadPoolExecutor(4) as pool:  # with thousands of them, what takes time is to wait for the disk
            stamps = list(pool.map(lambda name: _copied(f"{there}{os.sep}{name}", f"{half}{os.sep}{name}"), names))
        os.rename(half, folder)
        found = {name: its for name, its in zip(names, stamps, strict=True) if its}
    for left in folder.parent.glob(f"{HALF}*"):  # also of one that was stopped half way
        shutil.rmtree(left, ignore_errors=True)
    return found


def keep(ws, asks, named):
    """Remember what each specification says before an action that may write it, and which ones it names. One that never said
    that it ended may have written what it named before it failed: that is set aside first. What changed between two actions, and
    none named, is of a person. Without ``asks`` nothing is moved: the client of this session asks by itself, or it is not known
    yet. A page that nobody touched since it was copied is not read again. Returns what was moved."""
    before = _running(ws)
    moved = set_aside(ws, asks, before) if before and asks else []
    there_were, left = _known(ws), {}
    known = {**there_were}
    for _, root in _pages(ws):
        ready(root)
    for repo, root, home in _homes(ws):
        folder, now = _copies(ws, repo, home), _files(root / home)
        # Another session is writing these, and what each one said before is what counts.
        written = set() if asks else {name for name in now if f"file:{repo}:{home}/{name}" in (before or ())}
        if now.keys() - written and not folder.exists():
            known.update({f"file:{repo}:{home}/{name}": its for name, its in _copy_all(root / home, sorted(now.keys() - written), folder).items()})
        for name, path in now.items():
            ref, copy = f"file:{repo}:{home}/{name}", folder / name
            if name in written:
                left.update({ref: known[ref]} if ref in known else {})
                continue
            with suppress(OSError, ValueError, AtipSpecError):
                stamps = _stamps(path, copy)
                if not stamps or stamps != known.get(ref):
                    said = read_regular(path)
                    if not copy.is_file() or read_regular(copy) != said:
                        atomic(copy, said)
                        continue  # the next action looks at both again, and no other one
                if stamps:  # a page that was written a moment ago is read again, and its copy still says how much there was in it
                    left[ref] = [stamps[0] if _settled(stamps[0]) else "", stamps[1]]
        for name, copy in _files(folder).items():
            if name not in now:
                copy.unlink(missing_ok=True)
    if left != there_were:
        atomic(local(ws.root, STAMPS), json.dumps(left).encode())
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


def _conflict(text):
    return bool(conflict((text or b"").decode("utf-8", "replace")))


def split(root, name):
    """Whether Git has a conflict open in this page. Until the commit it remembers the sides, also once what resolves it was added."""
    if git(root, "ls-files", "-u", "--", name).stdout:
        return True
    if not git(root, "ls-files", "--resolve-undo", "--", name).stdout:
        return False
    return any(head.startswith(("MERGE_HEAD ", "CHERRY_PICK_HEAD ", "REVERT_HEAD ")) for head in _heads(root)) or bool(
        _conflict(_page_at(root, name, "AUTO_MERGE")))


def _resolved(ws):
    with suppress(OSError, ValueError, AtipSpecError):
        return json.loads(read_regular(local(ws.root, RESOLVED)))
    return {}


def recorded(ws):
    """The specifications that say what the assistant wrote to resolve a conflict, and nobody accepted nor committed."""
    return [ref for ref in _resolved(ws) if resolved(ws, ref)]


def waits(ws, ref):
    """Whether something that nobody accepted takes the place of this specification: its draft, or what resolves a conflict in it."""
    _, repo, name = ref.split(":", 2)
    return name in held(ws.repository(repo)) or resolved(ws, ref)


def agreed(ws, ref):
    """What is in force of a specification, whatever waits for a person: its page or, when what it has there is a conflict or what the
    assistant wrote to resolve it, what was accepted before. None when there is nothing."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    path = local(root, name)
    return _before(root, name) if halfway(ws, ref) else read_regular(path) if path.is_file() else None


def halfway(ws, ref):
    """Whether the page itself has what nobody accepted: the marks of a conflict, or what the assistant wrote to resolve it."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    path = local(root, name)
    return resolved(ws, ref) or path.is_file() and _conflict(read_regular(path)) and split(root, name)


def _before(root, name):
    """What was accepted here of a page when Git stopped at it: what the last commit has. In a rebase that is the other side, until a commit
    of here that changes this page is in: before, it is what the commit that Git was bringing says."""
    if folder := _rebase(root):
        with suppress(OSError):  # `git am` uses that folder too, and has no other side
            onto = (folder / "onto").read_text(encoding="utf-8").strip()
            if _page_at(root, name, "HEAD") == _page_at(root, name, onto) and (ours := _page_at(root, name, "REBASE_HEAD")) is not None:
                return ours
    return _page_at(root, name, "HEAD")


def resolved(ws, ref):
    """Whether what this specification says is what the assistant wrote to resolve a conflict that Git still has open. What a person
    writes in it after that is of the person."""
    _, repo, name = ref.split(":", 2)
    if mine := _resolved(ws).get(ref):
        with suppress(OSError, ValueError, KeyError, AtipSpecError):
            root = ws.repository(repo)
            said = _seal(read_regular(local(root, name)))
            return mine == said != _seal(_page_at(root, name, "HEAD"))
    return False


def _seal(text):
    """What a text says, with the line endings of whoever wrote it or with those that Git gives it in this machine."""
    return None if text is None else digest(text.replace(b"\r\n", b"\n"))


def resolving(ws):
    """Those with a conflict that the action that has just ended resolved: the ones that wait for a yes, and the ones that it left as
    they were here, without what the other side had."""
    waits, ours, known = [], [], _known(ws)
    for repo, root, home in _homes(ws):
        folder = _copies(ws, repo, home)
        for path in sorted((root / home).glob("*.md")):
            with suppress(OSError, ValueError, AtipSpecError):
                copy, ref = folder / path.name, f"file:{repo}:{home}/{path.name}"
                if ref in known and _stamps(path, copy) == known[ref]:
                    continue  # nobody touched it
                said, was = read_regular(path), read_regular(copy) if copy.is_file() else b""
                if said != was and resolved(ws, ref):
                    waits.append(ref)
                elif _conflict(was) and not _conflict(said) and split(root, f"{home}/{path.name}"):
                    ours.append(ref)
    return waits, ours


def marked(ws):
    """Those that have the marks of a conflict that the last commit does not have: nobody resolved it, or what resolves it is a draft. In
    a block of code they are an example, unless Git has that page as a conflict."""
    found = []
    for repo, root, home in _homes(ws):
        open_ = {line.split("\t")[1] for line in git(root, "-c", "core.quotePath=false", "ls-files", "-u", "--", home).stdout.decode("utf-8", "replace").splitlines()}
        for path in sorted((root / home).glob("*.md")):
            name, ref = f"{home}/{path.name}", f"file:{repo}:{home}/{path.name}"
            with suppress(OSError, ValueError, AtipSpecError):
                if name in open_ and re.search(rb"(?m)^(?:<{7}|>{7})(?: |\r?$)", read_regular(local(root, name))) or clashes(ws, ref) and not _conflict(_page_at(root, name, "HEAD")):
                    found.append(ref)
    return found


def settled(ws, ref):
    """They accepted what resolves it: from now on a change of it is a draft."""
    if ref in (left := _resolved(ws)):
        restage(ws, ref.__eq__)
        atomic(local(ws.root, RESOLVED), json.dumps({other: said for other, said in left.items() if other != ref}).encode())


def restage(ws, which):
    """The next commit takes what the page says, and not what the assistant wrote to resolve it before, if that was added: they said no
    to it, or another text took its place. Once a commit has it, what is written in the page after that is of whoever writes it. ``which``:
    whether it is for this page. A commit in a repository is no reason to touch what is added in another one."""
    for other, mine in _resolved(ws).items():
        _, repo, name = other.split(":", 2)
        with suppress(OSError, ValueError, KeyError, AtipSpecError):
            root = ws.repository(repo)
            if which(other) and _seal(read_regular(local(root, name))) != mine == _seal(_page_at(root, name, "")) != _seal(_page_at(root, name, "HEAD")):
                git(root, "add", "--", name)


def rebasing(ws, ref, asks):
    """Whether a page that was left as one of the sides has it is as the other one: in a rebase, that is what is `here` for Git."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    return _rebase(root) is not None and not asks(ref, _page_at(root, name, "HEAD"), read_regular(local(root, name)))


def _rebase(root):
    """Where Git keeps the rebase that it is in the middle of, or None."""
    return next((root / name for name in git(root, "rev-parse", "--git-path", "rebase-merge", "--git-path", "rebase-apply").stdout.decode(
        "utf-8", "replace").splitlines() if (root / name).exists()), None)


def _heads(root):
    """Snapshot once per action, including operations that leave no MERGE_HEAD."""
    heads = ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "AUTO_MERGE")
    refs = git(root, "rev-parse", "--revs-only", "HEAD", "refs/stash").stdout.decode().split()
    found = [f"{kind} {oid}" for kind, oid in zip(("HEAD", "STASH"), refs)]
    for name in git(root, "rev-parse", *(word for head in heads for word in ("--git-path", head))).stdout.decode("utf-8", "replace").splitlines():
        with suppress(OSError):
            found.append(f"{name.rpartition('/')[2]} {(root / name).read_text(encoding='utf-8').strip()}")
    return found


def _page_at(root, name, tree):
    """Use the same path and working-tree conversions as a checkout, including in a subfolder."""
    result = git(root, "cat-file", "--filters", f"{tree}:./{name}")
    return result.stdout if not result.returncode else None


def _merge(root, name, sides):
    """Reconstruct only clean results, for older Git, reverts and a stash that was dropped."""
    import tempfile

    ours, base, theirs = (_page_at(root, name, side) for side in sides)
    if base == ours:
        return theirs
    if base == theirs or ours == theirs:
        return ours
    if None in (ours, base, theirs):
        return None
    with suppress(OSError), tempfile.TemporaryDirectory() as folder:
        paths = [Path(folder) / str(i) for i in range(3)]
        for path, data in zip(paths, (ours, base, theirs)):
            path.write_bytes(data)
        merged = git(root, "merge-file", "-p", *map(str, paths))
        if not merged.returncode:
            return merged.stdout
    return None


def _brought(root, name, before, now):
    """The page Git produced during this action, independent of later writes and git add."""
    old, new = (dict(item.split(" ", 1) for item in marks) for marks in (before, now))
    changed = {key: value for key, value in new.items() if old.get(key) != value}
    # A revert can include arbitrary staged edits in AUTO_MERGE. Replay it from the commit instead.
    if commit := changed.get("REVERT_HEAD"):
        return _merge(root, name, ("HEAD", commit, f"{commit}^"))
    if tree := changed.get("AUTO_MERGE"):
        page = _page_at(root, name, tree)
        if page is None:
            return None
        if changed.keys() & {"MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD"}:
            return page
        # Squash, stash pop and cherry-pick -n may leave only a tree. It can contain
        # unrelated git add output, so require a matching merge of committed inputs.
        stash = [old["STASH"]] if "STASH" in old else []
        commits = git(root, "rev-list", "--max-count=8", "--branches", "--remotes", "--tags", *stash,
                      "--not", "HEAD", "--", name).stdout.decode().split()
        for commit in commits:
            base = git(root, "merge-base", "HEAD", commit).stdout.decode().strip()
            for ancestor in dict.fromkeys((base, f"{commit}^")):
                if ancestor and _merge(root, name, ("HEAD", ancestor, commit)) == page:
                    return page
        return None
    for kind in ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD"):
        if commit := changed.get(kind):
            base = git(root, "merge-base", "HEAD", commit).stdout.decode().strip() if kind == "MERGE_HEAD" else f"{commit}^"
            if base:
                return _merge(root, name, ("HEAD", base, commit))
    if "HEAD" in changed:
        return _page_at(root, name, changed["HEAD"])
    stash = old.get("STASH")
    if stash and stash != new.get("STASH"):
        untracked = _page_at(root, name, f"{stash}^3")
        return untracked if untracked is not None else _merge(root, name, ("HEAD", f"{stash}^", stash))
    return None


def _of_git(root, name, said, *, brought=...):
    """An object left by git add is not evidence that Git supplied this page."""
    if brought is ...:
        brought = _brought(root, name, (), _heads(root))
    if brought == said:
        return True
    # A checkout of one path need not move HEAD. Require the exact staged content in committed history.
    blob = git(root, "hash-object", "--stdin", f"--path={name}", data=said).stdout.decode().strip()
    if not blob or blob not in git(root, "ls-files", "-s", "--", name).stdout.decode().split():
        return False
    return blob in git(root, "log", "--branches", "--tags", "--remotes", "HEAD", "-m", "--format=", "--raw", "--no-abbrev", "--", name).stdout.decode().split()


def _committed(root, name, before, now):
    """Whether what the last commit has of this page is what the action itself wrote and committed, as a script does in one go: Git brought nothing, and no
    commit of before has that text. In the reflog, the commits made since where Git was are above it, each one with the command that made it."""
    was, head = (next((mark[5:] for mark in marks if mark.startswith("HEAD ")), None) for marks in (before, now))
    if not before or not head or was == head:
        return False
    made = {}
    for line in git(root, "log", "-g", "-n", "50", "--format=%H %gs", "HEAD").stdout.decode("utf-8", "replace").splitlines():
        commit, _, what = line.partition(" ")
        if commit == was:
            break
        made.setdefault(commit, what)
    said, own = git(root, "rev-parse", "-q", "--verify", f"HEAD:./{name}").stdout.decode().strip(), False
    for entry in git(root, "log", "--branches", "--tags", "--remotes", "HEAD", "-m", "--format=%x01%H", "--raw", "--no-abbrev", "--", name).stdout.decode("utf-8", "replace").split("\1"):
        commit, _, changes = entry.partition("\n")
        if any(line.split()[3] == (said or "0" * len(line.split()[3])) for line in changes.splitlines() if line.startswith(":")):
            if said and commit not in made:
                return False
            own = own or bool(re.match(r"commit(?: \((?:initial|amend)\))?:", made.get(commit, "")))
    return own


def _unstage(root, name, said, was):
    """The next commit takes what they had accepted, and not what was moved to the draft, if it was already added to it."""
    made = git(root, "hash-object", "--stdin", f"--path={name}", data=said).stdout.decode().strip()
    if made and made in git(root, "ls-files", "-s", "--", name).stdout.decode().split():
        git(root, "add", "--", name) if was is not None else git(root, "rm", "-q", "--cached", "--", name)


def _back_in_force(ws, repo, root, named, before):
    """What was decided and an action took away is there again, and its draft proposes to take it out: it is in force until a person says
    that it is not. Not what Git took away, nor one that has another name now."""
    folder, there, found = _copies(ws, repo, DECISIONS), _files(root / DECISIONS), []
    gone = {name: copy for name, copy in _files(folder).items() if name not in there and (named is None or f"file:{repo}:{DECISIONS}/{name}" in named)}
    if not gone:
        return found
    now = _heads(root)
    moved = {mark.partition(" ")[0] for mark in {*before} ^ {*now}} if before else set()

    def of_git(page):
        """A commit that has it takes nothing away, nor one that the action made itself; and what no commit had is not for a commit to take."""
        return bool(moved - {"HEAD"}) or bool(moved) and _page_at(root, page, "HEAD") is None and _page_at(
            root, page, next((mark[5:] for mark in before if mark.startswith("HEAD ")), "HEAD")) is not None and not _committed(root, page, before, now)

    with suppress(OSError, ValueError, AtipSpecError):
        texts = {read_regular(path) for path in there.values()}
        for name, copy in gone.items():
            page, said = f"{DECISIONS}/{name}", read_regular(copy)
            if said in texts or not decisions.in_force(decisions.read(said.decode("utf-8", "replace"))) or of_git(page):
                continue
            atomic(local(root, page), said)
            if _page_at(root, page, "HEAD") is not None and _page_at(root, page, "") is None:  # it was taken out of the next commit as well
                git(root, "add", "--", page)
            _aside(ws, _stem(page), "taken-out", said)
            if page not in held(root):
                atomic(local(root, draft_of(page)), decisions.taken_out(said))
            found.append(f"file:{repo}:{page}")
    return found


def set_aside(ws, asks, named=None, edited=(), agreed=lambda ref, said: False):
    """What an action wrote in a specification is a draft until a person accepts it: it goes to its draft, and the specification
    says what it said. ``named``: only these, when others may be of the person. What Git brought stays, and so do a conflict that
    is being resolved, that no commit of the assistant takes until they accept it, and one with another name. ``asks`` says whether two contents ask for something
    else that nobody accepted: a link that changed is no matter for them. ``edited``: these were written with an
    editor, and nothing of them comes from Git, whatever it has. ``agreed``: whether a person said yes to this text of what was decided, and to no other
    after it: it is not lost because the last commit has an earlier one, when Git moved nothing. What was in the draft, and a copy of what moves, are
    kept in the folder of temporary files. Returns the references."""
    found, heads, mine, known = [], {}, _resolved(ws), _known(ws)
    with suppress(OSError, ValueError, AtipSpecError):
        heads = json.loads(read_regular(local(ws.root, HEADS)))
    for repo, root, home in _homes(ws):
        if home == DECISIONS:
            found += _back_in_force(ws, repo, root, named, heads.get(repo, ()))
        folder, there = _copies(ws, repo, home), root / home
        now = None
        for path in sorted(there.glob("*.md")) if there.is_dir() else ():
            name, ref = f"{home}/{path.name}", f"file:{repo}:{home}/{path.name}"
            if named is not None and ref not in named or path.is_symlink():
                continue
            if ref in known and _stamps(path, folder / path.name) == known[ref]:
                continue  # nobody touched it
            with suppress(OSError, ValueError, AtipSpecError):
                said, copy = read_regular(path), folder / path.name
                was = read_regular(copy) if copy.is_file() else None
                if was is not None and not was.strip(b"\0") and not known.get(ref, ("", "0:"))[1].startswith("0:"):
                    was = _page_at(root, name, "HEAD")  # the machine stopped before the disk had what was copied
                    if was is None:
                        continue  # nothing says what there was: it stays there, and it is asked when the work ends
                if said == was or _conflict(said) or not asks(ref, was, said):
                    continue
                # It is of both sides, and Git needs it there without marks. One that a person resolved, or accepted, is a page as any other.
                before, now = heads.get(repo, ()), now or _heads(root)
                own = home == DECISIONS and _committed(root, name, before, now)
                brought = None if ref in edited or own else _brought(root, name, before, now)
                began = bool(before) and any(not mark.startswith(("HEAD ", "STASH ")) for mark in {*now} - {*before}) and (
                    brought is None or _conflict(brought))
                # The same change is looked at twice: when its action ends, and before the next one.
                if _conflict(was) or (began or mine.get(ref) in (_seal(said), _seal(was or b""))) and split(root, name):
                    restage(ws, ref.__eq__)  # one that it wrote before may be added, and this one takes its place
                    if asks(ref, _before(root, name), said):  # and not what was here already
                        mine[ref] = _seal(said)
                        atomic(local(ws.root, RESOLVED), json.dumps(mine).encode())
                    continue
                kept = {other.name: read_regular(other) for other in folder.glob("*.md")} if was is None else {}
                # Of what was decided only its text says that it is the same one with another name: the rest would be in force with no yes.
                # One that was there already is another thing: what took its place is no name of it.
                if was is None and (said in kept.values() or home == SPECS and any(not (there / other).exists() for other in kept)):
                    continue
                if ref not in edited and not own:
                    if _of_git(root, name, said, brought=brought) and not (home == DECISIONS and [*before] == now and agreed(ref, was)):
                        continue
                    # Never replace an accepted but uncommitted page with the older text in HEAD.
                    previous = next((item[5:] for item in before if item.startswith("HEAD ")), None)
                    if previous and brought is not None and _page_at(root, name, previous) == was and not _conflict(brought):
                        was = brought
                draft = held(root).get(name, draft_of(name))
                if name in held(root) and (earlier := read_regular(local(root, draft))) != said:
                    _aside(ws, _stem(name), "earlier-draft", earlier)
                ready(root)
                _aside(ws, _stem(name), "written", said)
                atomic(local(root, draft), said)
                if was is None:
                    path.unlink()
                else:
                    atomic(path, was)
                if not own:  # else the last commit has it, and what they accepted is a change of that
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
    return bool(draft and _aside(ws, _stem(name), "cancelled-draft", read_regular(local(root, draft))))


def drop(ws, ref):
    """The work that proposed it was cancelled: its draft is no proposal any more, and what it said is kept aside. Returns where."""
    _, repo, name = ref.split(":", 2)
    root = ws.repository(repo)
    draft = held(root).get(name)
    if not draft:
        return None
    source = local(root, draft)
    kept = _aside(ws, _stem(name), "cancelled-draft", read_regular(source))
    if kept:
        source.unlink()
    return kept and kept.relative_to(ws.root).as_posix()
