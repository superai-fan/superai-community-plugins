"""Tests for rate-shaper-token plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rate_shaper_token as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rate-shaper-token"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_simulate_token_bucket_burst_and_drop() -> None:
    res = mod.simulate_token_bucket([0, 10, 20, 30, 500], rate_per_sec=2, burst=2)
    assert res["allowed_count"] == 3
    assert res["dropped_count"] == 2


def test_simulate_leaky_bucket_smoothing() -> None:
    res = mod.simulate_leaky_bucket([0, 10, 20, 30, 40], rate_per_sec=5, capacity=3)
    assert res["allowed_count"] == 4
    assert res["delayed_count"] == 3
    assert res["dropped_count"] == 1
    assert res["egress_cv"] == 0.0


def test_simulate_gcra_conformance() -> None:
    res = mod.simulate_gcra([0, 50, 100, 400], emission_interval_ms=200, dvt_ms=100)
    assert res["allowed_count"] == 3
    assert res["dropped_count"] == 1


def test_compare_shapers() -> None:
    cmp_res = mod.compare_shapers([0, 10, 20, 30, 40, 500], rate_per_sec=5, burst=2)
    assert len(cmp_res["results"]) == 3
    assert cmp_res["smoothest_algorithm"] in ("token_bucket", "leaky_bucket", "gcra")


def test_audit_shaper_config() -> None:
    bad = mod.audit_shaper_config({"algorithm": "leaky_bucket", "rate_per_sec": 1, "burst": 50})
    assert bad["verdict"] == "warn"
    assert bad["score"] == 76

    fail = mod.audit_shaper_config({"algorithm": "token_bucket", "rate_per_sec": 0, "burst": 0})
    assert fail["verdict"] == "fail"

    good = mod.audit_shaper_config({"algorithm": "token_bucket", "rate_per_sec": 10, "burst": 20})
    assert good["verdict"] == "pass"


def test_invalid_inputs_rejected() -> None:
    assert mod.handle_tool("simulate_token_bucket", {"arrivals_ms": [], "rate_per_sec": 1, "burst": 1})["ok"] is False
    assert mod.handle_tool("simulate_gcra", {"arrivals_ms": [0], "emission_interval_ms": 0})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"arrivals_ms": [0, 50, 100], "rate_per_sec": 10, "burst": 2})
    assert mod.main(["--tool", "compare_shapers", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "simulate_gcra", "--args", "{bad"]) == 2
