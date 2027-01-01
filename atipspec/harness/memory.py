"""Living knowledge. Only explicit edits to an entity change its declared state."""

from __future__ import annotations

import re

from ..trust import read_regular
from .workspace import (
    Workspace,
    check_rule,
    decode,
    identifier,
    known,
    local,
    relative,
    require,
    save,
)

KINDS = {
    "product",
    "domain",
    "component",
    "behavior",
    "requirement",
    "specification",
    "architecture",
    "decision",
    "constraint",
    "contract",
    "dependency",
    "evidence",
    "policy",
    "business_rule",
    "acceptance_criterion",
    "risk",
}
# current: approved knowledge; observed: read from the code or a run; inferred: deduced, unconfirmed;
# proposed: awaiting a person's decision; superseded and discarded: obsolete, kept for history.
STATES = {"current", "proposed", "discarded", "superseded", "observed", "inferred"}


def reference(value: str):
    require(isinstance(value, str), "Expected graph reference")
    kind, _, key = value.partition(":")
    if kind in {"repo", "mem"}:
        identifier(key)
    else:
        require(kind in {"file", "dir"}, f"Invalid graph reference {value}")
        repo, _, path = key.partition(":")
        identifier(repo)
        relative(path.partition("#")[0])


def signatures(value):
    require(
        isinstance(value, dict) and all(k.strip() and isinstance(v, str) and v.strip() for k, v in value.items()),
        "Expected operation to signature map",
    )


def validate(entity: dict, ws: Workspace):
    identifier(entity.get("id"))
    for field, values in (("kind", KINDS), ("state", STATES)):
        if isinstance(entity.get(field), str):
            known([entity[field]], values, f"The {field}")
    require(entity.get("kind") in KINDS and entity.get("state") in STATES, "Unknown entity kind or state")
    scope = entity.get("scope")
    require(
        scope in {"organization", "workspace"}
        or (isinstance(scope, str) and scope.startswith("repo:") and scope[5:] in ws.repos),
        "Scope must be organization, workspace or repo:<id>",
    )
    keys = {"id", "kind", "state", "text", "scope", "links", "claim", "reason"}
    for field in ("text", "claim", "reason"):
        if field in entity or field == "text":
            require(isinstance(entity.get(field), str) and entity[field].strip(), f"Invalid {field}")
    if entity["kind"] == "policy":
        keys.add("rules")
        require(isinstance(entity.get("rules"), list), "Policy must include rules")
        for rule in entity["rules"]:
            check_rule(rule)
    if entity["kind"] == "contract":
        keys.update(("provider", "exports", "requires", "source"))
        require(entity.get("provider") in ws.repos, "Contract requires a registered provider")
        signatures(entity.get("exports"))
        require(isinstance(entity.get("requires"), dict), "Contract requires a consumer map")
        for repo, needs in entity["requires"].items():
            identifier(repo)
            signatures(needs)
        if "source" in entity:
            relative(entity["source"])
    known(entity, keys, "The field")
    links = entity.get("links", [])
    require(isinstance(links, list), "Expected a list of links")
    for link in links:
        require(
            isinstance(link, dict) and set(link) in ({"type", "to"}, {"type", "to", "sha256"}),
            "Invalid memory link",
        )
        identifier(link["type"])
        reference(link["to"])
        if "sha256" in link:
            require(
                isinstance(link["sha256"], str)
                and re.fullmatch("[0-9a-f]{64}", link["sha256"])
                and link["to"].startswith(("mem:", "file:")),
                "Expected content SHA-256 on a file or entity",
            )


def ruled(ws: Workspace, entity: dict):
    """The rule in force (a policy or a constraint) that writing this entity would change, retire or take the place of, or None."""
    validate(entity, ws)
    for key in (entity["id"], *(link["to"][4:] for link in entity.get("links", []) if entity["state"] == "current" and link["type"] == "supersedes" and link["to"].startswith("mem:"))):
        path = local(ws.memory, identifier(key) + ".json")
        held = decode(read_regular(path)) if path.is_file() else {}
        if held == entity:
            return None
        if held.get("kind") in ("policy", "constraint") and held.get("state") == "current":
            return held["id"]
    return None


def remember(ws: Workspace, entity: dict):
    """Update a single stable file. A missing knowledge checkout is never silently created."""
    validate(entity, ws)
    require(ws.repository(ws.config["knowledge"]).is_dir(), "Knowledge repository unavailable")
    path = local(ws.memory, entity["id"] + ".json")
    if path.exists():
        previous = decode(read_regular(path))
        require(
            previous.get("id") == entity["id"] and previous.get("kind") == entity["kind"],
            "An entity ID cannot be reused for another kind",
        )
    save(path, entity)
    return path.relative_to(ws.root).as_posix()


def contract_issues(entity: dict, observed: dict | None) -> list[str]:
    """Drift between declared and observed operations, and what each consumer relies on. With an
    empty `exports` the observed source (an OpenAPI document) is the declaration."""
    declared = entity["exports"] or (observed or {})
    issues = []
    actual = declared if observed is None else observed
    if observed is not None:
        signatures(actual)
        for key in declared.keys() | actual.keys():
            if declared.get(key) != actual.get(key):
                issues.append(f"{entity['id']}: observed signature differs for {key}")
    for consumer, needs in entity["requires"].items():
        for key, signature in needs.items():
            if actual.get(key) != signature or declared.get(key) != signature:
                issues.append(f"{entity['id']}: incompatible {key} for {consumer}")
    return sorted(issues)
