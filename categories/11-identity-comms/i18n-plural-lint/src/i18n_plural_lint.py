"""Pure-stdlib CLDR pluralization and ICU-lite message format validator and renderer."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-i18n-plural-lint"

_CLDR_CATEGORIES: dict[str, tuple[str, ...]] = {
    "en": ("one", "other"),
    "de": ("one", "other"),
    "es": ("one", "other"),
    "fr": ("one", "other"),
    "it": ("one", "other"),
    "pt": ("one", "other"),
    "zh": ("other",),
    "ja": ("other",),
    "ko": ("other",),
    "vi": ("other",),
    "ru": ("one", "few", "many", "other"),
    "pl": ("one", "few", "many", "other"),
    "ar": ("zero", "one", "two", "few", "many", "other"),
}
_EXPANSION_FACTORS: dict[str, float] = {
    "de": 1.35,
    "ru": 1.30,
    "fr": 1.25,
    "es": 1.20,
    "it": 1.20,
    "pt": 1.20,
    "ar": 1.15,
    "en": 1.00,
    "zh": 0.80,
    "ja": 0.85,
    "ko": 0.85,
}
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_icu_message",
        "description": "Parse an ICU-lite message ({var}, plural, select) into AST and placeholders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
            },
            "required": ["message"],
        },
    },
    {
        "name": "validate_icu_message",
        "description": "Validate ICU syntax, required 'other' branch, and CLDR plural categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "locale": {"type": "string"},
            },
            "required": ["message"],
        },
    },
    {
        "name": "compare_locale_catalog",
        "description": "Compare source and target translation catalogs for parity and placeholder mismatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_catalog": {"type": "object"},
                "target_catalog": {"type": "object"},
                "source_locale": {"type": "string"},
                "target_locale": {"type": "string"},
            },
            "required": ["source_catalog", "target_catalog"],
        },
    },
    {
        "name": "render_icu_preview",
        "description": "Render an ICU-lite message preview with concrete values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string"},
                "values": {"type": "object"},
                "locale": {"type": "string"},
            },
            "required": ["message"],
        },
    },
    {
        "name": "audit_expansion_risk",
        "description": "Estimate translation length expansion and UI truncation risks for a target locale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_catalog": {"type": "object"},
                "target_locale": {"type": "string"},
                "max_chars": {"type": "integer"},
            },
            "required": ["source_catalog"],
        },
    },
]


def _lang_base(locale: str) -> str:
    return (locale or "en").strip().lower().replace("_", "-").split("-", 1)[0]


def _parse_nodes(text: str, pos: int, stop_at_brace: bool) -> tuple[list[dict[str, Any]], int]:
    nodes: list[dict[str, Any]] = []
    buf: list[str] = []
    n = len(text)

    def _flush() -> None:
        if buf:
            nodes.append({"type": "text", "value": "".join(buf)})
            buf.clear()

    while pos < n:
        ch = text[pos]
        if ch == "}" and stop_at_brace:
            _flush()
            return nodes, pos + 1
        if ch == "}":
            raise ValueError(f"Unmatched closing brace '}}' at position {pos}")
        if ch == "{":
            _flush()
            node, pos = _parse_placeholder(text, pos + 1)
            nodes.append(node)
        else:
            buf.append(ch)
            pos += 1
    if stop_at_brace:
        raise ValueError("Unclosed opening brace '{'")
    _flush()
    return nodes, pos


def _skip_ws(text: str, pos: int) -> int:
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def _parse_placeholder(text: str, pos: int) -> tuple[dict[str, Any], int]:
    pos = _skip_ws(text, pos)
    start = pos
    while pos < len(text) and text[pos] not in (",", "}", " ", "\t", "\n"):
        pos += 1
    name = text[start:pos].strip()
    if not _IDENT_RE.match(name):
        raise ValueError(f"Invalid placeholder name '{name}' at position {start}")
    pos = _skip_ws(text, pos)
    if pos >= len(text):
        raise ValueError(f"Unclosed placeholder '{{{name}'")
    if text[pos] == "}":
        return {"type": "var", "name": name}, pos + 1
    if text[pos] != ",":
        raise ValueError(f"Expected ',' or '}}' after '{name}' at position {pos}")
    pos = _skip_ws(text, pos + 1)

    kind_start = pos
    while pos < len(text) and text[pos] not in (",", "}", " ", "\t", "\n"):
        pos += 1
    kind = text[kind_start:pos].strip().lower()
    if kind not in ("plural", "select", "selectordinal"):
        raise ValueError(f"Unsupported ICU format type '{kind}' for '{name}'")
    pos = _skip_ws(text, pos)
    if pos >= len(text) or text[pos] != ",":
        raise ValueError(f"Expected ',' after '{kind}' for '{name}'")
    pos = _skip_ws(text, pos + 1)

    branches: dict[str, list[dict[str, Any]]] = {}
    while pos < len(text) and text[pos] != "}":
        b_start = pos
        while pos < len(text) and not text[pos].isspace() and text[pos] not in ("{", "}"):
            pos += 1
        selector = text[b_start:pos].strip()
        if not selector:
            raise ValueError(f"Expected branch selector inside '{name}' at position {pos}")
        pos = _skip_ws(text, pos)
        if pos >= len(text) or text[pos] != "{":
            raise ValueError(f"Expected '{{' to open branch '{selector}' in '{name}'")
        branch_nodes, pos = _parse_nodes(text, pos + 1, stop_at_brace=True)
        if selector in branches:
            raise ValueError(f"Duplicate branch selector '{selector}' in '{name}'")
        branches[selector] = branch_nodes
        pos = _skip_ws(text, pos)

    if pos >= len(text) or text[pos] != "}":
        raise ValueError(f"Unclosed ICU '{kind}' block for '{name}'")
    return {"type": kind, "name": name, "branches": branches}, pos + 1


def _collect_meta(nodes: list[dict[str, Any]], placeholders: set[str], blocks: list[dict[str, Any]]) -> None:
    for node in nodes:
        if node["type"] == "var":
            placeholders.add(node["name"])
        elif node["type"] in ("plural", "select", "selectordinal"):
            placeholders.add(node["name"])
            blocks.append({"type": node["type"], "name": node["name"], "selectors": list(node["branches"].keys())})
            for b_nodes in node["branches"].values():
                _collect_meta(b_nodes, placeholders, blocks)


def parse_icu_message(message: str) -> dict[str, Any]:
    """Parse an ICU-lite message into AST, placeholders, and branch metadata."""
    if not isinstance(message, str):
        raise ValueError("message must be a string")
    try:
        ast, _ = _parse_nodes(message, 0, stop_at_brace=False)
        placeholders: set[str] = set()
        blocks: list[dict[str, Any]] = []
        _collect_meta(ast, placeholders, blocks)
        return {
            "valid": True,
            "placeholders": sorted(placeholders),
            "blocks": blocks,
            "ast": ast,
            "error": None,
        }
    except ValueError as exc:
        return {"valid": False, "placeholders": [], "blocks": [], "ast": None, "error": str(exc)}


def validate_icu_message(message: str, locale: str = "en") -> dict[str, Any]:
    """Validate ICU-lite syntax, required 'other' branch, and CLDR plural categories."""
    parsed = parse_icu_message(message)
    issues: list[dict[str, str]] = []
    if not parsed["valid"]:
        issues.append({"severity": "high", "code": "SYNTAX_ERROR", "message": parsed["error"]})
        return {"valid": False, "locale": locale, "placeholders": [], "issues": issues}

    lang = _lang_base(locale)
    expected_cldr = _CLDR_CATEGORIES.get(lang, ("one", "other"))
    for block in parsed["blocks"]:
        selectors = set(block["selectors"])
        if "other" not in selectors:
            issues.append({
                "severity": "high",
                "code": "MISSING_OTHER_BRANCH",
                "message": f"{block['type']} block '{block['name']}' is missing required 'other' branch",
            })
        if block["type"] == "plural":
            named_cats = {s for s in selectors if not s.startswith("=")}
            missing = [c for c in expected_cldr if c not in named_cats]
            if missing:
                issues.append({
                    "severity": "medium",
                    "code": "MISSING_CLDR_CATEGORY",
                    "message": f"Locale '{lang}' plural '{block['name']}' missing category: {', '.join(missing)}",
                })
            if lang in ("zh", "ja", "ko") and "one" in named_cats:
                issues.append({
                    "severity": "low",
                    "code": "UNUSED_PLURAL_CATEGORY",
                    "message": f"Locale '{lang}' normally uses only 'other' plural form (found 'one' in '{block['name']}')",
                })

    has_high = any(i["severity"] == "high" for i in issues)
    return {
        "valid": not has_high,
        "locale": locale,
        "placeholders": parsed["placeholders"],
        "issues": issues,
    }


def compare_locale_catalog(
    source_catalog: dict[str, str],
    target_catalog: dict[str, str],
    source_locale: str = "en",
    target_locale: str = "zh",
) -> dict[str, Any]:
    """Compare source and target translation catalogs for parity and mismatches."""
    if not isinstance(source_catalog, dict) or not isinstance(target_catalog, dict):
        raise ValueError("source_catalog and target_catalog must be objects")

    missing_keys = sorted(set(source_catalog) - set(target_catalog))
    extra_keys = sorted(set(target_catalog) - set(source_catalog))
    placeholder_mismatches: list[dict[str, Any]] = []
    syntax_errors: list[dict[str, Any]] = []
    untranslated: list[str] = []

    for key in sorted(set(source_catalog) & set(target_catalog)):
        src_msg = str(source_catalog[key])
        tgt_msg = str(target_catalog[key])
        src_p = parse_icu_message(src_msg)
        tgt_p = validate_icu_message(tgt_msg, locale=target_locale)
        if not tgt_p["valid"]:
            syntax_errors.append({"key": key, "issues": tgt_p["issues"]})
            continue
        if src_p["valid"] and src_p["placeholders"] != tgt_p["placeholders"]:
            placeholder_mismatches.append({
                "key": key,
                "source_placeholders": src_p["placeholders"],
                "target_placeholders": tgt_p["placeholders"],
            })
        if src_msg.strip() == tgt_msg.strip() and _lang_base(source_locale) != _lang_base(target_locale):
            untranslated.append(key)

    return {
        "source_locale": source_locale,
        "target_locale": target_locale,
        "source_count": len(source_catalog),
        "target_count": len(target_catalog),
        "missing_keys": missing_keys,
        "extra_keys": extra_keys,
        "placeholder_mismatches": placeholder_mismatches,
        "syntax_errors": syntax_errors,
        "untranslated_keys": untranslated,
        "in_sync": not (missing_keys or extra_keys or placeholder_mismatches or syntax_errors),
    }


def _select_plural_branch(branches: dict[str, list[dict[str, Any]]], val: Any, locale: str) -> list[dict[str, Any]]:
    try:
        num = float(val)
        int_match = f"={int(num)}" if num.is_integer() else f"={val}"
    except (TypeError, ValueError):
        return branches.get("other", [])
    if int_match in branches:
        return branches[int_match]
    lang = _lang_base(locale)
    if lang in ("zh", "ja", "ko", "vi"):
        cat = "other"
    elif num == 1:
        cat = "one"
    else:
        cat = "other"
    return branches.get(cat, branches.get("other", []))


def _render_nodes(nodes: list[dict[str, Any]], values: dict[str, Any], locale: str, count_token: str | None) -> str:
    parts: list[str] = []
    for node in nodes:
        if node["type"] == "text":
            txt = node["value"]
            if count_token is not None:
                txt = txt.replace("#", count_token)
            parts.append(txt)
        elif node["type"] == "var":
            parts.append(str(values.get(node["name"], "{" + node["name"] + "}")))
        elif node["type"] == "select":
            key = str(values.get(node["name"], ""))
            chosen = node["branches"].get(key, node["branches"].get("other", []))
            parts.append(_render_nodes(chosen, values, locale, count_token))
        elif node["type"] in ("plural", "selectordinal"):
            val = values.get(node["name"], 0)
            chosen = _select_plural_branch(node["branches"], val, locale)
            parts.append(_render_nodes(chosen, values, locale, str(val)))
    return "".join(parts)


def render_icu_preview(message: str, values: dict[str, Any] | None = None, locale: str = "en") -> dict[str, Any]:
    """Render an ICU-lite message preview with concrete runtime values."""
    parsed = parse_icu_message(message)
    if not parsed["valid"]:
        raise ValueError(f"Invalid ICU message: {parsed['error']}")
    vals = values if isinstance(values, dict) else {}
    rendered = _render_nodes(parsed["ast"], vals, locale, None)
    return {"locale": locale, "rendered": rendered, "placeholders": parsed["placeholders"]}


def audit_expansion_risk(
    source_catalog: dict[str, str],
    target_locale: str = "de",
    max_chars: int | None = None,
) -> dict[str, Any]:
    """Estimate translated length expansion and UI truncation risks."""
    if not isinstance(source_catalog, dict):
        raise ValueError("source_catalog must be an object")
    lang = _lang_base(target_locale)
    factor = _EXPANSION_FACTORS.get(lang, 1.25)
    items: list[dict[str, Any]] = []
    at_risk = 0
    for key, raw_msg in sorted(source_catalog.items()):
        src_len = len(str(raw_msg))
        est_len = int(math.ceil(src_len * factor))
        exceeds = max_chars is not None and est_len > int(max_chars)
        if exceeds:
            at_risk += 1
        items.append({"key": key, "source_chars": src_len, "estimated_chars": est_len, "exceeds_budget": exceeds})
    return {
        "target_locale": target_locale,
        "expansion_factor": factor,
        "max_chars": max_chars,
        "at_risk_count": at_risk,
        "items": items,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_icu_message":
            res = parse_icu_message(args["message"])
        elif tool_name == "validate_icu_message":
            res = validate_icu_message(args["message"], str(args.get("locale", "en")))
        elif tool_name == "compare_locale_catalog":
            res = compare_locale_catalog(
                args["source_catalog"],
                args["target_catalog"],
                str(args.get("source_locale", "en")),
                str(args.get("target_locale", "zh")),
            )
        elif tool_name == "render_icu_preview":
            res = render_icu_preview(args["message"], args.get("values"), str(args.get("locale", "en")))
        elif tool_name == "audit_expansion_risk":
            res = audit_expansion_risk(
                args["source_catalog"],
                str(args.get("target_locale", "de")),
                args.get("max_chars"),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="CLDR plural and ICU-lite message validator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
