"""Tests for structured-out-eval plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import structured_out_eval as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-structured-out-eval"
    assert manifest["slug"] == "structured-out-eval"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/structured-out-eval"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_structured_json_yaml_csv() -> None:
    j = mod.parse_structured('```json\n{"a": 1, "b": true}\n```', fmt="auto")
    assert j["parsed_ok"] is True
    assert j["format"] == "json"
    assert j["data"] == {"a": 1, "b": True}

    y = mod.parse_structured("status: ok\ncount: 3\ntags:\n  - fast\n  - safe\n", fmt="yaml")
    assert y["parsed_ok"] is True
    assert y["data"] == {"status": "ok", "count": 3, "tags": ["fast", "safe"]}

    c = mod.parse_structured("name,score\nalpha,9\nbeta,7\n", fmt="csv")
    assert c["parsed_ok"] is True
    assert c["data"] == [{"name": "alpha", "score": 9}, {"name": "beta", "score": 7}]


def test_grade_output_full_and_partial() -> None:
    schema = {
        "type": "object",
        "required": ["status", "count"],
        "properties": {
            "status": {"type": "string", "enum": ["ok", "fail"]},
            "count": {"type": "integer"},
        },
    }
    good = mod.grade_output(
        '{"status": "ok", "count": 5}',
        schema=schema,
        expected={"status": "ok", "count": 5},
    )
    assert good["parsed_ok"] is True
    assert good["overall_score"] == 1.0
    assert good["extra_key_rate"] == 0.0

    bad = mod.grade_output('{"status": "maybe", "extra": 1}', schema=schema)
    assert bad["parsed_ok"] is True
    assert bad["required_coverage"] == 0.5
    assert bad["enum_validity"] == 0.0
    assert bad["extra_key_rate"] == 0.5
    assert bad["overall_score"] < 0.7


def test_grade_output_parse_error() -> None:
    res = mod.grade_output("{broken", fmt="json")
    assert res["parsed_ok"] is False
    assert res["overall_score"] == 0.0
    assert res["issues"][0]["code"] == "parse_error"


def test_detect_schema_drift() -> None:
    base = [{"id": 1, "status": "ok"}, {"id": 2, "status": "ok"}]
    cand = [{"id": "1", "status": "ok", "note": "x"}, {"id": "2", "status": "ok", "note": "y"}]
    drift = mod.detect_schema_drift(base, cand)
    assert drift["has_drift"] is True
    assert drift["added_keys"] == ["note"]
    assert drift["removed_keys"] == []
    assert drift["type_shifts"][0]["field"] == "id"


def test_evaluate_run_and_compare_runs() -> None:
    schema = {
        "type": "object",
        "required": ["label"],
        "properties": {"label": {"type": "string", "enum": ["pos", "neg"]}},
    }
    r1 = mod.evaluate_run(
        [{"raw": '{"label": "pos"}'}, {"raw": '{"label": "neg"}'}],
        schema=schema,
        run_id="v1",
    )
    r2 = mod.evaluate_run(
        [{"raw": '{"label": "pos", "extra": 1}'}, {"raw": "{bad"}],
        schema=schema,
        run_id="v2",
    )
    comp = mod.compare_runs(r1, r2)
    assert comp["has_regression"] is True
    assert comp["deltas"]["parse_success_rate"] == -0.5
    assert comp["schema_drift"]["added_keys"] == ["extra"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("parse_structured", {"raw": '{"k": 1}', "format": "json"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "parse_structured"

    assert mod.handle_tool("parse_structured", {"raw": "x", "format": "xml"})["ok"] is False
    assert mod.handle_tool("evaluate_run", {"samples": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"raw": '{"status": "ok"}', "format": "json"})
    assert mod.main(["--tool", "grade_output", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["parsed_ok"] is True
