"""Pure-stdlib volatile memory fact freshness and TTL auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

PLUGIN_ID = "superai-fact-expiry-audit"

_DEFAULT_TTLS: dict[str, int] = {
    "ephemeral": 7,
    "versioned": 90,
    "policy": 180,
    "stable": 730,
}

_EPHEMERAL_RE = re.compile(r"\b(today|tomorrow|tonight|this week|currently|right now|temp|temporary|status|outage|incident|meeting|weather|draft)\b|今天|明天|本周|临时|当前状态|故障|会议", re.IGNORECASE)
_VERSIONED_RE = re.compile(r"\b(v\d+\.\d+|\d+\.\d+\.\d+|version|release|latest|beta|sdk|api|model|price|pricing|quota|limit)\b|版本|发布|价格|配额|限制", re.IGNORECASE)
_POLICY_RE = re.compile(r"\b(policy|rule|guideline|sla|slo|compliance|retention|process|workflow|standard|approval)\b|策略|规则|规范|流程|合规|审批", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_volatility",
        "description": "Classify facts into ephemeral, versioned, policy, or stable volatility tiers with default TTL days.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "ttl_overrides": {"type": "object"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "audit_freshness",
        "description": "Audit fact records against TTLs and compute overall freshness score and status breakdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "warn_days": {"type": "integer"},
                "ttl_overrides": {"type": "object"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "build_renewal_queue",
        "description": "Generate a prioritized renewal queue for expired and expiring-soon facts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "warn_days": {"type": "integer"},
                "limit": {"type": "integer"},
                "ttl_overrides": {"type": "object"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "forecast_expiries",
        "description": "Forecast upcoming fact expirations over the next N days.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "horizon_days": {"type": "integer"},
                "bucket_days": {"type": "integer"},
                "ttl_overrides": {"type": "object"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "apply_renewals",
        "description": "Renew selected fact IDs at as_of and compute updated expiry dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facts": {"type": "array", "items": {"type": "object"}},
                "renew_ids": {"type": "array", "items": {"type": "string"}},
                "as_of": {"type": "string"},
                "ttl_overrides": {"type": "object"},
            },
            "required": ["facts", "renew_ids"],
        },
    },
]


def _parse_date(value: Any, fallback: date | None = None) -> date:
    if value is None or value == "":
        return fallback if fallback is not None else date.today()
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return fallback if fallback is not None else date.today()
        if len(raw) >= 10 and "T" not in raw and " " not in raw:
            return date.fromisoformat(raw[:10])
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        return datetime.fromisoformat(raw).date()
    raise ValueError(f"Invalid date value: {value!r}")


def _infer_class(text: str, explicit_class: str | None) -> str:
    if explicit_class and explicit_class.lower() in _DEFAULT_TTLS:
        return explicit_class.lower()
    if _EPHEMERAL_RE.search(text):
        return "ephemeral"
    if _VERSIONED_RE.search(text):
        return "versioned"
    if _POLICY_RE.search(text):
        return "policy"
    return "stable"


def _ttl_map(overrides: dict[str, Any] | None) -> dict[str, int]:
    merged = dict(_DEFAULT_TTLS)
    if overrides:
        if not isinstance(overrides, dict):
            raise ValueError("ttl_overrides must be an object")
        for k, v in overrides.items():
            ck = str(k).strip().lower()
            if ck in merged:
                merged[ck] = max(1, int(v))
    return merged


def _evaluate_fact(raw: dict[str, Any], idx: int, as_of: date, warn_days: int, ttls: dict[str, int]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Fact at index {idx} must be an object")
    fid = str(raw.get("id", f"fact-{idx + 1}")).strip()
    if not fid:
        raise ValueError(f"Fact at index {idx} has empty id")
    text = str(raw.get("text", raw.get("value", "")) or "")
    v_class = _infer_class(text, raw.get("volatility"))
    ttl_days = max(1, int(raw.get("ttl_days", ttls[v_class])))
    updated_raw = raw.get("updated_at") or raw.get("last_verified") or raw.get("timestamp")
    updated = _parse_date(updated_raw, fallback=as_of)
    expires_on = _parse_date(raw.get("expires_at"), fallback=(updated + timedelta(days=ttl_days)))
    age_days = max(0, (as_of - updated).days)
    days_remaining = (expires_on - as_of).days
    importance = max(0.0, min(1.0, float(raw.get("importance", 0.5))))
    refs = max(0, int(raw.get("dependents", raw.get("refs", 0))))

    if days_remaining < 0:
        status = "expired"
    elif days_remaining <= warn_days:
        status = "expiring_soon"
    else:
        status = "fresh"

    return {
        "id": fid,
        "volatility": v_class,
        "ttl_days": ttl_days,
        "updated_at": updated.isoformat(),
        "expires_at": expires_on.isoformat(),
        "age_days": age_days,
        "days_remaining": days_remaining,
        "status": status,
        "importance": importance,
        "dependents": refs,
        "preview": text[:100],
    }


def classify_volatility(
    facts: list[dict[str, Any]],
    ttl_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify facts into volatility tiers with matched default TTLs."""
    if not isinstance(facts, list):
        raise ValueError("facts must be a list")
    ttls = _ttl_map(ttl_overrides)
    items = []
    counts: Counter[str] = Counter()
    for idx, raw in enumerate(facts):
        text = str(raw.get("text", raw.get("value", "")) or "")
        vc = _infer_class(text, raw.get("volatility"))
        ttl = max(1, int(raw.get("ttl_days", ttls[vc])))
        counts[vc] += 1
        items.append({"id": str(raw.get("id", f"fact-{idx + 1}")), "volatility": vc, "ttl_days": ttl})
    return {
        "total_facts": len(items),
        "ttl_policy_days": ttls,
        "counts_by_class": {k: counts.get(k, 0) for k in ("ephemeral", "versioned", "policy", "stable")},
        "classified": items,
    }


def audit_freshness(
    facts: list[dict[str, Any]],
    as_of: str | None = None,
    warn_days: int = 14,
    ttl_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit facts for expiration and compute overall freshness score (0-100)."""
    if not isinstance(facts, list):
        raise ValueError("facts must be a list")
    if warn_days < 0:
        raise ValueError("warn_days must be non-negative")
    today = _parse_date(as_of)
    ttls = _ttl_map(ttl_overrides)
    rows = [_evaluate_fact(raw, idx, today, warn_days, ttls) for idx, raw in enumerate(facts)]
    status_counts = Counter(r["status"] for r in rows)
    class_counts = Counter(r["volatility"] for r in rows)
    n = len(rows)
    if n == 0:
        score = 100.0
    else:
        weighted = status_counts.get("fresh", 0) * 1.0 + status_counts.get("expiring_soon", 0) * 0.55
        score = round((weighted / n) * 100.0, 2)
    return {
        "as_of": today.isoformat(),
        "total_facts": n,
        "warn_days": warn_days,
        "freshness_score": score,
        "status_counts": {k: status_counts.get(k, 0) for k in ("fresh", "expiring_soon", "expired")},
        "class_counts": {k: class_counts.get(k, 0) for k in ("ephemeral", "versioned", "policy", "stable")},
        "facts": rows,
    }


def build_renewal_queue(
    facts: list[dict[str, Any]],
    as_of: str | None = None,
    warn_days: int = 14,
    limit: int = 20,
    ttl_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Prioritize expired and expiring-soon facts for renewal review."""
    audited = audit_freshness(facts, as_of=as_of, warn_days=warn_days, ttl_overrides=ttl_overrides)
    candidates = [f for f in audited["facts"] if f["status"] in ("expired", "expiring_soon")]
    queue = []
    for f in candidates:
        overdue = max(0, -f["days_remaining"])
        urgency = (2.0 if f["status"] == "expired" else 1.0) + overdue * 0.05 + f["importance"] * 1.5 + f["dependents"] * 0.2
        queue.append({**f, "urgency_score": round(urgency, 3)})
    queue.sort(key=lambda r: (-r["urgency_score"], r["days_remaining"], r["id"]))
    trimmed = queue[: max(1, int(limit))]
    for pos, item in enumerate(trimmed, start=1):
        item["priority_rank"] = pos
    return {
        "as_of": audited["as_of"],
        "total_needing_review": len(queue),
        "returned": len(trimmed),
        "queue": trimmed,
    }


def forecast_expiries(
    facts: list[dict[str, Any]],
    as_of: str | None = None,
    horizon_days: int = 90,
    bucket_days: int = 30,
    ttl_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Forecast upcoming fact expirations in day buckets."""
    if horizon_days < 1 or bucket_days < 1:
        raise ValueError("horizon_days and bucket_days must be positive")
    audited = audit_freshness(facts, as_of=as_of, warn_days=0, ttl_overrides=ttl_overrides)
    already_expired = sum(1 for f in audited["facts"] if f["days_remaining"] < 0)
    buckets = []
    start = 0
    while start < horizon_days:
        end = min(horizon_days, start + bucket_days)
        ids = [
            f["id"] for f in audited["facts"]
            if start <= f["days_remaining"] < end
        ]
        buckets.append({
            "window": f"day_{start}_to_{end}",
            "count": len(ids),
            "fact_ids": ids,
        })
        start = end
    return {
        "as_of": audited["as_of"],
        "horizon_days": horizon_days,
        "already_expired": already_expired,
        "total_upcoming": sum(b["count"] for b in buckets),
        "buckets": buckets,
    }


def apply_renewals(
    facts: list[dict[str, Any]],
    renew_ids: list[str],
    as_of: str | None = None,
    ttl_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mark selected facts renewed at as_of and compute new expiry dates."""
    if not isinstance(renew_ids, list):
        raise ValueError("renew_ids must be a list")
    today = _parse_date(as_of)
    ttls = _ttl_map(ttl_overrides)
    targets = {str(x).strip() for x in renew_ids if str(x).strip()}
    updated = []
    renewed_count = 0
    for idx, raw in enumerate(facts):
        fid = str(raw.get("id", f"fact-{idx + 1}")).strip()
        copy = dict(raw)
        if fid in targets:
            text = str(copy.get("text", copy.get("value", "")) or "")
            vc = _infer_class(text, copy.get("volatility"))
            ttl = max(1, int(copy.get("ttl_days", ttls[vc])))
            copy["updated_at"] = today.isoformat()
            copy["expires_at"] = (today + timedelta(days=ttl)).isoformat()
            renewed_count += 1
        updated.append(copy)
    return {
        "as_of": today.isoformat(),
        "renewed_count": renewed_count,
        "facts": updated,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "classify_volatility":
            result = classify_volatility(args["facts"], ttl_overrides=args.get("ttl_overrides"))
        elif tool_name == "audit_freshness":
            result = audit_freshness(
                args["facts"],
                as_of=args.get("as_of"),
                warn_days=int(args.get("warn_days", 14)),
                ttl_overrides=args.get("ttl_overrides"),
            )
        elif tool_name == "build_renewal_queue":
            result = build_renewal_queue(
                args["facts"],
                as_of=args.get("as_of"),
                warn_days=int(args.get("warn_days", 14)),
                limit=int(args.get("limit", 20)),
                ttl_overrides=args.get("ttl_overrides"),
            )
        elif tool_name == "forecast_expiries":
            result = forecast_expiries(
                args["facts"],
                as_of=args.get("as_of"),
                horizon_days=int(args.get("horizon_days", 90)),
                bucket_days=int(args.get("bucket_days", 30)),
                ttl_overrides=args.get("ttl_overrides"),
            )
        elif tool_name == "apply_renewals":
            result = apply_renewals(
                args["facts"],
                args["renew_ids"],
                as_of=args.get("as_of"),
                ttl_overrides=args.get("ttl_overrides"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Volatile memory fact expiry auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
