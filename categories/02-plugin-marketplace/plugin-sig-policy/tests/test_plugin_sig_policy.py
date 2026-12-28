"""Tests for plugin-sig-policy."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

POLICY = {
    "threshold": 2,
    "authorized": ["alice", "bob", "carol"],
    "revoked": ["carol"],
    "trusted_builders": ["ci-builder-v2"],
    "min_provenance_level": 2,
}


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-sig-policy"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_signing_quorum() -> None:
    ok = handle_tool(
        "evaluate_signing_quorum",
        {
            "threshold": 2,
            "authorized": ["alice", "bob", "carol"],
            "revoked": ["carol"],
            "artifact_digest": "abc123",
            "signatures": [
                {"signer": "alice", "key_id": "k1", "digest": "abc123"},
                {"signer": "alice", "key_id": "k1", "digest": "abc123"},
                {"signer": "carol", "key_id": "k3", "digest": "abc123"},
                {"signer": "bob", "key_id": "k2", "digest": "abc123"},
            ],
        },
    )
    assert ok["ok"] is True
    assert ok["result"]["quorum_met"] is True
    assert ok["result"]["valid_signers"] == ["alice", "bob"]
    assert len(ok["result"]["rejected"]) == 2


def test_audit_key_rotation() -> None:
    keys = [
        {"key_id": "k-good", "owner": "alice", "algorithm": "ed25519", "created_date": "2026-10-01", "expires_date": "2027-06-01"},
        {"key_id": "k-soon", "owner": "bob", "algorithm": "ecdsa-p256", "created_date": "2026-07-15", "expires_date": "2027-01-10"},
        {"key_id": "k-bad", "owner": "carol", "algorithm": "sha1-rsa", "created_date": "2025-01-01", "expires_date": "2026-01-01"},
    ]
    res = handle_tool("audit_key_rotation", {"keys": keys, "as_of_date": "2026-12-26", "max_age_days": 180, "warning_days": 30})
    assert res["ok"] is True
    assert res["result"]["summary"]["status_counts"] == {"healthy": 1, "rotate_soon": 1, "non_compliant": 1}


def test_verify_provenance_policy() -> None:
    good = handle_tool(
        "verify_provenance_policy",
        {"provenance": {"builder_id": "ci-builder-v2", "artifact_digest": "aaa", "level": 3}, "trusted_builders": ["ci-builder-v2"], "expected_digest": "aaa", "min_level": 2},
    )
    assert good["result"]["valid"] is True
    bad = handle_tool(
        "verify_provenance_policy",
        {"provenance": {"builder_id": "unknown", "artifact_digest": "bbb", "level": 1}, "trusted_builders": ["ci-builder-v2"], "expected_digest": "aaa", "min_level": 2},
    )
    assert bad["result"]["valid"] is False
    assert len(bad["result"]["issues"]) == 3


def test_batch_gate_releases() -> None:
    releases = [
        {
            "slug": "good-rel",
            "artifact_digest": "d1",
            "signatures": [{"signer": "alice", "digest": "d1"}, {"signer": "bob", "digest": "d1"}],
            "provenance": {"builder_id": "ci-builder-v2", "artifact_digest": "d1", "level": 2},
        },
        {
            "slug": "bad-rel",
            "artifact_digest": "d2",
            "signatures": [{"signer": "alice", "digest": "d2"}, {"signer": "carol", "digest": "d2"}],
            "provenance": {"builder_id": "rogue", "artifact_digest": "d2", "level": 1},
        },
    ]
    res = handle_tool("batch_gate_releases", {"releases": releases, "policy": POLICY})
    assert res["ok"] is True
    assert res["result"]["summary"] == {"total": 2, "allowed_count": 1, "blocked_count": 1}


def test_render_sig_policy_report() -> None:
    releases = [{"slug": "blocked-x", "artifact_digest": "d1", "signatures": [{"signer": "alice"}], "provenance": {}}]
    res = handle_tool("render_sig_policy_report", {"releases": releases, "policy": POLICY, "title": "Wave 24 Sig Gate"})
    assert res["ok"] is True
    assert "# Wave 24 Sig Gate" in res["result"]["markdown"]
    assert "BLOCK" in res["result"]["markdown"]


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("evaluate_signing_quorum", {"threshold": 0, "authorized": [], "signatures": []})["ok"] is False
    assert handle_tool("audit_key_rotation", {"keys": [{"created_date": "bad", "expires_date": "2027-01-01"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "evaluate_signing_quorum", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    payload = json.dumps({"threshold": 1, "authorized": ["alice"], "signatures": [{"signer": "alice"}]})
    assert main(["--tool", "evaluate_signing_quorum", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["quorum_met"] is True
