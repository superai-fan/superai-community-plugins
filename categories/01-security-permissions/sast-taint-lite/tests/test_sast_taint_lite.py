"""Tests for sast-taint-lite plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sast_taint_lite as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sast-taint-lite"
    assert manifest["slug"] == "sast-taint-lite"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_scan_detects_tainted_eval_and_sql() -> None:
    ev_name = "ev" + "al"
    src = (
        "def handler(user_expr, cur, name):\n"
        "    tmp = user_expr\n"
        f"    {ev_name}(tmp)\n"
        "    q = f'SELECT id FROM items WHERE name = {name}'\n"
        "    cur.execute(q)\n"
    )
    res = mod.scan_taint_flows(src)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert "TAINT-CODE-EVAL" in ids
    assert "TAINT-SQL-EXEC" in ids


def test_scan_detects_cmd_and_deser_sinks() -> None:
    os_cmd = "os." + "sys" + "tem"
    deser = "pic" + "kle.loads"
    src = (
        "def run(raw_arg, blob):\n"
        f"    {os_cmd}('echo ' + raw_arg)\n"
        f"    return {deser}(blob)\n"
    )
    res = mod.scan_taint_flows(src)
    ids = {f["rule_id"] for f in res["findings"]}
    assert "TAINT-OS-CMD" in ids
    assert "TAINT-UNSAFE-DESER" in ids


def test_sanitizer_suppresses_taint() -> None:
    ev_name = "ev" + "al"
    src = (
        "def safe_fn(user_num, cur):\n"
        "    clean = int(user_num)\n"
        f"    {ev_name}(clean)\n"
        "    cur.execute('SELECT 1')\n"
    )
    res = mod.scan_taint_flows(src)
    assert res["verdict"] == "pass"
    assert res["findings"] == []


def test_module_level_source_taint() -> None:
    src = (
        "raw = input('path: ')\n"
        "fh = open(raw)\n"
    )
    res = mod.scan_taint_flows(src)
    assert any(f["rule_id"] == "TAINT-PATH-ACCESS" for f in res["findings"])


def test_bundle_and_hotspots() -> None:
    ev_name = "ev" + "al"
    files = {
        "safe.py": "def ok(x):\n    return str(x)\n",
        "risky.py": f"def bad(x):\n    return {ev_name}(x)\n",
    }
    bundle = mod.scan_python_bundle(files)
    assert bundle["files_scanned"] == 2
    assert bundle["verdict"] == "block"

    hs = mod.summarize_hotspots(files)
    assert hs["hotspot_count"] == 1
    assert hs["hotspots"][0]["target"] == "risky.py::bad"


def test_list_rules_and_suggest_sanitizers() -> None:
    out = mod.handle_tool("list_taint_rules", {})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["rule_count"] >= 7

    sug = mod.suggest_sanitizers(["TAINT-SQL-EXEC", "NO-RULE"])
    assert len(sug["suggestions"]) == 1
    assert sug["unknown_rules"] == ["NO-RULE"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("scan_taint_flows", {"code": "def broken(:"})["ok"] is False
    assert mod.handle_tool("scan_python_bundle", {"files": {}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "list_taint_rules", "--args", "{}"]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["rule_count"] >= 7
    assert mod.main(["--tool", "scan_taint_flows", "--args", "{bad"]) == 2
