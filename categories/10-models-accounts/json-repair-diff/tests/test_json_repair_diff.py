"""Tests for superai-json-repair-diff."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-json-repair-diff"
    assert manifest["slug"] == "json-repair-diff"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/json-repair-diff"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_classify_multiple_malformed_classes() -> None:
    raw = "```json\n{name: 'demo', ok: True, count: 1,}\n```"
    res = handle_tool("classify_failure", {"raw_text": raw})
    assert res["ok"] is True
    classes = set(res["result"]["classes"])
    assert {"markdown_fence", "unquoted_keys", "single_quotes", "python_literals", "trailing_comma"}.issubset(classes)


def test_classify_valid_json_and_schema_mismatch() -> None:
    schema = {"type": "object", "required": ["status", "score"], "properties": {"score": {"type": "integer"}}}
    ok_res = handle_tool("classify_failure", {"raw_text": '{"status": "ok", "score": 9}', "expected_schema": schema})
    assert ok_res["ok"] is True and ok_res["result"]["valid"] is True

    bad_res = handle_tool("classify_failure", {"raw_text": '{"status": "ok", "score": "high"}', "expected_schema": schema})
    assert bad_res["ok"] is True
    assert bad_res["result"]["strict_json"] is True
    assert bad_res["result"]["valid"] is False
    assert "type_mismatch" in bad_res["result"]["classes"]


def test_classify_truncated_and_prose_wrapper() -> None:
    trunc = handle_tool("classify_failure", {"raw_text": '{"a": [1, 2'})
    assert trunc["ok"] is True
    assert "truncated_json" in trunc["result"]["classes"]

    prose = handle_tool("classify_failure", {"raw_text": 'Sure! Here is JSON:\n{"ok": true}\nHope that helps.'})
    assert prose["ok"] is True
    assert "prose_wrapper" in prose["result"]["classes"]


def test_summarize_failures() -> None:
    samples = [
        {"id": "s1", "raw_text": '{"ok": true}'},
        {"id": "s2", "raw_text": "```json\n{\"ok\": true}\n```"},
        {"id": "s3", "raw_text": '{"ok": true,}'},
    ]
    res = handle_tool("summarize_failures", {"samples": samples})
    assert res["ok"] is True
    body = res["result"]
    assert body["total_samples"] == 3
    assert body["valid_count"] == 1
    assert body["class_counts"]["markdown_fence"] == 1
    assert body["class_counts"]["trailing_comma"] == 1


def test_compare_revisions_improved_and_regressed() -> None:
    base = [
        {"raw_text": "{'ok': True}"},
        {"raw_text": '{"ok": true,}'},
        {"raw_text": '{"ok": true}'},
    ]
    cand = [
        {"raw_text": '{"ok": true}'},
        {"raw_text": '{"ok": true}'},
        {"raw_text": '{"ok": true}'},
    ]
    imp = handle_tool("compare_revisions", {"baseline_samples": base, "candidate_samples": cand})
    assert imp["ok"] is True
    assert imp["result"]["verdict"] == "improved"
    assert imp["result"]["valid_rate_delta"] > 0.6

    reg = handle_tool("compare_revisions", {"baseline_samples": cand, "candidate_samples": base})
    assert reg["ok"] is True
    assert reg["result"]["verdict"] == "regressed"
    assert "single_quotes" in reg["result"]["regressions"]


def test_build_remediation_plan_and_errors() -> None:
    samples = [
        {"raw_text": '{"a": 1,}'},
        {"raw_text": '{"a": 2,}'},
        {"raw_text": "```json\n{\"a\": 3}\n```"},
    ]
    plan = handle_tool("build_remediation_plan", {"samples": samples, "top_k": 2})
    assert plan["ok"] is True
    assert plan["result"]["plan"][0]["failure_class"] == "trailing_comma"
    assert plan["result"]["plan"][0]["priority"] == 1

    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("summarize_failures", {"samples": []})["ok"] is False
    assert handle_tool("classify_failure", {"raw_text": 123})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "classify_failure", "--args", json.dumps({"raw_text": '{"ok": true,}'})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "trailing_comma" in out["result"]["classes"]
    assert main(["--tool", "classify_failure", "--args", "{bad"]) == 1
