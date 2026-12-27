"""Tests for batch-api-packer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import batch_api_packer as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _req(cid: str, text: str) -> dict:
    return {
        "custom_id": cid,
        "method": "POST",
        "url": "/v1/chat/completions",
        "body": {"model": "demo", "messages": [{"role": "user", "content": text}]},
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-batch-api-packer"
    assert manifest["slug"] == "batch-api-packer"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/batch-api-packer"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_validate_batch_clean_and_errors() -> None:
    good = mod.validate_batch(requests=[_req("r1", "hi"), _req("r2", "bye")])
    assert good["valid"] is True
    assert good["unique_id_count"] == 2

    bad = mod.validate_batch(requests=[_req("r1", "hi"), _req("r1", "dup"), {"method": "DELETE", "url": "http://example.com"}])
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert {"duplicate_custom_id", "missing_custom_id", "invalid_method", "invalid_url", "missing_body"} <= codes


def test_deduplicate_requests_fanout_map() -> None:
    res = mod.deduplicate_requests([_req("a", "same"), _req("b", "same"), _req("c", "diff")])
    assert res["unique_count"] == 2
    assert res["duplicate_count"] == 1
    assert res["fanout_map"] == {"a": ["b"]}


def test_pack_shards_enforces_line_and_token_caps() -> None:
    reqs = [_req(f"r{i}", f"message number {i}") for i in range(5)]
    packed = mod.pack_shards(requests=reqs, max_lines=2, deduplicate=False)
    assert packed["shard_count"] == 3
    assert packed["packed_count"] == 5
    assert packed["shards"][0]["line_count"] == 2

    tok_packed = mod.pack_shards(requests=[_req("tiny", "hi"), _req("huge", "word " * 200)], max_tokens=60)
    assert tok_packed["oversized_ids"] == ["huge"]
    assert tok_packed["packed_count"] == 1


def test_pack_shards_with_dedupe() -> None:
    reqs = [_req("1", "repeat"), _req("2", "repeat"), _req("3", "unique")]
    packed = mod.pack_shards(requests=reqs, max_lines=10, deduplicate=True)
    assert packed["packed_count"] == 2
    assert packed["duplicate_count"] == 1
    assert packed["fanout_map"] == {"1": ["2"]}


def test_estimate_batch_savings() -> None:
    sav = mod.estimate_batch_savings(1_000_000, 200_000, input_cost_per_1m=3.0, output_cost_per_1m=15.0, batch_discount_pct=50.0, dedupe_ratio=0.2)
    assert sav["sync_cost_usd"] == 6.0
    assert sav["batch_cost_usd"] == 2.4
    assert sav["total_savings_pct"] == 60.0


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("validate_batch", {"requests": [_req("1", "ok")]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("validate_batch", {})["ok"] is False
    assert mod.handle_tool("pack_shards", {"requests": [], "max_lines": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"input_tokens": 100000, "output_tokens": 50000})
    assert mod.main(["--tool", "estimate_batch_savings", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_savings_pct"] == 50.0
