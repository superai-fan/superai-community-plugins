"""Tests for tool-doc-drift-chk plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_doc_drift_chk as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

DEMO_SPEC = [
    {
        "name": "ping",
        "description": "Check plugin availability.",
        "inputSchema": {"type": "object", "properties": {"target": {"type": "string"}}, "required": ["target"]},
    },
    {
        "name": "status",
        "description": "Return detailed status.",
        "inputSchema": {"type": "object", "properties": {"verbose": {"type": "boolean"}}},
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-doc-drift-chk"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_extract_doc_tool_mentions() -> None:
    md = "| `ping` | Check health. |\n```bash\npython -m src.demo --tool ping --args '{\"target\": \"ok\"}'\n```\n"
    res = mod.extract_doc_tool_mentions(md)
    assert res["table_tool_count"] == 1
    assert res["cli_example_count"] == 1
    assert res["table_tools"][0]["name"] == "ping"


def test_diff_spec_vs_docs_self_and_drift() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    ok = mod.diff_spec_vs_docs(mod.TOOL_SPEC, readme)
    assert ok["in_sync"] is True

    drifted_md = "| `ping` | Check. |\n| `ghost` | Old. |\n--tool old_cli --args '{}'\n"
    drift = mod.diff_spec_vs_docs(DEMO_SPEC, drifted_md)
    assert drift["in_sync"] is False
    assert drift["undocumented_tools"] == ["status"]
    assert drift["stale_table_entries"] == ["ghost"]
    assert drift["stale_cli_examples"] == ["old_cli"]


def test_check_example_param_drift() -> None:
    good = "--tool ping --args '{\"target\": \"local\"}'"
    assert mod.check_example_param_drift(DEMO_SPEC, good)["valid"] is True

    bad = "--tool ping --args '{\"extra\": 1}'\n--tool ping --args '{bad'\n--tool missing --args '{}'"
    res = mod.check_example_param_drift(DEMO_SPEC, bad)
    assert res["valid"] is False
    kinds = {i["kind"] for i in res["issues"]}
    assert "missing_required_param" in kinds
    assert "unknown_param" in kinds
    assert "invalid_json" in kinds
    assert "unknown_tool" in kinds


def test_compute_doc_sync_score_self_grade_a() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    res = mod.compute_doc_sync_score(mod.TOOL_SPEC, readme)
    assert res["grade"] == "A"
    assert res["score"] == 100
    assert res["in_sync"] is True


def test_generate_tool_table_markdown() -> None:
    res = mod.generate_tool_table_markdown(DEMO_SPEC, include_required=True)
    assert res["tool_count"] == 2
    assert "| `ping` | `target` | Check plugin availability. |" in res["markdown"]
    assert "| `status` | - | Return detailed status. |" in res["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("generate_tool_table_markdown", {"tool_spec": DEMO_SPEC})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "generate_tool_table_markdown"

    assert mod.handle_tool("diff_spec_vs_docs", {"tool_spec": "bad", "markdown": ""})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "extract_doc_tool_mentions", "--args", json.dumps({"markdown": "| `a` | desc |\n"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["table_tool_count"] == 1

    assert mod.main(["--tool", "extract_doc_tool_mentions", "--args", "{bad"]) == 2
