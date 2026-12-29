"""Unit/Integration/E2E Test Pyramid Auditor (test-pyramid-audit).

Pure Python 3.12 stdlib implementation providing:
- Tier classification (unit / integration / e2e) by explicit tag or path cues
- Pyramid shape detection (pyramid / hourglass / ice_cream_cone / diamond)
- Tier-aware slow-test detector
- Longest-Processing-Time-first (LPT) balanced CI sharding planner
"""

from __future__ import annotations

import argparse
import json
from typing import Any

PLUGIN_ID = "superai-test-pyramid-audit"

_TIER_THRESHOLDS = {
    "unit": 1.0,
    "integration": 10.0,
    "e2e": 45.0,
}

_IDEAL_RATIOS = {
    "unit": 70.0,
    "integration": 20.0,
    "e2e": 10.0,
}


def _classify_tier(item: dict[str, Any]) -> str:
    explicit = str(item.get("tier") or "").strip().lower()
    if explicit in {"unit", "integration", "e2e"}:
        return explicit
    path = f"{item.get('path', '')} {item.get('id', '')}".lower().replace("\\", "/")
    if any(tok in path for tok in ("e2e", "end_to_end", "playwright", "cypress", "acceptance", "browser")):
        return "e2e"
    if any(tok in path for tok in ("integration", "integ", "contract", "api_test", "db_test")):
        return "integration"
    return "unit"


def _normalize_tests(tests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(tests, list) or not tests:
        raise ValueError("'tests' must be a non-empty list of test objects.")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(tests):
        if not isinstance(raw, dict):
            raise ValueError(f"Test entry at index {idx} must be an object.")
        tid = str(raw.get("id") or raw.get("path") or f"test-{idx + 1}").strip()
        dur = float(raw.get("duration", 0.0) or 0.0)
        if dur < 0:
            raise ValueError(f"Test '{tid}' cannot have negative duration.")
        norm.append({"id": tid, "tier": _classify_tier(raw), "duration": dur})
    return norm


def analyze_test_pyramid(tests: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify tests into unit/integration/e2e tiers and score pyramid health."""
    norm = _normalize_tests(tests)
    counts = {"unit": 0, "integration": 0, "e2e": 0}
    durations = {"unit": 0.0, "integration": 0.0, "e2e": 0.0}

    for item in norm:
        tier = item["tier"]
        counts[tier] += 1
        durations[tier] += item["duration"]

    total = len(norm)
    ratios = {t: round((counts[t] / total) * 100.0, 1) for t in ("unit", "integration", "e2e")}
    total_dur = round(sum(durations.values()), 3)

    if ratios["e2e"] > ratios["unit"]:
        shape = "ice_cream_cone"
    elif ratios["integration"] > ratios["unit"] and ratios["integration"] > ratios["e2e"]:
        shape = "diamond"
    elif ratios["unit"] >= 45.0 and ratios["e2e"] >= 25.0 and ratios["integration"] < 15.0:
        shape = "hourglass"
    else:
        shape = "pyramid"

    deviation = sum(abs(ratios[t] - _IDEAL_RATIOS[t]) for t in ("unit", "integration", "e2e"))
    score = round(max(0.0, 100.0 - deviation * 0.65), 1)
    healthy = shape == "pyramid" and score >= 70.0

    return {
        "total_tests": total,
        "total_duration_seconds": total_dur,
        "counts": counts,
        "ratios_pct": ratios,
        "ideal_ratios_pct": _IDEAL_RATIOS,
        "durations_seconds": {k: round(v, 3) for k, v in durations.items()},
        "shape": shape,
        "balance_score": score,
        "healthy": healthy,
    }


def flag_slow_tests(
    tests: list[dict[str, Any]],
    unit_limit_s: float = 1.0,
    integration_limit_s: float = 10.0,
    e2e_limit_s: float = 45.0,
) -> dict[str, Any]:
    """Flag tests exceeding duration limits for their respective tier."""
    norm = _normalize_tests(tests)
    limits = {
        "unit": float(unit_limit_s),
        "integration": float(integration_limit_s),
        "e2e": float(e2e_limit_s),
    }
    slow: list[dict[str, Any]] = []
    for item in norm:
        limit = limits[item["tier"]]
        if item["duration"] > limit:
            slow.append(
                {
                    "id": item["id"],
                    "tier": item["tier"],
                    "duration": round(item["duration"], 3),
                    "limit": limit,
                    "overage_s": round(item["duration"] - limit, 3),
                }
            )
    slow.sort(key=lambda s: (-s["overage_s"], s["id"]))
    total_dur = sum(i["duration"] for i in norm)
    slow_dur = sum(s["duration"] for s in slow)
    return {
        "slow_count": len(slow),
        "slow_duration_seconds": round(slow_dur, 3),
        "slow_share_pct": round((slow_dur / total_dur) * 100.0, 1) if total_dur > 0 else 0.0,
        "slow_tests": slow,
    }


def plan_ci_shards(
    tests: list[dict[str, Any]],
    shard_count: int = 3,
) -> dict[str, Any]:
    """Partition tests across N CI shards using Longest-Processing-Time-first packing."""
    if shard_count < 1:
        raise ValueError("'shard_count' must be >= 1.")
    norm = _normalize_tests(tests)
    ordered = sorted(norm, key=lambda item: (-item["duration"], item["id"]))
    shards: list[dict[str, Any]] = [
        {"shard_index": i + 1, "total_duration": 0.0, "test_count": 0, "tests": []}
        for i in range(shard_count)
    ]

    for item in ordered:
        target = min(shards, key=lambda sh: (sh["total_duration"], sh["shard_index"]))
        target["tests"].append(item["id"])
        target["total_duration"] = round(target["total_duration"] + item["duration"], 3)
        target["test_count"] += 1

    totals = [sh["total_duration"] for sh in shards]
    makespan = max(totals) if totals else 0.0
    total_work = sum(totals)
    ideal = total_work / shard_count if shard_count else 0.0
    efficiency = round((ideal / makespan) * 100.0, 1) if makespan > 0 else 100.0

    return {
        "shard_count": shard_count,
        "total_duration_seconds": round(total_work, 3),
        "estimated_wall_seconds": round(makespan, 3),
        "speedup_factor": round(total_work / makespan, 2) if makespan > 0 else 1.0,
        "balance_efficiency_pct": efficiency,
        "shards": shards,
    }


def render_pyramid_report(
    tests: list[dict[str, Any]],
    shard_count: int = 3,
) -> dict[str, Any]:
    """Render a Markdown test-pyramid health, slow-test, and CI sharding report."""
    pyr = analyze_test_pyramid(tests)
    slow = flag_slow_tests(tests)
    shards = plan_ci_shards(tests, shard_count=shard_count)

    lines = [
        "## Test Pyramid Audit Report",
        "",
        f"- **Shape**: `{pyr['shape']}` | **Balance Score**: `{pyr['balance_score']}/100` (`{'HEALTHY' if pyr['healthy'] else 'NEEDS_ATTENTION'}`)",
        f"- **Ratios**: unit=`{pyr['ratios_pct']['unit']}%`, integration=`{pyr['ratios_pct']['integration']}%`, e2e=`{pyr['ratios_pct']['e2e']}%`",
        f"- **Slow Tests**: {slow['slow_count']} ({slow['slow_share_pct']}% of total duration)",
        f"- **CI Sharding ({shard_count}x)**: wall=`{shards['estimated_wall_seconds']}s` vs serial=`{shards['total_duration_seconds']}s` (speedup `{shards['speedup_factor']}x`)",
    ]
    if slow["slow_tests"]:
        lines.extend(["", "### Slow Test Offenders"])
        for item in slow["slow_tests"][:5]:
            lines.append(f"- `{item['id']}` ({item['tier']}): {item['duration']}s (limit {item['limit']}s)")

    return {
        "pyramid": pyr,
        "slow": slow,
        "sharding": shards,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_test_pyramid",
        "description": "Classify tests into unit/integration/e2e tiers and score pyramid balance.",
        "inputSchema": {
            "type": "object",
            "properties": {"tests": {"type": "array"}},
            "required": ["tests"],
        },
    },
    {
        "name": "flag_slow_tests",
        "description": "Detect tests exceeding tier-specific duration thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tests": {"type": "array"},
                "unit_limit_s": {"type": "number", "default": 1.0},
                "integration_limit_s": {"type": "number", "default": 10.0},
                "e2e_limit_s": {"type": "number", "default": 45.0},
            },
            "required": ["tests"],
        },
    },
    {
        "name": "plan_ci_shards",
        "description": "Partition tests across N CI shards using LPT duration balancing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tests": {"type": "array"},
                "shard_count": {"type": "integer", "default": 3},
            },
            "required": ["tests"],
        },
    },
    {
        "name": "render_pyramid_report",
        "description": "Render a Markdown test-pyramid health, slow-test, and CI sharding report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tests": {"type": "array"},
                "shard_count": {"type": "integer", "default": 3},
            },
            "required": ["tests"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "analyze_test_pyramid":
        return analyze_test_pyramid(tests=args["tests"])
    if name == "flag_slow_tests":
        return flag_slow_tests(
            tests=args["tests"],
            unit_limit_s=float(args.get("unit_limit_s", 1.0)),
            integration_limit_s=float(args.get("integration_limit_s", 10.0)),
            e2e_limit_s=float(args.get("e2e_limit_s", 45.0)),
        )
    if name == "plan_ci_shards":
        return plan_ci_shards(tests=args["tests"], shard_count=int(args.get("shard_count", 3)))
    if name == "render_pyramid_report":
        return render_pyramid_report(tests=args["tests"], shard_count=int(args.get("shard_count", 3)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Unit/Integration/E2E Test Pyramid Auditor MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
