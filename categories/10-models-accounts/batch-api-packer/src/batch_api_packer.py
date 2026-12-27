"""Pure-stdlib offline LLM Batch API JSONL packer and shard planner."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-batch-api-packer"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s\w]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_batch",
        "description": "Validate Batch API request envelopes (from JSONL or object list) and unique custom_id values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl": {"type": "string"},
                "requests": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "pack_shards",
        "description": "Pack validated batch requests into shards respecting max_lines, max_bytes, and max_tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl": {"type": "string"},
                "requests": {"type": "array", "items": {"type": "object"}},
                "max_lines": {"type": "integer"},
                "max_bytes": {"type": "integer"},
                "max_tokens": {"type": "integer"},
                "deduplicate": {"type": "boolean"},
            },
        },
    },
    {
        "name": "deduplicate_requests",
        "description": "Identify identical prompt payloads and emit canonical-to-duplicate custom_id mappings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["requests"],
        },
    },
    {
        "name": "estimate_batch_savings",
        "description": "Estimate sync vs Batch API cost savings including optional deduplication rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_tokens": {"type": "integer"},
                "output_tokens": {"type": "integer"},
                "input_cost_per_1m": {"type": "number"},
                "output_cost_per_1m": {"type": "number"},
                "batch_discount_pct": {"type": "number"},
                "dedupe_ratio": {"type": "number"},
                "num_shards": {"type": "integer"},
            },
            "required": ["input_tokens", "output_tokens"],
        },
    },
]


def _est_tokens(obj: Any) -> int:
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    if not text:
        return 0
    return max(1, math.ceil(len(_TOKEN_RE.findall(text)) * 0.85))


def _load_requests(jsonl: str | None = None, requests: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if jsonl is not None:
        items: list[dict[str, Any]] = []
        parse_errors: list[dict[str, Any]] = []
        for line_no, line in enumerate(jsonl.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                parse_errors.append({"line": line_no, "error": exc.msg})
                continue
            if not isinstance(parsed, dict):
                parse_errors.append({"line": line_no, "error": "JSONL line must be an object"})
                continue
            items.append(parsed)
        return items, parse_errors
    if isinstance(requests, list):
        return requests, []
    raise ValueError("Provide either 'jsonl' string or 'requests' list")


def _body_hash(req: dict[str, Any]) -> str:
    payload = json.dumps({"url": req.get("url"), "body": req.get("body")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def validate_batch(jsonl: str | None = None, requests: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Validate Batch API JSONL envelopes and custom_id uniqueness."""
    items, parse_errors = _load_requests(jsonl=jsonl, requests=requests)
    issues: list[dict[str, Any]] = [{"index": -1, "code": "parse_error", "message": f"line {e['line']}: {e['error']}"} for e in parse_errors]
    seen_ids: set[str] = set()
    total_tokens = 0
    total_bytes = 0

    for idx, req in enumerate(items):
        if not isinstance(req, dict):
            issues.append({"index": idx, "code": "invalid_entry", "message": "request must be an object"})
            continue
        cid = str(req.get("custom_id", "")).strip()
        if not cid:
            issues.append({"index": idx, "code": "missing_custom_id", "message": "missing non-empty custom_id"})
        elif cid in seen_ids:
            issues.append({"index": idx, "code": "duplicate_custom_id", "message": f"duplicate custom_id '{cid}'"})
        else:
            seen_ids.add(cid)

        method = str(req.get("method", "")).upper()
        if method not in ("POST", "PUT", "GET"):
            issues.append({"index": idx, "code": "invalid_method", "message": f"invalid HTTP method '{method}'"})
        url = str(req.get("url", "")).strip()
        if not url.startswith("/"):
            issues.append({"index": idx, "code": "invalid_url", "message": f"batch url should be a relative path starting with '/', got '{url}'"})
        body = req.get("body")
        if not isinstance(body, dict):
            issues.append({"index": idx, "code": "missing_body", "message": "body must be an object"})
        else:
            total_tokens += _est_tokens(body)
        line_bytes = len((json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"))
        total_bytes += line_bytes

    return {
        "valid": len(issues) == 0,
        "request_count": len(items),
        "unique_id_count": len(seen_ids),
        "total_bytes": total_bytes,
        "estimated_tokens": total_tokens,
        "issue_count": len(issues),
        "issues": issues,
    }


def deduplicate_requests(requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Collapse duplicate prompt payloads while tracking canonical-to-duplicate IDs."""
    if not isinstance(requests, list):
        raise ValueError("requests must be a list of objects")
    hash_to_canon: dict[str, str] = {}
    fanout_map: dict[str, list[str]] = {}
    unique_reqs: list[dict[str, Any]] = []
    dup_count = 0

    for idx, req in enumerate(requests):
        if not isinstance(req, dict):
            continue
        cid = str(req.get("custom_id", f"req-{idx}"))
        h = _body_hash(req)
        if h in hash_to_canon:
            canon_id = hash_to_canon[h]
            fanout_map.setdefault(canon_id, []).append(cid)
            dup_count += 1
        else:
            hash_to_canon[h] = cid
            fanout_map[cid] = []
            unique_reqs.append(req)

    total = len(requests)
    return {
        "input_count": total,
        "unique_count": len(unique_reqs),
        "duplicate_count": dup_count,
        "dedupe_ratio": round((dup_count / total) if total else 0.0, 4),
        "fanout_map": {k: v for k, v in fanout_map.items() if v},
        "unique_requests": unique_reqs,
    }


def pack_shards(
    jsonl: str | None = None,
    requests: list[dict[str, Any]] | None = None,
    max_lines: int = 50000,
    max_bytes: int = 100 * 1024 * 1024,
    max_tokens: int = 2_000_000,
    deduplicate: bool = True,
) -> dict[str, Any]:
    """Pack batch requests into JSONL shards obeying line, byte, and token caps."""
    if max_lines < 1 or max_bytes < 1 or max_tokens < 1:
        raise ValueError("shard caps must all be >= 1")
    items, parse_errors = _load_requests(jsonl=jsonl, requests=requests)
    if parse_errors:
        raise ValueError(f"JSONL parse errors detected: {parse_errors[0]}")

    dedupe_info = None
    if deduplicate:
        dedupe_info = deduplicate_requests(items)
        work_items = dedupe_info["unique_requests"]
    else:
        work_items = items

    shards: list[dict[str, Any]] = []
    cur_lines: list[str] = []
    cur_bytes = 0
    cur_tokens = 0
    cur_ids: list[str] = []
    oversized: list[str] = []

    def _flush() -> None:
        nonlocal cur_lines, cur_bytes, cur_tokens, cur_ids
        if not cur_lines:
            return
        shards.append({
            "shard_index": len(shards),
            "line_count": len(cur_lines),
            "byte_count": cur_bytes,
            "estimated_tokens": cur_tokens,
            "custom_ids": cur_ids,
            "jsonl": "\n".join(cur_lines) + "\n",
        })
        cur_lines = []
        cur_bytes = 0
        cur_tokens = 0
        cur_ids = []

    for idx, req in enumerate(work_items):
        line_str = json.dumps(req, ensure_ascii=False)
        line_bytes = len((line_str + "\n").encode("utf-8"))
        line_toks = _est_tokens(req.get("body", req))
        cid = str(req.get("custom_id", f"req-{idx}"))
        if line_bytes > max_bytes or line_toks > max_tokens:
            oversized.append(cid)
            continue
        if cur_lines and (len(cur_lines) + 1 > max_lines or cur_bytes + line_bytes > max_bytes or cur_tokens + line_toks > max_tokens):
            _flush()
        cur_lines.append(line_str)
        cur_bytes += line_bytes
        cur_tokens += line_toks
        cur_ids.append(cid)
    _flush()

    return {
        "input_count": len(items),
        "packed_count": sum(s["line_count"] for s in shards),
        "oversized_ids": oversized,
        "shard_count": len(shards),
        "duplicate_count": dedupe_info["duplicate_count"] if dedupe_info else 0,
        "fanout_map": dedupe_info["fanout_map"] if dedupe_info else {},
        "shards": shards,
    }


def estimate_batch_savings(
    input_tokens: int,
    output_tokens: int,
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    batch_discount_pct: float = 50.0,
    dedupe_ratio: float = 0.0,
    num_shards: int = 1,
) -> dict[str, Any]:
    """Estimate sync vs Batch API spend including optional deduplication savings."""
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("token counts must be >= 0")
    if not (0.0 <= batch_discount_pct <= 95.0):
        raise ValueError("batch_discount_pct must be in [0, 95]")
    if not (0.0 <= dedupe_ratio < 1.0):
        raise ValueError("dedupe_ratio must be in [0, 1)")

    sync_cost = (input_tokens * input_cost_per_1m + output_tokens * output_cost_per_1m) / 1_000_000.0
    after_dedupe = sync_cost * (1.0 - dedupe_ratio)
    batch_cost = after_dedupe * (1.0 - batch_discount_pct / 100.0)
    savings = sync_cost - batch_cost
    pct = (savings / sync_cost * 100.0) if sync_cost > 0 else 0.0
    return {
        "sync_cost_usd": round(sync_cost, 6),
        "batch_cost_usd": round(batch_cost, 6),
        "savings_usd": round(savings, 6),
        "total_savings_pct": round(pct, 2),
        "num_shards": max(1, int(num_shards)),
        "estimated_window_hours": 24,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_batch":
            result = validate_batch(jsonl=args.get("jsonl"), requests=args.get("requests"))
        elif tool_name == "pack_shards":
            result = pack_shards(
                jsonl=args.get("jsonl"),
                requests=args.get("requests"),
                max_lines=int(args.get("max_lines", 50000)),
                max_bytes=int(args.get("max_bytes", 100 * 1024 * 1024)),
                max_tokens=int(args.get("max_tokens", 2_000_000)),
                deduplicate=bool(args.get("deduplicate", True)),
            )
        elif tool_name == "deduplicate_requests":
            result = deduplicate_requests(args["requests"])
        elif tool_name == "estimate_batch_savings":
            result = estimate_batch_savings(
                input_tokens=int(args["input_tokens"]),
                output_tokens=int(args["output_tokens"]),
                input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
                output_cost_per_1m=float(args.get("output_cost_per_1m", 15.0)),
                batch_discount_pct=float(args.get("batch_discount_pct", 50.0)),
                dedupe_ratio=float(args.get("dedupe_ratio", 0.0)),
                num_shards=int(args.get("num_shards", 1)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline LLM Batch API JSONL packer")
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
