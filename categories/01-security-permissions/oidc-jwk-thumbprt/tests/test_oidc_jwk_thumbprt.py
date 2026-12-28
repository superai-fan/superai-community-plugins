"""Tests for oidc-jwk-thumbprt plugin."""

from __future__ import annotations

import base64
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

ED25519_JWK_1 = {
    "kty": "OKP",
    "crv": "Ed25519",
    "x": "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo",
    "kid": "key-1",
    "use": "sig",
    "alg": "EdDSA",
}

ED25519_JWK_2 = {
    "kty": "OKP",
    "crv": "Ed25519",
    "x": "O2onvM62pC1io6jQKm8Nc2UyFXcd4kOmOsBIoYtZ2ik",
    "kid": "key-2",
    "use": "sig",
    "alg": "EdDSA",
}

EC_JWK = {
    "kty": "EC",
    "crv": "P-256",
    "x": "f83OJ3D2xF1Bg8vub9tLe1gHMzV76e8Tus9uPHvRVEU",
    "y": "x_FEzRu9m36HLN_tue659LNpXW6pCyStikYjKIWI5a0",
    "kid": "ec-1",
    "alg": "ES256",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-oidc-jwk-thumbprt"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/oidc-jwk-thumbprt"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_compute_jwk_thumbprint_deterministic_and_ignores_extra_fields():
    res1 = handle_tool("compute_jwk_thumbprint", {"jwk": ED25519_JWK_1})
    minimal = {"kty": "OKP", "crv": "Ed25519", "x": ED25519_JWK_1["x"]}
    res2 = handle_tool("compute_jwk_thumbprint", {"jwk": minimal})
    assert res1["ok"] is True
    assert res1["result"]["thumbprint"] == res2["result"]["thumbprint"]
    assert res1["result"]["thumbprint_uri"].startswith("urn:ietf:params:oauth:jwk-thumbprint:sha-256:")


def test_canonicalize_jwk_sorted_members():
    res = handle_tool("canonicalize_jwk", {"jwk": EC_JWK})
    assert res["ok"] is True
    assert res["result"]["required_members"] == ["crv", "kty", "x", "y"]
    assert res["result"]["canonical_json"].startswith('{"crv":"P-256","kty":"EC"')


def test_private_jwk_field_rejected():
    bad = dict(EC_JWK, d="jpsQnnWMmL-WqU5")
    res = handle_tool("compute_jwk_thumbprint", {"jwk": bad})
    assert res["ok"] is False
    assert "Private" in res["error"]


def test_validate_jwks_clean_and_issues():
    ok = handle_tool("validate_jwks", {"jwks": {"keys": [ED25519_JWK_1, EC_JWK]}})
    assert ok["result"]["valid"] is True
    assert ok["result"]["valid_key_count"] == 2

    weak_n = base64.urlsafe_b64encode(b"\xab" * 128).rstrip(b"=").decode("ascii")
    bad = handle_tool(
        "validate_jwks",
        {
            "jwks": {
                "keys": [
                    ED25519_JWK_1,
                    dict(ED25519_JWK_1),
                    {"kty": "RSA", "n": weak_n, "e": "AQAB", "kid": "rsa-weak"},
                    {"kty": "EC", "crv": "P-256", "x": "aa", "y": "bb", "d": "secret", "kid": "priv"},
                ]
            }
        },
    )
    assert bad["result"]["valid"] is False
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert {"DUPLICATE_KID", "WEAK_RSA_KEY", "PRIVATE_MATERIAL_PRESENT"} <= codes


def test_diff_jwks_rotation_overlap_and_abrupt():
    overlap = handle_tool("diff_jwks_rotation", {"previous_jwks": {"keys": [ED25519_JWK_1]}, "current_jwks": {"keys": [ED25519_JWK_1, ED25519_JWK_2]}})
    assert overlap["result"]["status"] == "safe_overlap"
    assert overlap["result"]["safe_rollover"] is True

    abrupt = handle_tool("diff_jwks_rotation", {"previous_jwks": {"keys": [ED25519_JWK_1]}, "current_jwks": {"keys": [ED25519_JWK_2]}})
    assert abrupt["result"]["status"] == "abrupt_swap"
    assert abrupt["result"]["safe_rollover"] is False


def test_find_jwk_by_kid_and_thumbprint():
    tp = handle_tool("compute_jwk_thumbprint", {"jwk": EC_JWK})["result"]["thumbprint"]
    by_kid = handle_tool("find_jwk", {"jwks": {"keys": [ED25519_JWK_1, EC_JWK]}, "kid": "key-1"})
    assert by_kid["result"]["match_count"] == 1

    by_tp = handle_tool("find_jwk", {"jwks": {"keys": [ED25519_JWK_1, EC_JWK]}, "thumbprint": tp})
    assert by_tp["result"]["matches"][0]["kid"] == "ec-1"


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("compute_jwk_thumbprint", {"jwk": {"kty": "OCT", "k": "abc"}})["ok"] is False
    assert handle_tool("find_jwk", {"jwks": {"keys": []}})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "canonicalize_jwk", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    payload = json.dumps({"jwk": {"kty": "OKP", "crv": "Ed25519", "x": ED25519_JWK_1["x"]}})
    assert main(["--tool", "compute_jwk_thumbprint", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["thumbprint"]) == 43
