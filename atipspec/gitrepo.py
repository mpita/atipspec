"""Thin git wrapper.

The hash of the working tree binds evidence, reviews and approvals to the exact
content they judged, independently of how the commits are shaped. In a legacy
delivery a commit carrying `[slug:Tn]` also marks task Tn as done.
"""
from __future__ import annotations

import codecs
import os
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from .errors import AtipSpecError

_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_CONFLICT = re.compile(r"(?:<{7}|={7}|>{7})(?=[ \r]|$)")
_FENCE = re.compile(r"[ \t]*(`{3,}(?=[^`]*$)|~{3,})(.*)")
# What the reflog says of a commit made in this clone. The others came from elsewhere, or made already.
_MADE = r"^(commit|cherry-pick|revert|am)[: ]|\((pick|reword|squash|fixup|continue)\)"


def conflict(text: str) -> int | None:
    """The line where a conflict that nobody resolved starts, by the marks that Git leaves. One that is whole inside a
    fence is an example, and is not one."""
    fence, start, inside, divided, example = "", None, False, False, None
    for number, line in enumerate(text.split("\n"), 1):
        if mark := _CONFLICT.match(line):
            if mark[0][0] == "<":
                start, inside, divided = number, bool(fence), False
            elif mark[0][0] == "=":
                divided = True
            elif start and divided and not inside:
                return start
            else:
                example, start = example or (start if divided else None), None
        elif (inside or not start) and (edge := _FENCE.match(line)):
            if not fence:
                fence = edge[1]
            elif edge[1].startswith(fence) and not edge[2].strip():  # what goes on after it is no example
                fence, inside, example = "", False, None
    return example  # in a fence that nobody closed


class Git:
    def __init__(self, root: Path):
        self.root = root
        self.available = self._inside_work_tree()

    def run(self, *args: str, env: dict | None = None) -> str:
        result = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL)
        if result.returncode != 0:
            raise AtipSpecError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
        return result.stdout

    def _inside_work_tree(self) -> bool:
        if shutil.which("git") is None:
            return False
        result = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=self.root,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL)
        return result.returncode == 0 and result.stdout.strip() == "true"

    def head(self) -> str | None:
        if not self.available:
            return None
        result = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=self.root,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL)
        return result.stdout.strip() or None

    def rev_exists(self, rev: str) -> bool:
        if not self.available:
            return False
        result = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
                                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL)
        return result.returncode == 0

    def is_ancestor(self, rev: str, of: str) -> bool:
        """Whether the commit `rev` is `of` or one of its ancestors."""
        if not self.available:
            return False
        result = subprocess.run(["git", "merge-base", "--is-ancestor", rev, of], cwd=self.root,
                                capture_output=True, stdin=subprocess.DEVNULL)
        return result.returncode == 0

    def fingerprint(self, exclude: list[str], rev: str | None = None, rewrite=None) -> str:
        """Content hash of the working tree: tracked and untracked files, ignored
        files left out, `exclude` paths removed. Equal trees give equal hashes
        whether or not the content is committed. With `rewrite` (a pathspec and
        a function of a file's text), each file the pathspec matches is hashed
        as the function returns it. Uses a temporary index."""
        index_path = self.run("rev-parse", "--git-path", "index").strip()
        index = Path(index_path) if os.path.isabs(index_path) else self.root / index_path
        descriptor, temp = tempfile.mkstemp(prefix="atipspec-index-")
        os.close(descriptor)
        try:
            if index.is_file():
                shutil.copyfile(index, temp)
                # Its time, as git compares it with each entry's, tells a file rewritten as the index was written.
                stat = index.stat()
                os.utime(temp, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            env = {**os.environ, "GIT_INDEX_FILE": temp}
            if rev:
                self.run("read-tree", rev, env=env)
            else:
                self.run("add", "-A", "--", ".", env=env)
            if exclude:
                # -f: the entries `rev` gave may differ from both the file and HEAD; only this index changes.
                self.run("rm", "--cached", "-r", "-q", "-f", "--ignore-unmatch", "--", *exclude, env=env)
            if rewrite is not None:
                self._rewrite(*rewrite, env)
            return self.run("write-tree", env=env).strip()
        finally:
            os.unlink(temp)

    def _rewrite(self, pathspec: str, change, env: dict) -> None:
        """Pass each file of the index `env` names that `pathspec` matches
        through `change`, a function of its text, in a few git calls whatever
        the number of files."""
        entries = [entry.split("\t", 1) for entry in self.run("ls-files", "-s", "-z", "--", pathspec, env=env)
                   .split("\0") if entry]
        if not entries:
            return
        output = self._bytes("cat-file", "--batch", data="".join(info.split(" ")[1] + "\n" for info, _ in entries)
                             .encode())
        changed = []
        for info, path in entries:
            header, _, output = output.partition(b"\n")
            if len(header.split()) != 3:
                continue   # an object git does not have, as a submodule's commit: nothing to read
            size = int(header.split()[2])
            text = output[:size].decode("utf-8", "surrogateescape")
            output = output[size + 1:]
            rewritten = change(text)
            if rewritten != text:
                changed.append((info.split(" ")[0], path, rewritten.encode("utf-8", "surrogateescape")))
        if not changed:
            return
        with tempfile.TemporaryDirectory(prefix="atipspec-rewrite-") as folder:
            files = []
            for index, (_, _, data) in enumerate(changed):
                files.append(os.path.join(folder, str(index)))
                Path(files[-1]).write_bytes(data)
            ids = self._bytes("hash-object", "-w", "--no-filters", "--stdin-paths",
                              data="".join(name + "\n" for name in files).encode()).decode().split()
        self._bytes("update-index", "-z", "--index-info", env=env, data="".join(
            f"{mode} {oid}\t{path}\0" for (mode, path, _), oid in zip(changed, ids)).encode("utf-8"))

    def _bytes(self, *args: str, data: bytes | None = None, env: dict | None = None) -> bytes:
        result = subprocess.run(["git", *args], cwd=self.root, capture_output=True, input=data, env=env,
                                stdin=None if data is not None else subprocess.DEVNULL)
        if result.returncode != 0:
            raise AtipSpecError(f"git {' '.join(args)} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
        return result.stdout

    def task_commits(self, slug: str, base: str | None = None) -> dict[str, str]:
        """Map task id to the short hash of the first commit in HEAD's history
        whose message carries `[slug:Tn]` (several ids may share one marker)."""
        if self.head() is None:
            return {}
        pattern = re.compile(r"\[" + re.escape(slug) + r":([T0-9,\s]+)\]")
        done: dict[str, str] = {}
        for entry in self.run("log", "--format=%h%x1f%B%x1e", *([f"{base}..HEAD"] if base else [])).split("\x1e"):
            if "\x1f" not in entry:
                continue
            short, message = entry.split("\x1f", 1)
            for match in pattern.finditer(message):
                for task in re.findall(r"T\d+", match.group(1)):
                    done.setdefault(task, short.strip())
        return done

    def _revs(self, base: str | None, target: str | None) -> list[str]:
        revs = [base] if base else ["HEAD"] if self.head() else []
        return revs + ([target] if target else [])

    def _raw(self, revs: list[str], spec: list[str]) -> dict[str, tuple[str, str, str]]:
        """Path to (old object id, new object id, status) for each path that differs."""
        raw = self._text("diff", "--raw", "-z", "--no-abbrev", "--no-renames", *revs, *spec).split("\0")
        found = {}
        for header, path in zip(raw[0::2], raw[1::2]):
            if header.startswith(":"):
                _, _, old, new, status = header[1:].split(" ")
                found[path] = (old, new, status[:1])
        return found

    def _numstat(self, revs: list[str], spec: list[str]) -> dict[str, tuple[str, str]]:
        found = {}
        for entry in self._text("diff", "--numstat", "-z", "--no-renames", "--no-textconv", *revs, *spec).split("\0"):
            added, _, rest = entry.partition("\t")
            deleted, _, path = rest.partition("\t")
            if path:
                found[path] = (added, deleted)
        return found

    def _reads_as_text(self, blob: str, path: str, status: str, new: bool, worktree: bool) -> bool:
        """Whether one side of a change is text in its first 8000 bytes, where
        git looks: no NUL byte, or UTF-8 with NUL bytes, which a script or a
        source file can hold and still run, though git shows it as binary."""
        try:
            if set(blob) != {"0"}:
                head = self._bytes("cat-file", "blob", blob)[:8000]
            elif new and worktree and status != "D":
                file = self.root / path
                if file.is_symlink():
                    return True
                with file.open("rb") as handle:
                    head = handle.read(8000)
            else:
                return True
        except (OSError, AtipSpecError):
            return False
        try:
            codecs.getincrementaldecoder("utf-8")().decode(head)
        except UnicodeDecodeError:
            return b"\0" not in head
        return True

    def _shown_binary_text(self, sides: dict, counts: dict, worktree: bool) -> list[str]:
        """Paths git shows as binary although both sides are text: an
        attribute or a diff driver says so, or a NUL byte in UTF-8 text."""
        return sorted(path for path, (added, _) in counts.items()
                      if added == "-" and path in sides
                      and all(self._reads_as_text(blob, path, sides[path][2], index == 1, worktree)
                              for index, blob in enumerate(sides[path][:2])))

    def _text(self, *args: str) -> str:
        """Output that carries file content or paths, which need not be UTF-8:
        a byte that does not decode is shown as �, never an error."""
        return self._bytes(*args).decode("utf-8", "replace")

    def _text_diff(self, *args: str) -> str:
        """`git diff --text` of text git takes for binary, NUL bytes shown as ␀."""
        return self._text(*args).replace("\0", "\u2400")

    def diff(self, base: str | None, target: str | None = None, exclude: tuple[str, ...] = (".atipspec",),
             omit: tuple[str, ...] = (), only: tuple[str, ...] = ()) -> str:
        """The diff from `base` (or HEAD) to the working tree, or to the tree-ish
        `target`, of the files `only` names, as written, or of all, with the
        `exclude` paths and the files `omit` names, as written, left out. It
        shows the stored content, whatever the local git configuration says: no
        textconv filter, and a text file an attribute marks as binary, or UTF-8
        text with a NUL byte, is shown as text; a byte that is not UTF-8 shows
        as �."""
        revs = self._revs(base, target)
        spec = ["--", *([f":(literal){path}" for path in only] or ["."]), *(f":(exclude){path}" for path in exclude),
                *(f":(exclude,literal){path}" for path in omit)]
        args = ["diff", "--no-color", "--no-ext-diff", "--no-textconv"] + (["--no-renames"] if target else [])
        marked = self._shown_binary_text(self._raw(revs, spec), self._numstat(revs, spec), worktree=target is None)
        text = self._text(*args, *revs, *spec, *(f":(exclude,literal){path}" for path in marked))
        if marked:
            text += self._text_diff(*args, "--text", *revs, "--", *(f":(literal){path}" for path in marked))
        return text

    def diff_files(self, base: str, target: str, only: tuple[str, ...] = ()) -> list[dict]:
        """Each path that differs between two tree-ishes, of those `only`
        names, as written, or of all: status (A, M, D, T), added and deleted
        lines (None for a binary file, judged by content as in `diff`) and the
        object id of the new content (None when deleted)."""
        spec = ["--", *([f":(literal){path}" for path in only] or ["."])]
        sides = self._raw([base, target], spec)
        files = {path: {"path": path, "status": status, "added": None, "deleted": None,
                        "blob": None if status == "D" else new}
                 for path, (_, new, status) in sides.items()}
        counts = self._numstat([base, target], spec)
        for path in self._shown_binary_text(sides, counts, worktree=False):
            # numstat honors the attribute even with --text: count the text diff's lines.
            lines = self._text_diff("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "--no-renames",
                                    base, target, "--", f":(literal){path}").split("\n")
            body = lines[next((index for index, line in enumerate(lines) if line.startswith("@@")), len(lines)):]
            counts[path] = (str(sum(1 for line in body if line.startswith("+"))),
                            str(sum(1 for line in body if line.startswith("-"))))
        for path, (added, deleted) in counts.items():
            if path in files and added != "-":
                files[path].update(added=int(added), deleted=int(deleted))
        return [files[path] for path in sorted(files)]

    def hunks(self, old: str, new: str, path: str) -> list[tuple[int, int, int, int, list[str], list[str]]]:
        """The hunks of the diff of `path` between two tree-ishes, with no
        context, as written: where each starts in `old` and how many lines it
        takes out, where it starts in `new` and how many it puts in (a start
        with no lines names the line before), and those lines."""
        text = self._text("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "--no-renames", "-U0",
                          "--inter-hunk-context=0", old, new, "--", f":(literal){path}")
        hunks = []
        for line in text.split("\n"):
            match = _HUNK.match(line)
            if match:
                hunks.append((*(int(value) if value else 1 for value in match.groups()), [], []))
            elif hunks and line[:1] in ("-", "+"):
                hunks[-1][4 if line[0] == "-" else 5].append(line[1:])
        return hunks

    def changed_between(self, old: str, new: str) -> list[str] | None:
        """Paths that differ between two tree-ishes; None when one of them is not
        in the object store (pruned, or never written here)."""
        for tree in (old, new):
            result = subprocess.run(["git", "cat-file", "-e", f"{tree}^{{tree}}"], cwd=self.root,
                                    capture_output=True, stdin=subprocess.DEVNULL)
            if result.returncode:
                return None
        output = self.run("diff-tree", "-r", "-z", "--name-only", "--no-renames", old, new)
        return [name for name in output.split("\0") if name]

    def blob_text(self, tree: str, path: str) -> str | None:
        """A file's text in a tree-ish, or None when it is not there."""
        result = subprocess.run(["git", "cat-file", "-p", f"{tree}:{path}"], cwd=self.root,
                                capture_output=True, stdin=subprocess.DEVNULL)
        return result.stdout.decode("utf-8", "replace") if result.returncode == 0 else None

    def ignored(self, path: str) -> bool:
        """Whether git ignores `path`: an untracked path an ignore rule matches."""
        result = subprocess.run(["git", "check-ignore", "-q", "--", path], cwd=self.root,
                                capture_output=True, stdin=subprocess.DEVNULL)
        return result.returncode == 0

    def tracks(self, path: str) -> bool:
        """Whether `path` is in the index."""
        return bool(self.run("ls-files", "--", f":(literal){path}").strip())

    def diff_stat(self, base: str | None) -> str:
        args = ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--stat=120"]
        if base:
            args.append(base)
        elif self.head():
            args.append("HEAD")
        return self._text(*args, "--", ".", ":(exclude).atipspec")

    def untracked(self, include_atipspec: bool = False) -> list[str]:
        output = self._text("ls-files", "-z", "--others", "--exclude-standard", "--", ".")
        return [name for name in output.split("\0")
                if name and (include_atipspec or not name.startswith(".atipspec/"))]

    def tracked(self) -> list[str]:
        return [name for name in self._text("ls-files", "-z", "--", ".").split("\0") if name]

    def changed(self, base: str | None) -> list[str]:
        """Paths that differ between the working tree and `base` (or HEAD),
        unquoted."""
        args = ["diff", "--name-only", "-z", "--no-renames"]
        if base:
            args.append(base)
        elif self.head():
            args.append("HEAD")
        return [name for name in self._text(*args, "--", ".").split("\0") if name]

    def exists_at(self, rev: str, path: str) -> bool:
        """Whether `path` exists in the tree of `rev`."""
        if not self.available:
            return False
        result = subprocess.run(["git", "cat-file", "-e", f"{rev}:{path}"], cwd=self.root,
                                capture_output=True, stdin=subprocess.DEVNULL)
        return result.returncode == 0

    def add_worktree(self, path: Path, branch: str) -> None:
        self.run("worktree", "add", "-b", branch, str(path))

    def current_branch(self) -> str | None:
        if not self.available:
            return None
        result = subprocess.run(["git", "branch", "--show-current"], cwd=self.root,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL)
        return result.stdout.strip() or None

    def create_branch(self, name: str) -> None:
        self.run("switch", "-c", name)


def git(root, *argv, data: bytes | None = None):
    """Git as the workspace runs it, whatever it answers: no status refresh, external diffs, fsmonitor, network or
    lazy partial-clone fetch."""
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", *argv],
        cwd=root,
        env={
            **os.environ,
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_TERMINAL_PROMPT": "0",
        },
        capture_output=True,
        check=False,
        **({"stdin": subprocess.DEVNULL} if data is None else {"input": data}),
        timeout=30,
    )


def contents(root, names) -> dict[str, bytes]:
    """What each of these blobs holds, also as `commit:./path`, of those that this clone has. One question to Git for all."""
    asked = [name for name in names if "\n" not in name]
    data, at, found = git(root, "cat-file", "--batch", data="".join(f"{name}\n" for name in asked).encode("utf-8", "surrogateescape")).stdout, 0, {}
    for name in asked:
        end = data.index(b"\n", at)
        size, at = data[at:end].split()[-1], end + 1
        if size.isdigit():
            found[name], at = data[at:at + int(size)], at + int(size) + 1
    return found


def earlier(root, name) -> list[bytes] | None:
    """What the last commits left in this file, the latest first. None if no commit has it, empty if Git did not say."""
    if not kept(root) or not _head(root):
        return None
    try:
        said = git(root, "rev-list", "-n", "20", "HEAD", "--", name)
        made = said.stdout.decode().split()
        return [*contents(root, [f"{commit}:./{name}" for commit in made]).values()] if made or said.returncode else None
    except (subprocess.TimeoutExpired, ValueError):
        return []


@lru_cache(maxsize=64)
def blobs(root, ids) -> dict[str, str]:
    """The text of each of these blobs that this clone has."""
    return {blob: raw.decode("utf-8", "replace") for blob, raw in contents(root, ids).items()}


@lru_cache(maxsize=64)
def texts(root, revision, folder) -> dict[str, str]:
    """What each file of `folder` holds in a commit, by its path."""
    listed = git(root, "ls-tree", "-r", "-z", revision, "--", folder).stdout.decode("utf-8", "replace").split("\0")
    entries = {path: meta.split()[2] for meta, _, path in (line.partition("\t") for line in listed if line)}
    held = blobs(root, frozenset(entries.values()))
    return {path: held.get(blob, "") for path, blob in entries.items()}


@lru_cache(maxsize=64)
def _ours(root, head):
    """The commits of `head` that this clone made or that no branch of a remote has. None when there is no remote: all."""
    if not git(root, "for-each-ref", "--count=1", "refs/remotes").stdout:
        return None
    return {*git(root, "log", "-g", "--all", "--format=%H", "-E", f"--grep-reflog={_MADE}").stdout.decode().split(),
            *git(root, "rev-list", head, "--not", "--remotes").stdout.decode().split()}


@lru_cache(maxsize=64)
def lineage(root, starts, head) -> tuple[list[str], str, dict[str, list[str]]]:
    """Those of ``starts`` that this clone still has, the last commit that all of them come from, and the tree and the parents
    of each commit from that one to them and to ``head``, the first ones first."""
    known, common = [*starts], git(root, "merge-base", "--octopus", *starts)
    if common.returncode:  # Git may have thrown some of them away
        known = git(root, "rev-list", "--no-walk", "--ignore-missing", *starts).stdout.decode().split()
        if not known:
            return [], "", {}
        common = git(root, "merge-base", "--octopus", *known)
    first = common.stdout.decode().strip()
    lines = git(root, "log", "--topo-order", "--reverse", "--format=%H %T %P", head, *known, *[f"{first}^!"] * bool(first)).stdout.decode()
    return known, first, {commit: made for commit, *made in map(str.split, lines.splitlines())}


@lru_cache(maxsize=64)
def _head(root):
    return git(root, "rev-parse", "--verify", "--quiet", "HEAD").stdout.decode().strip() or None


def kept(root):
    """Where Git keeps this checkout: its `.git`, or the folder that this file names in a linked worktree. None without one."""
    place = root / ".git"
    if place.is_file() and not place.is_symlink():
        place = root / (place.read_text(encoding="utf-8", errors="replace").partition("gitdir:")[2].strip() or place)
    return place if place.is_dir() and not place.is_symlink() and shutil.which("git") else None


def around(root):
    """The commit of the Git that this folder is a part of, or None when it has its own, or is in none."""
    top = next((p for p in (root, *root.parents) if (p / ".git").exists()), root)
    return _head(top) if top != root and (top / ".git").is_dir() else None


def forget():
    """What Git says may be another thing now, but for what its commits hold."""
    for question in (history, _ours, _head):
        question.cache_clear()


@lru_cache(maxsize=64)
def history(root, folder, head, *span) -> dict[str, list[tuple]]:
    """What the commits of `span` did to each file of `folder`, the latest first: (commit, whether it is of somebody else, the
    blob that each parent had, the one that it left). The only rule of whose a commit is: of somebody else when a branch of a
    remote has it and this clone did not make it. One question to Git for all the files."""
    ours, found = _ours(root, head), {}
    log = git(root, "log", "-z", "-c", "--no-renames", "--relative", "--raw", "--no-abbrev", "--format=%x01%H", *span, "--", folder)
    for commit, _, changes in (entry.partition("\0") for entry in log.stdout.decode("utf-8", "replace").split("\1")):
        for meta, name in re.findall(r":([0-9a-f ]+) [A-Z]+\0([^\0]+)", changes):
            sides = meta.split()  # the mode of the file on each side, and then its blob
            *before, after = sides[len(sides) // 2:]
            found.setdefault(name, []).append((commit, ours is not None and commit not in ours, before, after))
    return found
