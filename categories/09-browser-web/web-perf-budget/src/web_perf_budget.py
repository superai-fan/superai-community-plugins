"""Pure-stdlib frontend Core Web Vitals and asset budget gate."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-web-perf-budget"

# Thresholds: (good_max, needs_improvement_max, weight, unit, advice)
_CWV_SPECS: dict[str, dict[str, tuple[float, float, float, str, str]]] = {
    "mobile": {
        "lcp_ms": (2500.0, 4000.0, 0.30, "ms", "Preload hero image, optimize server TTFB, and remove render-blocking CSS/JS."),
        "inp_ms": (200.0, 500.0, 0.25, "ms", "Break up long main-thread tasks, defer heavy handlers, and reduce hydration cost."),
        "cls": (0.10, 0.25, 0.20, "score", "Reserve explicit width/height for images/embeds and avoid late dynamic banner inserts."),
        "ttfb_ms": (800.0, 1800.0, 0.10, "ms", "Add edge CDN caching, optimize origin queries, and reuse TLS connections."),
        "fcp_ms": (1800.0, 3000.0, 0.10, "ms", "Inline critical CSS and defer non-essential scripts to speed first paint."),
        "tbt_ms": (200.0, 600.0, 0.05, "ms", "Code-split large JavaScript bundles and eliminate unused third-party scripts."),
    },
    "desktop": {
        "lcp_ms": (2000.0, 3500.0, 0.30, "ms", "Preload hero assets and serve properly sized AVIF/WebP imagery."),
        "inp_ms": (150.0, 400.0, 0.25, "ms", "Yield to the main thread during expensive event callbacks."),
        "cls": (0.10, 0.25, 0.20, "score", "Set explicit media dimensions and stabilize webfont metrics."),
        "ttfb_ms": (600.0, 1400.0, 0.10, "ms", "Improve origin response latency or enable shared CDN caching."),
        "fcp_ms": (1400.0, 2500.0, 0.10, "ms", "Reduce render-blocking resources in the document head."),
        "tbt_ms": (150.0, 450.0, 0.05, "ms", "Trim unused JavaScript and optimize bundle execution."),
    },
}

_BUDGET_PRESETS: dict[str, dict[str, int]] = {
    "docs": {
        "document_bytes": 40_000,
        "script_bytes": 120_000,
        "stylesheet_bytes": 50_000,
        "image_bytes": 250_000,
        "font_bytes": 100_000,
        "third_party_bytes": 60_000,
        "total_bytes": 560_000,
        "total_requests": 35,
    },
    "marketing": {
        "document_bytes": 60_000,
        "script_bytes": 220_000,
        "stylesheet_bytes": 80_000,
        "image_bytes": 600_000,
        "font_bytes": 140_000,
        "third_party_bytes": 180_000,
        "total_bytes": 1_100_000,
        "total_requests": 50,
    },
    "webapp": {
        "document_bytes": 50_000,
        "script_bytes": 350_000,
        "stylesheet_bytes": 100_000,
        "image_bytes": 400_000,
        "font_bytes": 150_000,
        "third_party_bytes": 200_000,
        "total_bytes": 1_050_000,
        "total_requests": 60,
    },
    "ecommerce": {
        "document_bytes": 75_000,
        "script_bytes": 320_000,
        "stylesheet_bytes": 110_000,
        "image_bytes": 850_000,
        "font_bytes": 160_000,
        "third_party_bytes": 260_000,
        "total_bytes": 1_515_000,
        "total_requests": 75,
    },
}

_ASSET_ADVICE: dict[str, str] = {
    "script_bytes": "Split routes, tree-shake dependencies, and defer non-critical JavaScript.",
    "image_bytes": "Compress hero/list images to AVIF/WebP and add responsive srcset sizes.",
    "stylesheet_bytes": "Purge unused CSS and extract only critical above-the-fold styles.",
    "font_bytes": "Subset webfont glyphs, ship WOFF2, and cap font weights loaded.",
    "third_party_bytes": "Audit and remove low-ROI trackers or lazy-load third-party widgets.",
    "document_bytes": "Enable Brotli compression and trim serialized hydration payloads.",
    "total_bytes": "Reduce overall payload by shrinking the largest resource categories.",
    "total_requests": "Bundle small assets, use icon sprites, and eliminate redundant requests.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_cwv",
        "description": "Evaluate Core Web Vitals (LCP, INP, CLS, TTFB, FCP, TBT) against mobile or desktop thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "object"},
                "device": {"type": "string", "enum": ["mobile", "desktop"]},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "check_asset_budget",
        "description": "Validate frontend asset bytes and request counts against a preset or custom budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assets": {"type": "object"},
                "preset": {"type": "string", "enum": ["docs", "marketing", "webapp", "ecommerce"]},
                "budget": {"type": "object"},
                "warn_pct": {"type": "number"},
            },
            "required": ["assets"],
        },
    },
    {
        "name": "evaluate_perf_gate",
        "description": "Run combined Core Web Vitals and asset budget gate, returning pass/warn/fail and top-3 levers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "object"},
                "assets": {"type": "object"},
                "device": {"type": "string", "enum": ["mobile", "desktop"]},
                "preset": {"type": "string", "enum": ["docs", "marketing", "webapp", "ecommerce"]},
                "budget": {"type": "object"},
            },
            "required": ["metrics", "assets"],
        },
    },
    {
        "name": "diff_budget_baseline",
        "description": "Compare baseline and candidate CWV and asset metrics to flag regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
                "regression_threshold_pct": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "suggest_budget_preset",
        "description": "Return a tailored performance budget preset for a site profile and network tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "enum": ["docs", "marketing", "webapp", "ecommerce"]},
                "network": {"type": "string", "enum": ["mobile_4g", "desktop_fiber"]},
            },
            "required": ["profile"],
        },
    },
]


def _score_metric(value: float, good: float, ni: float) -> tuple[str, float]:
    if value <= good:
        ratio = value / good if good > 0 else 0.0
        return "good", round(90.0 + (1.0 - ratio) * 10.0, 2)
    if value <= ni:
        ratio = (value - good) / max(1e-6, ni - good)
        return "needs_improvement", round(89.0 - ratio * 39.0, 2)
    excess = min(2.0, (value - ni) / max(1e-6, ni))
    return "poor", round(max(0.0, 49.0 - excess * 24.5), 2)


def evaluate_cwv(metrics: dict[str, Any], device: str = "mobile") -> dict[str, Any]:
    """Evaluate Core Web Vitals metrics for mobile or desktop."""
    if not isinstance(metrics, dict) or not metrics:
        raise ValueError("metrics must be a non-empty object")
    if device not in _CWV_SPECS:
        raise ValueError("device must be 'mobile' or 'desktop'")

    specs = _CWV_SPECS[device]
    evaluated: dict[str, Any] = {}
    weighted_sum = 0.0
    total_weight = 0.0
    poor_count = 0
    ni_count = 0

    for key, (good, ni, weight, unit, advice) in specs.items():
        if key not in metrics or metrics[key] is None:
            continue
        val = float(metrics[key])
        if val < 0:
            raise ValueError(f"metric '{key}' must be non-negative")
        rating, score = _score_metric(val, good, ni)
        if rating == "poor":
            poor_count += 1
        elif rating == "needs_improvement":
            ni_count += 1
        weighted_sum += score * weight
        total_weight += weight
        evaluated[key] = {
            "value": round(val, 4),
            "unit": unit,
            "good_threshold": good,
            "needs_improvement_threshold": ni,
            "rating": rating,
            "score": score,
            "advice": advice if rating != "good" else None,
        }

    if not evaluated:
        raise ValueError(f"Provide at least one supported metric: {sorted(specs)}")

    overall_score = round(weighted_sum / total_weight, 2) if total_weight else 0.0
    overall_rating = "poor" if poor_count > 0 else "needs_improvement" if ni_count > 0 else "good"
    return {
        "device": device,
        "overall_score": overall_score,
        "overall_rating": overall_rating,
        "poor_count": poor_count,
        "needs_improvement_count": ni_count,
        "metrics": evaluated,
    }


def check_asset_budget(
    assets: dict[str, Any],
    preset: str = "webapp",
    budget: dict[str, Any] | None = None,
    warn_pct: float = 85.0,
) -> dict[str, Any]:
    """Check frontend asset byte sizes and request count against a budget."""
    if not isinstance(assets, dict) or not assets:
        raise ValueError("assets must be a non-empty object")
    if preset not in _BUDGET_PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Supported: {sorted(_BUDGET_PRESETS)}")

    active_budget = dict(_BUDGET_PRESETS[preset])
    if isinstance(budget, dict):
        for k, v in budget.items():
            active_budget[str(k)] = int(v)

    norm_assets: dict[str, float] = {str(k): float(v) for k, v in assets.items() if v is not None}
    if "total_bytes" not in norm_assets:
        byte_sum = sum(v for k, v in norm_assets.items() if k.endswith("_bytes") and k != "third_party_bytes")
        if byte_sum > 0:
            norm_assets["total_bytes"] = byte_sum

    checks: dict[str, Any] = {}
    failed: list[str] = []
    warned: list[str] = []

    for key, limit in active_budget.items():
        if key not in norm_assets:
            continue
        actual = norm_assets[key]
        if actual < 0:
            raise ValueError(f"asset '{key}' must be non-negative")
        util_pct = round((actual / limit) * 100.0, 2) if limit > 0 else 0.0
        if actual > limit:
            status = "fail"
            failed.append(key)
        elif util_pct >= warn_pct:
            status = "warn"
            warned.append(key)
        else:
            status = "pass"
        checks[key] = {
            "actual": int(round(actual)),
            "budget": int(limit),
            "delta": int(round(actual - limit)),
            "utilization_pct": util_pct,
            "status": status,
            "advice": _ASSET_ADVICE.get(key) if status != "pass" else None,
        }

    verdict = "fail" if failed else "warn" if warned else "pass"
    score = max(0, 100 - len(failed) * 18 - len(warned) * 6)
    return {
        "preset": preset,
        "verdict": verdict,
        "score": score,
        "failed_metrics": failed,
        "warned_metrics": warned,
        "checks": checks,
    }


def evaluate_perf_gate(
    metrics: dict[str, Any],
    assets: dict[str, Any],
    device: str = "mobile",
    preset: str = "webapp",
    budget: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run combined CWV and asset budget gate and identify top-3 optimization levers."""
    cwv = evaluate_cwv(metrics, device=device)
    asset_res = check_asset_budget(assets, preset=preset, budget=budget)

    combined_score = round(cwv["overall_score"] * 0.55 + asset_res["score"] * 0.45, 2)
    grade = "A" if combined_score >= 90 else "B" if combined_score >= 75 else "C" if combined_score >= 60 else "D" if combined_score >= 40 else "F"
    if cwv["overall_rating"] == "poor" or asset_res["verdict"] == "fail":
        gate = "fail"
    elif cwv["overall_rating"] == "needs_improvement" or asset_res["verdict"] == "warn":
        gate = "warn"
    else:
        gate = "pass"

    candidates: list[tuple[float, dict[str, Any]]] = []
    for k, info in cwv["metrics"].items():
        if info["rating"] != "good":
            severity = 100.0 - info["score"]
            candidates.append((severity, {"metric": k, "source": "cwv", "rating": info["rating"], "action": info["advice"]}))
    for k, info in asset_res["checks"].items():
        if info["status"] != "pass":
            over_score = max(0.0, info["utilization_pct"] - 80.0)
            candidates.append((over_score, {"metric": k, "source": "budget", "rating": info["status"], "action": info["advice"]}))
    candidates.sort(key=lambda item: -item[0])
    top_levers = [item[1] for item in candidates[:3]]

    return {
        "gate": gate,
        "score": combined_score,
        "grade": grade,
        "cwv": cwv,
        "budget": asset_res,
        "top_levers": top_levers,
    }


def diff_budget_baseline(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    regression_threshold_pct: float = 10.0,
) -> dict[str, Any]:
    """Compare baseline and candidate performance metrics for regressions."""
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise ValueError("baseline and candidate must be objects")
    shared = sorted(set(baseline) & set(candidate))
    deltas: list[dict[str, Any]] = []
    regressed: list[str] = []
    improved: list[str] = []

    for key in shared:
        if baseline[key] is None or candidate[key] is None:
            continue
        b_val = float(baseline[key])
        c_val = float(candidate[key])
        diff = c_val - b_val
        pct = round((diff / b_val) * 100.0, 2) if b_val != 0 else (100.0 if c_val > 0 else 0.0)
        status = "regressed" if pct >= regression_threshold_pct else "improved" if pct <= -regression_threshold_pct else "stable"
        if status == "regressed":
            regressed.append(key)
        elif status == "improved":
            improved.append(key)
        deltas.append({
            "metric": key,
            "baseline": round(b_val, 4),
            "candidate": round(c_val, 4),
            "delta": round(diff, 4),
            "delta_pct": pct,
            "status": status,
        })

    verdict = "regressed" if regressed else "improved" if improved else "stable"
    return {
        "verdict": verdict,
        "regressed_metrics": regressed,
        "improved_metrics": improved,
        "deltas": deltas,
    }


def suggest_budget_preset(profile: str, network: str = "mobile_4g") -> dict[str, Any]:
    """Suggest tailored budget ceilings and CWV targets for a profile and network tier."""
    p = profile.strip().lower()
    if p not in _BUDGET_PRESETS:
        raise ValueError(f"Unknown profile '{profile}'. Supported: {sorted(_BUDGET_PRESETS)}")
    if network not in ("mobile_4g", "desktop_fiber"):
        raise ValueError("network must be 'mobile_4g' or 'desktop_fiber'")
    base = dict(_BUDGET_PRESETS[p])
    if network == "desktop_fiber":
        base = {k: int(round(v * 1.25)) for k, v in base.items()}
    device = "mobile" if network == "mobile_4g" else "desktop"
    cwv_targets = {k: v[0] for k, v in _CWV_SPECS[device].items()}
    return {
        "profile": p,
        "network": network,
        "asset_budget": base,
        "cwv_good_targets": cwv_targets,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_cwv":
            res = evaluate_cwv(args["metrics"], device=str(args.get("device", "mobile")))
        elif tool_name == "check_asset_budget":
            res = check_asset_budget(
                args["assets"],
                preset=str(args.get("preset", "webapp")),
                budget=args.get("budget"),
                warn_pct=float(args.get("warn_pct", 85.0)),
            )
        elif tool_name == "evaluate_perf_gate":
            res = evaluate_perf_gate(
                args["metrics"],
                args["assets"],
                device=str(args.get("device", "mobile")),
                preset=str(args.get("preset", "webapp")),
                budget=args.get("budget"),
            )
        elif tool_name == "diff_budget_baseline":
            res = diff_budget_baseline(
                args["baseline"],
                args["candidate"],
                regression_threshold_pct=float(args.get("regression_threshold_pct", 10.0)),
            )
        elif tool_name == "suggest_budget_preset":
            res = suggest_budget_preset(str(args["profile"]), network=str(args.get("network", "mobile_4g")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline web performance budget gate")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
