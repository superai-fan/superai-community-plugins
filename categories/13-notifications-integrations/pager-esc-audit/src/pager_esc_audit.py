"""Escalation Policy Gap & Single-Owner QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-pager-esc-audit"

DEFAULT_MAX_TOTAL_DELAY_MIN = 60
DEFAULT_MAX_TIER_GAP_MIN = 20
DEFAULT_MIN_UNIQUE_OWNERS = 2


def _normalize_policy(policy: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object.")
    pid = str(policy.get("id", "")).strip()
    if not pid:
        raise ValueError("policy must include a non-empty id.")
    raw_tiers = policy.get("tiers", [])
    if not isinstance(raw_tiers, list):
        raise ValueError(f"policy '{pid}' tiers must be a list.")
    tiers: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_tiers):
        if not isinstance(entry, dict):
            raise ValueError(f"policy '{pid}' tier {idx} must be an object.")
        level = int(entry.get("level", idx + 1))
        delay = int(entry.get("delay_minutes", 0))
        if delay < 0:
            raise ValueError(f"policy '{pid}' tier {level} delay_minutes cannot be negative.")
        raw_targets = entry.get("targets", [])
        if not isinstance(raw_targets, list):
            raise ValueError(f"policy '{pid}' tier {level} targets must be a list.")
        targets = [str(t).strip() for t in raw_targets if str(t).strip()]
        next_policy = str(entry.get("next_policy_id", "")).strip()
        tiers.append(
            {
                "level": level,
                "delay_minutes": delay,
                "targets": targets,
                "next_policy_id": next_policy,
            }
        )
    return {
        "id": pid,
        "name": str(policy.get("name", pid)).strip() or pid,
        "tiers": tiers,
        "num_loops": int(policy.get("num_loops", 0)),
        "ack_timeout_minutes": int(policy.get("ack_timeout_minutes", 15)),
        "max_escalation_window_minutes": policy.get("max_escalation_window_minutes"),
    }


def _policy_owners(policy: dict[str, Any]) -> list[str]:
    owners: list[str] = []
    for tier in policy["tiers"]:
        owners.extend(tier["targets"])
    return owners


def audit_escalation_policy(
    policy: dict[str, Any],
    max_total_delay_minutes: int = DEFAULT_MAX_TOTAL_DELAY_MIN,
    max_tier_gap_minutes: int = DEFAULT_MAX_TIER_GAP_MIN,
    min_unique_owners: int = DEFAULT_MIN_UNIQUE_OWNERS,
) -> dict[str, Any]:
    """Audit a single on-call escalation policy for gaps, delays, and single-owner risk."""
    if max_total_delay_minutes < 0 or max_tier_gap_minutes < 0 or min_unique_owners < 1:
        raise ValueError("Threshold parameters must be positive (or non-negative for delays).")
    norm = _normalize_policy(policy)
    tiers = norm["tiers"]
    findings: list[dict[str, str]] = []

    if not tiers:
        findings.append(
            {
                "severity": "critical",
                "code": "no_tiers",
                "detail": f"Policy '{norm['id']}' defines no escalation tiers.",
            }
        )
        return {
            "policy_id": norm["id"],
            "score": 0,
            "status": "critical",
            "unique_owners": [],
            "total_delay_minutes": 0,
            "findings": findings,
        }

    unique_owners = sorted(set(_policy_owners(norm)))
    if len(tiers) < 2 and not any(t["next_policy_id"] for t in tiers):
        findings.append(
            {
                "severity": "high",
                "code": "missing_backup_tier",
                "detail": f"Policy '{norm['id']}' has only one tier and no fallback policy.",
            }
        )
    if len(unique_owners) == 0:
        findings.append(
            {
                "severity": "critical",
                "code": "no_targets",
                "detail": f"Policy '{norm['id']}' has zero on-call targets across all tiers.",
            }
        )
    elif len(unique_owners) < min_unique_owners:
        findings.append(
            {
                "severity": "high",
                "code": "single_owner_spof",
                "detail": f"Policy '{norm['id']}' relies on only {len(unique_owners)} unique owner(s): {', '.join(unique_owners)}.",
            }
        )

    prev_delay: int | None = None
    window = norm["max_escalation_window_minutes"]
    seen_tier_targets: set[str] = set()
    for idx, tier in enumerate(tiers):
        if not tier["targets"] and not tier["next_policy_id"]:
            findings.append(
                {
                    "severity": "critical",
                    "code": "empty_tier",
                    "detail": f"Tier {tier['level']} has neither targets nor next_policy_id.",
                }
            )
        if prev_delay is not None:
            gap = tier["delay_minutes"] - prev_delay
            if gap < 0:
                findings.append(
                    {
                        "severity": "medium",
                        "code": "non_monotonic_delay",
                        "detail": f"Tier {tier['level']} delay ({tier['delay_minutes']}m) precedes previous tier ({prev_delay}m).",
                    }
                )
            elif gap > max_tier_gap_minutes:
                findings.append(
                    {
                        "severity": "medium",
                        "code": "excessive_tier_gap",
                        "detail": f"Gap between tier {idx} and tier {tier['level']} is {gap}m (limit {max_tier_gap_minutes}m).",
                    }
                )
        if window is not None and tier["delay_minutes"] > int(window):
            findings.append(
                {
                    "severity": "high",
                    "code": "unreachable_delay",
                    "detail": f"Tier {tier['level']} fires at {tier['delay_minutes']}m after max window {window}m.",
                }
            )
        if idx > 0 and tier["targets"] and all(t in seen_tier_targets for t in tier["targets"]):
            findings.append(
                {
                    "severity": "medium",
                    "code": "duplicate_only_backup",
                    "detail": f"Tier {tier['level']} repeats only owners already paged in earlier tiers.",
                }
            )
        seen_tier_targets.update(tier["targets"])
        prev_delay = tier["delay_minutes"]

    total_delay = max(t["delay_minutes"] for t in tiers)
    if total_delay > max_total_delay_minutes:
        findings.append(
            {
                "severity": "medium",
                "code": "long_total_escalation",
                "detail": f"Total escalation delay ({total_delay}m) exceeds {max_total_delay_minutes}m.",
            }
        )
    if norm["num_loops"] > 3:
        findings.append(
            {
                "severity": "low",
                "code": "excessive_repeat_loops",
                "detail": f"Policy repeats {norm['num_loops']} times; consider escalating to a manager tier.",
            }
        )

    penalties = {"critical": 40, "high": 20, "medium": 10, "low": 5}
    score = max(0, 100 - sum(penalties.get(f["severity"], 5) for f in findings))
    if any(f["severity"] == "critical" for f in findings):
        status = "critical"
    elif any(f["severity"] == "high" for f in findings):
        status = "at_risk"
    elif findings:
        status = "needs_tuning"
    else:
        status = "healthy"

    return {
        "policy_id": norm["id"],
        "score": score,
        "status": status,
        "tier_count": len(tiers),
        "unique_owners": unique_owners,
        "total_delay_minutes": total_delay,
        "findings": findings,
    }


def detect_escalation_cycles(policies: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect circular cross-policy escalation links and missing target policy IDs."""
    if not isinstance(policies, list) or not policies:
        raise ValueError("policies must be a non-empty list.")
    normalized: dict[str, dict[str, Any]] = {}
    for raw in policies:
        item = _normalize_policy(raw)
        if item["id"] in normalized:
            raise ValueError(f"Duplicate policy id: {item['id']}")
        normalized[item["id"]] = item

    graph: dict[str, list[str]] = {}
    dangling_refs: list[dict[str, str]] = []
    for pid, item in normalized.items():
        edges: list[str] = []
        for tier in item["tiers"]:
            nxt = tier["next_policy_id"]
            if not nxt:
                continue
            if nxt not in normalized:
                dangling_refs.append({"from_policy": pid, "missing_policy": nxt})
            else:
                edges.append(nxt)
        graph[pid] = edges

    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def _dfs(node: str) -> None:
        visiting.add(node)
        stack.append(node)
        for nxt in graph.get(node, []):
            if nxt in visiting:
                start_idx = stack.index(nxt)
                cycle = stack[start_idx:] + [nxt]
                canon = tuple(cycle)
                if canon not in seen_cycles:
                    seen_cycles.add(canon)
                    cycles.append(cycle)
            elif nxt not in visited:
                _dfs(nxt)
        stack.pop()
        visiting.remove(node)
        visited.add(node)

    for pid in sorted(normalized):
        if pid not in visited:
            _dfs(pid)

    return {
        "policy_count": len(normalized),
        "has_cycles": len(cycles) > 0,
        "cycles": cycles,
        "dangling_refs": dangling_refs,
    }


def score_bus_factor(
    policies: list[dict[str, Any]],
    concentration_threshold_pct: float = 50.0,
) -> dict[str, Any]:
    """Compute owner concentration and single-person bottleneck metrics."""
    if not isinstance(policies, list) or not policies:
        raise ValueError("policies must be a non-empty list.")
    if concentration_threshold_pct <= 0.0 or concentration_threshold_pct > 100.0:
        raise ValueError("concentration_threshold_pct must be in (0, 100].")

    owner_policies: dict[str, set[str]] = {}
    policy_owner_counts: dict[str, int] = {}
    total_mentions = 0
    mention_counter: Counter[str] = Counter()

    for raw in policies:
        item = _normalize_policy(raw)
        owners = set(_policy_owners(item))
        policy_owner_counts[item["id"]] = len(owners)
        for owner in owners:
            owner_policies.setdefault(owner, set()).add(item["id"])
            mention_counter[owner] += 1
            total_mentions += 1

    single_owner_policies = sorted(
        pid for pid, count in policy_owner_counts.items() if count <= 1
    )
    concentration_list: list[dict[str, Any]] = []
    bottlenecks: list[str] = []
    policy_total = len(policies)

    for owner, pids in sorted(
        owner_policies.items(), key=lambda kv: (-len(kv[1]), kv[0])
    ):
        share_pct = round((len(pids) / policy_total) * 100.0, 2)
        if share_pct >= concentration_threshold_pct and policy_total >= 1:
            bottlenecks.append(owner)
        concentration_list.append(
            {
                "owner": owner,
                "policy_count": len(pids),
                "policy_share_pct": share_pct,
                "policies": sorted(pids),
            }
        )

    bus_factor = 0 if not single_owner_policies and not owner_policies else (
        1 if single_owner_policies else min(policy_owner_counts.values())
    )
    return {
        "policy_count": policy_total,
        "unique_owner_count": len(owner_policies),
        "total_owner_assignments": total_mentions,
        "estimated_bus_factor": bus_factor,
        "single_owner_policies": single_owner_policies,
        "bottleneck_owners": bottlenecks,
        "owner_breakdown": concentration_list,
    }


def render_escalation_audit_md(
    policies: list[dict[str, Any]],
    title: str = "On-Call Escalation Audit",
    max_total_delay_minutes: int = DEFAULT_MAX_TOTAL_DELAY_MIN,
) -> dict[str, Any]:
    """Render a Markdown summary combining policy audits, cycles, and bus factor."""
    audits = [
        audit_escalation_policy(p, max_total_delay_minutes=max_total_delay_minutes)
        for p in policies
    ]
    cycle_info = detect_escalation_cycles(policies)
    bus_info = score_bus_factor(policies)

    avg_score = round(sum(a["score"] for a in audits) / len(audits), 2)
    lines = [
        f"# {title}",
        "",
        f"- **Policies Audited**: {len(audits)}",
        f"- **Average Score**: {avg_score}/100",
        f"- **Estimated Bus Factor**: {bus_info['estimated_bus_factor']}",
        f"- **Cycles Detected**: {len(cycle_info['cycles'])}",
        f"- **Dangling Policy Refs**: {len(cycle_info['dangling_refs'])}",
        "",
        "## Policy Scores",
        "",
        "| Policy | Status | Score | Tiers | Unique Owners | Max Delay (m) |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for item in audits:
        lines.append(
            f"| {item['policy_id']} | {item['status']} | {item['score']} | {item['tier_count']} | {len(item['unique_owners'])} | {item['total_delay_minutes']} |"
        )

    lines.extend(["", "## Bottleneck Owners", ""])
    if bus_info["bottleneck_owners"]:
        for owner in bus_info["bottleneck_owners"]:
            lines.append(f"- `{owner}` carries concentrated escalation load.")
    else:
        lines.append("- No single-owner concentration alerts.")

    if cycle_info["cycles"]:
        lines.extend(["", "## Circular Escalations", ""])
        for cycle in cycle_info["cycles"]:
            lines.append(f"- `{' -> '.join(cycle)}`")

    return {
        "title": title,
        "average_score": avg_score,
        "has_cycles": cycle_info["has_cycles"],
        "estimated_bus_factor": bus_info["estimated_bus_factor"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_escalation_policy",
        "description": "Audit a single escalation policy for empty tiers, missing backups, unreachable delays, and SPOF risk.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "max_total_delay_minutes": {"type": "integer", "default": 60},
                "max_tier_gap_minutes": {"type": "integer", "default": 20},
                "min_unique_owners": {"type": "integer", "default": 2},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "detect_escalation_cycles",
        "description": "Find circular cross-policy escalation links and dangling policy references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "score_bus_factor",
        "description": "Measure owner concentration and single-person bottlenecks across escalation policies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "concentration_threshold_pct": {"type": "number", "default": 50.0},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "render_escalation_audit_md",
        "description": "Compile escalation policy findings, cycle analysis, and bus-factor metrics into Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "On-Call Escalation Audit"},
                "max_total_delay_minutes": {"type": "integer", "default": 60},
            },
            "required": ["policies"],
        },
    },
]

TOOL_HANDLERS = {
    "audit_escalation_policy": audit_escalation_policy,
    "detect_escalation_cycles": detect_escalation_cycles,
    "score_bus_factor": score_bus_factor,
    "render_escalation_audit_md": render_escalation_audit_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Escalation Policy Gap & Single-Owner QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
