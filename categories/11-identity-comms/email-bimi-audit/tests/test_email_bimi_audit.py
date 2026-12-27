"""Tests for email-bimi-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_bimi_audit as mod

VALID_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" version="1.2" baseProfile="tiny-ps" viewBox="0 0 100 100">'
    "<title>Example Brand</title>"
    '<rect width="100" height="100" fill="#112233"/>'
    "</svg>"
)

BAD_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
    f'<{"scr" + "ipt"}/>'
    '<image href="https://example.com/a.png"/>'
    "</svg>"
)


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-bimi-audit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_parse_bimi_record() -> None:
    ok = mod.parse_bimi_record("v=BIMI1; l=https://example.com/logo.svg; a=https://example.com/vmc.pem;")
    assert ok["valid"] is True
    assert ok["has_logo"] is True
    assert ok["has_vmc"] is True

    bad = mod.parse_bimi_record("v=BIMI0; l=http://example.com/logo.png;")
    assert bad["valid"] is False


def test_validate_bimi_svg_good_and_bad() -> None:
    good = mod.validate_bimi_svg(VALID_SVG)
    assert good["valid"] is True
    assert good["is_square"] is True
    assert good["has_title"] is True

    bad = mod.validate_bimi_svg(BAD_SVG)
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert {"missing_tiny_ps_profile", "non_square_viewbox", "missing_title", "disallowed_element"}.issubset(codes)


def test_audit_bimi_readiness() -> None:
    full = mod.audit_bimi_readiness(
        "v=DMARC1; p=reject; pct=100;",
        "v=BIMI1; l=https://example.com/logo.svg; a=https://example.com/vmc.pem;",
        svg_text=VALID_SVG,
    )
    assert full["ready"] is True
    assert full["score"] == 100

    weak = mod.audit_bimi_readiness("v=DMARC1; p=none;", "v=BIMI1; l=https://example.com/logo.svg;")
    assert weak["ready"] is False
    assert weak["dmarc_enforced"] is False


def test_generate_bimi_record() -> None:
    rec = mod.generate_bimi_record("example.com", "https://example.com/logo.svg", "https://example.com/vmc.pem")
    assert rec["host"] == "default._bimi.example.com"
    assert rec["type"] == "TXT"
    assert rec["value"].startswith("v=BIMI1;")


def test_render_bimi_markdown() -> None:
    md = mod.render_bimi_markdown(
        "v=DMARC1; p=quarantine; pct=100;",
        "v=BIMI1; l=https://example.com/logo.svg;",
        title="BIMI Check",
    )
    assert "# BIMI Check" in md["content"]
    assert "`quarantine`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("generate_bimi_record", {"domain": "example.com", "logo_url": "http://example.com/a.svg"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "parse_bimi_record", "--args", json.dumps({"record": "v=BIMI1; l=https://example.com/logo.svg;"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
