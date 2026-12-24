"""Canonical JSON, digests, timestamps, safe file reads and the subject of a
local approval: the per-file digests `atipspec accept` records, so the gate
detects any change after the human approved. A digest detects drift; it does
not say who approved.
"""
from __future__ import annotations

from .specs import load_spec

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from .errors import AtipSpecError

# What an approval's subject hashes: 1 until 0.2.x, 2 from 0.3.0. Records say
# which they were written with; one without `subject_version` is 1.
SUBJECT_VERSION = 2


def canonical(data: dict) -> bytes:
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def date_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timezone missing")
        return parsed
    except (ValueError, AttributeError, TypeError) as exc:
        raise AtipSpecError("invalid timestamp") from exc


def read_regular(path: Path) -> bytes:
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise AtipSpecError(f"Symlink is not allowed for an assurance artifact: {path}")
    return path.read_bytes()


def text_bytes(path: Path) -> bytes:
    """A file's bytes with CRLF read as LF, as Git for Windows checks text
    out with core.autocrlf: an approval or evidence made on one platform
    holds on every other. AtipSpec writes its records and logs with LF
    alone, so they read as written; a test report's copy
    keeps the CRLF a test tool on Windows wrote, which git commits as LF."""
    return read_regular(path).replace(b"\r\n", b"\n")


def unchanged(path: Path, sha256) -> bool:
    """Whether a file AtipSpec wrote still has the digest it recorded, read
    with CRLF as LF or, for a report copied before 0.3.0 with the line
    endings the test tool wrote, as it is."""
    raw = read_regular(path)
    return sha256 in (digest(raw), digest(raw.replace(b"\r\n", b"\n")))


def subject(project, slug: str, phase: str, *, version: int = SUBJECT_VERSION) -> str:
    """Hash each approval's actual subject; acceptance includes excluded reports.
    A record is compared with the subject of the version it was written with."""
    return digest(canonical({"delivery": slug, "phase": phase,
                             "content": subject_content(project, slug, phase, version=version)}))


def subject_content(project, slug: str, phase: str, *, version: int = SUBJECT_VERSION) -> dict:
    """The per-file digests an approval's subject hashes, keyed by file. From
    version 2, a guided delivery's living spec and teams.json are hashed in
    named parts (see `_named_parts`) and spec.md without its ticket; version 1
    hashes them whole. The acceptance of a result that puts back what the
    integration branch changed names the merge
    base its dossier shows those files against, so taking that branch in
    again, even with the tree kept, voids it."""
    directory = project.delivery_dir(slug)
    kind, _, ident = phase.partition(":")
    if kind in ("spec", "plan") and not ident:
        paths = [directory / "spec.md"]
        if kind == "plan":
            paths.append(directory / "plan.md")
        paths.append(project.contract)
        spec = load_spec(project, slug)
        named = spec.meta.get("schema") == 2 and version >= 2
        if spec.meta.get("schema") == 2:
            from .specs import canonical_path
            paths.extend(([] if named else [canonical_path(project, spec)]) + [directory / "baseline.json"])
            paths.extend(path for path in (project.dot / "config.yaml", project.dot / "adapter.json") if path.exists())
            paths.extend(path for path in ((directory / "contracts.json",) if named else
                                           (project.dot / "teams.json", directory / "contracts.json")) if path.exists())
        content = {project.rel(p): digest(_config_bytes(p) if p == project.dot / "config.yaml" else text_bytes(p))
                   for p in paths}
        if spec.meta.get("schema") == 2:
            from . import frontmatter
            from .delivery import parse_plan, plan_commitments
            spec_path = directory / "spec.md"
            meta, body = frontmatter.split(text_bytes(spec_path).decode("utf-8"))
            meta.pop("status", None)
            if named:
                meta.pop("ticket", None)
                content.update(_named_parts(project, spec))
            content[project.rel(spec_path)] = digest(frontmatter.compose(meta, body).encode("utf-8"))
            if kind == "plan":
                plan_path = directory / "plan.md"
                plan_text = read_regular(plan_path).decode("utf-8")
                # Legacy per-task verification remains part of approval until
                # explicitly moved into a final verification section.
                if parse_plan(plan_text).final is not None:
                    content[project.rel(plan_path)] = digest(plan_commitments(plan_text).encode("utf-8"))
    elif phase == "acceptance":
        tree = project.fingerprint()
        if tree is None:
            raise AtipSpecError("git is required: an acceptance binds the working tree")
        content = {"tree": tree,
                   "review": digest(text_bytes(directory / "review.md")),
                   "deferred": digest(text_bytes(directory / "deferred.md"))}
        content["evidence"] = {p.relative_to(directory / "evidence").as_posix(): digest(text_bytes(p)) for p in sorted((directory / "evidence").rglob("*")) if p.is_file()}
        from .integration import brought_paths
        found, _, rebased = brought_paths(project, slug, load_spec(project, slug).meta.get("base"))
        if rebased:
            content["integrated"] = found.commit
    else:
        raise AtipSpecError(f"Unknown approval phase {phase}")
    return content


def _config_bytes(path: Path) -> bytes:
    """config.yaml as an approval hashes it: without `exempt_paths`, which
    only merge-check reads, on the target branch, so changing it there voids
    no delivery's approval."""
    raw = text_bytes(path)
    try:
        lines = raw.decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError:
        return raw
    kept, key = [], None
    for line in lines:
        if found := re.match(r"[A-Za-z_][\w-]*(?=\s*:)", line):
            key = found.group()
        if key != "exempt_paths":
            kept.append(line)
    return "".join(kept).encode("utf-8")


def _named_parts(project, spec) -> dict:
    """Version 2 of a guided delivery's subject: teams.json only as far as the
    delivery depends on it (its capability's owners and the integration ref
    it declares), and one part per requirement it lists of its capability's
    living spec. A requirement it does not list is not part of the approval:
    `check` and merge-check block one that changes, so taking in another
    delivery does not void this approval. Editing the `integration` hashed
    voids the approval, as it restarts the review round count."""
    from .specs import canonical_path, requirement_blocks
    from .teams import configuration
    teams = project.dot / "teams.json"
    try:
        config = configuration(project)
        parts = {".atipspec/teams.json#delivery": digest(canonical(
            {"owners": config["owners"].get(spec.capability) or [], "integration": config.get("integration")}))}
    except AtipSpecError:
        parts = {".atipspec/teams.json#delivery": digest(text_bytes(teams))}
    path = canonical_path(project, spec)
    rel = project.rel(path)
    current = requirement_blocks(read_regular(path).decode("utf-8") if path.exists() else "")
    refs = spec.meta.get("requirements")
    listed = {str(ident).upper() for ident in refs} if isinstance(refs, list) else set()
    for ident in sorted(listed):
        parts[f"{rel}#{ident}"] = digest(current[ident].encode("utf-8")) if ident in current else None
    return parts
