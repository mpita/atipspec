"""Signs of access control in the content of a file, to ask a person when who may do what changes.

A folder name says little: ``auth/README.md`` controls nothing and ``api/orders.py`` may. The index
keeps a small profile of each file (hashes and flags, never its text) and ``changed`` compares the
profiles of a whole task, so that code that only moved, or was only formatted, asks nobody.

* In a path that names access control, any change of code counts.
* In any other file two things count: an access check that was there and is gone or different, and an
  addition that opens access. ``_word`` decides which names are a check. To recognise another one, add it
  to its sets, and to ``OPENS`` for what opens access.

The signs are explainable, the same for every language, and never proof that a change is safe.
"""

from __future__ import annotations

import ast
import json
import posixpath
import re
import sys
import warnings
from collections import Counter
from functools import lru_cache

from .extract import EXTRACTORS
from .quality import TEST_PATH
from .reader import PYTHON, SCRIPT, hash_of, spell, spelled, statements

# The version of the profiles: those of another one are not compared.
FORMAT = 4

# Paths whose code usually controls access. By itself the name decides nothing: see ``changed``.
PLACES = {
    "authentication": r"(^|[/_.-])(auth|authn|login|oauth|authentication)([/_.-]|$)",
    "authorization": r"(^|[/_.-])(authz|rbac|permissions?|authorization|acl)([/_.-]|$)",
    "security": r"(^|[/_.-])security([/_.-]|$)",
}
# A refund has a policy too: here only the content decides, and not that other code uses it.
POLICY = re.compile(r"(^|[/_.-])(policies|policy)([/_.-]|$)", re.IGNORECASE)
# Text and presentation: no program runs it and no program is configured by it. MDX and SVG can hold code.
INERT = re.compile(
    r"\.(?:md|rst|adoc|pdf|css|scss|sass|less|styl|png|jpe?g|gif|webp|ico|bmp|woff2?|ttf|otf|eot|mp[34]|webm)$"
    r"|(?:^|/)(?:licen[cs]e|notice|\.gitkeep|\.gitignore)$|\.stories\.[jt]sx?$"
    r"|(?:^|/)(?:i18n|l10n|locales?|translations?)/(?:.+/)?[^/]+\.(?:json|ya?ml|po|arb|properties)$", re.IGNORECASE)
# What a person looks at. The server decides who may do what, so here only a check that goes or an opening counts.
# A template that runs on the server is not one of them, and neither is a page with code of the server in it.
VIEWS = (".vue", ".svelte", ".jsx", ".tsx", ".html", ".htm")
LOOKED = (*VIEWS, ".css", ".scss", ".sass", ".less")  # and what only says how it looks
SERVER = re.compile(r"""['"]use server['"]|\bredirect\s*\(|\bgetServer(?:Session|SideProps)\b|\b(?:auth|cookies|headers|getSession|currentUser)\s*\(\s*\)""")
DRAWS = re.compile(r"\bimport (?:SwiftUI|UIKit|AppKit)\b|\bandroidx\.compose\b|\bimport android\.(?:view|widget)\b|package:flutter/")
SETTINGS = (".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties", ".env")
CONFIG = (*SETTINGS, ".xml", ".txt", ".html", ".svg")

# What a file in one of those places talks about when it does control access.
ABOUT = re.compile(
    r"auth(?!ors?\b)|log_?(?:in|out)|sign_?in|passw|passphrase|token|session|permi(?:t|ssion)|role|credential|secret|"
    r"privilege|admin|superuser|access|grant|deny|denied|forbid|principal|identity|provider|jwt|saml|sso|csrf|"
    r"signature|encrypt|decrypt|certificate|acl|rbac|< script|javascript:|\bon[a-z]+ = '", re.IGNORECASE)
RULES_ACCESS = re.compile(
    r"auth(?!ors?\b)|permission|role|privilege|admin|superuser|deny|denied|forbid|principal|\bacl|rbac|log_?in\b|"
    r"\buser\b[^\n]{0,40} [!=]==? |[!=]==? [^\n]{0,40}\buser\b", re.IGNORECASE)

# The parts of a name, as in `has_permission`, `requireAuth` or `IsAdminUser`.
SUBJECTS = {"permission", "permissions", "perm", "perms", "role", "roles", "admin", "admins", "administrator", "superuser",
            "staff", "authorized", "authorised", "authenticated", "privilege", "privileges", "csrf", "acl", "rbac"}
VERBS = {"has", "have", "is", "check", "checks", "require", "requires", "required", "verify", "ensure", "assert", "validate",
         "enforce", "must", "need", "needs", "not", "current"}
ENTRANCES = {"auth", "login", "authentication", "authorization", "password"}
DEMANDS = {"require", "requires", "required", "ensure", "enforce", "check", "verify", "needs", "must"}
# These need a user next to them to be a check: `can_edit(user, order)`, and not `can_read(path)`.
WITH_USER = {"owner", "owns", "access", "allowed", "scope", "scopes", "member"}
USERS = {"user", "currentuser", "actor", "principal", "viewer"}
BARRIERS = {"middleware", "guard"}  # `authMiddleware`, `JwtAuthGuard`
GUARDS = {"login", "permission", "permissions", "role", "roles", "secured", "authorize", "authorized", "authorised",
          "authenticated", "authentication", "auth", "admin", "staff", "superuser", "guard", "guards", "csrf"}
NAMED = {"permission_classes", "authentication_classes", "user_passes_test", "verify_authenticity_token"}
DENIED = re.compile(
    r"(?i)permission_?(?:denied|error)|access_?denied|(?:http|response|status|error)*_?(?:forbidden|unauthori[sz]ed)(?:error|exception|"
    r"response|object)*|not_?authori[sz]ed\w*|authentication_?failed|not_?authenticated\w*|redirect_to_login")
STATUS = {"abort", "status", "sendstatus", "statuscode", "httpexception", "writehead", "writeheader", "http_response_code", "halt",
          "httperror", "head", "sendstatuscode"}
FILTERS = {"filter", "filter_by", "where", "get_object_or_404", "scoped", "scope", "find", "findone", "findall", "findmany",
           "findfirst", "findunique", "find_by", "get", "exclude"}
PRIVILEGED = {"admin", "administrator", "owner", "superuser", "superadmin", "root", "staff", "manager", "moderator", "editor"}
COMPARES = {"==", "===", "!=", "!==", "in", "includes", "contains", "has", "equals", "include?", "is"}
STOPS = {"return", "raise", "throw", "abort", "exit", "redirect", "next", "continue", "break", "panic", "die", "halt", "head",
         "render"}
CHECK, WEAK, GUARD, ROLE, DENY, STATE, USER, FILTER, OPEN, ENTER = (1 << n for n in range(10))

_YES, _NO = r"'?(?i:true|yes|on|1)\b'?(?! \()", r"'?(?i:false|no|off|none|nil|null|disabled|0)\b'?"
# Added lines that open access, on code with one spelling: `name = value`, strings between single quotes.
OPENS = re.compile(
    r"\b(?:AllowAny|permitAll|PermitAll|AllowAnonymous|csrf_exempt|skip_before_action|skip_authori[sz]ation)\b|@ Public\b"
    rf"|(?i:\bis_?(?:admin|staff|superuser|super_?admin)\b)'? (?:=|:) {_YES}"
    r"|(?i:\brole'? (?:=|:) '(?:admin|administrator|superuser|superadmin|root)')(?! \|)"
    rf"|(?i:\ballow_?(?:anonymous|guests?|public|unauthenticated)\w*)'? (?:=|:) {_YES}"
    rf"|(?i:\b(?:(?:require|enable|enforce|verify|check)_?(?:auth(?:entication|orization)?|login|permissions?|roles?|csrf)|"
    rf"auth(?:entication|orization)?_?(?:required|enabled)|login_?required|csrf(?:_?(?:enabled|protection|protect|check))?|"
    rf"verify_signature)\b)'? (?:=|:) {_NO}")
PLAIN_ROLE = re.compile(r"(?i)^(?:- )?role : (?:admin|administrator|superuser|superadmin|root)$")
DEMANDED = re.compile(
    rf"(?i)^(?:- )?'?(?:(?:require|enable|enforce|verify|check)_?(?:auth\w*|login|permissions?|roles?|csrf)|"
    rf"auth(?:entication|orization)?_?(?:required|enabled)|login_?required|csrf\w*|verify_signature)'? (?:=|:) {_YES}$")
ANSWERS_YES = re.compile(r"(?i)(?:^return true|^true|(?:=>|=|:) true)$")
# Most files have none of these words, and are not read further.
HINT = re.compile(
    r"(?i)permi|perms?\b|perm_|role|admin|auth(?!or(?!i))|staff|superuser|login|csrf|privileg|forbidden|denied|\b40[13]\b|\bacl|rbac|"
    r"password|current_?user|req(?:uest)?\.user|g\.user|\buser\b|allow_?(?:any|anon|guest|public|unauth)|@Public|jwt|verify\w{0,20}signature|"
    r"\bDepends\(|\bSecurity\(")
IMPORTS = {"import", "from", "use", "using", "require", "require_relative", "package"}
# `Depends(get_current_user)`: the framework runs what it names before the function.
INJECTS = {"Depends", "Security"}
INJECTED = SUBJECTS | ENTRANCES | {"user", "token", "key", "principal", "identity", "scope", "scopes"}
# `app.use(requireAuth)` only covers the routes registered after it.
ROUTES = {"get", "post", "put", "patch", "delete", "all", "use", "route", "handle", "group", "mount"}
WIDE = {"Exception", "BaseException", "Throwable", "StandardError", "Error"}


def _mark(*parts):
    return hash_of("\n".join(parts))[:12]


def inert(name):
    return bool(INERT.search(name))


def _place(name):
    return [factor for factor, pattern in PLACES.items() if re.search(pattern, name, re.IGNORECASE)]


@lru_cache(maxsize=20_000)
def _word(word):
    """What a name says about access, as flags."""
    parts = [p.lower() for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", word)]
    if not parts:
        return 0
    named, low = set(parts), word.lower().strip("$_!?")
    flags = 0
    entered = parts[0] in ("authenticate", "authorize", "authorise")
    if (named & SUBJECTS and named & VERBS) or (named & ENTRANCES and named & DEMANDS) or low in NAMED or (
            {"logged", "in"} <= named and named & VERBS) or (parts[0] == "with" and named & ENTRANCES) or (
            named & BARRIERS and named & (SUBJECTS | ENTRANCES | {"jwt"})) or (
            named & {"jwt", "signature"} and named & {"verify", "require", "required"}):
        flags |= CHECK
    elif parts[0] in ("can", "cannot", "owns") or (named & WITH_USER and named & VERBS):
        flags |= WEAK
    if entered:
        flags |= ENTER
    if named & GUARDS or low == "preauthorize":
        flags |= GUARD
    if parts[-1] in ("role", "roles"):
        flags |= ROLE
    if DENIED.fullmatch(word.strip("_")):
        flags |= DENY
    if low in STATUS:
        flags |= STATE
    if "".join(parts) in USERS:
        flags |= USER
    if low in FILTERS:
        flags |= FILTER
    if named & (SUBJECTS | {"auth", "login", "allow", "public", "authentication", "authorization", "anonymous", "signature",
                            "skip", "permit", "exempt", "superadmin", "authorize"}):
        flags |= OPEN
    return flags


def _user_at(parts, at):
    """Whether the current user is named here: `request.user`, `current_user`, `g.user`."""
    kind, text = parts[at]
    if kind != "word" or not _word(text) & USER:
        return False
    if text.lower().strip("$_").replace("_", "") == "currentuser":
        return True
    return at > 1 and parts[at - 1][1] in (".", "->", "?.") and parts[at - 2][1].strip("$") in (
        "request", "req", "g", "ctx", "context", "session", "auth", "info", "self", "this", "state", "locals")


FIELD = re.compile(r"(?:Field|Column|^mapped_column|^relationship|^field)$")


def _near(parts, at):
    """Whether a user asks or is asked about in the call that starts here."""
    if at > 1 and parts[at - 1][1] in (".", "->", "?.") and parts[at - 2][0] == "word" and _word(parts[at - 2][1]) & USER:
        return True
    if at + 1 >= len(parts) or parts[at + 1][1] != "(":
        return False
    for kind, text in parts[at + 2:at + 42]:
        if text == ")" and kind == "op":
            return False
        if kind == "word" and _word(text) & USER:
            return True
    return False


def _named(kind, word):
    """The name in a part of a statement: its own, or the last of a path in a text, as settings give them."""
    if kind == "text":
        return word.rsplit(".", 1)[-1] if len(word) < 160 and re.fullmatch(r"\w+(?:\.\w+)+", word) else ""
    return word if kind == "word" else ""


def _checks(parts, at, flags):
    """Whether the name at this place is an access check."""
    before = parts[at - 1][1] if at else ""
    if parts[at + 1:at + 2] == [("op", "=")] and any(FIELD.search(t) for _, t in parts[at + 2:at + 6]):
        return False  # the column of a table
    if flags & CHECK:
        return True
    if flags & WEAK:
        return _near(parts, at)
    if flags & ENTER:
        return before not in (".", "->", "?.", "::") or parts[at - 2][1] in ("passport", "this", "self", "$this", "Gate")
    if flags & ROLE:
        around = parts[max(0, at - 3):at + 8]
        texts = [t for _, t in around]
        return bool(COMPARES & set(texts)) and any(t.lower() in PRIVILEGED for t in texts)
    return False


def _bare(parts):
    """A condition without the brackets that only hold it together."""
    head = 0
    while head < len(parts) and parts[head][0] == "word" and parts[head][1] in ("if", "elif", "else", "while", "unless", "elsif"):
        head += 1
    if head < len(parts) and parts[head] == ("op", "(") and parts[-1] == ("op", ")"):
        depth = 0
        for at in range(head, len(parts)):
            depth += (parts[at] == ("op", "(")) - (parts[at] == ("op", ")"))
            if not depth:
                return [*parts[:head], *parts[head + 1:-1]] if at == len(parts) - 1 else parts
    return parts


def _denies(parts):
    """Whether a statement refuses to go on because of who asks."""
    first = parts[0][1]
    for at, (kind, text) in enumerate(parts[:200]):
        if kind != "word":
            continue
        flags = _word(text)
        if flags & DENY and (first in ("raise", "throw", "return") or at + 1 < len(parts) and parts[at + 1][1] == "("
                             or at and parts[at - 1][1] in ("(", ",", ".", ":")):
            return True
        if flags & STATE and any(t in ("401", "403") for _, t in parts[at + 1:at + 7]):
            return True
    return False


def _called(parts, at):
    """A check that only its place tells: what a framework runs first, or the signature of a token."""
    if at < 2 or parts[at][0] != "word":
        return False
    before, holder = parts[at - 1][1], parts[at - 2][1]
    if before == "(" and holder in INJECTS:
        return bool(INJECTED & {p.lower() for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", parts[at][1])})
    return before == "." and parts[at][1] == "verify" and holder.lower() in ("jwt", "jsonwebtoken", "jose")


def _refuses(statement):
    """Whether what depends on a condition stops because of who asks."""
    return any(not p.dead and (p.parts[0][1] in ("raise", "throw", "panic", "abort") or _denies(p.parts))
               for p in statement.passes)


# What a handler answers when it does not let the work go on: nothing, or an error.
FAILS = re.compile(r"(?i)^return(?: \(?(?:false|none|null|nil|undefined|0)\)?)?$|^return\b.*(?:error|fail|invalid|bad_?request|redirect|refus|reject|\b[45]\d\d\b)")
ANSWERS = re.compile(r"(?i)\b(?:status|sendstatus|writehead|http_response_code|httperror|error) \( (?:\w+ , )*[45]\d\d\b|\bnext \( (?!\))|\bredirect \(")


def _ends(statement, handler):
    """Whether this statement of a handler stops the work, and does not let it go on."""
    first, text = statement.parts[0][1], spell(statement.parts)
    if first in ("raise", "throw", "abort", "exit", "die", "panic") or FAILS.search(text) or first == "return" and ANSWERS.search(text):
        return True
    return not handler.follows and bool(ANSWERS.search(text))  # it answers an error, and nothing comes after


def _swallowed(statement):
    """Whether an error of this statement is caught and the work goes on, so that a check here stops nobody."""
    def forgets(handler):
        kinds = [t for k, t in handler.parts[1:] if k == "word" and t[:1].isupper()]
        if kinds and not any(t in WIDE or _word(t) & DENY for t in kinds):
            return False
        return not _refuses(handler) and not any(not p.dead and _ends(p, handler) for p in handler.passes)

    return any(forgets(handler) for handlers in statement.scope.tries for handler in handlers)


def _sides(statement, parts):
    """The parts of a condition that hold by themselves. To refuse in one more case, or to allow only if one more
    thing is true, leaves the others as they were; anything else is another condition."""
    refuses, texts = _refuses(statement), {t for k, t in parts if k != "text"}
    if parts[0][1] not in ("if", "elif") or not refuses and (
            {"not", "!", "!=", "!==", "or", "||", "else"} & texts or any(p.parts[0][1] in STOPS for p in statement.passes)):
        return [parts]
    joins, sides, depth = ("or", "||") if refuses else ("and", "&&"), [[]], 0
    for kind, text in parts[1:]:
        depth += (kind == "op" and text in ("(", "[", "{")) - (kind == "op" and text in (")", "]", "}"))
        if not depth and kind != "text" and text in joins:
            sides.append([])
        else:
            sides[-1].append((kind, text))
    return sides


def _elements(parts, wanted):
    """The arguments that hold a check, each with the call it is given to: `get '/orders' requireAuth`. What
    is not an argument comes as None. ``wanted`` are the places of the checks."""
    groups, found = [], []

    def close(group, end):
        if group[3] and group[0]:
            start = group[2]
            # Deep brackets repeat what is inside them: a long argument counts by its beginning.
            text = parts[start:end] if len(groups) < 50 else parts[start:min(end, start + 50)]
            found.append(f"{group[0]} {group[1] if start != group[4] else ''} {spell(text)}")
        inside, group[3] = group[3], False
        return inside and not group[0]

    whole = False
    for at, (kind, text) in enumerate(parts):
        if kind == "op" and text in ("(", "[", "{"):
            callee = parts[at - 1][1] if text == "(" and at and parts[at - 1][0] == "word" and parts[at - 1][1] not in (
                "return", "not", "and", "or", "if", "in", "await", "is", "yield", "lambda", "else", "elif") else None
            groups.append([callee, "", at + 1, False, at + 1])
        elif kind == "op" and text in (")", "]", "}") and groups:
            passed = close(groups[-1], at)
            groups.pop()
            if passed:
                if groups:
                    groups[-1][3] = True
                else:
                    whole = True
        elif kind == "op" and text == "," and groups and groups[-1][0]:
            close(groups[-1], at)
            groups[-1][2] = at + 1
        elif kind == "text" and groups and at == groups[-1][4]:
            groups[-1][1] = text[:80]
        if at in wanted:
            if groups:
                groups[-1][3] = True
            else:
                whole = True
    while groups:
        whole = close(groups[-1], len(parts)) or whole
        groups.pop()
    return found, whole


def _filters(parts, call):
    """The arguments that limit a query to what belongs to the current user."""
    groups, found = [], []
    outer = [call.lower() if call and _word(call) & FILTER else None, 0, False]
    groups.append(outer)
    for at, (kind, text) in enumerate([*parts, ("op", ",")]):
        ends = at == len(parts)
        if kind == "op" and text == "(":
            callee = parts[at - 1][1] if at and parts[at - 1][0] == "word" and _word(parts[at - 1][1]) & FILTER else None
            groups.append([callee and callee.lower(), at + 1, False])
        elif ends or kind == "op" and text in (",", ")"):
            name, start, user = groups[-1]
            named = parts[start:at]
            if user and name and (name != "get" or any(t in ("=", ":") for _, t in named)):
                found.append(f"{name} {spell(named[:200])}")
            groups[-1][1:] = [at + 1, False]
            if text == ")" and len(groups) > 1:
                groups.pop()
        elif _user_at(parts, at) or kind == "word" and _word(text) & USER and at and parts[at - 1][1] in ("=", ":"):
            groups[-1][2] = True
    return found


def _bindings(parts):
    """(name, what it was called there, where it comes from) of each name an import brings."""
    words = [t for _, t in parts]
    first, texts = words[0], [t for k, t in parts if k == "text"]
    if first == "from" and "import" in words:
        at = words.index("import")
        source, rest = "".join(words[1:at]), words[at + 1:]
    elif first in ("import", "export", "const", "let", "var") and texts and "import" not in words[1:]:
        if len(texts) > 1 or first == "import" and "{" not in words and "from" not in words:  # Go names a package
            return [(t.split("/")[-1], t.split("/")[-1], t) for t in texts]
        source = texts[-1]
        stop = words.index("from") if "from" in words else words.index("=") if "=" in words else len(words)
        rest = words[1:stop]
    else:
        found = []
        for item in " ".join(words[1:]).split(" , "):
            path, _, alias = item.partition(" as ")
            path = path.replace(" ", "")
            last = re.split(r"[.\\:/]+", path)[-1]
            found.append((alias.strip() or last, last, path))
        return found
    found = []
    for item in re.split(r"[,{}()]", " ".join(rest)):
        names = [w for w in re.split(r" as | : |\s+", item.strip()) if re.match(r"[\w$]", w) and w not in ("type", "default")]
        if names:
            found.append((names[-1], names[0], source))
    return found


def _signs(name, text):
    """(checks, opens, imports, order). A check is what is checked and, after a colon, the function it is in.
    ``order`` has, for each check that covers what is registered after it, the routes before it and after it."""
    checks, opens, imports, routes, covers = [], [], {}, [], {}
    found, bodies = statements(name, text)
    if name.lower().endswith(SETTINGS):
        for statement in found:
            line = spell(statement.parts)[:400]
            if match := OPENS.search(line) or PLAIN_ROLE.search(line):
                opens.append(_mark(match[0].lower()))
            elif DEMANDED.search(line):
                checks.append(_mark(line.lower()) + ":")
        return checks, opens, imports, {}
    if name.lower().endswith(CONFIG):
        return checks, opens, imports, {}

    def add(statement, *what):
        owner = _mark(statement.scope.owner)[:8] if statement.scope.owner else ""
        checks.append(f"{_mark(*what, statement.scope.chain, *(['forgotten'] if _swallowed(statement) else []))}:{owner}")

    for statement in found:
        parts = statement.parts
        if statement.dead:
            continue
        if len(parts) > 4 and parts[1] == ("op", ".") and parts[3] == ("op", "(") and parts[2][1].lower() in ROUTES:
            if parts[2][1].lower() == "use" and any(_word(t) & (CHECK | ENTER) or t == "auth" for k, t in parts if k == "word"):
                covers[_mark(spell(parts))] = (parts[0], len(routes))
            elif parts[4][0] == "text" and len(routes) < 500:
                routes.append((parts[0], _mark(spell(parts[:5]))))
        flags = 0
        for kind, word in parts:
            if kind == "word" or len(word) < 40:
                flags |= _word(word)
            else:
                flags |= _word(_named(kind, word))
        called = {at for at in range(len(parts)) if _called(parts, at)}
        if not flags and not called:
            continue
        first = parts[0][1]
        if first in IMPORTS or first in ("const", "let", "var", "export") and (
                ("word", "require") in parts[:60] or ("word", "from") in parts[:200]):
            for bound, original, source in _bindings(parts[:2000]):
                if (_word(bound) | _word(original)) & (CHECK | GUARD | ENTER):
                    stem = re.split(r"[./\\:]+", re.sub(r"\.(?:[cm]?[jt]sx?|vue)$", "", source))[-1]
                    imports[_mark(bound)[:8]] = [_mark(original, source.lstrip("./")), _mark(stem)[:8], _mark(original)[:8]]
            continue
        if statement.kind == "guard":
            named = [t for k, t in parts if k == "word"]
            until = parts.index(("op", "(")) if ("op", "(") in parts else len(parts)
            dotted = [t for k, t in parts[:until] if k == "word"] or named
            if OPENS.search(spell(parts)):
                opens.append(_mark(spell(parts)))
            elif called or dotted and _word(dotted[-1]) & (GUARD | CHECK | ENTER) or any(_word(t) & CHECK for t in named):
                owner = _mark(statement.guards)[:8] if statement.guards else ""
                checks.append(f"{_mark(spell(parts), statement.scope.chain)}:{owner}")
            continue
        if flags & OPEN:
            line = spell(parts)
            opens.extend(_mark(m[0].lower()) for m in OPENS.finditer(line))
            assigned = re.match(r"(?:(?:const|let|var) )?(?:[\w$]+ \. )*([\w$]+) = (?:lambda [^:]*: )?(?i:true)$", line)
            if assigned and _word(assigned[1]) & CHECK:
                opens.append(_mark(line))
        holder = statement.scope.condition
        if flags & (DENY | STATE) and statement.kind == "plain" and _denies(parts):
            if holder and holder.parts[0][1] == "if":
                continue  # its condition says it
            tail = next((n for n, p in enumerate(parts) if p in (("word", "if"), ("word", "unless"))), len(parts))
            add(statement, "deny", spell(parts[tail:]))
            continue
        wanted = called | {at for at, (kind, word) in enumerate(parts)
                           if word != statement.defines and (f := _word(_named(kind, word))) & (CHECK | WEAK | ENTER | ROLE)
                           and _checks(parts, at, f)}
        if statement.kind == "condition":
            compares = any(t in ("==", "!=", "===", "!==") for _, t in parts)
            refuses = _refuses(statement)
            if wanted or compares and any(_user_at(parts, at) for at in range(len(parts))) or refuses and any(
                    _denies(p.parts) for p in statement.passes):
                stops = statement.stops
                ends = "refuses" if refuses else str(stops is not None and stops.parts[0][1] in STOPS)
                for side in _sides(statement, _bare(parts)):
                    add(statement, spell(side), ends)
            continue
        if wanted:
            elements, whole = _elements(parts, wanted)
            for element in elements:
                add(statement, element)
            answer = parts.index(("op", "=>")) if statement.defines and ("op", "=>") in parts else 0
            if whole and (answer or not statement.defines):
                add(statement, spell(parts[answer:]))
        if flags & USER:
            for limited in _filters(parts, statement.scope.call):
                add(statement, limited)
    for body in bodies:
        flags = _word(body.name)
        if flags & (CHECK | ENTER) or flags & WEAK and any(k == "word" and _word(t) & USER for k, t in body.parts[:60]):
            # Who may do it is what the whole function answers.
            whole = _mark("def", *body.text)
            checks.append(f"{whole}:{_mark(body.name)[:8]}")
            if body.first is None or body.first.kind == "plain":
                answer = spell(body.first.parts) if body.first else (body.text or [""])[0]
                if ANSWERS_YES.search(answer):
                    opens.append(whole)
    order = {mark: [[r for holder, r in routes[:at] if holder == app], [r for holder, r in routes[at:] if holder == app]]
             for mark, (app, at) in covers.items()}
    return checks, opens, imports, order


def _python(text):
    """The program without its documentation, however it was formatted and in whatever order it imports."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if ast.get_docstring(node, clean=False) is not None:
                    node.body = node.body[1:] or [ast.Pass()]
        body, imported = [], []
        for node in [*tree.body, None]:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                imported.append(node)
                continue
            names = [a.asname or a.name.split(".")[0] for i in imported for a in i.names]
            if len(set(names)) == len(names):  # otherwise the last one counts
                for i in imported:
                    i.names.sort(key=lambda a: (a.name, a.asname or ""))
                imported.sort(key=ast.unparse)
            body += [*imported, node]
            imported = []
        tree.body = body[:-1]
        return ast.unparse(tree)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return text


def _spelled_uses(name, text):
    """What a script imports by a name that the graph does not resolve."""
    low = name.lower()
    if not low.endswith(SCRIPT) or not re.search(r"\b(?:import|require|from)\b", text):
        return []
    found = set()
    for spec in re.findall(r"""\b(?:from|import|require\s{0,3}\(|import\s{0,3}\()\s{0,3}['"]([^'"\n]{1,200})['"]""", text):
        if spec.startswith("."):
            if not low.endswith(tuple(EXTRACTORS)):
                found.add("=" + posixpath.normpath(posixpath.join(posixpath.dirname(name), spec)))
        elif ("/" in spec or spec[0] in "@~#$") and not spec.startswith(("node:", "http")):
            found.add(spec)
    return sorted(found)[:200]


def profile(name, raw):
    """What the index keeps about one file, or None when there is nothing to keep."""
    if inert(name):
        return None
    place, policy = _place(name), bool(POLICY.search(name))
    try:
        text = raw.decode("utf-8")
    except (AttributeError, UnicodeDecodeError):  # too large, or not text
        return {"unread": True} if place or policy else None
    found = {}
    hinted = HINT.search(text)
    if name.lower().endswith(PYTHON) and (hinted or place or policy):
        text = _python(text)
    if hinted:
        signs = zip(("checks", "opens", "imports", "order"), _signs(name, text), strict=True)
        found.update({k: v for k, v in signs if v})
    if place or policy or found:
        if DRAWS.search(text):
            found["view"] = True
        if name.lower().endswith(VIEWS) and SERVER.search(text):
            found["server"] = True
        code = spelled(name, text)
        found["code"] = _mark(code) if code else ""
        if (place and ABOUT.search(code)) or (policy and (RULES_ACCESS.search(code) or found.get("checks") or found.get("opens"))):
            found["about"] = True
    if uses := _spelled_uses(name, text):
        found["uses"] = uses
    return found or None


def kept(found):
    """The part of a profile that the record of a task keeps."""
    return {k: v for k, v in found.items() if k != "uses"}


def joined(profiles, left):
    """The profiles of now with those of before some changes nobody verified, in the files they touched: a check
    that was in either is one to keep, and an opening counts unless it was in both."""
    found = dict(profiles)
    for path, earlier in left.items():
        now = profiles.get(path) or {}
        found[path] = None if earlier is None else {
            **(earlier or {k: v for k, v in now.items() if k != "code"}),
            "checks": sorted((Counter(earlier.get("checks") or []) | Counter(now.get("checks") or [])).elements()),
            "opens": sorted((Counter(earlier.get("opens") or []) & Counter(now.get("opens") or [])).elements())}
    return found


def comparable(start):
    """Whether the record of a task holds profiles that this version can compare."""
    return "access" in start and start.get("access_format") == FORMAT


def owners(name, raw):
    """The functions and types of a file, by their marks."""
    try:
        found, _ = statements(name, raw.decode("utf-8"))
    except (AttributeError, UnicodeDecodeError):
        return set()
    names = {s.scope.owner for s in found} | {s.defines for s in found}
    return {_mark(n)[:8] for n in names if n}


def _aliases(db, ref, read):
    """The names under which the settings of TypeScript or JavaScript let other files import this one."""
    _, repo, name = ref.split(":", 2)
    stem = posixpath.splitext(name)[0]
    spellings = {name, stem, stem.removesuffix("/index")}
    found = set()
    for row in db.execute("SELECT id,path FROM files WHERE repo=? AND path GLOB '*[tj]sconfig*.json' LIMIT 50", (repo,)):
        try:
            text = re.sub(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or "", read(row[0]).decode("utf-8"), flags=re.DOTALL)
            options = json.loads(re.sub(r",(\s*[}\]])", r"\1", text)).get("compilerOptions") or {}
            base = posixpath.join(posixpath.dirname(row[1]), options.get("baseUrl") or ".")
            paths = {**(options.get("paths") or {}), **({"*": ["*"]} if options.get("baseUrl") else {})}
            for pattern, targets in paths.items():
                for target in targets:
                    before, star, after = posixpath.normpath(posixpath.join(base, target)).removeprefix("./").partition("*")
                    if not star:
                        before = posixpath.splitext(before)[0] if before not in spellings else before
                    for spelling in spellings:
                        if star and spelling.startswith(before) and spelling.endswith(after):
                            found.add(pattern.replace("*", spelling[len(before):len(spelling) - len(after)], 1))
                        elif not star and spelling == before:
                            found.add(pattern)
        except (AttributeError, TypeError, ValueError):
            continue  # not settings anybody can read: the end of the name still tells
    return found


def _script_uses(db, ref, read):
    _, repo, name = ref.split(":", 2)
    stem = posixpath.splitext(name)[0]
    short = stem.removesuffix("/index")
    aliases = None
    for path, payload in db.execute(
            "SELECT f.path,n.payload FROM files f JOIN nodes n ON n.id=f.id WHERE f.repo=? AND f.id!=? AND instr(n.payload,'\"uses\":')",
            (repo, ref)):
        if TEST_PATH.search(path):
            continue
        aliases = _aliases(db, ref, read) if aliases is None else aliases
        for spec in json.loads(payload).get("uses") or []:
            if spec.startswith("="):
                if posixpath.normpath(spec[1:]) in (name, stem, short):
                    return True
                continue
            spelling = re.sub(r"\.[cm]?[jt]sx?$", "", spec)
            if spec in aliases or spelling in aliases:
                return True
            # Nothing resolves it: it counts when it ends like this path.
            first, _, rest = spelling.partition("/")
            tail = rest if first[:1] in "@~#$" and rest else spelling
            if any(s == tail or s.endswith("/" + tail) for s in (stem, short)):
                return True
    return False


def _used(db, ref, read):
    """Whether a file that is not a test refers to this one."""
    prefix, name = ref.rsplit(":", 1)
    targets = {ref}
    stem, dot, suffix = name.rpartition(".")
    if name.endswith(".py"):
        parts = stem.removesuffix("/__init__").split("/")
        for start in range(len(parts)):  # a source folder on the path shortens the import
            # `import a.b` names a/b.py and `from a import b` names a.py: the graph does not say which b.
            for module in filter(None, (parts[start:], parts[start:-1])):
                spelling = f"{prefix}:{'/'.join(module)}.py"
                if (len(module) > 1 or not start or module[0] not in sys.stdlib_module_names) and not db.execute(
                        "SELECT 1 FROM files WHERE id=?", (spelling,)).fetchone():
                    targets.add(spelling)
    elif dot + suffix in SCRIPT:
        for base in {stem, stem.removesuffix("/index")}:
            targets.update(f"{prefix}:{base}{other}" for other in SCRIPT)
    for target in targets:
        for (owner,) in db.execute(
            "SELECT DISTINCT owner FROM edges WHERE type!='contains' AND owner!=? AND owner GLOB 'file:*' "
            "AND (target=? OR (target>=? AND target<?))",
            (ref, target, target + "#", target + "$"),
        ):
            path = owner.split(":", 2)[2]
            if not TEST_PATH.search(path) and not path.startswith(".atipspec/"):
                return True
    return dot + suffix in SCRIPT and _script_uses(db, ref, read)


def _is_test(db, ref, name, read):
    """A test that no program can run: Go leaves its own out, and elsewhere the graph must be able to tell."""
    if name.endswith("_test.go"):
        return True
    return bool(TEST_PATH.search(name)) and name.endswith((".py", *SCRIPT[:4])) and not _used(db, ref, read)


def _sensitive(db, ref, name, old, new, known, read):
    """Why a change in a path that names access control needs a person, or None."""
    earlier, now = old or {}, new or {}
    place = _place(name)
    if not place and not POLICY.search(name):
        return None
    if earlier.get("unread") or now.get("unread"):
        return "its content could not be read or compared"
    seen = [p for p in (earlier, now) if p]
    if not any(p.get("server") for p in seen) if name.lower().endswith(VIEWS) else seen and all(p.get("view") for p in seen):
        return None
    if known and old is not None and (earlier.get("code") or "") == (now.get("code") or ""):
        return None  # comments, formatting or the look of a page
    if earlier.get("about") or now.get("about"):
        return "it deals with access control"
    if not known:
        return "its new content is not known yet"
    if not place:
        return None
    if not name.lower().endswith((*EXTRACTORS, *CONFIG)):
        return "nothing tells whether other code uses it"
    return "other code uses it" if _used(db, ref, read) else None


def _count(number, what):
    return f"{number} {what}{'s' if number > 1 else ''}"


def _stem(ref):
    return _mark(posixpath.splitext(posixpath.basename(ref))[0].rsplit(":", 1)[-1])[:8]


class _Moves:
    """What appeared and what is gone in the whole task, to tell code that moved from code that changed."""

    def __init__(self, files, read, created):
        self.read, self.checks, self.opens, self.homes = read, Counter(), Counter(), {}
        self.created = {_stem(ref) for ref in created}
        for ref, old, new, _ in files:
            stem = _stem(ref)
            for pair in (Counter((new or {}).get("checks") or []) - Counter((old or {}).get("checks") or [])).elements():
                what, _, owner = pair.partition(":")
                self.checks[what] += 1
                self.homes.setdefault((what, owner), set()).add(stem)
            self.opens += Counter((old or {}).get("opens") or []) - Counter((new or {}).get("opens") or [])
        self.gone = {pair for _, old, new, _ in files
                     for pair in Counter((old or {}).get("checks") or []) - Counter((new or {}).get("checks") or [])}

    def lost(self, ref, old, new):
        """The checks of a file that are gone, or are no longer in the same function while it is still there."""
        gone = Counter(old.get("checks") or []) - Counter((new or {}).get("checks") or [])
        if not gone:
            return []
        raw = self.read(ref)
        here = owners(ref.split(":", 2)[2], raw) if raw is not None else set()
        lost = []
        for pair in sorted(gone.elements()):
            what, _, owner = pair.partition(":")
            if self.checks[what] and (not owner or owner not in here):
                self.checks[what] -= 1
            else:
                lost.append(pair)
        return lost

    def swapped(self, ref, old, new):
        """Names of checks that now come from somewhere else, unless what they name moved there."""
        found = []
        before, after = old.get("imports") or {}, (new or {}).get("imports") or {}
        gone = before.keys() - after.keys()
        raw = self.read(ref) if gone and new else None
        here = owners(ref.split(":", 2)[2], raw) if raw is not None else set()
        for bound, (source, _, original) in before.items():
            now, place = after.get(bound, ["here", _stem(ref)])[:2]
            if bound in after and (now != source or place in self.created) or bound in gone and bound in here:
                if not any(owner == original and place in homes and f"{what}:{owner}" in self.gone
                           for (what, owner), homes in self.homes.items()):
                    found.append(f"import {bound} {now}")
        return found

    @staticmethod
    def uncovered(old, new):
        """The checks that some route no longer has in front of it."""
        before, after = old.get("order") or {}, (new or {}).get("order") or {}
        return [f"order {mark}" for mark in before.keys() & after.keys() if set(before[mark][1]) & set(after[mark][0])]


def changed(db, files, read, created=()):
    """What the changes of a task add to its risk: (factors, why, what a person reviews, which files).

    ``files`` holds (reference, profile before, profile now, whether it is written) of each one. The first
    profile is None when it is not known. ``read`` gives the content of a file. What a person reviews names
    one exact change. ``created`` are the files that did not exist before."""
    files = [f for f in files if not inert(f[0]) and not _is_test(db, f[0], f[0].split(":", 2)[2], read)]
    moves = _Moves(files, read, created)
    factors, because, review, sensitive = set(), [], [], []
    for ref, old, new, known in files:
        name = ref.split(":", 2)[2]
        why = _sensitive(db, ref, name, old, new, known, read)
        if old is None and known:
            why = "this work started before an update of AtipSpec, so what it changed about access cannot be compared"
        if why:
            factors.update(_place(name) or (["security"] if POLICY.search(name) else ["authorization"]))
            because.append(f"{name}: {why}")
        said = []
        if old is not None:
            gone = moves.lost(ref, old, new) + moves.swapped(ref, old, new) + moves.uncovered(old, new)
            opened = Counter((new or {}).get("opens") or []) - Counter(old.get("opens") or [])
            opened, moved = opened - moves.opens, opened & moves.opens
            moves.opens -= moved
            said = [_count(len(gone), "access check") + " removed or changed"] if gone else []
            said += [_count(opened.total(), "line") + " that may open access added"] if opened else []
            if said:
                # The mark tells this change from a later one: a person approves what they were shown.
                mark = _mark(*sorted(gone), "+", *sorted(opened.elements()))[:8]
                review.append(f"{name}: {' and '.join(said)} [{mark}]")
                factors.add("authorization")
        if why or said:
            sensitive.append(ref)
    return factors, because, review, sensitive
