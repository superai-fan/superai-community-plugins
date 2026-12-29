"""Zero-Dep CSS Theme Minifier & Dead-Rule Pruner.

Clean-room pure Python 3.12 stdlib CSS minifier that strips comments and
whitespace, shortens hex literals, merges duplicate top-level selectors, prunes
unused :root custom properties, and reports raw and gzip byte savings.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-css-minify"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "minify_css",
        "description": "Minify CSS theme text, optionally merging duplicate selectors, shortening hex, and pruning unused :root vars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "merge_duplicates": {"type": "boolean", "description": "Merge duplicate top-level selectors (default true)."},
                "prune_unused_vars": {"type": "boolean", "description": "Remove unreferenced :root custom properties (default false)."},
                "keep_prefixes": {"type": "array", "items": {"type": "string"}},
                "shorten_hex": {"type": "boolean", "description": "Shorten #rrggbb to #rgb when lossless (default true)."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "merge_duplicate_selectors",
        "description": "Merge repeated top-level CSS selector blocks and report collapsed declarations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "find_dead_rules",
        "description": "Audit CSS for empty rules, duplicate overridden properties, and unused :root custom properties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "measure_css_savings",
        "description": "Measure raw UTF-8 and gzip byte savings between original and minified CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_css": {"type": "string"},
                "optimized_css": {"type": "string"},
            },
            "required": ["original_css", "optimized_css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _gzip_len(text: str) -> int:
    return len(gzip.compress(text.encode("utf-8"), compresslevel=6, mtime=0))


def _shorten_hex_tokens(value: str) -> str:
    def _sub(match: re.Match[str]) -> str:
        hx = match.group(1).lower()
        if hx[0] == hx[1] and hx[2] == hx[3] and hx[4] == hx[5]:
            return f"#{hx[0]}{hx[2]}{hx[4]}"
        return f"#{hx}"

    return re.sub(r"#([0-9a-fA-F]{6})\b", _sub, value)


def _parse_top_level_blocks(css: str) -> list[tuple[str, str]]:
    """Parse top-level CSS blocks while preserving nested at-rule bodies intact."""
    cleaned = _strip_comments(css)
    blocks: list[tuple[str, str]] = []
    idx = 0
    length = len(cleaned)
    while idx < length:
        open_pos = cleaned.find("{", idx)
        if open_pos == -1:
            break
        selector = " ".join(cleaned[idx:open_pos].split())
        depth = 1
        cursor = open_pos + 1
        while cursor < length and depth > 0:
            ch = cleaned[cursor]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            cursor += 1
        body = cleaned[open_pos + 1 : cursor - 1].strip() if depth == 0 else cleaned[open_pos + 1 :].strip()
        if selector:
            blocks.append((selector, body))
        idx = cursor
    return blocks


def _parse_declarations(body: str) -> list[tuple[str, str]]:
    decls: list[tuple[str, str]] = []
    for raw in body.split(";"):
        if ":" not in raw:
            continue
        prop, val = raw.split(":", 1)
        clean_prop = prop.strip()
        if not clean_prop.startswith("--"):
            clean_prop = clean_prop.lower()
        clean_val = " ".join(val.split())
        if clean_prop and clean_val:
            decls.append((clean_prop, clean_val))
    return decls


def _dedup_declarations(decls: list[tuple[str, str]]) -> tuple[list[tuple[str, str]], int]:
    """Keep the last declaration for each property name while preserving order."""
    last_index: dict[str, int] = {}
    for pos, (prop, _) in enumerate(decls):
        last_index[prop] = pos
    kept = [pair for pos, pair in enumerate(decls) if last_index[pair[0]] == pos]
    return kept, len(decls) - len(kept)


def _referenced_vars(css: str) -> set[str]:
    return set(re.findall(r"var\(\s*(--[a-zA-Z0-9_-]+)", _strip_comments(css)))


def find_dead_rules(css: str) -> dict[str, Any]:
    """Report empty blocks, unused :root variables, and duplicate overridden declarations."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    blocks = _parse_top_level_blocks(css)
    refs = _referenced_vars(css)
    empty_selectors: list[str] = []
    root_vars: set[str] = set()
    overridden: list[dict[str, str]] = []
    seen_selectors: dict[str, int] = {}

    for sel, body in blocks:
        if not body:
            empty_selectors.append(sel)
            continue
        seen_selectors[sel] = seen_selectors.get(sel, 0) + 1
        if sel.startswith("@"):
            continue
        decls = _parse_declarations(body)
        seen_props: dict[str, str] = {}
        for prop, val in decls:
            if sel == ":root" and prop.startswith("--"):
                root_vars.add(prop)
            if prop in seen_props:
                overridden.append({"selector": sel, "property": prop, "shadowed_value": seen_props[prop]})
            seen_props[prop] = val

    duplicate_selectors = sorted(s for s, count in seen_selectors.items() if count > 1)
    unused_root_vars = sorted(root_vars - refs)
    return {
        "block_count": len(blocks),
        "empty_rules": empty_selectors,
        "duplicate_selectors": duplicate_selectors,
        "unused_root_vars": unused_root_vars,
        "overridden_declarations": overridden,
    }


def merge_duplicate_selectors(css: str) -> dict[str, Any]:
    """Merge repeated top-level CSS selector blocks and deduplicate properties."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    blocks = _parse_top_level_blocks(css)
    order: list[str] = []
    merged_decls: dict[str, list[tuple[str, str]]] = {}
    passthrough: list[tuple[str, str]] = []
    merged_count = 0

    for sel, body in blocks:
        if not body:
            continue
        if sel.startswith("@") or "{" in body:
            passthrough.append((sel, body))
            continue
        decls = _parse_declarations(body)
        if sel not in merged_decls:
            order.append(sel)
            merged_decls[sel] = list(decls)
        else:
            merged_decls[sel].extend(decls)
            merged_count += 1

    collapsed_props = 0
    rendered_parts: list[str] = []
    for sel in order:
        kept, dropped = _dedup_declarations(merged_decls[sel])
        collapsed_props += dropped
        if kept:
            decl_text = "\n".join(f"  {p}: {v};" for p, v in kept)
            rendered_parts.append(f"{sel} {{\n{decl_text}\n}}")
    for sel, body in passthrough:
        rendered_parts.append(f"{sel} {{\n  {body}\n}}")

    return {
        "blocks_before": len(blocks),
        "merged_blocks": merged_count,
        "collapsed_properties": collapsed_props,
        "css": "\n\n".join(rendered_parts),
    }


def measure_css_savings(original_css: str, optimized_css: str) -> dict[str, Any]:
    """Compute raw UTF-8 and gzip byte savings."""
    raw_before = len(original_css.encode("utf-8"))
    raw_after = len(optimized_css.encode("utf-8"))
    gz_before = _gzip_len(original_css)
    gz_after = _gzip_len(optimized_css)
    raw_pct = round(((raw_before - raw_after) / raw_before) * 100.0, 2) if raw_before else 0.0
    gz_pct = round(((gz_before - gz_after) / gz_before) * 100.0, 2) if gz_before else 0.0
    return {
        "raw_bytes_before": raw_before,
        "raw_bytes_after": raw_after,
        "raw_saved_bytes": raw_before - raw_after,
        "raw_saved_pct": raw_pct,
        "gzip_bytes_before": gz_before,
        "gzip_bytes_after": gz_after,
        "gzip_saved_bytes": gz_before - gz_after,
        "gzip_saved_pct": gz_pct,
    }


def _compact_selector(sel: str) -> str:
    s = " ".join(sel.split())
    s = re.sub(r"\s*([,>+~])\s*", r"\1", s)
    return s


def minify_css(
    css: str,
    merge_duplicates: bool = True,
    prune_unused_vars: bool = False,
    keep_prefixes: list[str] | None = None,
    shorten_hex: bool = True,
) -> dict[str, Any]:
    """Minify a CSS theme stylesheet and return savings telemetry."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    working = merge_duplicate_selectors(css)["css"] if merge_duplicates else _strip_comments(css)
    blocks = _parse_top_level_blocks(working)
    refs = _referenced_vars(working)
    prefixes = tuple(p if p.startswith("--") else f"--{p}" for p in (keep_prefixes or []))
    pruned_vars: list[str] = []
    out_chunks: list[str] = []

    for sel, body in blocks:
        if not body:
            continue
        if sel.startswith("@") or "{" in body:
            inner_min = minify_css(
                body,
                merge_duplicates=merge_duplicates,
                prune_unused_vars=False,
                shorten_hex=shorten_hex,
            )["css"]
            out_chunks.append(f"{_compact_selector(sel)}{{{inner_min}}}")
            continue
        decls = _parse_declarations(body)
        kept, _ = _dedup_declarations(decls)
        final_decls: list[str] = []
        for prop, val in kept:
            if prune_unused_vars and sel == ":root" and prop.startswith("--"):
                if prop not in refs and not any(prop.startswith(pref) for pref in prefixes):
                    pruned_vars.append(prop)
                    continue
            clean_val = re.sub(r"\s*,\s*", ",", val)
            if shorten_hex:
                clean_val = _shorten_hex_tokens(clean_val)
            final_decls.append(f"{prop}:{clean_val}")
        if final_decls:
            out_chunks.append(f"{_compact_selector(sel)}{{{';'.join(final_decls)}}}")

    minified = "".join(out_chunks)
    return {
        "pruned_var_count": len(pruned_vars),
        "pruned_vars": sorted(set(pruned_vars)),
        "savings": measure_css_savings(css, minified),
        "css": minified,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "minify_css":
            data = minify_css(
                css=args["css"],
                merge_duplicates=bool(args.get("merge_duplicates", True)),
                prune_unused_vars=bool(args.get("prune_unused_vars", False)),
                keep_prefixes=args.get("keep_prefixes"),
                shorten_hex=bool(args.get("shorten_hex", True)),
            )
        elif name == "merge_duplicate_selectors":
            data = merge_duplicate_selectors(css=args["css"])
        elif name == "find_dead_rules":
            data = find_dead_rules(css=args["css"])
        elif name == "measure_css_savings":
            data = measure_css_savings(
                original_css=args["original_css"],
                optimized_css=args["optimized_css"],
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-Dep CSS Theme Minifier & Dead-Rule Pruner CLI")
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
