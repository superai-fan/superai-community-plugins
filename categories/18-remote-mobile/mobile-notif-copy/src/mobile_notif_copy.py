"""iOS/Android Push Copy Truncation & CTA QA - stdlib only.

Audits push notification titles, subtitles, bodies, and CTA labels against
iOS Lock Screen and Android shade EN/CJK display-width budgets, flags hype/spam
patterns, and exports zero-CDN HTML preview cards.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-mobile-notif-copy"

# Width budgets measured in standard Latin column units (CJK wide char = 2 units)
SURFACE_BUDGETS: dict[str, dict[str, int]] = {
    "ios_lock_compact": {"title": 36, "subtitle": 34, "body": 88},
    "ios_expanded": {"title": 56, "subtitle": 50, "body": 180},
    "android_compact": {"title": 38, "subtitle": 32, "body": 80},
    "android_expanded": {"title": 60, "subtitle": 48, "body": 210},
}

_VAGUE_CTAS = {"ok", "click", "click here", "go", "tap", "here", "yes", "open", "查看", "点击", "确定"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_push_copy",
        "description": "Audit push notification title, subtitle, body, and CTA labels for truncation, urgency spam, and clarity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Notification title."},
                "subtitle": {"type": "string", "description": "Optional subtitle (primarily iOS)."},
                "body": {"type": "string", "description": "Notification body text."},
                "cta_label": {"type": "string", "description": "Optional primary action button label."},
                "cta_buttons": {"type": "array", "items": {"type": "string"}, "description": "Optional list of action button labels."},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "preview_surface_widths",
        "description": "Preview CJK/Latin width-aware truncation across iOS and Android compact and expanded surfaces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Notification title."},
                "subtitle": {"type": "string", "description": "Optional subtitle."},
                "body": {"type": "string", "description": "Notification body text."},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "measure_display_width",
        "description": "Measure visual column width (CJK=2, Latin=1) and approximate rendered pixel width of text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Input notification string."},
                "px_per_unit": {"type": "number", "description": "Approximate pixels per narrow unit (default 7.4)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "render_notif_preview_html",
        "description": "Render an escaped, zero-CDN mobile notification preview card in HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app_name": {"type": "string", "description": "Display app name (default PulseApp)."},
                "title": {"type": "string", "description": "Notification title."},
                "subtitle": {"type": "string", "description": "Optional subtitle."},
                "body": {"type": "string", "description": "Notification body text."},
                "cta_buttons": {"type": "array", "items": {"type": "string"}, "description": "Optional action button labels."},
            },
            "required": ["title", "body"],
        },
    },
]


def _char_width(ch: str) -> int:
    if unicodedata.combining(ch):
        return 0
    eaw = unicodedata.east_asian_width(ch)
    if eaw in ("W", "F"):
        return 2
    if ord(ch) >= 0x1F300:
        return 2
    return 1


def measure_display_width(text: str, px_per_unit: float = 7.4) -> dict[str, Any]:
    """Compute EN/CJK column units and approximate pixel width."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    units = sum(_char_width(ch) for ch in text)
    px = round(units * max(1.0, float(px_per_unit)), 1)
    cjk_chars = sum(1 for ch in text if _char_width(ch) == 2)
    return {
        "char_count": len(text),
        "display_units": units,
        "wide_char_count": cjk_chars,
        "approx_px": px,
    }


def _truncate_by_units(text: str, max_units: int) -> tuple[str, bool]:
    total = sum(_char_width(ch) for ch in text)
    if total <= max_units:
        return text, False
    acc = 0
    out: list[str] = []
    limit = max(1, max_units - 1)
    for ch in text:
        w = _char_width(ch)
        if acc + w > limit:
            break
        out.append(ch)
        acc += w
    return "".join(out).rstrip() + "…", True


def preview_surface_widths(
    title: str,
    body: str,
    subtitle: str = "",
) -> dict[str, Any]:
    """Generate width-aware truncation previews for iOS and Android surfaces."""
    t = str(title or "").strip()
    sub = str(subtitle or "").strip()
    b = str(body or "").strip()
    previews: dict[str, dict[str, Any]] = {}
    any_cut = False

    for surface, budget in SURFACE_BUDGETS.items():
        t_out, t_cut = _truncate_by_units(t, budget["title"])
        s_out, s_cut = _truncate_by_units(sub, budget["subtitle"]) if sub else ("", False)
        b_out, b_cut = _truncate_by_units(b, budget["body"])
        any_cut = any_cut or t_cut or s_cut or b_cut
        previews[surface] = {
            "title": t_out,
            "title_truncated": t_cut,
            "subtitle": s_out,
            "subtitle_truncated": s_cut,
            "body": b_out,
            "body_truncated": b_cut,
        }

    return {
        "title_units": measure_display_width(t)["display_units"],
        "subtitle_units": measure_display_width(sub)["display_units"],
        "body_units": measure_display_width(b)["display_units"],
        "any_truncated": any_cut,
        "surfaces": previews,
    }


def audit_push_copy(
    title: str,
    body: str,
    subtitle: str = "",
    cta_label: str = "",
    cta_buttons: list[str] | None = None,
) -> dict[str, Any]:
    """Audit push notification copy for truncation, spammy style, and CTA quality."""
    t = str(title or "").strip()
    sub = str(subtitle or "").strip()
    b = str(body or "").strip()
    findings: list[dict[str, str]] = []
    score = 100

    def _add(rule_id: str, severity: str, points: int, message: str) -> None:
        nonlocal score
        score = max(0, score - points)
        findings.append({"rule_id": rule_id, "severity": severity, "message": message})

    if not t:
        _add("MNC-001", "HIGH", 25, "Push title must not be empty.")
    if not b:
        _add("MNC-002", "HIGH", 20, "Push body must not be empty.")

    prev = preview_surface_widths(t, b, sub)
    if prev["surfaces"]["ios_lock_compact"]["title_truncated"]:
        _add("MNC-003", "MEDIUM", 10, f"Title ({prev['title_units']} units) truncates on iOS compact lock screen (budget 36).")
    if prev["surfaces"]["android_compact"]["body_truncated"]:
        _add("MNC-004", "LOW", 6, f"Body ({prev['body_units']} units) truncates on Android compact shade (budget 80).")

    exclamations = t.count("!") + b.count("!") + t.count("！") + b.count("！")
    if exclamations >= 3:
        _add("MNC-005", "MEDIUM", 8, f"Excessive exclamation marks ({exclamations}) look spammy and lower trust.")

    alpha_words = [w for w in re.findall(r"[A-Za-z]{4,}", t)]
    caps_words = [w for w in alpha_words if w.isupper()]
    if len(caps_words) >= 2:
        _add("MNC-006", "MEDIUM", 8, f"Multiple ALL-CAPS words in title ({caps_words}); prefer sentence case.")

    buttons = list(cta_buttons or [])
    if cta_label.strip():
        buttons.insert(0, cta_label.strip())
    if len(buttons) > 3:
        _add("MNC-007", "MEDIUM", 6, f"Too many CTA buttons ({len(buttons)}); mobile shades support at most 3.")
    for btn in buttons:
        clean_btn = str(btn).strip()
        if clean_btn.lower() in _VAGUE_CTAS:
            _add("MNC-008", "LOW", 5, f"CTA label '{clean_btn}' is vague; use a specific verb (e.g. 'Review Order').")
        if measure_display_width(clean_btn)["display_units"] > 18:
            _add("MNC-009", "MEDIUM", 6, f"CTA label '{clean_btn}' exceeds compact button width (18 units).")

    high_count = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "passed": high_count == 0,
        "score": score,
        "high_count": high_count,
        "preview": prev["surfaces"]["ios_lock_compact"],
        "findings": findings,
    }


def render_notif_preview_html(
    title: str,
    body: str,
    app_name: str = "PulseApp",
    subtitle: str = "",
    cta_buttons: list[str] | None = None,
) -> dict[str, Any]:
    """Render an escaped zero-CDN mobile notification HTML preview card."""
    prev = preview_surface_widths(title, body, subtitle)["surfaces"]["ios_lock_compact"]
    btns = "".join(
        f'<span class="mnc-btn">{html.escape(str(lbl))}</span>'
        for lbl in (cta_buttons or [])[:3]
    )
    sub_html = f'<div class="mnc-sub">{html.escape(prev["subtitle"])}</div>' if prev["subtitle"] else ""
    card = (
        '<div class="mnc-card" style="max-width:360px;padding:12px 14px;border-radius:16px;'
        'background:#ffffff;border:1px solid #d9e2ec;font-family:sans-serif;color:#102a43;">'
        f'<div class="mnc-app" style="font-size:11px;font-weight:700;color:#486581;">{html.escape(str(app_name))}</div>'
        f'<div class="mnc-title" style="font-size:15px;font-weight:700;margin-top:2px;">{html.escape(prev["title"])}</div>'
        f"{sub_html}"
        f'<div class="mnc-body" style="font-size:13px;line-height:1.4;margin-top:4px;">{html.escape(prev["body"])}</div>'
        + (f'<div class="mnc-actions" style="display:flex;gap:8px;margin-top:10px;font-size:12px;font-weight:600;">{btns}</div>' if btns else "")
        + "</div>"
    )
    return {"zero_cdn": True, "html": card}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_push_copy":
        return audit_push_copy(
            title=args["title"],
            body=args["body"],
            subtitle=args.get("subtitle", ""),
            cta_label=args.get("cta_label", ""),
            cta_buttons=args.get("cta_buttons"),
        )
    if name == "preview_surface_widths":
        return preview_surface_widths(
            title=args["title"],
            body=args["body"],
            subtitle=args.get("subtitle", ""),
        )
    if name == "measure_display_width":
        return measure_display_width(text=args["text"], px_per_unit=args.get("px_per_unit", 7.4))
    if name == "render_notif_preview_html":
        return render_notif_preview_html(
            title=args["title"],
            body=args["body"],
            app_name=args.get("app_name", "PulseApp"),
            subtitle=args.get("subtitle", ""),
            cta_buttons=args.get("cta_buttons"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="iOS/Android Push Copy Truncation & CTA QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
