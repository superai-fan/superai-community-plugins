"""Pure-stdlib localized input mask compiler, formatter, preset validator, and currency formatter."""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-input-mask-format"

_SLOT_RULES: dict[str, tuple[str, str]] = {
    "9": (r"\d", "0"),
    "A": (r"[A-Za-z]", "A"),
    "*": (r"[A-Za-z0-9]", "X"),
}

_PRESETS: dict[str, dict[str, str]] = {
    "iso_date": {
        "mask": "9999-99-99",
        "pattern": r"^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$",
        "example": "2026-12-26",
        "hint_en": "Enter date as YYYY-MM-DD (example: 2026-12-26).",
        "hint_zh": "请按 YYYY-MM-DD 格式输入日期（示例：2026-12-26）。",
    },
    "us_date": {
        "mask": "99/99/9999",
        "pattern": r"^(?:0[1-9]|1[0-2])/(?:0[1-9]|[12]\d|3[01])/\d{4}$",
        "example": "12/26/2026",
        "hint_en": "Enter date as MM/DD/YYYY (example: 12/26/2026).",
        "hint_zh": "请按 MM/DD/YYYY 格式输入日期（示例：12/26/2026）。",
    },
    "us_zip": {
        "mask": "99999",
        "pattern": r"^\d{5}(?:-\d{4})?$",
        "example": "94107",
        "hint_en": "Enter a 5-digit ZIP code or ZIP+4.",
        "hint_zh": "请输入 5 位或 9 位美国邮编。",
    },
    "ca_postal": {
        "mask": "A9A 9A9",
        "pattern": r"^[A-Za-z]\d[A-Za-z][ -]?\d[A-Za-z]\d$",
        "example": "K1A 0B1",
        "hint_en": "Enter Canadian postal code as A9A 9A9.",
        "hint_zh": "请按 A9A 9A9 格式输入加拿大邮编。",
    },
    "jp_postal": {
        "mask": "999-9999",
        "pattern": r"^\d{3}-\d{4}$",
        "example": "100-0001",
        "hint_en": "Enter Japanese postal code as 999-9999.",
        "hint_zh": "请按 999-9999 格式输入日本邮编。",
    },
    "license_key": {
        "mask": "****-****-****",
        "pattern": r"^[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}$",
        "example": "AB12-CD34-EF56",
        "hint_en": "Enter 12 alphanumeric characters separated by hyphens.",
        "hint_zh": "请输入 12 位字母或数字（每 4 位用连字符分隔）。",
    },
    "hex_color": {
        "mask": "#******",
        "pattern": r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$",
        "example": "#2563eb",
        "hint_en": "Enter a 3- or 6-digit hex color starting with '#'.",
        "hint_zh": "请输入以 # 开头的 3 位或 6 位十六进制颜色值。",
    },
}

_CURRENCY_SPECS: dict[str, dict[str, Any]] = {
    "USD": {"symbol": "$", "position": "prefix", "thousands": ",", "decimal": ".", "decimals": 2},
    "EUR": {"symbol": "€", "position": "suffix", "thousands": ".", "decimal": ",", "decimals": 2},
    "GBP": {"symbol": "£", "position": "prefix", "thousands": ",", "decimal": ".", "decimals": 2},
    "JPY": {"symbol": "¥", "position": "prefix", "thousands": ",", "decimal": ".", "decimals": 0},
    "CNY": {"symbol": "¥", "position": "prefix", "thousands": ",", "decimal": ".", "decimals": 2},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_input_mask",
        "description": "Compile a mask template ('9'=digit, 'A'=letter, '*'=alnum) into regex, inputmode, and hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mask": {"type": "string"},
                "placeholder_char": {"type": "string", "default": "_"},
            },
            "required": ["mask"],
        },
    },
    {
        "name": "apply_input_mask",
        "description": "Format raw input text against a declarative mask template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string"},
                "mask": {"type": "string"},
                "uppercase": {"type": "boolean", "default": False},
            },
            "required": ["raw", "mask"],
        },
    },
    {
        "name": "validate_masked_value",
        "description": "Validate input against a custom mask or built-in localized preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "mask": {"type": "string"},
                "preset": {"type": "string", "enum": list(_PRESETS.keys())},
            },
            "required": ["value"],
        },
    },
    {
        "name": "format_currency_value",
        "description": "Format a numeric amount using localized currency symbol and separator conventions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "amount": {"type": ["number", "string"]},
                "currency": {"type": "string", "enum": list(_CURRENCY_SPECS.keys()), "default": "USD"},
            },
            "required": ["amount"],
        },
    },
]


def _slot_matches(ch: str, slot: str) -> bool:
    if slot == "9":
        return ch.isdigit()
    if slot == "A":
        return ch.isascii() and ch.isalpha()
    if slot == "*":
        return ch.isascii() and ch.isalnum()
    return False


def compile_input_mask(mask: str, placeholder_char: str = "_") -> dict[str, Any]:
    """Compile a mask template into regex, HTML5 pattern, inputmode, and bilingual hints."""
    if not isinstance(mask, str) or not mask.strip():
        raise ValueError("mask must be a non-empty string")
    regex_parts: list[str] = []
    placeholder_parts: list[str] = []
    slot_chars: list[str] = []
    ph = placeholder_char[:1] if placeholder_char else "_"

    for ch in mask:
        if ch in _SLOT_RULES:
            pat, _ = _SLOT_RULES[ch]
            regex_parts.append(pat)
            placeholder_parts.append(ph)
            slot_chars.append(ch)
        else:
            regex_parts.append(re.escape(ch))
            placeholder_parts.append(ch)

    if not slot_chars:
        raise ValueError("mask must contain at least one slot token ('9', 'A', or '*')")

    anchored = "^" + "".join(regex_parts) + "$"
    html_pattern = "".join(regex_parts)
    if all(s == "9" for s in slot_chars):
        inputmode = "numeric"
    else:
        inputmode = "text"

    return {
        "mask": mask,
        "slot_count": len(slot_chars),
        "regex": anchored,
        "html_pattern": html_pattern,
        "inputmode": inputmode,
        "placeholder": "".join(placeholder_parts),
        "hint_en": f"Expected format: {mask} (9=digit, A=letter, *=letter/digit).",
        "hint_zh": f"期望格式：{mask}（9=数字，A=字母，*=字母或数字）。",
    }


def apply_input_mask(raw: str, mask: str, uppercase: bool = False) -> dict[str, Any]:
    """Format raw user characters into a declarative mask template."""
    if not isinstance(raw, str):
        raise ValueError("raw must be a string")
    compiled = compile_input_mask(mask)
    cleaned_raw = [ch for ch in raw if ch.isascii() and ch.isalnum()]
    pos = 0
    out: list[str] = []
    filled_slots = 0
    pending_literals = ""

    for ch in mask:
        if ch in _SLOT_RULES:
            matched_ch = None
            while pos < len(cleaned_raw):
                cand = cleaned_raw[pos]
                pos += 1
                if _slot_matches(cand, ch):
                    matched_ch = cand.upper() if uppercase else cand
                    break
            if matched_ch is None:
                break
            if pending_literals:
                out.append(pending_literals)
                pending_literals = ""
            out.append(matched_ch)
            filled_slots += 1
        else:
            pending_literals += ch

    remaining = compiled["slot_count"] - filled_slots
    return {
        "raw": raw,
        "mask": mask,
        "formatted": "".join(out),
        "filled_slots": filled_slots,
        "total_slots": compiled["slot_count"],
        "remaining_slots": remaining,
        "complete": remaining == 0,
    }


def validate_masked_value(
    value: str,
    mask: str | None = None,
    preset: str | None = None,
) -> dict[str, Any]:
    """Validate a value against either a custom mask or a built-in preset."""
    if not isinstance(value, str):
        raise ValueError("value must be a string")
    if preset:
        if preset not in _PRESETS:
            raise ValueError(f"Unsupported preset '{preset}'")
        spec = _PRESETS[preset]
        ok = bool(re.fullmatch(spec["pattern"], value.strip()))
        return {
            "value": value,
            "preset": preset,
            "mask": spec["mask"],
            "valid": ok,
            "example": spec["example"],
            "message_en": "Valid format." if ok else spec["hint_en"],
            "message_zh": "格式正确。" if ok else spec["hint_zh"],
        }
    if mask:
        compiled = compile_input_mask(mask)
        ok = bool(re.fullmatch(compiled["regex"], value.strip()))
        return {
            "value": value,
            "mask": mask,
            "valid": ok,
            "message_en": "Valid format." if ok else compiled["hint_en"],
            "message_zh": "格式正确。" if ok else compiled["hint_zh"],
        }
    raise ValueError("Provide either 'preset' or 'mask'")


def format_currency_value(amount: float | int | str, currency: str = "USD") -> dict[str, Any]:
    """Format a numeric amount according to localized currency conventions."""
    cur = currency.strip().upper()
    if cur not in _CURRENCY_SPECS:
        raise ValueError(f"Unsupported currency '{currency}'")
    spec = _CURRENCY_SPECS[cur]
    try:
        dec = Decimal(str(amount))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid amount: '{amount}'") from exc

    decimals = spec["decimals"]
    quant = Decimal("1") if decimals == 0 else Decimal("1." + "0" * decimals)
    rounded = dec.quantize(quant, rounding=ROUND_HALF_UP)
    negative = rounded < 0
    abs_val = abs(rounded)
    parts = f"{abs_val:.{decimals}f}".split(".")
    int_part = parts[0]
    frac_part = parts[1] if decimals > 0 else ""

    groups: list[str] = []
    while len(int_part) > 3:
        groups.append(int_part[-3:])
        int_part = int_part[:-3]
    groups.append(int_part)
    grouped = spec["thousands"].join(reversed(groups))
    number_text = f"{grouped}{spec['decimal']}{frac_part}" if decimals > 0 else grouped

    if spec["position"] == "prefix":
        formatted = f"{spec['symbol']}{number_text}"
    else:
        formatted = f"{number_text} {spec['symbol']}"
    if negative:
        formatted = f"-{formatted}"

    return {
        "currency": cur,
        "amount": float(rounded),
        "formatted": formatted,
        "symbol": spec["symbol"],
        "decimals": decimals,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-input-mask-format."""
    args = arguments or {}
    if name == "compile_input_mask":
        if "mask" not in args:
            raise ValueError("Missing required argument: mask")
        return compile_input_mask(str(args["mask"]), placeholder_char=str(args.get("placeholder_char", "_")))
    if name == "apply_input_mask":
        if "raw" not in args or "mask" not in args:
            raise ValueError("Missing required arguments: raw, mask")
        return apply_input_mask(str(args["raw"]), str(args["mask"]), uppercase=bool(args.get("uppercase", False)))
    if name == "validate_masked_value":
        if "value" not in args:
            raise ValueError("Missing required argument: value")
        return validate_masked_value(str(args["value"]), mask=args.get("mask"), preset=args.get("preset"))
    if name == "format_currency_value":
        if "amount" not in args:
            raise ValueError("Missing required argument: amount")
        return format_currency_value(args["amount"], currency=str(args.get("currency", "USD")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Localized Input Mask & Validation Pattern Lab")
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
