"""Content-addressed chunking, deduplication, and resumable delta sync planner (pure stdlib)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-offline-blob-sync"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_chunk_manifest",
        "description": "Split text content into fixed or rolling SHA-256 content-addressed chunks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "chunk_size_bytes": {"type": "integer"},
                "mode": {"type": "string", "enum": ["fixed", "rolling"]},
                "min_chunk_bytes": {"type": "integer"},
                "max_chunk_bytes": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "plan_chunk_delta",
        "description": "Compute missing chunk IDs and resumable transfer batches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {"type": "object"},
                "have_chunk_ids": {"type": "array", "items": {"type": "string"}},
                "batch_max_bytes": {"type": "integer"},
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "verify_reassembled_blob",
        "description": "Verify reassembled chunks against expected ordered hashes and final SHA-256.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chunks": {"type": "array", "items": {"type": "object"}},
                "expected_order": {"type": "array", "items": {"type": "string"}},
                "expected_blob_sha256": {"type": "string"},
            },
            "required": ["chunks", "expected_order", "expected_blob_sha256"],
        },
    },
    {
        "name": "estimate_dedup_savings",
        "description": "Aggregate deduplication ratio and shared chunks across multiple blobs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blobs": {"type": "array", "items": {"type": "object"}},
                "chunk_size_bytes": {"type": "integer"},
                "mode": {"type": "string", "enum": ["fixed", "rolling"]},
            },
            "required": ["blobs"],
        },
    },
]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _split_fixed(data: bytes, size: int) -> list[bytes]:
    if not data:
        return []
    return [data[i : i + size] for i in range(0, len(data), size)]


def _split_rolling(data: bytes, target: int, min_b: int, max_b: int) -> list[bytes]:
    if not data:
        return []
    mask = (1 << max(2, min(12, target.bit_length() - 1))) - 1
    chunks: list[bytes] = []
    start = 0
    pos = 0
    h = 0
    n = len(data)
    while pos < n:
        h = ((h * 31) + data[pos]) & 0xFFFFFFFF
        length = pos - start + 1
        if length >= max_b or (length >= min_b and (h & mask) == 0):
            chunks.append(data[start : pos + 1])
            start = pos + 1
            h = 0
        pos += 1
    if start < n:
        chunks.append(data[start:])
    return chunks


def build_chunk_manifest(
    content: str,
    chunk_size_bytes: int = 64,
    mode: str = "fixed",
    min_chunk_bytes: int = 16,
    max_chunk_bytes: int = 256,
) -> dict[str, Any]:
    """Build a deterministic SHA-256 content-addressed chunk manifest."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if mode not in {"fixed", "rolling"}:
        raise ValueError("mode must be 'fixed' or 'rolling'")
    if chunk_size_bytes < 4:
        raise ValueError("chunk_size_bytes must be >= 4")
    if min_chunk_bytes < 4 or max_chunk_bytes < min_chunk_bytes:
        raise ValueError("Require 4 <= min_chunk_bytes <= max_chunk_bytes")

    raw = content.encode("utf-8")
    parts = (
        _split_fixed(raw, chunk_size_bytes)
        if mode == "fixed"
        else _split_rolling(raw, chunk_size_bytes, min_chunk_bytes, max_chunk_bytes)
    )
    order: list[str] = []
    chunk_sizes: dict[str, int] = {}
    unique_bytes = 0
    for part in parts:
        digest = _sha256_bytes(part)
        order.append(digest)
        if digest not in chunk_sizes:
            chunk_sizes[digest] = len(part)
            unique_bytes += len(part)

    raw_bytes = len(raw)
    saved_bytes = raw_bytes - unique_bytes
    dedup_pct = round((saved_bytes / raw_bytes) * 100.0, 2) if raw_bytes > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "mode": mode,
        "blob_sha256": _sha256_bytes(raw),
        "raw_bytes": raw_bytes,
        "unique_bytes": unique_bytes,
        "chunk_count": len(order),
        "unique_chunk_count": len(chunk_sizes),
        "dedup_savings_pct": dedup_pct,
        "ordered_hashes": order,
        "chunk_sizes": chunk_sizes,
    }


def plan_chunk_delta(
    manifest: dict[str, Any],
    have_chunk_ids: list[str] | None = None,
    batch_max_bytes: int = 128,
) -> dict[str, Any]:
    """Compute missing chunks and pack them into resumable transfer batches."""
    if not isinstance(manifest, dict) or "ordered_hashes" not in manifest or "chunk_sizes" not in manifest:
        raise ValueError("manifest must include ordered_hashes and chunk_sizes")
    if batch_max_bytes < 1:
        raise ValueError("batch_max_bytes must be >= 1")

    have = {str(x).strip().lower() for x in (have_chunk_ids or []) if str(x).strip()}
    sizes: dict[str, int] = {str(k).lower(): int(v) for k, v in manifest["chunk_sizes"].items()}
    missing_ids: list[str] = []
    seen_missing: set[str] = set()
    for cid in manifest["ordered_hashes"]:
        low = str(cid).lower()
        if low not in have and low not in seen_missing:
            seen_missing.add(low)
            missing_ids.append(low)

    batches: list[dict[str, Any]] = []
    cur_ids: list[str] = []
    cur_bytes = 0
    transfer_bytes = 0

    for cid in missing_ids:
        sz = sizes.get(cid, 0)
        transfer_bytes += sz
        if cur_ids and cur_bytes + sz > batch_max_bytes:
            batches.append({"batch_index": len(batches) + 1, "chunk_ids": cur_ids, "bytes": cur_bytes})
            cur_ids = []
            cur_bytes = 0
        cur_ids.append(cid)
        cur_bytes += sz
    if cur_ids:
        batches.append({"batch_index": len(batches) + 1, "chunk_ids": cur_ids, "bytes": cur_bytes})

    total_unique = sum(sizes.values())
    avoided_pct = round(((total_unique - transfer_bytes) / total_unique) * 100.0, 2) if total_unique > 0 else 100.0
    return {
        "plugin_id": PLUGIN_ID,
        "missing_chunk_count": len(missing_ids),
        "transfer_bytes": transfer_bytes,
        "total_unique_bytes": total_unique,
        "bandwidth_avoided_pct": avoided_pct,
        "batch_count": len(batches),
        "missing_chunk_ids": missing_ids,
        "batches": batches,
    }


def verify_reassembled_blob(
    chunks: list[dict[str, Any]],
    expected_order: list[str],
    expected_blob_sha256: str,
) -> dict[str, Any]:
    """Verify chunk integrity, ordering, and final reassembled SHA-256 digest."""
    if not isinstance(chunks, list) or not isinstance(expected_order, list):
        raise ValueError("chunks and expected_order must be lists")
    chunk_map: dict[str, bytes] = {}
    corrupt_chunks: list[str] = []

    for idx, ch in enumerate(chunks):
        if not isinstance(ch, dict) or "hash" not in ch or "content" not in ch:
            raise ValueError(f"chunks[{idx}] must include hash and content")
        claimed = str(ch["hash"]).strip().lower()
        data = str(ch["content"]).encode("utf-8")
        actual = _sha256_bytes(data)
        if actual != claimed:
            corrupt_chunks.append(claimed)
        else:
            chunk_map[claimed] = data

    missing: list[str] = []
    ordered_bytes: list[bytes] = []
    for h in expected_order:
        low = str(h).strip().lower()
        if low not in chunk_map:
            missing.append(low)
        else:
            ordered_bytes.append(chunk_map[low])

    reassembled_hash = _sha256_bytes(b"".join(ordered_bytes)) if not missing else ""
    valid = (not corrupt_chunks) and (not missing) and (reassembled_hash == expected_blob_sha256.strip().lower())
    return {
        "plugin_id": PLUGIN_ID,
        "valid": valid,
        "corrupt_chunks": corrupt_chunks,
        "missing_chunks": missing,
        "actual_blob_sha256": reassembled_hash,
        "expected_blob_sha256": expected_blob_sha256.strip().lower(),
    }


def estimate_dedup_savings(
    blobs: list[dict[str, Any]],
    chunk_size_bytes: int = 32,
    mode: str = "fixed",
) -> dict[str, Any]:
    """Compute cross-blob deduplication ratio and shared-chunk hotspots."""
    if not isinstance(blobs, list):
        raise ValueError("blobs must be a list")
    total_raw = 0
    unique_sizes: dict[str, int] = {}
    chunk_refs: dict[str, int] = {}

    for idx, blob in enumerate(blobs):
        if not isinstance(blob, dict) or "content" not in blob:
            raise ValueError(f"blobs[{idx}] must include content")
        m = build_chunk_manifest(str(blob["content"]), chunk_size_bytes=chunk_size_bytes, mode=mode)
        total_raw += m["raw_bytes"]
        for cid, sz in m["chunk_sizes"].items():
            unique_sizes[cid] = sz
        for cid in m["ordered_hashes"]:
            chunk_refs[cid] = chunk_refs.get(cid, 0) + 1

    unique_bytes = sum(unique_sizes.values())
    saved_bytes = total_raw - unique_bytes
    ratio = round(total_raw / unique_bytes, 3) if unique_bytes > 0 else 1.0
    saved_pct = round((saved_bytes / total_raw) * 100.0, 2) if total_raw > 0 else 0.0
    hotspots = sorted(
        [{"chunk_id": cid[:12], "refs": cnt, "bytes": unique_sizes[cid]} for cid, cnt in chunk_refs.items() if cnt > 1],
        key=lambda x: x["refs"] * x["bytes"],
        reverse=True,
    )[:10]

    return {
        "plugin_id": PLUGIN_ID,
        "blob_count": len(blobs),
        "total_raw_bytes": total_raw,
        "unique_stored_bytes": unique_bytes,
        "saved_bytes": saved_bytes,
        "dedup_factor": ratio,
        "storage_saved_pct": saved_pct,
        "shared_hotspots": hotspots,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for offline-blob-sync."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "build_chunk_manifest":
        return build_chunk_manifest(**args)
    if name == "plan_chunk_delta":
        return plan_chunk_delta(**args)
    if name == "verify_reassembled_blob":
        return verify_reassembled_blob(**args)
    if name == "estimate_dedup_savings":
        return estimate_dedup_savings(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Content-addressed chunk sync and dedup lab.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
