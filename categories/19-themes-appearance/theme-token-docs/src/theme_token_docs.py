"""Pure-stdlib W3C DTCG design-token JSON to bilingual Markdown & zero-CDN HTML visual docs."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-token-docs"

_TYPE_LABELS_ZH = {
    "color": "颜色 / Color",
    "dimension": "尺寸与间距 / Dimension",
    "radius": "圆角 / Radius",
    "shadow": "阴影层级 / Shadow",
    "typography": "排版字号 / Typography",
    "fontFamily": "字体族 / Font Family",
    "fontSize": "字号 / Font Size",
    "duration": "动效时长 / Duration",
    "other": "其他令牌 / Other",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_dtcg_tokens",
        "description": "Flatten W3C DTCG token trees, inherit group $type metadata, and resolve {alias} references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "W3C DTCG token tree JSON."},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "render_token_markdown",
        "description": "Compile DTCG tokens into categorized bilingual Markdown specification tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "title": {"type": "string", "default": "Design Token Specification"},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "render_token_html",
        "description": "Compile DTCG tokens into a standalone zero-CDN HTML visual documentation page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
                "title": {"type": "string", "default": "Design Tokens / 设计令牌规范"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "audit_token_docs_coverage",
        "description": "Audit documentation completeness ($description, $type, and valid alias links) for a token tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
            },
            "required": ["tokens"],
        },
    },
]


def _extract_alias_target(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\{([^{}]+)\}", value.strip())
    return match.group(1).strip() if match else None


def _infer_type(path: str, explicit_type: str | None, value: Any) -> str:
    if explicit_type:
        return explicit_type
    low = path.lower()
    if isinstance(value, str):
        val = value.strip().lower()
        if re.fullmatch(r"#[0-9a-f]{3,8}", val) or val.startswith("rgb(") or val.startswith("hsl("):
            return "color"
        if "shadow" in low or "elevation" in low:
            return "shadow"
        if "radius" in low or "radii" in low:
            return "radius"
        if "font" in low and "size" in low:
            return "fontSize"
        if "duration" in low or val.endswith("ms"):
            return "duration"
        if re.fullmatch(r"-?\d+(?:\.\d+)?(px|rem|em|pt)", val):
            return "dimension"
    return "other"


def _walk_dtcg(
    node: dict[str, Any],
    prefix: str,
    inherited_type: str | None,
    out: list[dict[str, Any]],
) -> None:
    group_type = str(node["$type"]).strip() if "$type" in node and isinstance(node["$type"], str) else inherited_type
    for key, child in node.items():
        if key.startswith("$"):
            continue
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(child, dict) and "$value" in child:
            raw_val = child["$value"]
            tok_type = str(child["$type"]).strip() if isinstance(child.get("$type"), str) else group_type
            desc = str(child.get("$description", "")).strip()
            out.append({
                "name": path,
                "css_var": "--" + re.sub(r"[^a-zA-Z0-9_-]+", "-", path.replace(".", "-")).strip("-").lower(),
                "raw_value": raw_val,
                "resolved_value": raw_val,
                "alias_target": _extract_alias_target(raw_val),
                "broken_alias": False,
                "type": _infer_type(path, tok_type, raw_val),
                "has_explicit_type": bool(tok_type),
                "description": desc,
            })
        elif isinstance(child, dict):
            _walk_dtcg(child, path, group_type, out)
        else:
            out.append({
                "name": path,
                "css_var": "--" + re.sub(r"[^a-zA-Z0-9_-]+", "-", path.replace(".", "-")).strip("-").lower(),
                "raw_value": child,
                "resolved_value": child,
                "alias_target": _extract_alias_target(child),
                "broken_alias": False,
                "type": _infer_type(path, group_type, child),
                "has_explicit_type": bool(group_type),
                "description": "",
            })


def parse_dtcg_tokens(tokens: dict[str, Any]) -> dict[str, Any]:
    """Flatten a W3C DTCG token tree and resolve alias chains safely."""
    if not isinstance(tokens, dict) or not tokens:
        raise ValueError("tokens must be a non-empty JSON object.")
    flat: list[dict[str, Any]] = []
    _walk_dtcg(tokens, "", None, flat)
    by_name = {item["name"]: item for item in flat}

    def _resolve(name: str, seen: set[str]) -> tuple[Any, bool]:
        item = by_name.get(name)
        if item is None:
            return None, True
        target = item["alias_target"]
        if not target:
            return item["raw_value"], False
        if target in seen or target not in by_name:
            return item["raw_value"], True
        return _resolve(target, seen | {target})

    groups: dict[str, list[dict[str, Any]]] = {}
    for item in flat:
        if item["alias_target"]:
            val, broken = _resolve(item["name"], {item["name"]})
            item["broken_alias"] = broken
            if not broken:
                item["resolved_value"] = val
                if not item["has_explicit_type"] and item["alias_target"] in by_name:
                    item["type"] = by_name[item["alias_target"]]["type"]
        groups.setdefault(item["type"], []).append(item)

    return {
        "plugin_id": PLUGIN_ID,
        "count": len(flat),
        "group_counts": {k: len(v) for k, v in groups.items()},
        "tokens": flat,
        "groups": groups,
    }


def render_token_markdown(tokens: dict[str, Any], title: str = "Design Token Specification") -> dict[str, Any]:
    """Render categorized bilingual Markdown specification tables for DTCG tokens."""
    parsed = parse_dtcg_tokens(tokens)
    lines = [
        f"# {title}",
        "",
        f"Total tokens / 令牌总数: **{parsed['count']}**",
        "",
    ]
    for tok_type, items in parsed["groups"].items():
        heading = _TYPE_LABELS_ZH.get(tok_type, tok_type)
        lines.extend([
            f"## {heading}",
            "",
            "| Token | CSS Variable | Value / 值 | Alias / 引用 | Description / 说明 |",
            "| --- | --- | --- | --- | --- |",
        ])
        for it in items:
            val_str = str(it["resolved_value"]).replace("|", "\\|")
            alias_str = f"`{{{it['alias_target']}}}`" if it["alias_target"] else "-"
            if it["broken_alias"]:
                alias_str += " (broken)"
            desc_str = (it["description"] or "-").replace("|", "\\|")
            lines.append(f"| `{it['name']}` | `{it['css_var']}` | `{val_str}` | {alias_str} | {desc_str} |")
        lines.append("")
    return {
        "count": parsed["count"],
        "group_count": len(parsed["groups"]),
        "markdown": "\n".join(lines).strip() + "\n",
    }


def _safe_css_preview(tok: dict[str, Any]) -> str:
    val = str(tok["resolved_value"]).strip()
    safe_val = html.escape(val, quote=True)
    tok_type = tok["type"]
    if tok_type == "color" and re.fullmatch(r"(#[0-9a-fA-F]{3,8}|rgba?\([^;{}]+\)|hsla?\([^;{}]+\)|[a-zA-Z]+)", val):
        return f'<span style="display:inline-block;width:36px;height:24px;border-radius:6px;border:1px solid rgba(100,116,139,.4);background:{safe_val}"></span>'
    if tok_type == "radius" and re.fullmatch(r"\d+(?:\.\d+)?(px|rem|em|%)", val):
        return f'<span style="display:inline-block;width:32px;height:24px;border:2px solid #4f46e5;border-radius:{safe_val}"></span>'
    if tok_type == "dimension" and re.fullmatch(r"\d+(?:\.\d+)?(px|rem|em)", val):
        return f'<span style="display:inline-block;height:10px;width:{safe_val};max-width:120px;border-radius:4px;background:#4f46e5"></span>'
    if tok_type == "shadow" and ";" not in val and "}" not in val:
        return f'<span style="display:inline-block;width:36px;height:24px;border-radius:6px;background:#ffffff;box-shadow:{safe_val}"></span>'
    if tok_type == "fontSize" and re.fullmatch(r"\d+(?:\.\d+)?(px|rem|em|pt)", val):
        return f'<span style="font-size:{safe_val};font-weight:600">Aa</span>'
    return '<span style="opacity:.55">-</span>'


def render_token_html(
    tokens: dict[str, Any],
    title: str = "Design Tokens / 设计令牌规范",
    theme: str = "light",
) -> dict[str, Any]:
    """Compile DTCG tokens into a standalone zero-CDN HTML visual documentation page."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    parsed = parse_dtcg_tokens(tokens)
    bg = "#0f172a" if theme == "dark" else "#f8fafc"
    card = "#1e293b" if theme == "dark" else "#ffffff"
    fg = "#e2e8f0" if theme == "dark" else "#0f172a"
    border = "#334155" if theme == "dark" else "#e2e8f0"
    muted = "#94a3b8" if theme == "dark" else "#64748b"

    sections: list[str] = []
    for tok_type, items in parsed["groups"].items():
        heading = html.escape(_TYPE_LABELS_ZH.get(tok_type, tok_type))
        rows = []
        for it in items:
            desc = html.escape(it["description"] or "-")
            alias = html.escape(f"{{{it['alias_target']}}}" if it["alias_target"] else "-")
            rows.append(
                f'<tr><td><code>{html.escape(it["name"])}</code></td>'
                f'<td><code>{html.escape(it["css_var"])}</code></td>'
                f'<td>{_safe_css_preview(it)}</td>'
                f'<td><code>{html.escape(str(it["resolved_value"]))}</code></td>'
                f'<td>{alias}</td>'
                f'<td style="color:{muted}">{desc}</td></tr>'
            )
        sections.append(
            f'<section style="background:{card};border:1px solid {border};border-radius:12px;padding:16px;margin:16px 0">'
            f'<h2 style="margin:0 0 12px;font-size:18px">{heading}</h2>'
            f'<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px">'
            f'<thead><tr style="text-align:left;border-bottom:1px solid {border}">'
            f'<th>Token</th><th>CSS Var</th><th>Preview</th><th>Value</th><th>Alias</th><th>Description</th>'
            f'</tr></thead><tbody>' + "".join(rows) + "</tbody></table></div></section>"
        )

    safe_title = html.escape(title)
    doc = (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        f"<style>body{{margin:0;padding:24px;font-family:system-ui,sans-serif;background:{bg};color:{fg}}}"
        f"th,td{{padding:8px 10px;border-bottom:1px solid {border}}}"
        f"code{{font-size:12px}}</style></head>"
        f"<body><main style=\"max-width:1080px;margin:0 auto\">"
        f"<h1>{safe_title}</h1>"
        f"<p style=\"color:{muted}\">Total tokens / 令牌总数: {parsed['count']}</p>"
        + "".join(sections)
        + "</main></body></html>"
    )
    return {"count": parsed["count"], "theme": theme, "html": doc}


def audit_token_docs_coverage(tokens: dict[str, Any]) -> dict[str, Any]:
    """Measure documentation completeness across a DTCG token tree."""
    parsed = parse_dtcg_tokens(tokens)
    total = parsed["count"]
    with_desc = sum(1 for t in parsed["tokens"] if t["description"])
    with_type = sum(1 for t in parsed["tokens"] if t["has_explicit_type"])
    broken = [t["name"] for t in parsed["tokens"] if t["broken_alias"]]
    desc_pct = round(with_desc / total * 100.0, 1) if total else 0.0
    type_pct = round(with_type / total * 100.0, 1) if total else 0.0
    score = max(0, int(round(desc_pct * 0.5 + type_pct * 0.5 - len(broken) * 15)))
    return {
        "total_tokens": total,
        "with_description": with_desc,
        "with_explicit_type": with_type,
        "description_coverage_pct": desc_pct,
        "type_coverage_pct": type_pct,
        "broken_aliases": broken,
        "score": score,
        "passed": len(broken) == 0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for theme-token-docs."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "parse_dtcg_tokens":
        return parse_dtcg_tokens(tokens=args["tokens"])
    if name == "render_token_markdown":
        return render_token_markdown(
            tokens=args["tokens"],
            title=args.get("title", "Design Token Specification"),
        )
    if name == "render_token_html":
        return render_token_html(
            tokens=args["tokens"],
            title=args.get("title", "Design Tokens / 设计令牌规范"),
            theme=args.get("theme", "light"),
        )
    if name == "audit_token_docs_coverage":
        return audit_token_docs_coverage(tokens=args["tokens"])
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DTCG design-token bilingual docs generator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
