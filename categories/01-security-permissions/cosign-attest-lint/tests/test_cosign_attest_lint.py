"""Tests for cosign-attest-lint plugin."""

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

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


def _sample_bundle(digest: str = DIGEST_A) -> dict:
    return {
        "mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json",
        "predicateType": "https://example.org/slsa/provenance/v1",
        "subject_digests": [digest],
        "cert_not_before": "2026-01-01T00:00:00Z",
        "cert_not_after": "2026-01-01T00:15:00Z",
        "signer": {
            "issuer": "https://issuer.example.org",
            "identity": "https://example.org/org/app/release.yml@refs/heads/main",
        },
        "dsseEnvelope": {
            "payloadType": "application/vnd.in-toto+json",
            "payload": "eyJ0ZXN0Ijp0cnVlfQ==",
            "signatures": [{"keyid": "", "sig": "c2ln"}],
        },
        "tlog_entry": {
            "logIndex": 12345,
            "integratedTime": "2026-01-01T00:05:00Z",
            "signedEntryTimestamp": "c2V0",
        },
    }


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-cosign-attest-lint"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/cosign-attest-lint"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_lint_dsse_envelope():
    ok = handle_tool("lint_dsse_envelope", {"envelope": _sample_bundle()["dsseEnvelope"]})
    assert ok["result"]["valid"] is True

    bad = handle_tool("lint_dsse_envelope", {"envelope": {"payloadType": "bad", "payload": "", "signatures": []}})
    assert bad["result"]["valid"] is False
    assert bad["result"]["error_count"] >= 3


def test_verify_signer_identity():
    pol = {"allowed_issuers": ["https://issuer.example.org"], "identity_patterns": [r"^https://example\.org/org/app/"]}
    ok = handle_tool("verify_signer_identity", {"signer": _sample_bundle()["signer"], **pol})
    assert ok["result"]["trusted"] is True

    bad = handle_tool("verify_signer_identity", {"signer": {"issuer": "https://evil.test", "identity": "x"}, **pol})
    assert bad["result"]["trusted"] is False


def test_check_rekor_entry_window():
    ok = handle_tool(
        "check_rekor_entry",
        {"entry": _sample_bundle()["tlog_entry"], "cert_not_before": "2026-01-01T00:00:00Z", "cert_not_after": "2026-01-01T00:15:00Z", "require_set": True},
    )
    assert ok["result"]["valid"] is True
    assert ok["result"]["within_cert_window"] is True

    out_of_win = handle_tool(
        "check_rekor_entry",
        {"entry": {"logIndex": 1, "integratedTime": "2026-01-02T00:00:00Z"}, "cert_not_before": "2026-01-01T00:00:00Z", "cert_not_after": "2026-01-01T00:15:00Z"},
    )
    assert out_of_win["result"]["valid"] is False


def test_audit_bundle_policy_pass():
    pol = {
        "allowed_issuers": ["https://issuer.example.org"],
        "allowed_predicate_types": ["https://example.org/slsa/provenance/v1"],
        "expected_digest": DIGEST_A,
        "require_rekor": True,
        "require_set": True,
    }
    res = handle_tool("audit_bundle_policy", {"bundle": _sample_bundle(), "policy": pol})
    assert res["ok"] is True
    assert res["result"]["verified"] is True


def test_audit_bundle_policy_digest_mismatch():
    res = handle_tool("audit_bundle_policy", {"bundle": _sample_bundle(DIGEST_A), "policy": {"expected_digest": DIGEST_B}})
    assert res["result"]["verified"] is False
    assert any(i["code"] == "DIGEST_MISMATCH" for i in res["result"]["issues"])


def test_audit_release_coverage():
    res = handle_tool(
        "audit_release_coverage",
        {
            "artifacts": [{"name": "app-linux", "sha256": DIGEST_A}, {"name": "app-win", "sha256": DIGEST_B}],
            "bundles": [_sample_bundle(DIGEST_A)],
            "policy": {"allowed_issuers": ["https://issuer.example.org"]},
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["covered_count"] == 1
    assert d["coverage_pct"] == 50.0
    assert d["release_ready"] is False


def test_error_handling_and_cli(capsys):
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("lint_dsse_envelope", {"envelope": "bad"})["ok"] is False
    assert handle_tool("audit_release_coverage", {"artifacts": [], "bundles": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "check_rekor_entry", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "check_rekor_entry", "--args", '{"entry":{"logIndex":7,"integratedTime":1767225600}}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
