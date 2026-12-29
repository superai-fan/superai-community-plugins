"""RAG knowledge-base document staleness, expiry, deprecated-reference auditor, and refresh queue builder."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rag-doc-freshness"

DEFAULT_CATEGORY_TTL_DAYS = {
    "security": 90,
    "pricing": 60,
    "api": 120,
    "runbook": 120,
    "policy": 180,
    "architecture": 270,
    "general": 180,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_freshness",
        "description": "Audit knowledge-base documents by age, category TTL, expiry date, and deprecated terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string", "description": "ISO date YYYY-MM-DD."},
                "category_ttls": {"type": "object"},
                "deprecated_terms": {"type": "object", "description": "Optional {old_term: replacement_hint}."},
            },
            "required": ["docs", "as_of"],
        },
    },
    {
        "name": "build_refresh_queue",
        "description": "Prioritize stale and expired docs weighted by query traffic into a refresh/re-index queue.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "category_ttls": {"type": "object"},
                "deprecated_terms": {"type": "object"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["docs", "as_of"],
        },
    },
    {
        "name": "scan_deprecated_refs",
        "description": "Scan document bodies for deprecated product/API names and emit replacement guidance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "deprecated_terms": {"type": "object"},
            },
            "required": ["docs", "deprecated_terms"],
        },
    },
    {
        "name": "summarize_kb_health",
        "description": "Compute KB freshness health score, stale-traffic exposure, and per-category breakdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "category_ttls": {"type": "object"},
                "deprecated_terms": {"type": "object"},
            },
            "required": ["docs", "as_of"],
        },
    },
]


def _parse_date(val: str) -> date:
    return date.fromisoformat(str(val).strip()[:10])


def _find_deprecated(text: str, deprecated_terms: dict[str, str]) -> list[dict[str, str]]:
    hits = []
    for old, hint in deprecated_terms.items():
        pat = rf"\b{re.escape(str(old))}\b" if str(old).isascii() else re.escape(str(old))
        if re.search(pat, text, re.IGNORECASE):
            hits.append({"term": str(old), "replacement": str(hint)})
    return hits


def audit_freshness(
    docs: list[dict[str, Any]],
    as_of: str,
    category_ttls: dict[str, int] | None = None,
    deprecated_terms: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Classify documents by staleness, expiry dates, and deprecated references."""
    if not isinstance(docs, list) or not docs:
        raise ValueError("docs must be a non-empty list")
    ref_date = _parse_date(as_of)
    ttls = dict(DEFAULT_CATEGORY_TTL_DAYS)
    for k, v in (category_ttls or {}).items():
        ttls[str(k).lower()] = max(1, int(v))
    dep_map = deprecated_terms or {}

    results = []
    counts: Counter[str] = Counter()

    for idx, doc in enumerate(docs):
        did = str(doc.get("id", f"doc_{idx + 1}"))
        cat = str(doc.get("category", "general")).lower()
        ttl = int(doc.get("ttl_days", ttls.get(cat, ttls["general"])))
        updated = _parse_date(str(doc["updated_at"]))
        age_days = (ref_date - updated).days
        explicit_exp = doc.get("expires_at")
        is_explicit_expired = bool(explicit_exp and ref_date >= _parse_date(str(explicit_exp)))
        dep_hits = _find_deprecated(str(doc.get("text", "")), dep_map) if dep_map else []

        if is_explicit_expired or age_days > ttl * 1.5:
            status = "expired"
        elif age_days > ttl or dep_hits:
            status = "stale"
        elif age_days >= ttl * 0.75:
            status = "review_soon"
        else:
            status = "fresh"

        counts[status] += 1
        traffic = max(0, int(doc.get("monthly_queries", 0)))
        staleness_ratio = round(max(0.0, age_days / max(1, ttl)), 3)
        results.append(
            {
                "id": did,
                "title": str(doc.get("title", did)),
                "category": cat,
                "owner": str(doc.get("owner", "unassigned")),
                "age_days": age_days,
                "ttl_days": ttl,
                "staleness_ratio": staleness_ratio,
                "monthly_queries": traffic,
                "status": status,
                "explicit_expired": is_explicit_expired,
                "deprecated_hits": dep_hits,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "as_of": ref_date.isoformat(),
        "doc_count": len(results),
        "status_counts": dict(counts),
        "docs": results,
    }


def build_refresh_queue(
    docs: list[dict[str, Any]],
    as_of: str,
    category_ttls: dict[str, int] | None = None,
    deprecated_terms: dict[str, str] | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Rank stale, expired, and review-soon docs weighted by query traffic."""
    audited = audit_freshness(docs, as_of, category_ttls, deprecated_terms)
    status_weight = {"expired": 3.0, "stale": 2.0, "review_soon": 1.0, "fresh": 0.0}
    queue = []
    by_owner: dict[str, int] = defaultdict(int)

    for doc in audited["docs"]:
        if doc["status"] == "fresh":
            continue
        traffic_factor = 1.0 + math.log1p(doc["monthly_queries"])
        dep_bonus = 1.5 if doc["deprecated_hits"] else 0.0
        priority_score = round((status_weight[doc["status"]] + doc["staleness_ratio"] + dep_bonus) * traffic_factor, 3)
        queue.append(
            {
                "id": doc["id"],
                "title": doc["title"],
                "owner": doc["owner"],
                "category": doc["category"],
                "status": doc["status"],
                "age_days": doc["age_days"],
                "monthly_queries": doc["monthly_queries"],
                "priority_score": priority_score,
                "action": "archive_or_rewrite" if doc["status"] == "expired" else "review_and_reindex",
            }
        )
        by_owner[doc["owner"]] += 1

    queue.sort(key=lambda item: (-item["priority_score"], item["id"]))
    trimmed = queue[: max(1, limit)]
    return {
        "plugin_id": PLUGIN_ID,
        "as_of": audited["as_of"],
        "queue_count": len(trimmed),
        "total_needing_action": len(queue),
        "by_owner": dict(sorted(by_owner.items())),
        "queue": trimmed,
    }


def scan_deprecated_refs(docs: list[dict[str, Any]], deprecated_terms: dict[str, str]) -> dict[str, Any]:
    """Scan documents for deprecated terminology and list replacement hints."""
    if not isinstance(docs, list) or not isinstance(deprecated_terms, dict):
        raise ValueError("docs must be a list and deprecated_terms an object")
    findings = []
    for idx, doc in enumerate(docs):
        hits = _find_deprecated(str(doc.get("text", "")), deprecated_terms)
        if hits:
            findings.append({"id": str(doc.get("id", f"doc_{idx + 1}")), "title": str(doc.get("title", "")), "hits": hits})
    return {"plugin_id": PLUGIN_ID, "scanned_count": len(docs), "affected_doc_count": len(findings), "findings": findings}


def summarize_kb_health(
    docs: list[dict[str, Any]],
    as_of: str,
    category_ttls: dict[str, int] | None = None,
    deprecated_terms: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Summarize overall KB freshness score and stale-traffic exposure."""
    audited = audit_freshness(docs, as_of, category_ttls, deprecated_terms)
    total_traffic = sum(d["monthly_queries"] for d in audited["docs"])
    stale_traffic = sum(d["monthly_queries"] for d in audited["docs"] if d["status"] in {"stale", "expired"})
    exposure = round(stale_traffic / total_traffic, 4) if total_traffic > 0 else 0.0

    weights = {"fresh": 1.0, "review_soon": 0.75, "stale": 0.35, "expired": 0.0}
    health_score = round(100.0 * sum(weights[d["status"]] for d in audited["docs"]) / len(audited["docs"]), 2)
    by_cat: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for d in audited["docs"]:
        by_cat[d["category"]][d["status"]] += 1

    return {
        "plugin_id": PLUGIN_ID,
        "as_of": audited["as_of"],
        "doc_count": audited["doc_count"],
        "health_score": health_score,
        "total_monthly_queries": total_traffic,
        "stale_traffic_queries": stale_traffic,
        "stale_traffic_exposure": exposure,
        "status_counts": audited["status_counts"],
        "by_category": {cat: dict(st) for cat, st in sorted(by_cat.items())},
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_freshness":
        return audit_freshness(docs=args["docs"], as_of=args["as_of"], category_ttls=args.get("category_ttls"), deprecated_terms=args.get("deprecated_terms"))
    if name == "build_refresh_queue":
        return build_refresh_queue(
            docs=args["docs"],
            as_of=args["as_of"],
            category_ttls=args.get("category_ttls"),
            deprecated_terms=args.get("deprecated_terms"),
            limit=int(args.get("limit", 20)),
        )
    if name == "scan_deprecated_refs":
        return scan_deprecated_refs(docs=args["docs"], deprecated_terms=args["deprecated_terms"])
    if name == "summarize_kb_health":
        return summarize_kb_health(docs=args["docs"], as_of=args["as_of"], category_ttls=args.get("category_ttls"), deprecated_terms=args.get("deprecated_terms"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Knowledge-Base Staleness & Expiry Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
