"""Context and resource accounting (H05). Separate what is retrieved, delivered and measured.

* ``permanent``: instructions and MCP tool definitions a connected client keeps in context
  every session (estimated from the exact bytes AtipSpec installs or serves).
* ``retrieved``: context packets computed by the engine (``context.retrieved``).
* ``delivered``: text actually injected into the client through hooks (``context.delivered``).
* ``mcp``: calls made by the model to AtipSpec tools and the size of their answers.
* ``measured``: provider-reported tokens (Codex ``PostModelRequest``); never estimated.
* ``decisions``: recorded requests, resolutions and denials, with time from hook entry to a request or denial.
  A question that is shown again is the same one. Client-native prompts are outside this window.
* ``redundant``: requests, queries, retrievals and files read again with nothing changed.

Figures cover the retained event window; they are not billing data.
"""

from __future__ import annotations

import json

from .context import Budget
from .store import metrics_of


def permanent():
    from .integrations import INSTRUCTIONS
    from .mcp import definitions

    tools = json.dumps(list(definitions()), ensure_ascii=False)
    return {
        "instructions_tokens": Budget.estimate(INSTRUCTIONS),
        "mcp_definitions_tokens": Budget.estimate(tools),
        "total_tokens": Budget.estimate(INSTRUCTIONS) + Budget.estimate(tools),
        "confidence": "INFERRED",
    }


def accounting(db):
    totals = {
        "retrieved": {"count": 0, "estimated_tokens": 0, "cache_hits": 0},
        "delivered": {"count": 0, "estimated_tokens": 0},
        "mcp": {"calls": 0, "estimated_tokens": 0},
        "measured": {"reports": 0, "tokens": 0},
        "decisions": {"requests": 0, "resolved": 0, "denials": 0, "timed": 0, "mean_ms": None},
        "redundant": {"repeated_requests": 0, "loops": 0, "redundant_queries": 0, "unnecessary_retrievals": 0,
                      "repeated_indexing": 0},
        "budget_exceeded": 0,
    }
    elapsed, asked = 0, set()
    decisions = totals["decisions"]
    counts = {"approval.requested": "requests", "approval.resolved": "resolved", "action.denied": "denials"}
    for row in db.execute(
        """SELECT topic, metrics, task_id FROM events WHERE topic IN
        ('context.retrieved','context.delivered','mcp.called','usage.reported','task.updated','budget.exceeded',
         'loop.suspected','context.unnecessary','index.repeated','indexed','approval.requested','approval.resolved','approval.unanswered','action.denied')"""
    ):
        metrics, topic, redundant = metrics_of(row), row["topic"], totals["redundant"]
        if topic in ("context.retrieved", "context.delivered", "mcp.called"):
            side = totals["mcp" if topic == "mcp.called" else topic.partition(".")[2]]
            side["calls" if topic == "mcp.called" else "count"] += 1
            side["estimated_tokens"] += metrics.get("estimated_tokens") or 0
            totals["retrieved"]["cache_hits"] += topic == "context.retrieved" and bool(metrics.get("cache_hit"))
            redundant["redundant_queries"] += topic == "mcp.called" and bool(metrics.get("redundant"))
        elif topic == "usage.reported" and isinstance(metrics.get("tokens"), int):
            totals["measured"]["reports"] += 1
            totals["measured"]["tokens"] += metrics["tokens"]
            measured = totals["measured"]
            if all(type(metrics.get(k)) is int for k in ("cached_input_tokens", "uncached_input_tokens")):
                measured["cache_reports"] = measured.get("cache_reports", 0) + 1
                for field in ("cached_input_tokens", "uncached_input_tokens"):
                    measured[field] = measured.get(field, 0) + metrics[field]
        elif topic in ("approval.resolved", "approval.unanswered"):
            asked.discard(row["task_id"])
        elif topic == "approval.requested" and row["task_id"]:
            if row["task_id"] in asked:
                continue  # the same question, shown in the chat or asked again: nobody has answered it yet
            asked.add(row["task_id"])
        if topic in counts:
            decisions[counts[topic]] += 1
            if isinstance(metrics.get("decision_ms"), (float, int)):
                elapsed += metrics["decision_ms"]
                decisions["timed"] += 1
        redundant["loops"] += topic == "loop.suspected"
        redundant["unnecessary_retrievals"] += topic == "context.unnecessary"
        redundant["repeated_requests"] += topic == "task.updated" and bool(metrics.get("repeat"))
        redundant["repeated_indexing"] += metrics.get({"index.repeated": "files", "indexed": "rehashed_unchanged"}.get(topic)) or 0
        totals["budget_exceeded"] += topic == "budget.exceeded"
    if decisions["timed"]:
        decisions["mean_ms"] = round(elapsed / decisions["timed"], 3)
    retrieved = totals["retrieved"]["estimated_tokens"]
    totals["delivery_ratio"] = round(totals["delivered"]["estimated_tokens"] / retrieved, 3) if retrieved else None
    totals["permanent"] = permanent()
    totals["window"] = "retained events"
    return totals
