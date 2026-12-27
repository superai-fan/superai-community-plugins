"""Pure-stdlib compression benchmark and entropy analyzer (zlib, gzip, bz2, lzma)."""

from __future__ import annotations

import argparse
import bz2
import gzip
import hashlib
import json
import lzma
import math
import sys
import time
import zlib
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-compression-bench"
_CODECS = ("zlib", "gzip", "bz2", "lzma")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "benchmark_codecs",
        "description": "Benchmark zlib, gzip, bz2, and lzma with ratio, throughput, and SHA-256 verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "hex_bytes": {"type": "string"},
                "codecs": {"type": "array", "items": {"type": "string"}},
                "level": {"type": "integer"},
                "repeats": {"type": "integer"},
            },
        },
    },
    {
        "name": "sweep_levels",
        "description": "Sweep compression levels for a chosen codec showing ratio vs latency tradeoff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "hex_bytes": {"type": "string"},
                "codec": {"type": "string", "enum": list(_CODECS)},
                "levels": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["codec"],
        },
    },
    {
        "name": "analyze_chunking",
        "description": "Compare whole-blob vs fixed-size chunked compression overhead and ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "hex_bytes": {"type": "string"},
                "codec": {"type": "string", "enum": list(_CODECS)},
                "chunk_sizes": {"type": "array", "items": {"type": "integer"}},
                "level": {"type": "integer"},
            },
        },
    },
    {
        "name": "estimate_entropy",
        "description": "Compute Shannon entropy (bits/byte) and compressibility verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "hex_bytes": {"type": "string"},
            },
        },
    },
    {
        "name": "codec_roundtrip",
        "description": "Compress UTF-8/hex payload to hex bytes or decompress hex bytes with SHA-256 check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["compress", "decompress"]},
                "codec": {"type": "string", "enum": list(_CODECS)},
                "text": {"type": "string"},
                "hex_bytes": {"type": "string"},
                "level": {"type": "integer"},
            },
            "required": ["mode", "codec"],
        },
    },
]


def _load_bytes(text: str | None = None, hex_bytes: str | None = None) -> bytes:
    if text is not None:
        if not isinstance(text, str):
            raise ValueError("text must be a string")
        return text.encode("utf-8")
    if hex_bytes is not None:
        cleaned = hex_bytes.strip().replace(" ", "")
        if len(cleaned) % 2 != 0:
            raise ValueError("hex_bytes must have an even number of hex characters")
        return bytes.fromhex(cleaned)
    raise ValueError("Provide either 'text' or 'hex_bytes'")


def _compress(raw: bytes, codec: str, level: int = 6) -> bytes:
    if codec == "zlib":
        lvl = max(0, min(9, level))
        return zlib.compress(raw, level=lvl)
    if codec == "gzip":
        lvl = max(0, min(9, level))
        return gzip.compress(raw, compresslevel=lvl, mtime=0)
    if codec == "bz2":
        lvl = max(1, min(9, level))
        return bz2.compress(raw, compresslevel=lvl)
    if codec == "lzma":
        lvl = max(0, min(9, level))
        return lzma.compress(raw, preset=lvl)
    raise ValueError(f"Unsupported codec: {codec!r}")


def _decompress(payload: bytes, codec: str) -> bytes:
    if codec == "zlib":
        return zlib.decompress(payload)
    if codec == "gzip":
        return gzip.decompress(payload)
    if codec == "bz2":
        return bz2.decompress(payload)
    if codec == "lzma":
        return lzma.decompress(payload)
    raise ValueError(f"Unsupported codec: {codec!r}")


def _measure_one(raw: bytes, codec: str, level: int, repeats: int) -> dict[str, Any]:
    orig_len = len(raw)
    orig_hash = hashlib.sha256(raw).hexdigest()
    t0 = time.perf_counter()
    comp = b""
    for _ in range(repeats):
        comp = _compress(raw, codec, level)
    t1 = time.perf_counter()
    dec = b""
    for _ in range(repeats):
        dec = _decompress(comp, codec)
    t2 = time.perf_counter()

    comp_ms = ((t1 - t0) / repeats) * 1000.0
    dec_ms = ((t2 - t1) / repeats) * 1000.0
    comp_len = len(comp)
    ratio = (comp_len / orig_len) if orig_len else 1.0
    savings_pct = (1.0 - ratio) * 100.0 if orig_len else 0.0
    mb = orig_len / (1024 * 1024)
    return {
        "codec": codec,
        "level": level,
        "original_bytes": orig_len,
        "compressed_bytes": comp_len,
        "ratio": round(ratio, 4),
        "savings_percent": round(savings_pct, 2),
        "compress_ms": round(comp_ms, 4),
        "decompress_ms": round(dec_ms, 4),
        "compress_mb_s": round(mb / (comp_ms / 1000.0), 2) if comp_ms > 0 and orig_len else 0.0,
        "integrity_ok": hashlib.sha256(dec).hexdigest() == orig_hash,
    }


def benchmark_codecs(
    text: str | None = None,
    hex_bytes: str | None = None,
    codecs: list[str] | None = None,
    level: int = 6,
    repeats: int = 3,
) -> dict[str, Any]:
    """Benchmark multiple stdlib codecs on a payload."""
    raw = _load_bytes(text, hex_bytes)
    if repeats < 1 or repeats > 50:
        raise ValueError("repeats must be between 1 and 50")
    selected = codecs if codecs else list(_CODECS)
    results = [_measure_one(raw, str(c), level, repeats) for c in selected]
    best_ratio = min(results, key=lambda r: (r["compressed_bytes"], r["compress_ms"]))
    fastest = min(results, key=lambda r: (r["compress_ms"], r["compressed_bytes"]))
    return {
        "original_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "best_ratio_codec": best_ratio["codec"],
        "fastest_codec": fastest["codec"],
        "results": results,
    }


def sweep_levels(
    codec: str,
    text: str | None = None,
    hex_bytes: str | None = None,
    levels: list[int] | None = None,
) -> dict[str, Any]:
    """Sweep compression levels for a chosen codec."""
    if codec not in _CODECS:
        raise ValueError(f"Unsupported codec: {codec!r}")
    raw = _load_bytes(text, hex_bytes)
    default_levels = [1, 3, 6, 9]
    chosen = [int(lv) for lv in (levels if levels else default_levels)]
    points = [_measure_one(raw, codec, lv, repeats=1) for lv in chosen]
    return {"codec": codec, "original_bytes": len(raw), "points": points}


def analyze_chunking(
    text: str | None = None,
    hex_bytes: str | None = None,
    codec: str = "zlib",
    chunk_sizes: list[int] | None = None,
    level: int = 6,
) -> dict[str, Any]:
    """Compare whole-blob vs fixed-size chunked compression."""
    if codec not in _CODECS:
        raise ValueError(f"Unsupported codec: {codec!r}")
    raw = _load_bytes(text, hex_bytes)
    whole = _measure_one(raw, codec, level, repeats=1)
    sizes = [int(s) for s in (chunk_sizes if chunk_sizes else [128, 512, 2048])]
    trials: list[dict[str, Any]] = []
    for sz in sizes:
        if sz < 16:
            raise ValueError("chunk_sizes entries must be >= 16")
        chunks = [raw[i : i + sz] for i in range(0, len(raw), sz)] or [b""]
        comp_total = sum(len(_compress(ch, codec, level)) for ch in chunks)
        ratio = (comp_total / len(raw)) if raw else 1.0
        overhead = comp_total - whole["compressed_bytes"]
        trials.append({
            "chunk_size": sz,
            "chunk_count": len(chunks),
            "compressed_bytes": comp_total,
            "ratio": round(ratio, 4),
            "overhead_vs_whole_bytes": overhead,
        })
    return {"codec": codec, "original_bytes": len(raw), "whole_blob": whole, "chunked": trials}


def estimate_entropy(text: str | None = None, hex_bytes: str | None = None) -> dict[str, Any]:
    """Compute Shannon entropy (bits/byte) and compressibility verdict."""
    raw = _load_bytes(text, hex_bytes)
    n = len(raw)
    if n == 0:
        return {"byte_length": 0, "unique_bytes": 0, "entropy_bits_per_byte": 0.0, "theoretical_min_bytes": 0, "verdict": "empty"}
    counts = Counter(raw)
    entropy = -sum((cnt / n) * math.log2(cnt / n) for cnt in counts.values())
    theo_min = math.ceil((entropy * n) / 8.0)
    if entropy < 3.0:
        verdict = "highly_compressible"
    elif entropy < 5.5:
        verdict = "moderately_compressible"
    elif entropy < 7.2:
        verdict = "lightly_compressible"
    else:
        verdict = "likely_incompressible"
    return {
        "byte_length": n,
        "unique_bytes": len(counts),
        "entropy_bits_per_byte": round(entropy, 4),
        "theoretical_min_bytes": theo_min,
        "theoretical_ratio": round(theo_min / n, 4),
        "verdict": verdict,
    }


def codec_roundtrip(
    mode: str,
    codec: str,
    text: str | None = None,
    hex_bytes: str | None = None,
    level: int = 6,
) -> dict[str, Any]:
    """Compress or decompress data via hex transport."""
    if codec not in _CODECS:
        raise ValueError(f"Unsupported codec: {codec!r}")
    if mode == "compress":
        raw = _load_bytes(text, hex_bytes)
        comp = _compress(raw, codec, level)
        return {
            "mode": "compress",
            "codec": codec,
            "original_bytes": len(raw),
            "compressed_bytes": len(comp),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "compressed_hex": comp.hex(),
        }
    if mode == "decompress":
        raw_comp = _load_bytes(text=None, hex_bytes=hex_bytes)
        try:
            dec = _decompress(raw_comp, codec)
        except (zlib.error, OSError, lzma.LZMAError, EOFError) as exc:
            raise ValueError(f"Decompression failed ({codec}): {exc}") from exc
        utf8_text: str | None = None
        try:
            utf8_text = dec.decode("utf-8")
        except UnicodeDecodeError:
            utf8_text = None
        return {
            "mode": "decompress",
            "codec": codec,
            "compressed_bytes": len(raw_comp),
            "decompressed_bytes": len(dec),
            "sha256": hashlib.sha256(dec).hexdigest(),
            "utf8": utf8_text,
            "hex": dec.hex(),
        }
    raise ValueError("mode must be 'compress' or 'decompress'")


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "benchmark_codecs":
            res = benchmark_codecs(
                text=args.get("text"),
                hex_bytes=args.get("hex_bytes"),
                codecs=args.get("codecs"),
                level=int(args.get("level", 6)),
                repeats=int(args.get("repeats", 3)),
            )
        elif tool_name == "sweep_levels":
            res = sweep_levels(
                codec=str(args["codec"]),
                text=args.get("text"),
                hex_bytes=args.get("hex_bytes"),
                levels=args.get("levels"),
            )
        elif tool_name == "analyze_chunking":
            res = analyze_chunking(
                text=args.get("text"),
                hex_bytes=args.get("hex_bytes"),
                codec=str(args.get("codec", "zlib")),
                chunk_sizes=args.get("chunk_sizes"),
                level=int(args.get("level", 6)),
            )
        elif tool_name == "estimate_entropy":
            res = estimate_entropy(text=args.get("text"), hex_bytes=args.get("hex_bytes"))
        elif tool_name == "codec_roundtrip":
            res = codec_roundtrip(
                mode=str(args["mode"]),
                codec=str(args["codec"]),
                text=args.get("text"),
                hex_bytes=args.get("hex_bytes"),
                level=int(args.get("level", 6)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Stdlib compression benchmark")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
