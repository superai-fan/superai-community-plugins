"""Pure-stdlib token-budget JSON payload trimmer for LLM tool outputs."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-json-tree-pruner"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "prune_json",
        "description": "Prune a JSON payload by max depth, array head/tail, max keys, and max string length.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "JSON value to prune."},
                "max_depth": {"type": "integer"},
                "array_head": {"type": "integer"},
                "array_tail": {"type": "integer"},
                "max_keys": {"type": "integer"},
                "max_str_len": {"type": "integer"},
                "priority_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["data"],
        },
    },
    {
        "name": "fit_token_budget",
        "description": "Adaptively prune a JSON payload until its serialized form fits within target_tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "JSON value to trim."},
                "target_tokens": {"type": "integer"},
                "priority_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["data", "target_tokens"],
        },
    },
    {
        "name": "profile_json_tree",
        "description": "Profile depth, node count, estimated tokens, and heaviest paths of a JSON payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "JSON value to inspect."},
                "top_n": {"type": "integer"},
            },
            "required": ["data"],
        },
    },
    {
        "name": "extract_skeleton",
        "description": "Extract a compact type/shape skeleton from a JSON payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"description": "JSON value to summarize."},
                "max_depth": {"type": "integer"},
            },
            "required": ["data"],
        },
    },
]


def _est_tokens(obj: Any) -> int:
    text = json.dumps(obj, ensure_ascii=False)
    if not text:
        return 0
    total = 0.0
    for chunk in _TOKEN_RE.findall(text):
        if len(chunk) > 8 and chunk.isascii():
            total += math.ceil(len(chunk) / 4.0)
        else:
            total += 0.85
    return max(1, math.ceil(total))


def _type_label(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "bool"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    if isinstance(val, str):
        return f"str({len(val)})"
    if isinstance(val, list):
        return f"list[{len(val)}]"
    if isinstance(val, dict):
        return f"obj({len(val)})"
    return type(val).__name__


def prune_json(
    data: Any,
    max_depth: int = 4,
    array_head: int = 3,
    array_tail: int = 2,
    max_keys: int = 12,
    max_str_len: int = 160,
    priority_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministically trim a JSON payload with explicit markers and telemetry."""
    if max_depth < 1 or array_head < 0 or array_tail < 0 or max_keys < 1 or max_str_len < 10:
        raise ValueError("invalid pruning bounds")
    prio_set = {str(k) for k in (priority_keys or ["id", "status", "error", "message", "ok"])}
    stats = {
        "depth_truncated": 0,
        "arrays_sampled": 0,
        "array_items_dropped": 0,
        "keys_dropped": 0,
        "strings_truncated": 0,
    }

    def _walk(node: Any, depth: int) -> Any:
        if isinstance(node, str):
            if len(node) > max_str_len:
                stats["strings_truncated"] += 1
                omitted = len(node) - max_str_len
                return f"{node[:max_str_len]}...[+{omitted} chars]"
            return node
        if isinstance(node, (int, float, bool)) or node is None:
            return node
        if depth >= max_depth:
            stats["depth_truncated"] += 1
            return f"<truncated:{_type_label(node)}>"
        if isinstance(node, list):
            total = len(node)
            keep_limit = array_head + array_tail
            if total <= keep_limit:
                return [_walk(item, depth + 1) for item in node]
            stats["arrays_sampled"] += 1
            dropped = total - keep_limit
            stats["array_items_dropped"] += dropped
            head_part = [_walk(item, depth + 1) for item in node[:array_head]] if array_head > 0 else []
            tail_part = [_walk(item, depth + 1) for item in node[total - array_tail :]] if array_tail > 0 else []
            return head_part + [f"<...{dropped} items omitted...>"] + tail_part
        if isinstance(node, dict):
            keys = list(node.keys())
            if len(keys) > max_keys:
                ordered = sorted(keys, key=lambda k: (0 if str(k) in prio_set else 1))
                kept = ordered[:max_keys]
                dropped = len(keys) - len(kept)
                stats["keys_dropped"] += dropped
                result = {k: _walk(node[k], depth + 1) for k in kept}
                result["__omitted_keys__"] = dropped
                return result
            return {k: _walk(v, depth + 1) for k, v in node.items()}
        return str(node)

    before_text = json.dumps(data, ensure_ascii=False)
    before_tokens = _est_tokens(data)
    pruned = _walk(data, 0)
    after_text = json.dumps(pruned, ensure_ascii=False)
    after_tokens = _est_tokens(pruned)
    saved = max(0, before_tokens - after_tokens)

    return {
        "pruned": pruned,
        "telemetry": {
            "before_bytes": len(before_text.encode("utf-8")),
            "after_bytes": len(after_text.encode("utf-8")),
            "before_tokens": before_tokens,
            "after_tokens": after_tokens,
            "tokens_saved": saved,
            "reduction_pct": round((saved / before_tokens * 100.0) if before_tokens else 0.0, 2),
            **stats,
        },
    }


def fit_token_budget(
    data: Any,
    target_tokens: int,
    priority_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Adaptively tighten pruning profiles until payload fits within target_tokens."""
    if target_tokens < 10:
        raise ValueError("target_tokens must be >= 10")
    profiles: tuple[tuple[int, int, int, int, int], ...] = (
        (6, 10, 5, 30, 500),
        (5, 5, 3, 20, 240),
        (4, 3, 2, 12, 120),
        (3, 2, 1, 8, 64),
        (2, 1, 1, 5, 32),
        (1, 1, 0, 3, 16),
    )
    if _est_tokens(data) <= target_tokens:
        toks = _est_tokens(data)
        return {
            "fits_budget": True,
            "target_tokens": target_tokens,
            "profile_used": "none_needed",
            "pruned": data,
            "telemetry": {"before_tokens": toks, "after_tokens": toks, "reduction_pct": 0.0},
        }

    last_out: dict[str, Any] | None = None
    last_prof = profiles[-1]
    for prof in profiles:
        depth, head, tail, mkeys, mstr = prof
        out = prune_json(
            data,
            max_depth=depth,
            array_head=head,
            array_tail=tail,
            max_keys=mkeys,
            max_str_len=mstr,
            priority_keys=priority_keys,
        )
        last_out = out
        last_prof = prof
        if out["telemetry"]["after_tokens"] <= target_tokens:
            return {
                "fits_budget": True,
                "target_tokens": target_tokens,
                "profile_used": {"max_depth": depth, "array_head": head, "array_tail": tail, "max_keys": mkeys, "max_str_len": mstr},
                **out,
            }

    assert last_out is not None
    return {
        "fits_budget": False,
        "target_tokens": target_tokens,
        "profile_used": {"max_depth": last_prof[0], "array_head": last_prof[1], "array_tail": last_prof[2], "max_keys": last_prof[3], "max_str_len": last_prof[4]},
        **last_out,
    }


def profile_json_tree(data: Any, top_n: int = 5) -> dict[str, Any]:
    """Measure nesting depth, node count, and heaviest paths in a JSON payload."""
    node_count = 0
    max_depth = 0
    path_weights: list[dict[str, Any]] = []

    def _visit(node: Any, depth: int, path: str) -> None:
        nonlocal node_count, max_depth
        node_count += 1
        if depth > max_depth:
            max_depth = depth
        if isinstance(node, (dict, list)) and depth <= 3:
            toks = _est_tokens(node)
            path_weights.append({"path": path, "type": _type_label(node), "est_tokens": toks})
        if isinstance(node, dict):
            for k, v in node.items():
                _visit(v, depth + 1, f"{path}.{k}")
        elif isinstance(node, list):
            for idx, item in enumerate(node[:50]):
                _visit(item, depth + 1, f"{path}[{idx}]")

    _visit(data, 0, "$")
    path_weights.sort(key=lambda item: -item["est_tokens"])
    return {
        "max_depth": max_depth,
        "node_count": node_count,
        "estimated_tokens": _est_tokens(data),
        "heaviest_paths": path_weights[: max(1, int(top_n))],
    }


def extract_skeleton(data: Any, max_depth: int = 4) -> dict[str, Any]:
    """Summarize a JSON payload into a compact schema-like type skeleton."""
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")

    def _skel(node: Any, depth: int) -> Any:
        if isinstance(node, dict):
            if depth >= max_depth:
                return _type_label(node)
            return {k: _skel(v, depth + 1) for k, v in node.items()}
        if isinstance(node, list):
            if depth >= max_depth or not node:
                return _type_label(node)
            return {"list_len": len(node), "sample": _skel(node[0], depth + 1)}
        return _type_label(node)

    return {"skeleton": _skel(data, 0)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "prune_json":
            result = prune_json(
                data=args["data"],
                max_depth=int(args.get("max_depth", 4)),
                array_head=int(args.get("array_head", 3)),
                array_tail=int(args.get("array_tail", 2)),
                max_keys=int(args.get("max_keys", 12)),
                max_str_len=int(args.get("max_str_len", 160)),
                priority_keys=args.get("priority_keys"),
            )
        elif tool_name == "fit_token_budget":
            result = fit_token_budget(
                data=args["data"],
                target_tokens=int(args["target_tokens"]),
                priority_keys=args.get("priority_keys"),
            )
        elif tool_name == "profile_json_tree":
            result = profile_json_tree(args["data"], top_n=int(args.get("top_n", 5)))
        elif tool_name == "extract_skeleton":
            result = extract_skeleton(args["data"], max_depth=int(args.get("max_depth", 4)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Token-budget JSON payload pruner")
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
