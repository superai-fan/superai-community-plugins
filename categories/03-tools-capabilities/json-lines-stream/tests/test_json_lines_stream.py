"""Tests for json-lines-stream plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import json_lines_stream as mod

SAMPLE = "\n".join([
    json.dumps({"id": 1, "level": "error", "meta": {"service": "api", "latency": 120}}),
    "",
    "{not valid json",
    json.dumps({"id": 2, "level": "info", "meta": {"service": "web", "latency": 45}}),
    json.dumps({"id": 1, "level": "warn", "meta": {"service": "api", "latency": 90}}),
    json.dumps({"id": "3", "level": "error", "meta": {"service": "api", "latency": None}}),
])


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-json-lines-stream"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_jsonl_error_recovery() -> None:
    res = mod.parse_jsonl(SAMPLE, require_objects=True)
    assert res["valid_count"] == 4
    assert res["error_count"] == 1
    assert res["blank_lines"] == 1
    assert res["errors"][0]["line"] == 3


def test_filter_jsonl_nested_predicates() -> None:
    res = mod.filter_jsonl(
        SAMPLE,
        predicates=[
            {"field": "meta.service", "op": "eq", "value": "api"},
            {"field": "meta.latency", "op": "gte", "value": 90},
        ],
        match_mode="all",
    )
    assert res["matched_count"] == 2

    any_res = mod.filter_jsonl(
        SAMPLE,
        predicates=[
            {"field": "level", "op": "in", "value": ["info"]},
            {"field": "meta.service", "op": "regex", "value": "^w"},
        ],
        match_mode="any",
    )
    assert any_res["matched_count"] == 1


def test_project_and_flatten_jsonl() -> None:
    res = mod.project_flatten_jsonl(SAMPLE, fields=["id", "meta.service"], flatten=True)
    assert res["count"] == 4
    assert res["records"][0] == {"id": 1, "meta.service": "api"}

    flat_all = mod.project_flatten_jsonl(SAMPLE, flatten=True)
    assert "meta.latency" in flat_all["records"][0]


def test_infer_jsonl_schema_detects_conflicts_and_nulls() -> None:
    schema = mod.infer_jsonl_schema(SAMPLE)
    assert schema["record_count"] == 4
    assert "id" in schema["conflict_fields"]
    assert schema["fields"]["meta.latency"]["null_count"] == 1
    assert sorted(schema["fields"]["id"]["types"]) == ["integer", "string"]


def test_dedupe_first_and_last() -> None:
    first = mod.dedupe_partition_jsonl(SAMPLE, dedupe_keys=["id"], keep="first")
    assert first["deduped_count"] == 3
    assert first["duplicates_removed"] == 1
    assert first["shards"][0]["records"][0]["level"] == "error"

    last = mod.dedupe_partition_jsonl(SAMPLE, dedupe_keys=["id"], keep="last")
    assert last["shards"][0]["records"][0]["level"] == "warn"


def test_deterministic_hash_sharding() -> None:
    run1 = mod.dedupe_partition_jsonl(SAMPLE, shards=2, partition_key="meta.service")
    run2 = mod.dedupe_partition_jsonl(SAMPLE, shards=2, partition_key="meta.service")
    assert run1["shard_sizes"] == run2["shard_sizes"]
    assert sum(run1["shard_sizes"]) == 4


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("parse_jsonl", {"jsonl_text": "{bad", "strict": True})["ok"] is False
    assert mod.handle_tool("filter_jsonl", {"jsonl_text": SAMPLE, "predicates": [{"field": "id", "op": "bogus"}]})["ok"] is False
    assert mod.handle_tool("dedupe_partition_jsonl", {"jsonl_text": SAMPLE, "shards": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("infer_jsonl_schema", {"jsonl_text": '{"a": 1}\n'})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "infer_jsonl_schema"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"jsonl_text": '{"k":1}\n{"k":2}\n'})
    assert mod.main(["--tool", "parse_jsonl", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid_count"] == 2
