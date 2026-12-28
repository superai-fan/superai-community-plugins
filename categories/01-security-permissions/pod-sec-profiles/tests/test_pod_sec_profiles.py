"""Tests for pod-sec-profiles plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

RESTRICTED_POD = {
    "metadata": {"name": "hardened-pod"},
    "spec": {
        "securityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [
            {
                "name": "web",
                "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
            }
        ],
        "volumes": [{"name": "tmp", "emptyDir": {}}],
    },
}

BASELINE_POD = {
    "metadata": {"name": "basic-pod"},
    "spec": {"containers": [{"name": "app"}]},
}

PRIVILEGED_POD = {
    "metadata": {"name": "risky-pod"},
    "spec": {
        "hostNetwork": True,
        "volumes": [{"name": "host", "hostPath": {"path": "/var/log"}}],
        "containers": [{"name": "agent", "securityContext": {"privileged": True, "capabilities": {"add": ["SYS_ADMIN"]}}}],
    },
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-pod-sec-profiles"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/pod-sec-profiles"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_classify_pod_profiles():
    assert handle_tool("classify_pod_profile", {"pod": RESTRICTED_POD})["result"]["highest_compliant_profile"] == "restricted"
    assert handle_tool("classify_pod_profile", {"pod": BASELINE_POD})["result"]["highest_compliant_profile"] == "baseline"
    assert handle_tool("classify_pod_profile", {"pod": PRIVILEGED_POD})["result"]["highest_compliant_profile"] == "privileged"


def test_evaluate_pod_pss_restricted_passes():
    res = handle_tool("evaluate_pod_pss", {"pod": RESTRICTED_POD, "target_profile": "restricted"})
    assert res["ok"] is True
    assert res["result"]["compliant"] is True


def test_evaluate_pod_pss_catches_init_container_violations():
    pod = {
        "metadata": {"name": "init-bad"},
        "spec": {
            "initContainers": [{"name": "init", "securityContext": {"privileged": True}}],
            "containers": [{"name": "app", "securityContext": {"allowPrivilegeEscalation": False, "runAsNonRoot": True, "capabilities": {"drop": ["ALL"]}, "seccompProfile": {"type": "RuntimeDefault"}}}],
        },
    }
    res = handle_tool("evaluate_pod_pss", {"pod": pod, "target_profile": "baseline"})
    assert res["result"]["compliant"] is False
    assert any("initContainers.init" in v["target"] for v in res["result"]["violations"])


def test_generate_hardened_patch():
    res = handle_tool("generate_hardened_patch", {"pod": PRIVILEGED_POD})
    assert res["ok"] is True
    d = res["result"]
    assert d["patch"]["spec"]["containers"][0]["securityContext"]["capabilities"]["drop"] == ["ALL"]
    assert len(d["manual_remediations_required"]) >= 2


def test_audit_namespace_pods():
    res = handle_tool("audit_namespace_pods", {"namespace": "prod", "pods": [RESTRICTED_POD, BASELINE_POD], "enforce_profile": "restricted"})
    assert res["ok"] is True
    d = res["result"]
    assert d["compliant_count"] == 1
    assert d["compliance_pct"] == 50.0
    assert d["namespace_ready"] is False


def test_list_pss_rules():
    res = handle_tool("list_pss_rules", {"profile": "baseline"})
    assert res["ok"] is True
    assert res["result"]["count"] == 5


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("evaluate_pod_pss", {"pod": {"metadata": {}}})["ok"] is False
    assert handle_tool("list_pss_rules", {"profile": "bogus"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_pss_rules", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_pss_rules", "--args", '{"profile":"restricted"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 5
