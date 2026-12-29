"""Pure-Python EN/ZH narration script normalizer for numbers, currencies, dates, versions, and units."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-voice-pronoun-qa"

_MONTHS_EN = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

_UNITS_EN = {
    "gb": "gigabytes",
    "mb": "megabytes",
    "kb": "kilobytes",
    "tb": "terabytes",
    "ms": "milliseconds",
    "khz": "kilohertz",
    "hz": "hertz",
    "ghz": "gigahertz",
    "mhz": "megahertz",
    "km": "kilometers",
    "cm": "centimeters",
    "mm": "millimeters",
    "kg": "kilograms",
    "db": "decibels",
    "dbfs": "decibels relative to full scale",
}

_UNITS_ZH = {
    "gb": "G字节",
    "mb": "兆字节",
    "kb": "千字节",
    "tb": "T字节",
    "ms": "毫秒",
    "khz": "千赫兹",
    "hz": "赫兹",
    "ghz": "吉赫兹",
    "mhz": "兆赫兹",
    "km": "公里",
    "cm": "厘米",
    "mm": "毫米",
    "kg": "公斤",
    "db": "分贝",
    "dbfs": "分贝满刻度",
}

_CURRENCY_EN = {"$": "dollars", "€": "euros", "£": "pounds", "¥": "yuan"}
_CURRENCY_ZH = {"$": "美元", "€": "欧元", "£": "英镑", "¥": "元"}
_SCALE_EN = {"K": "thousand", "M": "million", "B": "billion", "T": "trillion"}
_SCALE_ZH = {"K": "千", "M": "百万", "B": "十亿", "T": "万亿"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_script_for_tts",
        "description": "Expand currencies, ISO dates, percentages, software versions, and units into speakable EN/ZH narration text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "language": {"type": "string", "enum": ["auto", "en", "zh"], "default": "auto"},
                "glossary": {"type": "object"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "find_unspoken_tokens",
        "description": "Scan a script for currencies, dates, percentages, versions, and unit expressions needing normalization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "build_pronunciation_checklist",
        "description": "Generate a before/after expansion table for voice-talent and TTS QA review.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "language": {"type": "string", "enum": ["auto", "en", "zh"], "default": "auto"},
                "glossary": {"type": "object"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "expand_single_value",
        "description": "Expand a single raw expression (currency, ISO date, percent, version, or unit) in EN or ZH.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"], "default": "en"},
            },
            "required": ["value"],
        },
    },
]


def _detect_lang(text: str, language: str) -> str:
    if language in {"en", "zh"}:
        return language
    if language != "auto":
        raise ValueError(f"Unsupported language: {language}")
    return "zh" if len(re.findall(r"[\u4e00-\u9fff]", text)) >= 2 else "en"


def _speak_decimal(num_str: str, lang: str) -> str:
    clean = num_str.replace(",", "")
    if "." not in clean:
        return clean
    whole, frac = clean.split(".", 1)
    if lang == "zh":
        return f"{whole}点{frac}"
    return f"{whole} point {' '.join(frac)}"


def _expand_date(year: str, month: str, day: str, lang: str) -> str:
    m_int = int(month)
    d_int = int(day)
    if not (1 <= m_int <= 12 and 1 <= d_int <= 31):
        return f"{year}-{month}-{day}"
    if lang == "zh":
        return f"{year}年{m_int}月{d_int}日"
    return f"{_MONTHS_EN[m_int]} {d_int}, {year}"


def _expand_currency(symbol: str, num_str: str, scale: str, lang: str) -> str:
    sc = scale.upper() if scale else ""
    if lang == "zh":
        unit = _CURRENCY_ZH.get(symbol, symbol)
        scale_word = _SCALE_ZH.get(sc, "")
        return f"{_speak_decimal(num_str, 'zh')}{scale_word}{unit}"
    unit = _CURRENCY_EN.get(symbol, symbol)
    scale_word = f" {_SCALE_EN[sc]}" if sc in _SCALE_EN else ""
    return f"{_speak_decimal(num_str, 'en')}{scale_word} {unit}"


def _expand_percent(num_str: str, lang: str) -> str:
    if lang == "zh":
        return f"百分之{_speak_decimal(num_str, 'zh')}"
    return f"{_speak_decimal(num_str, 'en')} percent"


def _expand_version(ver_str: str, lang: str) -> str:
    parts = ver_str.split(".")
    if lang == "zh":
        return "版本" + "点".join(parts)
    return "version " + " point ".join(parts)


def _expand_unit(num_str: str, unit_raw: str, lang: str) -> str:
    key = unit_raw.lower()
    if lang == "zh":
        return f"{_speak_decimal(num_str, 'zh')}{_UNITS_ZH.get(key, unit_raw)}"
    label = _UNITS_EN.get(key, unit_raw)
    if num_str.replace(",", "") == "1" and label.endswith("s"):
        label = label[:-1]
    return f"{_speak_decimal(num_str, 'en')} {label}"


_UNIT_ALT = "|".join(sorted(_UNITS_EN.keys(), key=len, reverse=True))
_TOKEN_PATTERNS: list[tuple[str, str]] = [
    ("iso_date", r"\b(\d{4})-(\d{2})-(\d{2})\b"),
    ("currency", r"([$€£¥])\s*(\d+(?:,\d{3})*(?:\.\d+)?)([KMBTkmb]?)\b"),
    ("version", r"\bv(\d+(?:\.\d+){1,3})\b"),
    ("percent", r"(\d+(?:\.\d+)?)\s*%"),
    ("unit", rf"\b(\d+(?:,\d{3})*(?:\.\d+)?)\s*({_UNIT_ALT})\b"),
]


def find_unspoken_tokens(text: str) -> dict[str, Any]:
    """Scan text for raw dates, currencies, versions, percentages, and units."""
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    tokens: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for kind, pat in _TOKEN_PATTERNS:
        flags = re.IGNORECASE if kind in {"version", "unit"} else 0
        for m in re.finditer(pat, text, flags=flags):
            s, e = m.start(), m.end()
            if any(not (e <= os_ or s >= oe) for os_, oe in occupied):
                continue
            occupied.append((s, e))
            tokens.append({"kind": kind, "raw": m.group(0), "start": s, "end": e})
    tokens.sort(key=lambda item: item["start"])
    return {"token_count": len(tokens), "tokens": tokens}


def expand_single_value(value: str, language: str = "en") -> dict[str, Any]:
    """Expand a single currency, date, percent, version, or unit token."""
    if language not in {"en", "zh"}:
        raise ValueError(f"Unsupported language: {language}")
    raw = str(value).strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", raw)
    if m:
        return {"kind": "iso_date", "raw": raw, "spoken": _expand_date(m.group(1), m.group(2), m.group(3), language)}
    m = re.match(r"^([$€£¥])\s*(\d+(?:,\d{3})*(?:\.\d+)?)([KMBTkmb]?)$", raw)
    if m:
        return {"kind": "currency", "raw": raw, "spoken": _expand_currency(m.group(1), m.group(2), m.group(3), language)}
    m = re.match(r"^v(\d+(?:\.\d+){1,3})$", raw, flags=re.IGNORECASE)
    if m:
        return {"kind": "version", "raw": raw, "spoken": _expand_version(m.group(1), language)}
    m = re.match(r"^(\d+(?:\.\d+)?)\s*%$", raw)
    if m:
        return {"kind": "percent", "raw": raw, "spoken": _expand_percent(m.group(1), language)}
    m = re.match(rf"^(\d+(?:,\d{3})*(?:\.\d+)?)\s*({_UNIT_ALT})$", raw, flags=re.IGNORECASE)
    if m:
        return {"kind": "unit", "raw": raw, "spoken": _expand_unit(m.group(1), m.group(2), language)}
    return {"kind": "literal", "raw": raw, "spoken": raw}


def normalize_script_for_tts(
    text: str,
    language: str = "auto",
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Expand raw symbols and optional glossary terms into speakable EN/ZH narration."""
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    lang = _detect_lang(text, language)
    replacements: list[dict[str, str]] = []
    scanned = find_unspoken_tokens(text)["tokens"]

    pieces: list[str] = []
    cursor = 0
    for tok in scanned:
        pieces.append(text[cursor : tok["start"]])
        expanded = expand_single_value(tok["raw"], language=lang)["spoken"]
        pieces.append(expanded)
        replacements.append({"kind": tok["kind"], "raw": tok["raw"], "spoken": expanded})
        cursor = tok["end"]
    pieces.append(text[cursor:])
    normalized = "".join(pieces)

    if glossary:
        for term in sorted(glossary.keys(), key=len, reverse=True):
            spoken_form = str(glossary[term])
            pat = rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])" if re.match(r"^[A-Za-z0-9]+$", term) else re.escape(term)
            if re.search(pat, normalized):
                normalized = re.sub(pat, spoken_form, normalized)
                replacements.append({"kind": "glossary", "raw": term, "spoken": spoken_form})

    return {
        "language": lang,
        "replacement_count": len(replacements),
        "replacements": replacements,
        "normalized_text": normalized,
    }


def build_pronunciation_checklist(
    text: str,
    language: str = "auto",
    glossary: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a Markdown checklist of raw tokens and their spoken expansions."""
    norm = normalize_script_for_tts(text, language=language, glossary=glossary)
    lines = [
        f"# Pronunciation Review Checklist ({norm['language'].upper()})",
        "",
        "| Kind | Raw | Spoken Form |",
        "| --- | --- | --- |",
    ]
    for item in norm["replacements"]:
        lines.append(f"| {item['kind']} | `{item['raw']}` | {item['spoken']} |")
    if not norm["replacements"]:
        lines.append("| ok | - | No raw symbols detected |")
    return {
        "language": norm["language"],
        "item_count": norm["replacement_count"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "normalize_script_for_tts":
        return normalize_script_for_tts(**args)
    if name == "find_unspoken_tokens":
        return find_unspoken_tokens(**args)
    if name == "build_pronunciation_checklist":
        return build_pronunciation_checklist(**args)
    if name == "expand_single_value":
        return expand_single_value(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Script Numbers, Units & Dates Normalizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
