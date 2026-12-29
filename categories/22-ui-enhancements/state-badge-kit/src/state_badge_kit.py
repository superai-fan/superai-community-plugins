"""Pure-stdlib semantic status badge, KPI delta pill, progress stepper SVG/HTML kit, and WCAG contrast verifier."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-state-badge-kit"

# Carefully tuned high-contrast palettes (all >= 4.5:1 AA text contrast)
_TONE_PALETTES: dict[str, dict[str, tuple[str, str, str]]] = {
    "success": {
        "soft": ("#065f46", "#d1fae5", "#6ee7b7"),
        "solid": ("#ffffff", "#047857", "#047857"),
        "outline": ("#065f46", "#ffffff", "#059669"),
    },
    "warning": {
        "soft": ("#78350f", "#fef3c7", "#fcd34d"),
        "solid": ("#ffffff", "#b45309", "#b45309"),
        "outline": ("#78350f", "#ffffff", "#d97706"),
    },
    "error": {
        "soft": ("#7f1d1d", "#fee2e2", "#fca5a5"),
        "solid": ("#ffffff", "#b91c1c", "#b91c1c"),
        "outline": ("#7f1d1d", "#ffffff", "#dc2626"),
    },
    "info": {
        "soft": ("#1e3a8a", "#dbeafe", "#93c5fd"),
        "solid": ("#ffffff", "#1d4ed8", "#1d4ed8"),
        "outline": ("#1e3a8a", "#ffffff", "#2563eb"),
    },
    "pending": {
        "soft": ("#3730a3", "#e0e7ff", "#a5b4fc"),
        "solid": ("#ffffff", "#4338ca", "#4338ca"),
        "outline": ("#3730a3", "#ffffff", "#4f46e5"),
    },
    "neutral": {
        "soft": ("#1e293b", "#f1f5f9", "#cbd5e1"),
        "solid": ("#ffffff", "#334155", "#334155"),
        "outline": ("#1e293b", "#ffffff", "#64748b"),
    },
}

_TONE_GLYPHS: dict[str, str] = {
    "success": "✓",
    "warning": "!",
    "error": "×",
    "info": "i",
    "pending": "◌",
    "neutral": "•",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_status_badge",
        "description": "Generate accessible zero-CDN HTML and SVG status badge markup with contrast check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "tone": {"type": "string", "enum": list(_TONE_PALETTES.keys()), "default": "neutral"},
                "variant": {"type": "string", "enum": ["soft", "solid", "outline"], "default": "soft"},
                "show_icon": {"type": "boolean", "default": True},
            },
            "required": ["label"],
        },
    },
    {
        "name": "render_kpi_delta_pill",
        "description": "Compute KPI percentage delta and polarity-aware accessible HTML/SVG pill.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current": {"type": "number"},
                "previous": {"type": "number"},
                "label": {"type": "string", "default": "Metric"},
                "polarity": {"type": "string", "enum": ["higher_is_better", "lower_is_better"], "default": "higher_is_better"},
            },
            "required": ["current", "previous"],
        },
    },
    {
        "name": "render_progress_stepper",
        "description": "Render an accessible horizontal progress stepper in HTML or inline SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "string"}},
                "current_index": {"type": "integer", "minimum": 0, "default": 0},
                "format": {"type": "string", "enum": ["html", "svg"], "default": "html"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "verify_badge_contrast",
        "description": "Verify WCAG 2.1 luminance contrast ratio for badge foreground/background hex colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fg": {"type": "string"},
                "bg": {"type": "string"},
            },
            "required": ["fg", "bg"],
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) == 3 and re.fullmatch(r"[0-9a-fA-F]{3}", cleaned):
        cleaned = "".join(c * 2 for c in cleaned)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        raise ValueError(f"Invalid hex color: '{color}'")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _luminance(color: str) -> float:
    r, g, b = _parse_hex(color)
    channels = []
    for ch in (r, g, b):
        s = ch / 255.0
        channels.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    return round((max(l1, l2) + 0.05) / (min(l1, l2) + 0.05), 2)


def verify_badge_contrast(fg: str, bg: str) -> dict[str, Any]:
    """Check WCAG 2.1 contrast ratio and suggest an accessible foreground if needed."""
    ratio = _contrast(fg, bg)
    dark_ratio = _contrast("#0f172a", bg)
    light_ratio = _contrast("#ffffff", bg)
    best_fg = "#0f172a" if dark_ratio >= light_ratio else "#ffffff"
    return {
        "fg": fg,
        "bg": bg,
        "contrast_ratio": ratio,
        "passes_aa": ratio >= 4.5,
        "passes_aaa": ratio >= 7.0,
        "suggested_fg": None if ratio >= 4.5 else best_fg,
    }


def _estimate_pill_width(text: str) -> int:
    w = 0.0
    for ch in text:
        w += 12.5 if ("\u4e00" <= ch <= "\u9fff") else 7.2
    return max(56, int(w) + 28)


def render_status_badge(
    label: str,
    tone: str = "neutral",
    variant: str = "soft",
    show_icon: bool = True,
) -> dict[str, Any]:
    """Render an accessible status badge as both HTML and standalone inline SVG."""
    if not isinstance(label, str) or not label.strip():
        raise ValueError("label must be a non-empty string")
    if tone not in _TONE_PALETTES:
        raise ValueError(f"Unsupported tone '{tone}'")
    if variant not in {"soft", "solid", "outline"}:
        raise ValueError(f"Unsupported variant '{variant}'")

    fg, bg, border = _TONE_PALETTES[tone][variant]
    glyph = _TONE_GLYPHS[tone]
    contrast_info = verify_badge_contrast(fg, bg)
    safe_label = html.escape(label.strip())
    icon_html = f'<span aria-hidden="true" style="margin-right:4px;font-weight:700">{glyph}</span>' if show_icon else ""
    html_pill = (
        f'<span class="ui-badge" role="status" '
        f'style="display:inline-flex;align-items:center;padding:2px 10px;border-radius:999px;'
        f'font-size:12px;font-weight:600;line-height:1.4;color:{fg};background:{bg};'
        f'border:1px solid {border}">{icon_html}{safe_label}</span>'
    )

    full_text = f"{glyph} {label.strip()}" if show_icon else label.strip()
    width = _estimate_pill_width(full_text)
    svg_pill = (
        f'<svg role="img" aria-label="{html.escape(tone)}: {safe_label}" '
        f'width="{width}" height="24" viewBox="0 0 {width} 24">'
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="23" rx="11.5" fill="{bg}" stroke="{border}"/>'
        f'<text x="{width / 2:.1f}" y="16" text-anchor="middle" fill="{fg}" '
        f'font-family="system-ui,sans-serif" font-size="12" font-weight="600">{html.escape(full_text)}</text>'
        "</svg>"
    )
    return {
        "label": label.strip(),
        "tone": tone,
        "variant": variant,
        "contrast": contrast_info,
        "html": html_pill,
        "svg": svg_pill,
    }


def render_kpi_delta_pill(
    current: float,
    previous: float,
    label: str = "Metric",
    polarity: str = "higher_is_better",
) -> dict[str, Any]:
    """Render a KPI delta pill reflecting value direction and semantic polarity."""
    if polarity not in {"higher_is_better", "lower_is_better"}:
        raise ValueError("polarity must be 'higher_is_better' or 'lower_is_better'")
    diff = float(current) - float(previous)
    if previous == 0:
        pct_text = "N/A" if diff == 0 else ("+∞%" if diff > 0 else "-∞%")
        pct_val = None
    else:
        pct_val = round((diff / abs(float(previous))) * 100.0, 1)
        pct_text = f"{'+' if pct_val > 0 else ''}{pct_val}%"

    if abs(diff) < 1e-9:
        direction = "flat"
        tone = "neutral"
        arrow = "→"
    elif diff > 0:
        direction = "up"
        tone = "success" if polarity == "higher_is_better" else "error"
        arrow = "↑"
    else:
        direction = "down"
        tone = "error" if polarity == "higher_is_better" else "success"
        arrow = "↓"

    badge = render_status_badge(f"{arrow} {pct_text}", tone=tone, variant="soft", show_icon=False)
    aria = f"{label}: {direction} {pct_text} compared to previous ({previous} to {current})"
    return {
        "label": label,
        "current": current,
        "previous": previous,
        "delta": round(diff, 4),
        "delta_pct": pct_val,
        "direction": direction,
        "polarity": polarity,
        "tone": tone,
        "aria_summary": aria,
        "html": badge["html"],
        "svg": badge["svg"],
    }


def render_progress_stepper(
    steps: list[str],
    current_index: int = 0,
    fmt: str = "html",
) -> dict[str, Any]:
    """Render an accessible horizontal progress stepper in HTML or SVG."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    if fmt not in {"html", "svg"}:
        raise ValueError("format must be 'html' or 'svg'")
    clamped = max(0, min(len(steps) - 1, int(current_index)))

    if fmt == "html":
        items: list[str] = []
        for idx, step in enumerate(steps):
            safe = html.escape(str(step))
            if idx < clamped:
                state = "complete"
                marker = "✓"
                color = "#047857"
                cur_attr = ""
            elif idx == clamped:
                state = "current"
                marker = str(idx + 1)
                color = "#1d4ed8"
                cur_attr = ' aria-current="step"'
            else:
                state = "upcoming"
                marker = str(idx + 1)
                color = "#64748b"
                cur_attr = ""
            items.append(
                f'<li data-state="{state}"{cur_attr} style="display:flex;align-items:center;gap:6px;color:{color};font-weight:{"700" if state == "current" else "500"}">'
                f'<span aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:999px;border:2px solid {color};font-size:12px">{marker}</span>'
                f"<span>{safe}</span></li>"
            )
        markup = (
            '<nav aria-label="Progress"><ol style="display:flex;flex-wrap:wrap;gap:18px;list-style:none;margin:0;padding:0;font-family:system-ui,sans-serif;font-size:13px">'
            + "".join(items)
            + "</ol></nav>"
        )
        return {"format": "html", "step_count": len(steps), "current_index": clamped, "markup": markup}

    step_w = 130
    width = max(step_w, len(steps) * step_w)
    elems: list[str] = []
    for idx, step in enumerate(steps):
        cx = 40 + idx * step_w
        cy = 28
        if idx < len(steps) - 1:
            line_col = "#047857" if idx < clamped else "#cbd5e1"
            elems.append(f'<line x1="{cx + 14}" y1="{cy}" x2="{cx + step_w - 14}" y2="{cy}" stroke="{line_col}" stroke-width="2"/>')
        if idx < clamped:
            fill, stroke, txt_col, glyph = "#047857", "#047857", "#ffffff", "✓"
        elif idx == clamped:
            fill, stroke, txt_col, glyph = "#1d4ed8", "#1d4ed8", "#ffffff", str(idx + 1)
        else:
            fill, stroke, txt_col, glyph = "#ffffff", "#64748b", "#334155", str(idx + 1)
        elems.append(f'<circle cx="{cx}" cy="{cy}" r="14" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        elems.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="{txt_col}" font-family="system-ui,sans-serif" font-size="12" font-weight="700">{glyph}</text>')
        elems.append(f'<text x="{cx}" y="60" text-anchor="middle" fill="#0f172a" font-family="system-ui,sans-serif" font-size="12">{html.escape(str(step))}</text>')

    svg = (
        f'<svg role="img" aria-label="Progress step {clamped + 1} of {len(steps)}" '
        f'viewBox="0 0 {width} 76" width="100%" style="max-width:{width}px;display:block">'
        + "".join(elems)
        + "</svg>"
    )
    return {"format": "svg", "step_count": len(steps), "current_index": clamped, "markup": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-state-badge-kit."""
    args = arguments or {}
    if name == "render_status_badge":
        if "label" not in args:
            raise ValueError("Missing required argument: label")
        return render_status_badge(
            str(args["label"]),
            tone=str(args.get("tone", "neutral")),
            variant=str(args.get("variant", "soft")),
            show_icon=bool(args.get("show_icon", True)),
        )
    if name == "render_kpi_delta_pill":
        if "current" not in args or "previous" not in args:
            raise ValueError("Missing required arguments: current, previous")
        return render_kpi_delta_pill(
            float(args["current"]),
            float(args["previous"]),
            label=str(args.get("label", "Metric")),
            polarity=str(args.get("polarity", "higher_is_better")),
        )
    if name == "render_progress_stepper":
        if "steps" not in args:
            raise ValueError("Missing required argument: steps")
        return render_progress_stepper(
            args["steps"],
            current_index=int(args.get("current_index", 0)),
            fmt=str(args.get("format", "html")),
        )
    if name == "verify_badge_contrast":
        if "fg" not in args or "bg" not in args:
            raise ValueError("Missing required arguments: fg, bg")
        return verify_badge_contrast(str(args["fg"]), str(args["bg"]))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Semantic Status Pill, Tag & Stepper SVG Kit")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
