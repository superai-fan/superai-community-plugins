"""Tests for har-perf-inspector plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import har_perf_inspector as mod


def _sample_har() -> dict:
    return {
        "log": {
            "version": "1.2",
            "creator": {"name": "offline-test", "version": "1.0"},
            "pages": [
                {
                    "id": "page_1",
                    "pageTimings": {"onContentLoad": 500, "onLoad": 1200},
                }
            ],
            "entries": [
                {
                    "startedDateTime": "2026-01-01T00:00:00.000Z",
                    "time": 320,
                    "_priority": "VeryHigh",
                    "request": {"method": "GET", "url": "https://example.com/"},
                    "response": {
                        "status": 200,
                        "headersSize": 300,
                        "bodySize": 12000,
                        "headers": [
                            {"name": "Content-Type", "value": "text/html; charset=utf-8"},
                            {"name": "Content-Encoding", "value": "gzip"},
                        ],
                        "content": {"size": 45000, "mimeType": "text/html; charset=utf-8"},
                    },
                    "timings": {"blocked": 5, "dns": 15, "connect": 30, "ssl": 20, "send": 2, "wait": 240, "receive": 28},
                },
                {
                    "startedDateTime": "2026-01-01T00:00:00.120Z",
                    "time": 850,
                    "_priority": "High",
                    "request": {"method": "GET", "url": "https://cdn.example.com/app.js"},
                    "response": {
                        "status": 200,
                        "headersSize": 250,
                        "bodySize": 310000,
                        "headers": [
                            {"name": "Content-Type", "value": "application/javascript"},
                        ],
                        "content": {"size": 310000, "mimeType": "application/javascript"},
                    },
                    "timings": {"blocked": 10, "dns": 20, "connect": 40, "ssl": 25, "send": 5, "wait": 650, "receive": 125},
                },
                {
                    "startedDateTime": "2026-01-01T00:00:00.200Z",
                    "time": 120,
                    "request": {"method": "GET", "url": "https://api.example.com/v1/items"},
                    "response": {
                        "status": 200,
                        "headersSize": 200,
                        "bodySize": 4000,
                        "headers": [
                            {"name": "Content-Type", "value": "application/json"},
                            {"name": "Content-Encoding", "value": "br"},
                        ],
                        "content": {"size": 12000, "mimeType": "application/json"},
                    },
                    "timings": {"blocked": -1, "dns": -1, "connect": -1, "ssl": -1, "send": 1, "wait": 100, "receive": 19},
                },
                {
                    "startedDateTime": "2026-01-01T00:00:00.250Z",
                    "time": 110,
                    "request": {"method": "GET", "url": "https://api.example.com/v1/items"},
                    "response": {
                        "status": 200,
                        "headersSize": 200,
                        "bodySize": 4000,
                        "headers": [{"name": "Content-Type", "value": "application/json"}],
                        "content": {"size": 12000, "mimeType": "application/json"},
                    },
                    "timings": {"blocked": 2, "dns": 0, "connect": 0, "ssl": 0, "send": 1, "wait": 95, "receive": 12},
                },
                {
                    "startedDateTime": "2026-01-01T00:00:00.400Z",
                    "time": 60,
                    "request": {"method": "GET", "url": "https://example.com/old"},
                    "response": {
                        "status": 301,
                        "redirectURL": "https://example.com/new",
                        "headersSize": 180,
                        "bodySize": 0,
                        "headers": [{"name": "Content-Type", "value": "text/plain"}],
                        "content": {"size": 0, "mimeType": "text/plain"},
                    },
                    "timings": {"blocked": 0, "dns": 0, "connect": 0, "ssl": 0, "send": 1, "wait": 55, "receive": 4},
                },
                {
                    "startedDateTime": "2026-01-01T00:00:00.550Z",
                    "time": 90,
                    "request": {"method": "GET", "url": "https://example.com/missing.png"},
                    "response": {
                        "status": 404,
                        "headersSize": 150,
                        "bodySize": 200,
                        "headers": [{"name": "Content-Type", "value": "image/png"}],
                        "content": {"size": 200, "mimeType": "image/png"},
                    },
                    "timings": {"blocked": 0, "dns": 0, "connect": 0, "ssl": 0, "send": 1, "wait": 80, "receive": 9},
                },
            ],
        }
    }


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-har-perf-inspector"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_har_summary_breakdown_and_timings() -> None:
    res = mod.parse_har_summary(_sample_har())
    assert res["entry_count"] == 6
    assert res["unique_hosts"] == 3
    assert res["status_classes"] == {"2xx": 4, "3xx": 1, "4xx": 1}
    assert res["error_count"] == 1
    assert res["page_timings"]["on_content_load_ms"] == 500.0
    categories = {item["category"]: item for item in res["mime_breakdown"]}
    assert categories["script"]["transfer_bytes"] == 310250
    assert categories["xhr_fetch"]["count"] == 2
    assert res["ttfb_ms"]["max"] == 650.0


def test_parse_har_summary_accepts_json_string() -> None:
    raw = json.dumps(_sample_har())
    res = mod.parse_har_summary(raw)
    assert res["entry_count"] == 6
    assert res["har_version"] == "1.2"


def test_build_waterfall_offsets_and_sorting() -> None:
    wf = mod.build_waterfall(_sample_har(), sort_by="start")
    assert wf["total_entries"] == 6
    assert wf["waterfall"][0]["start_ms"] == 0.0
    assert wf["waterfall"][1]["start_ms"] == 120.0
    assert wf["critical_path_end"]["url"] == "https://cdn.example.com/app.js"
    assert wf["total_span_ms"] == 970.0

    by_dur = mod.build_waterfall(_sample_har(), sort_by="duration", min_duration_ms=200, limit=2)
    assert len(by_dur["waterfall"]) == 2
    assert by_dur["waterfall"][0]["duration_ms"] == 850.0


def test_audit_har_performance_detects_all_issues() -> None:
    audit = mod.audit_har_performance(_sample_har())
    counts = audit["finding_counts"]
    assert counts["slow_ttfb"] == 1
    assert counts["large_payloads"] == 1
    assert counts["duplicate_requests"] == 1
    assert counts["uncached_assets"] == 1
    assert counts["uncompressed_assets"] == 2
    assert counts["render_blocking"] == 1
    assert counts["redirects"] == 1
    assert counts["errors"] == 1
    assert audit["score"] < 75
    assert len(audit["recommendations"]) >= 5


def test_audit_har_performance_clean_capture() -> None:
    clean = {
        "log": {
            "version": "1.2",
            "entries": [
                {
                    "startedDateTime": "2026-01-01T00:00:00.000Z",
                    "time": 80,
                    "request": {"method": "GET", "url": "https://cdn.example.com/logo.png"},
                    "response": {
                        "status": 200,
                        "headersSize": 100,
                        "bodySize": 5000,
                        "headers": [
                            {"name": "Content-Type", "value": "image/png"},
                            {"name": "Cache-Control", "value": "public, max-age=86400, immutable"},
                        ],
                        "content": {"size": 5000, "mimeType": "image/png"},
                    },
                    "timings": {"wait": 40, "receive": 40},
                }
            ],
        }
    }
    audit = mod.audit_har_performance(clean)
    assert audit["score"] == 100
    assert audit["grade"] == "A"
    assert audit["recommendations"] == []


def test_find_slowest_requests_metrics() -> None:
    by_ttfb = mod.find_slowest_requests(_sample_har(), metric="ttfb", limit=2)
    assert by_ttfb["top_requests"][0]["url"] == "https://cdn.example.com/app.js"
    assert by_ttfb["top_requests"][0]["ttfb_ms"] == 650.0

    by_size = mod.find_slowest_requests(_sample_har(), metric="body_bytes", limit=2)
    assert by_size["top_requests"][0]["body_bytes"] == 310000


def test_diff_har_captures_detects_regression_and_improvement() -> None:
    base = {
        "log": {
            "version": "1.2",
            "entries": [
                {
                    "startedDateTime": "2026-01-01T00:00:00.000Z",
                    "time": 100,
                    "request": {"method": "GET", "url": "https://example.com/app.js"},
                    "response": {"status": 200, "bodySize": 10000, "content": {"size": 10000, "mimeType": "application/javascript"}},
                    "timings": {"wait": 50, "receive": 50},
                }
            ],
        }
    }
    worse = {
        "log": {
            "version": "1.2",
            "entries": [
                {
                    "startedDateTime": "2026-01-01T00:00:00.000Z",
                    "time": 250,
                    "request": {"method": "GET", "url": "https://example.com/app.js"},
                    "response": {"status": 200, "bodySize": 25000, "content": {"size": 25000, "mimeType": "application/javascript"}},
                    "timings": {"wait": 150, "receive": 100},
                },
                {
                    "startedDateTime": "2026-01-01T00:00:00.100Z",
                    "time": 40,
                    "request": {"method": "GET", "url": "https://example.com/new.css"},
                    "response": {"status": 200, "bodySize": 1000, "content": {"size": 1000, "mimeType": "text/css"}},
                    "timings": {"wait": 20, "receive": 20},
                },
            ],
        }
    }
    diff = mod.diff_har_captures(base, worse)
    assert diff["verdict"] == "regressed"
    assert diff["summary_deltas"]["entry_count_delta"] == 1
    assert diff["added_urls"] == ["https://example.com/new.css"]
    assert len(diff["regressed_urls"]) == 1

    better = mod.diff_har_captures(worse, base)
    assert better["verdict"] == "improved"
    assert len(better["improved_urls"]) == 1


def test_empty_har_edge_case() -> None:
    empty = {"log": {"version": "1.2", "entries": []}}
    summary = mod.parse_har_summary(empty)
    assert summary["entry_count"] == 0
    assert summary["total_transfer_bytes"] == 0
    wf = mod.build_waterfall(empty)
    assert wf["waterfall"] == []
    assert wf["critical_path_end"] is None


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_har_summary", {"har": "{bad"})["ok"] is False
    assert mod.handle_tool("parse_har_summary", {"har": {"no_log": True}})["ok"] is False
    assert mod.handle_tool("build_waterfall", {"har": {"log": {"entries": []}}, "sort_by": "bad"})["ok"] is False
    assert mod.handle_tool("find_slowest_requests", {"har": {"log": {"entries": []}}, "limit": 0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    payload = json.dumps({"har": {"log": {"version": "1.2", "entries": []}}})
    assert mod.main(["--tool", "parse_har_summary", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "parse_har_summary"
    assert out["result"]["entry_count"] == 0
