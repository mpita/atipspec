"""OpenAPI contracts: operations and their signatures, read statically.

Supported: OpenAPI 3.0.x and 3.1.x documents in JSON (always) or YAML (with the optional PyYAML
package, loaded with its safe loader). Each operation is keyed by its operationId, or by
"METHOD /path" when it has none, and gets one signature string built from its method, path,
parameters, request body and responses. Local references (``#/...``) are resolved; references to
other files or URLs are not followed. Anything not read is reported as a gap so a contract is never
presented as verified when part of it was not: Swagger 2.0, external references, YAML without
PyYAML, callbacks, webhooks, response links and schemas nested deeper than MAX_DEPTH levels (their
deeper parts are not in the signature, so a change there would go unseen).
"""

from __future__ import annotations

import json
import re

METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")
SUFFIXES = (".json", ".yaml", ".yml")
MAX_DEPTH = 6
DEEP = "deep"  # marker _shape leaves in its gaps; _signature words it for the operation
JSON_KEY = re.compile(rb'"(?:openapi|swagger)"\s*:')
YAML_TOP_KEY = re.compile(rb"^[\"']?(?:openapi|swagger)[\"']?[ \t]*:[ \t]*[\"']?[0-9]", re.M)


def looks_like(name: str, raw: bytes) -> bool:
    """A JSON or YAML file that declares an OpenAPI or Swagger version. The key is usually near the
    start, but generators that sort keys write it after info and components: past the first bytes,
    only a top-level key with a version counts (JSON parsed; YAML at the start of a line)."""
    lower = name.lower()
    if not lower.endswith(SUFFIXES):
        return False
    head = raw[:2048]
    if b'"openapi"' in head or b"openapi:" in head or b'"swagger"' in head or b"swagger:" in head:
        return True
    if not lower.endswith(".json"):
        return YAML_TOP_KEY.search(raw) is not None
    if not JSON_KEY.search(raw):
        return False
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError):
        return True  # cannot tell: read() reports it as not read rather than leave it unseen
    return isinstance(document, dict) and any(
        isinstance(document.get(key), (str, int, float)) for key in ("openapi", "swagger"))


def _load(name: str, raw: bytes):
    if name.lower().endswith(".json"):
        from .workspace import decode

        return decode(raw), None
    try:
        import yaml
    except ImportError:
        return None, "YAML needs the optional PyYAML package (pip install 'atipspec[openapi]'); not read"
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    try:
        return yaml.load(raw, Loader=loader), None  # noqa: S506 - SafeLoader or CSafeLoader only
    except yaml.YAMLError as exc:
        return None, f"invalid YAML ({str(exc).splitlines()[0][:120]})"


def read(name: str, raw: bytes) -> dict:
    """{"version", "operations": {key: signature} or None, "gaps": [...]}."""
    try:
        document, problem = _load(name, raw)
    except (ValueError, UnicodeError) as exc:
        return {"version": None, "operations": None, "gaps": [f"invalid document ({exc})"]}
    if problem:
        return {"version": None, "operations": None, "gaps": [problem]}
    if not isinstance(document, dict):
        return {"version": None, "operations": None, "gaps": ["not an OpenAPI document"]}
    if "swagger" in document:
        return {"version": str(document["swagger"]), "operations": None, "gaps": ["Swagger 2.0 is not supported"]}
    version = str(document.get("openapi", ""))
    if not version.startswith(("3.0", "3.1")):
        return {"version": version or None, "operations": None,
                "gaps": [f"OpenAPI version {version or 'missing'} is not supported (3.0 and 3.1 are)"]}
    gaps = ["webhooks are not read"] if document.get("webhooks") else []
    operations = {}
    paths = document.get("paths") or {}
    if not isinstance(paths, dict):
        return {"version": version, "operations": None, "gaps": ["paths is not a mapping"]}
    for path, item in sorted(paths.items()):
        item = _resolve(document, item, gaps)
        if not isinstance(item, dict):
            continue
        shared = item.get("parameters") or []
        for method in METHODS:
            operation = item.get(method)
            if not isinstance(operation, dict):
                continue
            if operation.get("callbacks"):
                gaps.append(f"{method.upper()} {path}: callbacks are not read")
            key = str(operation.get("operationId") or f"{method.upper()} {path}")
            if key in operations:
                gaps.append(f"duplicate operation {key}")
            operations[key] = _signature(document, method, path, shared, operation, gaps)
    return {"version": version, "operations": operations, "gaps": sorted(set(gaps))}


def _resolve(document, value, gaps, seen=()):
    """Follow a local $ref (#/a/b). Other references stay unresolved and are reported."""
    while isinstance(value, dict) and isinstance(value.get("$ref"), str):
        ref = value["$ref"]
        if not ref.startswith("#/"):
            gaps.append(f"external $ref {ref} not followed")
            return {"$unresolved": ref}
        if ref in seen:
            return {"$cycle": ref}
        seen = (*seen, ref)
        target = document
        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            if not isinstance(target, dict) or part not in target:
                gaps.append(f"$ref {ref} does not resolve")
                return {"$unresolved": ref}
            target = target[part]
        value = target
    return value


def _shape(document, schema, gaps, depth=0, seen=()):
    """A stable, compact description of a schema: what changes when the contract changes."""
    if depth > MAX_DEPTH:
        gaps.append(DEEP)
        return "…"
    if isinstance(schema, dict) and isinstance(schema.get("$ref"), str):
        ref = schema["$ref"]
        if ref in seen:
            return "ref(" + ref.rsplit("/", 1)[-1] + ")"
        seen = (*seen, ref)
    schema = _resolve(document, schema, gaps)
    if not isinstance(schema, dict):
        return "any"
    if "$unresolved" in schema:
        return "unresolved(" + schema["$unresolved"] + ")"
    for combinator in ("allOf", "oneOf", "anyOf"):
        if isinstance(schema.get(combinator), list):
            parts = ",".join(_shape(document, s, gaps, depth + 1, seen) for s in schema[combinator])
            return f"{combinator}({parts})"
    if "enum" in schema and isinstance(schema["enum"], list):
        return "enum(" + "|".join(sorted(json.dumps(v, sort_keys=True) for v in schema["enum"])) + ")"
    kind = schema.get("type", "object" if "properties" in schema else "any")
    if isinstance(kind, list):  # 3.1: ["string", "null"]
        kind = "|".join(sorted(map(str, kind)))
    nullable = "?" if schema.get("nullable") else ""
    if kind == "array":
        items = _shape(document, schema.get("items", {}), gaps, depth + 1, seen)
        return ("set" if schema.get("uniqueItems") else "list") + f"[{items}]{nullable}"
    if kind == "object":
        properties = schema.get("properties") or {}
        required = set(schema.get("required") or [])
        fields = ",".join(
            f"{name}{'' if name in required else '?'}:{_shape(document, value, gaps, depth + 1, seen)}"
            for name, value in sorted(properties.items())
        )
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict):
            fields += ("," if fields else "") + "*:" + _shape(document, extra, gaps, depth + 1, seen)
        return "{" + fields + "}" + nullable
    fmt = schema.get("format")
    return f"{kind}{'(' + str(fmt) + ')' if fmt else ''}{nullable}"


def _signature(document, method, path, shared, operation, gaps):
    label = f"{method.upper()} {path}"
    found = []

    def media(described):
        return ",".join(f"{name}:{_shape(document, (value or {}).get('schema', {}), found)}"
                        for name, value in sorted((described.get("content") or {}).items()))

    parameters = {}
    for parameter in [*shared, *(operation.get("parameters") or [])]:
        parameter = _resolve(document, parameter, gaps)
        if isinstance(parameter, dict) and "name" in parameter:
            where = parameter.get("in", "?")
            shape = _shape(document, parameter.get("schema", {}), found)
            parameters[(where, parameter["name"])] = f"{where}.{parameter['name']}{'' if parameter.get('required') else '?'}:{shape}"
    parts = [label]
    if parameters:
        parts.append("params " + ",".join(v for _, v in sorted(parameters.items())))
    body = _resolve(document, operation.get("requestBody"), gaps)
    if isinstance(body, dict):
        parts.append("body " + media(body) + ("" if body.get("required") else "?"))
    responses = []
    for code, response in sorted((operation.get("responses") or {}).items(), key=lambda item: str(item[0])):
        response = _resolve(document, response, gaps)
        if isinstance(response, dict) and response.get("links"):
            # Links belong to responses (OpenAPI 3.x), not to operations.
            gaps.append(f"{label}: response links are not read")
        shapes = media(response) if isinstance(response, dict) else ""
        responses.append(f"{code}" + (f" {shapes}" if shapes else ""))
    if responses:
        parts.append("-> " + "; ".join(responses))
    gaps.extend(f"{label}: schemas nested deeper than {MAX_DEPTH} levels are not compared" if gap == DEEP else gap
                for gap in found)
    return " | ".join(parts)
