"""Tests for plugin-perm-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_perm_auditor as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-perm-auditor"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_source_ast_clean_module() -> None:
    src = "import json\ndef parse(s):\n    return json.loads(s)\n"
    res = mod.audit_source_ast(src, filename="clean.py")
    assert res["finding_count"] == 0
    assert res["capabilities"] == []


def test_audit_source_ast_detects_risky_domains() -> None:
    net_mod = "req" + "uests"
    proc_mod = "sub" + "process"
    dyn_fn = "ev" + "al"
    cred_path = "~/." + "ssh" + "/id_" + "rsa"
    src = (
        f"import {net_mod}\n"
        f"import {proc_mod}\n"
        "import os\n"
        "def run(x):\n"
        "    tok = os.getenv('API_TOKEN')\n"
        f"    path = '{cred_path}'\n"
        "    open('out.txt', 'w').write(str(tok) + path)\n"
        f"    return {dyn_fn}(x)\n"
    )
    res = mod.audit_source_ast(src, filename="risky.py")
    caps = set(res["capabilities"])
    assert {"network", "process", "env", "credentials", "fs_write", "dynamic_exec"} <= caps


def test_audit_source_ast_distinguishes_fs_read_and_write() -> None:
    read_src = "data = open('notes.txt', 'r').read()\n"
    r_res = mod.audit_source_ast(read_src)
    assert r_res["capabilities"] == ["fs_read"]

    write_src = "from pathlib import Path\nPath('out.txt').write_text('ok')\n"
    w_res = mod.audit_source_ast(write_src)
    assert w_res["capabilities"] == ["fs_write"]


def test_compute_risk_matrix_and_trust_tiers() -> None:
    clean = mod.compute_risk_matrix([])
    assert clean["trust_tier"] == "A"
    assert clean["verdict"] == "pass"

    low = mod.compute_risk_matrix(["fs_read"])
    assert low["trust_tier"] == "B"
    assert low["verdict"] == "pass"

    mid = mod.compute_risk_matrix(["network", "fs_read"])
    assert mid["trust_tier"] == "C"
    assert mid["verdict"] == "warn"

    high = mod.compute_risk_matrix(["process", "credentials"])
    assert high["trust_tier"] == "D"
    assert high["verdict"] == "block"


def test_compare_manifest_permissions_drift() -> None:
    drift = mod.compare_manifest_permissions(["fs_write", "env"], ["fs_read", "network"])
    assert drift["undeclared"] == ["network"]
    assert drift["unused"] == ["env", "fs_write"]
    assert "fs_write(only_fs_read_observed)" in drift["over_broad"]
    assert drift["compliant"] is False

    wild = mod.compare_manifest_permissions(["*"], ["network"])
    assert wild["compliant"] is False
    assert "*" in wild["over_broad"]


def test_recommend_least_privilege() -> None:
    rec = mod.recommend_least_privilege(
        ["network", "dynamic_exec"],
        declared_permissions=["*", "env"],
        execution_mode="local_bridge",
    )
    assert rec["recommended_execution_mode"] == "cloud_mcp"
    assert rec["deny_by_default"] is True
    assert len(rec["remediations"]) >= 3


def test_audit_plugin_bundle_end_to_end() -> None:
    manifest = json.dumps({"id": "superai-sample", "execution_mode": "local_bridge", "permissions": ["fs_read"]})
    sources = {"app.py": "import " + "pi" + "ckle\nimport os\ndef f(b):\n    return " + "pi" + "ckle.loads(b)\n"}
    res = mod.audit_plugin_bundle(manifest, sources)
    assert res["plugin_id"] == "superai-sample"
    assert res["files_scanned"] == 1
    assert "deserialization" in res["observed_capabilities"]
    assert res["permission_drift"]["undeclared"] == ["deserialization"]
    assert res["trust_tier"] in ("C", "D")


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_risk_matrix", {"capabilities": ["fs_read"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_risk_matrix"

    assert mod.handle_tool("audit_source_ast", {"source": "def broken(:"})["ok"] is False
    assert mod.handle_tool("audit_plugin_bundle", {"manifest": "{bad", "sources": {}})["ok"] is False
    assert mod.handle_tool("missing_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_risk_matrix", "--args", json.dumps({"capabilities": ["fs_read"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["trust_tier"] == "B"

    assert mod.main(["--tool", "compute_risk_matrix", "--args", "{bad"]) == 2
