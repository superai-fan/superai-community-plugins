"""Offline W3C DTCG-lite design-token compiler to CSS, Sass, and ES module exports."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-tok-compiler"

_ALIAS_RE = re.compile(r"^\{([a-zA-Z0-9_.-]+)\}$")
_INLINE_ALIAS_RE = re.compile(r"\{([a-zA-Z0-9_.-]+)\}")
_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_tokens",
        "description": "Flatten W3C DTCG-lite token JSON, resolve {alias} chains, and detect circular or missing references.",
        "inputSchema": {
            "type": "object",
            "properties": {"tokens": {"type": "object"}},
            "required": ["tokens"],
        },
    },
    {
        "name": "compile_tokens",
        "description": "Compile DTCG-lite token JSON into css (:root), scss ($var), or js (ES module) output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "format": {"type": "string"},
                "prefix": {"type": "string"},
                "selector": {"type": "string"},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "diff_token_themes",
        "description": "Diff two DTCG-lite token trees (base vs override) for added, removed, and changed values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_tokens": {"type": "object"},
                "target_tokens": {"type": "object"},
            },
            "required": ["base_tokens", "target_tokens"],
        },
    },
    {
        "name": "audit_token_contrast",
        "description": "Check WCAG 2.1 AA/AAA contrast ratios for color token pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "pairs": {"type": "array"},
            },
            "required": ["tokens", "pairs"],
        },
    },
    {
        "name": "token_compiler_summary",
        "description": "Produce combined token resolution health, CSS output, and optional contrast audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "prefix": {"type": "string"},
                "pairs": {"type": "array"},
            },
            "required": ["tokens"],
        },
    },
]


def _flatten_dtcg(tree: dict[str, Any], path: tuple[str, ...] = (), inherited_type: str | None = None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    group_type = tree.get("$type", inherited_type)
    for key, val in tree.items():
        if key.startswith("$"):
            continue
        cur_path = (*path, str(key))
        if isinstance(val, dict) and "$value" in val:
            dotted = ".".join(cur_path)
            out[dotted] = {
                "path": dotted,
                "raw_value": val["$value"],
                "type": val.get("$type", group_type),
                "description": val.get("$description"),
            }
        elif isinstance(val, dict):
            out.update(_flatten_dtcg(val, cur_path, group_type))
    return out


def _resolve_tree(tree: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(tree, dict):
        raise ValueError("tokens must be a JSON object")
    flat = _flatten_dtcg(tree)
    resolved: dict[str, dict[str, Any]] = {}
    errors: list[dict[str, str]] = []
    alias_count = 0

    def resolve_one(name: str, stack: list[str]) -> Any:
        if name in resolved:
            return resolved[name]["value"]
        if name not in flat:
            errors.append({"code": "missing_alias", "token": stack[-1] if stack else name, "target": name, "message": f"Alias target '{name}' not found."})
            return None
        if name in stack:
            cycle = " -> ".join([*stack[stack.index(name) :], name])
            errors.append({"code": "circular_alias", "token": name, "cycle": cycle, "message": f"Circular token alias: {cycle}."})
            return None
        raw = flat[name]["raw_value"]
        if isinstance(raw, str):
            m = _ALIAS_RE.match(raw.strip())
            if m:
                nonlocal alias_count
                alias_count += 1
                return resolve_one(m.group(1), [*stack, name])
            if _INLINE_ALIAS_RE.search(raw):
                def sub_fn(match: re.Match[str]) -> str:
                    nonlocal alias_count
                    alias_count += 1
                    sub_val = resolve_one(match.group(1), [*stack, name])
                    return str(sub_val) if sub_val is not None else match.group(0)
                return _INLINE_ALIAS_RE.sub(sub_fn, raw)
        return raw

    for key, meta in sorted(flat.items()):
        val = resolve_one(key, [])
        resolved[key] = {
            "path": key,
            "raw_value": meta["raw_value"],
            "value": val,
            "type": meta["type"],
            "description": meta["description"],
        }

    return {
        "token_count": len(resolved),
        "alias_resolution_count": alias_count,
        "error_count": len(errors),
        "errors": errors,
        "tokens": resolved,
    }


def _to_css_var_name(path: str, prefix: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", path.replace(".", "-")).strip("-").lower()
    if prefix:
        return f"--{prefix.strip('-')}-{slug}"
    return f"--{slug}"


def _to_js_ident(path: str, prefix: str) -> str:
    raw = f"{prefix}_{path}" if prefix else path
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", raw).strip("_").upper()
    if cleaned and cleaned[0].isdigit():
        cleaned = f"T_{cleaned}"
    return cleaned


def _format_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, list):
        return ", ".join(str(x) for x in val)
    return str(val)


def _resolve_tokens(args: dict[str, Any]) -> dict[str, Any]:
    return _resolve_tree(args.get("tokens"))


def _compile_tokens(args: dict[str, Any]) -> dict[str, Any]:
    fmt = str(args.get("format", "css")).strip().lower()
    if fmt not in {"css", "scss", "js"}:
        raise ValueError("format must be 'css', 'scss', or 'js'")
    prefix = str(args.get("prefix", "")).strip()
    selector = str(args.get("selector", ":root")).strip() or ":root"
    res = _resolve_tree(args.get("tokens"))
    lines: list[str] = []

    if fmt == "css":
        lines.append(f"{selector} {{")
        for key, meta in res["tokens"].items():
            if meta["value"] is None:
                continue
            lines.append(f"  {_to_css_var_name(key, prefix)}: {_format_value(meta['value'])};")
        lines.append("}")
    elif fmt == "scss":
        for key, meta in res["tokens"].items():
            if meta["value"] is None:
                continue
            var = _to_css_var_name(key, prefix).lstrip("-")
            lines.append(f"${var}: {_format_value(meta['value'])};")
    else:
        for key, meta in res["tokens"].items():
            if meta["value"] is None:
                continue
            ident = _to_js_ident(key, prefix)
            lines.append(f"export const {ident} = {json.dumps(meta['value'], ensure_ascii=False)};")

    return {
        "format": fmt,
        "token_count": res["token_count"],
        "error_count": res["error_count"],
        "errors": res["errors"],
        "output": "\n".join(lines),
    }


def _diff_token_themes(args: dict[str, Any]) -> dict[str, Any]:
    base = _resolve_tree(args.get("base_tokens"))["tokens"]
    target = _resolve_tree(args.get("target_tokens"))["tokens"]
    base_keys = set(base.keys())
    target_keys = set(target.keys())
    added = sorted(target_keys - base_keys)
    removed = sorted(base_keys - target_keys)
    changed = [
        {"path": k, "from": base[k]["value"], "to": target[k]["value"]}
        for k in sorted(base_keys & target_keys)
        if base[k]["value"] != target[k]["value"]
    ]
    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def _hex_to_rgb(val: str) -> tuple[int, int, int] | None:
    s = val.strip()
    if not _HEX_RE.match(s):
        return None
    h = s[1:]
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _luminance(rgb: tuple[int, int, int]) -> float:
    def ch(c: int) -> float:
        x = c / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def _audit_token_contrast(args: dict[str, Any]) -> dict[str, Any]:
    resolved = _resolve_tree(args.get("tokens"))["tokens"]
    pairs = args.get("pairs")
    if not isinstance(pairs, list):
        raise ValueError("pairs must be a list")
    results: list[dict[str, Any]] = []
    for idx, pair in enumerate(pairs, start=1):
        if not isinstance(pair, dict) or "fg" not in pair or "bg" not in pair:
            raise ValueError(f"pair #{idx} must specify fg and bg token paths")
        fg_k, bg_k = str(pair["fg"]), str(pair["bg"])
        if fg_k not in resolved or bg_k not in resolved:
            raise ValueError(f"pair #{idx} references unknown token path")
        fg_rgb = _hex_to_rgb(str(resolved[fg_k]["value"]))
        bg_rgb = _hex_to_rgb(str(resolved[bg_k]["value"]))
        if fg_rgb is None or bg_rgb is None:
            raise ValueError(f"pair #{idx} tokens must resolve to #rgb/#rrggbb hex values")
        l1, l2 = _luminance(fg_rgb), _luminance(bg_rgb)
        hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
        ratio = round((hi + 0.05) / (lo + 0.05), 2)
        results.append(
            {
                "fg": fg_k,
                "bg": bg_k,
                "ratio": ratio,
                "aa_normal": ratio >= 4.5,
                "aaa_normal": ratio >= 7.0,
            }
        )
    return {
        "pair_count": len(results),
        "aa_pass_count": sum(1 for r in results if r["aa_normal"]),
        "results": results,
    }


def _token_compiler_summary(args: dict[str, Any]) -> dict[str, Any]:
    compiled = _compile_tokens({"tokens": args.get("tokens"), "format": "css", "prefix": args.get("prefix", "")})
    contrast = _audit_token_contrast({"tokens": args.get("tokens"), "pairs": args["pairs"]}) if "pairs" in args else None
    return {
        "token_count": compiled["token_count"],
        "error_count": compiled["error_count"],
        "errors": compiled["errors"],
        "css_output": compiled["output"],
        "contrast": contrast,
    }


_HANDLERS = {
    "resolve_tokens": _resolve_tokens,
    "compile_tokens": _compile_tokens,
    "diff_token_themes": _diff_token_themes,
    "audit_token_contrast": _audit_token_contrast,
    "token_compiler_summary": _token_compiler_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline W3C DTCG-lite design token compiler.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
