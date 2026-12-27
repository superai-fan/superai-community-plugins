"""Tests for container-cap-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import container_cap_lint as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-container-cap-lint"
    assert manifest["slug"] == "container-cap-lint"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_capabilities() -> None:
    ok = mod.audit_capabilities(drop=["ALL"], add=[])
    assert ok["verdict"] == "pass"

    bad = mod.audit_capabilities(add=["CAP_SYS_ADMIN", "NET_ADMIN", "NET_RAW"], drop=[])
    assert bad["verdict"] == "block"
    ids = {f["rule_id"] for f in bad["findings"]}
    assert {"CAP-NO-DROP-ALL", "CAP-CRITICAL-SYS_ADMIN", "CAP-HIGH-NET_ADMIN", "CAP-ADD-NET_RAW"} <= ids


def test_generate_hardened_patch_passes_audit() -> None:
    gen = mod.generate_hardened_patch(uid=10001, gid=10001)
    assert gen["audit"]["verdict"] == "pass"
    assert gen["audit"]["hardening_score"] == 100
    assert gen["patch"]["capabilities"]["drop"] == ["ALL"]


def test_audit_risky_security_context() -> None:
    ctx = {
        "privileged": True,
        "allowPrivilegeEscalation": True,
        "runAsUser": 0,
        "readOnlyRootFilesystem": False,
        "seccompProfile": {"type": "Unconfined"},
        "capabilities": {"add": ["ALL"]},
    }
    res = mod.audit_security_context(ctx)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {
        "CTX-PRIVILEGED", "CTX-PRIV-ESCALATION", "CTX-RUN-AS-ROOT-UID",
        "CTX-WRITABLE-ROOTFS", "CTX-SECCOMP-UNCONFINED", "CAP-CRITICAL-ALL",
    } <= ids


def test_audit_pod_spec_inherits_and_flags_host_ns() -> None:
    hardened = mod.generate_hardened_patch()["patch"]
    pod_ok = {"containers": [{"name": "api", "securityContext": hardened}]}
    assert mod.audit_pod_spec(pod_ok)["verdict"] == "pass"

    pod_bad = {
        "hostNetwork": True,
        "hostPID": True,
        "containers": [{"name": "agent", "securityContext": {"privileged": True}}],
    }
    res = mod.audit_pod_spec(pod_bad)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"POD-HOSTNETWORK", "POD-HOSTPID", "CTX-PRIVILEGED"} <= ids


def test_compare_contexts() -> None:
    before = {"privileged": False, "runAsNonRoot": False}
    after = mod.generate_hardened_patch()["patch"]
    cmp_res = mod.compare_contexts(before, after)
    assert cmp_res["improved"] is True
    assert cmp_res["score_delta"] > 0
    assert cmp_res["resolved"]


def test_handle_tool_envelope() -> None:
    out = mod.handle_tool("audit_capabilities", {"drop": ["ALL"]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict"] == "pass"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_hardened_patch", {"uid": 0})["ok"] is False
    assert mod.handle_tool("audit_security_context", {"context": {}, "scope": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_hardened_patch", "--args", json.dumps({"uid": 2000})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["audit"]["verdict"] == "pass"
    assert mod.main(["--tool", "audit_pod_spec", "--args", "{bad"]) == 2
