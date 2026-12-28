"""Pinned-memory governance evaluator and unpin-budget reconciler."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-memory-pin-policy"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_pin_budget",
        "description": "Evaluate pinned memories against count, token, protected-ratio, and per-namespace caps.",
        "parameters": {
            "type": "object",
            "properties": {
                "pins": {"type": "array"},
                "context_window_tokens": {"type": "integer", "default": 8192},
                "max_pin_count": {"type": "integer", "default": 12},
                "max_pin_tokens": {"type": "integer", "default": 2048},
                "max_protected_ratio": {"type": "number", "default": 0.3},
                "namespace_caps": {"type": "object", "default": {}},
            },
            "required": ["pins"],
        },
    },
    {
        "name": "detect_stale_and_superseded",
        "description": "Detect expired, idle, superseded, or missing-rationale pinned memories.",
        "parameters": {
            "type": "object",
            "properties": {
                "pins": {"type": "array"},
                "now_ts": {"type": "integer", "default": 1766707200},
                "max_idle_days": {"type": "integer", "default": 30},
            },
            "required": ["pins"],
        },
    },
    {
        "name": "rank_unpin_candidates",
        "description": "Rank pinned entries for unpinning by retention value and cumulative tokens freed.",
        "parameters": {
            "type": "object",
            "properties": {
                "pins": {"type": "array"},
                "now_ts": {"type": "integer", "default": 1766707200},
                "max_idle_days": {"type": "integer", "default": 30},
            },
            "required": ["pins"],
        },
    },
    {
        "name": "reconcile_pin_set",
        "description": "Automatically produce a compliant pin set under hard count, token, and protected-ratio budgets.",
        "parameters": {
            "type": "object",
            "properties": {
                "pins": {"type": "array"},
                "context_window_tokens": {"type": "integer", "default": 8192},
                "max_pin_count": {"type": "integer", "default": 12},
                "max_pin_tokens": {"type": "integer", "default": 2048},
                "max_protected_ratio": {"type": "number", "default": 0.3},
                "now_ts": {"type": "integer", "default": 1766707200},
                "max_idle_days": {"type": "integer", "default": 30},
            },
            "required": ["pins"],
        },
    },
    {
        "name": "audit_pin_governance",
        "description": "Compute a 0-100 pin governance scorecard with stale rate, concentration, and remediation steps.",
        "parameters": {
            "type": "object",
            "properties": {
                "pins": {"type": "array"},
                "context_window_tokens": {"type": "integer", "default": 8192},
                "max_pin_count": {"type": "integer", "default": 12},
                "max_pin_tokens": {"type": "integer", "default": 2048},
                "max_protected_ratio": {"type": "number", "default": 0.3},
                "now_ts": {"type": "integer", "default": 1766707200},
                "max_idle_days": {"type": "integer", "default": 30},
            },
            "required": ["pins"],
        },
    },
]


def _normalize_pins(raw_pins: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_pins, list):
        raise ValueError("pins must be a list of pin objects")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(raw_pins):
        if not isinstance(raw, dict):
            raise ValueError(f"pins[{idx}] must be an object")
        pid = str(raw.get("id", f"pin_{idx}")).strip()
        if not pid or pid in seen:
            raise ValueError(f"invalid or duplicate pin id at index {idx}")
        seen.add(pid)
        tokens = int(raw.get("tokens", 100))
        if tokens < 0:
            raise ValueError(f"pins[{idx}].tokens must be >= 0")
        normalized.append({
            "id": pid,
            "namespace": str(raw.get("namespace", "default")).strip() or "default",
            "topic": str(raw.get("topic", "")).strip(),
            "version": int(raw.get("version", 1)),
            "tokens": tokens,
            "importance": max(0.0, min(1.0, float(raw.get("importance", 0.5)))),
            "hits_30d": max(0, int(raw.get("hits_30d", 0))),
            "idle_days": max(0, int(raw.get("idle_days", 0))),
            "expires_at": raw.get("expires_at"),
            "superseded_by": raw.get("superseded_by"),
            "system_locked": bool(raw.get("system_locked", False)),
            "rationale": str(raw.get("rationale", "")).strip(),
        })
    return normalized


def _detect_issues(pins: list[dict[str, Any]], now_ts: int, max_idle_days: int) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    topic_max_ver: dict[str, tuple[int, str]] = {}
    for p in pins:
        if p["topic"]:
            prev = topic_max_ver.get(p["topic"])
            if prev is None or p["version"] > prev[0]:
                topic_max_ver[p["topic"]] = (p["version"], p["id"])

    findings: list[dict[str, Any]] = []
    reasons_by_id: dict[str, list[str]] = defaultdict(list)
    for p in pins:
        exp = p["expires_at"]
        if exp is not None and int(exp) < now_ts:
            findings.append({"pin_id": p["id"], "type": "expired", "severity": "high", "detail": f"expired_at={exp} < now={now_ts}"})
            reasons_by_id[p["id"]].append("expired")
        if p["superseded_by"]:
            findings.append({"pin_id": p["id"], "type": "superseded_explicit", "severity": "high", "detail": f"superseded by '{p['superseded_by']}'"})
            reasons_by_id[p["id"]].append("superseded")
        elif p["topic"] and p["topic"] in topic_max_ver and p["version"] < topic_max_ver[p["topic"]][0]:
            newer_id = topic_max_ver[p["topic"]][1]
            findings.append({"pin_id": p["id"], "type": "superseded_version", "severity": "high", "detail": f"topic '{p['topic']}' v{p['version']} replaced by '{newer_id}'"})
            reasons_by_id[p["id"]].append("superseded")
        if p["idle_days"] > max_idle_days and not p["system_locked"]:
            findings.append({"pin_id": p["id"], "type": "idle_stale", "severity": "medium", "detail": f"idle {p['idle_days']}d > {max_idle_days}d"})
            reasons_by_id[p["id"]].append("idle_stale")
        if not p["rationale"]:
            findings.append({"pin_id": p["id"], "type": "missing_rationale", "severity": "low", "detail": "no pin rationale documented"})
            reasons_by_id[p["id"]].append("missing_rationale")
    return findings, reasons_by_id


def _retention_score(pin: dict[str, Any], reasons: list[str], max_idle_days: int) -> float:
    if pin["system_locked"]:
        return 999.0
    imp = pin["importance"] * 45.0
    hits = min(25.0, pin["hits_30d"] * 2.5)
    fresh = max(0.0, 20.0 * (1.0 - min(1.0, pin["idle_days"] / float(max(1, max_idle_days * 2)))))
    efficiency = max(0.0, 10.0 * (1.0 - min(1.0, pin["tokens"] / 1000.0)))
    penalty = 0.0
    if "expired" in reasons:
        penalty += 55.0
    if "superseded" in reasons:
        penalty += 50.0
    if "idle_stale" in reasons:
        penalty += 20.0
    return round(imp + hits + fresh + efficiency - penalty, 2)


def _evaluate_budget_core(
    pins: list[dict[str, Any]],
    ctx_window: int,
    max_count: int,
    max_tokens: int,
    max_ratio: float,
    ns_caps: dict[str, Any],
) -> dict[str, Any]:
    if ctx_window <= 0:
        raise ValueError("context_window_tokens must be positive")
    total_tokens = sum(p["tokens"] for p in pins)
    ratio = round(total_tokens / float(ctx_window), 4)
    ns_counts = Counter(p["namespace"] for p in pins)
    violations: list[dict[str, Any]] = []
    if len(pins) > max_count:
        violations.append({"rule": "max_pin_count", "actual": len(pins), "limit": max_count})
    if total_tokens > max_tokens:
        violations.append({"rule": "max_pin_tokens", "actual": total_tokens, "limit": max_tokens})
    if ratio > max_ratio:
        violations.append({"rule": "max_protected_ratio", "actual": ratio, "limit": max_ratio})
    for ns_name, cap in ns_caps.items():
        if ns_counts.get(ns_name, 0) > int(cap):
            violations.append({"rule": "namespace_cap", "namespace": ns_name, "actual": ns_counts[ns_name], "limit": int(cap)})
    return {
        "compliant": len(violations) == 0,
        "pin_count": len(pins),
        "total_pin_tokens": total_tokens,
        "context_window_tokens": ctx_window,
        "protected_context_ratio": ratio,
        "namespace_counts": dict(sorted(ns_counts.items())),
        "violations": violations,
    }


def _tool_evaluate_pin_budget(args: dict[str, Any]) -> dict[str, Any]:
    pins = _normalize_pins(args.get("pins"))
    return _evaluate_budget_core(
        pins,
        ctx_window=int(args.get("context_window_tokens", 8192)),
        max_count=int(args.get("max_pin_count", 12)),
        max_tokens=int(args.get("max_pin_tokens", 2048)),
        max_ratio=float(args.get("max_protected_ratio", 0.3)),
        ns_caps=dict(args.get("namespace_caps", {})),
    )


def _tool_detect_stale_and_superseded(args: dict[str, Any]) -> dict[str, Any]:
    pins = _normalize_pins(args.get("pins"))
    now_ts = int(args.get("now_ts", 1766707200))
    max_idle = int(args.get("max_idle_days", 30))
    findings, reasons = _detect_issues(pins, now_ts, max_idle)
    flagged_stale = [pid for pid, rlist in reasons.items() if any(r in ("expired", "superseded", "idle_stale") for r in rlist)]
    return {
        "pin_count": len(pins),
        "flagged_stale_count": len(flagged_stale),
        "finding_count": len(findings),
        "findings": findings,
    }


def _tool_rank_unpin_candidates(args: dict[str, Any]) -> dict[str, Any]:
    pins = _normalize_pins(args.get("pins"))
    now_ts = int(args.get("now_ts", 1766707200))
    max_idle = int(args.get("max_idle_days", 30))
    _, reasons_by_id = _detect_issues(pins, now_ts, max_idle)

    rows = []
    for p in pins:
        rlist = reasons_by_id.get(p["id"], [])
        score = _retention_score(p, rlist, max_idle)
        rows.append({
            "pin_id": p["id"],
            "namespace": p["namespace"],
            "tokens": p["tokens"],
            "system_locked": p["system_locked"],
            "retention_score": score,
            "flags": rlist,
        })
    rows.sort(key=lambda r: (1 if r["system_locked"] else 0, r["retention_score"], -r["tokens"], r["pin_id"]))
    cum = 0
    for r in rows:
        if not r["system_locked"]:
            cum += r["tokens"]
        r["cumulative_tokens_freed"] = cum
    return {"candidate_count": len(rows), "candidates": rows}


def _tool_reconcile_pin_set(args: dict[str, Any]) -> dict[str, Any]:
    pins = _normalize_pins(args.get("pins"))
    ctx_window = int(args.get("context_window_tokens", 8192))
    max_count = int(args.get("max_pin_count", 12))
    max_tokens = int(args.get("max_pin_tokens", 2048))
    max_ratio = float(args.get("max_protected_ratio", 0.3))
    now_ts = int(args.get("now_ts", 1766707200))
    max_idle = int(args.get("max_idle_days", 30))

    effective_tok_cap = min(max_tokens, int(ctx_window * max_ratio))
    _, reasons_by_id = _detect_issues(pins, now_ts, max_idle)

    locked = [p for p in pins if p["system_locked"]]
    optional = [p for p in pins if not p["system_locked"]]
    kept: list[dict[str, Any]] = list(locked)
    unpinned: list[dict[str, Any]] = []

    used_tokens = sum(p["tokens"] for p in kept)
    # Drop expired/superseded optional pins immediately, then rank remaining highest retention first.
    candidates = []
    for p in optional:
        rlist = reasons_by_id.get(p["id"], [])
        if "expired" in rlist or "superseded" in rlist:
            unpinned.append({"pin_id": p["id"], "tokens": p["tokens"], "reason": "stale_or_superseded"})
        else:
            candidates.append((_retention_score(p, rlist, max_idle), p))

    candidates.sort(key=lambda item: (-item[0], item[1]["tokens"], item[1]["id"]))
    for score, p in candidates:
        if len(kept) + 1 <= max_count and used_tokens + p["tokens"] <= effective_tok_cap:
            kept.append(p)
            used_tokens += p["tokens"]
        else:
            unpinned.append({"pin_id": p["id"], "tokens": p["tokens"], "reason": f"budget_trim(score={score})"})

    post = _evaluate_budget_core(kept, ctx_window, max_count, max_tokens, max_ratio, {})
    return {
        "effective_token_cap": effective_tok_cap,
        "kept_count": len(kept),
        "unpinned_count": len(unpinned),
        "tokens_freed": sum(u["tokens"] for u in unpinned),
        "kept_ids": [p["id"] for p in kept],
        "unpinned": unpinned,
        "post_budget_status": post,
    }


def _tool_audit_pin_governance(args: dict[str, Any]) -> dict[str, Any]:
    pins = _normalize_pins(args.get("pins"))
    ctx_window = int(args.get("context_window_tokens", 8192))
    max_count = int(args.get("max_pin_count", 12))
    max_tokens = int(args.get("max_pin_tokens", 2048))
    max_ratio = float(args.get("max_protected_ratio", 0.3))
    now_ts = int(args.get("now_ts", 1766707200))
    max_idle = int(args.get("max_idle_days", 30))

    budget = _evaluate_budget_core(pins, ctx_window, max_count, max_tokens, max_ratio, {})
    findings, reasons = _detect_issues(pins, now_ts, max_idle)
    stale_count = sum(1 for rlist in reasons.values() if any(r in ("expired", "superseded", "idle_stale") for r in rlist))
    missing_rat = sum(1 for rlist in reasons.values() if "missing_rationale" in rlist)
    stale_rate = round(stale_count / float(len(pins)), 4) if pins else 0.0

    penalty = len(budget["violations"]) * 20 + int(stale_rate * 40) + min(15, missing_rat * 3)
    score = max(0, 100 - penalty)
    actions = []
    if budget["violations"]:
        actions.append("Run reconcile_pin_set to satisfy count/token/ratio limits.")
    if stale_count:
        actions.append(f"Unpin or refresh {stale_count} stale/superseded item(s).")
    if missing_rat:
        actions.append(f"Document rationale for {missing_rat} pinned item(s).")
    return {
        "governance_score": score,
        "compliant": budget["compliant"],
        "protected_context_ratio": budget["protected_context_ratio"],
        "stale_rate": stale_rate,
        "missing_rationale_count": missing_rat,
        "violation_count": len(budget["violations"]),
        "finding_count": len(findings),
        "recommended_actions": actions,
    }


_HANDLERS = {
    "evaluate_pin_budget": _tool_evaluate_pin_budget,
    "detect_stale_and_superseded": _tool_detect_stale_and_superseded,
    "rank_unpin_candidates": _tool_rank_unpin_candidates,
    "reconcile_pin_set": _tool_reconcile_pin_set,
    "audit_pin_governance": _tool_audit_pin_governance,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Memory Pin Governance Policy CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
