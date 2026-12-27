"""Tests for compression-bench plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import compression_bench as mod

PAYLOAD = "superai plugin compression benchmark sample line! " * 40


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-compression-bench"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_benchmark_codecs_integrity_and_ratio() -> None:
    res = mod.benchmark_codecs(text=PAYLOAD, repeats=1)
    assert len(res["results"]) == 4
    assert all(r["integrity_ok"] for r in res["results"])
    assert all(r["savings_percent"] > 50 for r in res["results"])
    assert res["best_ratio_codec"] in ("zlib", "gzip", "bz2", "lzma")


def test_sweep_levels() -> None:
    res = mod.sweep_levels("zlib", text=PAYLOAD, levels=[1, 6, 9])
    assert len(res["points"]) == 3
    assert res["points"][0]["level"] == 1


def test_analyze_chunking_overhead() -> None:
    res = mod.analyze_chunking(text=PAYLOAD, codec="zlib", chunk_sizes=[128, 512])
    assert len(res["chunked"]) == 2
    assert res["chunked"][0]["compressed_bytes"] >= res["whole_blob"]["compressed_bytes"]


def test_estimate_entropy() -> None:
    low = mod.estimate_entropy(text="a" * 200)
    assert low["entropy_bits_per_byte"] == 0.0
    assert low["verdict"] == "highly_compressible"

    high = mod.estimate_entropy(hex_bytes=bytes(range(256)).hex())
    assert high["entropy_bits_per_byte"] == 8.0
    assert high["verdict"] == "likely_incompressible"


def test_codec_roundtrip() -> None:
    comp = mod.codec_roundtrip("compress", "gzip", text="hello world 中文")
    dec = mod.codec_roundtrip("decompress", "gzip", hex_bytes=comp["compressed_hex"])
    assert dec["utf8"] == "hello world 中文"
    assert dec["sha256"] == comp["sha256"]


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("benchmark_codecs", {})["ok"] is False
    assert mod.handle_tool("sweep_levels", {"codec": "zstd", "text": "x"})["ok"] is False
    assert mod.handle_tool("codec_roundtrip", {"mode": "decompress", "codec": "zlib", "hex_bytes": "deadbeef"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("estimate_entropy", {"text": "abc"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "estimate_entropy"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"text": "aaaa"})
    assert mod.main(["--tool", "estimate_entropy", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["byte_length"] == 4
