"""Tests for url-canonical-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import url_canonical_lab as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-url-canonical-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_canonicalize_url_normalizes_all_components() -> None:
    raw = "HTTPS://WWW.Example.COM:443/a/../b//%7euser/?z=1&utm_source=mail&a=2#top"
    res = mod.canonicalize_url(raw, strip_www=True, trailing_slash="strip")
    assert res["canonical_url"] == "https://example.com/b/~user?a=2&z=1"
    assert res["changed"] is True
    assert res["removed_tracking_params"] == ["utm_source"]
    assert "removed_default_port" in res["transformations"]
    assert "dropped_fragment" in res["transformations"]


def test_strip_tracking_params_allow_and_deny() -> None:
    url = "https://example.com/item?id=7&utm_campaign=q1&fbclid=xyz&custom_track=1"
    res = mod.strip_tracking_params(url, extra_deny=["custom_track"], allow=["fbclid"])
    assert res["stripped_count"] == 2
    assert "fbclid=xyz" in res["clean_url"]
    assert "utm_campaign" not in res["clean_url"]
    assert "custom_track" not in res["clean_url"]
    assert res["bytes_saved"] > 0


def test_compare_url_duplicates_groups_variants() -> None:
    urls = [
        "https://example.com/docs/",
        "https://EXAMPLE.com/docs?utm_medium=social",
        "https://example.com/docs#section",
        "https://example.com/about",
    ]
    res = mod.compare_url_duplicates(urls)
    assert res["unique_canonical_count"] == 2
    assert res["duplicate_cluster_count"] == 1
    assert res["duplicate_clusters"][0]["variant_count"] == 3


def test_validate_hreflang_set_valid_and_errors() -> None:
    valid = mod.validate_hreflang_set(
        page_url="https://example.com/en/page",
        alternates=[
            {"lang": "en", "url": "https://example.com/en/page"},
            {"lang": "zh-Hans", "url": "https://example.com/zh/page"},
            {"lang": "x-default", "url": "https://example.com/en/page"},
        ],
        peer_map={
            "https://example.com/zh/page": [{"lang": "en", "url": "https://example.com/en/page"}],
        },
    )
    assert valid["verdict"] == "valid"
    assert valid["score"] == 100

    bad = mod.validate_hreflang_set(
        page_url="https://example.com/en/page",
        alternates=[
            {"lang": "en", "url": "https://example.com/other"},
            {"lang": "en", "url": "http://example.com/other"},
            {"lang": "bad_lang", "url": "https://example.com/bad"},
        ],
    )
    codes = {e["code"] for e in bad["errors"]}
    assert {"duplicate_lang", "invalid_bcp47", "missing_self_reference"}.issubset(codes)
    assert bad["verdict"] == "invalid"


def test_batch_canonicalize_urls_stats() -> None:
    out = mod.batch_canonicalize_urls([
        "https://example.com/p?utm_source=a",
        "https://example.com/p/",
        "not-a-url",
    ])
    assert out["valid_count"] == 2
    assert out["invalid_count"] == 1
    assert out["unique_after"] == 1
    assert out["tracking_params_removed"] == 1


def test_canonicalize_preserves_nondefault_port_and_ipv6() -> None:
    r = mod.canonicalize_url("http://example.com:8080/api")
    assert r["canonical_url"] == "http://example.com:8080/api"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("canonicalize_url", {"url": "/relative"})["ok"] is False
    assert mod.handle_tool("strip_tracking_params", {"url": ""})["ok"] is False
    assert mod.handle_tool("validate_hreflang_set", {"page_url": "https://example.com/", "alternates": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"url": "https://Example.COM/a/?utm_source=x"})
    assert mod.main(["--tool", "canonicalize_url", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["canonical_url"] == "https://example.com/a"
