"""Declared effects for every tool AtipSpec can observe or expose.

A tool is classified by a table, never by a name pattern alone. A shell line is split into its simple
commands and the most severe one decides. The common ones are in a table. Of the others (shells,
interpreters, `ssh`, programs nobody declared) no attempt is made to know what they do: they are an edit
with uncertain effects, and when they name something grave, such as `rm` or `terraform apply`, a person decides.
A file with credentials or AtipSpec's own control files are looked for in every word. Classification only
selects the policy input: the decision is always taken by ``policy.assessment`` and ``policy.workflow``.
"""

from __future__ import annotations

import posixpath
import re
import shlex
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from itertools import pairwise, takewhile

from . import remote
from .remote import UNKNOWN

# Effect vocabulary. "state" means AtipSpec's own operational records, which the
# service validates itself; it never changes workspace sources.
EFFECTS = ("read", "state", "write", "delete", "execute", "network", "delegate", "interaction", "unknown")


@dataclass(frozen=True)
class Effect:
    effect: str
    action: str
    factors: tuple[str, ...] = field(default_factory=tuple)
    delegation: bool = False
    downloads: tuple[str, ...] = ()  # names of the files it brings from elsewhere
    unpacks: tuple[str, ...] = ()  # folders where it leaves others, whose names it does not say

    @property
    def mutation(self) -> bool:
        return self.action != "inspect"

    @property
    def writes(self) -> bool:
        """Whether a file that appeared during the call may be its work. A declared read cannot be."""
        return self.mutation or self.effect in ("execute", "delegate", "unknown") or "network" in self.factors


# AtipSpec's MCP tools. Each must be declared here; ``tests`` enforce completeness.
MCP_EFFECTS = {
    "status": "read",
    "search": "read",
    "graph": "read",
    "context": "read",
    "task": "read",
    "tasks": "read",
    "show": "read",
    "agents": "read",
    "review": "read",
    "evidence": "read",
    "doctor": "read",
    "begin": "state",
    "finish": "state",
    "resume": "state",
    "checkpoint": "state",
    "remember": "state",
}

# Native tools documented by each provider (tool_name in hook envelopes).
NATIVE = {
    # Claude Code
    "Read": ("read", "inspect"),
    "Glob": ("read", "inspect"),
    "Grep": ("read", "inspect"),
    "LS": ("read", "inspect"),
    "NotebookRead": ("read", "inspect"),
    "WebSearch": ("network", "inspect"),
    "WebFetch": ("network", "inspect"),
    "TodoWrite": ("interaction", "inspect"),
    "TaskCreate": ("interaction", "inspect"),
    "TaskUpdate": ("interaction", "inspect"),
    "TaskList": ("interaction", "inspect"),
    "TaskGet": ("interaction", "inspect"),
    "AskUserQuestion": ("interaction", "inspect"),
    "ExitPlanMode": ("interaction", "inspect"),
    "EnterPlanMode": ("interaction", "inspect"),
    "Skill": ("read", "inspect"),
    "ToolSearch": ("read", "inspect"),
    "Edit": ("write", "edit"),
    "Write": ("write", "edit"),
    "MultiEdit": ("write", "edit"),
    "NotebookEdit": ("write", "edit"),
    "Agent": ("delegate", "inspect"),
    "Task": ("delegate", "inspect"),
    # Codex
    "apply_patch": ("write", "edit"),
    "update_plan": ("interaction", "inspect"),
    "spawn_agent": ("delegate", "inspect"),
    "view_image": ("read", "inspect"),
}
SHELLS = {"Bash", "PowerShell", "exec_command", "shell", "local_shell", "Monitor"}

READ_PROGRAMS = {
    "pwd", "ls", "cat", "head", "tail", "wc", "rg", "grep", "egrep", "fgrep", "tree", "stat", "file",
    "less", "more", "which", "whoami", "date", "env", "printenv", "du", "df", "diff", "cmp", "sort",
    "uniq", "cut", "tr", "jq", "yq", "basename", "dirname", "realpath", "readlink", "true", "false",
    "test", "[", "[[", "echo", "printf", "uname", "id", "hostname", "sha256sum", "shasum", "md5sum",
    "nl", "tac", "xargs", "od", "hexdump", "strings", "column", "fold", "comm", "paste", "join", "seq", "sleep", "ps", "lsof",
    # Shell builtins that only change the shell itself. `cd` also moves the base of relative paths.
    "cd", "pushd", "popd", "dirs", "type", "export", "set", "unset", "shift", "local", "declare", "read", "wait",
    "exit", "return", "break", "continue", ":",
}
# Options that make a reading program write a file or run another program, grouped or abbreviated as well.
WRITE_OPTIONS = {program: re.compile(pattern) for program, pattern in {
    "sort": r"-[bCcdfghiMmnRrsuVz]*o|--o|--com", "tree": r"-[A-Za-z]*o|--output", "date": r"-[uRj]*s|--s",
    "yq": r"-[CMNPrjneRSyYct0]*[is]|--in-?place|--split", "rg": r"--pre(?:=|$)|--hostname-bin",
    "less": r"-[A-Za-z]*[oO]|--(?i:log)", "lsof": r"[-+]\w*D", "file": r"-[A-Za-z]*C|--comp",
}.items()}
# How many plain arguments a program takes before one of them is something to write or set.
ARGUMENTS = {"uniq": 1, "hostname": 0}
# Variables that make a reading program run another one.
RUNS_OTHER = re.compile(
    r"(?:PATH|LD_\w+|DYLD_\w+|BASH_ENV|ENV|PAGER|LESSOPEN|LESSCLOSE|GIT_(?:EXTERNAL_DIFF|PAGER|SSH\w*|\w*EDITOR|ASKPASS|"
    r"EXEC_PATH|CONFIG\w*))=(?!(?:cat|/dev/null)?$)"
)
# What agents ask of a toolchain, and nothing else, before working.
VERSION = {"--version", "-V", "-v", "version", "--help", "-h"}
SCRATCH = re.compile(r"(?:^|/)\.atipspec/tmp(?:/|$)")
# Words that only delimit a command inside a compound one.
DELIMITERS = {"for", "select", "case", "done", "fi", "esac", "}"}
TEST_PROGRAMS = {"unittest", "pytest", "tox", "nox", "jest", "vitest", "mocha", "rspec", "phpunit", "ctest"}
RUNNERS = {
    ("npm", "test"), ("npm", "run"), ("pnpm", "test"), ("yarn", "test"), ("go", "test"), ("go", "vet"),
    ("cargo", "test"), ("cargo", "check"), ("cargo", "clippy"), ("mvn", "test"), ("gradle", "test"),
    ("make", "test"), ("dotnet", "test"), ("ruff", "check"), ("mypy", None), ("pyright", None), ("tsc", None),
    ("eslint", None),
}
GIT_READ = {"status", "diff", "log", "show", "blame", "rev-parse", "ls-files", "grep", "describe", "shortlog",
            "ls-tree", "cat-file", "rev-list", "merge-base", "name-rev", "for-each-ref", "show-ref", "check-ignore",
            "diff-tree", "count-objects", "version"}
# Subcommands that throw away work which is not committed, by the options that make them do it.
GIT_DISCARDS = {
    "checkout": r"-[a-zA-Z]*[fp]|--force$|--patch$|--$", "switch": r"-[a-zA-Z]*f|--force$|--discard-changes$", "reset": r"--(?:hard|keep|merge)$",
    "worktree": r"-f$|--force$",
}
# Forms of the subcommands below that only list. Any other form keeps the effect of the subcommand.
GIT_LISTS = {
    "branch": ("", "-a", "-r", "-v", "-vv", "-av", "-avv", "--all", "--remotes", "--show-current", "--list",
               "--list *", "--contains *", "--merged *", "--no-merged *"),
    "tag": ("", "-l", "-l *", "--list", "--list *", "--contains *", "--points-at *"),
    "remote": ("", "-v", "--verbose", "get-url *"),
    "stash": ("list", "list *", "show", "show *"),
    "worktree": ("list", "list *"),
    "submodule": ("", "status", "status *"),
    "config": ("--get *", "--get-all *", "--get-regexp *", "--list", "--list *", "-l", "get *", "list", "list *"),
    "reflog": ("", "show", "show *"),
}
GIT_WRITE = {"add", "commit", "stash", "mv", "restore", "switch", "checkout", "branch", "tag", "apply", "am",
             "cherry-pick", "revert", "init", "worktree"}
GIT_INTEGRATE = {"push", "merge", "rebase", "pull", "clone", "remote", "submodule"}
DELETE_PROGRAMS = {"rm", "unlink", "rmdir", "shred", "remove-item", "del", "rd", "rimraf", "dropdb"}
# The same in the code given to an interpreter.
DELETES = re.compile(r"\brmtree\b|\bos\.(?:remove|unlink|rmdir|removedirs)\b|\bfs\.(?:promises\.)?(?:rm|unlink|rmdir)\w*\(|"
                     r"\bunlink\b|\brm(?:Sync|dirSync)\(|\bunlinkSync\(|\bFile\.delete\b|\brm_rf?\b|\bsystem\(\s*['\"]\s*rm\s")
TEMPORARY = re.compile(r"(?:(?:/private)?/tmp|/(?:private/)?var/folders/[\w/+-]+/T|\$\{?TMPDIR\}?)/+[^/*?$`\[{\s][^*?$`\[{]*")
# What a command does that puts something in front of its users, or deletes, migrates or integrates, by how it starts.
# Options may come before the subcommand.
_SCRIPT = r"(?:npm|pnpm|yarn|bun|make|just)(?: run| run-script)?(?: --?[\w-]+(?:=\S+| (?!-)\S+)?)* "
ACTIONS = tuple((action, re.compile("|".join(patterns))) for action, patterns in {
    "deploy": (
        r"(?:terraform|tofu|terragrunt|cdk|pulumi) (?:run-all )?(?:apply|destroy|deploy|up)\b",
        r"kubectl (?:apply|delete|replace|patch|scale|set|rollout (?:restart|undo))\b",
        r"helm (?:install|upgrade|uninstall|rollback)\b",
        r"(?:docker|podman) (?:image )?push\b",
        r"(?:npm|pnpm|yarn|cargo|uv|poetry) publish\b|twine upload\b",
        r"gh (?:release(?! (?:view|list)\b)|workflow run|repo create .*--push)",
        r"(?:vercel|netlify) .*--prod",
        r"(?:fly|flyctl|firebase|wrangler|serverless|sls|eb) deploy\b|gcloud .*\bdeploy\b",
        r"ansible-playbook\b|heroku \S*(?:rollback|promote|reset|destroy)",
        r"deploy(?:\.\w+)?(?: |$)",
        _SCRIPT + r"(?:deploy|publish|release)(?!:(?:notes|dry-?run|check))(?::[\w:-]+)?(?: |$)",
        _SCRIPT + r"deploy-[\w-]+(?: |$)",
        r"make (?:[\w.-]+ )+(?:deploy|publish|release)(?: |$)",
    ),
    "delete": (
        r"gh repo delete\b|(?:docker|podman) (?:\w+ prune|volume rm)\b",
        r"docker-compose down .*(?:-\w*v\b|--volumes)|(?:aws|gsutil) .*\b(?:rm|rb)\b",
        r"(?:docker|podman|docker-compose) (?:container )?rm(?: .*)? (?:-\w*[fv]\w*|--force|--volumes)(?: |$)",
        r"(?:pip|pip3|uv|pipx) (?:\w+ )?uninstall (?:.* )?atipspec(?: |$)",
    ),
    "migrate": (
        r"(?:alembic (?:upgrade|downgrade)|(?:flyway|prisma|manage\.py) migrate|(?:bundle exec )?rails db:migrate|knex migrate:latest)(?: |$)",
    ),
    "integrate": (r"gh (?:repo clone|pr merge)\b",),
    "export": (r"gh gist create\b",),
}.items())
LOOKS = re.compile(r"(?:docker|podman|docker-compose) (?:ps|logs|images|top|port|inspect)\b|"
                   r"gh (?:pr|issue|run|release|workflow|repo|label) (?:view|list|diff|checks|status)\b")
SQL = re.compile(r"(?i)\b(?:drop\s+(?:table|database|schema)|truncate\s+(?:table\s+)?\w+|delete\s+from)\b")
# Another client may run without the hooks of this workspace, or change them.
CLIENTS = {"claude", "claude-code", "codex"}
SENDS = {
    "curl": rf"--(?:data|form|json|upload-file|url-query)|-[{remote.FLAGS}]*[dFT]", "wget": r"--(?:post|body)-",
} | dict.fromkeys(("http", "https", "xh", "xhs"), r"(?i)(?:post|put|patch|delete)$|--raw|(?!-)[^\s:=@/?]+(?::?=(?!=)|[:=]{0,2}@)")
METHOD = re.compile(rf"(?:-[{remote.FLAGS}]*X|--(?:request|method)=?)(.*)")
# Options of curl that say what is sent to an address, and with no other host in them.
_CURL_NAMES = r"--(?:data[\w-]*|json|form[\w-]*|header|request|output|write-out|max-time|cookie|user-agent)"
_CURL_VALUE = rf"-[{remote.FLAGS}]*[dHXFobAemw]|{_CURL_NAMES}"
_CURL_LONG = rf"{_CURL_NAMES}=.*|--(?:silent|show-error|fail|include|verbose|insecure|compressed)"
# In a substitution of an address: what a file or the environment says.
FROM_FILE = re.compile(
    r"\s*(?:<|(?:cat|base64|head|tail|od|xxd|hexdump|strings|jq|yq|sed|awk|grep|tar|gzip|openssl|nl|tac|env|printenv|"
    r"git\s+(?:show|diff))\b)")
SENDS_CODE = re.compile(r"requests\.(?:post|put|patch)|[(,]\s*data\s*=|method\s*[:=]\s*['\"]?(?:POST|PUT|PATCH)")
THIS_MACHINE = re.compile(r"(?:https?://)?(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?:[/?#].*)?$")
# Options of programs that otherwise only read or run checks, followed by the file or folder they write.
OUTPUT_OPTIONS = {
    "curl": r"-D|--dump-header|-c|--cookie-jar|--trace(?:-ascii)?|--stderr|--etag-save|--hsts|--alt-svc|--libcurl|--output-dir",
    "wget": r"-o|--output-file|-a|--append-output|--save-cookies|--warc-file|--rejected-log",
    None: r"--?(?:junit-?xml|output[\w.-]*|out-?(?:file|dir)|log-?file|log-junit|basetemp|html|result-?log|[\w-]*report-file|"
          r"report-log|cov-report|coverage-?(?:dir|directory|html|text|clover|xml|cobertura|php)|(?:cover|cpu|mem|block|mutex)profile|"
          r"results-directory|target-dir|cache-(?:location|dir)|test-reporter-destination|declarationdir|[\w-]+-report)",
}
SHORT_OUTPUT = {"eslint", "ruff", "go", "rspec", "dotnet"}  # their `-o` names a file
# Options with which a check rewrites the sources or its own expectations.
REWRITES = re.compile(r"--(?:unsafe-)?fix(?:es)?(?:-dry-run)?$|--update-?snapshots?$|--snapshot-update$|--ci-update$")
SHORT_REWRITES = {("jest", "-u"), ("vitest", "-u")}
PRIVILEGED = {"sudo", "su", "doas", "chown", "chmod", "launchctl", "systemctl"}
# A coding agent must never record its own approval or relax AtipSpec through the shell. The check
# is on normalized tokens of the whole command, not on one spelling: any mention of atipspec
# together with a decision verb is refused, whatever the order, quoting or indirection.
# `accept` is excluded: in guided delivery the assistant records the person's decision with the
# approval code they gave, behind the client's own permission prompt.
# `hook` is what a client calls to say what happened: from a shell it could tell that a person approved.
DECISIONS = {"approve", "deny", "reject", "changes", "redirect", "scope", "cancel", "reopen", "disconnect",
             "--disconnect", "hook"}
# Files that hold AtipSpec's own state, policy or client integration. Writing them from a shell
# could forge tasks or approvals or remove the hooks. Not AtipSpec's scratch folder, nor the long
# tool results Claude Code saves under its own folder and tells the agent to read.
PROTECTED = re.compile(
    r"(?:^|/)(?:\.atipspec(?:$|/(?!tmp(?:/|$)))|\.claude(?:$|/(?!projects/[^/]+/[^/]+/tool-results/))|\.claude\.json$|\.(?:codex|agents)(?:/|$)|\.mcp\.json$|CLAUDE\.md$|"
    r"AGENTS(?:\.override)?\.md$|state\.db|index\.db)", re.IGNORECASE  # as macOS and Windows find files
)
# The same names, for a path with wildcards or with variables whose value is not on the line.
PROTECTED_NAMES = (".atipspec", ".claude", ".codex", ".agents", ".mcp.json")
PROTECTED_TEXTS = ("claude.md", "agents.md", "agents.override.md")
PROTECTED_FILES = {"settings.json", "settings.local.json", "workspace.json", "workspace.shared.json", "local.json", "hooks.json",
                   "config.toml"}
# What holds credentials, for every tool: a file of data or a key. A template that shows which ones are needed does
# not, and neither does the code that reads them.
_SECRET = (
    r"\.env(?!(?:\.[\w-]+)*\.(?:example|sample|template|dist)(?:$|[/\s]))(?:rc|(?:\.[\w-]+)+)?|\.ssh|id_(?:rsa|dsa|ecdsa|ed25519)|"
    r"credentials\.json|\.netrc|\.npmrc|\.pypirc|\.pgpass|\.aws|\.gnupg|\.git-credentials|\.kube/config|\.docker/config\.json")
_DATA = r"\.(?:json5?|ya?ml|toml|ini|cfg|conf|properties|txt|xml|csv|env|enc|gpg|age|db|sqlite3?|bak|tfvars)"
SECRET_FILE = (rf"(?i)(?:^|/)(?:(?:{_SECRET})(?:$|/)|(?:secrets?|credentials)(?:\.[\w-]+)*{_DATA}$)|\.(?:pem|key|p12|pfx)$|"
               rf"^(?:\./)?(?:secrets?|credentials)/$|^(?>(?:[^/]*/)*?(?:secrets?|credentials)/(?:[^/]*/)*)(?:[^/.]+|[^/]*{_DATA}|[^/]*\*)$")
SENSITIVE = re.compile(rf"(?i)(?:^|[/\s=@<:])(?:{_SECRET})(?:$|[/\s])|\.(?:pem|key|p12|pfx)(?:$|\s)")
SENSITIVE_NAMES = (".env", ".envrc", ".env.local", ".ssh", ".netrc", ".npmrc", ".pypirc", ".pgpass", ".aws", ".gnupg", "id_rsa",
                   "id_ed25519", "id_ecdsa", "id_dsa", "credentials.json")
# What makes words or commands again of a text that was written.
READ_BACK = re.compile(r"\b(?:xargs|parallel|read|mapfile|readarray|system|exec)\b|files?-from|from-file|\s-\w*T|`|[$<]\((?!\s*cat <<)|(?:\b(?:ba|z|da|k)?sh|source|\s\.|<) +[^-\s<]")
# In code that names a secret: what may send it, and what only opens it for a library.
NETWORK = re.compile(remote.FETCHES.pattern + r"|\b(?:socket|smtplib|ftplib|http\.client|HTTPS?Connection|urllib|aiohttp|boto3|paramiko|axios|WebSocket|fsockopen)\b|"
                     r"\bNet::|IO::Socket|['\"](?:node:)?(?:https?|net|tls)['\"]|(?<![\w./-])(?:scp|rsync|sftp|ssh|nc|ncat|netcat|socat|aws|gsutil)\b")
OPENS = re.compile(r"\b(?:load_dotenv|dotenv_values|config)\([^()]*\)|[(,]\s*(?:verify|cert)\s*=\s*(?:\([^()]*\)|[^,()\n;]+)")
GLUED = re.compile(r"^-[A-Za-z]+(?=[.~/])")  # `-o.claude/x` is `-o .claude/x`
ATIPSPEC_READ = {"status", "tasks", "agents", "search", "context", "graph", "impact", "doctor", "monitor", "events",
                 "review", "approvals", "evidence", "show", "--version", "--help", "help", "provider"}
ATIPSPEC_STATE = {"begin", "finish", "checkpoint", "resume", "verify", "sync", "index", "title", "withdraw"}
# In a text that nobody understands, the words worth looking at what follows them.
GRAVE = DELETE_PROGRAMS - {"rd", "del"} | PRIVILEGED - {"chmod"} | CLIENTS | {
    "git", "find", "terraform", "tofu", "terragrunt", "kubectl", "helm", "pulumi", "cdk", "docker", "gh", "npm", "cargo", "twine", "vercel",
    "netlify", "fly", "firebase", "alembic", "flyway", "prisma", "knex", "rails", "manage.py", "aws", "gsutil", "scp", "rsync",
    "make", "just", "pnpm", "yarn", "gcloud", "heroku", "wrangler", "serverless", "sls", "ansible-playbook"}
WRITES = {"cp", "mv", "touch", "mkdir", "ln", "tee", "patch", "install"}
INSTALLERS = {"pip", "pip3", "npm", "pnpm", "yarn", "bun", "brew", "apt", "apt-get", "cargo", "go", "gem"}
# Known, and with nothing grave to say: what they name is data.
PLAIN = INSTALLERS | TEST_PROGRAMS | {program for program, _ in RUNNERS} | {
    "gh", "docker", "podman", "docker-compose", "atipspec", "uv", "poetry", "pipenv", "bundle", "mvn", "gradle", "gradlew", "mvnw",
    "rustc", "javac", "gofmt", "prettier", "black", "isort", "kubectl", "helm", "terraform", "tofu", "terragrunt", "pulumi", "cdk",
    "gcloud", "vercel", "netlify", "fly", "firebase"}
# One command may leave `atipspec` without its subcommand, or give the program to another, that ends with a decision. What `echo` says counts if it is read.
UNSAID = re.compile(
    r"(?i)^(?:(?:alias|function) .*[={\s])?atipspec(?>(?: --root[= ]\S+| (?!--version|--help|-h\b)-\S+| (?:workspace|task)\b){0,8})\s*(?:$|[$`%]|\w+=|"
    rf"\{{(?!(?:(?:{'|'.join(ATIPSPEC_READ | ATIPSPEC_STATE)})[,}}])+(?:\s|$)))|"
    r"(?:[(`](?:which|command -v|type -p) |bin/|^ln -\w+ )atipspec(?:$|[)`]| (?!status|verify|finish|show))|['\"]atipspec['\"],\s*[^'\"\s]")
DECIDES = re.compile(rf"\$\S*(?: --[\w-]+(?:[= ](?!-)\S+)?| workspace| task)* (?:{'|'.join(DECISIONS)})(?:\s|$)", re.IGNORECASE)  # `$A approve`
GATHERS = re.compile(r"(?:[;\n][ \t]*\}|\)|\b(?:done|fi|esac))\s*(?:\d?>|\|(?!\|))|\(\)\s*[{(]|\b(?:function|exec)\b|<\(|\|\s*(?:while|until|xargs|parallel|read|\w*sh)\b")
NAMES = (READ_PROGRAMS | PLAIN | {"git", "find"}) - {"atipspec", "echo", "printf", "set", "read", "export", "declare", "xargs"}
# They take a whole command line in one of their arguments.
TAKE_COMMANDS = {"watch", "script", "flock", "trap", "alias", "tmux", "screen", "entr"}
CONTAINERS = {"docker", "podman", "docker-compose", "kubectl"}
# Settings of git that name a program for it to run, or where a remote is and what it brings: that tells whose a commit is.
RUNS_PROGRAM = re.compile(
    r"(?i)alias\.|(?:core|sequence)\.(?:pager|editor|sshcommand|fsmonitor|hookspath|askpass)|pager\.|diff\..*(?:external|command|textconv)|"
    r"(?:filter|merge|mergetool|difftool|credential)\.|gpg\..*program|include|remote\..*\.(?:url|fetch)$")
# To bring branches from a remote with a name only tells what others have. `main:main` moves one, and `x/y` may be a folder.
FETCHES = re.compile(r"(?:-C \S+ )?fetch(?: -[apqtv]+| --(?:all|prune|tags|no-tags|quiet|unshallow|depth[= ]\d+))* \w[\w.-]*(?: --(?:prune|tags)| \w[\w./@#-]*)*")
IGNORES = re.compile(r"(?:^|/)\.(?:git|docker|npm|eslint|prettier|vercel)ignore$")
# What make says that it would do, without doing it.
DRY_RUN = re.compile(r"(?:make|just)(?: [\w.:/=-]+)*? (?:-[bBdeikLmpqrRsStvw]*n[bBdeikLmpqrRsStvw]*|--(?:just-print|dry-run|recon))(?: |$)")
# A database opened only to read it, as SQLite writes its address.
READ_ONLY = re.compile(r"\bfile:[^\s'\"?]+\?(?:(?!mode=)[\w=]+&)*mode=ro(?:&(?!mode=)[\w=]+)*(?![\w=&])")
# What Git keeps of who made each commit, or where: a specification that is not finished is known by it.
HIDES = re.compile(r"(?i)GIT_REFLOG_ACTION=\S*|core\.logallrefupdates(?:=\S*)?")
# The first copy of one of these creates the file of credentials and reveals none.
TEMPLATE = re.compile(r"\.env[\w.-]*\.(?:example|sample|template|dist)$")
SCRIPT = re.compile(r"(?:^|/)[^.]+$|\.(?:ba|z|k)?sh$")  # a file of lines for a shell
COPY_OPTIONS = {"-e", "--rsh", "-f", "--filter", "--exclude", "--include", "-i", "-P", "-o"}  # a value follows
SEARCHES = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}
RANK = {"inspect": 0, "edit": 1, "integrate": 2, "migrate": 3, "export": 3, "delete": 3, "deploy": 4}
# sed scripts that only print, delete lines from the output or substitute text. `w` and `e` write or run.
_SED_ADDRESS = r"(?:\d+|\$|/(?:[^/\\\n]|\\.)+/)"
SED_READS = re.compile(
    rf"(?:\s*(?:{_SED_ADDRESS}(?:,\+?{_SED_ADDRESS})?\s*!?\s*)?"
    r"(?:[pdq=]|s([^\w\s\\])(?:(?!\1)[^\\\n]|\\.)*\1(?:(?!\1)[^\\\n]|\\.)*\1[gpIi\d]*)\s*(?:;|\n|$))+"
)
SQLITE_READ_OPTIONS = {"-readonly", "-header", "-noheader", "-json", "-csv", "-column", "-line", "-list", "-table", "-box",
                       "-markdown", "-batch"}
SQLITE_WRITES = re.compile(
    r"(?im)^\s*\.(?!(?:tables|schema|indexes|headers|mode|width|dbinfo)\b)|writefile|\bedit\s*\(|\battach\b|load_extension"
)
VARIABLE = re.compile(r"\$(?:\w+|\{\w[^}]*\})")


def _braces(word):
    """What a shell makes of ``a{b,c}``: ``ab`` and ``ac``."""
    found, rest = [], [word]
    while rest and len(found) < 32:
        current = rest.pop()
        match = re.search(r"\{([^{}]*,[^{}]*)\}", current)
        if match:
            rest.extend(current[:match.start()] + part + current[match.end():] for part in match[1].split(",")[:16])
        else:
            found.append(current)
    return found


def _may_name(pattern, name, *, start=1):
    """Whether a part of a path with wildcards may be this name. At least ``start`` characters come first,
    and it says something of the name: a lone ``*`` is everything and nothing."""
    if len(pattern) > 4096:
        return True  # no system has such a name, and to look at it takes too long
    pattern = pattern.lower()
    first = re.match(rf"[^*?\[{UNKNOWN}]*", pattern)[0]
    text = re.sub(rf"\[[^\[\]]*\]|[*?{UNKNOWN}]", "", pattern)
    if UNKNOWN in pattern:
        return len(text) >= 3 and fnmatchcase(name, pattern.replace(UNKNOWN, "*"))
    if name.startswith(".") and pattern[:1] not in (".", "["):
        return False  # a wildcard does not find hidden files
    says = len(first) >= start or pattern[:1] == "[" or (first and len(text) > 2)
    return bool(says) and fnmatchcase(name, pattern)


def _wild(path):
    return bool(re.search(rf"[*?\[{UNKNOWN}]", path))


def _may_be_protected(path):
    parts = path.split("/")
    for at, part in enumerate(parts):
        following = parts[at + 1] if at + 1 < len(parts) else ""
        if _wild(part):
            if any(_may_name(part, name) for name in PROTECTED_NAMES) and following != "tmp":
                return True
            # `*.md` says nothing of them: if they change, that change is judged.
            if at == len(parts) - 1 and re.search(r"\w", part.partition(".")[0]) and any(
                    fnmatchcase(name, part.lower()) for name in PROTECTED_TEXTS):
                return True
        if part == UNKNOWN and following.lower() in PROTECTED_FILES:
            return True
    return False


# The folder of the specifications. To make it is nobody's decision; what is written in it, is.
SPECIFICATIONS = re.compile(r"(?:^|/)\.atipspec/specs$")


def _scratch(path):
    """Whether what is written there is nobody's work: nothing, or a file of the scratch folder."""
    return path in ("-", "/dev/null", "/dev/stdout", "/dev/stderr") or bool(SCRATCH.search(posixpath.normpath(path)))


def _outputs(program, words):
    """The files that the options of a program make it write, "" for one whose name is not given."""
    if program in ("curl", "wget"):
        places, addresses, named = remote.destinations(program, words[1:])
        found = places or ([""] if named or program == "wget" and addresses and "--spider" not in words else [])
        pattern, short = re.compile(OUTPUT_OPTIONS[program]), False
    else:
        found, pattern, short = [], re.compile(OUTPUT_OPTIONS[None], re.IGNORECASE), program in SHORT_OUTPUT
    for at, word in enumerate(words[1:], 1):
        option, equals, value = word.partition("=")
        if REWRITES.match(word) or (program, word) in SHORT_REWRITES:
            found.append("")
        elif pattern.fullmatch(option) or (short and option == "-o"):
            value = value if equals else words[at + 1] if at + 1 < len(words) else "-"
            if "cov-report" in option or option.endswith("-report") and ":" in value:
                value = value.partition(":")[2] or "-"  # `xml:coverage.xml`; alone, a kind of report
            found.append(value)
    return found


def _worst(*outcomes):
    """The most severe action of several, with every factor."""
    action = max((a for a, _ in outcomes), key=RANK.__getitem__)
    return action, sorted({f for _, factors in outcomes for f in factors})


def _filter(program, words):
    """``sed``, ``awk`` and ``sqlite3``: reads only when the script is known to write nothing."""
    options = [w for w in words[1:] if w.startswith("-")]
    values = [w for w in words[1:] if not w.startswith("-")]
    if program == "sed":
        if any(re.match(r"-[a-zA-Z]*i|--in-place", o) for o in options):
            return "edit", []
        if any(not re.fullmatch(r"-[nErsuz]*e?|--(?:quiet|silent|regexp-extended|expression)", o) for o in options):
            return "edit", ["uncertain"]
        named = [words[i + 1] for i, w in enumerate(words[:-1]) if re.fullmatch(r"-[nErsuz]*e|--expression", w)]
        scripts = named or values[:1]
        known = bool(scripts) and all(SED_READS.fullmatch(script) for script in scripts)
    elif program == "sqlite3":
        # The statements must be on the line: a script on standard input could be anything.
        known = (("-readonly" in options or values and READ_ONLY.fullmatch(values[0])) and set(options) <= SQLITE_READ_OPTIONS and len(values) > 1
                 and "<" not in values and not any(SQLITE_WRITES.search(w) for w in values[1:]))
    else:
        known = all(re.fullmatch(r"-|--|-[Fv].*", o, re.DOTALL) for o in options) and not re.search(
            r"print.*>|(?<!\|)\|(?!\|)|system\s*\(|@(?:load|include)", " ".join(words[1:]), re.DOTALL)
    return ("inspect", []) if known else ("edit", ["uncertain"])


def _stays(program, words, known):
    """Whether every address of curl is this machine, as far as each word and variable is known. httpie has one, and then data."""
    if program == "wget" or any(value.text and re.fullmatch(r"(?i)(?:https?|all)_proxy", name) for name, value in known.items()):
        return False
    at, found = 1, []
    while at < len(words):
        word = words[at]
        if re.fullmatch(_CURL_VALUE, word):
            at += 1
        elif word.startswith("-"):
            if not re.fullmatch(rf"-[{remote.FLAGS.replace('K', '').replace('x', '').replace('L', '')}]+|-[{remote.FLAGS}]*[dHXFob].+|{_CURL_LONG}", word):
                return False
        elif word != "<":
            found.append(word)
        at += 1
    found = found if program == "curl" else [re.sub("^:", "localhost:", w) for w in found if re.match(r"localhost|[^=@]*[:./]", w)][:1]
    return bool(found) and all(map(THIS_MACHINE.match, found))


def _reads_only(program, words):
    """Whether a reading program was given no option or argument that makes it write or run something."""
    writes = RUNS_OTHER if program in ("export", "declare", "local", "set") else WRITE_OPTIONS.get(program)
    if writes and any(writes.match(w) for w in words[1:]):
        return False
    return program not in ARGUMENTS or len([w for w in words[1:] if not w.startswith("-")]) <= ARGUMENTS[program]


def _words(text):
    """The words of a text that nobody understands: without quotes, brackets or commas."""
    return re.sub(r"([;|&<>]+)", r" \1 ", re.sub(r"""\\[nrt]|['"\[\](),`{}\\]|\$\(""", " ", text)).split()


def _names_secret(words):
    """Whether some word names a file that holds credentials, also through a wildcard or inside a text."""
    words = {w for w in words if not w.startswith(("!", "--exclude", "--ignore"))}
    return bool(SENSITIVE.search(re.sub(r"['\"]", " ", "\n".join(words)))) or any(
        re.search(SECRET_FILE, piece) or _wild(piece) and any(
            _wild(part) and _may_name(part, known, start=2) for part in piece.split("/") for known in SENSITIVE_NAMES)
        for word in words if not re.search(r"\s", word) for piece in _pieces(word) if UNKNOWN not in piece)


def _pieces(word):
    """The paths that a word may name, in each spelling that its braces give it."""
    for spelled in _braces(VARIABLE.sub(UNKNOWN, word)) if "{" in word else [VARIABLE.sub(UNKNOWN, word)]:
        for piece in re.split(r"[=:@,<>|()\s]", spelled):
            if piece := GLUED.sub("", piece.strip("(){};`'\"")):
                yield piece


def _copied(words, folder):
    """What a `cp` writes: the others it only reads. All its words, unless it is plain which is which."""
    given = [w for w in words[1:] if not w.startswith("-")]
    if len(given) < 2 or any(not re.fullmatch(r"-[rRpPafinvLH]+", w) for w in words[1:] if w.startswith("-")):
        return words
    *sources, place = given
    recursive = any(re.match(r"-\w*[rRa]", w) for w in words[1:])
    named = re.fullmatch(r"[\w-][\w.-]*\.\w{1,6}", posixpath.basename(place)) and not recursive
    # Into a folder, each one keeps its name. The `.claude` of here, in a temporary one, is only a copy.
    named = named or TEMPORARY.fullmatch(posixpath.normpath(place)) and all(
        re.match(r"\.claude(?:/|$)", posixpath.normpath(posixpath.join(folder, w))) for w in sources)
    return [place, *([] if named else [w for w in sources if PROTECTED.search(posixpath.normpath(w))])]


class _Line:
    """Judges a line. Each outcome is a policy action and its factors."""

    def __init__(self, cwd, exists, downloaded, whole):
        self.cwd, self.exists = cwd, exists
        self.made = getattr(exists, "made", None)  # what a build makes again, as far as git and its name tell
        self.kept = getattr(exists, "kept", None)  # what Git gives back, where nobody wants to be asked for it
        self.folder = ""  # where the line is, from where it started
        self.depth = 0
        self.scanning = False
        self.governs = False  # it names what governs AtipSpec or its clients
        self.decides = False  # it may record a decision that belongs to a person
        self.halves = set() if "atipspec" in whole.lower() else None  # the same, divided: who leaves it unsaid, and who says it
        self.read_back = bool(READ_BACK.search(whole))
        self.gathers, self.other_git = self.halves is not None and GATHERS.search(whole), "fetch" in whole and re.search(
            r"\bGIT_(?!TERMINAL_PROMPT=)\w|\bconfig (?!--get|get )[^;&|\n]{0,80}\b(?:remote|url)\.", whole)
        self.reveals = False  # it names a file with credentials
        self.reader = remote.Reader()
        self.trail = remote.Trail(exists, downloaded)

    def there(self, path):
        return self.exists(posixpath.join(self.folder, path))

    def line(self, text, fed=False):
        """What a text does as a line. ``fed``: it reads what something else on the line writes."""
        try:
            return self.commands(self.reader.read(text), text, fed) if self.depth < 6 else self.unreadable(text)
        except ValueError:
            return self.unreadable(text)

    def commands(self, parts, text, fed=False):
        folder, self.depth = self.folder, self.depth + 1
        for part in parts:
            part.piped = part.piped or fed
        self.trail.fetches |= {part.program for part in parts if self.trail.brings(part)}
        hidden = any(part.reads_code and not part.given for part in parts)  # it may be anywhere on the line
        found = _worst(("inspect", []), *map(self.part, parts), *([self.anywhere(text)] if hidden else []))
        self.folder, self.depth = folder, self.depth - 1
        return found

    def part(self, part):
        """What one command does, with its substitutions, its redirections and the files it names."""
        outcomes, brought = [], []
        for kind, text, parts in part.inner:
            flows, self.trail.flows = self.trail.flows, False
            outcomes.append(self.commands(parts, text, fed=kind == ">"))
            brought += [text] if self.trail.flows and kind != ">" else []
            self.trail.flows = flows
        outcomes.append(self.simple(part))
        outcomes += [("edit", ["destructive"])] * self.in_git(part, outcomes[-1][0] != "inspect")
        program, words, code = part.program, part.words, "\n".join([
            part.given, *(text for file, text in part.files if not SCRIPT.search(file))])
        if any(w != "-" and not w.isdigit() and not _scratch(w) for w in part.targets):
            outcomes.append(("edit", ["uncertain"]))
        opaque = _words(" ".join([*part.written, code])) if part.opaque else []
        self.decides = self.decides or self_decision(" ".join([*part.written, *opaque, code if {"xargs", "read", "mapfile", "readarray"} & {*part.written} else ""]))
        if self.halves is not None:
            loud = program not in ("echo", "printf") or self.gathers or words[1:2] == ["-v"] or any(not re.match(r"\d+$|/dev/(?:null|std\w+|tty)$", w) for w in part.targets)
            said = " ".join([*part.written * (program not in NAMES and bool(loud)), part.given]).lower()
            says = not DECISIONS.isdisjoint(re.split(r"(?:\$\{\w+:?[-+]|[\s=(),;'\"`|&{}\\])+", said))
            opens = program not in NAMES and not part.shell and UNSAID.search(" ".join([program, *words[1:], part.given * part.runs]))
            self.halves.update(["says"] * says, ["atipspec"] * bool(opens or DECIDES.match(" ".join(words))))
        names, text = self.shown(part, code, opaque)
        self.reveals = self.reveals or _names_secret(names) or bool(NETWORK.search(text) and _names_secret(_words(OPENS.sub(" ", text))))
        outcomes += [("edit", ["sensitive"])] * (text != "" and _names_secret(_words(text)))
        self.governs = self.governs or self.protected(part, [*part.named, *opaque])
        if self.trail.follow(part, self.folder, brought):
            outcomes.append(("edit", ["remote-code"]))
        said = f"{part.code}{part.given}" if part.runs and not part.shell and self.trail.brings(part) else ""
        if SENDS_CODE.search(said) and not re.search(r"https?://(?:localhost|127\.0\.0\.1)\b", said) or (
                program in SENDS and not _stays(program, words, self.reader.known) and any(kind == "$" and FROM_FILE.match(text) for kind, text, _ in part.inner)):
            outcomes.append(("export", ["network"]))
        if program in ("cd", "pushd") and len(words) > 1:
            self.folder = posixpath.normpath(posixpath.join(self.folder, words[1]))
            if len(self.folder) > 4096:
                raise ValueError("a folder that no system has")
        return _worst(*outcomes)

    def shown(self, part, code, opaque):
        """The words of a command that may name what it reads, and the text it runs or writes. What it hands to a shell is judged as a line."""
        words, files = part.words, part.named[len(part.written):]
        if part.runs and not part.shell:
            own = [w for w, written in zip(part.named, part.written, strict=False) if written != part.code]
            return [*own, *files, *_words(" ".join(own))], f"{part.code or ''} {code}"
        if part.program in ("echo", "printf") and not self.read_back and any(map(IGNORES.search, part.targets)) and all(
                IGNORES.search(w) or w.isdigit() or _scratch(w) for w in part.targets):
            said = [w for w in words[1:] if not re.fullmatch(r"-[neE]+", w)]
            if len(said) == 1 and not re.search(r"\s", re.sub(r"\\n|\n", "", said[0])):
                return files, ""  # one pattern in each line, of what Git leaves out: it names the file so that nobody keeps it
        if part.program in ("echo", "printf") and not all(map(str.isdigit, part.targets)):
            return [*part.named[:len(part.written) - len(words) * (not self.read_back)], *files], " ".join(words[1:])
        if part.program in SEARCHES or words[:2] == ["git", "grep"]:
            return [*_without_pattern(words), *files], ""
        if part.program == "cp" and len(words) == 3 and self.exists and TEMPLATE.search(words[1]) and not self.there(words[2]):
            return words[:2], ""  # the first copy of a template creates the file and reveals nothing
        return [*(w for w in part.named if not (part.lines and re.search(r"\s", w))), *opaque], ""

    def in_git(self, part, changes):
        """Whether it writes, without Git, where Git keeps who made each commit, where it came from and what it runs. What a
        substitution names is judged with its own command."""
        program, words = part.program, part.named[len(part.written) - len(part.words) + 1:len(part.written)]
        changes = program in ("curl", "wget") or changes and (program in WRITES | {"truncate", "dd", "sed", "find", "rsync"} or (
            program in ("perl", "ruby") and any(re.match(r"-\w*i", w) for w in words)))
        if program == "cp":
            words = _copied([program, *words], self.folder)
        elif program == "git":  # where `git log` or `git diff` leaves what it says
            inside, changes = [w for option, w in pairwise(words) if option == "-C"], True
            words = [posixpath.join("", *inside, w.partition("=")[2] or after) for w, after in pairwise([*words, ""]) if w.startswith("--ou")]
        elif program in ("rsync", "wget"):  # what it leaves out is not what it writes
            words = re.sub(r"(\n--\n(?s:.*))|\n--exclude[\w-]*(?:=[^\n]*|\n[^\n]*)", r"\1", "\n".join(["", *words])).split("\n")[-1 if program == "rsync" else 1:]
        elif program == "find":
            words = [*takewhile(lambda w: w[:1] not in "-(!", words)]
        words = [*part.places, *(w for w in words * changes if "://" not in w and not SED_READS.fullmatch(w))]
        return any(name == ".git" or _wild(name) and _may_name(name, ".git") for word in words for piece in _pieces(word)
                   for name in posixpath.normpath(posixpath.join(self.cwd, self.folder, piece)).lower().split("/"))

    def protected(self, part, words):
        folder, known = posixpath.join(self.cwd, self.folder), set()
        words = _copied(part.words, folder) + part.targets if part.program == "cp" else [READ_ONLY.sub("", w) for w in words]
        makes = part.program == "mkdir"
        deletes = part.program in DELETE_PROGRAMS or part.words[:2] == ["git", "rm"] and "--cached" not in part.words  # to delete a specification is already the question
        for before, word in pairwise(["", *words]):
            if part.opaque and before in ("cd", "pushd") and len(folder) < 4096:
                folder = posixpath.normpath(posixpath.join(folder, word))
            if (folder, word) in known or re.search(r"\s", word) and not part.opaque:
                continue
            known.add((folder, word))
            for piece in _pieces(word):
                path = posixpath.normpath(posixpath.join(folder, piece))
                if not (deletes and re.search(r"(?:^|/)\.atipspec/specs/[^/]+\.md$", path) or makes and word not in part.targets and SPECIFICATIONS.search(path)) and (
                        PROTECTED.search(path) or PROTECTED.search(piece) and ".." not in piece.split("/")
                        or _wild(path) and _may_be_protected(path)):
                    return True
        return False

    def unreadable(self, text):
        """What a text that cannot be split may do. To name a program that downloads and one that runs code is enough."""
        words = _words(text)
        programs = set(map(remote.name, words))
        code = programs & remote.DOWNLOADERS and any(map(remote.interprets, programs))
        self.decides, self.reveals = self.decides or self_decision(text), self.reveals or _names_secret(words)
        self.governs = self.governs or self.protected(remote.Part(words, opaque=True), words)
        return _worst(self.anywhere(text), ("edit", ["remote-code"] * bool(code)))

    def anywhere(self, text):
        """What a text that nobody understands may do: each word that starts something grave counts."""
        if self.scanning:
            return "edit", ["uncertain"]
        words, found, self.scanning = _words(text.replace("=", " ")), {}, True
        for at, word in enumerate(words):
            program, following = remote.name(word), " ".join(words[at + 1:at + 3])
            # The name of a client, and `su`, are also words of any text.
            if program in GRAVE and (program not in CLIENTS | {"su"} or re.match(r"(?:\w+ )?-|(?:exec|mcp|plugins?)\b", following)):
                rest = words[at:at + 12]
                rest = rest[:next((n for n, w in enumerate(rest) if w[0] in ";|&<>"), len(rest))]
                found.setdefault(tuple(rest), None)
        outcomes = [self.simple(remote.Part(list(rest))) for rest in found]
        self.scanning = False
        if DELETES.search(text) or SQL.search(text):
            outcomes.append(("delete", []))
        return _worst(("edit", ["uncertain"]), *(
            o for o in outcomes if RANK[o[0]] > 1 or {"privileged", "destructive", "irreversible"} & set(o[1])))

    def code(self, text):
        """What the code of another language does, as far as its names tell. A name in it is a command only
        where something runs commands."""
        runs = remote.RUNS.search(text) or "getattr(" in text or "`" in text
        drops = SQL.search(text) and re.search(r"\b(?:execute\w*|query|exec)\b", text)
        return _worst(("delete" if drops or DELETES.search(text) else "edit", ["uncertain"]), *([self.anywhere(text)] if runs else []))

    def simple(self, part):
        """What one command does, with what starts it."""
        outcomes = []
        starts = part.written[:len(part.written) - len(part.words)]
        for at, word in enumerate(starts):
            if RUNS_OTHER.match(word):
                part.opaque = True
                outcomes += [("edit", ["uncertain"]), self.anywhere(word.partition("=")[2])]
            elif remote.name(word) in PRIVILEGED:
                outcomes.append(("edit", ["privileged"]))
            elif remote.name(word) in remote.LAUNCHERS and not (part.program in PLAIN or part.runs):
                outcomes.append(("edit", ["uncertain"]))
            elif re.match(r"-\w*S$|--split-string", word) and "env" in map(remote.name, starts[:at]):
                part.opaque = True
                action, factors = self.line(" ".join(part.words))
                return _worst(*outcomes, ("edit", [*factors, "uncertain", *["destructive"] * (RANK[action] > 1)]))
        if part.program in ("git", "export", "declare", "typeset", "local", "readonly"):
            starts = part.written * {"--get", "get", "--get-all"}.isdisjoint(part.words)
        return _worst(self.command(part), *outcomes, *[("edit", ["destructive"])] * any(map(HIDES.fullmatch, starts)))

    def command(self, part):
        program, words = part.program, part.words
        if not words or words[0] in DELIMITERS:
            return "inspect", []
        if program in ("docker", "podman") and words[1:2] == ["compose"]:
            program, words = "docker-compose", ["docker-compose", *words[2:]]
        second, told = words[1] if len(words) > 1 else "", " ".join(words[1:])
        if len(words) == 2 and second in VERSION and "/" not in words[0] or program == "command":
            return "inspect", []  # and `command -v`: with another command, that one is judged
        if program in CLIENTS:
            return "edit", ["irreversible"]
        if program == "chmod" and re.fullmatch(r"[ugoa]*\+x", second) and self.exists and all(map(self.there, words[2:])):
            return _worst(("edit", []), *(self.file(file, text) for file, text in part.files))
        if program in PRIVILEGED:
            given = next((code for option, code in pairwise(words) if program == "su" and option in ("-c", "--command")), "")
            return _worst(("edit", ["privileged"]), self.line(given), *(self.file(file, text) for file, text in part.files))
        # An option may have a value or not: each word after one may be the subcommand.
        starts = [1]
        while starts[-1] < min(len(words), 7) and (words[starts[-1]].startswith("-") or words[starts[-1] - 1].startswith("-")):
            starts.append(starts[-1] + 1)
        lines = [" ".join([program, *words[at:]]) for at in starts]
        if any(map(LOOKS.match, lines)):
            return "inspect", ["network"] if program == "gh" else []
        if DRY_RUN.match(" ".join([program, *words[1:]])):
            return "edit", ["uncertain"]
        for action, pattern in ACTIONS:
            if any(map(pattern.match, lines)):
                return action, []
        if program == "git":
            return self.git(part)
        if program in DELETE_PROGRAMS:
            return self.delete(program, words)
        if program == "find":
            return self.find(words)
        if program in ("mkdir", "touch", "tee") and all(_scratch(w) for w in words[1:] if not w.startswith("-")):
            return "inspect", []  # the folder every test report goes to; it holds no source and no record
        if program == "atipspec" and (second == "help" or (ATIPSPEC_READ | ATIPSPEC_STATE) - {"help"} & set(words[1:])):
            return "inspect", []  # queries and AtipSpec's own validated state. Decisions are refused earlier
        if program == "atipspec" and "restore" in words[1:]:
            return "delete", ["irreversible"]  # the tasks and decisions of now give way to those of a copy
        loads = re.search(r" (?:-[epr]|--(?:eval|print|require|import|loader))\b", " " + told)
        if (program in TEST_PROGRAMS or {(program, second), (program, None)} & RUNNERS
                or program == "node" and "--test" in words and not loads
                or words[:2] == ["ruff", "format"] and {"--check", "--diff"} & set(words)):
            only = all(map(_scratch, _outputs(program, words)))
            return ("inspect", ["execution"]) if only else ("edit", ["execution", "uncertain"])
        if program in SENDS or program in remote.TRANSFERS | remote.LISTENERS | {"aws", "gsutil", "ssh"} | remote.DOWNLOADERS:
            return self.network(part)
        if part.runs:
            return self.interpreter(part)
        if program in ("sed", "awk", "gawk", "mawk", "sqlite3"):
            found = _filter(program, words)
            part.opaque = part.opaque or "uncertain" in found[1]
            if program == "sqlite3":
                return _worst(found, *[("edit", ["destructive"])] * bool(SQL.search(" ".join([told, part.given, *(text for _, text in part.files)]))))
            return _worst(found, self.anywhere(told)) if part.opaque else found
        if program in READ_PROGRAMS:
            return ("inspect", []) if _reads_only(program, words) else ("edit", ["uncertain"])
        if program in INSTALLERS and second in ("install", "add", "i", "update", "upgrade", "remove", "uninstall"):
            return "edit", ["dependencies", "network"]
        if program in CONTAINERS and {"exec", "run"} & set(words[1:6]):
            at = next((n for n, w in enumerate(words[2:], 2) if remote.interprets(w) or w in DELETE_PROGRAMS), None)
            part.lines, part.opaque = bool(at), not at
            if not at:
                return self.anywhere(told)
            inside = remote.Part(words[at:], sources=part.sources, given=part.given, document=part.document, piped=part.piped)
            return _worst(("edit", ["uncertain"]), self.part(inside))
        if program in WRITES:
            return "edit", []
        if program in PLAIN:
            return "edit", ["uncertain"]
        part.lines = program in TAKE_COMMANDS
        part.opaque = not part.lines
        if part.lines:
            texts = [re.sub(r"^[\w.-]+=", "", w) if program == "alias" else w for w in words[1:] if w[:1] != "-"]
            return _worst(self.anywhere(" ".join(w for w in words[1:] if not re.search(r"\s", w))), *map(self.line, texts))
        return _worst(self.anywhere(" ".join([told, part.given])), *(self.file(file, text) for file, text in part.files))

    def file(self, file, text):
        """What a file that the line wrote does if it runs."""
        return self.line(text) if SCRIPT.search(file) else self.code(text)

    def interpreter(self, part):
        """A shell runs lines. What another language does is only looked for in what it names."""
        program, code, shell = part.program, part.code, part.shell
        part.lines, part.opaque = shell, not shell
        judge, execution = self.line if shell else self.code, ["execution"] * ("py" in program)
        outcomes = [self.file(file, text) for file, text in part.files]
        # What a substitution writes is its code.
        outcomes += [judge(parts[-1].says) for kind, _, parts in part.inner if kind != ">" and parts and parts[-1].says]
        if not code:
            outcomes.append(("edit", ["uncertain", *execution]))
        else:
            outcomes.append(self.line(code, fed=part.piped) if shell else _worst(self.code(code), ("edit", execution)))
            if shell and code != part.words[-1] and re.search(r"\$[@*\d]", code):  # the words that follow are its arguments
                outcomes.append(self.anywhere(" ".join(part.words)))
        if part.given and (not code or "xargs" in part.written):
            outcomes.append(self.anywhere(part.given) if program == "make" else judge(part.given))
        return _worst(*outcomes)

    def git(self, part):
        rest, options, folder, outcomes = part.words[1:], [], "", []
        while rest and rest[0].startswith("-"):
            option, value = rest[0], rest[1] if len(rest) > 1 else ""
            if option.startswith("--config-env"):
                return "edit", ["irreversible"]  # what it runs is in another variable
            if option == "-c" and RUNS_PROGRAM.match(value) or option.startswith("--exec-path="):
                setting, _, runs = value.partition("=")
                outcomes.append(("edit", ["uncertain"]))
                if runs not in ("", "cat", "true", "false"):
                    part.opaque = True
                    alias = setting.lower().startswith("alias.") and not runs.startswith("!")
                    outcomes.append(self.line(f"git {runs}" if alias else runs.lstrip("!")))
            folder = posixpath.join(folder, value) if option == "-C" else folder
            rest = rest[2:] if option in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else rest[1:]
        sub, options = (rest[0], rest[1:]) if rest else ("", [])
        return _worst(self.subcommand(part, sub, options, folder), *outcomes)

    def subcommand(self, part, sub, options, folder):
        def has(pattern):
            return any(re.match(pattern, o) for o in options)

        def names_path(word):
            """Whether an argument of `git checkout` names files, and not a branch such as `release/1.x`."""
            return re.match(r"\.{1,2}(?:/|$)|:|.*[*?]", word) or (
                self.there(posixpath.join(folder, word)) if self.exists else re.match(r".*\.[A-Za-z]\w{0,5}$", word))

        named = [o for o in options if not o.startswith("-")]
        if sub == "clean":
            # The value of `-e` may look like `-n`.
            before = re.sub(r"\n(?:-\w*e|--e[a-z]*)\n[^\n]*", "", "\n".join(["", *options])).partition("\n--\n")[0].split("\n")
            return ("inspect" if any(re.fullmatch(r"-[dfqxXi]*n[dfqxXi]*|--dry-run", o) for o in before) else "delete"), []
        staged = has(r"-[a-zA-Z]*S|--staged") and not has(r"-[a-zA-Z]*W|--worktree")
        branch = has(r"-[a-zA-Z]*[bBt]|--(?:orphan|track|detach)")
        if (sub in GIT_DISCARDS and has(GIT_DISCARDS[sub])
                or sub == "rm" and "--cached" not in options
                or sub == "stash" and options[:1] in (["drop"], ["clear"])
                or sub == "restore" and not staged
                or sub in ("filter-branch", "filter-repo")
                # Paths, and not a branch: their uncommitted changes are lost.
                or sub == "checkout" and not branch and (len(named) > 1 or any(map(names_path, named)))):
            return "delete", []
        if (sub == "branch" and has(r"-[a-zA-Z]*[Df]|--force") or sub == "reflog" and options[:1] in (["expire"], ["delete"])
                or sub == "update-ref" and has(r"(?i)refs/remotes/|--stdin")):
            return "edit", ["destructive"]
        if sub == "config" and len(named) > 1 and RUNS_PROGRAM.match(named[-2]) and not has(r"--get|--list|-l"):
            return "edit", ["irreversible"]
        if (sub in GIT_READ or any(fnmatchcase(" ".join(options), form) for form in GIT_LISTS.get(sub, ()))) and not has(
                r"--ou|-[A-Za-z]*O|--op" if sub == "grep" else r"--ou"):
            return "inspect", []
        if sub == "fetch":
            known = FETCHES.fullmatch(" ".join(part.words[1:])) and not self.other_git and not any(map(RUNS_OTHER.match, part.written))
            return ("integrate", []) if not known and has(r"--upload-pack|[^-].*[:/]|\.") else ("inspect", ["network"])
        if sub in GIT_INTEGRATE | GIT_WRITE:
            return "integrate" if sub in GIT_INTEGRATE else "edit", []
        part.opaque = True
        return self.anywhere(" ".join(options))

    def delete(self, program, words):
        # What is in a temporary folder is nobody's work, if the line says exactly what.
        named, recursive = [w for w in words[1:] if not w.startswith("-")], any(re.match(r"-\w*[rR]|--rec", w) for w in words)
        if named and all(SCRATCH.search(posixpath.normpath(w)) and "$" not in w or not recursive and TEMPORARY.fullmatch(
                posixpath.normpath(w)) for w in named):
            return "inspect", []
        if named and self.made and program == "rm" and all(self.made(posixpath.join(self.folder, w)) for w in named):
            return "edit", []
        if named and self.kept and program == "rm" and not recursive and all(self.kept(posixpath.join(self.folder, w)) for w in named):
            return "edit", []
        return "delete", []

    def find(self, words):
        """It lists files unless an option deletes, writes or runs a command, judged by that command."""
        outcomes = [("inspect", [])]
        if "-delete" in words:
            outcomes.append(("delete", ["uncertain"]))
        if any(w in ("-fprint", "-fprint0", "-fprintf", "-fls") for w in words):
            outcomes.append(("edit", ["uncertain"]))
        runs = None
        for word in [*words, ";"]:
            if word in ("-exec", "-execdir", "-ok", "-okdir") and runs is None:
                runs = []
            elif word in (";", "+") and runs:
                action, factors = self.part(remote.Part(runs))
                outcomes.append((action, [*factors, "uncertain"] if action != "inspect" else factors))
                runs = None
            elif runs is not None:
                runs.append(word)
        return _worst(*outcomes)

    def network(self, part):
        """What it brings from another machine, or takes to it."""
        program, words = part.program, part.words
        reads = part.piped or bool(part.sources)
        if program in remote.LISTENERS:
            return ("export" if reads or part.given else "inspect"), ["network"]
        if program == "ssh":
            rest = words[remote.unwrap(words, 0, remote.REMOTE[program].split()) + 1:]  # after the machine
            part.lines = True
            fetches, self.trail.fetches = self.trail.fetches, self.trail.fetches - {"ssh"}
            outcomes = [self.line(text, fed=part.piped) for text in (part.given * part.document, " ".join(rest)) if text]
            self.trail.fetches = fetches
            return _worst(*outcomes, ("export" if reads else "edit" if outcomes else "inspect", ["network"]),
                          *[("edit", ["uncertain"])] * bool(rest))
        if program not in SENDS and program not in remote.DOWNLOADERS:
            places = [w for before, w in pairwise(words) if not w.startswith("-") and before not in COPY_OPTIONS]
            away = remote.ELSEWHERE.match(places[-1]) if program in remote.TRANSFERS and places else re.search(
                r"(?s)^(?>.*?\b(?:cp|mv|sync|rsync) (?=\S)).*\s(?:s3|gs)://", " ".join(places))
            return ("export", ["network"]) if away else ("edit", ["network", "uncertain"])
        if program not in SENDS:
            return "inspect", ["network"]
        methods = [m[1] or following for w, following in pairwise([*words, ""]) if (m := METHOD.match(w))]
        given = program not in ("curl", "wget") and (reads or part.given) and "xargs" not in part.written
        sends = given or any(re.match(SENDS[program], w) for w in words[1:]) or any(m.upper() not in ("GET", "HEAD", "OPTIONS") for m in methods)
        writes = not all(map(_scratch, _outputs(program, words)))
        return _worst(("export" if sends and not _stays(program, words, self.reader.known) else "inspect", ["network"]), *[("edit", ["uncertain"])] * writes)


def self_decision(command: str) -> bool:
    """Whether the line may decide for a person. What follows the program tells it (`atipspec search approve` only
    reads); where that is not a known subcommand, any word of a decision in the line does."""
    whole = re.sub(r"['\"\\]", "", command)  # `ta''sk` is `task`
    words = [w for w in re.split(r"(?:\$\{\w+:?[-+]|[\s=(),;'\"`|&])+", f"{whole} ; {command}".lower()) if w] if "atipspec" in whole.lower() else []
    if not DECISIONS & set(words):
        return False
    for at, word in enumerate(words):
        name = word.rsplit("/", 1)[-1]
        if not ("atipspec/" in word and name in ("cli.py", "__main__.py")) and (
                "atipspec" not in name or name == ".atipspec" or re.search(r"\.(?:py|md|json|toml|ya?ml|txt|html)$", name)):
            continue  # a file, and not the program
        rest = words[at + 1:at + 12]
        while rest and rest[0].startswith("-") and rest[0] not in ("--version", "--help") and not DECISIONS & set(rest[1:2]):
            rest = rest[1 if rest[1:2] and rest[1].startswith("-") else 2:]  # an option and its value
        following = rest[0] if rest else ""
        if name != "atipspec" or following not in ATIPSPEC_READ | ATIPSPEC_STATE:
            return True
    return False


def _without_pattern(words):
    """The words of a search without the text it looks for. In doubt, all of them."""
    at = next((n for n, w in enumerate(words) if posixpath.basename(w) in SEARCHES or w == "grep" and n and words[n - 1] == "git"), None)
    if at is None or any(re.match(r"-\w*f|--(?:file|files)\b", w) for w in words[at:]):
        return words
    for n, word in enumerate(words[at + 1:], at + 1):
        if re.fullmatch(r"-\w*e|--regexp", word) and n + 1 < len(words):
            return [*words[:n + 1], *words[n + 2:]]
        if not word.startswith("-"):
            return words if word[:1] in "<>" else [*words[:n], *words[n + 1:]]
        if not re.fullmatch(r"-[rRnilwvHhoEFPcsLIqzau]+|--[\w-]+=.*|--", word):
            return words  # its value may be the next word
    return words


def command_of(args) -> str | None:
    """The command line in the input of a tool, whichever tool it is. Some give a list of arguments."""
    for field_ in ("command", "cmd"):
        command = args.get(field_) if isinstance(args, dict) else None
        if isinstance(command, list) and command and all(isinstance(c, str) for c in command):
            command = shlex.join(command)
        if isinstance(command, str) and command.strip():
            return command
    return None


def classify_shell(command, cwd: str = "", exists=None, downloaded=(), least=("inspect", ())) -> Effect:
    """Classify every simple command of a shell line; the most severe one decides. ``exists`` tells whether a
    path, relative to the directory of the command, is in the workspace, ``downloaded`` are the names of
    the files that earlier commands brought, and ``least`` what the tool that runs the line does anyway."""
    try:
        return _classify(command, cwd, exists, downloaded, least)
    except Exception:  # noqa: BLE001 - a line this code cannot read is one nobody has judged
        return Effect("unknown", "edit", ("irreversible", "uncertain"))


def _classify(command, cwd, exists, downloaded, least=("inspect", ())):
    command = command_of({"command": command})
    if command is None:
        return Effect("unknown", "edit", ("uncertain",))
    command = command.replace(UNKNOWN, " ")
    line = _Line(cwd, exists, downloaded, re.sub(r"['\"\\]", "", command))
    try:
        action, factors = _worst(least, line.line(command))
    except (ValueError, RecursionError):
        # It cannot be read whole: what it names is enough to ask.
        line.scanning = False
        action, factors = _worst(least, line.unreadable(command))
    if line.decides or line.halves and len(line.halves) > 1:
        return Effect("execute", "edit", ("credentials",))
    if line.reveals:
        return Effect("read", "inspect", ("credentials",))
    if line.governs and action != "inspect":
        # Writing AtipSpec's state or a client's hook configuration from a shell needs a person.
        factors.append("irreversible")
    effect = {"inspect": "read", "edit": "write", "delete": "delete"}.get(action, "execute")
    if "network" in factors and action in ("inspect", "export"):
        effect = "network"
    if "execution" in factors and action == "inspect":
        effect = "execute"
    return Effect(effect, action, tuple(sorted(set(factors))), downloads=tuple(sorted(line.trail.names - {"*"})),
                  unpacks=tuple(sorted(set(line.trail.folders))))


def classify_tool(provider: str, tool: str, args: dict, cwd: str = "", exists=None, downloaded=()) -> Effect:
    """Declared effect for one hook tool call. Paths are resolved by the caller, which also gives
    the directory a shell command runs in, relative to the workspace.

    ``provider`` is kept for adapters whose tool names differ; both current tables are shared.
    """
    del provider
    if tool.startswith("mcp__"):
        _, server, name = (tool.split("__", 2) + ["", ""])[:3]
        if server == "atipspec" and name in MCP_EFFECTS:
            return Effect(MCP_EFFECTS[name], "inspect")
    command = command_of(args)
    if tool == "Monitor" and command is None:
        return Effect("network", "inspect", ("network",))  # it listens to an address
    if tool in SHELLS:
        return classify_shell(command, cwd, exists, downloaded)
    if tool in ("Grep", "Glob") and any(
            _names_secret(_braces(str(args.get(key) or ""))) for key in ("path", "glob", "pattern") if key != "pattern" or tool == "Glob"):
        return Effect("read", "inspect", ("credentials",))
    if tool in NATIVE:
        return Effect(*NATIVE[tool], delegation=NATIVE[tool][0] == "delegate")
    # Any other tool, third-party MCP included, may have any effect. Never assume it is read-only; a
    # command it is given can only make it worse.
    if command is None:
        return Effect("unknown", "edit", ("uncertain",))
    found = classify_shell(command, cwd, exists, downloaded, ("edit", ("uncertain",)))
    return Effect("unknown", "edit" if found.action == "inspect" else found.action, tuple(sorted({*found.factors, "uncertain"})))


def definitions():
    """Machine-readable registry for doctor, docs and the dashboard."""
    return {
        "mcp": dict(MCP_EFFECTS),
        "native": {name: {"effect": e, "action": a} for name, (e, a) in sorted(NATIVE.items())},
        "shell": sorted(SHELLS),
        "unknown": {"effect": "unknown", "action": "edit", "factors": ["uncertain"]},
    }
