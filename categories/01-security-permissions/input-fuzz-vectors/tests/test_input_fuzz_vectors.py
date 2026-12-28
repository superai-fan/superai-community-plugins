"""Tests for input-fuzz-vectors plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import input_fuzz_vectors as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-input-fuzz-vectors"
    assert manifest["slug"] == "input-fuzz-vectors"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_generate_string_vectors_length_and_unicode() -> None:
    res = mod.generate_string_vectors(max_length=64, include_unicode=True)
    assert res["count"] >= 16
    ids = {v["id"] for v in res["vectors"]}
    assert {"STR-EMPTY", "STR-OVERLONG", "STR-OVERLONG-PLUS1", "UNI-ZW-MARK", "UNI-BIDI-CTRL"} <= ids
    over = next(v for v in res["vectors"] if v["id"] == "STR-OVERLONG-PLUS1")
    assert len(over["value"]) == 65

    filtered = mod.generate_string_vectors(categories=["unicode"])
    assert all(v["category"] == "unicode" for v in filtered["vectors"])


def test_generate_numeric_vectors_boundaries() -> None:
    res = mod.generate_numeric_vectors(include_strings=True, include_floats=True)
    ids = {v["id"] for v in res["vectors"]}
    assert {"NUM-ZERO", "NUM-NEG-ONE", "NUM-INT32-MAX", "NUM-INT64-MIN", "NUMSTR-NAN", "FLT-ZERO-NEG"} <= ids
    int32_max = next(v for v in res["vectors"] if v["id"] == "NUM-INT32-MAX")
    assert int32_max["value"] == 2147483647


def test_generate_json_vectors_parseable_and_malformed() -> None:
    res = mod.generate_json_vectors(max_depth=6, wide_keys=10)
    assert res["count"] == 12
    deep = next(v for v in res["vectors"] if v["id"] == "JSON-DEEP-OBJ")
    assert json.loads(deep["payload"]) is not None
    wide = next(v for v in res["vectors"] if v["id"] == "JSON-WIDE-OBJ")
    assert len(json.loads(wide["payload"])) == 10
    bad = next(v for v in res["vectors"] if v["id"] == "JSON-TRUNCATED")
    assert bad["expect"] == "reject_invalid_json"


def test_generate_datetime_email_vectors() -> None:
    res = mod.generate_datetime_email_vectors(domains=["example.org", "sandbox.test"])
    ids = {v["id"] for v in res["vectors"]}
    assert {"DATE-LEAP-VALID", "DATE-NONLEAP-INVALID", "DATE-DST-SPRING", "EMAIL-LONG-LOCAL", "URL-VALID-QUERY"} <= ids
    emails = [v["value"] for v in res["vectors"] if v["category"] == "email"]
    assert any("example.org" in e for e in emails)


def test_evaluate_resilience_report_pass_warn_fail() -> None:
    ok = mod.evaluate_resilience_report([
        {"id": "1", "category": "string", "status": "pass"},
        {"id": "2", "category": "numeric", "status": "handled"},
    ])
    assert ok["verdict"] == "pass"
    assert ok["grade"] == "A+"
    assert ok["pass_rate"] == 1.0

    warn = mod.evaluate_resilience_report([
        {"id": "1", "category": "string", "status": "pass"},
        {"id": "2", "category": "numeric", "status": "pass"},
        {"id": "3", "category": "email", "status": "handled"},
        {"id": "4", "category": "json", "status": "fail"},
    ])
    assert warn["verdict"] == "warn"
    assert warn["failing_ids"] == ["4"]

    crash = mod.evaluate_resilience_report([
        {"id": "1", "category": "json", "status": "crash"},
        {"id": "2", "category": "string", "status": "pass"},
    ])
    assert crash["verdict"] == "fail"
    assert crash["status_counts"]["crash"] == 1


def test_handle_tool_envelope() -> None:
    out = mod.handle_tool("generate_numeric_vectors", {"include_floats": False})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "generate_numeric_vectors"
    assert not any(v["category"] == "float" for v in out["result"]["vectors"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_string_vectors", {"max_length": 4})["ok"] is False
    assert mod.handle_tool("generate_json_vectors", {"max_depth": 500})["ok"] is False
    assert mod.handle_tool("evaluate_resilience_report", {"outcomes": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_datetime_email_vectors", "--args", "{}"]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] >= 15
    assert mod.main(["--tool", "generate_json_vectors", "--args", "{bad"]) == 2
