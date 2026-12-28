"""Unit tests for offline-blob-sync."""

from __future__ import annotations

import hashlib
import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_chunk_manifest,
    estimate_dedup_savings,
    handle_tool_call,
    main,
    plan_chunk_delta,
    verify_reassembled_blob,
)


def test_build_chunk_manifest_fixed_dedup() -> None:
    content = "ABCDEFGH" * 4
    res = build_chunk_manifest(content, chunk_size_bytes=8, mode="fixed")
    assert res["plugin_id"] == PLUGIN_ID
    assert res["chunk_count"] == 4
    assert res["unique_chunk_count"] == 1
    assert res["dedup_savings_pct"] == 75.0


def test_build_chunk_manifest_rolling_deterministic() -> None:
    text = ("offline-delta-sync-block-" * 16) + "tail"
    a = build_chunk_manifest(text, chunk_size_bytes=32, mode="rolling", min_chunk_bytes=16, max_chunk_bytes=96)
    b = build_chunk_manifest(text, chunk_size_bytes=32, mode="rolling", min_chunk_bytes=16, max_chunk_bytes=96)
    assert a == b
    assert a["blob_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_plan_chunk_delta_batches_missing_only() -> None:
    m = build_chunk_manifest("AAAABBBBCCCCDDDD", chunk_size_bytes=4, mode="fixed")
    first_hash = m["ordered_hashes"][0]
    delta = plan_chunk_delta(m, have_chunk_ids=[first_hash], batch_max_bytes=8)
    assert delta["missing_chunk_count"] == 3
    assert delta["transfer_bytes"] == 12
    assert delta["bandwidth_avoided_pct"] == 25.0
    assert delta["batch_count"] == 2


def test_verify_reassembled_blob_valid_and_corrupt() -> None:
    parts = ["part-one-", "part-two-", "part-three"]
    chunks = [{"hash": hashlib.sha256(p.encode("utf-8")).hexdigest(), "content": p} for p in parts]
    order = [c["hash"] for c in chunks]
    blob_hash = hashlib.sha256("".join(parts).encode("utf-8")).hexdigest()
    ok = verify_reassembled_blob(chunks, order, blob_hash)
    assert ok["valid"] is True

    bad_chunks = [chunks[0], {"hash": chunks[1]["hash"], "content": "TAMPERED!"}, chunks[2]]
    bad = verify_reassembled_blob(bad_chunks, order, blob_hash)
    assert bad["valid"] is False
    assert chunks[1]["hash"] in bad["corrupt_chunks"]


def test_estimate_dedup_savings_across_blobs() -> None:
    block = "0123456789ABCDEF" + "FEDCBA9876543210"
    blobs = [{"id": "b1", "content": block + "XXXX"}, {"id": "b2", "content": block + "YYYY"}]
    res = estimate_dedup_savings(blobs, chunk_size_bytes=16, mode="fixed")
    assert res["blob_count"] == 2
    assert res["saved_bytes"] == 32
    assert res["dedup_factor"] > 1.5
    assert len(res["shared_hotspots"]) >= 1


def test_empty_content_manifest() -> None:
    res = build_chunk_manifest("", chunk_size_bytes=16)
    assert res["chunk_count"] == 0
    assert res["raw_bytes"] == 0


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        build_chunk_manifest("abc", chunk_size_bytes=2)
    with pytest.raises(ValueError):
        plan_chunk_delta({})


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("build_chunk_manifest", {"content": "hello world", "chunk_size_bytes": 4})
    assert out["chunk_count"] == 3

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
