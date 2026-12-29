"""Pure-stdlib GSM-7 vs UCS-2/UTF-16 SMS encoding and segment calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

PLUGIN_ID = "superai-sms-segment-calc"

GSM7_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ "
    "!\"#¤%&'()*+,-./0123456789:;<=>?¡"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿"
    "abcdefghijklmnopqrstuvwxyzäöñüà"
)

GSM7_EXT = set("^{}\\[~]|€\f")

TRANSLITERATION_MAP: dict[str, str] = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2026": "...",
    "\u00a0": " ",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_sms_segments",
        "description": "Analyze GSM-7 vs UCS-2 encoding, code units, multipart segment count, and remaining capacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "find_ucs2_triggers",
        "description": "Pinpoint characters forcing UCS-2 encoding and GSM-7 2-septet extension escapes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "suggest_gsm7_transliteration",
        "description": "Replace smart punctuation with GSM-7 equivalents and report segment savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "estimate_sms_campaign_cost",
        "description": "Estimate total billable segments and spend for an SMS campaign.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "recipients": {"type": "integer", "minimum": 1},
                "cost_per_segment": {"type": "number"},
                "currency": {"type": "string"},
            },
            "required": ["text", "recipients"],
        },
    },
    {
        "name": "render_sms_report_markdown",
        "description": "Render a concise Markdown SMS encoding and campaign cost card.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "recipients": {"type": "integer", "minimum": 1},
                "cost_per_segment": {"type": "number"},
                "title": {"type": "string"},
            },
            "required": ["text"],
        },
    },
]


def _is_gsm7_compatible(text: str) -> bool:
    return all(ch in GSM7_BASIC or ch in GSM7_EXT for ch in text)


def _utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def analyze_sms_segments(text: str) -> dict[str, Any]:
    """Determine SMS encoding, code-unit count, multipart segments, and free capacity."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not text:
        return {
            "encoding": "GSM-7",
            "char_count": 0,
            "code_units": 0,
            "ext_escape_count": 0,
            "segments": 0,
            "per_segment_limit": 160,
            "remaining_units": 160,
            "overhead_units": 0,
        }

    if _is_gsm7_compatible(text):
        encoding = "GSM-7"
        ext_count = sum(1 for ch in text if ch in GSM7_EXT)
        units = len(text) + ext_count
        single_cap, concat_cap = 160, 153
    else:
        encoding = "UCS-2"
        ext_count = 0
        units = _utf16_units(text)
        single_cap, concat_cap = 70, 67

    if units <= single_cap:
        segments = 1
        per_seg = single_cap
        remaining = single_cap - units
        overhead = 0
    else:
        segments = math.ceil(units / concat_cap)
        per_seg = concat_cap
        remaining = segments * concat_cap - units
        overhead = segments * (single_cap - concat_cap)

    return {
        "encoding": encoding,
        "char_count": len(text),
        "code_units": units,
        "ext_escape_count": ext_count,
        "segments": segments,
        "per_segment_limit": per_seg,
        "remaining_units": remaining,
        "overhead_units": overhead,
    }


def find_ucs2_triggers(text: str) -> dict[str, Any]:
    """Pinpoint non-GSM-7 characters and GSM-7 extension 2-septet escape characters."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    ucs2_hits: list[dict[str, Any]] = []
    ext_hits: list[dict[str, Any]] = []

    for idx, ch in enumerate(text):
        if ch in GSM7_EXT:
            ext_hits.append({"index": idx, "char": ch, "codepoint": f"U+{ord(ch):04X}", "septets": 2})
        elif ch not in GSM7_BASIC:
            ucs2_hits.append({
                "index": idx,
                "char": ch,
                "codepoint": f"U+{ord(ch):04X}",
                "utf16_units": 2 if ord(ch) > 0xFFFF else 1,
                "suggested_replacement": TRANSLITERATION_MAP.get(ch),
            })

    return {
        "forces_ucs2": len(ucs2_hits) > 0,
        "ucs2_trigger_count": len(ucs2_hits),
        "ext_escape_count": len(ext_hits),
        "ucs2_triggers": ucs2_hits,
        "ext_escapes": ext_hits,
    }


def suggest_gsm7_transliteration(text: str) -> dict[str, Any]:
    """Replace common typographic punctuation with GSM-7 equivalents and compare segments."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    before = analyze_sms_segments(text)
    replaced_count = 0
    chars: list[str] = []
    for ch in text:
        if ch in TRANSLITERATION_MAP:
            chars.append(TRANSLITERATION_MAP[ch])
            replaced_count += 1
        else:
            chars.append(ch)
    optimized = "".join(chars)
    after = analyze_sms_segments(optimized)
    return {
        "original_encoding": before["encoding"],
        "optimized_encoding": after["encoding"],
        "original_segments": before["segments"],
        "optimized_segments": after["segments"],
        "segments_saved": before["segments"] - after["segments"],
        "replacements_made": replaced_count,
        "optimized_text": optimized,
        "still_has_ucs2": after["encoding"] == "UCS-2",
    }


def estimate_sms_campaign_cost(
    text: str,
    recipients: int,
    cost_per_segment: float = 0.0079,
    currency: str = "USD",
) -> dict[str, Any]:
    """Estimate total billable SMS segments and spend across recipients."""
    rec = int(recipients)
    if rec <= 0:
        raise ValueError("recipients must be positive")
    rate = Decimal(str(cost_per_segment))
    if rate < 0:
        raise ValueError("cost_per_segment cannot be negative")
    info = analyze_sms_segments(text)
    total_segments = info["segments"] * rec
    total_cost = (Decimal(str(total_segments)) * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    translit = suggest_gsm7_transliteration(text)
    opt_segments = translit["optimized_segments"] * rec
    opt_cost = (Decimal(str(opt_segments)) * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    savings = (total_cost - opt_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "currency": currency,
        "encoding": info["encoding"],
        "segments_per_message": info["segments"],
        "recipients": rec,
        "total_segments": total_segments,
        "cost_per_segment": float(rate),
        "total_cost": float(total_cost),
        "optimized_total_cost": float(opt_cost),
        "potential_savings": float(savings),
    }


def render_sms_report_markdown(
    text: str,
    recipients: int = 1000,
    cost_per_segment: float = 0.0079,
    title: str = "SMS Segment Analysis",
) -> dict[str, Any]:
    """Render a concise Markdown SMS encoding and campaign cost card."""
    info = analyze_sms_segments(text)
    trig = find_ucs2_triggers(text)
    cost = estimate_sms_campaign_cost(text, recipients=recipients, cost_per_segment=cost_per_segment)
    lines = [
        f"# {title}",
        "",
        f"- Encoding: `{info['encoding']}` | Code Units: {info['code_units']} | Segments: {info['segments']} | Remaining: {info['remaining_units']}",
        f"- UCS-2 Triggers: {trig['ucs2_trigger_count']} | Ext Escapes: {trig['ext_escape_count']}",
        f"- Campaign ({cost['recipients']} recipients): {cost['total_segments']} segments | Est Cost: ${cost['total_cost']:.2f} (Savings: ${cost['potential_savings']:.2f})",
    ]
    return {"format": "markdown", "content": "\n".join(lines), "segments": info["segments"]}


_HANDLERS = {
    "analyze_sms_segments": analyze_sms_segments,
    "find_ucs2_triggers": find_ucs2_triggers,
    "suggest_gsm7_transliteration": suggest_gsm7_transliteration,
    "estimate_sms_campaign_cost": estimate_sms_campaign_cost,
    "render_sms_report_markdown": render_sms_report_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GSM-7 vs UCS-2 SMS segment calculator")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
