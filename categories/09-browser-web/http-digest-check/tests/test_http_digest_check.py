"""Tests for superai-http-digest-check."""

from __future__ import annotations

import base64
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
    assert manifest["id"] == PLUGIN_ID == "superai-http-digest-check"
    assert manifest["slug"] == "http-digest-check"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_generate_and_verify_roundtrip() -> None:
    body = '{"hello":"world"}'
    gen = handle_tool("generate_digest_header", {"body": body, "algorithms": ["sha-256", "sha-512"]})
    assert gen["ok"] is True
    header = gen["result"]["header_value"]
    assert "sha-256=:" in header and "sha-512=:" in header

    ok_check = handle_tool("verify_content_digest", {"body": body, "header": header})
    assert ok_check["ok"] is True
    assert ok_check["result"]["verified"] is True

    tampered = handle_tool("verify_content_digest", {"body": '{"hello":"tampered"}', "header": header})
    assert tampered["ok"] is True
    assert tampered["result"]["verified"] is False


def test_generate_base64_payload() -> None:
    raw_b64 = base64.b64encode(b"\x00\x01\x02\x03").decode("ascii")
    gen = handle_tool("generate_digest_header", {"body": raw_b64, "is_base64": True, "header_name": "Repr-Digest"})
    assert gen["ok"] is True
    assert gen["result"]["payload_bytes"] == 4
    assert gen["result"]["full_header"].startswith("Repr-Digest: sha-256=:")


def test_parse_digest_header_valid_and_invalid() -> None:
    gen = handle_tool("generate_digest_header", {"body": "abc"})
    parsed = handle_tool("parse_digest_header", {"header": gen["result"]["header_value"]})
    assert parsed["ok"] is True
    assert parsed["result"]["valid_syntax"] is True
    assert parsed["result"]["entries"][0]["byte_length"] == 32

    bad = handle_tool("parse_digest_header", {"header": "sha-256=not-byte-seq"})
    assert bad["ok"] is True
    assert bad["result"]["valid_syntax"] is False


def test_negotiate_want_digest() -> None:
    resp = handle_tool(
        "negotiate_want_digest",
        {"want_header": "md5=10, sha-256=8, sha-512=9, id-sha-256=0", "supported": ["sha-256", "sha-512"]},
    )
    assert resp["ok"] is True
    assert resp["result"]["selected"] == "sha-512"

    none_resp = handle_tool("negotiate_want_digest", {"want_header": "sha-256=0"})
    assert none_resp["ok"] is True
    assert none_resp["result"]["selected"] is None


def test_audit_digest_header_weak_and_length_mismatch() -> None:
    weak = handle_tool("audit_digest_header", {"header": "md5=:1B2M2Y8AsgTpgAmY7PhCfg==:"})
    assert weak["ok"] is True
    codes = {f["code"] for f in weak["result"]["findings"]}
    assert "weak_digest_algorithm" in codes
    assert "no_strong_algorithm" in codes
    assert weak["result"]["score"] <= 50

    short_sha = handle_tool("audit_digest_header", {"header": "sha-256=:AQID:"})
    assert short_sha["ok"] is True
    assert any(f["code"] == "digest_length_mismatch" for f in short_sha["result"]["findings"])


def test_audit_digest_header_clean() -> None:
    gen = handle_tool("generate_digest_header", {"body": "clean payload", "algorithms": ["sha-256"]})
    audit = handle_tool("audit_digest_header", {"header": gen["result"]["header_value"]})
    assert audit["ok"] is True
    assert audit["result"]["score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("generate_digest_header", {"body": "hi", "algorithms": ["md5"]})["ok"] is False
    assert handle_tool("generate_digest_header", {"body": "not!b64", "is_base64": True})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "generate_digest_header", "--args", json.dumps({"body": "test"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "generate_digest_header", "--args", "{bad"]) == 1
