"""Tests for http-etag-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import http_etag_sim as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-http-etag-sim"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_and_compare_etags() -> None:
    strong = mod.generate_etag("hello", weak=False)["etag"]
    weak = mod.generate_etag("hello", weak=True)["etag"]
    assert mod.compare_etags(strong, weak, mode="strong")["matched"] is False
    assert mod.compare_etags(strong, weak, mode="weak")["matched"] is True


def test_evaluate_conditional_request_precedence() -> None:
    # If-None-Match matching on GET -> 304
    r304 = mod.evaluate_conditional_request("GET", headers={"If-None-Match": 'W/"v1"'}, current_etag='"v1"')
    assert r304["status"] == 304

    # If-None-Match matching on PUT -> 412
    r412 = mod.evaluate_conditional_request("PUT", headers={"If-None-Match": "*"}, current_etag='"v1"', resource_exists=True)
    assert r412["status"] == 412

    # If-Match weak fails strong comparison -> 412
    r412w = mod.evaluate_conditional_request("PUT", headers={"If-Match": 'W/"v1"'}, current_etag='"v1"')
    assert r412w["status"] == 412

    # If-Modified-Since on GET when not modified -> 304
    ims = mod.evaluate_conditional_request(
        "GET",
        headers={"If-Modified-Since": "Tue, 10 Mar 2026 12:00:00 GMT"},
        last_modified="Tue, 10 Mar 2026 11:00:00 GMT",
    )
    assert ims["status"] == 304


def test_if_match_overrides_if_unmodified_since() -> None:
    res = mod.evaluate_conditional_request(
        "PUT",
        headers={
            "If-Match": '"v1"',
            "If-Unmodified-Since": "Mon, 01 Jan 2020 00:00:00 GMT",
        },
        current_etag='"v1"',
        last_modified="Tue, 10 Mar 2026 12:00:00 GMT",
    )
    assert res["status"] == 200


def test_simulate_optimistic_updates() -> None:
    e1 = mod.generate_etag("v1")["etag"]
    sim = mod.simulate_optimistic_updates(
        "v1",
        [
            {"method": "GET", "headers": {"If-None-Match": e1}},
            {"method": "PUT", "headers": {"If-Match": e1}, "content": "v2"},
            {"method": "PUT", "headers": {"If-Match": e1}, "content": "stale-overwrite"},
        ],
    )
    assert sim["not_modified_count"] == 1
    assert sim["conflict_count"] == 1
    assert sim["final_content"] == "v2"


def test_batch_evaluate_conditionals() -> None:
    batch = mod.batch_evaluate_conditionals([
        {"name": "hit", "method": "GET", "current_etag": '"a"', "headers": {"If-None-Match": '"a"'}},
        {"name": "miss", "method": "GET", "current_etag": '"b"', "headers": {"If-None-Match": '"a"'}},
    ])
    assert [r["status"] for r in batch["results"]] == [304, 200]


def test_if_unmodified_since_fails_412() -> None:
    res = mod.evaluate_conditional_request(
        "PATCH",
        headers={"If-Unmodified-Since": "Mon, 01 Jan 2020 00:00:00 GMT"},
        last_modified="Tue, 10 Mar 2026 12:00:00 GMT",
    )
    assert res["status"] == 412


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("compare_etags", {"etag_a": "unquoted", "etag_b": '"x"'})["ok"] is False
    assert mod.handle_tool("batch_evaluate_conditionals", {"cases": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": "demo"})
    assert mod.main(["--tool", "generate_etag", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["etag"].startswith('"')
