"""Tests for etl-stream-mapper plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import etl_stream_mapper as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-etl-stream-mapper"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_pipeline_select_rename_cast_default_coalesce() -> None:
    records = [
        {"uid": "u1", "first": "Ada", "nick": "", "raw_amt": "42.5", "extra": "drop"},
        {"uid": "u2", "first": None, "nick": "grace", "raw_amt": "10", "extra": "drop"},
    ]
    steps = [
        {"op": "select", "fields": ["uid", "first", "nick", "raw_amt"]},
        {"op": "rename", "mapping": {"raw_amt": "amount"}},
        {"op": "cast", "fields": {"amount": "float"}},
        {"op": "coalesce", "sources": ["first", "nick"], "target": "display_name"},
        {"op": "default", "values": {"country": "unknown"}},
    ]
    out = mod.run_pipeline(records, steps)
    assert out["output_count"] == 2
    assert out["rejected_count"] == 0
    assert out["records"][0]["amount"] == 42.5
    assert out["records"][0]["display_name"] == "Ada"
    assert out["records"][1]["display_name"] == "grace"
    assert "extra" not in out["records"][0]
    assert out["records"][1]["country"] == "unknown"


def test_pipeline_split_join_map_lookup() -> None:
    records = [
        {"first": "Lin", "last": "Mei", "tags": "a, b, c", "code": "P"},
        {"first": "Bo", "last": "Wu", "tags": "x", "code": "Z"},
    ]
    steps = [
        {"op": "split", "field": "tags", "delimiter": ",", "target": "tag_list"},
        {"op": "join", "fields": ["first", "last"], "delimiter": " ", "target": "full_name"},
        {"op": "map_lookup", "field": "code", "target": "status", "table": {"P": "pending"}, "default": "other"},
    ]
    out = mod.run_pipeline(records, steps)
    assert out["records"][0]["tag_list"] == ["a", "b", "c"]
    assert out["records"][0]["full_name"] == "Lin Mei"
    assert out["records"][0]["status"] == "pending"
    assert out["records"][1]["status"] == "other"


def test_pipeline_filter_dedupe_and_quarantine() -> None:
    records = [
        {"id": "1", "qty": "5"},
        {"id": "1", "qty": "5"},
        {"id": "2", "qty": "not_a_num"},
        {"id": "3", "qty": "1"},
    ]
    valid_steps = [
        {"op": "cast", "fields": {"qty": "int"}},
        {"op": "filter", "field": "qty", "cmp": "gte", "value": 2},
        {"op": "dedupe", "keys": ["id"]},
    ]
    out = mod.run_pipeline(records, valid_steps, on_error="quarantine")
    assert out["output_count"] == 1
    assert out["rejected_count"] == 3
    reasons = [r["reason"] for r in out["rejected_rows"]]
    assert any("duplicate" in r for r in reasons)
    assert any("filtered out" in r for r in reasons)
    assert any("invalid literal" in r for r in reasons)


def test_pipeline_strict_mode_raises() -> None:
    out = mod.handle_tool(
        "run_pipeline",
        {
            "records": [{"n": "oops"}],
            "steps": [{"op": "cast", "fields": {"n": "int"}}],
            "on_error": "strict",
        },
    )
    assert out["ok"] is False
    assert "oops" in out["error"] or "invalid literal" in out["error"]


def test_pipeline_aggregate_metrics() -> None:
    records = [
        {"team": "a", "val": 10},
        {"team": "a", "val": 20},
        {"team": "b", "val": 5},
    ]
    steps = [{
        "op": "aggregate",
        "group_by": ["team"],
        "metrics": {
            "rows": {"func": "count"},
            "total": {"func": "sum", "field": "val"},
            "avg_val": {"func": "avg", "field": "val"},
            "min_val": {"func": "min", "field": "val"},
            "max_val": {"func": "max", "field": "val"},
        },
    }]
    out = mod.run_pipeline(records, steps)
    by_team = {r["team"]: r for r in out["records"]}
    assert by_team["a"]["rows"] == 2
    assert by_team["a"]["total"] == 30.0
    assert by_team["a"]["avg_val"] == 15.0
    assert by_team["b"]["min_val"] == 5.0


def test_validate_schema_and_null_rate() -> None:
    records = [
        {"id": 1, "email": "a@example.com", "age": 25},
        {"id": 2, "email": "", "age": 120},
    ]
    schema = {
        "id": {"type": "int", "required": True},
        "email": {"type": "str", "pattern": r"@example\.com$", "max_null_rate": 0.2},
        "age": {"type": "int", "min": 18, "max": 99},
    }
    res = mod.validate_schema(records, schema)
    assert res["valid"] is False
    rules = {v["rule"] for v in res["violations"]}
    assert {"max_null_rate", "max"}.issubset(rules)
    assert res["field_stats"]["email"]["null_rate"] == 0.5


def test_dry_run_lineage_diff() -> None:
    records = [{"a": "1", "b": "2"}]
    steps = [
        {"op": "rename", "mapping": {"a": "alpha"}},
        {"op": "select", "fields": ["alpha"]},
    ]
    res = mod.dry_run_lineage(records, steps)
    assert res["initial_fields"] == ["a", "b"]
    assert res["final_fields"] == ["alpha"]
    assert res["lineage"][0]["fields_added"] == ["alpha"]
    assert res["lineage"][0]["fields_removed"] == ["a"]
    assert res["lineage"][1]["fields_removed"] == ["b"]


def test_quality_report_and_preview() -> None:
    records = [
        {"id": "1", "amt": "10", "note": ""},
        {"id": "1", "amt": "10", "note": ""},
        {"id": "2", "amt": "bad", "note": "ok"},
    ]
    steps = [{"op": "cast", "fields": {"amt": "int"}}]
    schema = {"id": {"type": "str", "required": True}, "amt": {"type": "int", "min": 0}}
    rep = mod.quality_report(records, steps=steps, schema=schema, unique_keys=["id"])
    assert rep["rejected_count"] == 1
    assert rep["duplicate_count"] == 1
    assert rep["recommendations"]
    assert 0.0 <= rep["quality_score"] <= 100.0

    prev = mod.preview_transform([{"x": "5"}], {"op": "cast", "fields": {"x": "int"}})
    assert prev["after"] == [{"x": 5}]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({
        "records": [{"k": "1"}],
        "steps": [{"op": "cast", "fields": {"k": "int"}}],
    })
    assert mod.main(["--tool", "run_pipeline", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["records"] == [{"k": 1}]

    assert mod.main(["--tool", "run_pipeline", "--args", "{bad"]) == 2
