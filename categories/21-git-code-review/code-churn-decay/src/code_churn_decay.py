"""Code survival, self-churn rewrite rate, and module stability analyzer (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-code-churn-decay"

DEFAULT_WINDOWS = [7, 14, 30, 60, 90]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_module_churn",
        "description": "Compute 14/30-day self-churn ratios and survival rates per module from line-rewrite events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "short_window_days": {"type": "integer"},
                "long_window_days": {"type": "integer"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "identify_refactor_hotspots",
        "description": "Rank unstable modules by a composite score combining churn rate, touch frequency, and volume.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer"},
                "min_lines_added": {"type": "integer"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compute_survival_curve",
        "description": "Compute code survival rate checkpoints across day horizons (e.g., 7/14/30/60/90 days).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "windows": {"type": "array", "items": {"type": "integer"}},
                "module": {"type": "string"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "render_stability_report",
        "description": "Render a Markdown stability report with module churn stats, hotspots, and survival checkpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
                "windows": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["events"],
        },
    },
]


def _module_from_path(path: str) -> str:
    cleaned = path.strip().replace("\\", "/").lstrip("/")
    if not cleaned:
        return "root"
    parts = cleaned.split("/")
    if len(parts) == 1:
        return parts[0]
    return "/".join(parts[:2]) if parts[0] in {"src", "lib", "pkg", "packages", "apps"} else parts[0]


def _normalize_event(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each event entry must be a JSON object.")
    module = str(raw.get("module", "")).strip()
    if not module:
        path = str(raw.get("file", "")).strip()
        module = _module_from_path(path) if path else ""
    if not module:
        raise ValueError("Each event entry requires 'module' or 'file'.")

    lines_added = max(0, int(raw.get("lines_added", 0)))
    rewritten_lines = min(lines_added, max(0, int(raw.get("rewritten_lines", 0))))
    days_raw = raw.get("days_until_rewrite")
    if days_raw is None:
        days_until_rewrite: float | None = None
    else:
        days_until_rewrite = max(0.0, float(days_raw))

    self_churn_lines = raw.get("self_churn_lines")
    if self_churn_lines is None:
        self_churn = rewritten_lines if bool(raw.get("same_author", True)) else 0
    else:
        self_churn = min(lines_added, max(0, int(self_churn_lines)))

    # Support explicit rewrite buckets list for granular survival curves.
    rewrites_out: list[tuple[float, int]] = []
    if isinstance(raw.get("rewrites"), list):
        total_rw = 0
        for item in raw["rewrites"]:
            if not isinstance(item, dict):
                continue
            d = max(0.0, float(item.get("days_after", 0.0)))
            ln = max(0, int(item.get("lines", 0)))
            if ln > 0:
                rewrites_out.append((d, ln))
                total_rw += ln
        rewritten_lines = min(lines_added, max(rewritten_lines, total_rw))
        if self_churn_lines is None and bool(raw.get("same_author", True)):
            self_churn = min(lines_added, max(self_churn, total_rw))
    elif rewritten_lines > 0 and days_until_rewrite is not None:
        rewrites_out.append((days_until_rewrite, rewritten_lines))

    return {
        "module": module,
        "author": str(raw.get("author", "unknown")).strip() or "unknown",
        "lines_added": lines_added,
        "rewritten_lines": rewritten_lines,
        "self_churn_lines": self_churn,
        "days_until_rewrite": days_until_rewrite,
        "rewrites": rewrites_out,
    }


def _stability_grade(churn_30_pct: float) -> str:
    if churn_30_pct < 10.0:
        return "stable"
    if churn_30_pct < 25.0:
        return "moderate"
    if churn_30_pct < 45.0:
        return "volatile"
    return "unstable"


def compute_module_churn(
    events: list[dict[str, Any]],
    short_window_days: int = 14,
    long_window_days: int = 30,
) -> dict[str, Any]:
    """Compute per-module short/long window self-churn and survival metrics."""
    if not isinstance(events, list):
        raise ValueError("'events' must be a list of commit rewrite events.")
    short_d = max(1, int(short_window_days))
    long_d = max(short_d, int(long_window_days))
    norm = [_normalize_event(ev) for ev in events]

    agg: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "commits": 0,
            "lines_added": 0,
            "churn_short": 0,
            "churn_long": 0,
            "self_churn_long": 0,
            "authors": set(),
        }
    )

    for ev in norm:
        rec = agg[ev["module"]]
        rec["commits"] += 1
        rec["lines_added"] += ev["lines_added"]
        rec["authors"].add(ev["author"])

        added_short = 0
        added_long = 0
        for days_after, ln in ev["rewrites"]:
            if days_after <= short_d:
                added_short += ln
            if days_after <= long_d:
                added_long += ln
        added_short = min(ev["lines_added"], added_short)
        added_long = min(ev["lines_added"], added_long)
        rec["churn_short"] += added_short
        rec["churn_long"] += added_long
        if ev["days_until_rewrite"] is not None and ev["days_until_rewrite"] <= long_d:
            rec["self_churn_long"] += ev["self_churn_lines"]
        elif ev["rewrites"]:
            # If same-author self-churn wasn't separately timestamped, cap by long-window rewrites.
            rec["self_churn_long"] += min(ev["self_churn_lines"], added_long)

    modules_out: list[dict[str, Any]] = []
    tot_added = 0
    tot_short = 0
    tot_long = 0
    for mod, rec in agg.items():
        added = rec["lines_added"]
        tot_added += added
        tot_short += rec["churn_short"]
        tot_long += rec["churn_long"]
        short_pct = round((rec["churn_short"] / added) * 100.0, 1) if added else 0.0
        long_pct = round((rec["churn_long"] / added) * 100.0, 1) if added else 0.0
        self_pct = round((rec["self_churn_long"] / added) * 100.0, 1) if added else 0.0
        surv_pct = round(max(0.0, 100.0 - long_pct), 1) if added else 100.0
        modules_out.append(
            {
                "module": mod,
                "commits": rec["commits"],
                "author_count": len(rec["authors"]),
                "lines_added": added,
                f"churn_{short_d}d_lines": rec["churn_short"],
                f"churn_{short_d}d_pct": short_pct,
                f"churn_{long_d}d_lines": rec["churn_long"],
                f"churn_{long_d}d_pct": long_pct,
                "self_churn_pct": self_pct,
                "survival_pct": surv_pct,
                "stability": _stability_grade(long_pct),
            }
        )

    modules_out.sort(key=lambda m: (-m[f"churn_{long_d}d_pct"], -m["lines_added"], m["module"]))
    overall_short = round((tot_short / tot_added) * 100.0, 1) if tot_added else 0.0
    overall_long = round((tot_long / tot_added) * 100.0, 1) if tot_added else 0.0
    return {
        "module_count": len(modules_out),
        "short_window_days": short_d,
        "long_window_days": long_d,
        "total_lines_added": tot_added,
        f"overall_churn_{short_d}d_pct": overall_short,
        f"overall_churn_{long_d}d_pct": overall_long,
        "overall_survival_pct": round(max(0.0, 100.0 - overall_long), 1) if tot_added else 100.0,
        "modules": modules_out,
    }


def identify_refactor_hotspots(
    events: list[dict[str, Any]],
    top_n: int = 10,
    min_lines_added: int = 20,
) -> dict[str, Any]:
    """Rank unstable modules with a composite refactor-hotspot index (0-100)."""
    churn = compute_module_churn(events, short_window_days=14, long_window_days=30)
    limit = max(1, int(top_n))
    min_lines = max(0, int(min_lines_added))

    candidates = [m for m in churn["modules"] if m["lines_added"] >= min_lines]
    hotspots: list[dict[str, Any]] = []
    for mod in candidates:
        churn_component = min(55.0, mod["churn_30d_pct"] * 1.1)
        short_component = min(20.0, mod["churn_14d_pct"] * 0.45)
        freq_component = min(15.0, mod["commits"] * 3.0)
        vol_component = min(10.0, mod["lines_added"] / 50.0)
        score = round(min(100.0, churn_component + short_component + freq_component + vol_component), 1)
        if score >= 65.0:
            action = "schedule_refactor"
        elif score >= 40.0:
            action = "add_contract_tests"
        else:
            action = "monitor"
        hotspots.append(
            {
                "module": mod["module"],
                "hotspot_score": score,
                "stability": mod["stability"],
                "churn_14d_pct": mod["churn_14d_pct"],
                "churn_30d_pct": mod["churn_30d_pct"],
                "survival_pct": mod["survival_pct"],
                "lines_added": mod["lines_added"],
                "commits": mod["commits"],
                "recommended_action": action,
            }
        )

    hotspots.sort(key=lambda h: (-h["hotspot_score"], -h["churn_30d_pct"], h["module"]))
    return {
        "evaluated_modules": len(candidates),
        "hotspot_count": len(hotspots[:limit]),
        "hotspots": hotspots[:limit],
    }


def compute_survival_curve(
    events: list[dict[str, Any]],
    windows: list[int] | None = None,
    module: str | None = None,
) -> dict[str, Any]:
    """Build survival-rate checkpoints across day windows."""
    if not isinstance(events, list):
        raise ValueError("'events' must be a list of commit rewrite events.")
    norm = [_normalize_event(ev) for ev in events]
    if module:
        target = module.strip()
        norm = [ev for ev in norm if ev["module"] == target]

    win_list = sorted({max(1, int(w)) for w in (windows or DEFAULT_WINDOWS)})
    total_added = sum(ev["lines_added"] for ev in norm)

    checkpoints: list[dict[str, Any]] = []
    for day in win_list:
        churned = 0
        for ev in norm:
            ev_churn = sum(ln for d_after, ln in ev["rewrites"] if d_after <= day)
            churned += min(ev["lines_added"], ev_churn)
        surv_pct = round(max(0.0, ((total_added - churned) / total_added) * 100.0), 1) if total_added else 100.0
        churn_pct = round((churned / total_added) * 100.0, 1) if total_added else 0.0
        checkpoints.append(
            {
                "day": day,
                "lines_churned": churned,
                "churn_pct": churn_pct,
                "survival_pct": surv_pct,
            }
        )

    return {
        "module_filter": module or "all",
        "total_lines_added": total_added,
        "checkpoints": checkpoints,
    }


def render_stability_report(
    events: list[dict[str, Any]],
    repo_name: str = "repository",
    windows: list[int] | None = None,
) -> dict[str, Any]:
    """Render a Markdown code stability and refactor hotspot report."""
    churn = compute_module_churn(events, short_window_days=14, long_window_days=30)
    spots = identify_refactor_hotspots(events, top_n=10, min_lines_added=1)
    curve = compute_survival_curve(events, windows=windows)

    lines = [
        f"# Code Churn & Stability Report: {repo_name}",
        "",
        f"- Total lines added: **{churn['total_lines_added']}**",
        f"- 14-day churn rate: **{churn['overall_churn_14d_pct']}%**",
        f"- 30-day churn rate: **{churn['overall_churn_30d_pct']}%**",
        f"- 30-day survival rate: **{churn['overall_survival_pct']}%**",
        "",
        "## Refactor Hotspots / 重构热点",
        "",
        "| Module | Score | 14d Churn | 30d Churn | Survival | Stability | Action |",
        "| --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for hs in spots["hotspots"]:
        lines.append(
            f"| `{hs['module']}` | {hs['hotspot_score']} | {hs['churn_14d_pct']}% | {hs['churn_30d_pct']}% | {hs['survival_pct']}% | {hs['stability']} | {hs['recommended_action']} |"
        )

    lines.append("")
    lines.append("## Survival Curve / 存活率衰减曲线")
    lines.append("")
    lines.append("| Day | Churned Lines | Churn % | Survival % |")
    lines.append("| ---: | ---: | ---: | ---: |")
    for pt in curve["checkpoints"]:
        lines.append(f"| D{pt['day']} | {pt['lines_churned']} | {pt['churn_pct']}% | {pt['survival_pct']}% |")

    return {
        "repo_name": repo_name,
        "overall_survival_pct": churn["overall_survival_pct"],
        "hotspot_count": spots["hotspot_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for code-churn-decay."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_module_churn":
        return compute_module_churn(
            events=args.get("events", []),
            short_window_days=int(args.get("short_window_days", 14)),
            long_window_days=int(args.get("long_window_days", 30)),
        )
    if name == "identify_refactor_hotspots":
        return identify_refactor_hotspots(
            events=args.get("events", []),
            top_n=int(args.get("top_n", 10)),
            min_lines_added=int(args.get("min_lines_added", 20)),
        )
    if name == "compute_survival_curve":
        return compute_survival_curve(
            events=args.get("events", []),
            windows=args.get("windows"),
            module=args.get("module"),
        )
    if name == "render_stability_report":
        return render_stability_report(
            events=args.get("events", []),
            repo_name=str(args.get("repo_name", "repository")),
            windows=args.get("windows"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="code_churn_decay", description="Code churn and survival analyzer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
