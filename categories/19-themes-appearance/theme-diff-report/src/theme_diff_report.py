"""Before/After Theme Visual Token Diff HTML.

Clean-room pure Python 3.12 stdlib tool comparing before/after hex theme token
maps with CIE76 Delta-E, lightness/hue shifts, WCAG contrast regressions, and
zero-CDN side-by-side HTML swatch diff reports.
"""

from __future__ import annotations

import argparse
import colorsys
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-theme-diff-report"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_theme_palettes",
        "description": "Diff two theme hex token dicts computing Delta-E, lightness/hue shifts, and WCAG contrast deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object", "additionalProperties": {"type": "string"}},
                "after": {"type": "object", "additionalProperties": {"type": "string"}},
                "reference_bg": {"type": "string", "description": "Background hex for WCAG contrast comparison (default #ffffff)."},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "render_diff_html",
        "description": "Render a zero-CDN, zero-JS side-by-side HTML swatch diff report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object", "additionalProperties": {"type": "string"}},
                "after": {"type": "object", "additionalProperties": {"type": "string"}},
                "reference_bg": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "render_diff_markdown",
        "description": "Export a Markdown theme diff table highlighting added, removed, and contrast-regressed tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object", "additionalProperties": {"type": "string"}},
                "after": {"type": "object", "additionalProperties": {"type": "string"}},
                "reference_bg": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "measure_color_shift",
        "description": "Compute CIE76 Delta-E, lightness delta, and hue delta between two hex colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
]


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _parse_hex(color: str) -> tuple[float, float, float]:
    if not isinstance(color, str):
        raise ValueError("Hex color must be a string.")
    raw = color.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raise ValueError(f"Invalid hex color: {color!r}")
    try:
        return (int(raw[0:2], 16) / 255.0, int(raw[2:4], 16) / 255.0, int(raw[4:6], 16) / 255.0)
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(int(round(_clamp01(c) * 255.0)) for c in rgb))


def _srgb_to_lin(c: float) -> float:
    x = _clamp01(c)
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def _luminance(hex_color: str) -> float:
    r, g, b = (_srgb_to_lin(ch) for ch in _parse_hex(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _rgb_to_lab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_lin(ch) for ch in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    delta = 6.0 / 29.0
    d3 = delta ** 3
    fac = 1.0 / (3.0 * delta * delta)
    fx = x ** (1.0 / 3.0) if x > d3 else fac * x + 4.0 / 29.0
    fy = y ** (1.0 / 3.0) if y > d3 else fac * y + 4.0 / 29.0
    fz = z ** (1.0 / 3.0) if z > d3 else fac * z + 4.0 / 29.0
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def measure_color_shift(before: str, after: str) -> dict[str, Any]:
    """Compute perceptual Delta-E, lightness delta, and hue delta between two hex colors."""
    rgb_a = _parse_hex(before)
    rgb_b = _parse_hex(after)
    la, aa, ba = _rgb_to_lab(rgb_a)
    lb, ab, bb = _rgb_to_lab(rgb_b)
    de = math.sqrt((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2)

    ha, _, _ = colorsys.rgb_to_hls(*rgb_a)
    hb, _, _ = colorsys.rgb_to_hls(*rgb_b)
    hue_delta = ((hb - ha) * 360.0 + 180.0) % 360.0 - 180.0
    return {
        "before": _rgb_to_hex(rgb_a),
        "after": _rgb_to_hex(rgb_b),
        "delta_e": round(de, 2),
        "lightness_delta": round(lb - la, 2),
        "hue_delta_deg": round(hue_delta, 1),
    }


def diff_theme_palettes(
    before: dict[str, str],
    after: dict[str, str],
    reference_bg: str = "#ffffff",
) -> dict[str, Any]:
    """Diff two named hex token maps with contrast regression classification."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after must be hex token dicts.")
    bg_norm = _rgb_to_hex(_parse_hex(reference_bg))
    all_keys = sorted(set(before.keys()) | set(after.keys()))
    rows: list[dict[str, Any]] = []
    counts = {"added": 0, "removed": 0, "unchanged": 0, "improved": 0, "regressed": 0, "shifted": 0}

    for key in all_keys:
        if key not in before:
            hx_after = _rgb_to_hex(_parse_hex(after[key]))
            counts["added"] += 1
            rows.append({
                "token": key,
                "status": "added",
                "before": None,
                "after": hx_after,
                "delta_e": None,
                "contrast_before": None,
                "contrast_after": round(_contrast(hx_after, bg_norm), 2),
            })
            continue
        if key not in after:
            hx_before = _rgb_to_hex(_parse_hex(before[key]))
            counts["removed"] += 1
            rows.append({
                "token": key,
                "status": "removed",
                "before": hx_before,
                "after": None,
                "delta_e": None,
                "contrast_before": round(_contrast(hx_before, bg_norm), 2),
                "contrast_after": None,
            })
            continue

        shift = measure_color_shift(before[key], after[key])
        c_before = round(_contrast(shift["before"], bg_norm), 2)
        c_after = round(_contrast(shift["after"], bg_norm), 2)
        c_delta = round(c_after - c_before, 2)

        if shift["before"] == shift["after"]:
            status = "unchanged"
        elif c_before >= 4.5 and c_after < 4.5:
            status = "regressed"
        elif c_before < 4.5 and c_after >= 4.5:
            status = "improved"
        else:
            status = "shifted"
        counts[status] += 1
        rows.append({
            "token": key,
            "status": status,
            "before": shift["before"],
            "after": shift["after"],
            "delta_e": shift["delta_e"],
            "lightness_delta": shift["lightness_delta"],
            "hue_delta_deg": shift["hue_delta_deg"],
            "contrast_before": c_before,
            "contrast_after": c_after,
            "contrast_delta": c_delta,
        })

    return {
        "reference_bg": bg_norm,
        "total_tokens": len(all_keys),
        "counts": counts,
        "has_regressions": counts["regressed"] > 0,
        "rows": rows,
    }


def render_diff_html(
    before: dict[str, str],
    after: dict[str, str],
    reference_bg: str = "#ffffff",
    title: str = "Theme Token Diff Report",
) -> dict[str, Any]:
    """Render a standalone zero-CDN, zero-JS HTML side-by-side swatch diff report."""
    diff = diff_theme_palettes(before, after, reference_bg=reference_bg)
    safe_title = html.escape(title.strip() or "Theme Token Diff Report")
    badge_colors = {
        "added": "#15803d",
        "removed": "#b91c1c",
        "improved": "#0369a1",
        "regressed": "#991b1b",
        "shifted": "#b45309",
        "unchanged": "#475569",
    }
    tr_list: list[str] = []
    for row in diff["rows"]:
        tok = html.escape(row["token"])
        st = row["status"]
        b_cell = (
            f'<div class="sw" style="background:{row["before"]};"></div><code>{row["before"]}</code>'
            if row["before"]
            else "<em>—</em>"
        )
        a_cell = (
            f'<div class="sw" style="background:{row["after"]};"></div><code>{row["after"]}</code>'
            if row["after"]
            else "<em>—</em>"
        )
        de_txt = f"{row['delta_e']:.1f}" if row["delta_e"] is not None else "—"
        cb = f"{row['contrast_before']:.2f}" if row["contrast_before"] is not None else "—"
        ca = f"{row['contrast_after']:.2f}" if row["contrast_after"] is not None else "—"
        tr_list.append(
            f"<tr><td><code>{tok}</code></td>"
            f'<td><span class="badge" style="background:{badge_colors[st]};">{st}</span></td>'
            f"<td>{b_cell}</td><td>{a_cell}</td>"
            f"<td>{de_txt}</td><td>{cb} → {ca}</td></tr>"
        )
    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{safe_title}</title>",
        "  <style>",
        "    body { font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }",
        "    table { width: 100%; border-collapse: collapse; background: #ffffff; border: 1px solid #cbd5e1; }",
        "    th, td { padding: 8px 10px; border-bottom: 1px solid #e2e8f0; text-align: left; font-size: 13px; }",
        "    th { background: #f1f5f9; }",
        "    .sw { display: inline-block; width: 20px; height: 20px; border-radius: 4px; border: 1px solid rgba(15,23,42,0.15); vertical-align: middle; margin-right: 6px; }",
        "    .badge { color: #ffffff; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }",
        "  </style>",
        "</head>",
        "<body>",
        f"  <h1>{safe_title}</h1>",
        f"  <p>Ref BG: <code>{diff['reference_bg']}</code> | Regressions: {diff['counts']['regressed']} | Improved: {diff['counts']['improved']} | Shifted: {diff['counts']['shifted']}</p>",
        "  <table><thead><tr><th>Token</th><th>Status</th><th>Before</th><th>After</th><th>Delta-E</th><th>WCAG Ratio</th></tr></thead>",
        f"  <tbody>{''.join(tr_list)}</tbody></table>",
        "</body>",
        "</html>",
    ])
    return {
        "has_regressions": diff["has_regressions"],
        "byte_length": len(doc.encode("utf-8")),
        "html": doc,
    }


def render_diff_markdown(
    before: dict[str, str],
    after: dict[str, str],
    reference_bg: str = "#ffffff",
) -> dict[str, Any]:
    """Export a concise Markdown table summarizing the theme token diff."""
    diff = diff_theme_palettes(before, after, reference_bg=reference_bg)
    lines = [
        "# Theme Token Diff",
        "",
        f"- **Reference BG**: `{diff['reference_bg']}`",
        f"- **Counts**: {json.dumps(diff['counts'])}",
        "",
        "| Token | Status | Before | After | Delta-E | Contrast |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in diff["rows"]:
        de = f"{row['delta_e']:.1f}" if row["delta_e"] is not None else "-"
        cb = f"{row['contrast_before']:.2f}" if row["contrast_before"] is not None else "-"
        ca = f"{row['contrast_after']:.2f}" if row["contrast_after"] is not None else "-"
        lines.append(f"| `{row['token']}` | {row['status']} | `{row['before'] or '-'}` | `{row['after'] or '-'}` | {de} | {cb} -> {ca} |")
    return {"has_regressions": diff["has_regressions"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "diff_theme_palettes":
            data = diff_theme_palettes(
                before=args["before"],
                after=args["after"],
                reference_bg=args.get("reference_bg", "#ffffff"),
            )
        elif name == "render_diff_html":
            data = render_diff_html(
                before=args["before"],
                after=args["after"],
                reference_bg=args.get("reference_bg", "#ffffff"),
                title=args.get("title", "Theme Token Diff Report"),
            )
        elif name == "render_diff_markdown":
            data = render_diff_markdown(
                before=args["before"],
                after=args["after"],
                reference_bg=args.get("reference_bg", "#ffffff"),
            )
        elif name == "measure_color_shift":
            data = measure_color_shift(before=args["before"], after=args["after"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Before/After Theme Visual Token Diff HTML CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
