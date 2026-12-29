"""Structure-aware truncator for large JSON, list, Markdown table, and log tool outputs."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-tool-output-trim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "trim_json_payload",
        "description": "Compact a large JSON object/array preserving keys, item counts, depth limits, and head/tail samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {},
                "max_list_items": {"type": "integer", "default": 4},
                "max_dict_keys": {"type": "integer", "default": 12},
                "max_string_chars": {"type": "integer", "default": 160},
                "max_depth": {"type": "integer", "default": 4},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "trim_log_output",
        "description": "Compact long log text keeping head/tail lines and prioritizing error/warning lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_lines": {"type": "integer", "default": 20},
                "head_lines": {"type": "integer", "default": 5},
                "tail_lines": {"type": "integer", "default": 5},
            },
            "required": ["text"],
        },
    },
    {
        "name": "trim_markdown_table",
        "description": "Trim tall Markdown tables preserving header, separator, head rows, and tail rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "head_rows": {"type": "integer", "default": 3},
                "tail_rows": {"type": "integer", "default": 2},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "trim_auto",
        "description": "Auto-detect JSON, Markdown table, or plain log text and trim to fit max_tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {},
                "max_tokens": {"type": "integer", "default": 250},
            },
            "required": ["content"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(1, int(math.ceil(cjk * 1.1 + words * 1.2 + punct * 0.35)))


def _shrink_value(
    val: Any,
    depth: int,
    max_depth: int,
    max_list: int,
    max_keys: int,
    max_str: int,
    stats: dict[str, int],
) -> Any:
    if isinstance(val, str):
        if len(val) > max_str:
            stats["truncated_strings"] += 1
            keep = max(12, max_str - 24)
            head = keep // 2
            tail = keep - head
            return f"{val[:head]} ...[{len(val) - keep} chars omitted]... {val[-tail:]}"
        return val
    if isinstance(val, (int, float, bool)) or val is None:
        return val
    if depth >= max_depth:
        stats["collapsed_nodes"] += 1
        if isinstance(val, list):
            return f"<list len={len(val)}>"
        if isinstance(val, dict):
            return f"<object keys={len(val)}>"
        return str(val)[:max_str]

    if isinstance(val, list):
        if len(val) > max_list:
            omitted = len(val) - max_list
            stats["omitted_items"] += omitted
            head_n = max(1, (max_list + 1) // 2)
            tail_n = max(0, max_list - head_n)
            out = [_shrink_value(x, depth + 1, max_depth, max_list, max_keys, max_str, stats) for x in val[:head_n]]
            out.append(f"...<{omitted} items omitted>...")
            if tail_n > 0:
                out.extend(_shrink_value(x, depth + 1, max_depth, max_list, max_keys, max_str, stats) for x in val[-tail_n:])
            return out
        return [_shrink_value(x, depth + 1, max_depth, max_list, max_keys, max_str, stats) for x in val]

    if isinstance(val, dict):
        keys = list(val.keys())
        trimmed: dict[str, Any] = {}
        for k in keys[:max_keys]:
            trimmed[str(k)] = _shrink_value(val[k], depth + 1, max_depth, max_list, max_keys, max_str, stats)
        if len(keys) > max_keys:
            omitted_k = len(keys) - max_keys
            stats["omitted_keys"] += omitted_k
            trimmed["__omitted_keys__"] = f"{omitted_k} more keys omitted"
        return trimmed

    return str(val)[:max_str]


def trim_json_payload(
    payload: Any,
    max_list_items: int = 4,
    max_dict_keys: int = 12,
    max_string_chars: int = 160,
    max_depth: int = 4,
) -> dict[str, Any]:
    """Compact JSON structure preserving schema keys, boundaries, and omission markers."""
    before_text = json.dumps(payload, ensure_ascii=False)
    stats = {"truncated_strings": 0, "collapsed_nodes": 0, "omitted_items": 0, "omitted_keys": 0}
    compacted = _shrink_value(
        payload,
        depth=0,
        max_depth=max(1, int(max_depth)),
        max_list=max(2, int(max_list_items)),
        max_keys=max(1, int(max_dict_keys)),
        max_str=max(24, int(max_string_chars)),
        stats=stats,
    )
    after_text = json.dumps(compacted, ensure_ascii=False)
    before_tok = _estimate_tokens(before_text)
    after_tok = _estimate_tokens(after_text)
    return {
        "plugin_id": PLUGIN_ID,
        "format": "json",
        "tokens_before": before_tok,
        "tokens_after": after_tok,
        "savings_pct": round((1.0 - after_tok / max(1, before_tok)) * 100.0, 2) if before_tok > 0 else 0.0,
        "stats": stats,
        "trimmed": compacted,
    }


def trim_log_output(
    text: str,
    max_lines: int = 20,
    head_lines: int = 5,
    tail_lines: int = 5,
) -> dict[str, Any]:
    """Trim long log outputs while prioritizing error/warn lines and head/tail context."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    lines = text.splitlines()
    cap = max(3, int(max_lines))
    before_tok = _estimate_tokens(text)
    if len(lines) <= cap:
        return {
            "plugin_id": PLUGIN_ID,
            "format": "log",
            "truncated": False,
            "lines_before": len(lines),
            "lines_after": len(lines),
            "omitted_lines": 0,
            "error_lines_kept": sum(1 for ln in lines if re.search(r"\b(error|err|fatal|warn|exception|traceback)\b", ln, re.IGNORECASE)),
            "tokens_before": before_tok,
            "tokens_after": before_tok,
            "trimmed": text,
        }

    head_n = max(1, min(int(head_lines), cap // 2))
    tail_n = max(1, min(int(tail_lines), cap - head_n - 1))
    mid_budget = max(0, cap - head_n - tail_n - 1)

    head = lines[:head_n]
    tail = lines[-tail_n:]
    middle = lines[head_n : len(lines) - tail_n]

    priority = [ln for ln in middle if re.search(r"\b(error|err|fatal|warn|exception|traceback)\b", ln, re.IGNORECASE)]
    kept_mid = priority[:mid_budget]
    omitted = len(middle) - len(kept_mid)

    out_lines = list(head)
    if kept_mid:
        out_lines.append(f"... [{len(kept_mid)} priority lines retained] ...")
        out_lines.extend(kept_mid)
    out_lines.append(f"... [{omitted} lines omitted] ...")
    out_lines.extend(tail)
    trimmed_text = "\n".join(out_lines)
    return {
        "plugin_id": PLUGIN_ID,
        "format": "log",
        "truncated": True,
        "lines_before": len(lines),
        "lines_after": len(out_lines),
        "omitted_lines": max(0, omitted),
        "error_lines_kept": len(kept_mid),
        "tokens_before": before_tok,
        "tokens_after": _estimate_tokens(trimmed_text),
        "trimmed": trimmed_text,
    }


def trim_markdown_table(
    markdown: str,
    head_rows: int = 3,
    tail_rows: int = 2,
) -> dict[str, Any]:
    """Compact tall Markdown tables while retaining header, separator, and boundary rows."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = [ln for ln in markdown.splitlines() if ln.strip().startswith("|")]
    if len(lines) < 3:
        tok = _estimate_tokens(markdown)
        return {"plugin_id": PLUGIN_ID, "format": "markdown_table", "truncated": False, "rows_before": 0, "rows_after": 0, "omitted_rows": 0, "tokens_before": tok, "tokens_after": tok, "trimmed": markdown}

    header = lines[:2]
    body = lines[2:]
    h_n = max(1, int(head_rows))
    t_n = max(0, int(tail_rows))
    before_tok = _estimate_tokens(markdown)
    if len(body) <= h_n + t_n:
        return {"plugin_id": PLUGIN_ID, "format": "markdown_table", "truncated": False, "rows_before": len(body), "rows_after": len(body), "omitted_rows": 0, "tokens_before": before_tok, "tokens_after": before_tok, "trimmed": "\n".join(lines)}

    omitted = len(body) - h_n - t_n
    cols = max(1, header[0].count("|") - 1)
    marker = "| " + f"... ({omitted} rows omitted)" + " |" * max(1, cols - 1)
    kept = header + body[:h_n] + [marker] + (body[-t_n:] if t_n > 0 else [])
    trimmed_text = "\n".join(kept)
    return {
        "plugin_id": PLUGIN_ID,
        "format": "markdown_table",
        "truncated": True,
        "rows_before": len(body),
        "rows_after": h_n + t_n,
        "omitted_rows": omitted,
        "tokens_before": before_tok,
        "tokens_after": _estimate_tokens(trimmed_text),
        "trimmed": trimmed_text,
    }


def trim_auto(content: Any, max_tokens: int = 250) -> dict[str, Any]:
    """Auto-detect payload kind and apply progressive compaction to fit max_tokens."""
    budget = max(20, int(max_tokens))
    if isinstance(content, (dict, list)):
        res = trim_json_payload(content, max_list_items=4, max_dict_keys=10, max_string_chars=120, max_depth=4)
        if res["tokens_after"] > budget:
            res = trim_json_payload(content, max_list_items=2, max_dict_keys=6, max_string_chars=60, max_depth=2)
        return res
    text = str(content)
    s = text.strip()
    if (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
        try:
            parsed = json.loads(s)
            return trim_auto(parsed, max_tokens=budget)
        except ValueError:
            return trim_log_output(text, max_lines=max(5, budget // 15), head_lines=4, tail_lines=4)
    if sum(1 for ln in s.splitlines() if ln.strip().startswith("|")) >= 4:
        return trim_markdown_table(text, head_rows=3, tail_rows=2)
    return trim_log_output(text, max_lines=max(5, budget // 15), head_lines=4, tail_lines=4)


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "trim_json_payload":
        return trim_json_payload(
            payload=args["payload"],
            max_list_items=int(args.get("max_list_items", 4)),
            max_dict_keys=int(args.get("max_dict_keys", 12)),
            max_string_chars=int(args.get("max_string_chars", 160)),
            max_depth=int(args.get("max_depth", 4)),
        )
    if name == "trim_log_output":
        return trim_log_output(
            text=args["text"],
            max_lines=int(args.get("max_lines", 20)),
            head_lines=int(args.get("head_lines", 5)),
            tail_lines=int(args.get("tail_lines", 5)),
        )
    if name == "trim_markdown_table":
        return trim_markdown_table(
            markdown=args["markdown"],
            head_rows=int(args.get("head_rows", 3)),
            tail_rows=int(args.get("tail_rows", 2)),
        )
    if name == "trim_auto":
        return trim_auto(content=args["content"], max_tokens=int(args.get("max_tokens", 250)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Large Tool-Result Truncator & Summarizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
