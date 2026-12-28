"""Tests for superai-http-permissions."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-http-permissions"
    assert manifest["slug"] == "http-permissions"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_permissions_policy() -> None:
    hdr = 'camera=(), geolocation=(self "https://maps.example.com"), usb=*'
    resp = handle_tool("parse_permissions_policy", {"header": hdr})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["valid"] is True
    assert res["directives"]["camera"] == []
    assert res["directives"]["geolocation"] == ["self", "https://maps.example.com"]
    assert res["directives"]["usb"] == ["*"]


def test_audit_permissions_policy_good_and_bad() -> None:
    good = handle_tool("audit_permissions_policy", {"header": "camera=(), microphone=(), geolocation=(), usb=()"})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_permissions_policy", {"header": 'camera=*, geolocation=("http://maps.example.com")'})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "wildcard_feature_allow" in codes
    assert "insecure_http_origin" in codes
    assert "missing_sensitive_locks" in codes


def test_generate_permissions_preset() -> None:
    resp = handle_tool("generate_permissions_preset", {"profile": "strict", "overrides": {"fullscreen": ["self"]}})
    assert resp["ok"] is True
    assert "camera=()" in resp["result"]["header"]
    assert "fullscreen=(self)" in resp["result"]["header"]


def test_check_embed_allow_parity() -> None:
    res = handle_tool(
        "check_embed_allow_parity",
        {
            "header": "camera=(), fullscreen=(self), payment=*",
            "allow_attr": "camera; fullscreen; payment",
            "frame_origin": "https://widget.example.com",
        },
    )["result"]
    assert res["compatible"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "blocked_by_parent_policy" in codes
    assert "self_only_parent_policy" in codes


def test_permissions_policy_summary() -> None:
    resp = handle_tool("permissions_policy_summary", {"header": "camera=(), microphone=(), geolocation=(), usb=()"})
    assert resp["ok"] is True
    assert resp["result"]["score"] == 100
    assert "recommended_balanced_header" in resp["result"]


def test_malformed_policy_edge_case() -> None:
    resp = handle_tool("parse_permissions_policy", {"header": "broken-entry"})
    assert resp["ok"] is True
    assert resp["result"]["valid"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("parse_permissions_policy", {"header": 42})["ok"] is False
    assert handle_tool("generate_permissions_preset", {"profile": "unknown"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "parse_permissions_policy", "--args", json.dumps({"header": "camera=()"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "parse_permissions_policy", "--args", "{bad"]) == 1
