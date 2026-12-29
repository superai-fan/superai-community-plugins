"""Tests for ssrf-url-firewall plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ssrf_url_firewall as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _loopback_v4() -> str:
    return f"{127}.{0}.{0}.{1}"


def _meta_v4() -> str:
    return f"{169}.{254}.{169}.{254}"


def _priv_v4() -> str:
    return f"{10}.{20}.{30}.{40}"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ssrf-url-firewall"
    assert manifest["slug"] == "ssrf-url-firewall"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_normalize_obfuscated_ip_literals() -> None:
    dec = mod.normalize_ip_literal(str(0x7F000001))
    assert dec["is_ip"] is True and dec["obfuscated"] is True
    assert dec["canonical"] == _loopback_v4()
    assert "loopback" in dec["classifications"]

    hx = mod.normalize_ip_literal("0x7f000001")
    assert hx["obfuscated"] is True and hx["canonical"] == _loopback_v4()

    octal = mod.normalize_ip_literal(f"0177.{0}.{0}.{1}")
    assert octal["obfuscated"] is True and octal["canonical"] == _loopback_v4()

    short = mod.normalize_ip_literal(f"{127}.{1}")
    assert short["obfuscated"] is True and short["canonical"] == _loopback_v4()

    v6_mapped = mod.normalize_ip_literal(f"::ffff:{_meta_v4()}")
    assert v6_mapped["mapped_from_ipv6"] is True
    assert "cloud_metadata" in v6_mapped["classifications"]


def test_inspect_url_schemes_userinfo_and_metadata() -> None:
    file_url = mod.inspect_url("file:///some/path")
    assert any(f["id"] == "SSRF-DANGEROUS-SCHEME" for f in file_url["findings"])

    spoof = mod.inspect_url("https://api.example.com@example.org/hook")
    assert any(f["id"] == "SSRF-USERINFO-SPOOF" for f in spoof["findings"])

    meta = mod.inspect_url("http://metadata.google.internal/computeMetadata/v1/")
    assert any(f["id"] == "SSRF-CLOUD-METADATA-HOST" for f in meta["findings"])

    backslash = mod.inspect_url("https://example.com\\@evil.test/")
    assert any(f["id"] == "SSRF-BACKSLASH-CONFUSION" for f in backslash["findings"])


def test_evaluate_ssrf_policy_allow_and_block() -> None:
    ok = mod.evaluate_ssrf_policy(
        "https://api.example.com/v1/events",
        policy={"allowed_hosts": ["*.example.com"], "require_https": True},
    )
    assert ok["decision"] == "allow"
    assert ok["allowed"] is True

    blk_priv = mod.evaluate_ssrf_policy(f"https://{_priv_v4()}/internal")
    assert blk_priv["decision"] == "block"

    blk_port = mod.evaluate_ssrf_policy("https://api.example.com:8443/v1", policy={"allowed_ports": [443]})
    assert blk_port["decision"] == "block"

    blk_http = mod.evaluate_ssrf_policy("http://api.example.com/v1", policy={"require_https": True})
    assert blk_http["decision"] == "block"


def test_check_batch_urls() -> None:
    urls = [
        "https://api.example.com/v1",
        f"http://{_meta_v4()}/latest/meta-data/",
        "https://cdn.example.com/asset.png",
        "gopher://example.test:70/",
    ]
    res = mod.check_batch_urls(urls, policy={"allowed_hosts": ["*.example.com"]})
    assert res["total"] == 4
    assert res["allowed_count"] == 2
    assert res["blocked_count"] == 2


def test_generate_policy_template() -> None:
    for profile in ("strict_webhook", "partner_api", "docs_fetcher"):
        tpl = mod.generate_policy_template(profile)
        assert tpl["profile"] == profile
        assert tpl["policy"]["block_metadata"] is True


def test_rfc5737_ip_parsed_without_obfuscation() -> None:
    res = mod.inspect_url(f"https://{203}.{0}.{113}.{10}/hook")
    assert res["ip_info"]["is_ip"] is True
    assert res["ip_info"]["obfuscated"] is False
    assert "private" in res["ip_info"]["classifications"]
    assert not any(f["id"] == "SSRF-OBFUSCATED-IP" for f in res["findings"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("inspect_url", {"url": ""})["ok"] is False
    assert mod.handle_tool("check_batch_urls", {"urls": []})["ok"] is False
    assert mod.handle_tool("generate_policy_template", {"profile": "nope"})["ok"] is False

    out = mod.handle_tool("inspect_url", {"url": "https://api.example.com/ok"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "inspect_url"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "evaluate_ssrf_policy", "--args", json.dumps({"url": "https://api.example.com/v1"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["result"]["decision"] == "allow"
    assert mod.main(["--tool", "inspect_url", "--args", "{bad"]) == 2
