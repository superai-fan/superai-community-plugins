"""Tests for superai-http-accept-negot."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-http-accept-negot"
    assert manifest["slug"] == "http-accept-negot"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_accept_list_weights_and_warnings() -> None:
    resp = handle_tool("parse_accept_list", {"header": "text/html;q=0.5, application/json;q=0.9, text/plain;q=1.5"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["count"] == 3
    assert res["items"][0]["value"] == "text/plain"
    assert len(res["warnings"]) == 1


def test_negotiate_media_type_specificity() -> None:
    resp = handle_tool(
        "negotiate_media_type",
        {
            "header": "text/*;q=0.8, text/html;q=0, application/json;q=0.7, */*;q=0.1",
            "offered": ["text/html", "text/plain", "application/xml"],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["status_code"] == 200
    assert res["selected"] == "text/plain"
    by_off = {r["offered"]: r for r in res["rankings"]}
    assert by_off["text/html"]["accepted"] is False


def test_negotiate_media_type_406() -> None:
    resp = handle_tool(
        "negotiate_media_type",
        {"header": "application/json", "offered": ["text/csv", "text/plain"]},
    )
    assert resp["ok"] is True
    assert resp["result"]["status_code"] == 406
    assert resp["result"]["selected"] is None


def test_negotiate_language_prefix_fallback() -> None:
    resp = handle_tool(
        "negotiate_language",
        {"header": "zh-CN, en-US;q=0.8, fr;q=0.5", "offered": ["en", "zh"]},
    )
    assert resp["ok"] is True
    assert resp["result"]["selected"] == "zh"


def test_negotiate_encoding_excludes_q0_and_implicit_identity() -> None:
    resp = handle_tool(
        "negotiate_encoding",
        {"header": "br;q=0, gzip;q=0.8", "offered": ["br", "gzip", "identity"]},
    )
    assert resp["ok"] is True
    assert resp["result"]["selected"] == "gzip"

    id_only = handle_tool("negotiate_encoding", {"header": "zstd", "offered": ["identity"]})
    assert id_only["ok"] is True
    assert id_only["result"]["selected"] == "identity"


def test_negotiate_all_combined_200_and_406() -> None:
    ok = handle_tool(
        "negotiate_all",
        {
            "accept": "application/json, text/plain;q=0.5",
            "accept_language": "zh-CN, en;q=0.7",
            "accept_encoding": "br, gzip;q=0.8",
            "offered_media": ["application/json"],
            "offered_languages": ["zh", "en"],
            "offered_encodings": ["gzip", "br"],
        },
    )
    assert ok["ok"] is True
    assert ok["result"]["status_code"] == 200
    assert ok["result"]["selected"] == {"media_type": "application/json", "language": "zh", "encoding": "br"}

    fail = handle_tool(
        "negotiate_all",
        {"accept": "image/avif", "offered_media": ["image/jpeg"]},
    )
    assert fail["result"]["status_code"] == 406
    assert fail["result"]["failed_axes"] == ["Accept"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("parse_accept_list", {"header": 123})["ok"] is False
    assert handle_tool("negotiate_media_type", {"header": "*/*", "offered": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "negotiate_encoding", "--args", json.dumps({"header": "gzip", "offered": ["gzip"]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "negotiate_encoding", "--args", "{bad"]) == 1
