"""Pure-stdlib lossless and near-lossless prompt and JSON Schema compactor."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-minify-kit"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_DECORATIVE_LINE_RE = re.compile(r"^\s*[=\-*_~]{3,}\s*$")
_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}|(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})|\$([A-Za-z_][A-Za-z0-9_]*)"
)

_SCHEMA_DROP_KEYS: frozenset[str] = frozenset({
    "$schema",
    "$id",
    "$comment",
    "examples",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "minify_prompt",
        "description": "Minify a prompt while protecting code fences and verifying placeholder parity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "strip_comments": {"type": "boolean"},
                "strip_dividers": {"type": "boolean"},
                "collapse_spaces": {"type": "boolean"},
                "strip_markdown_emphasis": {"type": "boolean"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "minify_schema",
        "description": "Compact a JSON Schema object by stripping non-essential metadata and whitespace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "object"},
                "drop_title": {"type": "boolean"},
                "drop_descriptions": {"type": "boolean"},
                "max_desc_chars": {"type": "integer"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "minify_tool_specs",
        "description": "Compact an entire MCP TOOL_SPEC catalog and report aggregate token savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {"type": "array", "items": {"type": "object"}},
                "drop_title": {"type": "boolean"},
                "drop_param_descriptions": {"type": "boolean"},
            },
            "required": ["tools"],
        },
    },
    {
        "name": "verify_lossless_vars",
        "description": "Verify placeholder parity between original and minified prompt text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "original": {"type": "string"},
                "minified": {"type": "string"},
            },
            "required": ["original", "minified"],
        },
    },
]


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def _extract_vars(text: str) -> list[str]:
    return sorted({m.group(1) or m.group(2) or m.group(3) for m in _PLACEHOLDER_RE.finditer(text)})


def _telemetry(orig: str, comp: str) -> dict[str, Any]:
    bt = _est_tokens(orig)
    at = _est_tokens(comp)
    saved_t = max(0, bt - at)
    bb = len(orig.encode("utf-8"))
    ab = len(comp.encode("utf-8"))
    return {
        "before_tokens": bt,
        "after_tokens": at,
        "tokens_saved": saved_t,
        "token_savings_pct": round((saved_t / bt * 100.0) if bt else 0.0, 2),
        "before_bytes": bb,
        "after_bytes": ab,
        "byte_savings_pct": round(((bb - ab) / bb * 100.0) if bb else 0.0, 2),
    }


def verify_lossless_vars(original: str, minified: str) -> dict[str, Any]:
    """Compare placeholder variable sets between original and minified text."""
    if not isinstance(original, str) or not isinstance(minified, str):
        raise ValueError("original and minified must be strings")
    v_orig = set(_extract_vars(original))
    v_min = set(_extract_vars(minified))
    missing = sorted(v_orig - v_min)
    added = sorted(v_min - v_orig)
    return {
        "lossless": not missing and not added,
        "missing": missing,
        "added": added,
        "variable_count": len(v_orig),
    }


def minify_prompt(
    text: str,
    strip_comments: bool = True,
    strip_dividers: bool = True,
    collapse_spaces: bool = True,
    strip_markdown_emphasis: bool = False,
) -> dict[str, Any]:
    """Minify a prompt string while keeping fenced code blocks intact."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    out_lines: list[str] = []
    in_fence = False
    comments_removed = 0
    dividers_removed = 0
    blank_collapsed = 0
    prev_blank = False

    working = text.replace("\r\n", "\n").replace("\r", "\n")
    # Remove HTML comments only outside fenced blocks.
    fence_chunks = re.split(r"(```.*?```)", working, flags=re.DOTALL)
    rebuilt: list[str] = []
    for chunk in fence_chunks:
        if chunk.startswith("```") and chunk.endswith("```") and len(chunk) >= 6:
            rebuilt.append(chunk)
        else:
            if strip_comments:
                chunk, cnt = _HTML_COMMENT_RE.subn("", chunk)
                comments_removed += cnt
            rebuilt.append(chunk)
    working = "".join(rebuilt)

    for raw_line in working.split("\n"):
        if raw_line.strip().startswith("```"):
            in_fence = not in_fence
            out_lines.append(raw_line.strip())
            prev_blank = False
            continue
        if in_fence:
            out_lines.append(raw_line.rstrip())
            prev_blank = False
            continue

        line = raw_line.strip()
        if not line:
            if prev_blank:
                blank_collapsed += 1
                continue
            out_lines.append("")
            prev_blank = True
            continue
        if strip_dividers and _DECORATIVE_LINE_RE.match(line):
            dividers_removed += 1
            continue
        if collapse_spaces:
            line = re.sub(r"[ \t]{2,}", " ", line)
        if strip_markdown_emphasis:
            line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
            line = re.sub(r"__([^_]+)__", r"\1", line)
        out_lines.append(line)
        prev_blank = False

    minified = "\n".join(out_lines).strip()
    parity = verify_lossless_vars(text, minified)
    return {
        "minified_text": minified,
        "lossless_placeholders": parity["lossless"],
        "comments_removed": comments_removed,
        "dividers_removed": dividers_removed,
        "blank_lines_collapsed": blank_collapsed,
        **_telemetry(text, minified),
    }


def _compact_schema_node(
    node: Any,
    drop_title: bool,
    drop_descriptions: bool,
    max_desc_chars: int | None,
    removed_keys: list[str],
) -> Any:
    if isinstance(node, list):
        return [_compact_schema_node(x, drop_title, drop_descriptions, max_desc_chars, removed_keys) for x in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for k, v in node.items():
        if k in _SCHEMA_DROP_KEYS:
            removed_keys.append(k)
            continue
        if drop_title and k == "title":
            removed_keys.append(k)
            continue
        if k == "description" and isinstance(v, str):
            if drop_descriptions:
                removed_keys.append(k)
                continue
            cleaned_desc = re.sub(r"\s+", " ", v.strip())
            if max_desc_chars is not None and len(cleaned_desc) > max_desc_chars:
                cleaned_desc = cleaned_desc[:max_desc_chars].rstrip()
            out[k] = cleaned_desc
            continue
        out[k] = _compact_schema_node(v, drop_title, drop_descriptions, max_desc_chars, removed_keys)
    return out


def minify_schema(
    schema: dict[str, Any],
    drop_title: bool = True,
    drop_descriptions: bool = False,
    max_desc_chars: int | None = None,
) -> dict[str, Any]:
    """Strip non-essential metadata from a JSON Schema and serialize compactly."""
    if not isinstance(schema, dict):
        raise ValueError("schema must be an object")
    if max_desc_chars is not None and max_desc_chars < 5:
        raise ValueError("max_desc_chars must be >= 5")
    removed_keys: list[str] = []
    compact = _compact_schema_node(schema, drop_title, drop_descriptions, max_desc_chars, removed_keys)
    before_str = json.dumps(schema, ensure_ascii=False, indent=2)
    after_str = json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
    return {
        "minified_schema": compact,
        "serialized": after_str,
        "removed_key_count": len(removed_keys),
        **_telemetry(before_str, after_str),
    }


def minify_tool_specs(
    tools: list[dict[str, Any]],
    drop_title: bool = True,
    drop_param_descriptions: bool = False,
) -> dict[str, Any]:
    """Compact an MCP TOOL_SPEC catalog and report savings."""
    if not isinstance(tools, list) or not tools:
        raise ValueError("tools must be a non-empty list")
    compacted: list[dict[str, Any]] = []
    for idx, spec in enumerate(tools):
        if not isinstance(spec, dict):
            raise ValueError(f"tool[{idx}] must be an object")
        entry: dict[str, Any] = {"name": str(spec.get("name", ""))}
        if "description" in spec:
            entry["description"] = minify_prompt(str(spec["description"]), strip_dividers=False)["minified_text"]
        if isinstance(spec.get("inputSchema"), dict):
            entry["inputSchema"] = minify_schema(
                spec["inputSchema"],
                drop_title=drop_title,
                drop_descriptions=drop_param_descriptions,
            )["minified_schema"]
        compacted.append(entry)

    before_str = json.dumps(tools, ensure_ascii=False, indent=2)
    after_str = json.dumps(compacted, ensure_ascii=False, separators=(",", ":"))
    return {
        "tool_count": len(compacted),
        "tools": compacted,
        "serialized": after_str,
        **_telemetry(before_str, after_str),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "minify_prompt":
            result = minify_prompt(**args)
        elif tool_name == "minify_schema":
            result = minify_schema(**args)
        elif tool_name == "minify_tool_specs":
            result = minify_tool_specs(**args)
        elif tool_name == "verify_lossless_vars":
            result = verify_lossless_vars(args["original"], args["minified"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Lossless prompt & JSON Schema minifier")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
