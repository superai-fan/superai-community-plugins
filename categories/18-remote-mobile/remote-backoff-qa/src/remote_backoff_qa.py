"""Remote retry backoff policy and multi-hop storm amplification auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-remote-backoff-qa"

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_retry_policies",
        "description": "Audit retry configs for jitter, idempotency, budgets, and excessive attempts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "max_allowed_retries": {"type": "integer"},
                "max_budget_pct": {"type": "number"},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "compute_chain_amplification",
        "description": "Compute multiplicative worst-case retry amplification across a call chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "array", "items": {"type": "object"}},
                "failure_rate": {"type": "number"},
            },
            "required": ["chain"],
        },
    },
    {
        "name": "recommend_retry_budget",
        "description": "Recommend safe retry caps, backoff parameters, and budget percentages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain_depth": {"type": "integer"},
                "target_amplification_cap": {"type": "number"},
                "base_backoff_ms": {"type": "integer"},
            },
            "required": ["chain_depth"],
        },
    },
    {
        "name": "render_retry_report_md",
        "description": "Generate a Markdown retry-policy audit and amplification summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policies"],
        },
    },
]


def audit_retry_policies(
    policies: list[dict[str, Any]],
    max_allowed_retries: int = 3,
    max_budget_pct: float = 20.0,
) -> dict[str, Any]:
    """Audit service retry configs for jitter, idempotency, budgets, and safe caps."""
    if not isinstance(policies, list) or max_allowed_retries < 0 or max_budget_pct <= 0:
        raise ValueError("Invalid audit parameters")

    findings: list[dict[str, str]] = []
    for idx, pol in enumerate(policies):
        if not isinstance(pol, dict) or not pol.get("service"):
            raise ValueError(f"policies[{idx}] must include service")
        svc = str(pol["service"]).strip()
        retries = int(pol.get("max_retries", 0))
        jitter = str(pol.get("jitter") or "none").strip().lower()
        base_ms = float(pol.get("base_backoff_ms", 0))
        cap_ms = float(pol.get("cap_backoff_ms", 0))
        methods = [str(m).upper() for m in (pol.get("methods") or ["GET"])]
        has_idem = bool(pol.get("idempotency_key", False))
        budget_pct = float(pol.get("retry_budget_pct", 0.0))
        cb = bool(pol.get("circuit_breaker", False))

        if retries > max_allowed_retries:
            findings.append({"service": svc, "code": "RTY-001", "severity": "high", "message": f"max_retries {retries} exceeds safe cap {max_allowed_retries}."})
        if retries > 0 and jitter == "none":
            findings.append({"service": svc, "code": "RTY-002", "severity": "high", "message": "Retries enabled without jitter risks synchronized storms."})
        if retries > 0 and any(m not in _SAFE_METHODS for m in methods) and not has_idem:
            findings.append({"service": svc, "code": "RTY-003", "severity": "critical", "message": "Non-idempotent method retried without idempotency_key."})
        if retries > 0 and budget_pct <= 0:
            findings.append({"service": svc, "code": "RTY-004", "severity": "warning", "message": "No retry_budget_pct cap configured."})
        elif budget_pct > max_budget_pct:
            findings.append({"service": svc, "code": "RTY-005", "severity": "warning", "message": f"retry_budget_pct {budget_pct:.1f}% exceeds {max_budget_pct:.1f}%."})
        if retries > 0 and base_ms <= 0:
            findings.append({"service": svc, "code": "RTY-006", "severity": "high", "message": "base_backoff_ms must be > 0 when retrying."})
        if cap_ms > 0 and cap_ms < base_ms:
            findings.append({"service": svc, "code": "RTY-007", "severity": "warning", "message": "cap_backoff_ms is smaller than base_backoff_ms."})
        if retries >= 2 and not cb:
            findings.append({"service": svc, "code": "RTY-008", "severity": "warning", "message": "Consider pairing multi-retry policy with a circuit breaker."})
        timeout_ms = float(pol.get("timeout_ms", 0))
        if retries > 0 and timeout_ms > 0 and base_ms > timeout_ms:
            findings.append({
                "service": svc,
                "code": "RTY-009",
                "severity": "warning",
                "message": f"base_backoff_ms ({base_ms:.0f}ms) exceeds per-call timeout_ms ({timeout_ms:.0f}ms).",
            })
        if jitter not in {"none", "full", "equal", "decorrelated"}:
            findings.append({
                "service": svc,
                "code": "RTY-010",
                "severity": "warning",
                "message": f"Unrecognized jitter strategy '{jitter}'; prefer full, equal, or decorrelated.",
            })

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "service_count": len(policies),
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def compute_chain_amplification(
    chain: list[dict[str, Any]],
    failure_rate: float = 0.25,
) -> dict[str, Any]:
    """Compute multiplicative worst-case and expected retry amplification across hops."""
    if not isinstance(chain, list) or not chain:
        raise ValueError("chain must be a non-empty list")
    if not (0.0 <= failure_rate <= 1.0):
        raise ValueError("failure_rate must be between 0.0 and 1.0")

    worst_mult = 1
    expected_mult = 1.0
    hops: list[dict[str, Any]] = []
    for idx, hop in enumerate(chain):
        if not isinstance(hop, dict) or not hop.get("service"):
            raise ValueError(f"chain[{idx}] must include service")
        r = max(0, int(hop.get("max_retries", 0)))
        hop_worst = 1 + r
        hop_exp = sum(failure_rate ** k for k in range(hop_worst))
        worst_mult *= hop_worst
        expected_mult *= hop_exp
        hops.append({
            "service": str(hop["service"]),
            "max_retries": r,
            "hop_worst_factor": hop_worst,
            "cumulative_worst_factor": worst_mult,
            "cumulative_expected_factor": round(expected_mult, 3),
        })

    risk = "critical" if worst_mult >= 27 else ("high" if worst_mult >= 12 else ("medium" if worst_mult >= 6 else "low"))
    return {
        "plugin_id": PLUGIN_ID,
        "hop_count": len(chain),
        "failure_rate": failure_rate,
        "worst_case_amplification": worst_mult,
        "expected_amplification": round(expected_mult, 3),
        "storm_risk": risk,
        "hops": hops,
    }


def recommend_retry_budget(
    chain_depth: int,
    target_amplification_cap: float = 8.0,
    base_backoff_ms: int = 200,
) -> dict[str, Any]:
    """Recommend safe per-hop retries and budget settings for a call chain."""
    if isinstance(chain_depth, bool) or not isinstance(chain_depth, int) or chain_depth < 1:
        raise ValueError("chain_depth must be a positive integer")
    if target_amplification_cap < 1.0 or base_backoff_ms < 1:
        raise ValueError("target_amplification_cap >= 1 and base_backoff_ms >= 1 required")

    max_factor_per_hop = target_amplification_cap ** (1.0 / chain_depth)
    safe_retries = max(0, int(math.floor(max_factor_per_hop - 1.0)))
    strategy = "retry_at_edge_only" if chain_depth >= 3 else "bounded_per_hop"
    return {
        "plugin_id": PLUGIN_ID,
        "chain_depth": chain_depth,
        "strategy": strategy,
        "recommended_max_retries_per_hop": safe_retries,
        "recommended_jitter": "full",
        "recommended_retry_budget_pct": 10.0 if chain_depth >= 2 else 15.0,
        "recommended_base_backoff_ms": base_backoff_ms,
        "recommended_cap_backoff_ms": base_backoff_ms * (2 ** max(3, safe_retries + 2)),
    }


def render_retry_report_md(policies: list[dict[str, Any]]) -> dict[str, Any]:
    """Render a Markdown retry-policy audit and storm-risk summary."""
    audit = audit_retry_policies(policies)
    chain = compute_chain_amplification(policies) if policies else {"worst_case_amplification": 1, "storm_risk": "low"}
    lines = [
        "# Remote Retry Backoff & Storm Audit",
        f"- **Status**: `{audit['status']}` | **Worst-case chain amplification**: `{chain['worst_case_amplification']}x` (`{chain['storm_risk']}`)",
        "",
        "| Service | Max Retries | Jitter | Budget % | Circuit Breaker |",
        "| --- | ---: | --- | ---: | :---: |",
    ]
    for p in policies:
        lines.append(
            f"| {p['service']} | {p.get('max_retries', 0)} | {p.get('jitter', 'none')} | "
            f"{p.get('retry_budget_pct', 0)} | {'yes' if p.get('circuit_breaker') else 'no'} |"
        )
    if audit["findings"]:
        lines.extend([
            "",
            "## Findings",
            "",
            "| Severity | Code | Service | Message |",
            "| --- | --- | --- | --- |",
        ])
        for f in audit["findings"]:
            lines.append(f"| {f['severity']} | {f['code']} | {f['service']} | {f['message']} |")
    return {
        "plugin_id": PLUGIN_ID,
        "status": audit["status"],
        "finding_count": len(audit["findings"]),
        "markdown_report": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-backoff-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_retry_policies":
        return audit_retry_policies(**args)
    if name == "compute_chain_amplification":
        return compute_chain_amplification(**args)
    if name == "recommend_retry_budget":
        return recommend_retry_budget(**args)
    if name == "render_retry_report_md":
        return render_retry_report_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Remote retry backoff and storm policy auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
