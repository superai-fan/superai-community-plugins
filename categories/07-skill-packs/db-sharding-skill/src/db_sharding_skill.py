"""Offline horizontal database sharding and partitioning design-review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-db-sharding-skill"

_VALID_STRATEGIES = {"hash", "range", "consistent_hash", "directory", "composite"}
_RESHARD_CHECKS = (
    "virtual_shards",
    "dual_write_supported",
    "online_backfill",
    "reconciliation_check",
    "routing_map_versioned",
    "rollback_plan",
    "idempotent_writes",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_shard_key",
        "description": "Evaluate shard-key cardinality, mutability, monotonicity, and query alignment.",
        "input_schema": {
            "type": "object",
            "properties": {
                "key_name": {"type": "string"},
                "cardinality": {"type": "integer"},
                "shard_count": {"type": "integer"},
                "strategy": {"type": "string"},
                "is_monotonic": {"type": "boolean"},
                "is_mutable": {"type": "boolean"},
                "nullable": {"type": "boolean"},
                "query_coverage_pct": {"type": "number"},
                "tenant_max_share_pct": {"type": "number"},
            },
            "required": ["key_name", "cardinality", "shard_count"],
        },
    },
    {
        "name": "detect_hot_shard_risk",
        "description": "Analyze shard load skew via max/avg ratio, top share, and Gini coefficient.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shards": {"type": "array", "items": {"type": "object"}},
                "warn_ratio": {"type": "number"},
                "block_ratio": {"type": "number"},
            },
            "required": ["shards"],
        },
    },
    {
        "name": "audit_cross_shard_queries",
        "description": "Audit query patterns for scatter-gather scans, cross-shard joins, and 2PC usage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "object"}},
                "max_scatter_qps_pct": {"type": "number"},
            },
            "required": ["queries"],
        },
    },
    {
        "name": "plan_resharding_readiness",
        "description": "Check operational readiness controls for online shard splits and migrations.",
        "input_schema": {
            "type": "object",
            "properties": {
                "controls": {"type": "object"},
                "current_shards": {"type": "integer"},
                "target_shards": {"type": "integer"},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "render_sharding_review",
        "description": "Render a Markdown horizontal sharding architecture design-review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "table_name": {"type": "string"},
                "shard_key": {"type": "object"},
                "hot_shards": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "object"}},
                "resharding_controls": {"type": "object"},
            },
            "required": ["table_name"],
        },
    },
]


def _gini(values: list[float]) -> float:
    n = len(values)
    total = sum(values)
    if n == 0 or total <= 0:
        return 0.0
    ordered = sorted(values)
    weighted = sum((idx + 1) * val for idx, val in enumerate(ordered))
    return round((2.0 * weighted) / (n * total) - (n + 1.0) / n, 4)


def _evaluate_shard_key(args: dict[str, Any]) -> dict[str, Any]:
    key_name = str(args.get("key_name", "")).strip()
    if not key_name:
        raise ValueError("key_name is required")
    cardinality = int(args.get("cardinality", 0))
    shard_count = int(args.get("shard_count", 0))
    if cardinality <= 0 or shard_count <= 0:
        raise ValueError("cardinality and shard_count must be positive")
    strategy = str(args.get("strategy", "hash")).strip().lower()
    is_monotonic = bool(args.get("is_monotonic", False))
    is_mutable = bool(args.get("is_mutable", False))
    nullable = bool(args.get("nullable", False))
    query_cov = float(args.get("query_coverage_pct", 100.0))
    tenant_share = float(args.get("tenant_max_share_pct", 0.0))

    if strategy not in _VALID_STRATEGIES:
        raise ValueError(f"strategy must be one of {sorted(_VALID_STRATEGIES)}")
    if not (0.0 <= query_cov <= 100.0) or not (0.0 <= tenant_share <= 100.0):
        raise ValueError("percentages must be in [0, 100]")

    blockers: list[str] = []
    warnings: list[str] = []
    ratio = round(cardinality / shard_count, 2)

    if cardinality < shard_count:
        blockers.append(f"Shard key '{key_name}' cardinality ({cardinality}) < shard_count ({shard_count}).")
    elif ratio < 10.0:
        warnings.append(f"Cardinality-to-shard ratio ({ratio}x) is below recommended 10x buffer.")
    if is_mutable:
        blockers.append(f"Shard key '{key_name}' is mutable; updating shard keys breaks routing integrity.")
    if nullable:
        blockers.append(f"Shard key '{key_name}' is nullable; null rows cluster on a single default shard.")
    if is_monotonic and strategy == "range":
        blockers.append(f"Monotonic key '{key_name}' with range sharding causes hot-tail write amplification.")
    if query_cov < 60.0:
        blockers.append(f"Only {query_cov}% of queries filter on '{key_name}', triggering frequent scatter-gather.")
    elif query_cov < 85.0:
        warnings.append(f"Query coverage ({query_cov}%) leaves notable cross-shard reads; consider secondary routing.")
    if tenant_share >= 30.0:
        blockers.append(f"Single key value accounts for {tenant_share}% of traffic; requires composite/salted key.")
    elif tenant_share >= 15.0:
        warnings.append(f"Top key value accounts for {tenant_share}% of traffic; monitor for noisy-neighbor skew.")

    score = 100 - len(blockers) * 25 - len(warnings) * 10
    score = max(0, score)
    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "key_name": key_name,
        "strategy": strategy,
        "status": status,
        "score": score,
        "cardinality_per_shard": ratio,
        "blockers": blockers,
        "warnings": warnings,
    }


def _detect_hot_shard_risk(args: dict[str, Any]) -> dict[str, Any]:
    shards = args.get("shards")
    if not isinstance(shards, list) or len(shards) < 2:
        raise ValueError("shards must contain at least 2 shard entries")
    warn_ratio = float(args.get("warn_ratio", 1.5))
    block_ratio = float(args.get("block_ratio", 2.5))
    if warn_ratio <= 1.0 or block_ratio < warn_ratio:
        raise ValueError("require 1.0 < warn_ratio <= block_ratio")

    loads: list[tuple[str, float]] = []
    for item in shards:
        if not isinstance(item, dict) or not item.get("id"):
            raise ValueError("each shard requires an id")
        val = float(item.get("load", -1))
        if val < 0:
            raise ValueError(f"load for shard '{item['id']}' must be non-negative")
        loads.append((str(item["id"]).strip(), val))

    vals = [v for _, v in loads]
    total = sum(vals)
    avg = total / len(vals)
    max_id, max_val = max(loads, key=lambda pair: pair[1])
    max_avg_ratio = round(max_val / avg, 3) if avg > 0 else 1.0
    top_share_pct = round((max_val / total) * 100.0, 2) if total > 0 else 0.0
    gini = _gini(vals)
    hot_ids = [sid for sid, v in loads if avg > 0 and (v / avg) >= warn_ratio]

    status = "READY"
    if max_avg_ratio >= block_ratio:
        status = "BLOCKED"
    elif max_avg_ratio >= warn_ratio or gini >= 0.25:
        status = "CONDITIONAL"

    return {
        "status": status,
        "shard_count": len(loads),
        "total_load": round(total, 2),
        "avg_load": round(avg, 2),
        "hottest_shard": max_id,
        "max_load": round(max_val, 2),
        "max_to_avg_ratio": max_avg_ratio,
        "top_shard_share_pct": top_share_pct,
        "gini_coefficient": gini,
        "hot_shards": hot_ids,
    }


def _audit_cross_shard_queries(args: dict[str, Any]) -> dict[str, Any]:
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    max_scatter_pct = float(args.get("max_scatter_qps_pct", 10.0))

    total_qps = 0.0
    scatter_qps = 0.0
    cross_join_qps = 0.0
    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for q in queries:
        if not isinstance(q, dict) or not q.get("name"):
            raise ValueError("each query requires a name")
        qname = str(q["name"]).strip()
        qps = float(q.get("qps", 0.0))
        if qps < 0:
            raise ValueError(f"qps for '{qname}' must be non-negative")
        includes_key = bool(q.get("includes_shard_key", False))
        cross_join = bool(q.get("cross_shard_join", False))
        dist_txn = bool(q.get("distributed_txn", False))
        total_qps += qps

        issues: list[str] = []
        if not includes_key:
            scatter_qps += qps
            issues.append("scatter_gather")
        if cross_join:
            cross_join_qps += qps
            issues.append("cross_shard_join")
            if qps >= 50:
                blockers.append(f"High-QPS query '{qname}' ({qps} qps) performs a cross-shard join.")
            else:
                warnings.append(f"Query '{qname}' performs a cross-shard join; consider co-location or denormalization.")
        if dist_txn:
            issues.append("distributed_transaction")
            blockers.append(f"Query '{qname}' relies on a distributed transaction; prefer saga/outbox pattern.")

        details.append({"name": qname, "qps": qps, "issues": issues})

    scatter_pct = round((scatter_qps / total_qps) * 100.0, 2) if total_qps > 0 else 0.0
    if scatter_pct > max_scatter_pct * 2:
        blockers.append(f"Scatter-gather share ({scatter_pct}%) far exceeds budget ({max_scatter_pct}%).")
    elif scatter_pct > max_scatter_pct:
        warnings.append(f"Scatter-gather share ({scatter_pct}%) exceeds target ({max_scatter_pct}%).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_qps": round(total_qps, 2),
        "scatter_gather_qps_pct": scatter_pct,
        "cross_join_qps": round(cross_join_qps, 2),
        "blockers": blockers,
        "warnings": warnings,
        "queries": details,
    }


def _plan_resharding_readiness(args: dict[str, Any]) -> dict[str, Any]:
    controls = args.get("controls")
    if not isinstance(controls, dict):
        raise ValueError("controls must be an object")
    cur_shards = int(args.get("current_shards", 1))
    tgt_shards = int(args.get("target_shards", max(cur_shards * 2, 2)))
    if cur_shards <= 0 or tgt_shards <= 0:
        raise ValueError("current_shards and target_shards must be positive")

    missing = [c for c in _RESHARD_CHECKS if not bool(controls.get(c, False))]
    readiness_pct = round(((len(_RESHARD_CHECKS) - len(missing)) / len(_RESHARD_CHECKS)) * 100.0, 1)
    power_of_two_clean = (tgt_shards % cur_shards == 0) if tgt_shards >= cur_shards else (cur_shards % tgt_shards == 0)

    blockers: list[str] = []
    warnings: list[str] = []
    for req in ("reconciliation_check", "rollback_plan", "dual_write_supported"):
        if req in missing:
            blockers.append(f"Missing critical resharding control: '{req}'.")
    for opt in missing:
        if opt not in ("reconciliation_check", "rollback_plan", "dual_write_supported"):
            warnings.append(f"Recommended resharding control absent: '{opt}'.")
    if not power_of_two_clean:
        warnings.append(f"Non-multiple resize ({cur_shards} -> {tgt_shards}) moves more keys unless consistent hashing is used.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "readiness_pct": readiness_pct,
        "current_shards": cur_shards,
        "target_shards": tgt_shards,
        "clean_multiple_resize": power_of_two_clean,
        "missing_controls": missing,
        "blockers": blockers,
        "warnings": warnings,
    }


def _render_sharding_review(args: dict[str, Any]) -> dict[str, Any]:
    table_name = str(args.get("table_name", "")).strip()
    if not table_name:
        raise ValueError("table_name is required")

    sections: list[str] = [f"# Database Sharding Review: {table_name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("shard_key"), dict):
        r = _evaluate_shard_key(args["shard_key"])
        statuses.append(r["status"])
        sections.extend([
            "## 1. Shard Key Evaluation",
            f"- Status: **{r['status']}** (key `{r['key_name']}`, strategy `{r['strategy']}`, score `{r['score']}/100`)",
        ])
        for b in r["blockers"]:
            sections.append(f"- Blocker: {b}")
        sections.append("")

    if args.get("hot_shards"):
        r = _detect_hot_shard_risk({"shards": args["hot_shards"]})
        statuses.append(r["status"])
        sections.extend([
            "## 2. Hot-Shard Skew Analysis",
            f"- Status: **{r['status']}** (max/avg `{r['max_to_avg_ratio']}x`, Gini `{r['gini_coefficient']}`, hottest `{r['hottest_shard']}`)",
            "",
        ])

    if args.get("queries"):
        r = _audit_cross_shard_queries({"queries": args["queries"]})
        statuses.append(r["status"])
        sections.extend([
            "## 3. Cross-Shard Query Audit",
            f"- Status: **{r['status']}** (scatter-gather `{r['scatter_gather_qps_pct']}%` of `{r['total_qps']}` QPS)",
            "",
        ])

    if isinstance(args.get("resharding_controls"), dict):
        r = _plan_resharding_readiness({"controls": args["resharding_controls"]})
        statuses.append(r["status"])
        sections.extend([
            "## 4. Resharding Readiness",
            f"- Status: **{r['status']}** (`{r['readiness_pct']}%` controls present)",
            "",
        ])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "table_name": table_name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "evaluate_shard_key": _evaluate_shard_key,
    "detect_hot_shard_risk": _detect_hot_shard_risk,
    "audit_cross_shard_queries": _audit_cross_shard_queries,
    "plan_resharding_readiness": _plan_resharding_readiness,
    "render_sharding_review": _render_sharding_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="db-sharding-skill")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
