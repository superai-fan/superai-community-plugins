"""Design Token to Tailwind CSS Theme Compiler.

Clean-room pure Python 3.12 stdlib compiler converting W3C DTCG JSON design
tokens into Tailwind v4 CSS @theme blocks, utility maps, validation audits,
and version diff reports.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tailwind-v4-theme"

TYPE_TO_NAMESPACE: dict[str, str] = {
    "color": "color",
    "dimension": "spacing",
    "spacing": "spacing",
    "radius": "radius",
    "borderRadius": "radius",
    "shadow": "shadow",
    "fontFamily": "font",
    "fontSize": "text",
    "fontWeight": "font-weight",
    "lineHeight": "leading",
    "duration": "duration",
}

ALIAS_RE = r"^\{([a-zA-Z0-9_.-]+)\}$"

DEFAULT_DTCG_TOKENS: dict[str, Any] = {
    "color": {
        "brand": {
            "500": {"$type": "color", "$value": "#2563eb"},
            "600": {"$type": "color", "$value": "#1d4ed8"},
        },
        "surface": {
            "canvas": {"$type": "color", "$value": "#ffffff"},
            "subtle": {"$type": "color", "$value": "#f8fafc"},
        },
        "action": {
            "primary": {"$type": "color", "$value": "{color.brand.500}"},
        },
    },
    "spacing": {
        "xs": {"$type": "spacing", "$value": "0.25rem"},
        "sm": {"$type": "spacing", "$value": "0.5rem"},
        "md": {"$type": "spacing", "$value": "1rem"},
        "lg": {"$type": "spacing", "$value": "1.5rem"},
    },
    "radius": {
        "sm": {"$type": "borderRadius", "$value": "0.375rem"},
        "md": {"$type": "borderRadius", "$value": "0.5rem"},
        "lg": {"$type": "borderRadius", "$value": "0.75rem"},
    },
    "shadow": {
        "card": {"$type": "shadow", "$value": "0 4px 12px rgba(15, 23, 42, 0.08)"},
    },
    "typography": {
        "sans": {"$type": "fontFamily", "$value": '"Inter", "PingFang SC", system-ui, sans-serif'},
        "body": {"$type": "fontSize", "$value": "1rem"},
        "title": {"$type": "fontSize", "$value": "1.5rem"},
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_theme_css",
        "description": "Compile W3C DTCG JSON design tokens into a Tailwind v4 CSS @theme block with alias resolution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "DTCG token tree (defaults to DEFAULT_DTCG_TOKENS)."},
                "include_inline": {"type": "boolean", "description": "Emit '@theme inline' instead of '@theme'."},
                "reset_defaults": {"type": "boolean", "description": "Emit '--*: initial;' reset inside @theme."},
                "resolve_aliases": {"type": "boolean", "description": "Inline alias references instead of CSS var() references."},
            },
        },
    },
    {
        "name": "build_utility_map",
        "description": "Generate representative Tailwind utility class mappings from DTCG design tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
            },
        },
    },
    {
        "name": "diff_token_sets",
        "description": "Compare two DTCG token trees and report added, removed, changed, and type-changed tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "validate_dtcg_tokens",
        "description": "Validate DTCG token structure, $type metadata, unresolved aliases, and reference cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
            },
        },
    },
]


def _slug_segment(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw.strip().lower()).strip("-")
    return cleaned or "token"


def _flatten_dtcg(tree: dict[str, Any], prefix: tuple[str, ...] = (), inherited_type: str | None = None) -> dict[str, dict[str, Any]]:
    """Flatten nested DTCG JSON tree into dot-path -> {type, value, description}."""
    if not isinstance(tree, dict):
        raise ValueError("DTCG token tree must be a JSON object.")
    flat: dict[str, dict[str, Any]] = {}
    group_type = tree.get("$type") if isinstance(tree.get("$type"), str) else inherited_type

    for key, val in tree.items():
        if key.startswith("$"):
            continue
        path = (*prefix, str(key))
        if isinstance(val, dict) and "$value" in val:
            tok_type = val.get("$type") if isinstance(val.get("$type"), str) else group_type
            flat[".".join(path)] = {
                "path": ".".join(path),
                "segments": list(path),
                "type": tok_type,
                "value": val["$value"],
                "description": val.get("$description"),
            }
        elif isinstance(val, dict):
            flat.update(_flatten_dtcg(val, prefix=path, inherited_type=group_type))
    return flat


def _token_css_var(entry: dict[str, Any]) -> str:
    tok_type = entry.get("type") or ""
    segs = [_slug_segment(s) for s in entry["segments"]]
    namespace = TYPE_TO_NAMESPACE.get(tok_type)
    if not namespace:
        if segs[0] in ("color", "colors"):
            namespace = "color"
        elif segs[0] in ("space", "spacing"):
            namespace = "spacing"
        elif segs[0] in ("radius", "radii"):
            namespace = "radius"
        elif segs[0] in ("shadow", "shadows"):
            namespace = "shadow"
        elif segs[0] in ("font", "typography"):
            namespace = "text"
        else:
            namespace = segs[0]
    if segs[0] == namespace and len(segs) > 1:
        tail = segs[1:]
    elif segs[0] in ("colors", "radii", "shadows", "typography") and len(segs) > 1:
        tail = segs[1:]
    else:
        tail = segs
    return f"--{namespace}-{'-'.join(tail)}"


def _resolve_value(
    path: str,
    flat: dict[str, dict[str, Any]],
    resolve_aliases: bool,
    stack: tuple[str, ...] = (),
) -> tuple[str, list[str]]:
    if path in stack:
        cycle = " -> ".join((*stack, path))
        return "", [f"Cyclic alias detected: {cycle}"]
    entry = flat[path]
    raw = entry["value"]
    if isinstance(raw, list):
        return ", ".join(str(x) for x in raw), []
    if isinstance(raw, dict):
        return json.dumps(raw, ensure_ascii=False), []
    text = str(raw).strip()
    match = re.fullmatch(ALIAS_RE, text)
    if not match:
        return text, []
    target = match.group(1)
    if target not in flat:
        return text, [f"Unresolved alias '{target}' referenced by '{path}'."]
    if not resolve_aliases:
        return f"var({_token_css_var(flat[target])})", []
    return _resolve_value(target, flat, True, stack=(*stack, path))


def validate_dtcg_tokens(tokens: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate DTCG token structure, $type annotations, aliases, and cycles."""
    source = tokens if tokens is not None else DEFAULT_DTCG_TOKENS
    flat = _flatten_dtcg(source)
    errors: list[str] = []
    warnings: list[str] = []
    type_counts: dict[str, int] = {}

    for path, entry in sorted(flat.items()):
        tok_type = entry["type"]
        if not tok_type:
            warnings.append(f"Token '{path}' is missing $type.")
            type_counts["untyped"] = type_counts.get("untyped", 0) + 1
        else:
            type_counts[tok_type] = type_counts.get(tok_type, 0) + 1
            if tok_type not in TYPE_TO_NAMESPACE:
                warnings.append(f"Token '{path}' uses non-standard $type '{tok_type}'.")
        _, errs = _resolve_value(path, flat, resolve_aliases=True)
        errors.extend(errs)

    return {
        "valid": len(errors) == 0,
        "token_count": len(flat),
        "type_counts": type_counts,
        "errors": errors,
        "warnings": warnings,
    }


def compile_theme_css(
    tokens: dict[str, Any] | None = None,
    include_inline: bool = False,
    reset_defaults: bool = False,
    resolve_aliases: bool = False,
) -> dict[str, Any]:
    """Compile DTCG JSON tokens into a Tailwind v4 @theme CSS block."""
    source = tokens if tokens is not None else DEFAULT_DTCG_TOKENS
    flat = _flatten_dtcg(source)
    if not flat:
        raise ValueError("No DTCG tokens with '$value' found in input.")

    header = "@theme inline {" if include_inline else "@theme {"
    lines = [header]
    if reset_defaults:
        lines.append("  --*: initial;")
    variables: dict[str, str] = {}
    errors: list[str] = []

    for path in sorted(flat.keys()):
        entry = flat[path]
        css_var = _token_css_var(entry)
        css_val, errs = _resolve_value(path, flat, resolve_aliases=resolve_aliases)
        errors.extend(errs)
        variables[css_var] = css_val
        lines.append(f"  {css_var}: {css_val};")
    lines.append("}")

    return {
        "token_count": len(variables),
        "include_inline": include_inline,
        "resolve_aliases": resolve_aliases,
        "errors": errors,
        "variables": variables,
        "css": "\n".join(lines),
    }


def build_utility_map(tokens: dict[str, Any] | None = None) -> dict[str, Any]:
    """Derive representative Tailwind utility class names from compiled tokens."""
    compiled = compile_theme_css(tokens=tokens, resolve_aliases=False)
    utilities: dict[str, list[str]] = {}
    for var_name in compiled["variables"]:
        body = var_name[2:]
        if body.startswith("color-"):
            suffix = body[len("color-"):]
            utilities[var_name] = [f"bg-{suffix}", f"text-{suffix}", f"border-{suffix}"]
        elif body.startswith("spacing-"):
            suffix = body[len("spacing-"):]
            utilities[var_name] = [f"p-{suffix}", f"m-{suffix}", f"gap-{suffix}"]
        elif body.startswith("radius-"):
            suffix = body[len("radius-"):]
            utilities[var_name] = [f"rounded-{suffix}"]
        elif body.startswith("shadow-"):
            suffix = body[len("shadow-"):]
            utilities[var_name] = [f"shadow-{suffix}"]
        elif body.startswith("text-"):
            suffix = body[len("text-"):]
            utilities[var_name] = [f"text-{suffix}"]
        elif body.startswith("font-"):
            suffix = body[len("font-"):]
            utilities[var_name] = [f"font-{suffix}"]
        else:
            utilities[var_name] = [body]
    return {
        "token_count": len(utilities),
        "utility_count": sum(len(v) for v in utilities.values()),
        "utilities": utilities,
    }


def diff_token_sets(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare two DTCG token trees and classify added, removed, changed, and type-changed tokens."""
    flat_before = _flatten_dtcg(before)
    flat_after = _flatten_dtcg(after)
    keys_b = set(flat_before.keys())
    keys_a = set(flat_after.keys())

    added = sorted(keys_a - keys_b)
    removed = sorted(keys_b - keys_a)
    changed: list[dict[str, Any]] = []
    type_changed: list[dict[str, Any]] = []

    for key in sorted(keys_a & keys_b):
        eb = flat_before[key]
        ea = flat_after[key]
        if eb["value"] != ea["value"]:
            changed.append({"path": key, "before": eb["value"], "after": ea["value"]})
        if eb["type"] != ea["type"]:
            type_changed.append({"path": key, "before_type": eb["type"], "after_type": ea["type"]})

    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "type_changed_count": len(type_changed),
        "added": added,
        "removed": removed,
        "changed": changed,
        "type_changed": type_changed,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "compile_theme_css":
            data = compile_theme_css(
                tokens=args.get("tokens"),
                include_inline=bool(args.get("include_inline", False)),
                reset_defaults=bool(args.get("reset_defaults", False)),
                resolve_aliases=bool(args.get("resolve_aliases", False)),
            )
        elif name == "build_utility_map":
            data = build_utility_map(tokens=args.get("tokens"))
        elif name == "diff_token_sets":
            data = diff_token_sets(before=args["before"], after=args["after"])
        elif name == "validate_dtcg_tokens":
            data = validate_dtcg_tokens(tokens=args.get("tokens"))
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Design Token to Tailwind CSS Theme Compiler CLI")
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
