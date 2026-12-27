"""CSS Design Token & Variable Refactorer.

Clean-room pure Python 3.12 stdlib tool to extract hardcoded hex/rgb/px values
from CSS, migrate them to semantic var(--...) tokens, detect unused/undefined/
shadowed custom properties, and measure design-token adoption.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-css-var-migrator"

HEX_RE = r"#[0-9a-fA-F]{3,8}\b"
RGB_RE = r"rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}(?:\s*,\s*[\d.]+)?\s*\)"
PX_RE = r"(?<![\w.-])(-?\d+(?:\.\d+)?px)\b"
VAR_DECL_RE = r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;{}]+);"
VAR_REF_RE = r"var\(\s*(--[a-zA-Z0-9_-]+)(?:\s*,\s*([^)]+))?\)"
COMMENT_RE = r"/\*.*?\*/"

SPACING_PROPS: frozenset[str] = frozenset({
    "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
    "padding", "padding-top", "padding-right", "padding-bottom", "padding-left",
    "gap", "row-gap", "column-gap",
})
RADIUS_PROPS: frozenset[str] = frozenset({
    "border-radius", "border-top-left-radius", "border-top-right-radius",
    "border-bottom-left-radius", "border-bottom-right-radius",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_literals",
        "description": "Extract hardcoded hex, rgb/rgba, and px values from CSS with frequency counts and proposed semantic token names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "prefix": {"type": "string", "description": "Token prefix for proposed names (default 'ds')."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "migrate_css_tokens",
        "description": "Refactor CSS replacing hardcoded color and px values with semantic var(--...) references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "tokens": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Optional mapping of '--token-name' -> literal value (e.g. {'--color-primary': '#2563eb'}).",
                },
                "color_tolerance": {"type": "number", "description": "Max RGB Euclidean distance for fuzzy hex matching (default 0)."},
                "emit_root_block": {"type": "boolean", "description": "Prepend a generated :root block for newly created tokens."},
                "prefix": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_custom_props",
        "description": "Audit CSS custom properties for unused definitions, undefined var() references, duplicate/shadowed declarations, and adoption score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "prune_unused_vars",
        "description": "Remove unused CSS custom property declarations from a stylesheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "keep_prefixes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Variable prefixes to preserve even if unreferenced locally.",
                },
            },
            "required": ["css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(COMMENT_RE, "", css, flags=re.S)


def _norm_hex(value: str) -> str | None:
    cleaned = value.strip().lower()
    if not cleaned.startswith("#"):
        return None
    raw = cleaned[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) in (6, 8) and all(ch in "0123456789abcdef" for ch in raw):
        return "#" + raw[:6]
    return None


def _hex_to_rgb_tuple(value: str) -> tuple[int, int, int] | None:
    norm = _norm_hex(value)
    if not norm:
        return None
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _rgb_distance(hex_a: str, hex_b: str) -> float:
    ta = _hex_to_rgb_tuple(hex_a)
    tb = _hex_to_rgb_tuple(hex_b)
    if ta is None or tb is None:
        return 9999.0
    return math.sqrt((ta[0] - tb[0]) ** 2 + (ta[1] - tb[1]) ** 2 + (ta[2] - tb[2]) ** 2)


def _iter_declarations(css: str) -> list[tuple[str, str, str]]:
    """Parse flat selector -> (selector, prop, value) declarations."""
    cleaned = _strip_comments(css)
    decls: list[tuple[str, str, str]] = []
    for match in re.finditer(r"([^{}]+)\{([^{}]+)\}", cleaned):
        selector = " ".join(match.group(1).split())
        body = match.group(2)
        for part in body.split(";"):
            if ":" not in part:
                continue
            prop, val = part.split(":", 1)
            clean_prop = prop.strip().lower()
            clean_val = val.strip()
            if clean_prop and clean_val:
                decls.append((selector, clean_prop, clean_val))
    return decls


def extract_literals(css: str, prefix: str = "ds") -> dict[str, Any]:
    """Extract hardcoded hex, rgb/rgba, and px values outside custom-property definitions."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    clean_prefix = prefix.strip().strip("-") or "ds"

    hex_counts: Counter[str] = Counter()
    rgb_counts: Counter[str] = Counter()
    px_counts: Counter[str] = Counter()
    px_roles: dict[str, set[str]] = {}

    for _, prop, val in _iter_declarations(css):
        if prop.startswith("--"):
            continue
        for hx in re.findall(HEX_RE, val):
            norm = _norm_hex(hx) or hx.lower()
            hex_counts[norm] += 1
        for rgb in re.findall(RGB_RE, val):
            norm_rgb = re.sub(r"\s+", "", rgb.lower())
            rgb_counts[norm_rgb] += 1
        for px in re.findall(PX_RE, val):
            px_low = px.lower()
            if px_low in ("0px", "1px"):
                continue
            px_counts[px_low] += 1
            role = "radius" if prop in RADIUS_PROPS else ("space" if prop in SPACING_PROPS else ("font" if prop == "font-size" else "size"))
            px_roles.setdefault(px_low, set()).add(role)

    proposed_tokens: dict[str, str] = {}
    for idx, (hx, _) in enumerate(hex_counts.most_common(), start=1):
        proposed_tokens[f"--{clean_prefix}-color-{idx}"] = hx
    for idx, (rgb, _) in enumerate(rgb_counts.most_common(), start=1):
        proposed_tokens[f"--{clean_prefix}-alpha-{idx}"] = rgb
    for px, _ in sorted(px_counts.items(), key=lambda kv: float(kv[0][:-2])):
        role = sorted(px_roles.get(px, {"size"}))[0]
        slug = px[:-2].replace(".", "_").replace("-", "neg")
        proposed_tokens[f"--{clean_prefix}-{role}-{slug}"] = px

    return {
        "colors_hex": [{"value": k, "count": v} for k, v in hex_counts.most_common()],
        "colors_rgb": [{"value": k, "count": v} for k, v in rgb_counts.most_common()],
        "dimensions_px": [{"value": k, "count": v, "roles": sorted(px_roles.get(k, set()))} for k, v in px_counts.most_common()],
        "hardcoded_total": sum(hex_counts.values()) + sum(rgb_counts.values()) + sum(px_counts.values()),
        "proposed_tokens": proposed_tokens,
    }


def _find_matching_token(
    literal: str,
    reverse_exact: dict[str, str],
    hex_tokens: list[tuple[str, str]],
    color_tolerance: float,
) -> tuple[str | None, bool]:
    key = re.sub(r"\s+", "", literal.strip().lower())
    if key in reverse_exact:
        return reverse_exact[key], False
    norm_hx = _norm_hex(key)
    if norm_hx:
        if norm_hx in reverse_exact:
            return reverse_exact[norm_hx], False
        if color_tolerance > 0.0:
            best_token: str | None = None
            best_dist = color_tolerance + 1e-9
            for tok_name, tok_hex in hex_tokens:
                dist = _rgb_distance(norm_hx, tok_hex)
                if dist <= color_tolerance and dist < best_dist:
                    best_dist = dist
                    best_token = tok_name
            if best_token:
                return best_token, True
    return None, False


def migrate_css_tokens(
    css: str,
    tokens: dict[str, str] | None = None,
    color_tolerance: float = 0.0,
    emit_root_block: bool = False,
    prefix: str = "ds",
) -> dict[str, Any]:
    """Replace hardcoded hex/rgb/px literals in non-variable declarations with var(--...)."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    if color_tolerance < 0.0 or color_tolerance > 200.0:
        raise ValueError("color_tolerance must be between 0.0 and 200.0.")

    generated_new = False
    if tokens is None:
        extracted = extract_literals(css, prefix=prefix)
        token_map = extracted["proposed_tokens"]
        generated_new = True
    else:
        token_map = {
            (k if k.startswith("--") else f"--{k}"): v.strip()
            for k, v in tokens.items()
        }

    reverse_exact: dict[str, str] = {}
    hex_tokens: list[tuple[str, str]] = []
    for tok_name, tok_val in token_map.items():
        norm_val = re.sub(r"\s+", "", tok_val.lower())
        reverse_exact.setdefault(norm_val, tok_name)
        nh = _norm_hex(tok_val)
        if nh:
            reverse_exact.setdefault(nh, tok_name)
            hex_tokens.append((tok_name, nh))

    replacements = 0
    fuzzy_replacements = 0

    def _replace_in_value(val: str) -> str:
        nonlocal replacements, fuzzy_replacements

        def _sub_hex(m: re.Match[str]) -> str:
            nonlocal replacements, fuzzy_replacements
            tok, fuzzy = _find_matching_token(m.group(0), reverse_exact, hex_tokens, color_tolerance)
            if tok:
                replacements += 1
                if fuzzy:
                    fuzzy_replacements += 1
                return f"var({tok})"
            return m.group(0)

        def _sub_rgb(m: re.Match[str]) -> str:
            nonlocal replacements
            tok, _ = _find_matching_token(m.group(0), reverse_exact, hex_tokens, 0.0)
            if tok:
                replacements += 1
                return f"var({tok})"
            return m.group(0)

        def _sub_px(m: re.Match[str]) -> str:
            nonlocal replacements
            tok, _ = _find_matching_token(m.group(1), reverse_exact, hex_tokens, 0.0)
            if tok:
                replacements += 1
                return f"var({tok})"
            return m.group(0)

        updated = re.sub(RGB_RE, _sub_rgb, val)
        updated = re.sub(HEX_RE, _sub_hex, updated)
        updated = re.sub(PX_RE, _sub_px, updated)
        return updated

    def _rewrite_block(match: re.Match[str]) -> str:
        header = match.group(1)
        body = match.group(2)
        new_lines: list[str] = []
        for chunk in body.split(";"):
            if ":" not in chunk:
                if chunk.strip():
                    new_lines.append(chunk)
                continue
            prop, val = chunk.split(":", 1)
            if prop.strip().startswith("--"):
                new_lines.append(chunk)
            else:
                new_lines.append(f"{prop}:{_replace_in_value(val)}")
        trailing = ";" if body.rstrip().endswith(";") else ""
        return f"{header}{{{';'.join(new_lines)}{trailing}}}"

    migrated = re.sub(r"([^{}]+)\{([^{}]+)\}", _rewrite_block, _strip_comments(css))
    if (emit_root_block or generated_new) and token_map:
        root_lines = [":root {"] + [f"  {k}: {v};" for k, v in token_map.items()] + ["}", ""]
        migrated = "\n".join(root_lines) + migrated.lstrip()

    return {
        "replacements": replacements,
        "fuzzy_replacements": fuzzy_replacements,
        "token_count": len(token_map),
        "tokens_used": token_map,
        "css": migrated,
    }


def audit_custom_props(css: str) -> dict[str, Any]:
    """Find unused, undefined, and shadowed CSS custom properties plus adoption score."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    decls = _iter_declarations(css)
    declared_counts: Counter[str] = Counter()
    declared_by_selector: dict[tuple[str, str], int] = {}
    referenced: set[str] = set()
    var_ref_count = 0
    hardcoded_count = 0

    for selector, prop, val in decls:
        if prop.startswith("--"):
            declared_counts[prop] += 1
            key = (selector, prop)
            declared_by_selector[key] = declared_by_selector.get(key, 0) + 1
        else:
            hardcoded_count += len(re.findall(HEX_RE, val)) + len(re.findall(RGB_RE, val))
            for px in re.findall(PX_RE, val):
                if px.lower() not in ("0px", "1px"):
                    hardcoded_count += 1
        for ref_name, _ in re.findall(VAR_REF_RE, val):
            referenced.add(ref_name)
            var_ref_count += 1

    declared_set = set(declared_counts.keys())
    unused = sorted(declared_set - referenced)
    undefined = sorted(referenced - declared_set)
    shadowed = sorted(
        f"{sel} -> {prop} ({cnt}x)"
        for (sel, prop), cnt in declared_by_selector.items()
        if cnt > 1
    )
    total_values = var_ref_count + hardcoded_count
    adoption_pct = round((var_ref_count / total_values) * 100.0, 1) if total_values else 100.0

    return {
        "declared_count": len(declared_set),
        "referenced_count": len(referenced),
        "var_reference_uses": var_ref_count,
        "hardcoded_literal_uses": hardcoded_count,
        "adoption_pct": adoption_pct,
        "unused_vars": unused,
        "undefined_vars": undefined,
        "shadowed_declarations": shadowed,
    }


def prune_unused_vars(css: str, keep_prefixes: list[str] | None = None) -> dict[str, Any]:
    """Remove unused CSS custom property declarations while honoring keep_prefixes."""
    audit = audit_custom_props(css)
    prefixes = tuple(p if p.startswith("--") else f"--{p}" for p in (keep_prefixes or []))
    to_remove = {
        name for name in audit["unused_vars"]
        if not any(name.startswith(pref) for pref in prefixes)
    }

    removed: list[str] = []

    def _sub_decl(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in to_remove:
            removed.append(name)
            return ""
        return match.group(0)

    cleaned = re.sub(VAR_DECL_RE, _sub_decl, css)
    cleaned = "\n".join(line for line in cleaned.splitlines() if line.strip() != "" or True)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return {
        "removed_count": len(removed),
        "removed_vars": sorted(set(removed)),
        "kept_unused_vars": sorted(set(audit["unused_vars"]) - to_remove),
        "css": cleaned,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "extract_literals":
            data = extract_literals(css=args["css"], prefix=args.get("prefix", "ds"))
        elif name == "migrate_css_tokens":
            data = migrate_css_tokens(
                css=args["css"],
                tokens=args.get("tokens"),
                color_tolerance=float(args.get("color_tolerance", 0.0)),
                emit_root_block=bool(args.get("emit_root_block", False)),
                prefix=args.get("prefix", "ds"),
            )
        elif name == "audit_custom_props":
            data = audit_custom_props(css=args["css"])
        elif name == "prune_unused_vars":
            data = prune_unused_vars(css=args["css"], keep_prefixes=args.get("keep_prefixes"))
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS Design Token & Variable Refactorer CLI")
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
