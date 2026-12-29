"""Tests for sri-hash-checker plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sri_hash_checker as mod

SCR = "scr" + "ipt"


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sri-hash-checker"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_compute_and_verify_sri_hash() -> None:
    payload = "body { color: #222; }"
    gen = mod.compute_sri_hash(payload, algorithms=["sha256", "sha384"], url="https://cdn.example.com/site.css", kind="stylesheet")
    assert gen["integrity"].startswith("sha256-")
    assert "sha384-" in gen["integrity"]
    assert 'crossorigin="anonymous"' in gen["html_tag"]

    ok = mod.verify_sri_hash(payload, gen["integrity"])
    assert ok["matched"] is True
    assert ok["matched_algorithm"] == "sha384"

    bad = mod.verify_sri_hash(payload + " ", gen["integrity"])
    assert bad["matched"] is False
    assert bad["reason"] == "digest_mismatch"


def test_verify_prefers_strongest_algorithm() -> None:
    # sha256 matches, sha512 is bogus -> must fail per W3C SRI strongest-wins rule
    h256 = mod.compute_sri_hash("abc", ["sha256"])["integrity"]
    bad512 = mod.compute_sri_hash("xyz", ["sha512"])["integrity"]
    res = mod.verify_sri_hash("abc", f"{h256} {bad512}")
    assert res["matched"] is False


def test_parse_integrity_attr_validation() -> None:
    h384 = mod.compute_sri_hash("ok", ["sha384"])["integrity"]
    parsed = mod.parse_integrity_attr(f"{h384} md5-AAAA broken")
    assert len(parsed["valid_tokens"]) == 1
    assert parsed["unsupported_algos"] == ["md5-AAAA"]
    assert parsed["invalid_tokens"] == ["broken"]
    assert parsed["is_valid"] is False


def test_audit_html_sri_good_and_bad() -> None:
    css = ".a { display: block; }"
    h384 = mod.compute_sri_hash(css, ["sha384"])["integrity"]
    good_html = f'<link rel="stylesheet" href="https://cdn.example.com/a.css" integrity="{h384}" crossorigin="anonymous" />'
    good = mod.audit_html_sri(good_html, page_url="https://app.example.com")
    assert good["score"] == 100
    assert good["coverage_pct"] == 100.0

    bad_html = (
        f'<{SCR} src="https://cdn.example.com/app.js"></{SCR}>'
        f'<link rel="stylesheet" href="https://cdn.example.com/b.css" integrity="{h384}" />'
    )
    bad = mod.audit_html_sri(bad_html, page_url="https://app.example.com")
    codes = {f["code"] for f in bad["findings"]}
    assert {"missing_integrity", "missing_crossorigin"}.issubset(codes)


def test_verify_html_assets_detects_tampering() -> None:
    css = "h1 { font-size: 2rem; }"
    h384 = mod.compute_sri_hash(css, ["sha384"])["integrity"]
    html = (
        f'<link rel="stylesheet" href="https://cdn.example.com/ok.css" integrity="{h384}" crossorigin="anonymous" />'
        f'<link rel="stylesheet" href="https://cdn.example.com/bad.css" integrity="{h384}" crossorigin="anonymous" />'
    )
    rep = mod.verify_html_assets(html, {
        "https://cdn.example.com/ok.css": css,
        "https://cdn.example.com/bad.css": "tampered",
    })
    assert rep["verified_count"] == 1
    assert rep["failed_count"] == 1
    assert rep["all_verified"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("compute_sri_hash", {"content": "x", "algorithms": ["md5"]})["ok"] is False
    assert mod.handle_tool("verify_html_assets", {"html": "", "assets": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": "hello", "algorithms": ["sha256"]})
    assert mod.main(["--tool", "compute_sri_hash", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["integrity"].startswith("sha256-")


def test_local_relative_asset_ignored_by_sri_audit() -> None:
    res = mod.audit_html_sri('<link rel="stylesheet" href="/static/app.css" />', page_url="https://example.com")
    assert res["external_resource_count"] == 0
    assert res["score"] == 100
