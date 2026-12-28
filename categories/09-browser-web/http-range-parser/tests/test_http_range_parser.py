"""Tests for http-range-parser plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import http_range_parser as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-http-range-parser"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_range_header_variants() -> None:
    res = mod.parse_range_header("Range: bytes=0-99, 200-, -50")
    assert res["valid"] is True
    assert res["range_count"] == 3
    assert res["ranges"][0]["kind"] == "bounded"
    assert res["ranges"][1]["kind"] == "open_ended"
    assert res["ranges"][2]["kind"] == "suffix"


def test_parse_content_range() -> None:
    ok = mod.parse_content_range("bytes 0-99/1000")
    assert ok["valid"] is True
    assert ok["length"] == 100

    unsat = mod.parse_content_range("bytes */1000")
    assert unsat["valid"] is True
    assert unsat["unsatisfied"] is True

    bad = mod.parse_content_range("bytes 50-10/100")
    assert bad["valid"] is False


def test_evaluate_range_request_206_coalesce_and_416() -> None:
    single = mod.evaluate_range_request("bytes=0-49, 50-99", total_length=500, coalesce=True)
    assert single["status"] == 206
    assert single["multipart"] is False
    assert single["content_range"] == "bytes 0-99/500"

    multi = mod.evaluate_range_request("bytes=0-9, 20-29", total_length=100, coalesce=False)
    assert multi["status"] == 206
    assert multi["multipart"] is True
    assert multi["content_length"] == 20

    unsat = mod.evaluate_range_request("bytes=500-600", total_length=100)
    assert unsat["status"] == 416
    assert unsat["content_range"] == "bytes */100"


def test_check_if_range_and_fallback_200() -> None:
    assert mod.check_if_range('"v1"', etag='"v1"')["matches"] is True
    assert mod.check_if_range('W/"v1"', etag='W/"v1"')["matches"] is False

    fb = mod.evaluate_range_request("bytes=0-99", total_length=1000, if_range='"old"', etag='"new"')
    assert fb["status"] == 200


def test_plan_chunk_ranges() -> None:
    plan = mod.plan_chunk_ranges(total_length=250, chunk_size=100)
    assert plan["chunk_count"] == 3
    assert plan["chunks"][0]["range_header"] == "bytes=0-99"
    assert plan["chunks"][2]["range_header"] == "bytes=200-249"


def test_invalid_range_unit_returns_200() -> None:
    res = mod.evaluate_range_request("items=0-5", total_length=100)
    assert res["status"] == 200


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("plan_chunk_ranges", {"total_length": 100, "chunk_size": 0})["ok"] is False
    assert mod.handle_tool("parse_range_header", {"header": ""})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"range_header": "bytes=0-9", "total_length": 100})
    assert mod.main(["--tool", "evaluate_range_request", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["status"] == 206
