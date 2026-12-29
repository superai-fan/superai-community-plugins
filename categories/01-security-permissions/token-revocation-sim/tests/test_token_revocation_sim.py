"""Tests for token-revocation-sim plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-token-revocation-sim"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/token-revocation-sim"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_size_bloom_revocation_math():
    res = handle_tool("size_bloom_revocation", {"revoked_count": 10000, "target_fpr": 0.001})
    assert res["ok"] is True
    d = res["result"]
    assert d["bit_size"] > 140000
    assert d["hash_count"] in (9, 10, 11)
    assert d["estimated_fpr"] <= 0.002


def test_model_jti_denylist_estimates():
    res = handle_tool("model_jti_denylist", {"revocations_per_hour": 3600, "access_ttl_sec": 600, "store_latency_ms": 2.0})
    assert res["ok"] is True
    d = res["result"]
    assert d["steady_state_entries"] == 600
    assert d["false_positive_rate"] == 0.0
    assert d["lookup_p95_ms"] == 3.6


def test_model_short_ttl_rotation_estimates():
    res = handle_tool("model_short_ttl_rotation", {"active_tokens": 12000, "access_ttl_sec": 60, "rotation_grace_sec": 10})
    assert res["ok"] is True
    d = res["result"]
    assert d["refreshes_per_sec"] == 200.0
    assert d["exposure_window_sec"] == 70.0
    assert d["reuse_detection"] is True


def test_compare_strategies_ranking():
    res = handle_tool(
        "compare_strategies",
        {
            "rps": 5000,
            "active_tokens": 200000,
            "revocations_per_hour": 1200,
            "max_exposure_sec": 30,
            "max_latency_ms": 5,
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert len(d["ranking"]) == 3
    assert d["recommended"] == d["ranking"][0]["strategy"]
    assert d["recommended"] in ("jti_denylist", "bloom_filter", "short_ttl_rotation")


def test_simulate_bloom_probe_zero_false_negatives():
    revoked = [f"jti-rev-{i}" for i in range(40)]
    probes = ["jti-rev-0", "jti-rev-19", "jti-rev-39", "jti-clean-1", "jti-clean-2"]
    res = handle_tool("simulate_bloom_probe", {"revoked_jtis": revoked, "probe_jtis": probes})
    assert res["ok"] is True
    d = res["result"]
    assert d["true_positives"] == 3
    assert d["false_negatives"] == 0
    assert d["observed_fpr"] <= 0.5


def test_simulate_bloom_probe_forced_collision():
    res = handle_tool(
        "simulate_bloom_probe",
        {"revoked_jtis": ["a", "b", "c", "d"], "probe_jtis": ["a", "x"], "bit_size": 8, "hash_count": 3},
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["true_positives"] == 1
    assert d["false_negatives"] == 0


def test_error_handling_and_cli(capsys):
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("size_bloom_revocation", {"revoked_count": 0})["ok"] is False
    assert handle_tool("size_bloom_revocation", {"revoked_count": 100, "target_fpr": 1.0})["ok"] is False
    assert handle_tool("simulate_bloom_probe", {"revoked_jtis": [], "probe_jtis": ["a"]})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "size_bloom_revocation", "--args", "invalid"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "size_bloom_revocation", "--args", '{"revoked_count":5000}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["revoked_count"] == 5000
