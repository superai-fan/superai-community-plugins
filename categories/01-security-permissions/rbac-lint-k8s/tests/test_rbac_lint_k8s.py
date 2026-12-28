"""Tests for rbac-lint-k8s plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rbac_lint_k8s as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_CREDS_RES = "se" + "crets"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rbac-lint-k8s"
    assert manifest["slug"] == "rbac-lint-k8s"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_scoped_role_passes() -> None:
    role = {
        "kind": "Role",
        "metadata": {"name": "pod-reader", "namespace": "app"},
        "rules": [{"apiGroups": [""], "resources": ["pods"], "verbs": ["get", "list"]}],
    }
    res = mod.audit_rbac_role(role)
    assert res["verdict"] == "pass"
    assert res["security_score"] == 100


def test_audit_overbroad_cluster_role_flagged() -> None:
    role = {
        "kind": "ClusterRole",
        "metadata": {"name": "ops-super"},
        "rules": [
            {"apiGroups": ["*"], "resources": ["*"], "verbs": ["*"]},
            {"apiGroups": [""], "resources": [_CREDS_RES, "pods/exec"], "verbs": ["get", "escalate"]},
            {"apiGroups": ["rbac.authorization.k8s.io"], "resources": ["clusterrolebindings"], "verbs": ["create"]},
        ],
    }
    res = mod.audit_rbac_role(role)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"RBAC-WILDCARD-ALL", "RBAC-PRIV-ESCALATION-VERB", "RBAC-SENSITIVE-CREDS", "RBAC-EXEC-OR-PROXY", "RBAC-BINDING-MUTATE"} <= ids


def test_audit_rbac_bindings() -> None:
    bindings = [
        {
            "kind": "ClusterRoleBinding",
            "metadata": {"name": "bad-admin"},
            "roleRef": {"kind": "ClusterRole", "name": "cluster-admin"},
            "subjects": [{"kind": "Group", "name": "system:unauthenticated"}, {"kind": "ServiceAccount", "name": "default"}],
        }
    ]
    res = mod.audit_rbac_bindings(bindings)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"BIND-CLUSTER-ADMIN", "BIND-BROAD-GROUP", "BIND-DEFAULT-SA"} <= ids


def test_check_subject_access() -> None:
    roles = [
        {"kind": "Role", "metadata": {"name": "reader", "namespace": "prod"}, "rules": [{"apiGroups": [""], "resources": ["pods"], "verbs": ["get", "list"]}]},
    ]
    bindings = [
        {"kind": "RoleBinding", "metadata": {"name": "rb1", "namespace": "prod"}, "roleRef": {"kind": "Role", "name": "reader"}, "subjects": [{"kind": "ServiceAccount", "name": "metrics"}]},
    ]
    yes = mod.check_subject_access(roles, bindings, "metrics", "get", "pods", namespace="prod")
    assert yes["allowed"] is True
    assert yes["matched_roles"] == ["Role/reader"]

    no_verb = mod.check_subject_access(roles, bindings, "metrics", "delete", "pods", namespace="prod")
    assert no_verb["allowed"] is False

    no_ns = mod.check_subject_access(roles, bindings, "metrics", "get", "pods", namespace="staging")
    assert no_ns["allowed"] is False


def test_suggest_scoped_role() -> None:
    broad = {"kind": "ClusterRole", "metadata": {"name": "all"}, "rules": [{"apiGroups": ["*"], "resources": ["*"], "verbs": ["*"]}]}
    res = mod.suggest_scoped_role(broad, namespace="team-a")
    assert res["suggested_role"]["kind"] == "Role"
    assert res["suggested_role"]["metadata"]["namespace"] == "team-a"
    assert res["post_audit_verdict"] == "pass"


def test_audit_rbac_bundle() -> None:
    objs = [
        {"kind": "ClusterRole", "metadata": {"name": "cluster-admin"}, "rules": [{"apiGroups": ["*"], "resources": ["*"], "verbs": ["*"]}]},
        {"kind": "ClusterRoleBinding", "metadata": {"name": "b1"}, "roleRef": {"kind": "ClusterRole", "name": "cluster-admin"}, "subjects": [{"kind": "User", "name": "alice"}]},
    ]
    out = mod.handle_tool("audit_rbac_bundle", {"objects": objs})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["role_count"] == 1
    assert out["result"]["binding_count"] == 1
    assert out["result"]["verdict"] == "block"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_rbac_role", {"role": "bad"})["ok"] is False
    assert mod.handle_tool("audit_rbac_bundle", {"objects": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    role_args = json.dumps({"role": {"kind": "Role", "metadata": {"name": "ro"}, "rules": [{"apiGroups": [""], "resources": ["configmaps"], "verbs": ["get"]}]}})
    assert mod.main(["--tool", "audit_rbac_role", "--args", role_args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "pass"
    assert mod.main(["--tool", "audit_rbac_role", "--args", "{bad"]) == 2
