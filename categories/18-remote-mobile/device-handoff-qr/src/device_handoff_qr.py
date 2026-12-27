#!/usr/bin/env python3
"""Cross-device context/URL/snippet handoff packet codec for QR frame display.

Pure Python 3.12 stdlib. Compresses payload with zlib, splits into numbered URL-safe frames,
attaches SHA-256 (and optional HMAC-SHA256) integrity tags, and safely reassembles with
bounded decompression protection.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import sys
from typing import Any
from urllib.parse import urlparse
import zlib

PLUGIN_ID = "superai-device-handoff-qr"
_MAGIC = "SHQ1"
_ALLOWED_KINDS = frozenset({"text", "url", "context", "snippet"})
_ALLOWED_URL_SCHEMES = frozenset({"https", "http"})
_DEFAULT_MAX_OUTPUT = 256 * 1024  # 256 KiB decompression cap


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _compute_tag(data: bytes, signing_key: str) -> str:
    if signing_key:
        digest = hmac.new(signing_key.encode("utf-8"), data, hashlib.sha256).hexdigest()
        return f"h{digest[:12]}"
    return f"s{hashlib.sha256(data).hexdigest()[:12]}"


def _validate_payload(kind: str, payload: Any) -> Any:
    if kind not in _ALLOWED_KINDS:
        raise ValueError(f"kind must be one of {sorted(_ALLOWED_KINDS)}")
    if kind == "url":
        if not isinstance(payload, str):
            raise ValueError("url payload must be a string")
        parsed = urlparse(payload.strip())
        if parsed.scheme.lower() not in _ALLOWED_URL_SCHEMES or not parsed.netloc:
            raise ValueError("url payload must use http:// or https:// with a valid host")
        return payload.strip()
    if kind in ("text", "snippet"):
        if not isinstance(payload, str) or not payload:
            raise ValueError(f"{kind} payload must be a non-empty string")
        return payload
    # context accepts JSON-serializable dict/list/str
    if not isinstance(payload, (dict, list, str)):
        raise ValueError("context payload must be an object, array, or string")
    return payload


def _parse_frame(frame: str) -> dict[str, Any]:
    if not isinstance(frame, str):
        raise ValueError("Each frame must be a string")
    parts = frame.strip().split("|")
    if len(parts) != 7 or parts[0] != _MAGIC:
        raise ValueError("Malformed handoff frame header")
    _, packet_id, idx_s, total_s, full_sha8, frame_tag, chunk = parts
    try:
        idx = int(idx_s)
        total = int(total_s)
    except ValueError as exc:
        raise ValueError("Frame index/total must be integers") from exc
    if total < 1 or not (1 <= idx <= total):
        raise ValueError(f"Frame index out of bounds: {idx}/{total}")
    if not packet_id or not chunk:
        raise ValueError("Frame packet_id and chunk must be non-empty")
    return {
        "packet_id": packet_id,
        "index": idx,
        "total": total,
        "sha8": full_sha8,
        "tag": frame_tag,
        "chunk": chunk,
        "raw": frame.strip(),
    }


def pack_handoff_packet(
    payload: Any,
    kind: str = "text",
    chunk_size: int = 120,
    signing_key: str = "",
    title: str = "",
    compression_level: int = 9,
) -> dict[str, Any]:
    clean_payload = _validate_payload(kind, payload)
    csize = int(chunk_size)
    if not (24 <= csize <= 1200):
        raise ValueError("chunk_size must be between 24 and 1200 characters")
    level = max(0, min(9, int(compression_level)))

    envelope = {
        "v": 1,
        "kind": kind,
        "title": str(title)[:80],
        "payload": clean_payload,
    }
    raw_bytes = json.dumps(envelope, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    compressed = zlib.compress(raw_bytes, level=level)
    encoded = _b64u_encode(compressed)

    full_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    packet_id = hashlib.sha256(compressed).hexdigest()[:8]
    sha8 = full_sha256[:8]
    chunks = [encoded[i:i + csize] for i in range(0, len(encoded), csize)]
    total = len(chunks)

    frames: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        tag_input = f"{packet_id}|{idx}|{total}|{sha8}|{chunk}".encode("ascii")
        tag = _compute_tag(tag_input, signing_key)
        frames.append(f"{_MAGIC}|{packet_id}|{idx}|{total}|{sha8}|{tag}|{chunk}")

    ratio = round(len(compressed) / max(1, len(raw_bytes)), 3)
    return {
        "packet_id": packet_id,
        "kind": kind,
        "frame_count": total,
        "raw_bytes": len(raw_bytes),
        "compressed_bytes": len(compressed),
        "encoded_chars": len(encoded),
        "compression_ratio": ratio,
        "sha256": full_sha256,
        "signed_with_hmac": bool(signing_key),
        "frames": frames,
    }


def inspect_handoff_progress(frames: list[str]) -> dict[str, Any]:
    if not isinstance(frames, list) or not frames:
        raise ValueError("frames must be a non-empty list")

    packet_id: str | None = None
    total: int | None = None
    received: dict[int, str] = {}
    duplicates: list[int] = []
    conflicts: list[int] = []
    invalid_count = 0

    for raw in frames:
        try:
            parsed = _parse_frame(raw)
        except ValueError:
            invalid_count += 1
            continue
        if packet_id is None:
            packet_id = parsed["packet_id"]
            total = parsed["total"]
        elif parsed["packet_id"] != packet_id or parsed["total"] != total:
            raise ValueError("Frames belong to different packets or totals")
        idx = parsed["index"]
        if idx in received:
            if received[idx] == parsed["chunk"]:
                duplicates.append(idx)
            else:
                conflicts.append(idx)
        else:
            received[idx] = parsed["chunk"]

    if packet_id is None or total is None:
        raise ValueError("No valid handoff frames found")

    missing = [i for i in range(1, total + 1) if i not in received]
    ready = not missing and not conflicts and invalid_count == 0
    return {
        "packet_id": packet_id,
        "total_frames": total,
        "received_indices": sorted(received.keys()),
        "missing_indices": missing,
        "duplicate_indices": sorted(set(duplicates)),
        "conflict_indices": sorted(set(conflicts)),
        "invalid_frame_count": invalid_count,
        "completion_pct": round((len(received) / total) * 100.0, 2),
        "ready": ready,
    }


def unpack_handoff_packet(
    frames: list[str],
    signing_key: str = "",
    max_output_bytes: int = _DEFAULT_MAX_OUTPUT,
) -> dict[str, Any]:
    if not isinstance(frames, list) or not frames:
        raise ValueError("frames must be a non-empty list")
    cap = max(1024, min(int(max_output_bytes), 4 * 1024 * 1024))

    parsed_by_idx: dict[int, dict[str, Any]] = {}
    packet_id: str | None = None
    total: int | None = None
    sha8: str | None = None

    for raw in frames:
        parsed = _parse_frame(raw)
        if packet_id is None:
            packet_id = parsed["packet_id"]
            total = parsed["total"]
            sha8 = parsed["sha8"]
        elif (
            parsed["packet_id"] != packet_id
            or parsed["total"] != total
            or parsed["sha8"] != sha8
        ):
            raise ValueError("Mixed or mismatched packet headers detected")

        tag_input = (
            f"{parsed['packet_id']}|{parsed['index']}|{parsed['total']}|{parsed['sha8']}|{parsed['chunk']}"
        ).encode("ascii")
        expected_tag = _compute_tag(tag_input, signing_key)
        if not hmac.compare_digest(parsed["tag"], expected_tag):
            raise ValueError(f"Frame {parsed['index']} failed integrity/signature check")

        idx = parsed["index"]
        if idx in parsed_by_idx and parsed_by_idx[idx]["chunk"] != parsed["chunk"]:
            raise ValueError(f"Conflicting duplicate content for frame {idx}")
        parsed_by_idx[idx] = parsed

    assert total is not None and packet_id is not None and sha8 is not None
    missing = [i for i in range(1, total + 1) if i not in parsed_by_idx]
    if missing:
        raise ValueError(f"Missing frame(s): {missing}")

    joined = "".join(parsed_by_idx[i]["chunk"] for i in range(1, total + 1))
    try:
        compressed = _b64u_decode(joined)
        decompressor = zlib.decompressobj()
        raw_bytes = decompressor.decompress(compressed, max_length=cap + 1)
        if len(raw_bytes) > cap or decompressor.unconsumed_tail:
            raise ValueError(f"Decompressed payload exceeds cap ({cap} bytes)")
        if not decompressor.eof:
            raise ValueError("Incomplete compressed payload stream")
    except (ValueError, zlib.error) as exc:
        raise ValueError(f"Failed to decode/decompress packet: {exc}") from exc

    full_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    if not hmac.compare_digest(full_sha256[:8], sha8):
        raise ValueError("Reassembled payload checksum mismatch")

    envelope = json.loads(raw_bytes.decode("utf-8"))
    return {
        "packet_id": packet_id,
        "verified": True,
        "verified_with_hmac": bool(signing_key),
        "sha256": full_sha256,
        "kind": envelope.get("kind"),
        "title": envelope.get("title", ""),
        "payload": envelope.get("payload"),
        "raw_bytes": len(raw_bytes),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_handoff_packet",
        "description": "Compress a cross-device context, URL, or snippet into integrity-signed QR-sized frames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {},
                "kind": {"type": "string", "enum": ["text", "url", "context", "snippet"], "default": "text"},
                "chunk_size": {"type": "integer", "minimum": 24, "maximum": 1200, "default": 120},
                "signing_key": {"type": "string", "default": ""},
                "title": {"type": "string", "default": ""},
                "compression_level": {"type": "integer", "minimum": 0, "maximum": 9, "default": 9},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "inspect_handoff_progress",
        "description": "Inspect partial handoff frames and report missing indices, duplicates, conflicts, and readiness.",
        "inputSchema": {
            "type": "object",
            "properties": {"frames": {"type": "array", "items": {"type": "string"}}},
            "required": ["frames"],
        },
    },
    {
        "name": "unpack_handoff_packet",
        "description": "Reassemble handoff frames in any order, verify checksum/HMAC, and safely decompress payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "frames": {"type": "array", "items": {"type": "string"}},
                "signing_key": {"type": "string", "default": ""},
                "max_output_bytes": {"type": "integer", "default": _DEFAULT_MAX_OUTPUT},
            },
            "required": ["frames"],
        },
    },
]


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "pack_handoff_packet":
            return {
                "ok": True,
                "result": pack_handoff_packet(
                    payload=args["payload"],
                    kind=args.get("kind", "text"),
                    chunk_size=args.get("chunk_size", 120),
                    signing_key=args.get("signing_key", ""),
                    title=args.get("title", ""),
                    compression_level=args.get("compression_level", 9),
                ),
            }
        if tool_name == "inspect_handoff_progress":
            return {"ok": True, "result": inspect_handoff_progress(args["frames"])}
        if tool_name == "unpack_handoff_packet":
            return {
                "ok": True,
                "result": unpack_handoff_packet(
                    frames=args["frames"],
                    signing_key=args.get("signing_key", ""),
                    max_output_bytes=args.get("max_output_bytes", _DEFAULT_MAX_OUTPUT),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PLUGIN_ID} CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
