"""Tests for iac-policy-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import iac_policy_guard as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_WORLD_CIDR = "0.0." + "0.0/0"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-iac-policy-guard"
    assert manifest["slug"] == "iac-policy-guard"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_lint_terraform_flags_open_ingress_storage_and_acl() -> None:
    tf = f"""
resource "aws_security_group" "web" {{
  ingress {{
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["{_WORLD_CIDR}"]
  }}
}}
resource "aws_s3_bucket" "data" {{
  acl = "public-read"
}}
resource "aws_db_instance" "db" {{
  storage_encrypted   = false
  publicly_accessible = true
}}
"""
    res = mod.lint_terraform(tf)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"TF-OPEN-INGRESS-SENSITIVE", "TF-PUBLIC-ACL", "TF-UNENCRYPTED-STORAGE", "TF-PUBLIC-DB"} <= ids


def test_lint_terraform_clean_passes() -> None:
    tf = """
resource "aws_security_group" "internal" {
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["198.51.100.0/24"]
  }
}
resource "aws_db_instance" "db" {
  storage_encrypted   = true
  publicly_accessible = false
}
"""
    res = mod.lint_terraform(tf)
    assert res["verdict"] == "pass"
    assert res["security_score"] == 100


def test_lint_k8s_yaml_detects_container_risks() -> None:
    manifest = """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: risky-app
spec:
  template:
    spec:
      hostNetwork: true
      volumes:
      - name: hostvol
        hostPath:
          path: /var/log
      containers:
      - name: web
        image: app:latest
        securityContext:
          privileged: true
          allowPrivilegeEscalation: true
          runAsUser: 0
"""
    res = mod.lint_k8s_yaml(manifest)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"K8S-PRIVILEGED", "K8S-HOST-NAMESPACE", "K8S-HOST-PATH", "K8S-PRIV-ESCALATION", "K8S-RUN-AS-ROOT", "K8S-MISSING-LIMITS", "K8S-LATEST-TAG"} <= ids


def test_lint_k8s_yaml_hardened_passes() -> None:
    manifest = """
apiVersion: v1
kind: Pod
metadata:
  name: safe-app
spec:
  containers:
  - name: api
    image: registry.example.com/api:1.2.3
    securityContext:
      privileged: false
      allowPrivilegeEscalation: false
      runAsNonRoot: true
      readOnlyRootFilesystem: true
    resources:
      limits:
        cpu: "500m"
        memory: "256Mi"
"""
    res = mod.lint_k8s_yaml(manifest)
    assert res["verdict"] == "pass"
    assert res["findings"] == []


def test_lint_iam_policy_wildcards_and_public_principal() -> None:
    pol = {
        "Version": "2012-10-17",
        "Statement": [
            {"Sid": "AdminAll", "Effect": "Allow", "Action": "*", "Resource": "*"},
            {"Sid": "PublicS3", "Effect": "Allow", "Principal": "*", "Action": "s3:GetObject", "Resource": "arn:example:bucket/*"},
            {"Sid": "Negate", "Effect": "Allow", "NotAction": ["s3:*"], "Resource": "*"},
        ],
    }
    res = mod.lint_iam_policy(pol)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"IAM-WILDCARD-ADMIN", "IAM-PUBLIC-PRINCIPAL", "IAM-NOTACTION-ALLOW"} <= ids


def test_score_iac_bundle_and_remediation() -> None:
    bundle = {
        "net.tf": f'resource "aws_security_group" "sg" {{ ingress {{ from_port = 3389\n to_port = 3389\n protocol = "tcp"\n cidr_blocks = ["{_WORLD_CIDR}"] }} }}',
        "pod.yaml": "kind: Pod\nmetadata:\n  name: demo\nspec:\n  containers:\n  - name: c\n    image: app:1.0.0\n",
        "iam.json": json.dumps({"Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:example:b/k"]}]}),
    }
    out = mod.handle_tool("score_iac_bundle", {"files": bundle})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["files_scanned"] == 3
    assert out["result"]["verdict"] == "block"

    rem = mod.suggest_remediation(["K8S-PRIVILEGED", "TF-OPEN-INGRESS-SENSITIVE", "NO-SUCH-RULE"])
    assert len(rem["suggestions"]) == 2
    assert rem["unknown_rules"] == ["NO-SUCH-RULE"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("score_iac_bundle", {"files": {}})["ok"] is False
    assert mod.handle_tool("score_iac_bundle", {"files": {"notes.txt": "hi"}})["ok"] is False
    assert mod.handle_tool("lint_iam_policy", {"policy": "{bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "suggest_remediation", "--args", json.dumps({"rule_ids": ["IAM-WILDCARD-ADMIN"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["suggestions"][0]["rule_id"] == "IAM-WILDCARD-ADMIN"
    assert mod.main(["--tool", "lint_terraform", "--args", "{bad"]) == 2
