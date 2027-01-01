"""What a command line says that it writes, before it runs. It is only asked in a project whose rules want a person to authorize some
changes before they are made: everywhere else a command is judged by what it changed.

It is a short list of what is known, and not of what is dangerous. A file that the line names is returned. Code written on the line
whose files cannot be read in it is ``code``: the assistant writes them with its editor, that says which. A program that decides
by itself what it writes (a generator, a formatter) is ``program``: a person lets it run, or not. Nothing is run to know it.

This tells nothing of a program that lies about its name, nor of a process that was already running: see docs/limits.md."""

from __future__ import annotations

import ast
import builtins
import posixpath
import re
from contextlib import suppress
from dataclasses import dataclass, field
from itertools import product
from math import prod

from . import remote
from .effects import CHECKS, LOADS, RUNS_PROGRAM, SCRATCH, TEMPORARY, _filter, _outputs, classify_shell, listed, only_parses

MANIFESTS = ("package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "pyproject.toml", "requirements.txt", "uv.lock",
             "poetry.lock", "Cargo.toml", "Cargo.lock", "go.mod", "go.sum", "Gemfile", "Gemfile.lock", "composer.json", "composer.lock")
# These write only the files that they name, or none.
NAMES = {"cp", "mv", "tee", "touch", "truncate", "ln", "rm", "unlink", "install"}
NOTHING = {"kill", "pkill", "killall", "sleep", "wait", "chmod", "chown", "open", "xdg-open", "disown", "ulimit", "umask", "return", "exit", "break", "set", "shift",
           "continue", "caffeinate", "say", "pbcopy", "atipspec", "mkdir", "rmdir", "true", "false", ":", "test", "[", "[[", "export", "unset", "local", "declare", "read"}
KEYWORDS = {"then", "do", "else", "if", "elif", "while", "until", "!", "{", "}", "(", ")", "fi", "done", "time"}
PACKAGES = {"npm", "pnpm", "yarn", "bun", "pip", "pip3", "uv", "poetry", "pdm", "pipenv", "bundle", "gem", "composer", "cargo", "go", "hatch"}
PACKAGE = {"install", "add", "i", "ci", "update", "upgrade", "remove", "uninstall", "sync", "lock", "get", "require", "tidy"}
# What builds, looks, or works somewhere else, and changes no source of the project. Where one leaves what it makes is named.
_ALL = r"(?:\s+(?:-\S+|{}))*\s*$"
KNOWN = re.compile("|".join((
    r"(?:kubectl|helm|redis-cli|mongosh|createdb|dropdb|pg_dump|pg_isready|ping|dig|nslookup|host|traceroute|brew|apt|apt-get|sw_vers|uname|shellcheck|hadolint|openssl|base64|tmux|direnv|nvm|"
    r"fnm|corepack|code|cursor|bat|fd|javac|gcc|g\+\+|clang|clang\+\+|cc|cmake|ninja|xcodebuild|mkdocs|coverage|golangci-lint|jupyter|createuser|vercel|netlify|gcloud|az|heroku|flyctl|nc|lsof|ps|top|free|"
    r"screencapture|sips|ffprobe|identify|osv-scanner|trivy|act|tox|nox|mypy|pyright|flake8|pylint|bandit|swiftlint|tflint|yamllint|actionlint|markdownlint|vale|codespell)\b(?!.*--(?:fix|write)\b)",
    r"(?:docker|podman) (?!run\b.*(?: -v|--volume|--mount)|(?:compose (?:exec|run)|exec)\b.*\b(?:sh|bash|python\d?|node|perl|sed|tee)\b|cp\b)", r"docker-compose (?!(?:exec|run)\b)",
    r"(?:psql|mysql|mariadb|sqlite3|duckdb)\b(?!.*(?:\\o\b|\\copy|\.output|\.once|\.save|\.backup|\.clone|writefile|outfile|dumpfile| -o\b|--output|\btee\b|\bcopy\b))",
    r"terraform (?:init|plan|validate|show|output|state list|version|providers|graph|fmt .*-check)\b", r"aws (?!s3 (?:cp|sync|mv)\b)", r"(?:tar -?[tc]\S*|unzip -l|zipinfo|bash -n|sh -n|zsh -n)(?=\s|$)", r"make (?:help|clean)$",
    r"go (?:build|test|vet|list|version|env|doc|tool|mod (?:download|verify|graph|why))\b", r"cargo (?:build|check|test|bench|doc|tree|clean|metadata|search|audit|clippy(?!.*--fix)|fmt .*--check)\b",
    r"dotnet (?:build|test|restore|clean|list)\b", r"swift (?:build|test|package (?:resolve|show-dependencies))\b", r"flutter (?:test|analyze|build|pub get|doctor)\b", r"mix (?:test|compile|deps\.get)\b",
    r"(?:\./)?(?:gradlew|mvnw|gradle|mvn)" + _ALL.format("clean|test|check|build|verify|compile|package|install|assemble|bootRun|spring-boot:run|dependencies|tasks|[\\w:-]*:?test"),
    r"(?:hatch|pdm|pipenv|poetry) run (?:test|pytest|lint)\b", r"php artisan test\b", r"(?:bundle exec )?(?:rspec|rake test)\b", r"rails (?:test|s(?:erver)?|c(?:onsole)?|routes)\b",
    r"(?:ruff format|black|isort|prettier|dprint|rustfmt|shfmt|biome \w+)\b(?=.* (?:--check|--diff|--list-different|-l|-c|-d)\b)", r"gofmt -[ld]\b", r"ruff check\b(?!.*--fix)", r"eslint\b(?!.*--fix)", r"stylelint\b(?!.*--fix)",
    r"(?:npm|pnpm|yarn|bun) (?:ls|list|audit(?! fix)|view|info|outdated|pack|why|config get|-v|--version|help|root|prefix|bin|whoami|ping|cache|store)\b", r"(?:pip3?|uv pip) (?:list|show|freeze|check|index|download)\b", r"uv (?:tool|venv|python|cache|tree|version|build)\b",
    r"(?:npm|pnpm|yarn|bun) (?:-r |--filter \S+ |workspace \S+ |--prefix \S+ )*(?:run )?(?:dev|start|serve|preview|watch|build|lint|typecheck|check|test)(?::(?:unit|e2e|int|integration|ci|watch|coverage|cov|all|api|ui|web|smoke|prod|dev|types|js|css|docs))?(?![\w:-])(?!.*--(?:fix|write))",
    r"(?:nx|turbo) (?:run )?(?:build|test|lint|dev|serve|typecheck)\b", r"python[\d.]* -m (?:venv|build|json\.tool|py_compile|compileall|zipfile -l|tarfile -[lt]|pip|coverage|pytest|unittest|mypy|timeit|pydoc|site|webbrowser)\b")))
# The tools of an environment are the ones of their name.
INSTALLED = re.compile(r"^(?:[\w./$-]*/)?(?:\.?venv|\.?env|node_modules/\.bin|vendor/bin)/(?:bin/|Scripts/)?(?=[\w.-]+$)")
# Recognized project tasks. Their names alone cannot establish what they write.
SERVES = re.compile(
    r"python[\d.]* -m http\.server\b|php -S\b|(?:npx |bunx |pnpm (?:exec |dlx )?|yarn (?:dlx )?)?(?:serve|http-server|live-server|vite|next (?:dev|start|build)|"
    r"(?:nuxt|astro|ng) (?:dev|serve|build)|wrangler dev|playwright test|cypress run|vitest|jest|tsc)(?![\w:-])(?!.*(?:--fix|--write| -u\b|--update))|"
    r"(?:make|just|task)(?: (?:test|check|lint|build))+$|(?:docker compose|docker-compose) (?:up|down|build|logs|ps|stop|start|restart)\b|"
    r"(?:\./)?(?:gradlew|mvnw|gradle|mvn) (?:test|check|build|verify|compile)$|(?:bundle exec )?rspec\b|"
    r"(?:npm|pnpm|yarn|bun) (?:run )?(?:dev|start|serve|preview|watch|test|build|lint|typecheck|check)(?![\w:-])(?!.*--(?:fix|write))|"
    r"(?:uvicorn|gunicorn|hypercorn|flask run|rails s(?:erver)?)\b|(?:python[\d.]* )?manage\.py (?:runserver|check|test)\b")
# These commands may run project code even when their advertised purpose is verification.
PROJECT_CODE = re.compile(
    r"(?:(?:uv|poetry|hatch|pdm|pipenv) run (?:-\S+ )*)?(?:python[\d.]* -m (?:pytest|unittest|coverage|build)|pytest|py\.test|coverage run|tox|nox)\b|"
    r"(?:go|cargo|dotnet|swift|flutter|mix) (?:build|test|check|bench|compile)\b|(?:gradlew?|mvnw?|php artisan|rake|rails|bundle exec rake)\b|"
    r"docker(?: compose|-compose) (?:exec|run)\b|(?:node|ruby) .*?(?:-r|--require|--import|--loader|--test)\b|(?:nx|turbo|make|just|task)\b")
TASKS = re.compile(r"(?:npm|pnpm|yarn|bun|nx|turbo|make|just|task|rake|grunt|gulp|composer|deno) ")
# The tools with which an assistant looks at a page: what they change is there, and not in the files of the project.
LOOKS_AT = re.compile(r"(?i)^mcp__[\w-]*(?:chrome|browser|playwright|puppeteer|devtools|simulator|computer)|"
                      r"^mcp__.*__(?!.*(?:writ|replac|edit|updat|delet|creat|mov|renam|remov|put|set|save|patch))(?:get|list|read|search|find|fetch|query|view|show|describe|status)|"
                      # And of the client itself, those that look, wait or speak.
                      r"^(?:collaboration)?(?:LSP|\w*Output|Kill\w*|Task\w*|List\w*|Read\w*|Get\w*|Search\w*|\w*Search|Web\w*|SendMessage|Monitor|view_\w+|wait\w*|request_\w+|update_plan|write_stdin|js|computer|"
                      r"browser|Skill|Agent|Todo\w*|Enter\w*|Exit\w*|Cron\w*|Schedule\w*|AskUserQuestion|spawn_agent|send_message|followup_task)$")
# Of Git, what keeps what is here or brings what somebody committed. What makes a change again asks as a program does.
GIT_KEEPS = {"add", "commit", "status", "diff", "log", "show", "branch", "tag", "fetch", "switch", "checkout", "restore", "reset", "rev-parse", "ls-files", "blame", "config",
             "remote", "describe", "shortlog", "reflog", "grep", "init", "push", "merge", "rebase", "pull", "clean", "worktree", "rev-list", "cat-file", "ls-tree", "name-rev", "symbolic-ref", "merge-base",
             "bisect", "check-ignore", "archive", "count-objects", "gc", "fsck", "var", "version", "for-each-ref", "show-ref", "check-attr", "diff-tree", "diff-index", "notes", "lfs"}
DOCUMENT = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?\n(?s:.*?)^\t*\2$", re.MULTILINE)
SETS = re.compile(r"\b(?:unset|read|mapfile|readarray|getopts|select|declare|typeset|local|export|readonly|printf\s+-v|let|eval|source)\b|\(\(")
# Something of the line may not happen, or happen apart: what is set in it may not be so for the rest.
APART = re.compile(r"[({]|\b(?:then|do|else|function)\b|\|\|?\s*$|&&\s*$|(?<!&)&\s*$")
STARTS = re.compile(r"child_process|\bspawn|\bexec|\bfork\b|\bsystem\b|`|popen|%x")
SAVES = re.compile(r"(?i)writ|sav|put_?contents|createWrite|copy|move|unlink|link(?:Sync)?\(|trunc|delet|remov|renam|mkdir|\brm(?:Sync)?\b|\bIO\.|\bFile\.(?!read|exist|basename)|fopen|['\"]\s*>")
# What only reads, or only counts.
READS = re.compile(r"require\((['\"])(?:[\w./@-]+\.json|(?:node:)?(?:path|url|util|os|assert|crypto|querystring|fs))\1\)|\b(?:readFileSync|existsSync|readdirSync|statSync)\b")
BRINGS = re.compile(r"\brequire\b|\bimport\b|\bload\b|\buse\s|\bDeno\b|\bBun\b|\bopen\b|\binclude\b")
KEEPS = re.compile(r"\b(?:exec|eval|compile|getattr|setattr|globals|vars)\b|__(?:builtins|import|subclasses|globals|class|dict|self|bases|mro)__|open\s*\(|writ|renam|replace|unlink|remov|shutil|copy|touch|link|truncate|save|dump|to_\w+\(")
ENVIRONMENT = re.compile(r"(?:^|/)(?:activate(?:\.\w+)?|\.env[\w.-]*|\.envrc|nvm\.sh|\.\w+rc|\.\w*profile)$")


@dataclass
class Said:
    files: set[str] = field(default_factory=set)
    trees: set[str] = field(default_factory=set)  # moved, linked or taken away whole: all that is in them, if they are folders
    code: bool = False
    program: str | None = None
    task: str | None = None  # what the project calls a test, a build or a server: its files say what it does
    own: bool = True  # the temporary folder is that of the system: nothing gave it another name
    line: str = ""  # as it is written
    takes: bool = False  # a command of the line, other than one that writes out a text, uses the words that it is given
    folders: set[str] | None = field(default_factory=lambda: {""})  # every one where the line may be, or None when it does not say it


# Where a project says what each of those names runs.
DEFINES = re.compile(r"(?:^|[/:])(?:package\.json|Makefile|GNUmakefile|makefile|justfile|Justfile|\.justfile|Taskfile\.ya?ml|docker-compose[\w.-]*\.ya?ml|compose\.ya?ml|"
                     r"(?:vite|next|nuxt|astro|webpack|rollup|playwright|vitest|jest)\.config\.\w+|build\.gradle(?:\.kts)?|pom\.xml)$")


def said(line, *, depth=0, folders=("",), own=True):
    """What a line says that it writes. Paths are relative to where it runs, or absolute. Where it is in doubt between some folders,
    each one counts: a `cd` may be of a part of the line, or not have happened."""
    found = Said(folders=set(folders), own=own and not re.search(r"\bTMPDIR\b(?!\}?/)", line), line=line)
    try:
        if doubt := _doubtful(line):  # what is written with one of these is known only when it runs
            line = re.sub(rf"\$(\{{?)(?=(?:{'|'.join(map(re.escape, sorted(doubt)))})\b)", r"$\1unknown_", line)
        parts = remote.Reader().read(line) if depth < 5 else None
    except (ValueError, RecursionError):
        parts = None
    if depth == 0 and (check := CHECKS.search(bare := DOCUMENT.sub(" ", line))) and re.search(rf"{LOADS.pattern}[^\s=]*\+?=", re.sub(r"'[^']*'|\"[^\"]*\"", "", bare)):
        found.program = check[0]  # one of its variables may load code, wherever the line sets it
    if parts is None or len(parts) > 1 and any(part.program == "ln" for part in parts):
        found.code = True  # another name of a file is known once it is there
        if parts is None:
            return found
    found.takes = _takes(parts)
    _parts(found, parts, depth, set() if re.search(r"\bunset\s+-f", line) else {part.written[0] for part, after in zip(parts, parts[1:], strict=False) if len(part.written) == 1 and after.written[:1] == ["{"]} | {
        part.written[1] for part in parts if part.written[:1] == ["function"] and len(part.written) > 1})
    return found


def _takes(parts):
    """Whether a command of these, or of what they hold, uses the words that a function is given (`$@`, `$1`), other than to write them out."""
    return any(_takes(inner) for part in parts for _, _, inner in part.inner) or any(
        part.program not in ("echo", "printf", ":", "true") and re.search(r"\$\{?[@*\d]", " ".join([*part.written, *part.places, *part.sources])) for part in parts)


def _doubtful(line):
    """The variables of the line that may have another value than the one that is read in it: only those that it sets once, by
    themselves and for sure, are known. The one of a `for` has the words that follow it."""
    bare = DOCUMENT.sub(" ", line)
    bare = re.sub(r"'[^']*'", "''", bare)
    given = re.findall(r"(?<![\w$\"'/.=-])(\w+)\+?=(?!=|\$[!?$#](?:\s|;|$))", bare)  # a number of the shell names no file
    loops = re.findall(r"\bfor\s+(\w+)\s+in\b", bare)
    used = set(re.findall(r"\$\{?(\w+)", bare)) & {*given, *loops}

    def sure(name):
        at = re.search(rf"(?:^|[;\n]|&&)[ \t]*(?={name}=)", bare)
        before = bare[:at.end()] if at else ""
        alone = at and re.match(rf"{name}=(?:\"[^\"`]*\"|[^\s;&|()<>`]*)[ \t]*(?:$|[;\n]|&&)", bare[at.end():])
        return bool(alone) and not APART.search(re.sub(r"(?:^|(?<=[;\n&]))[ \t]*\w+=[^\s;&|()]*[ \t]*&&\s*$", "", before) if before.rstrip().endswith("&&") else before)

    return {name for name in used if given.count(name) + loops.count(name) != 1 or name in given and not sure(name) or SETS.search(bare)}


def _parts(found, parts, depth, defined, names=()):
    listed(parts, names)
    for part in parts:
        for _, _, inner in part.inner:
            _parts(found, inner, depth, defined, part.listed)
        _part(found, part, depth, defined)


def _into(found, more):
    found.files |= more.files
    found.trees |= more.trees
    found.code |= more.code
    found.program = found.program or more.program
    found.task = found.task or more.task
    found.folders = None if found.folders is None or more.folders is None else found.folders | more.folders  # an `eval` may have changed it


def _add(found, *names, tree=False):
    for name in names:
        if ".." not in name and (found.own and name.startswith("$") and TEMPORARY.fullmatch(name) or SCRATCH.search(name)):
            continue  # that of AtipSpec for it, or the folder of the system for that; one that is written whole is known to be out of the project, or not
        if found.folders is None and not name.startswith("/") or not name or remote.UNKNOWN in name or re.search(r"[*?\[$`~]|\{.*,.*\}", name):
            found.code = True  # it is known only when it runs
        else:
            places = {posixpath.normpath(posixpath.join(folder, name)) for folder in found.folders or {""}}
            found.files |= places
            if tree:
                found.trees |= places


def _tests(line, words):
    """Whether it only looks or runs the tests. Where the report of the tests goes is named, and it is no source."""
    found = classify_shell(line)
    return found.action == "inspect" and words[0] != "node" or words[0] == "node" and "--test" in words and all(w.startswith("-") for w in words[1:words.index("--test")]) and not {
        "irreversible", "destructive"} & set(found.factors)


def _part(found, part, depth, defined):
    """Add what one command writes."""
    for place in part.places:
        if not place.isdigit() and place not in ("/dev/null", "/dev/stdout", "/dev/stderr", "-"):
            _add(found, place)
    words = list(part.words)
    while words and (words[0] in KEYWORDS or words[0] == "function"):
        words = words[1 + (words[0] == "function"):]
    if not words or words[0] in ("for", "case", "esac", "select", "in") or all(re.match(r"\w+\+?=", w) for w in words):
        return
    if words != part.words:
        _part(found, remote.Part(words, sources=part.sources, given=part.given, document=part.document, piped=part.piped, files=part.files), depth, defined)
        return
    if INSTALLED.match(words[0]):
        _part(found, remote.Part([INSTALLED.sub("", words[0]), *words[1:]], sources=part.sources, given=part.given, document=part.document, piped=part.piped, files=part.files), depth, defined)
        return
    program, options = part.program, [w for w in words[1:] if w.startswith("-")]
    plain = [w for w in words[1:] if w and not w.startswith("-")]
    if program in ("cd", "pushd", "popd"):
        if program == "popd" or not plain or remote.UNKNOWN in plain[0] or re.search(r"[*?$`~]", plain[0]) or found.folders is None:
            found.folders = None
        else:
            found.folders |= {posixpath.normpath(posixpath.join(folder, plain[0])) for folder in found.folders}
            if len(found.folders) > 16:
                found.folders = None
        return
    if program in defined:
        # What it runs is read where the line defines it. What this call gives it is not there: what it reads, and its words when
        # something there other than a text that is written out uses them.
        found.code |= bool(part.given or part.document or part.piped or part.sources) or len(words) > 1 and found.takes
        return
    if len(words) == 2 and words[1] in ("--version", "-v", "-V", "--help", "version", "help") and "/" not in words[0]:
        return
    whole = " ".join(w for w in part.written if w not in KEYWORDS)
    if any(map(PROJECT_CODE.match, (" ".join(words), whole))):
        found.task = found.task or " ".join(words[:3])
    if any(map(SERVES.match, (" ".join(words), whole))) and ("/" not in words[0] or re.match(r"\./(?:gradlew|mvnw)$", words[0])):
        if not re.match(r"python[\d.]* -m http\.server\b|docker(?: compose|-compose) (?:logs|ps)\b", " ".join(words)):
            found.task = found.task or " ".join(words[:3])
        return
    line = " ".join("'" + w.replace("'", "'\\''") + "'" if re.search(r"[^\w./:=@%+-]", w) else w for w in words)
    if "xargs" in part.written and program != "xargs" and not only_parses(part, found.line):  # the files are what another command says
        found.code |= program not in NOTHING and (program in NAMES | {"sed", "awk", "perl"} or part.runs or not (_tests(line, words) or KNOWN.match(line)))
    elif program in ("source", "."):
        if not (plain and ENVIRONMENT.search(plain[0])):
            found.program = found.program or " ".join(words[:2])
    elif program == "trap":
        _into(found, said(plain[0], depth=depth + 1, folders=found.folders or ("",), own=found.own) if plain else Said())
    elif program in ("sed", "awk", "gawk", "mawk"):
        inside = any(re.match(r"-\w*i|--in-place", o) for o in options)
        found.code |= "uncertain" in _filter(program, [w for w in words if w and not re.match(r"-\w*i|--in-place", w)])[1]
        if inside:
            scripts = {after for option, after in zip(words, words[1:], strict=False) if re.fullmatch(r"-[a-hj-z]*[ef]|--expression|--file", option)}
            _add(found, *([w for w in plain if w not in scripts] if scripts else plain[1:]))
    elif program == "git":
        _git(found, words)
    elif only_parses(part, found.line) or "/" not in words[0] and program != "eval" and not (part.runs and (part.document or part.given)) and not TASKS.match(
            line) and program not in NAMES and _tests(line, words):
        return  # it looks, or it runs the tests
    elif program == "perl" and any(re.match(r"-\w*i", o) for o in options):
        _add(found, *plain[1:])
        found.code |= bool(SAVES.search(plain[0]) or STARTS.search(plain[0]) or BRINGS.search(plain[0]) if plain else True)
    elif any(map(KNOWN.match, (" ".join(words), whole))) and "|" not in line and (not part.runs or words[1:2] in (["-m"], ["-n"], ["artisan"])):
        found.task = found.task or (" ".join(words[:3]) if TASKS.match(f"{line} ") else None)
        _add(found, *(place for place in _outputs(program, words) if place not in ("-", "/dev/null")))
        _add(found, *(after for option, after in zip(words, words[1:], strict=False) if option in ("-o", "-out", "-O", "--outfile")))
        if "json.tool" in words and len(after := [w for w in words[words.index("json.tool") + 1:] if not w.startswith("-")]) > 1:
            _add(found, after[1])
    elif program in PACKAGES and (PACKAGE & set(plain[:2]) or words == ["yarn"]):
        _add(found, *MANIFESTS)
    elif part.runs:
        _runs(found, part, depth)
    elif program in NAMES and "/" not in words[0]:
        linked = program == "cp" and any(re.fullmatch(r"-[a-zA-Z]*[ls][a-zA-Z]*|--l[ink]*|--sy[\w-]*", o) for o in options) or program == "install" and "-l" in options  # another name of the same file
        _add(found, *(plain[-1:] if program in ("cp", "install") and not linked else plain), tree=program in ("mv", "ln", "rm"))
        if program == "ln" and len(plain) > 1:  # what a link says is from where the link is
            _add(found, *(posixpath.join(place, w) for w in plain[:-1] for place in (posixpath.dirname(plain[-1]), plain[-1])), tree=True)
        if program in ("cp", "mv", "ln", "install") and len(plain) > 1:
            _add(found, *(posixpath.join(plain[-1], posixpath.basename(w.rstrip("/"))) for w in plain[:-1]))
            if program == "cp" and any(re.match(r"-\w*[rRa]|--rec", o) for o in options):
                away = plain and (plain[-1].startswith(("/tmp/", "/private/tmp/", "/var/folders/")) or plain[-1].startswith("$") and TEMPORARY.fullmatch(plain[-1]))
                found.program = found.program or (None if away else "cp -R")  # what is in that folder is not on the line
        if program in ("cp", "mv", "ln", "install") and any(re.match(r"-t|--target", o) for o in options):
            found.code = True
    elif program in ("curl", "wget"):
        places, addresses, named = remote.destinations(program, words[1:])
        _add(found, *places, *(re.sub(r"[?#].*$", "", a).rstrip("/").rpartition("/")[2] or "index.html" for a in addresses if named or program == "wget" and not places))
    elif program == "gh":
        found.code |= bool({"download", "clone", "-O", "--output"} & set(words)) or any(o.startswith("--output=") for o in options)
    elif program == "sort":
        _add(found, *(after for option, after in zip(words, [*words[1:], ""], strict=False) if option in ("-o", "--output")))
    elif program not in NOTHING or "/" in words[0]:
        found.program = found.program or " ".join(words[:3])


def _git(found, words):
    rest, elsewhere = words[1:], False
    while rest and rest[0].startswith("-"):
        if rest[0] == "-c" and rest[1:] and RUNS_PROGRAM.match(rest[1]):
            found.program = found.program or "git -c"
        elsewhere |= rest[0] in ("-C", "--work-tree", "--git-dir") or rest[0].startswith(("--work-tree=", "--git-dir="))
        rest = rest[2:] if rest[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else rest[1:]
    sub, options = (rest[0], rest[1:]) if rest else ("", [])
    for option, after in zip(options, [*options[1:], ""], strict=False):
        if re.match(r"--ou\w*=", option):
            _add(found, option.partition("=")[2])
        elif re.fullmatch(r"--ou\w*", option) or option == "-o" and sub not in ("commit", "push", "pull") or sub == "config" and option in ("-f", "--file"):
            _add(found, after)
    if sub in ("mv", "rm"):
        _add(found, *(w for w in options if not w.startswith("-")), tree=True)
        _add(found, *(posixpath.join(options[-1], posixpath.basename(w)) for w in options[:-1] if not w.startswith("-")) if sub == "mv" and options else ())
    elif sub == "stash" and options[:1] in (["pop"], ["apply"], ["branch"]) or sub not in GIT_KEEPS | {"", "stash"}:
        found.program = found.program or f"git {sub}"  # it makes a change again, that nobody reads here
    found.code |= elsewhere and (sub not in GIT_KEEPS or any(o.startswith("--ou") for o in options))


def _runs(found, part, depth):
    """What an interpreter does with the code that is on the line, or a file that the line wrote. Another file is a program."""
    codes = [part.code] if part.code is not None else [part.given] if part.reads_code else [text for _, text in part.files]
    if not codes or not all(isinstance(code, str) and code.strip() for code in codes) or part.reads_code and part.piped and not part.document and not part.given:
        found.program = found.program or " ".join(part.words[:3])
        return
    for code in codes:
        if part.shell:
            lost = found.folders is None
            _into(found, said(code, depth=depth + 1, folders=found.folders or ("",), own=found.own))
            found.code |= lost or bool(re.search(r"\$[@*\d]", code))
        elif "py" in part.program:
            files = python(code, _argv(part, code, found.line))
            if files is not None:
                _add(found, *files)
            elif KEEPS.search(code):
                found.code = True
            else:  # it runs something of the project, and says nothing of a file: a person can let it
                found.program = found.program or " ".join(part.words[:2])
        elif STARTS.search(code):
            found.program = found.program or " ".join(part.words[:2])
        elif SAVES.search(code):
            found.code = True
        elif BRINGS.search(READS.sub("", code)):
            found.program = found.program or " ".join(part.words[:2])


def future(tool, args, files):
    """What each file will hold after the change of an editor, as far as its call says it: {file: bytes}. ``files``: where each one is."""
    found = {}
    if tool == "apply_patch":
        return _patched(str(args.get("command") or args.get("input") or ""), files)
    for ref, path in files.items():
        try:
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
        except (OSError, UnicodeDecodeError):
            continue
        if isinstance(args.get("content"), str):
            found[ref] = args["content"].encode()
        elif edits := args.get("edits") if isinstance(args.get("edits"), list) else [args] if isinstance(args.get("new_string"), str) else None:
            for one in edits:
                old, new = str(one.get("old_string") or ""), str(one.get("new_string") or "")
                if old and old not in text:
                    break  # the client refuses it, or it is not what it seems
                text = (text.replace(old, new) if one.get("replace_all") else text.replace(old, new, 1)) if old else new
            else:
                found[ref] = text.encode()
    return found


MARK = re.compile(r"[^\S\n]*\*\*\* (Add File|Update File|Delete File|Move to|End Patch|Begin Patch|End of File)(?:: (.+))?")


def marks(patch, holds=lambda path, line: False):
    """The lines of a patch that say what it does with a file: (its number, what, the file). A client may read them with spaces before
    them. Inside a change of a file, after its `@@`, a line that begins with a space is text of that file, if it ``holds`` it."""
    found, inside, now = [], False, None
    for number, line in enumerate(patch.split("\n")):
        if line.startswith("@@"):
            inside = True
        elif (mark := MARK.fullmatch(line.rstrip("\r"))) and not (inside and line.startswith(" ") and now and holds(now, line[1:])):
            found.append((number, mark[1], mark[2].strip() if mark[2] else None))
            now = found[-1][2] if mark[1] == "Update File" else now if mark[1] in ("Move to", "End of File") else None
            inside = inside and mark[1] == "End of File"
    return found


def _patched(patch, files):
    """The same for a patch: all that it does to each file, in order, and to the one where it moves it. What cannot be followed is left out."""
    found, lost, now = {}, set(), None

    def of(name):
        wanted = posixpath.normpath(name.strip())
        return next((ref for ref, path in files.items() if path.as_posix() == wanted or path.as_posix().endswith("/" + wanted.lstrip("/"))), None)

    def holds(name, line):
        with suppress(OSError, UnicodeDecodeError, KeyError):
            return line in files[of(name)].read_text(encoding="utf-8").split("\n")
        return False

    every, its = patch.split("\n"), marks(patch, holds)
    for (number, kind, name), (end, *_) in zip(its, [*its[1:], (len(every),)], strict=True):
        body = "\n".join(every[number + 1:end])
        ref = of(name) if name else None
        if kind in ("Add File", "Update File", "Delete File"):
            now = ref
        elif kind == "Move to":
            if ref is None or now is None:
                lost |= {ref, now}
                continue
            lost |= {ref} if now in lost else set()
        elif kind != "End of File":
            continue
        if now is None:
            continue
        lines = body.strip("\n").split("\n") if body.strip("\n") else []
        if kind == "Delete File":
            found[now] = ""  # nothing is left in it
        elif kind == "Add File":
            found[now] = "\n".join(line[1:] for line in lines if line.startswith("+"))
        else:
            try:
                text = found[now] if now in found else files[now].read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                lost.add(now)
                continue
            for hunk in re.split(r"(?m)^@@.*$\n?", "\n".join(lines)):
                rows = [row for row in hunk.split("\n") if row[:1] in ("+", "-", " ") or not row]
                old, new = ("\n".join(row[1:] for row in rows if row[:1] != other) for other in ("+", "-"))
                if old.strip() and old not in text:
                    lost.add(now)
                    break
                text = text.replace(old, new, 1) if old.strip() else text + new
            found[now] = text
            if kind == "Move to":
                found[ref], now = text, ref
    return {ref: text.encode() for ref, text in found.items() if ref not in lost}


# ---------------------------------------------------------------- Python
MODULES = {"re", "json", "math", "textwrap", "string", "collections", "itertools", "functools", "datetime", "hashlib", "csv", "sys", "difflib", "html",
           "unicodedata", "pathlib", "os", "os.path", "time", "random", "statistics", "typing", "enum", "dataclasses", "decimal", "fractions", "glob", "fnmatch",
           "base64", "ast", "tokenize", "pprint", "copy", "operator", "uuid", "__future__", "urllib.parse"}
# Of ``os``, what only looks. ``chdir`` would change where the rest is.
LOOKS = {"walk", "listdir", "scandir", "getcwd", "stat", "sep", "linesep", "name", "environ", "getenv", "path", "fspath", "cpu_count", "access", "R_OK", "W_OK", "F_OK"}
BUILTINS = {"print", "len", "range", "enumerate", "zip", "map", "filter", "sorted", "set", "frozenset", "list", "dict", "tuple", "str", "int", "float", "bool", "bytes",
            "min", "max", "sum", "any", "all", "isinstance", "issubclass", "repr", "ord", "chr", "next", "iter", "reversed", "abs", "round", "divmod", "format", "hash",
            "id", "hex", "bin", "oct", "ascii", "slice", "super", "Exception", "ValueError", "AssertionError", "KeyError", "SystemExit", "RuntimeError", "type"}
METHODS = set("""read readlines readline read_text read_bytes write writelines close flush seek tell split splitlines rsplit join strip lstrip rstrip startswith
endswith find rfind index rindex count format lower upper title capitalize casefold swapcase append extend insert pop remove clear sort reverse items keys values get
update add discard setdefault copy group groups groupdict start end span sub subn match search findall finditer fullmatch encode decode exists is_file is_dir
glob rglob iterdir relative_to resolve absolute as_posix stat with_suffix with_name with_stem joinpath partition rpartition zfill ljust rjust center isdigit isalpha
isalnum isspace isupper islower expandtabs translate maketrans splitext basename dirname normpath abspath isfile isdir getsize dumps loads load hexdigest digest
compile escape fromkeys most_common elements total isoformat strftime strptime now today utcnow pprint deepcopy removeprefix removesuffix dedent indent fill wrap shorten unified_diff
ndiff exit cwd home union intersection difference symmetric_difference issubset issuperset isdisjoint walk parse dump iter_child_nodes literal_eval unescape quote
unquote time perf_counter sleep fnmatch filter getroot find findtext iter fromstring tostring md5 sha1 sha256 sha512 b64encode b64decode reader DictReader""".split())
MOST = 200
GROWS = {"append", "extend", "insert", "add", "update", "setdefault", "sort", "reverse", "pop", "remove", "clear", "discard"}
HANDED = {"write_text", "write_bytes", "touch", "open", "write", "writelines", "replace", "rename", "unlink"}


def _argv(part, code, line):
    """What code written on the line finds in `sys.argv`, in the two ways in which a line gives that code to Python itself:
    `python3 - WORDS`, that reads it, and `python3 -c CODE WORDS`. None in any other way: a script in a file has its own name
    first, and an option before them moves every word. None too when the line does not say the words: a shell makes several of
    one, or none, in ways that are only known when it runs."""
    words = part.words
    if not re.fullmatch(r"(?:python|pypy)[\d.]*w?", part.program):
        return None  # what runs is a file, or is not Python
    if part.reads_code and part.code is None and code == part.given and words[1:2] == ["-"]:
        given = words[1:]
    elif part.code is not None and code == part.code and words[1:3] == ["-c", code]:
        given = ["-c", *words[3:]]
    else:
        return None
    written = next((text for text in (f'"{code}"', f"'{code}'", code) if code and text in line), "")  # the code, with its quotes
    out = line.replace(written, " ", 1) if written else line
    # Each word is a plain name, and nothing else of the line takes or gives words: a shell reads the rest in its own way.
    if part.targets or part.places or part.sources or re.search(r"[$`]|\bIFS\b|''|\"\"", out) or not all(re.fullmatch(r"[\w@%+:,./-]+", word) for word in given[1:]):
        return None
    return given


def _opens(node):
    return isinstance(node, ast.Call) and (isinstance(node.func, ast.Name) and node.func.id == "open" or isinstance(node.func, ast.Attribute) and node.func.attr == "open")


def python(code, argv=None):
    """The files that this code writes, or None when they, or what it does, cannot be told by reading it. ``argv``: the words that
    the line gives it, which it may name as `sys.argv[N]`."""
    try:
        return _Code(ast.parse(code), argv).files() if len(code) < 200_000 else None
    except (SyntaxError, ValueError, RecursionError, _Unknown):
        return None


class _Unknown(Exception):
    pass


class _Code:
    def __init__(self, tree, argv=None):
        self.tree, self.names, self.values, self.calls, self.busy, self.argv = tree, {}, {}, {}, set(), argv
        self.handles, self.modules = set(), set()  # the names of what `open` gives, and those of the modules
        # A list that something is put in has more than what is written in it.
        self.grown = {n.func.value.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.attr in GROWS}
        self.grown |= {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del)) and isinstance(n.value, ast.Name)}
        self.functions = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        for node in ast.walk(tree):
            self._learn(node)
        own = {a.arg for function in self.functions.values() for a in ast.walk(function.args) if isinstance(a, ast.arg)}  # in it, that name is what it is given
        if (self.values.keys() | self.functions.keys() | own) & (BUILTINS | {"open"} | self.names.keys()) or len(self.functions) != sum(
                isinstance(n, ast.FunctionDef) for n in ast.walk(tree)):
            raise _Unknown  # a name that is another thing

    def _learn(self, node):
        """Every value that each name is given, wherever it is."""
        if isinstance(node, (ast.AsyncFunctionDef, ast.ClassDef, ast.Delete, ast.Match, ast.NamedExpr, ast.Await)):
            raise _Unknown
        if isinstance(node, ast.Import):
            for one in node.names:
                if one.name not in MODULES:
                    raise _Unknown
                self.names[one.asname or one.name.split(".")[0]] = one.name if one.asname else one.name.split(".")[0]
                self.modules.add(one.asname or one.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in MODULES:
                raise _Unknown
            for one in node.names:
                if one.name == "*" or node.module == "os" and one.name not in LOOKS:
                    raise _Unknown
                self.names[one.asname or one.name] = f"{node.module}.{one.name}"
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                self._give(target, node.value)
                if _opens(node.value) and isinstance(target, ast.Name):
                    self.handles.add(target.id)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            self._give(node.target, node.value if isinstance(node, ast.AnnAssign) else None)
        elif isinstance(node, (ast.For, ast.comprehension)):
            self._each(node.target, node.iter)
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            if _opens(node.context_expr) and isinstance(node.optional_vars, ast.Name):
                self.handles.add(node.optional_vars.id)
            self._give(node.optional_vars, None)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            self.values.setdefault(node.name, []).append(None)
        elif isinstance(node, ast.FunctionDef):
            if node.decorator_list:
                raise _Unknown
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            self.calls.setdefault(node.func.id, []).append(node)
        elif isinstance(node, ast.Lambda):
            for arg in ast.walk(node.args):
                if isinstance(arg, ast.arg):
                    self.values.setdefault(arg.arg, []).append(None)

    def _give(self, target, value):
        if isinstance(target, ast.Name):
            self.values.setdefault(target.id, []).append(value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            same = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts) and not any(isinstance(e, ast.Starred) for e in [*target.elts, *value.elts])
            for n, one in enumerate(target.elts):
                self._give(one.value if isinstance(one, ast.Starred) else one, value.elts[n] if same else None)
        elif isinstance(target, ast.Attribute):
            raise _Unknown  # it may change what a module does

    def _each(self, target, over):
        if isinstance(over, ast.Call) and isinstance(over.func, ast.Attribute) and over.func.attr == "items" and isinstance(over.func.value, ast.Dict) and isinstance(target, ast.Tuple):
            over = ast.List([ast.Tuple([k, v]) for k, v in zip(over.func.value.keys, over.func.value.values, strict=True) if k is not None])
        elif isinstance(over, ast.Dict):
            over = ast.List([k for k in over.keys if k is not None])
        elif isinstance(over, ast.Name) and not self.grown and len(given := self.values.get(over.id, [])) == 1 and isinstance(given[0], (ast.List, ast.Tuple, ast.Set)):
            over = given[0]
        for one in over.elts if isinstance(over, (ast.List, ast.Tuple, ast.Set)) else [None]:
            self._give(target, None if isinstance(one, ast.Starred) else one)

    def _parameter(self, name):
        """What the calls of a function give to this parameter of it, or None when it is not one."""
        found = []
        for function in self.functions.values():
            args = [*function.args.posonlyargs, *function.args.args]
            names = [a.arg for a in args]
            if name in {a.arg for a in ast.walk(function.args) if isinstance(a, ast.arg)} - set(names):
                raise _Unknown
            if name in names:
                at, late = names.index(name), len(names) - len(function.args.defaults)
                for call in self.calls.get(function.name, []):
                    if any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords):
                        raise _Unknown
                    given = call.args[at] if at < len(call.args) else next((k.value for k in call.keywords if k.arg == name), None)
                    found.append(given if given is not None else function.args.defaults[at - late] if at >= late else None)
        return found

    def texts(self, node):
        """Every text that an expression may be."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return {node.value}
        if isinstance(node, ast.Name):
            given = [*self.values.get(node.id, []), *self._parameter(node.id)]
            if not given or None in given or node.id in self.busy:
                raise _Unknown
            self.busy.add(node.id)
            try:
                return set().union(*map(self.texts, given))
            finally:
                self.busy.discard(node.id)
        if isinstance(node, ast.JoinedStr):
            return self._joined([self.texts(v.value if isinstance(v, ast.FormattedValue) and v.conversion == -1 and v.format_spec is None else v) for v in node.values], "")
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
            return self._joined([self.texts(node.left), self.texts(node.right)], "/" * isinstance(node.op, ast.Div))
        if isinstance(node, ast.IfExp):
            return self.texts(node.body) | self.texts(node.orelse)
        if isinstance(node, ast.Call) and not node.keywords and self.named(node.func) in ("pathlib.Path", "os.path.join", "pathlib.PurePath"):
            return self._joined([self.texts(a) for a in node.args], "/")
        if isinstance(node, ast.Subscript) and self.named(node.value) == "sys.argv":
            return self._given(node)
        raise _Unknown

    def _given(self, node):
        """The word of the line that `sys.argv[N]` is. Only when the code does nothing else with that list than to read one of its
        words by its number: any other use of it may change what is there."""
        read = {id(n.value) for n in ast.walk(self.tree) if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load) and isinstance(n.slice, ast.Constant) and type(n.slice.value) is int}
        if self.argv is None or any(self.named(n) == "sys.argv" and id(n) not in read for n in ast.walk(self.tree) if isinstance(n, (ast.Name, ast.Attribute))):
            raise _Unknown
        at = node.slice.value if isinstance(node.slice, ast.Constant) and type(node.slice.value) is int else -1
        if not 0 <= at < len(self.argv):
            raise _Unknown
        return {self.argv[at]}

    def _joined(self, parts, between):
        if prod(map(len, parts)) > MOST:
            raise _Unknown
        made = {(posixpath.join(*one) if between else "".join(one)) for one in product(*parts)} if parts else {"."}
        if any("\0" in one for one in made):
            raise _Unknown
        return made

    def named(self, node):
        """The full name of what is called, when it is of a module."""
        if isinstance(node, ast.Name):
            return self.names.get(node.id)
        if isinstance(node, ast.Attribute) and (base := self.named(node.value)):
            return f"{base}.{node.attr}"
        return None

    def borrowed(self, node):
        """Whether a module is reached through another one, that imported it: `re.sys`, `pathlib.os`."""
        base = self.named(node.value)
        return base in MODULES and f"{base}.{node.attr}" not in MODULES and node.attr in {m.partition(".")[0] for m in MODULES} | {
            "io", "codecs", "builtins", "subprocess", "shutil", "importlib", "_os", "open"} and node.attr not in ("time", "string", base)

    def files(self):
        found = set()
        called = {id(n.func) for n in ast.walk(self.tree) if isinstance(n, ast.Call)}
        of = {id(n.value) for n in ast.walk(self.tree) if isinstance(n, ast.Attribute)}
        if any(isinstance(n, ast.Name) and n.id in self.modules and id(n) not in of for n in ast.walk(self.tree)):
            raise _Unknown  # a module that is given another name, or handed to something: what is done to it there is not read here
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Attribute) and node.attr in HANDED | GROWS and id(node) not in called:
                raise _Unknown  # it is given to something else, that calls it with anything
            if isinstance(node, ast.Attribute) and id(node) not in called and id(node) not in of and self.named(node.value) == "os" and node.attr not in LOOKS:
                raise _Unknown  # and so is what `os` does, that is refused when it is called here
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "type":
                raise _Unknown  # what a kind of thing does with what it is given is known when it runs
            if isinstance(node, ast.Attribute) and (node.attr.startswith("_") or self.borrowed(node) or (self.named(node) or "").startswith("sys.") and node.attr not in (
                    "argv", "stdin", "stdout", "stderr", "exit", "version_info", "version", "platform", "maxsize", "path", "executable", "byteorder", "prefix", "getsizeof")):
                raise _Unknown
            if isinstance(node, ast.Name) and (node.id.startswith("__") and node.id != "__name__" or hasattr(builtins, node.id) and node.id not in BUILTINS | {
                    "open", "True", "False", "None", "OSError", "FileNotFoundError", "UnicodeDecodeError", "TypeError", "IndexError", "StopIteration", "BaseException"}):
                raise _Unknown
            if isinstance(node, ast.Call):
                found |= self.call(node)
        for name in self.functions.keys() | {"open"}:  # one that is handed to another could be called with anything
            if sum(isinstance(n, ast.Name) and n.id == name for n in ast.walk(self.tree)) != len(self.calls.get(name, [])):
                raise _Unknown
        return found

    def call(self, node):
        name = self.named(node.func)
        if isinstance(node.func, ast.Name) and name is None:
            if node.func.id == "open":
                return self.opened(node, node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "file"), None), 1)
            if node.func.id in BUILTINS or node.func.id in self.functions:
                return set()
            raise _Unknown
        if name:
            module, _, last = name.rpartition(".")
            if module == "os" and last in ("makedirs", "mkdir"):
                return set()  # an empty folder
            if module == "os" and last not in LOOKS or module == "sys" and last != "exit" or name in ("pathlib.Path.home", "glob.os"):
                raise _Unknown
            if name in ("pathlib.Path", "pathlib.PurePath", "glob.glob", "glob.iglob") or last in METHODS and last != "open" or last in LOOKS and module == "os" or (
                    module in ("collections", "itertools", "functools", "datetime", "textwrap", "string", "decimal", "enum", "dataclasses", "fractions", "random", "math")):
                return set()
            raise _Unknown
        if not isinstance(node.func, ast.Attribute):
            raise _Unknown
        verb = node.func.attr
        if verb in ("write_text", "write_bytes"):
            return self.texts(node.func.value)
        if verb in ("touch", "mkdir"):
            return self.texts(node.func.value) if verb == "touch" else set()
        if verb == "open":
            return self.opened(node, node.func.value, 0)
        if verb in ("write", "writelines") and not (_opens(node.func.value) or isinstance(node.func.value, ast.Name) and node.func.value.id in self.handles and all(
                value is None or _opens(value) for value in self.values.get(node.func.value.id, [])) or (self.named(node.func.value) or "").startswith("sys.std")):
            raise _Unknown  # of something that is no open file: it may be given a path
        if verb == "replace" and len(node.args) in (2, 3) or verb in METHODS:
            return set()
        raise _Unknown  # `rename`, `unlink`, or something of an object that nobody knows

    def opened(self, node, path, at):
        mode = node.args[at] if len(node.args) > at else next((k.value for k in node.keywords if k.arg == "mode"), None)
        if any(k.arg in (None, "opener") for k in node.keywords) or any(isinstance(a, ast.Starred) for a in node.args):
            raise _Unknown
        if mode is None or isinstance(mode, ast.Constant) and isinstance(mode.value, str) and not set(mode.value) & set("wax+"):
            return set()
        if path is None:
            raise _Unknown
        return self.texts(path)
