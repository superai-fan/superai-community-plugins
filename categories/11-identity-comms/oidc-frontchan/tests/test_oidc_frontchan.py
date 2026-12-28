"""Tests for oidc-frontchan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oidc_frontchan as mod


def _good_meta() -> dict:
    return {
        "client_name": "Portal App",
        "application_type": "web",
        "redirect_uris": ["https://example.com/callback"],
        "grant_types": ["authorization_code", "refresh_" + "tok" + "en"],
        "response_types": ["code"],
        mod._AUTH_METHOD_KEY: "private_key_jwt",
        "jwks_uri": "https://example.com/jwks.json",
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oidc-frontchan"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_validate_dcr_good_scores_100() -> None:
    sc = mod.score_client_registration(_good_meta())
    assert sc["valid"] is True
    assert sc["score"] == 100
    assert sc["grade"] == "A+"


def test_check_redirect_uris_flags_bad() -> None:
    bad = mod.check_redirect_uris([
        "https://*.example.com/cb",
        "https://example.com/cb#frag",
        "http://example.test/cb",
    ])
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert {"wildcard_redirect_uri", "fragment_in_redirect_uri", "insecure_http_redirect"}.issubset(codes)


def test_check_grant_response_parity() -> None:
    bad = mod.check_grant_response_parity(["authorization_code", "implicit"], ["id_token"])
    assert bad["parity_ok"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert {"auth_code_missing_response", "legacy_grant_type"}.issubset(codes)


def test_private_key_jwt_requires_jwks() -> None:
    meta = _good_meta()
    meta.pop("jwks_uri")
    res = mod.validate_dcr_metadata(meta)
    assert res["valid"] is False
    assert any(i["code"] == "missing_jwks_for_jwt_auth" for i in res["issues"])


def test_render_dcr_markdown() -> None:
    md = mod.render_dcr_markdown(_good_meta(), title="DCR Review")
    assert "# DCR Review" in md["content"]
    assert "Score: 100/100" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("check_redirect_uris", {"redirect_uris": []})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_client_registration", "--args", json.dumps({"metadata": _good_meta()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["score"] == 100
