"""Theme Token Audit — WCAG contrast, token hygiene, and accessible fix engine."""

from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-token-audit"

HEX_FULL_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
CSS_VAR_DECL_RE = re.compile(r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;}{]+);")
CSS_VAR_USE_RE = re.compile(r"var\(\s*(--[a-zA-Z0-9_-]+)")
CSS_HEX_LITERAL_RE = re.compile(r"#[0-9a-fA-F]{3,6}\b")

LEVEL_THRESHOLDS: dict[str, float] = {
    "AA-Large": 3.0,
    "AA": 4.5,
    "AAA": 7.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_contrast_pairs",
        "description": "Audit explicit foreground/background token pairs against WCAG AA, AA-Large, or AAA thresholds with fix suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "css": {"type": "string"},
                "pairs": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "fg": {"type": "string"},
                            "bg": {"type": "string"},
                            "label": {"type": "string"},
                        },
                        "required": ["fg", "bg"],
                    },
                },
                "level": {"type": "string", "enum": list(LEVEL_THRESHOLDS), "default": "AA"},
            },
            "required": ["pairs"],
        },
    },
    {
        "name": "audit_token_hygiene",
        "description": "Detect duplicate hex values, invalid color strings, unused CSS variables, and hardcoded hex color literals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "css": {"type": "string", "default": ""},
                "usage_text": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "suggest_accessible_fix",
        "description": "Suggest the closest hue-preserving foreground hex color that meets the target WCAG contrast level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fg": {"type": "string"},
                "bg": {"type": "string"},
                "level": {"type": "string", "enum": list(LEVEL_THRESHOLDS), "default": "AA"},
            },
            "required": ["fg", "bg"],
        },
    },
]


def _normalize_hex(value: str) -> str | None:
    match = HEX_FULL_RE.match(value.strip())
    if not match:
        return None
    raw = match.group(1).upper()
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    return f"#{raw}"


def _require_hex(value: str) -> str:
    norm = _normalize_hex(value)
    if norm is None:
        raise ValueError(f"Invalid hex color: {value!r}")
    return norm


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    norm = _require_hex(value)
    return int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def _linear(c: int) -> float:
    s = c / 255.0
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _flatten_json_tokens(obj: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, val in obj.items():
        name = f"{prefix}-{key}" if prefix else str(key)
        if isinstance(val, dict):
            if "$value" in val and isinstance(val["$value"], str):
                flat[name] = val["$value"].strip()
            else:
                flat.update(_flatten_json_tokens(val, name))
        elif isinstance(val, str):
            flat[name] = val.strip()
    return flat


def _parse_css_tokens(css: str) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for match in CSS_VAR_DECL_RE.finditer(css):
        tokens[match.group(1).strip()] = match.group(2).strip()
    return tokens


def _resolve_color_ref(ref: str, token_map: dict[str, str]) -> str:
    stripped = ref.strip()
    if stripped in token_map:
        return _require_hex(token_map[stripped])
    alt = stripped.lstrip("-")
    if alt in token_map:
        return _require_hex(token_map[alt])
    if f"--{alt}" in token_map:
        return _require_hex(token_map[f"--{alt}"])
    return _require_hex(stripped)


def suggest_accessible_fix(fg: str, bg: str, level: str = "AA") -> dict[str, Any]:
    if level not in LEVEL_THRESHOLDS:
        raise ValueError(f"Unknown level {level!r}; expected one of {list(LEVEL_THRESHOLDS)}")
    fg_hex = _require_hex(fg)
    bg_hex = _require_hex(bg)
    target = LEVEL_THRESHOLDS[level]
    initial_ratio = contrast_ratio(fg_hex, bg_hex)
    if initial_ratio >= target:
        return {
            "fg": fg_hex,
            "bg": bg_hex,
            "level": level,
            "target_ratio": target,
            "initial_ratio": initial_ratio,
            "already_passing": True,
            "suggested_fg": fg_hex,
            "suggested_ratio": initial_ratio,
            "direction": "none",
        }
    r, g, b = _hex_to_rgb(fg_hex)
    h, l_orig, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    bg_lum = relative_luminance(bg_hex)

    def _search(go_darker: bool) -> tuple[str, float] | None:
        lo, hi = (0.0, l_orig) if go_darker else (l_orig, 1.0)
        best: tuple[str, float] | None = None
        for _ in range(18):
            mid = (lo + hi) / 2.0
            mr, mg, mb = colorsys.hls_to_rgb(h, mid, s)
            cand = _rgb_to_hex(int(round(mr * 255)), int(round(mg * 255)), int(round(mb * 255)))
            ratio = contrast_ratio(cand, bg_hex)
            if ratio >= target:
                best = (cand, ratio)
                if go_darker:
                    lo = mid
                else:
                    hi = mid
            else:
                if go_darker:
                    hi = mid
                else:
                    lo = mid
        return best

    preferred = bg_lum >= 0.35
    direction = "darken" if preferred else "lighten"
    hit = _search(preferred)
    if hit is None:
        direction = "lighten" if preferred else "darken"
        hit = _search(not preferred)
    if hit is None:
        fallback = "#000000" if bg_lum >= 0.35 else "#FFFFFF"
        hit = (fallback, contrast_ratio(fallback, bg_hex))
        direction = "fallback"
    return {
        "fg": fg_hex,
        "bg": bg_hex,
        "level": level,
        "target_ratio": target,
        "initial_ratio": initial_ratio,
        "already_passing": False,
        "suggested_fg": hit[0],
        "suggested_ratio": hit[1],
        "direction": direction,
    }


def audit_contrast_pairs(
    pairs: list[dict[str, Any]],
    tokens: dict[str, Any] | None = None,
    css: str = "",
    level: str = "AA",
) -> dict[str, Any]:
    if level not in LEVEL_THRESHOLDS:
        raise ValueError(f"Unknown level {level!r}; expected one of {list(LEVEL_THRESHOLDS)}")
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("pairs must be a non-empty list")
    token_map: dict[str, str] = {}
    if isinstance(tokens, dict):
        token_map.update(_flatten_json_tokens(tokens))
    if css:
        token_map.update(_parse_css_tokens(css))
    results: list[dict[str, Any]] = []
    failing = 0
    for item in pairs:
        if not isinstance(item, dict) or "fg" not in item or "bg" not in item:
            raise ValueError("Each pair must be an object with 'fg' and 'bg'")
        fg_hex = _resolve_color_ref(str(item["fg"]), token_map)
        bg_hex = _resolve_color_ref(str(item["bg"]), token_map)
        fix = suggest_accessible_fix(fg_hex, bg_hex, level=level)
        if not fix["already_passing"]:
            failing += 1
        results.append({
            "label": str(item.get("label", f"{item['fg']} on {item['bg']}")),
            "fg_ref": str(item["fg"]),
            "bg_ref": str(item["bg"]),
            "fg_hex": fg_hex,
            "bg_hex": bg_hex,
            "ratio": fix["initial_ratio"],
            "passes": fix["already_passing"],
            "suggested_fg": None if fix["already_passing"] else fix["suggested_fg"],
            "suggested_ratio": None if fix["already_passing"] else fix["suggested_ratio"],
        })
    return {
        "level": level,
        "target_ratio": LEVEL_THRESHOLDS[level],
        "total_pairs": len(results),
        "failing_count": failing,
        "all_pass": failing == 0,
        "results": results,
    }


def audit_token_hygiene(
    tokens: dict[str, Any] | None = None,
    css: str = "",
    usage_text: str = "",
) -> dict[str, Any]:
    token_map: dict[str, str] = {}
    if isinstance(tokens, dict):
        token_map.update(_flatten_json_tokens(tokens))
    if css:
        token_map.update(_parse_css_tokens(css))
    if not token_map and not css:
        raise ValueError("Provide non-empty 'tokens' JSON or 'css' text")

    by_hex: dict[str, list[str]] = {}
    invalid_tokens: list[dict[str, str]] = []
    for name, raw_val in token_map.items():
        norm = _normalize_hex(raw_val)
        if norm is None:
            if raw_val.startswith("#"):
                invalid_tokens.append({"token": name, "value": raw_val})
            continue
        by_hex.setdefault(norm, []).append(name)

    duplicates = {hx: names for hx, names in by_hex.items() if len(names) > 1}

    # Find hardcoded hex literals in CSS outside custom property declarations
    cleaned_css = CSS_VAR_DECL_RE.sub("", css)
    hardcoded_literals = sorted({m.group(0).upper() for m in CSS_HEX_LITERAL_RE.finditer(cleaned_css)})

    combined_usage = f"{cleaned_css}\n{usage_text}"
    referenced_vars = set(CSS_VAR_USE_RE.findall(combined_usage))
    unused_tokens: list[str] = []
    if usage_text or cleaned_css.strip():
        for name in token_map:
            var_name = name if name.startswith("--") else f"--{name}"
            if var_name not in referenced_vars and name not in usage_text:
                unused_tokens.append(name)

    return {
        "total_tokens": len(token_map),
        "duplicate_colors": duplicates,
        "invalid_tokens": invalid_tokens,
        "hardcoded_css_colors": hardcoded_literals,
        "unused_tokens": sorted(unused_tokens),
        "hygiene_score": max(
            0,
            100 - len(duplicates) * 10 - len(invalid_tokens) * 15 - len(hardcoded_literals) * 10 - len(unused_tokens) * 5,
        ),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "audit_contrast_pairs":
            result = audit_contrast_pairs(
                pairs=args.get("pairs", []),
                tokens=args.get("tokens"),
                css=str(args.get("css", "")),
                level=str(args.get("level", "AA")),
            )
            return {"ok": True, "result": result}
        if tool_name == "audit_token_hygiene":
            result = audit_token_hygiene(
                tokens=args.get("tokens"),
                css=str(args.get("css", "")),
                usage_text=str(args.get("usage_text", "")),
            )
            return {"ok": True, "result": result}
        if tool_name == "suggest_accessible_fix":
            result = suggest_accessible_fix(
                fg=str(args.get("fg", "")),
                bg=str(args.get("bg", "")),
                level=str(args.get("level", "AA")),
            )
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Theme Token Audit MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    resp = handle_tool(parsed.tool, args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
