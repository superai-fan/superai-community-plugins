"""YAML Config to Reference Docs Generator (YAML 配置转参考文档生成器).

Pure Python 3.12 standard-library plugin providing:
- Comment-annotated YAML-subset config parser with nested dot-path keys
- Automatic type inference, default extraction, and ENV_VAR derivation
- Grouped Markdown and zero-CDN self-contained HTML reference rendering
- Annotated env.example template generation
"""

from __future__ import annotations

import argparse
from collections import OrderedDict
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-yaml-doc-schema"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_annotated_yaml",
        "description": "Parse YAML-subset config templates with # doc comments into structured entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "yaml_text": {"type": "string"},
                "env_prefix": {"type": "string", "default": "APP"},
            },
            "required": ["yaml_text"],
        },
    },
    {
        "name": "render_config_markdown",
        "description": "Render annotated YAML config entries as grouped Markdown reference tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "yaml_text": {"type": "string"},
                "title": {"type": "string", "default": "Configuration Reference"},
                "env_prefix": {"type": "string", "default": "APP"},
            },
            "required": ["yaml_text"],
        },
    },
    {
        "name": "render_config_html",
        "description": "Render a zero-CDN self-contained HTML configuration reference document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "yaml_text": {"type": "string"},
                "title": {"type": "string", "default": "Configuration Reference"},
                "env_prefix": {"type": "string", "default": "APP"},
            },
            "required": ["yaml_text"],
        },
    },
    {
        "name": "generate_env_template",
        "description": "Generate an annotated env.example template mapped from YAML config keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "yaml_text": {"type": "string"},
                "env_prefix": {"type": "string", "default": "APP"},
            },
            "required": ["yaml_text"],
        },
    },
]


def _infer_value_and_type(raw: str) -> tuple[Any, str]:
    s = raw.strip()
    if s == "" or s.lower() in ("null", "~"):
        return None, "null"
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1], "string"
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        items = [x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()] if inner else []
        return items, "array"
    if s.lower() in ("true", "false"):
        return s.lower() == "true", "boolean"
    if re.fullmatch(r"-?\d+", s):
        return int(s), "integer"
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s), "number"
    return s, "string"


def _to_env_name(path: str, prefix: str) -> str:
    clean_path = re.sub(r"[^A-Za-z0-9]+", "_", path).strip("_").upper()
    clean_prefix = re.sub(r"[^A-Za-z0-9]+", "_", prefix).strip("_").upper()
    return f"{clean_prefix}_{clean_path}" if clean_prefix else clean_path


def _split_inline_comment(val: str) -> tuple[str, str]:
    in_single = False
    in_double = False
    for idx, ch in enumerate(val):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or val[idx - 1].isspace():
                return val[:idx].strip(), val[idx + 1 :].strip()
    return val.strip(), ""


def parse_annotated_yaml(yaml_text: str, env_prefix: str = "APP") -> dict[str, Any]:
    """Parse comment-annotated YAML-subset config templates into flat entries."""
    if not isinstance(yaml_text, str):
        raise ValueError("yaml_text must be a string")

    stack: list[tuple[int, str]] = []
    comment_buf: list[str] = []
    entries: list[dict[str, Any]] = []
    undocumented_count = 0

    for line in yaml_text.replace("\r\n", "\n").splitlines():
        stripped = line.strip()
        if not stripped:
            comment_buf = []
            continue
        if stripped.startswith("#"):
            comment_buf.append(stripped.lstrip("#").strip())
            continue
        if stripped.startswith("- "):
            if entries and entries[-1]["type"] == "array":
                item_val, _ = _infer_value_and_type(stripped[2:])
                entries[-1]["default"].append(item_val)
            continue
        if ":" not in stripped:
            continue

        indent = len(line) - len(line.lstrip(" "))
        key_part, val_part = stripped.split(":", 1)
        key = key_part.strip()
        raw_val, inline_comment = _split_inline_comment(val_part)

        while stack and stack[-1][0] >= indent:
            stack.pop()

        full_path = ".".join([k for _, k in stack] + [key])
        section = stack[0][1] if stack else key
        doc_parts = list(comment_buf)
        if inline_comment:
            doc_parts.append(inline_comment)
        description = " ".join(doc_parts).strip()
        comment_buf = []

        if raw_val == "":
            # Treat as nested mapping parent
            stack.append((indent, key))
            continue

        val, vtype = _infer_value_and_type(raw_val)
        if not description:
            undocumented_count += 1
        entries.append(
            {
                "path": full_path,
                "section": section,
                "key": key,
                "type": vtype,
                "default": val,
                "default_display": json.dumps(val, ensure_ascii=False) if isinstance(val, (list, bool)) or val is None else str(val),
                "env_var": _to_env_name(full_path, env_prefix),
                "description": description,
            }
        )

    return {
        "entry_count": len(entries),
        "undocumented_count": undocumented_count,
        "env_prefix": env_prefix,
        "entries": entries,
    }


def _group_by_section(entries: list[dict[str, Any]]) -> OrderedDict[str, list[dict[str, Any]]]:
    grouped: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for e in entries:
        grouped.setdefault(e["section"], []).append(e)
    return grouped


def render_config_markdown(
    yaml_text: str,
    title: str = "Configuration Reference",
    env_prefix: str = "APP",
) -> dict[str, Any]:
    """Render grouped Markdown configuration reference tables."""
    parsed = parse_annotated_yaml(yaml_text, env_prefix=env_prefix)
    grouped = _group_by_section(parsed["entries"])
    lines = [
        f"# {title}",
        "",
        f"Total keys: **{parsed['entry_count']}** | Undocumented: **{parsed['undocumented_count']}** | Env prefix: `{env_prefix}`",
        "",
    ]
    for sec, items in grouped.items():
        lines.extend([
            f"## `{sec}`",
            "",
            "| Key | Type | Default | Env Var | Description |",
            "| --- | --- | --- | --- | --- |",
        ])
        for it in items:
            desc = it["description"].replace("|", "/") or "-"
            lines.append(
                f"| `{it['path']}` | `{it['type']}` | `{it['default_display']}` | `{it['env_var']}` | {desc} |"
            )
        lines.append("")

    return {
        "entry_count": parsed["entry_count"],
        "section_count": len(grouped),
        "markdown": "\n".join(lines).strip(),
    }


def render_config_html(
    yaml_text: str,
    title: str = "Configuration Reference",
    env_prefix: str = "APP",
) -> dict[str, Any]:
    """Render a zero-CDN self-contained HTML configuration reference page."""
    parsed = parse_annotated_yaml(yaml_text, env_prefix=env_prefix)
    grouped = _group_by_section(parsed["entries"])
    safe_title = html.escape(title)

    sections_html: list[str] = []
    for sec, items in grouped.items():
        rows = "".join(
            "<tr>"
            f"<td><code>{html.escape(it['path'])}</code></td>"
            f'<td><span class="tbadge">{html.escape(it["type"])}</span></td>'
            f"<td><code>{html.escape(it['default_display'])}</code></td>"
            f"<td><code>{html.escape(it['env_var'])}</code></td>"
            f"<td>{html.escape(it['description'] or '-')}</td>"
            "</tr>"
            for it in items
        )
        sections_html.append(
            f'<section><h2>{html.escape(sec)}</h2>'
            "<table><thead><tr><th>Key</th><th>Type</th><th>Default</th><th>Env Var</th><th>Description</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></section>"
        )

    css = """
    * { box-sizing: border-box; }
    body { margin: 0; padding: 28px; font-family: "Segoe UI", "PingFang SC", sans-serif; background: #f8fafc; color: #0f172a; }
    .wrap { max-width: 980px; margin: 0 auto; }
    h1 { margin: 0 0 8px 0; font-size: 1.6rem; }
    .meta { color: #64748b; margin-bottom: 18px; font-size: 0.9rem; }
    h2 { margin: 22px 0 8px 0; color: #163a5f; font-size: 1.15rem; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; font-size: 0.88rem; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
    th { background: #163a5f; color: #ffffff; }
    .tbadge { background: #e0f2fe; color: #075985; padding: 2px 6px; border-radius: 4px; font-size: 0.76rem; font-weight: 700; }
    """
    doc = (
        f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{safe_title}</title>'
        f"<style>{css}</style></head><body><div class=\"wrap\"><h1>{safe_title}</h1>"
        f'<div class="meta">Keys: {parsed["entry_count"]} &middot; Sections: {len(grouped)} &middot; Env Prefix: <code>{html.escape(env_prefix)}</code></div>'
        f"{''.join(sections_html)}</div></body></html>"
    )
    return {"entry_count": parsed["entry_count"], "html_bytes": len(doc.encode("utf-8")), "html": doc}


def generate_env_template(yaml_text: str, env_prefix: str = "APP") -> dict[str, Any]:
    """Generate a commented env.example template from annotated YAML config."""
    parsed = parse_annotated_yaml(yaml_text, env_prefix=env_prefix)
    lines = ["# Generated env.example template", ""]
    for it in parsed["entries"]:
        if it["description"]:
            lines.append(f"# {it['description']} ({it['type']})")
        else:
            lines.append(f"# {it['path']} ({it['type']})")
        val = "" if it["default"] is None else (
            ",".join(str(x) for x in it["default"]) if isinstance(it["default"], list) else (
                "true" if it["default"] is True else ("false" if it["default"] is False else str(it["default"]))
            )
        )
        lines.append(f"{it['env_var']}={val}")
        lines.append("")
    return {
        "variable_count": parsed["entry_count"],
        "template_name": "env.example",
        "content": "\n".join(lines).strip(),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_annotated_yaml":
        return parse_annotated_yaml(yaml_text=args.get("yaml_text", ""), env_prefix=args.get("env_prefix", "APP"))
    if name == "render_config_markdown":
        return render_config_markdown(
            yaml_text=args.get("yaml_text", ""),
            title=args.get("title", "Configuration Reference"),
            env_prefix=args.get("env_prefix", "APP"),
        )
    if name == "render_config_html":
        return render_config_html(
            yaml_text=args.get("yaml_text", ""),
            title=args.get("title", "Configuration Reference"),
            env_prefix=args.get("env_prefix", "APP"),
        )
    if name == "generate_env_template":
        return generate_env_template(yaml_text=args.get("yaml_text", ""), env_prefix=args.get("env_prefix", "APP"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="YAML Config to Reference Docs Generator CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
