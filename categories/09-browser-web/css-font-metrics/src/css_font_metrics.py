"""Offline CSS typography metric calculator, fallback-font CLS adjuster, and readability auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-font-metrics"

_FALLBACK_BASELINES: dict[str, dict[str, Any]] = {
    "arial": {
        "local_name": "Arial",
        "units_per_em": 2048,
        "ascent": 1854,
        "descent": -434,
        "line_gap": 67,
        "avg_width": 904,
    },
    "helvetica": {
        "local_name": "Helvetica",
        "units_per_em": 2048,
        "ascent": 1577,
        "descent": -471,
        "line_gap": 0,
        "avg_width": 952,
    },
    "georgia": {
        "local_name": "Georgia",
        "units_per_em": 2048,
        "ascent": 1878,
        "descent": -449,
        "line_gap": 0,
        "avg_width": 926,
    },
    "times new roman": {
        "local_name": "Times New Roman",
        "units_per_em": 2048,
        "ascent": 1825,
        "descent": -443,
        "line_gap": 87,
        "avg_width": 819,
    },
}

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_RULE_RE = re.compile(r"([^{}@][^{}]*?)\{([^{}]*)\}", re.DOTALL)
_DECL_RE = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;]+)")
_NUM_UNIT_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(px|rem|em|ch|%)?\s*$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_font_overrides",
        "description": "Compute size-adjust, ascent-override, descent-override, and line-gap-override for a webfont/fallback pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "webfont": {"type": "object"},
                "fallback": {"type": ["string", "object"]},
            },
            "required": ["webfont"],
        },
    },
    {
        "name": "generate_fallback_face",
        "description": "Emit a ready-to-use @font-face fallback CSS block calibrated to a webfont's metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "family": {"type": "string"},
                "webfont": {"type": "object"},
                "fallback": {"type": ["string", "object"]},
            },
            "required": ["family", "webfont"],
        },
    },
    {
        "name": "estimate_swap_cls_delta",
        "description": "Compare line-box height and horizontal advance deltas before and after metric overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "webfont": {"type": "object"},
                "fallback": {"type": ["string", "object"]},
            },
            "required": ["webfont"],
        },
    },
    {
        "name": "audit_typography_readability",
        "description": "Audit CSS font-size, line-height, and max-width measure (ch) against readability norms.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "list_fallback_baselines",
        "description": "List built-in system fallback font metric baselines.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _resolve_metrics(raw: Any, label: str) -> dict[str, Any]:
    if isinstance(raw, str):
        key = raw.strip().lower()
        if key not in _FALLBACK_BASELINES:
            raise ValueError(f"Unknown {label} baseline '{raw}'. Supported: {', '.join(sorted(_FALLBACK_BASELINES))}")
        return dict(_FALLBACK_BASELINES[key])
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be a metrics object or baseline name")
    for field in ("units_per_em", "ascent", "descent"):
        if field not in raw or not isinstance(raw[field], (int, float)):
            raise ValueError(f"{label}.{field} must be numeric")
    upm = float(raw["units_per_em"])
    if upm <= 0:
        raise ValueError(f"{label}.units_per_em must be > 0")
    return {
        "local_name": str(raw.get("local_name", "Arial")),
        "units_per_em": upm,
        "ascent": float(raw["ascent"]),
        "descent": float(raw["descent"]),
        "line_gap": float(raw.get("line_gap", 0.0)),
        "avg_width": float(raw.get("avg_width", 0.0)),
    }


def _calc_overrides(webfont: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    w_upm = webfont["units_per_em"]
    f_upm = fallback["units_per_em"]
    w_avg_ratio = webfont["avg_width"] / w_upm if webfont["avg_width"] > 0 else 0.0
    f_avg_ratio = fallback["avg_width"] / f_upm if fallback["avg_width"] > 0 else 0.0

    size_adjust = (w_avg_ratio / f_avg_ratio) if (w_avg_ratio > 0 and f_avg_ratio > 0) else 1.0
    ascent_override = (webfont["ascent"] / (w_upm * size_adjust)) * 100.0
    descent_override = (abs(webfont["descent"]) / (w_upm * size_adjust)) * 100.0
    line_gap_override = (max(0.0, webfont["line_gap"]) / (w_upm * size_adjust)) * 100.0

    return {
        "size_adjust_pct": round(size_adjust * 100.0, 2),
        "ascent_override_pct": round(ascent_override, 2),
        "descent_override_pct": round(descent_override, 2),
        "line_gap_override_pct": round(line_gap_override, 2),
        "size_adjust": f"{round(size_adjust * 100.0, 2)}%",
        "ascent_override": f"{round(ascent_override, 2)}%",
        "descent_override": f"{round(descent_override, 2)}%",
        "line_gap_override": f"{round(line_gap_override, 2)}%",
        "fallback_local_name": fallback["local_name"],
    }


def _compute_font_overrides(args: dict[str, Any]) -> dict[str, Any]:
    wf = _resolve_metrics(args.get("webfont"), "webfont")
    fb = _resolve_metrics(args.get("fallback", "arial"), "fallback")
    return _calc_overrides(wf, fb)


def _generate_fallback_face(args: dict[str, Any]) -> dict[str, Any]:
    family = str(args.get("family", "")).strip()
    if not family:
        raise ValueError("family must be a non-empty string")
    wf = _resolve_metrics(args.get("webfont"), "webfont")
    fb = _resolve_metrics(args.get("fallback", "arial"), "fallback")
    ov = _calc_overrides(wf, fb)
    css = "\n".join(
        [
            "@font-face {",
            f'  font-family: "{family}";',
            f'  src: local("{ov["fallback_local_name"]}");',
            f'  size-adjust: {ov["size_adjust"]};',
            f'  ascent-override: {ov["ascent_override"]};',
            f'  descent-override: {ov["descent_override"]};',
            f'  line-gap-override: {ov["line_gap_override"]};',
            "}",
        ]
    )
    return {"family": family, "overrides": ov, "css": css}


def _estimate_swap_cls_delta(args: dict[str, Any]) -> dict[str, Any]:
    wf = _resolve_metrics(args.get("webfont"), "webfont")
    fb = _resolve_metrics(args.get("fallback", "arial"), "fallback")
    ov = _calc_overrides(wf, fb)

    w_line = (wf["ascent"] + abs(wf["descent"]) + max(0.0, wf["line_gap"])) / wf["units_per_em"]
    f_line = (fb["ascent"] + abs(fb["descent"]) + max(0.0, fb["line_gap"])) / fb["units_per_em"]
    adj_line = (ov["ascent_override_pct"] + ov["descent_override_pct"] + ov["line_gap_override_pct"]) / 100.0 * (ov["size_adjust_pct"] / 100.0)

    unadjusted_v_delta = round(abs(f_line - w_line) / w_line * 100.0, 2)
    adjusted_v_delta = round(abs(adj_line - w_line) / w_line * 100.0, 2)

    w_avg = wf["avg_width"] / wf["units_per_em"] if wf["avg_width"] > 0 else 0.0
    f_avg = fb["avg_width"] / fb["units_per_em"] if fb["avg_width"] > 0 else 0.0
    unadjusted_h_delta = round(abs(f_avg - w_avg) / w_avg * 100.0, 2) if (w_avg > 0 and f_avg > 0) else 0.0
    adj_avg = f_avg * (ov["size_adjust_pct"] / 100.0)
    adjusted_h_delta = round(abs(adj_avg - w_avg) / w_avg * 100.0, 2) if (w_avg > 0 and f_avg > 0) else 0.0

    return {
        "webfont_line_ratio": round(w_line, 4),
        "fallback_line_ratio": round(f_line, 4),
        "adjusted_line_ratio": round(adj_line, 4),
        "unadjusted_vertical_delta_pct": unadjusted_v_delta,
        "adjusted_vertical_delta_pct": adjusted_v_delta,
        "unadjusted_horizontal_delta_pct": unadjusted_h_delta,
        "adjusted_horizontal_delta_pct": adjusted_h_delta,
        "cls_improvement_pct": round(max(0.0, unadjusted_v_delta - adjusted_v_delta), 2),
    }


def _audit_typography_readability(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _COMMENT_RE.sub("", css)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for match in _RULE_RE.finditer(cleaned):
        sel = " ".join(match.group(1).split())
        if not sel or sel.startswith("@"):
            continue
        decls = {dm.group(1).strip().lower(): dm.group(2).strip() for dm in _DECL_RE.finditer(match.group(2))}
        lh_raw = decls.get("line-height")
        if lh_raw:
            lm = _NUM_UNIT_RE.match(lh_raw)
            if lm and not lm.group(2):
                lh_val = float(lm.group(1))
                is_heading = bool(re.search(r"\bh[1-6]\b|heading|title", sel, re.IGNORECASE))
                if not is_heading and lh_val < 1.35:
                    findings.append({"code": "tight_body_line_height", "severity": "medium", "selector": sel, "value": lh_val, "message": f"line-height {lh_val} is tight for body text; aim for 1.45-1.7."})
                    penalty += 12
                elif lh_val > 2.2:
                    findings.append({"code": "excessive_line_height", "severity": "low", "selector": sel, "value": lh_val, "message": f"line-height {lh_val} may hurt vertical scan rhythm."})
                    penalty += 5
            elif lm and lm.group(2).lower() == "px":
                findings.append({"code": "fixed_px_line_height", "severity": "low", "selector": sel, "value": lh_raw, "message": "Prefer unitless line-height so line spacing scales with font-size."})
                penalty += 6

        fs_raw = decls.get("font-size")
        if fs_raw:
            fm = _NUM_UNIT_RE.match(fs_raw)
            if fm and fm.group(2) and fm.group(2).lower() == "px":
                px_val = float(fm.group(1))
                if px_val < 12.0:
                    findings.append({"code": "font_size_too_small", "severity": "high", "selector": sel, "value": px_val, "message": f"font-size {px_val}px is below readable minimum (12px)."})
                    penalty += 16

        mw_raw = decls.get("max-width")
        if mw_raw:
            mm = _NUM_UNIT_RE.match(mw_raw)
            if mm and mm.group(2) and mm.group(2).lower() == "ch":
                ch_val = float(mm.group(1))
                if ch_val > 85.0:
                    findings.append({"code": "line_measure_too_wide", "severity": "medium", "selector": sel, "value": ch_val, "message": f"max-width {ch_val}ch exceeds comfortable reading measure (45-75ch)."})
                    penalty += 10
                elif ch_val < 30.0:
                    findings.append({"code": "line_measure_too_narrow", "severity": "low", "selector": sel, "value": ch_val, "message": f"max-width {ch_val}ch creates cramped line wrapping."})
                    penalty += 6

    return {
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _list_fallback_baselines(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "baseline_count": len(_FALLBACK_BASELINES),
        "baselines": dict(_FALLBACK_BASELINES),
    }


_HANDLERS = {
    "compute_font_overrides": _compute_font_overrides,
    "generate_fallback_face": _generate_fallback_face,
    "estimate_swap_cls_delta": _estimate_swap_cls_delta,
    "audit_typography_readability": _audit_typography_readability,
    "list_fallback_baselines": _list_fallback_baselines,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline CSS font metrics and fallback CLS adjuster.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
