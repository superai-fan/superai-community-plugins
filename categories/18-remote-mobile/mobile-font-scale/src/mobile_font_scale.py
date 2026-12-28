"""iOS Dynamic Type and Android font-scale clipping/overflow auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-font-scale"

_DEFAULT_SCALES = (1.0, 1.15, 1.3, 1.5, 1.75, 2.0)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_font_scale_matrix",
        "description": "Test UI text containers across 1.0x-2.0x font scales for clipping and overflow.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "scales": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["components"],
        },
    },
    {
        "name": "compute_text_wrap_metrics",
        "description": "Estimate CJK-aware wrapped lines and required height at a given scale factor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "base_font_pt": {"type": "number"},
                "container_width_pt": {"type": "number"},
                "scale_factor": {"type": "number"},
                "line_height_mult": {"type": "number"},
                "padding_pt": {"type": "number"},
            },
            "required": ["text", "base_font_pt", "container_width_pt"],
        },
    },
    {
        "name": "suggest_container_bounds",
        "description": "Recommend flexible container height and max_lines for a target font scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "base_font_pt": {"type": "number"},
                "container_width_pt": {"type": "number"},
                "target_scale": {"type": "number"},
                "line_height_mult": {"type": "number"},
                "padding_pt": {"type": "number"},
            },
            "required": ["text", "base_font_pt", "container_width_pt"],
        },
    },
    {
        "name": "render_font_scale_report_md",
        "description": "Render a Markdown matrix report across Dynamic Type font scale steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {"type": "array", "items": {"type": "object"}},
                "scales": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["components"],
        },
    },
]


def _char_em_width(ch: str) -> float:
    code = ord(ch)
    if 0x2E80 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF or 0xFF00 <= code <= 0xFFEF:
        return 1.0
    if ch == " ":
        return 0.30
    if ch.isupper():
        return 0.68
    if ch in "iljt.,:;'|!":
        return 0.28
    if ch in "mwMW":
        return 0.85
    return 0.54


def _measure_text_pt(text: str, font_pt: float) -> float:
    return sum(_char_em_width(ch) for ch in text) * font_pt


def compute_text_wrap_metrics(
    text: str,
    base_font_pt: float,
    container_width_pt: float,
    scale_factor: float = 1.0,
    line_height_mult: float = 1.35,
    padding_pt: float = 8.0,
) -> dict[str, Any]:
    """Estimate wrapped lines and required container height using CJK-aware widths."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if base_font_pt <= 0 or container_width_pt <= 0 or scale_factor <= 0 or line_height_mult <= 0:
        raise ValueError("Numeric dimensions and scale_factor must be > 0")
    if padding_pt < 0:
        raise ValueError("padding_pt must be >= 0")

    scaled_font = base_font_pt * scale_factor
    usable_w = max(1.0, container_width_pt - 2.0 * padding_pt)
    lines = 0
    longest_word_overflow = False

    for para in (text.splitlines() or [""]):
        if not para:
            lines += 1
            continue
        cur_w = 0.0
        para_lines = 1
        # Split whitespace tokens while preserving CJK character breaks.
        tokens: list[str] = []
        buf = ""
        for ch in para:
            if ch.isspace():
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
            elif _char_em_width(ch) >= 1.0:
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
            else:
                buf += ch
        if buf:
            tokens.append(buf)

        for tok in tokens:
            tw = _measure_text_pt(tok, scaled_font)
            if tw > usable_w:
                longest_word_overflow = True
            if cur_w == 0.0:
                if tw > usable_w:
                    extra = int(math.ceil(tw / usable_w)) - 1
                    para_lines += extra
                    cur_w = tw - extra * usable_w
                else:
                    cur_w = tw
            elif cur_w + tw <= usable_w:
                cur_w += tw
            else:
                para_lines += 1
                if tok.isspace():
                    cur_w = 0.0
                elif tw > usable_w:
                    extra = int(math.ceil(tw / usable_w)) - 1
                    para_lines += extra
                    cur_w = tw - extra * usable_w
                else:
                    cur_w = tw
        lines += para_lines

    line_h = scaled_font * line_height_mult
    req_h = lines * line_h + 2.0 * padding_pt
    return {
        "plugin_id": PLUGIN_ID,
        "scale_factor": round(scale_factor, 2),
        "scaled_font_pt": round(scaled_font, 2),
        "usable_width_pt": round(usable_w, 2),
        "wrapped_lines": max(1, lines),
        "required_height_pt": round(req_h, 2),
        "single_token_overflow": longest_word_overflow,
    }


def suggest_container_bounds(
    text: str,
    base_font_pt: float,
    container_width_pt: float,
    target_scale: float = 2.0,
    line_height_mult: float = 1.35,
    padding_pt: float = 8.0,
) -> dict[str, Any]:
    """Recommend flexible container height and line limits for a target font scale."""
    metrics = compute_text_wrap_metrics(
        text=text,
        base_font_pt=base_font_pt,
        container_width_pt=container_width_pt,
        scale_factor=target_scale,
        line_height_mult=line_height_mult,
        padding_pt=padding_pt,
    )
    return {
        "plugin_id": PLUGIN_ID,
        "target_scale": target_scale,
        "recommended_min_height_pt": round(metrics["required_height_pt"], 1),
        "recommended_max_lines": metrics["wrapped_lines"],
        "use_flexible_height": True,
        "single_token_overflow": metrics["single_token_overflow"],
    }


def audit_font_scale_matrix(
    components: list[dict[str, Any]],
    scales: list[float] | None = None,
) -> dict[str, Any]:
    """Audit declarative UI text components across OS font-scale multipliers."""
    if not isinstance(components, list):
        raise ValueError("components must be a list")
    scale_list = [float(s) for s in (scales or _DEFAULT_SCALES)]
    if not scale_list or any(s <= 0 for s in scale_list):
        raise ValueError("scales must be a non-empty list of positive numbers")

    findings: list[dict[str, Any]] = []
    matrix: list[dict[str, Any]] = []

    for idx, comp in enumerate(components):
        if not isinstance(comp, dict) or not comp.get("id"):
            raise ValueError(f"components[{idx}] must include id")
        cid = str(comp["id"]).strip()
        text = str(comp.get("text") or "Sample")
        base_pt = float(comp.get("base_font_pt", 16.0))
        cw = float(comp.get("container_width_pt", 200.0))
        ch = float(comp.get("container_height_pt", 48.0))
        fixed_h = bool(comp.get("fixed_height", False))
        max_lines = int(comp.get("max_lines", 0))
        allows_scaling = bool(comp.get("allows_scaling", True))
        lh_mult = float(comp.get("line_height_mult", 1.35))
        pad = float(comp.get("padding_pt", 8.0))

        if not allows_scaling:
            findings.append({
                "component_id": cid,
                "code": "FSC-001",
                "severity": "critical",
                "scale": 1.0,
                "message": "Component disables OS Dynamic Type / font scaling.",
            })

        scale_statuses: dict[str, str] = {}
        for sc in scale_list:
            key = f"{sc:.2f}x"
            eff_sc = sc if allows_scaling else 1.0
            m = compute_text_wrap_metrics(text, base_pt, cw, eff_sc, lh_mult, pad)
            issues: list[str] = []
            if max_lines > 0 and m["wrapped_lines"] > max_lines:
                issues.append("clipped")
                findings.append({
                    "component_id": cid,
                    "code": "FSC-002",
                    "severity": "high" if sc <= 1.5 else "warning",
                    "scale": sc,
                    "message": f"Needs {m['wrapped_lines']} lines (> max_lines {max_lines}) at {key}.",
                })
            if fixed_h and m["required_height_pt"] > ch:
                issues.append("overflow")
                findings.append({
                    "component_id": cid,
                    "code": "FSC-003",
                    "severity": "critical" if sc <= 1.5 else "high",
                    "scale": sc,
                    "message": f"Fixed height {ch:.1f}pt overflows (needs {m['required_height_pt']:.1f}pt) at {key}.",
                })
            if m["single_token_overflow"]:
                issues.append("token_break")
                findings.append({
                    "component_id": cid,
                    "code": "FSC-004",
                    "severity": "warning",
                    "scale": sc,
                    "message": f"Unbreakable token exceeds usable width {m['usable_width_pt']:.1f}pt at {key}.",
                })
            scale_statuses[key] = ",".join(issues) if issues else "ok"

        matrix.append({"id": cid, "allows_scaling": allows_scaling, "fixed_height": fixed_h, "scales": scale_statuses})

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "component_count": len(components),
        "scales": scale_list,
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "matrix": matrix,
        "findings": findings,
    }


def render_font_scale_report_md(
    components: list[dict[str, Any]],
    scales: list[float] | None = None,
) -> dict[str, Any]:
    """Generate a Markdown compatibility matrix across font scales."""
    audit = audit_font_scale_matrix(components, scales=scales)
    headers = [f"{s:.2f}x" for s in audit["scales"]]
    lines = [
        "# Mobile Font-Scale Accessibility Matrix",
        f"- **Status**: `{audit['status']}` (critical: {audit['critical_count']}, high: {audit['high_count']}, warning: {audit['warning_count']})",
        "",
        "| Component | " + " | ".join(headers) + " |",
        "| --- | " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in audit["matrix"]:
        vals = " | ".join(row["scales"][h] for h in headers)
        lines.append(f"| {row['id']} | {vals} |")
    return {
        "plugin_id": PLUGIN_ID,
        "status": audit["status"],
        "markdown_report": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-font-scale."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_font_scale_matrix":
        return audit_font_scale_matrix(**args)
    if name == "compute_text_wrap_metrics":
        return compute_text_wrap_metrics(**args)
    if name == "suggest_container_bounds":
        return suggest_container_bounds(**args)
    if name == "render_font_scale_report_md":
        return render_font_scale_report_md(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile Dynamic Type and font-scale QA auditor.")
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
