"""Pure-Python screenplay/novel beat-sheet mapper, pacing auditor, tension arc analyzer, and zero-CDN HTML board."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-story-beat-sheet"

SPARK_BLOCKS = "▁▂▃▄▅▆▇█"

TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "three_act": [
        {"id": "hook", "name": "Opening Hook", "act": 1, "target_pct": 0.05},
        {"id": "inciting", "name": "Inciting Incident", "act": 1, "target_pct": 0.12},
        {"id": "plot_point_1", "name": "Plot Point 1 (Act 2 Break)", "act": 1, "target_pct": 0.25},
        {"id": "midpoint", "name": "Midpoint Shift", "act": 2, "target_pct": 0.50},
        {"id": "plot_point_2", "name": "Plot Point 2 (Crisis)", "act": 2, "target_pct": 0.75},
        {"id": "climax", "name": "Climax & Resolution", "act": 3, "target_pct": 0.90},
    ],
    "save_the_cat": [
        {"id": "opening_image", "name": "Opening Image", "act": 1, "target_pct": 0.01},
        {"id": "theme_stated", "name": "Theme Stated", "act": 1, "target_pct": 0.05},
        {"id": "setup", "name": "Set-Up", "act": 1, "target_pct": 0.08},
        {"id": "catalyst", "name": "Catalyst", "act": 1, "target_pct": 0.11},
        {"id": "debate", "name": "Debate", "act": 1, "target_pct": 0.18},
        {"id": "break_into_two", "name": "Break into Two", "act": 1, "target_pct": 0.23},
        {"id": "b_story", "name": "B Story", "act": 2, "target_pct": 0.27},
        {"id": "fun_and_games", "name": "Fun and Games", "act": 2, "target_pct": 0.38},
        {"id": "midpoint", "name": "Midpoint", "act": 2, "target_pct": 0.50},
        {"id": "bad_guys_close_in", "name": "Bad Guys Close In", "act": 2, "target_pct": 0.62},
        {"id": "all_is_lost", "name": "All Is Lost", "act": 2, "target_pct": 0.68},
        {"id": "dark_night", "name": "Dark Night of the Soul", "act": 2, "target_pct": 0.73},
        {"id": "break_into_three", "name": "Break into Three", "act": 2, "target_pct": 0.77},
        {"id": "finale", "name": "Finale", "act": 3, "target_pct": 0.88},
        {"id": "final_image", "name": "Final Image", "act": 3, "target_pct": 0.99},
    ],
    "hero_journey": [
        {"id": "ordinary_world", "name": "Ordinary World", "act": 1, "target_pct": 0.05},
        {"id": "call", "name": "Call to Adventure", "act": 1, "target_pct": 0.12},
        {"id": "refusal", "name": "Refusal of the Call", "act": 1, "target_pct": 0.17},
        {"id": "mentor", "name": "Meeting the Mentor", "act": 1, "target_pct": 0.21},
        {"id": "threshold", "name": "Crossing the Threshold", "act": 1, "target_pct": 0.26},
        {"id": "tests", "name": "Tests, Allies, Enemies", "act": 2, "target_pct": 0.38},
        {"id": "inmost_cave", "name": "Approach to Inmost Cave", "act": 2, "target_pct": 0.48},
        {"id": "ordeal", "name": "The Ordeal", "act": 2, "target_pct": 0.56},
        {"id": "reward", "name": "Reward", "act": 2, "target_pct": 0.66},
        {"id": "road_back", "name": "The Road Back", "act": 3, "target_pct": 0.76},
        {"id": "resurrection", "name": "Resurrection", "act": 3, "target_pct": 0.89},
        {"id": "return", "name": "Return with the Elixir", "act": 3, "target_pct": 0.98},
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "get_beat_template",
        "description": "Retrieve beat definitions and ideal page/position targets for save_the_cat, three_act, or hero_journey.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template": {"type": "string", "enum": list(TEMPLATES.keys())},
                "total_pages": {"type": "integer", "description": "Total screenplay/novel length scale (default 100)."},
            },
            "required": ["template"],
        },
    },
    {
        "name": "audit_story_pacing",
        "description": "Audit scenes mapped onto a beat-sheet template for missing beats, position drift, and pacing gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {title, position_pct? or page?, beat?, tension? (1..10)}.",
                },
                "template": {"type": "string", "enum": list(TEMPLATES.keys())},
                "total_pages": {"type": "integer", "description": "Reference length when scenes supply 'page'."},
                "drift_threshold_pct": {"type": "number", "description": "Tolerance for beat placement drift (default 0.10)."},
            },
            "required": ["scenes"],
        },
    },
    {
        "name": "analyze_tension_arc",
        "description": "Compute tension curve stats, climax placement, sagging middle detection, and ASCII sparkline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes": {"type": "array", "items": {"type": "object"}, "description": "Ordered scenes with tension 1..10."},
            },
            "required": ["scenes"],
        },
    },
    {
        "name": "export_beat_sheet_html",
        "description": "Export a standalone zero-CDN HTML beat-sheet board with inline SVG tension curve.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenes": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "template": {"type": "string", "enum": list(TEMPLATES.keys())},
            },
            "required": ["scenes"],
        },
    },
]


def get_beat_template(template: str, total_pages: int = 100) -> dict[str, Any]:
    """Return a beat-sheet template scaled to total_pages."""
    key = template.strip().lower()
    if key not in TEMPLATES:
        raise ValueError(f"Unsupported template {template!r}. Choose from {sorted(TEMPLATES)}.")
    if total_pages < 10:
        raise ValueError("total_pages must be >= 10.")
    beats = [
        {**b, "target_page": max(1, round(b["target_pct"] * total_pages))}
        for b in TEMPLATES[key]
    ]
    return {"template": key, "total_pages": total_pages, "beat_count": len(beats), "beats": beats}


def analyze_tension_arc(scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze tension scores across ordered scenes and detect sagging middles or weak climaxes."""
    if not scenes:
        raise ValueError("scenes list cannot be empty.")
    values = [max(0.0, min(10.0, float(s.get("tension", 5.0)))) for s in scenes]
    n = len(values)
    spark = "".join(
        SPARK_BLOCKS[min(len(SPARK_BLOCKS) - 1, int(round((v / 10.0) * (len(SPARK_BLOCKS) - 1))))]
        for v in values
    )
    peak_val = max(values)
    peak_idx = values.index(peak_val)
    peak_pct = round((peak_idx / max(1, n - 1)), 3) if n > 1 else 1.0
    avg_tension = sum(values) / n
    mid_start = max(1, int(round(n * 0.3)))
    mid_end = max(mid_start + 1, int(round(n * 0.7)))
    middle_slice = values[mid_start:mid_end] if n >= 3 else values
    mid_avg = sum(middle_slice) / max(1, len(middle_slice))

    warnings: list[str] = []
    if peak_val < 7.0:
        warnings.append("Peak tension is below 7/10; consider raising the stakes at climax.")
    if n >= 4 and peak_pct < 0.65:
        warnings.append(f"Climax peaks early (at {peak_pct:.0%} of scenes); trailing acts may feel anticlimactic.")
    if n >= 5 and mid_avg < avg_tension - 1.2:
        warnings.append("Sagging middle detected: Act 2 average tension dips noticeably below overall mean.")
    if n >= 4 and max(values) - min(values) < 2.0:
        warnings.append("Flat tension curve: contrast quiet breathing room with sharper spikes.")

    return {
        "scene_count": n,
        "average_tension": round(avg_tension, 2),
        "min_tension": round(min(values), 2),
        "max_tension": round(peak_val, 2),
        "climax_scene_index": peak_idx,
        "climax_position_pct": peak_pct,
        "sparkline": spark,
        "values": values,
        "warnings": warnings,
    }


def audit_story_pacing(
    scenes: list[dict[str, Any]],
    template: str = "three_act",
    total_pages: int = 100,
    drift_threshold_pct: float = 0.10,
) -> dict[str, Any]:
    """Check mapped scenes against a beat-sheet template for missing beats and drift."""
    tmpl = get_beat_template(template, total_pages=total_pages)
    if not scenes:
        raise ValueError("scenes list cannot be empty.")
    n = len(scenes)
    mapped: dict[str, float] = {}
    for idx, s in enumerate(scenes):
        beat_id = str(s.get("beat", "")).strip().lower()
        if not beat_id:
            continue
        if "position_pct" in s and s["position_pct"] is not None:
            pct = float(s["position_pct"])
        elif "page" in s and s["page"] is not None:
            pct = float(s["page"]) / total_pages
        else:
            pct = idx / max(1, n - 1) if n > 1 else 0.5
        mapped[beat_id] = max(0.0, min(1.0, pct))

    missing_beats: list[str] = []
    drift_issues: list[dict[str, Any]] = []
    for beat in tmpl["beats"]:
        bid = beat["id"]
        if bid not in mapped:
            missing_beats.append(bid)
            continue
        actual_pct = mapped[bid]
        drift = round(actual_pct - beat["target_pct"], 3)
        if abs(drift) > drift_threshold_pct:
            drift_issues.append(
                {
                    "beat": bid,
                    "name": beat["name"],
                    "target_pct": beat["target_pct"],
                    "actual_pct": round(actual_pct, 3),
                    "drift_pct": drift,
                }
            )

    arc = analyze_tension_arc(scenes)
    coverage = round((len(tmpl["beats"]) - len(missing_beats)) / len(tmpl["beats"]), 3)
    return {
        "template": tmpl["template"],
        "scene_count": n,
        "beat_coverage": coverage,
        "missing_beats": missing_beats,
        "drift_issues": drift_issues,
        "tension_arc": arc,
        "well_paced": len(missing_beats) == 0 and len(drift_issues) == 0 and not arc["warnings"],
    }


def export_beat_sheet_html(
    scenes: list[dict[str, Any]],
    title: str = "Story Beat Sheet",
    template: str = "three_act",
) -> dict[str, Any]:
    """Render a standalone zero-CDN HTML beat-sheet board with inline SVG tension curve."""
    audit = audit_story_pacing(scenes, template=template)
    vals = audit["tension_arc"]["values"]
    w, h, pad = 640, 160, 20
    n = len(vals)
    pts = []
    for i, v in enumerate(vals):
        x = pad + (i / max(1, n - 1)) * (w - 2 * pad) if n > 1 else w / 2.0
        y = h - pad - (v / 10.0) * (h - 2 * pad)
        pts.append(f"{x:.1f},{y:.1f}")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<rect width="{w}" height="{h}" rx="8" fill="#f8fafc" stroke="#cbd5e1"/>'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="#2563eb" stroke-width="3" stroke-linecap="round"/>'
        + "".join(
            f'<circle cx="{pt.split(",")[0]}" cy="{pt.split(",")[1]}" r="4" fill="#1d4ed8"/>' for pt in pts
        )
        + "</svg>"
    )
    rows_html = []
    for idx, s in enumerate(scenes, start=1):
        stitle = html.escape(str(s.get("title", f"Scene {idx}")))
        sbeat = html.escape(str(s.get("beat", "-")))
        stension = html.escape(str(s.get("tension", 5)))
        rows_html.append(f"<tr><td>{idx}</td><td>{stitle}</td><td><code>{sbeat}</code></td><td>{stension}/10</td></tr>")
    esc_title = html.escape(title, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 28px; color: #0f172a; max-width: 760px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
  th {{ background: #f1f5f9; }}
  code {{ background: #e2e8f0; padding: 1px 5px; border-radius: 4px; }}
</style>
</head>
<body>
<h1>{esc_title}</h1>
<p>Template: <b>{html.escape(template)}</b> · Beat Coverage: <b>{audit['beat_coverage']:.0%}</b></p>
{svg}
<table><thead><tr><th>#</th><th>Scene</th><th>Beat</th><th>Tension</th></tr></thead><tbody>{''.join(rows_html)}</tbody></table>
</body>
</html>"""
    return {"title": title, "template": template, "zero_cdn": True, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding beat-sheet function."""
    args = arguments or {}
    if name == "get_beat_template":
        return get_beat_template(template=str(args["template"]), total_pages=int(args.get("total_pages", 100)))
    if name == "audit_story_pacing":
        return audit_story_pacing(
            scenes=list(args["scenes"]),
            template=str(args.get("template", "three_act")),
            total_pages=int(args.get("total_pages", 100)),
            drift_threshold_pct=float(args.get("drift_threshold_pct", 0.10)),
        )
    if name == "analyze_tension_arc":
        return analyze_tension_arc(scenes=list(args["scenes"]))
    if name == "export_beat_sheet_html":
        return export_beat_sheet_html(
            scenes=list(args["scenes"]),
            title=str(args.get("title", "Story Beat Sheet")),
            template=str(args.get("template", "three_act")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Screenplay & Novel Beat-Sheet Pacing Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
