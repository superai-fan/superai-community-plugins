"""Offline search and ranking architecture review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-search-rank-skill"

_VALID_INTERLEAVING = {"team_draft", "probabilistic", "optimized", "ab_split"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_ranking_funnel",
        "description": "Audit Recall@K, Precision@K, funnel stage counts, and zero-result rate.",
        "input_schema": {
            "type": "object",
            "properties": {
                "recall_at_k": {"type": "number"},
                "min_recall": {"type": "number"},
                "precision_at_k": {"type": "number"},
                "zero_result_rate_pct": {"type": "number"},
                "max_zero_result_pct": {"type": "number"},
                "stages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["recall_at_k", "stages"],
        },
    },
    {
        "name": "audit_query_and_coldstart",
        "description": "Audit query rewriting guardrails and cold-start fallback/exploration policies.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rewrite_fallback_to_raw": {"type": "boolean"},
                "protects_exact_ids": {"type": "boolean"},
                "synonym_review_owner": {"type": "string"},
                "coldstart_default_prior": {"type": "boolean"},
                "exploration_budget_pct": {"type": "number"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_latency_budget",
        "description": "Compare search pipeline stage p95 latencies against end-to-end SLA budget.",
        "input_schema": {
            "type": "object",
            "properties": {
                "e2e_budget_ms": {"type": "number"},
                "stages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["e2e_budget_ms", "stages"],
        },
    },
    {
        "name": "evaluate_interleaving_readiness",
        "description": "Validate online interleaving / A/B ranking experiment hygiene and guardrails.",
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {"type": "string"},
                "bot_filtering": {"type": "boolean"},
                "guardrail_metrics": {"type": "array", "items": {"type": "string"}},
                "auto_rollback": {"type": "boolean"},
                "min_days": {"type": "integer"},
            },
            "required": ["method"],
        },
    },
    {
        "name": "render_search_rank_review",
        "description": "Render a Markdown search and ranking architecture review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system_name": {"type": "string"},
                "funnel": {"type": "object"},
                "query_coldstart": {"type": "object"},
                "latency": {"type": "object"},
                "experiment": {"type": "object"},
            },
            "required": ["system_name"],
        },
    },
]


def _audit_ranking_funnel(args: dict[str, Any]) -> dict[str, Any]:
    recall = float(args.get("recall_at_k", -1))
    min_recall = float(args.get("min_recall", 0.85))
    precision = float(args.get("precision_at_k", 0.0))
    zrr = float(args.get("zero_result_rate_pct", 0.0))
    max_zrr = float(args.get("max_zero_result_pct", 5.0))
    stages = args.get("stages")
    if not isinstance(stages, list) or not stages:
        raise ValueError("stages must be a non-empty list")
    if not (0.0 <= recall <= 1.0) or not (0.0 <= precision <= 1.0) or zrr < 0:
        raise ValueError("recall/precision must be in [0, 1] and zero_result_rate_pct >= 0")

    blockers: list[str] = []
    warnings: list[str] = []
    prev_cand: int | None = None
    ratios: list[dict[str, Any]] = []

    for st in stages:
        if not isinstance(st, dict) or not st.get("name"):
            raise ValueError("each stage requires a name")
        cname = str(st["name"]).strip()
        cand = int(st.get("candidates", 0))
        if cand <= 0:
            raise ValueError(f"candidates for stage '{cname}' must be positive")
        if prev_cand is not None:
            if cand > prev_cand:
                blockers.append(f"Stage '{cname}' candidate count ({cand}) exceeds previous stage ({prev_cand}).")
            ratios.append({"stage": cname, "candidates": cand, "retention_pct": round((cand / prev_cand) * 100.0, 1)})
        else:
            ratios.append({"stage": cname, "candidates": cand, "retention_pct": 100.0})
        prev_cand = cand

    if recall < min_recall:
        blockers.append(f"Recall@K ({recall}) is below required floor ({min_recall}).")
    if zrr > max_zrr:
        blockers.append(f"Zero-result rate ({zrr}%) exceeds ceiling ({max_zrr}%).")
    elif zrr > max_zrr * 0.7:
        warnings.append(f"Zero-result rate ({zrr}%) is approaching ceiling ({max_zrr}%).")
    if precision < 0.25:
        warnings.append(f"Low Precision@K ({precision}); review reranker features or labeling set.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "recall_at_k": recall,
        "precision_at_k": precision,
        "zero_result_rate_pct": zrr,
        "stage_retention": ratios,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_query_and_coldstart(args: dict[str, Any]) -> dict[str, Any]:
    raw_fallback = bool(args.get("rewrite_fallback_to_raw", False))
    protect_ids = bool(args.get("protects_exact_ids", False))
    syn_owner = str(args.get("synonym_review_owner", "")).strip()
    cs_prior = bool(args.get("coldstart_default_prior", False))
    exp_pct = float(args.get("exploration_budget_pct", 0.0))

    blockers: list[str] = []
    warnings: list[str] = []

    if not raw_fallback:
        blockers.append("Query rewriting lacks fallback to raw query when rewritten recall drops.")
    if not protect_ids:
        warnings.append("Guard exact-match IDs/SKUs from query rewriting or stemming.")
    if not syn_owner:
        warnings.append("Assign an owner team for synonym/stopword dictionary reviews.")
    if not cs_prior:
        blockers.append("Missing default prior/content fallback for cold-start items or users.")
    if exp_pct <= 0.0:
        warnings.append("Consider reserving 2-10% exploration slots to combat feedback starvation.")
    elif exp_pct > 25.0:
        warnings.append(f"Exploration budget ({exp_pct}%) is high; verify top-slot conversion impact.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "exploration_budget_pct": exp_pct,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_latency_budget(args: dict[str, Any]) -> dict[str, Any]:
    budget = float(args.get("e2e_budget_ms", 0))
    stages = args.get("stages")
    if budget <= 0 or not isinstance(stages, list) or not stages:
        raise ValueError("e2e_budget_ms must be positive and stages non-empty")

    total_ms = 0.0
    blockers: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    for st in stages:
        if not isinstance(st, dict) or not st.get("name"):
            raise ValueError("each stage requires a name")
        sname = str(st["name"]).strip()
        p95 = float(st.get("p95_ms", -1))
        if p95 < 0:
            raise ValueError(f"p95_ms for '{sname}' must be non-negative")
        has_to = bool(st.get("has_timeout", False))
        has_fb = bool(st.get("has_fallback", False))
        total_ms += p95
        issues: list[str] = []
        if not has_to:
            issues.append("missing_timeout")
            blockers.append(f"Stage '{sname}' lacks an explicit per-stage timeout.")
        if not has_fb:
            issues.append("missing_fallback")
            warnings.append(f"Stage '{sname}' lacks a graceful degradation fallback.")
        details.append({"name": sname, "p95_ms": p95, "share_pct": round((p95 / budget) * 100.0, 1), "issues": issues})

    if total_ms > budget:
        blockers.append(f"Sum of stage p95s ({round(total_ms, 1)}ms) exceeds E2E budget ({budget}ms).")
    elif total_ms > budget * 0.85:
        warnings.append(f"Sum of stage p95s ({round(total_ms, 1)}ms) leaves <15% headroom vs {budget}ms budget.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "e2e_budget_ms": budget,
        "total_stage_p95_ms": round(total_ms, 1),
        "headroom_ms": round(budget - total_ms, 1),
        "blockers": blockers,
        "warnings": warnings,
        "stages": details,
    }


def _evaluate_interleaving_readiness(args: dict[str, Any]) -> dict[str, Any]:
    method = str(args.get("method", "")).strip().lower()
    if method not in _VALID_INTERLEAVING:
        raise ValueError(f"method must be one of {sorted(_VALID_INTERLEAVING)}")
    bot_filter = bool(args.get("bot_filtering", False))
    guardrails = [str(g).strip() for g in args.get("guardrail_metrics", []) if str(g).strip()]
    rollback = bool(args.get("auto_rollback", False))
    min_days = int(args.get("min_days", 7))

    blockers: list[str] = []
    warnings: list[str] = []
    if not bot_filter:
        blockers.append("Bot/crawler traffic filtering must be enabled before scoring ranking experiments.")
    if len(guardrails) < 2:
        warnings.append("Include at least 2 guardrail metrics (e.g., latency_p95, zero_result_rate, error_rate).")
    if not rollback:
        warnings.append("Wire automatic rollback trigger when guardrail thresholds breach.")
    if min_days < 7:
        warnings.append(f"Experiment duration ({min_days}d) < 7d may introduce day-of-week bias.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "method": method,
        "guardrail_count": len(guardrails),
        "min_days": min_days,
        "blockers": blockers,
        "warnings": warnings,
    }


def _render_search_rank_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("system_name", "")).strip()
    if not name:
        raise ValueError("system_name is required")

    sections: list[str] = [f"# Search & Ranking Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("funnel"), dict):
        r = _audit_ranking_funnel(args["funnel"])
        statuses.append(r["status"])
        sections.extend(["## 1. Retrieval & Ranking Funnel", f"- Status: **{r['status']}** (Recall@K `{r['recall_at_k']}`, Precision@K `{r['precision_at_k']}`, ZRR `{r['zero_result_rate_pct']}%`)", ""])
    if isinstance(args.get("query_coldstart"), dict):
        r = _audit_query_and_coldstart(args["query_coldstart"])
        statuses.append(r["status"])
        sections.extend(["## 2. Query Rewriting & Cold Start", f"- Status: **{r['status']}** (exploration `{r['exploration_budget_pct']}%`)", ""])
    if isinstance(args.get("latency"), dict):
        r = _audit_latency_budget(args["latency"])
        statuses.append(r["status"])
        sections.extend(["## 3. Latency Budget", f"- Status: **{r['status']}** (`{r['total_stage_p95_ms']}ms` / `{r['e2e_budget_ms']}ms`)", ""])
    if isinstance(args.get("experiment"), dict):
        r = _evaluate_interleaving_readiness(args["experiment"])
        statuses.append(r["status"])
        sections.extend(["## 4. Interleaving / A/B Readiness", f"- Status: **{r['status']}** (method `{r['method']}`, guardrails `{r['guardrail_count']}`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "system_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_ranking_funnel": _audit_ranking_funnel,
    "audit_query_and_coldstart": _audit_query_and_coldstart,
    "audit_latency_budget": _audit_latency_budget,
    "evaluate_interleaving_readiness": _evaluate_interleaving_readiness,
    "render_search_rank_review": _render_search_rank_review,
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
    parser = argparse.ArgumentParser(prog="search-rank-skill")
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
