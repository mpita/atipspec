"""Small MCP stdio tools surface. No shell, sampling, configuration writes or approvals."""

from __future__ import annotations

import json
import shlex

from .. import __version__
from ..errors import AtipSpecError
from .effects import MCP_EFFECTS
from .service import execute
from .workspace import Workspace, decode, require

TOOLS = {
    "status": ("Read workspace coverage, conflicts and counts", [], {}),
    "search": (
        "Search the current knowledge and code graphs",
        ["query"],
        {"query": str, "limit": int, "history": bool},
    ),
    "graph": (
        "Trace dependencies or impact",
        ["start"],
        {"start": str, "depth": int, "direction": str, "limit": int, "relation": str},
    ),
    "context": (
        "Build a budgeted task context",
        ["goal"],
        {
            "goal": str,
            "depth": int,
            "budget": int,
            "refs": list,
            "independent": bool,
            "restart": bool,
            "history": bool,
            "goal_changed": bool,
        },
    ),
    "task": (
        "Assess an action without executing it",
        ["goal"],
        {"goal": str, "action": str, "files": list, "factors": list, "budget": int, "role": str},
    ),
    "begin": (
        "Record the baseline and scope of a client edit",
        ["goal", "files"],
        {"goal": str, "files": list, "factors": list, "budget": int, "client": str, "session": str, "criteria": list},
    ),
    "finish": ("Check an edit against its baseline and write local evidence", ["key"], {"key": str, "reports": list, "unchecked": bool, "checked": str, "evidence": list}),
    "resume": (
        "Resume an open task by ID or a checkpoint SHA-256 in this client; approvals are not transferred",
        ["key"],
        {"key": str, "client": str, "session": str},
    ),
    "tasks": ("List tracked tasks", [], {"status": str, "limit": int}),
    "show": ("Inspect one task", ["key"], {"key": str}),
    "agents": ("List observed sessions", [], {}),
    "review": ("Review pending decisions and issues", [], {}),
    "checkpoint": ("Pause a task and record a checkpoint", ["key"], {"key": str, "pending": list}),
    "evidence": ("Check the integrity of a verification record", ["key"], {"key": str}),
}
TYPES = {str: "string", int: "integer", bool: "boolean", list: "array"}
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MOST = 40  # entries of one list of the code map: the command line has them all


def definitions():
    for name, (description, required, fields) in TOOLS.items():
        properties = {
            k: {"type": TYPES[t], **({"items": {"type": "string"}} if t is list else {})} for k, t in fields.items()
        }
        effect = MCP_EFFECTS[name]
        yield {
            "name": name,
            "description": description,
            # Declared effect (MCP tool annotations). "state" writes only AtipSpec's own records.
            "annotations": {
                "readOnlyHint": effect == "read",
                "destructiveHint": False,
                "idempotentHint": effect == "read",
                "openWorldHint": False,
            },
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        }


def _cut(record, key, most, command):
    if len(record.get(key, ())) > most:
        record[key + "_more"], record[key] = record.get(key + "_more", 0) + len(record[key]) - most, record[key][:most]
        record["all"] = command


def _whole(command, target, args):
    """The command line that prints whole what was cut, asked the same way."""
    flags = [f"--{key} {shlex.quote(str(args[key]))}" for key in ("depth", "limit", "relation") if key in args]
    flags += ["--history"] if args.get("history") else []
    return " ".join(["atipspec", command, shlex.quote(target), *flags, "--json"])


def _bounded(result, args):
    """``search`` and ``graph`` over MCP: long lists are cut, counted, and say which command gives them whole."""
    if isinstance(result, list):
        defined = [hit for hit in result if "used_by" in hit]
        for hit in defined:  # one budget for all of them
            _cut(hit, "used_by", MOST // len(defined), _whole("search", args["query"], args))
    else:
        for key in ("users", "could_use", "tests", "tests_through", "symbols", "criteria", "decisions"):
            _cut(result, key, MOST, _whole("impact", args["start"], args))
    return result


def call(root, name, args):
    require(isinstance(name, str) and name in TOOLS and isinstance(args, dict), "Unknown tool or invalid input")
    _, required, fields = TOOLS[name]
    require(set(required) <= args.keys() <= fields.keys(), "Unexpected or missing tool argument")
    for key, value in args.items():
        require(
            type(value) is fields[key] and (not isinstance(value, list) or all(isinstance(s, str) for s in value)),
            f"Invalid {key}",
        )
    if name == "finish":
        require(
            all(p.startswith(".atipspec/tmp/") and p.endswith(".xml") for p in args.get("reports", [])),
            "MCP reports must be XML files under .atipspec/tmp/",
        )
    if "client" in args:
        require(args["client"] in ("claude", "codex"), "Unknown client. Use claude or codex, or leave client out")
    result = execute(Workspace.load(root), name, origin="mcp", **args)
    return _bounded(result, args) if name in ("search", "graph") else result


def serve(root, source, sink):
    initialized = False
    for line in source:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            request = decode(line)
            require(request.get("jsonrpc") == "2.0" and isinstance(request.get("method"), str), "Invalid request")
            if "id" not in request:
                continue
            response["id"] = request["id"]
            method, params = request["method"], request.get("params", {})
            require(isinstance(params, dict), "Expected parameters object")
            if method == "initialize":
                version = params.get("protocolVersion")
                response["result"] = {
                    "protocolVersion": version if version in VERSIONS else VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "atipspec", "version": __version__},
                }
                initialized = True
            elif method == "ping":
                response["result"] = {}
            elif not initialized:
                response["error"] = {"code": -32002, "message": "Initialize first"}
            elif method == "tools/list":
                response["result"] = {"tools": list(definitions())}
            elif method == "tools/call":
                try:
                    data = call(root, params.get("name"), params.get("arguments", {}))
                    content, error = json.dumps(data, ensure_ascii=False), False
                except (AtipSpecError, OSError, TypeError, ValueError) as exc:
                    content, error = str(exc), True
                response["result"] = {"content": [{"type": "text", "text": content}], "isError": error}
            else:
                response["error"] = {"code": -32601, "message": "Method not found"}
        except json.JSONDecodeError:
            response["error"] = {"code": -32700, "message": "Parse error"}
        except (ValueError, AtipSpecError, RecursionError):
            response["error"] = {"code": -32600, "message": "Invalid request"}
        print(json.dumps(response, ensure_ascii=False), file=sink, flush=True)
