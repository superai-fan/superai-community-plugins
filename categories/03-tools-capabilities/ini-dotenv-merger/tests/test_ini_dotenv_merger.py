"""Tests for ini-dotenv-merger plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ini_dotenv_merger as mod

BASE = "HOST=localhost\nPORT=8000\nMODE=dev\nAPI_KEY=demo_placeholder_1\n"
PROD = "MODE=prod\nPORT=8000\nAPI_KEY=demo_placeholder_2\n"


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ini-dotenv-merger"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_merge_layers_precedence_and_redaction() -> None:
    res = mod.merge_layers(
        [{"name": "base", "content": BASE}, {"name": "prod", "content": PROD}],
        redact_sensitive=True,
    )
    assert res["values"]["MODE"] == "prod"
    assert res["origins"]["MODE"] == "prod"
    assert res["origins"]["HOST"] == "base"
    assert res["values"]["API_KEY"].startswith("<redacted:")
    assert "demo_placeholder_2" not in res["values"]["API_KEY"]


def test_merge_mixed_ini_and_json_layers() -> None:
    ini_layer = "[app]\nport = 8080\nworkers = 2\n"
    json_layer = json.dumps({"app": {"workers": 8, "debug": False}})
    res = mod.merge_layers([{"name": "ini", "content": ini_layer}, {"name": "json", "content": json_layer}])
    assert res["values"]["app.port"] == "8080"
    assert res["values"]["app.workers"] == "8"
    assert res["values"]["app.debug"] == "false"


def test_trace_key_origin_history() -> None:
    tr = mod.trace_key_origin([{"name": "base", "content": BASE}, {"name": "prod", "content": PROD}], keys=["MODE", "PORT", "MISSING"])
    assert tr["traces"]["MODE"]["override_count"] == 1
    assert tr["traces"]["PORT"]["history"][1]["action"] == "noop_override"
    assert tr["traces"]["MISSING"]["found"] is False


def test_diff_layers_redacts_sensitive() -> None:
    diff = mod.diff_layers(BASE, PROD, redact_sensitive=True)
    assert diff["equal"] is False
    changed_keys = {c["key"] for c in diff["changed"]}
    assert changed_keys == {"MODE", "API_KEY"}
    api_diff = next(c for c in diff["changed"] if c["key"] == "API_KEY")
    assert api_diff["old"].startswith("<redacted:") and api_diff["new"].startswith("<redacted:")


def test_audit_overrides_flags_issues() -> None:
    dup_layer = "PORT=8000\nPORT=8001\nEMPTY=\n"
    audit = mod.audit_overrides(
        [{"name": "base", "content": dup_layer}, {"name": "same", "content": "PORT=8001\n"}],
        required_keys=["HOST"],
    )
    rules = {f["rule"] for f in audit["findings"]}
    assert "duplicate-key-in-layer" in rules
    assert "noop-override" in rules
    assert "empty-value" in rules
    assert "missing-required" in rules
    assert audit["clean"] is False


def test_export_merged_formats() -> None:
    layers = [{"name": "base", "content": "app.name=demo\napp.port=8080\n"}]
    as_json = mod.export_merged(layers, output_format="json")
    assert json.loads(as_json["output"])["app.port"] == "8080"

    as_ini = mod.export_merged(layers, output_format="ini")
    assert "[app]" in as_ini["output"]

    as_kv = mod.export_merged(layers, output_format="kv")
    assert "app.name=demo" in as_kv["output"]


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("merge_layers", {"layers": []})["ok"] is False
    assert mod.handle_tool("diff_layers", {"left_content": "{bad", "right_content": "{}", "left_format": "json"})["ok"] is False
    assert mod.handle_tool("export_merged", {"layers": [{"name": "a", "content": "X=1"}], "output_format": "yaml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("merge_layers", {"layers": [{"name": "a", "content": "X=1\n"}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "merge_layers"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"layers": [{"name": "base", "content": "K=v1\n"}, {"name": "ov", "content": "K=v2\n"}]})
    assert mod.main(["--tool", "merge_layers", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["values"]["K"] == "v2"
