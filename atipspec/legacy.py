"""Compatibility with configurations written by earlier versions. Not part of the current model.

AtipSpec 0.3.x could require cryptographic acceptance with ``trust: required`` in
``.atipspec/config.yaml``. That mechanism no longer exists: approval is a human decision
proportional to risk. This module only recognises the old key so a project that relied on it
does not silently accept, deliver or integrate under a guarantee that is gone. It never edits
the configuration: the person removes the line on purpose.

* no ``trust`` key: nothing happens;
* ``trust: optional``: nothing is blocked; ``doctor`` reports the key as obsolete;
* ``trust: required``: operations that accept, deliver or integrate changes stop with a
  migration error; queries, diagnostics, indexing and context keep working.

A config.yaml that exists but cannot be read (not UTF-8, no permission, a link) or parsed
(invalid YAML, not a mapping) is never treated as absent: AtipSpec cannot tell whether it
still requires the old guarantee, so accepting and integrating stop with the reason, and
``doctor`` reports it. A missing file is simply absent.
"""

from __future__ import annotations

from pathlib import Path

from . import frontmatter
from .errors import AtipSpecError

KEY = "trust"
CONFIG = ".atipspec/config.yaml"


ABSENT, VALID, INVALID, UNREADABLE = "absent", "valid", "invalid", "unreadable"


class LegacyTrustRequired(AtipSpecError):
    """A project still declares the removed cryptographic acceptance as mandatory."""


class LegacyConfigUnreadable(AtipSpecError):
    """A config.yaml exists but cannot be read or parsed, so the legacy key cannot be checked."""


def message(location: str = CONFIG) -> str:
    return (
        f"Configuration from an earlier AtipSpec version: {location} sets `trust: required`. "
        "AtipSpec no longer uses cryptographic acceptance (signatures, trust policies, attestations). "
        "Approval is now a human decision proportional to risk: LOW work continues, MODERATE adds checks, "
        "HIGH waits for a person before integrating and CRITICAL before the sensitive action. "
        f"Review this change with your team, then delete the `trust` line from {location} yourself. "
        "AtipSpec does not remove it for you, and nothing else needs to replace it."
    )


def setting(config: dict) -> str | None:
    value = config.get(KEY) if isinstance(config, dict) else None
    return None if value is None else str(value).strip().lower()


def unreadable(location: str, problem: str) -> str:
    return (
        f"Cannot read {location}: {problem}. AtipSpec checks this file for the `trust` key of earlier "
        "versions, so it does not accept or integrate work until it can read it. Fix the file, or remove it "
        "if this project does not use guided delivery. Queries and diagnostics keep working."
    )


def inspect(root: Path) -> tuple[str, dict, str | None]:
    """(state, config, problem) of a checkout's config.yaml: absent, valid, invalid or unreadable."""
    path = root / CONFIG
    if path.is_symlink():
        return UNREADABLE, {}, "it is a symbolic link, which AtipSpec does not follow"
    if not path.exists():
        return ABSENT, {}, None
    if not path.is_file():
        return UNREADABLE, {}, "it is not a regular file"
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeError:
        return UNREADABLE, {}, "it is not UTF-8 text"
    except OSError as exc:
        return UNREADABLE, {}, exc.strerror or "it cannot be read"
    try:
        data = frontmatter.parse(text)
    except ValueError as exc:
        return INVALID, {}, f"it is not valid YAML ({exc})"
    if not isinstance(data, dict):
        return INVALID, {}, "it does not contain a mapping of keys"
    if sum(1 for line in text.splitlines() if line.split(":", 1)[0].strip() == KEY and ":" in line) > 1:
        # The parser keeps the last value, which could hide an earlier `trust: required`.
        return INVALID, {}, f"it sets `{KEY}` more than once"
    return VALID, data, None


def refuse_required(config: dict, location: str = CONFIG) -> None:
    if setting(config) == "required":
        raise LegacyTrustRequired(message(location))


def refuse_required_in(roots) -> None:
    """Check every checkout an operation acts on (the workspace root and its repositories)."""
    for root, label in roots:
        state, config, problem = inspect(root)
        if state in (INVALID, UNREADABLE):
            raise LegacyConfigUnreadable(unreadable(label, problem or state))
        refuse_required(config, label)


def diagnose(root: Path, location: str = CONFIG) -> list[tuple[str, str]]:
    """Doctor lines for a checkout, including a config.yaml that cannot be read or parsed."""
    state, config, problem = inspect(root)
    if state in (INVALID, UNREADABLE):
        return [("ERROR", unreadable(location, problem or state))]
    return notes(config, location)


def notes(config: dict, location: str = CONFIG) -> list[tuple[str, str]]:
    """Doctor lines: (state, detail) for an obsolete or blocking legacy key."""
    value = setting(config)
    if value is None:
        return []
    if value == "required":
        return [("ERROR", message(location))]
    return [(
        "WARN",
        f"{location} sets `trust: {value}`, an obsolete key from an earlier version with no effect now. "
        "Delete the line when convenient.",
    )]
