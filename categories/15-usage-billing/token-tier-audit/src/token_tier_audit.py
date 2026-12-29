"""Model Downgrade & Prompt-Routing Savings (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-token-tier-audit"

DEFAULT_TIER_PRICING: dict[str, dict[str, float]] = {
    "flash": {"input_per_1m": 0.15, "output_per_1m": 0.60, "risk_factor": 0.12},
    "standard": {"input_per_1m": 1.25, "output_per_1m": 5.00, "risk_factor": 0.04},
    "flagship": {"input_per_1m": 5.00, "output_per_1m": 15.00, "risk_factor": 0.0},
}

DEFAULT_PROTECTED_TASKS = frozenset({"safety_review", "legal_analysis", "high_stakes_math"})


@dataclass(frozen=True)
class RequestLog:
    """Normalized LLM request metadata for routing audit."""

    request_id: str
    task_type: str
    current_tier: str
    complexity_score: float
    input_tokens: int
    output_tokens: int
    has_tool_calls: bool
    requires_strict_json: bool


def _require_non_negative_num(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_unit_interval(value: Any, field: str) -> float:
    num = _require_non_negative_num(value, field)
    if num > 1.0:
        raise ValueError(f"{field} must be between 0.0 and 1.0")
    return num


def _require_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _normalize_pricing(tier_pricing: dict[str, Any] | None) -> dict[str, dict[str, float]]:
    if tier_pricing is None:
        return {k: dict(v) for k, v in DEFAULT_TIER_PRICING.items()}
    if not isinstance(tier_pricing, dict) or not tier_pricing:
        raise ValueError("tier_pricing must be a non-empty object")
    required = ("flash", "standard", "flagship")
    normalized: dict[str, dict[str, float]] = {}
    for tier in required:
        if tier not in tier_pricing or not isinstance(tier_pricing[tier], dict):
            raise ValueError(f"tier_pricing must include object for tier '{tier}'")
        entry = tier_pricing[tier]
        normalized[tier] = {
            "input_per_1m": _require_non_negative_num(
                entry.get("input_per_1m", 0.0), f"tier_pricing.{tier}.input_per_1m"
            ),
            "output_per_1m": _require_non_negative_num(
                entry.get("output_per_1m", 0.0), f"tier_pricing.{tier}.output_per_1m"
            ),
            "risk_factor": _require_unit_interval(
                entry.get("risk_factor", DEFAULT_TIER_PRICING[tier]["risk_factor"]),
                f"tier_pricing.{tier}.risk_factor",
            ),
        }
    return normalized


def _parse_logs(raw_logs: Any) -> list[RequestLog]:
    if not isinstance(raw_logs, list) or not raw_logs:
        raise ValueError("logs must be a non-empty list")
    parsed: list[RequestLog] = []
    for idx, entry in enumerate(raw_logs):
        if not isinstance(entry, dict):
            raise ValueError(f"logs[{idx}] must be an object")
        req_id = str(entry.get("request_id", f"req-{idx}")).strip() or f"req-{idx}"
        task_type = str(entry.get("task_type", "general")).strip().lower() or "general"
        current_tier = str(entry.get("current_tier", "flagship")).strip().lower()
        if current_tier not in ("flash", "standard", "flagship"):
            raise ValueError(f"logs[{idx}].current_tier must be flash, standard, or flagship")
        score = _require_unit_interval(entry.get("complexity_score", 0.5), f"logs[{idx}].complexity_score")
        in_tok = _require_non_negative_int(entry.get("input_tokens", 0), f"logs[{idx}].input_tokens")
        out_tok = _require_non_negative_int(entry.get("output_tokens", 0), f"logs[{idx}].output_tokens")
        has_tools = bool(entry.get("has_tool_calls", False))
        strict_json = bool(entry.get("requires_strict_json", False))
        parsed.append(
            RequestLog(
                request_id=req_id,
                task_type=task_type,
                current_tier=current_tier,
                complexity_score=score,
                input_tokens=in_tok,
                output_tokens=out_tok,
                has_tool_calls=has_tools,
                requires_strict_json=strict_json,
            )
        )
    return parsed


def _cost_usd(log: RequestLog, tier: str, pricing: dict[str, dict[str, float]]) -> float:
    spec = pricing[tier]
    return (log.input_tokens / 1_000_000.0) * spec["input_per_1m"] + (
        log.output_tokens / 1_000_000.0
    ) * spec["output_per_1m"]


def _select_target_tier(
    log: RequestLog,
    flash_max: float,
    standard_max: float,
    protected_tasks: set[str],
) -> tuple[str, str]:
    if log.task_type in protected_tasks:
        return "flagship", "protected_task"
    effective_score = log.complexity_score
    if log.has_tool_calls:
        effective_score = min(1.0, effective_score + 0.12)
    if log.requires_strict_json:
        effective_score = min(1.0, effective_score + 0.08)
    if effective_score <= flash_max:
        return "flash", "low_complexity"
    if effective_score <= standard_max:
        return "standard", "medium_complexity"
    return "flagship", "high_complexity"


def _expected_risk(log: RequestLog, target_tier: str, pricing: dict[str, dict[str, float]]) -> float:
    if target_tier == log.current_tier or (log.current_tier == "standard" and target_tier == "flagship"):
        return 0.0
    if log.current_tier == "flash":
        return 0.0
    base = pricing[target_tier]["risk_factor"]
    multiplier = 0.4 + 0.9 * log.complexity_score
    if log.has_tool_calls:
        multiplier += 0.25
    if log.requires_strict_json:
        multiplier += 0.15
    return min(1.0, base * multiplier)


def audit_routing_opportunities(
    logs: list[dict[str, Any]],
    flash_max_complexity: float = 0.35,
    standard_max_complexity: float = 0.70,
    tier_pricing: dict[str, Any] | None = None,
    protected_tasks: list[str] | None = None,
    allow_upgrade: bool = False,
) -> dict[str, Any]:
    """Estimate savings from routing eligible requests to cheaper model tiers."""
    records = _parse_logs(logs)
    pricing = _normalize_pricing(tier_pricing)
    flash_max = _require_unit_interval(flash_max_complexity, "flash_max_complexity")
    standard_max = _require_unit_interval(standard_max_complexity, "standard_max_complexity")
    if flash_max > standard_max:
        raise ValueError("flash_max_complexity must be <= standard_max_complexity")
    protected = (
        {str(t).strip().lower() for t in protected_tasks if str(t).strip()}
        if protected_tasks is not None
        else set(DEFAULT_PROTECTED_TASKS)
    )
    tier_rank = {"flash": 0, "standard": 1, "flagship": 2}

    baseline_cost = 0.0
    routed_cost = 0.0
    tier_counts = {"flash": 0, "standard": 0, "flagship": 0}
    downgraded_count = 0
    decisions: list[dict[str, Any]] = []
    risk_sum = 0.0

    for log in records:
        base_c = _cost_usd(log, log.current_tier, pricing)
        candidate, reason = _select_target_tier(log, flash_max, standard_max, protected)
        if not allow_upgrade and tier_rank[candidate] > tier_rank[log.current_tier]:
            target_tier = log.current_tier
            reason = "kept_current_no_upgrade"
        else:
            target_tier = candidate
        routed_c = _cost_usd(log, target_tier, pricing)
        if tier_rank[target_tier] < tier_rank[log.current_tier]:
            downgraded_count += 1
        tier_counts[target_tier] += 1
        risk = _expected_risk(log, target_tier, pricing)
        risk_sum += risk
        baseline_cost += base_c
        routed_cost += routed_c
        decisions.append(
            {
                "request_id": log.request_id,
                "task_type": log.task_type,
                "current_tier": log.current_tier,
                "recommended_tier": target_tier,
                "reason": reason,
                "baseline_cost_usd": round(base_c, 6),
                "routed_cost_usd": round(routed_c, 6),
                "savings_usd": round(base_c - routed_c, 6),
                "estimated_risk": round(risk, 4),
            }
        )

    savings = baseline_cost - routed_cost
    savings_pct = round((savings / baseline_cost) * 100.0, 2) if baseline_cost > 0.0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "request_count": len(records),
        "downgraded_count": downgraded_count,
        "tier_distribution": tier_counts,
        "baseline_cost_usd": round(baseline_cost, 6),
        "routed_cost_usd": round(routed_cost, 6),
        "gross_savings_usd": round(savings, 6),
        "gross_savings_pct": savings_pct,
        "avg_quality_risk": round(risk_sum / len(records), 4),
        "decisions": decisions,
    }


def estimate_quality_risk_bounds(
    logs: list[dict[str, Any]],
    flash_max_complexity: float = 0.35,
    standard_max_complexity: float = 0.70,
    tier_pricing: dict[str, Any] | None = None,
    fallback_escalation_rate: float = 0.5,
) -> dict[str, Any]:
    """Compute optimistic, expected, and conservative savings net of fallback retries."""
    audit = audit_routing_opportunities(
        logs=logs,
        flash_max_complexity=flash_max_complexity,
        standard_max_complexity=standard_max_complexity,
        tier_pricing=tier_pricing,
    )
    records = _parse_logs(logs)
    pricing = _normalize_pricing(tier_pricing)
    esc_rate = _require_unit_interval(fallback_escalation_rate, "fallback_escalation_rate")

    expected_retry_cost = 0.0
    conservative_retry_cost = 0.0
    optimistic_retry_cost = 0.0
    high_risk_requests: list[str] = []

    for log, dec in zip(records, audit["decisions"]):
        risk = dec["estimated_risk"]
        if risk >= 0.08:
            high_risk_requests.append(log.request_id)
        escalation_cost = _cost_usd(log, log.current_tier, pricing)
        expected_retry_cost += risk * esc_rate * escalation_cost
        conservative_retry_cost += min(1.0, risk * 1.8) * min(1.0, esc_rate + 0.25) * escalation_cost
        optimistic_retry_cost += (risk * 0.4) * (esc_rate * 0.5) * escalation_cost

    gross = audit["gross_savings_usd"]
    base = audit["baseline_cost_usd"]

    def _band(retry: float) -> dict[str, float]:
        net = gross - retry
        pct = round((net / base) * 100.0, 2) if base > 0.0 else 0.0
        return {
            "retry_overhead_usd": round(retry, 6),
            "net_savings_usd": round(net, 6),
            "net_savings_pct": pct,
        }

    return {
        "plugin_id": PLUGIN_ID,
        "request_count": len(records),
        "gross_savings_usd": round(gross, 6),
        "avg_quality_risk": audit["avg_quality_risk"],
        "high_risk_count": len(high_risk_requests),
        "high_risk_request_ids": high_risk_requests,
        "bounds": {
            "optimistic": _band(optimistic_retry_cost),
            "expected": _band(expected_retry_cost),
            "conservative": _band(conservative_retry_cost),
        },
    }


def sweep_complexity_thresholds(
    logs: list[dict[str, Any]],
    candidate_pairs: list[list[float]] | None = None,
    max_avg_risk: float = 0.05,
    tier_pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sweep (flash_max, standard_max) pairs and select best savings within risk cap."""
    _parse_logs(logs)
    cap = _require_unit_interval(max_avg_risk, "max_avg_risk")
    if candidate_pairs is None:
        pairs = [[0.2, 0.5], [0.3, 0.6], [0.35, 0.7], [0.45, 0.75], [0.55, 0.85]]
    else:
        if not isinstance(candidate_pairs, list) or not candidate_pairs:
            raise ValueError("candidate_pairs must be a non-empty list")
        pairs = candidate_pairs

    evaluated: list[dict[str, Any]] = []
    for idx, pair in enumerate(pairs):
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"candidate_pairs[{idx}] must be a 2-element [flash_max, standard_max] list")
        f_max = _require_unit_interval(pair[0], f"candidate_pairs[{idx}][0]")
        s_max = _require_unit_interval(pair[1], f"candidate_pairs[{idx}][1]")
        if f_max > s_max:
            raise ValueError(f"candidate_pairs[{idx}] requires flash_max <= standard_max")
        audit = audit_routing_opportunities(
            logs=logs,
            flash_max_complexity=f_max,
            standard_max_complexity=s_max,
            tier_pricing=tier_pricing,
        )
        feasible = audit["avg_quality_risk"] <= cap
        evaluated.append(
            {
                "flash_max_complexity": f_max,
                "standard_max_complexity": s_max,
                "gross_savings_usd": audit["gross_savings_usd"],
                "gross_savings_pct": audit["gross_savings_pct"],
                "avg_quality_risk": audit["avg_quality_risk"],
                "downgraded_count": audit["downgraded_count"],
                "feasible": feasible,
            }
        )

    feasible_rows = [row for row in evaluated if row["feasible"]]
    feasible_rows.sort(key=lambda r: (-r["gross_savings_usd"], r["avg_quality_risk"]))
    recommended = feasible_rows[0] if feasible_rows else None
    return {
        "plugin_id": PLUGIN_ID,
        "max_avg_risk": cap,
        "candidates_tested": len(evaluated),
        "feasible_count": len(feasible_rows),
        "recommended": recommended,
        "results": evaluated,
    }


def breakdown_savings_by_task(
    logs: list[dict[str, Any]],
    flash_max_complexity: float = 0.35,
    standard_max_complexity: float = 0.70,
    tier_pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate baseline spend, routed savings, and average risk by task type."""
    audit = audit_routing_opportunities(
        logs=logs,
        flash_max_complexity=flash_max_complexity,
        standard_max_complexity=standard_max_complexity,
        tier_pricing=tier_pricing,
    )
    grouped: dict[str, dict[str, Any]] = {}
    for dec in audit["decisions"]:
        task = dec["task_type"]
        bucket = grouped.setdefault(
            task,
            {
                "task_type": task,
                "request_count": 0,
                "baseline_cost_usd": 0.0,
                "routed_cost_usd": 0.0,
                "savings_usd": 0.0,
                "risk_sum": 0.0,
                "tier_counts": {"flash": 0, "standard": 0, "flagship": 0},
            },
        )
        bucket["request_count"] += 1
        bucket["baseline_cost_usd"] += dec["baseline_cost_usd"]
        bucket["routed_cost_usd"] += dec["routed_cost_usd"]
        bucket["savings_usd"] += dec["savings_usd"]
        bucket["risk_sum"] += dec["estimated_risk"]
        bucket["tier_counts"][dec["recommended_tier"]] += 1

    rows: list[dict[str, Any]] = []
    for bucket in grouped.values():
        base = bucket["baseline_cost_usd"]
        sav = bucket["savings_usd"]
        rows.append(
            {
                "task_type": bucket["task_type"],
                "request_count": bucket["request_count"],
                "baseline_cost_usd": round(base, 6),
                "routed_cost_usd": round(bucket["routed_cost_usd"], 6),
                "savings_usd": round(sav, 6),
                "savings_pct": round((sav / base) * 100.0, 2) if base > 0.0 else 0.0,
                "avg_quality_risk": round(bucket["risk_sum"] / bucket["request_count"], 4),
                "tier_counts": bucket["tier_counts"],
            }
        )
    rows.sort(key=lambda r: (-r["savings_usd"], r["task_type"]))
    return {
        "plugin_id": PLUGIN_ID,
        "task_count": len(rows),
        "total_savings_usd": audit["gross_savings_usd"],
        "tasks": rows,
    }


_LOGS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "properties": {
            "request_id": {"type": "string"},
            "task_type": {"type": "string"},
            "current_tier": {"type": "string", "enum": ["flash", "standard", "flagship"]},
            "complexity_score": {"type": "number", "minimum": 0, "maximum": 1},
            "input_tokens": {"type": "integer", "minimum": 0},
            "output_tokens": {"type": "integer", "minimum": 0},
            "has_tool_calls": {"type": "boolean"},
            "requires_strict_json": {"type": "boolean"},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_routing_opportunities",
        "description": "Estimate token cost savings from routing simple requests to lower model tiers.",
        "inputSchema": {
            "type": "object",
            "required": ["logs"],
            "properties": {
                "logs": _LOGS_SCHEMA,
                "flash_max_complexity": {"type": "number", "default": 0.35},
                "standard_max_complexity": {"type": "number", "default": 0.70},
                "tier_pricing": {"type": "object"},
                "protected_tasks": {"type": "array", "items": {"type": "string"}},
                "allow_upgrade": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "estimate_quality_risk_bounds",
        "description": "Compute optimistic, expected, and conservative savings net of fallback retries.",
        "inputSchema": {
            "type": "object",
            "required": ["logs"],
            "properties": {
                "logs": _LOGS_SCHEMA,
                "flash_max_complexity": {"type": "number", "default": 0.35},
                "standard_max_complexity": {"type": "number", "default": 0.70},
                "tier_pricing": {"type": "object"},
                "fallback_escalation_rate": {"type": "number", "default": 0.5},
            },
        },
    },
    {
        "name": "sweep_complexity_thresholds",
        "description": "Sweep complexity threshold pairs to maximize savings under a quality-risk ceiling.",
        "inputSchema": {
            "type": "object",
            "required": ["logs"],
            "properties": {
                "logs": _LOGS_SCHEMA,
                "candidate_pairs": {"type": "array"},
                "max_avg_risk": {"type": "number", "default": 0.05},
                "tier_pricing": {"type": "object"},
            },
        },
    },
    {
        "name": "breakdown_savings_by_task",
        "description": "Aggregate baseline spend, savings, and downgrade risk grouped by task type.",
        "inputSchema": {
            "type": "object",
            "required": ["logs"],
            "properties": {
                "logs": _LOGS_SCHEMA,
                "flash_max_complexity": {"type": "number", "default": 0.35},
                "standard_max_complexity": {"type": "number", "default": 0.70},
                "tier_pricing": {"type": "object"},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the token tier audit functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_routing_opportunities":
        return audit_routing_opportunities(**args)
    if name == "estimate_quality_risk_bounds":
        return estimate_quality_risk_bounds(**args)
    if name == "sweep_complexity_thresholds":
        return sweep_complexity_thresholds(**args)
    if name == "breakdown_savings_by_task":
        return breakdown_savings_by_task(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Model Downgrade & Prompt-Routing Savings")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
