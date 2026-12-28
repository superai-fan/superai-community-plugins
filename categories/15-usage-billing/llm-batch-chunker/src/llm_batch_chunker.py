"""Token-Budget Batch Job Slicer & Cost Pack (superai-llm-batch-chunker).

Pure Python 3.12 stdlib MCP plugin packing large JSONL inference jobs into
provider-safe file-size, line-count, and token-budget shards with batch-API
cost estimates and retry manifests.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-llm-batch-chunker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "slice_batch_jobs",
        "description": (
            "Slice inference request items into shards respecting max requests, "
            "max bytes, and max token budgets, flagging oversized items and duplicates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "max_requests_per_shard": {"type": "integer", "minimum": 1, "default": 50000},
                "max_bytes_per_shard": {"type": "integer", "minimum": 128, "default": 100000000},
                "max_tokens_per_shard": {"type": "integer", "minimum": 1, "default": 2000000},
                "job_prefix": {"type": "string", "default": "batch"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "estimate_batch_pack_cost",
        "description": (
            "Estimate realtime baseline versus discounted batch-API inference cost "
            "for a set of job items."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "output_cost_per_1m": {"type": "number", "minimum": 0, "default": 15.0},
                "batch_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.5},
            },
            "required": ["items"],
        },
    },
    {
        "name": "build_retry_manifest",
        "description": (
            "Extract failed custom_id items from an original batch job and pack "
            "them into a retry manifest with attempt metadata."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "failed_ids": {"type": "array", "items": {"type": "string"}},
                "attempt": {"type": "integer", "minimum": 1, "default": 2},
                "max_requests_per_shard": {"type": "integer", "minimum": 1, "default": 10000},
                "max_tokens_per_shard": {"type": "integer", "minimum": 1, "default": 2000000},
            },
            "required": ["items", "failed_ids"],
        },
    },
    {
        "name": "validate_shard_limits",
        "description": (
            "Validate pre-sliced shard summaries against provider file-size, "
            "request-count, and token limits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "shards": {"type": "array", "items": {"type": "object"}},
                "max_requests_per_shard": {"type": "integer", "minimum": 1, "default": 50000},
                "max_bytes_per_shard": {"type": "integer", "minimum": 128, "default": 100000000},
                "max_tokens_per_shard": {"type": "integer", "minimum": 1, "default": 2000000},
            },
            "required": ["shards"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _estimate_tokens_from_item(item: dict[str, Any]) -> tuple[int, int]:
    if "input_tokens" in item:
        in_tok = int(_num(item["input_tokens"], "input_tokens", minimum=0.0))
    else:
        prompt_text = str(item.get("prompt", ""))
        cjk = sum(1 for ch in prompt_text if "\u4e00" <= ch <= "\u9fff")
        other = len(prompt_text) - cjk
        in_tok = int(math.ceil(cjk * 1.15 + other / 4.0)) if prompt_text else 0
    out_tok = int(_num(item.get("max_output_tokens", item.get("output_tokens", 0)), "max_output_tokens", minimum=0.0))
    return in_tok, out_tok


def slice_batch_jobs(
    items: list[dict[str, Any]],
    max_requests_per_shard: int = 50_000,
    max_bytes_per_shard: int = 100_000_000,
    max_tokens_per_shard: int = 2_000_000,
    job_prefix: str = "batch",
) -> dict[str, Any]:
    """Pack batch inference items into compliant JSONL shards."""
    if not isinstance(items, list) or not items:
        raise ValueError("'items' must be a non-empty list.")
    max_req = int(_num(max_requests_per_shard, "max_requests_per_shard", minimum=1))
    max_bytes = int(_num(max_bytes_per_shard, "max_bytes_per_shard", minimum=128))
    max_tok = int(_num(max_tokens_per_shard, "max_tokens_per_shard", minimum=1))

    shards: list[dict[str, Any]] = []
    current_ids: list[str] = []
    current_bytes = 0
    current_in_tok = 0
    current_out_tok = 0
    seen_ids: set[str] = set()
    duplicate_ids: list[str] = []
    oversized_ids: list[str] = []

    def _flush() -> None:
        nonlocal current_ids, current_bytes, current_in_tok, current_out_tok
        if not current_ids:
            return
        idx = len(shards) + 1
        shards.append(
            {
                "shard_id": f"{job_prefix}_{idx:04d}",
                "request_count": len(current_ids),
                "bytes": current_bytes,
                "input_tokens": current_in_tok,
                "output_tokens": current_out_tok,
                "total_tokens": current_in_tok + current_out_tok,
                "custom_ids": current_ids,
            }
        )
        current_ids = []
        current_bytes = 0
        current_in_tok = 0
        current_out_tok = 0

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"items[{idx}] must be an object.")
        cid = str(item.get("custom_id", f"req_{idx}"))
        if cid in seen_ids:
            duplicate_ids.append(cid)
            continue
        seen_ids.add(cid)

        line_bytes = len((json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8"))
        in_tok, out_tok = _estimate_tokens_from_item(item)
        item_tok = in_tok + out_tok

        if line_bytes > max_bytes or item_tok > max_tok:
            oversized_ids.append(cid)
            continue

        would_overflow = (
            len(current_ids) + 1 > max_req
            or current_bytes + line_bytes > max_bytes
            or (current_in_tok + current_out_tok + item_tok) > max_tok
        )
        if current_ids and would_overflow:
            _flush()

        current_ids.append(cid)
        current_bytes += line_bytes
        current_in_tok += in_tok
        current_out_tok += out_tok

    _flush()
    return {
        "plugin_id": PLUGIN_ID,
        "input_items": len(items),
        "packed_items": sum(s["request_count"] for s in shards),
        "shard_count": len(shards),
        "duplicate_ids": duplicate_ids,
        "oversized_ids": oversized_ids,
        "shards": shards,
    }


def estimate_batch_pack_cost(
    items: list[dict[str, Any]],
    input_cost_per_1m: float = 3.0,
    output_cost_per_1m: float = 15.0,
    batch_discount_rate: float = 0.5,
) -> dict[str, Any]:
    """Compare realtime vs batch-API inference cost for batch items."""
    if not isinstance(items, list) or not items:
        raise ValueError("'items' must be a non-empty list.")
    in_r = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)
    out_r = _num(output_cost_per_1m, "output_cost_per_1m", minimum=0.0)
    disc = _num(batch_discount_rate, "batch_discount_rate", minimum=0.0, maximum=0.9)

    total_in = 0
    total_out = 0
    for item in items:
        in_t, out_t = _estimate_tokens_from_item(item)
        total_in += in_t
        total_out += out_t

    realtime_cost = (total_in / 1_000_000.0) * in_r + (total_out / 1_000_000.0) * out_r
    batch_cost = realtime_cost * (1.0 - disc)
    savings = realtime_cost - batch_cost
    return {
        "plugin_id": PLUGIN_ID,
        "item_count": len(items),
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "realtime_cost_usd": round(realtime_cost, 4),
        "batch_cost_usd": round(batch_cost, 4),
        "savings_usd": round(savings, 4),
        "savings_pct": round((savings / realtime_cost * 100.0), 2) if realtime_cost > 0 else 0.0,
    }


def build_retry_manifest(
    items: list[dict[str, Any]],
    failed_ids: list[str],
    attempt: int = 2,
    max_requests_per_shard: int = 10_000,
    max_tokens_per_shard: int = 2_000_000,
) -> dict[str, Any]:
    """Slice failed custom_id entries into a retry job manifest."""
    if not isinstance(items, list) or not isinstance(failed_ids, list):
        raise ValueError("'items' and 'failed_ids' must be lists.")
    target_set = {str(fid) for fid in failed_ids}
    retry_items = [it for it in items if isinstance(it, dict) and str(it.get("custom_id", "")) in target_set]
    found_ids = {str(it.get("custom_id", "")) for it in retry_items}
    missing_ids = sorted(target_set - found_ids)

    sliced = (
        slice_batch_jobs(
            retry_items,
            max_requests_per_shard=max_requests_per_shard,
            max_tokens_per_shard=max_tokens_per_shard,
            job_prefix=f"retry_a{int(attempt)}",
        )
        if retry_items
        else {"shard_count": 0, "shards": []}
    )
    backoff_seconds = min(3600, int(30 * (2 ** max(0, int(attempt) - 1))))
    return {
        "plugin_id": PLUGIN_ID,
        "attempt": int(attempt),
        "recommended_delay_seconds": backoff_seconds,
        "requested_failed_count": len(target_set),
        "matched_retry_items": len(retry_items),
        "missing_failed_ids": missing_ids,
        "shard_count": sliced["shard_count"],
        "shards": sliced["shards"],
    }


def validate_shard_limits(
    shards: list[dict[str, Any]],
    max_requests_per_shard: int = 50_000,
    max_bytes_per_shard: int = 100_000_000,
    max_tokens_per_shard: int = 2_000_000,
) -> dict[str, Any]:
    """Validate pre-sliced shard metadata against provider limits."""
    if not isinstance(shards, list) or not shards:
        raise ValueError("'shards' must be a non-empty list.")
    violations: list[dict[str, Any]] = []
    for idx, shard in enumerate(shards):
        sid = str(shard.get("shard_id", f"shard_{idx}"))
        reqs = int(_num(shard.get("request_count", 0), f"{sid}.request_count", minimum=0))
        bsize = int(_num(shard.get("bytes", 0), f"{sid}.bytes", minimum=0))
        toks = int(_num(shard.get("total_tokens", 0), f"{sid}.total_tokens", minimum=0))
        issues: list[str] = []
        if reqs > max_requests_per_shard:
            issues.append("exceeds_max_requests")
        if bsize > max_bytes_per_shard:
            issues.append("exceeds_max_bytes")
        if toks > max_tokens_per_shard:
            issues.append("exceeds_max_tokens")
        if issues:
            violations.append({"shard_id": sid, "issues": issues})

    return {
        "plugin_id": PLUGIN_ID,
        "shards_checked": len(shards),
        "valid": len(violations) == 0,
        "violations": violations,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "slice_batch_jobs":
        return slice_batch_jobs(
            items=args.get("items", []),
            max_requests_per_shard=int(args.get("max_requests_per_shard", 50_000)),
            max_bytes_per_shard=int(args.get("max_bytes_per_shard", 100_000_000)),
            max_tokens_per_shard=int(args.get("max_tokens_per_shard", 2_000_000)),
            job_prefix=str(args.get("job_prefix", "batch")),
        )
    if name == "estimate_batch_pack_cost":
        return estimate_batch_pack_cost(
            items=args.get("items", []),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            output_cost_per_1m=float(args.get("output_cost_per_1m", 15.0)),
            batch_discount_rate=float(args.get("batch_discount_rate", 0.5)),
        )
    if name == "build_retry_manifest":
        return build_retry_manifest(
            items=args.get("items", []),
            failed_ids=args.get("failed_ids", []),
            attempt=int(args.get("attempt", 2)),
            max_requests_per_shard=int(args.get("max_requests_per_shard", 10_000)),
            max_tokens_per_shard=int(args.get("max_tokens_per_shard", 2_000_000)),
        )
    if name == "validate_shard_limits":
        return validate_shard_limits(
            shards=args.get("shards", []),
            max_requests_per_shard=int(args.get("max_requests_per_shard", 50_000)),
            max_bytes_per_shard=int(args.get("max_bytes_per_shard", 100_000_000)),
            max_tokens_per_shard=int(args.get("max_tokens_per_shard", 2_000_000)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Token-Budget Batch Job Slicer & Cost Pack CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
