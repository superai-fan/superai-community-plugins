"""Tests for docker-layer-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import docker_layer_diff as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

MB = 1024 * 1024


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-docker-layer-diff"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_diff_layers_pinpoints_cache_bust() -> None:
    v1 = [
        {"digest": "sha256:a", "size_bytes": 50 * MB, "command": "base"},
        {"digest": "sha256:b", "size_bytes": 20 * MB, "command": "deps"},
        {"digest": "sha256:c", "size_bytes": 10 * MB, "command": "app"},
    ]
    v2 = [
        {"digest": "sha256:a", "size_bytes": 50 * MB, "command": "base"},
        {"digest": "sha256:b2", "size_bytes": 40 * MB, "command": "deps updated"},
        {"digest": "sha256:c2", "size_bytes": 10 * MB, "command": "app"},
    ]
    out = mod.handle_tool("diff_layers", {"v1": v1, "v2": v2})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    res = out["result"]
    assert res["shared_prefix_layers"] == 1
    assert res["first_cache_bust_index"] == 1
    assert res["repush_mb"] == 50.0
    assert res["size_delta_mb"] == 20.0


def test_find_bloat_hotspots_and_cues() -> None:
    layers = [
        {"digest": "sha256:1", "size_bytes": 60 * MB, "command": "RUN apt-get install -y gcc"},
        {"digest": "sha256:2", "size_bytes": 25 * MB, "command": "RUN pip install pandas"},
        {"digest": "sha256:3", "size_bytes": 5 * MB, "command": "COPY app/ /app/"},
    ]
    out = mod.handle_tool("find_bloat_hotspots", {"layers": layers, "top_n": 2})
    assert out["ok"] is True
    assert out["result"]["hotspots"][0]["cue"] == "uncleaned_apt_cache"
    assert out["result"]["hotspots"][1]["cue"] == "uncleaned_pip_cache"


def test_recommend_slimming_estimates_savings() -> None:
    layers = [
        {"digest": "sha256:1", "size_bytes": 100 * MB, "command": "RUN go build -o server"},
        {"digest": "sha256:2", "size_bytes": 30 * MB, "command": "COPY . /app"},
    ]
    out = mod.handle_tool("recommend_slimming", {"layers": layers})
    assert out["ok"] is True
    assert out["result"]["recommendation_count"] == 2
    assert out["result"]["estimated_total_saving_mb"] > 50


def test_summarize_manifest() -> None:
    layers = [
        {"digest": "sha256:1", "size_bytes": 80 * MB, "command": "base"},
        {"digest": "sha256:2", "size_bytes": 0, "command": "ENV X=1"},
        {"digest": "sha256:3", "size_bytes": 20 * MB, "command": "app"},
    ]
    out = mod.handle_tool("summarize_manifest", {"layers": layers})
    assert out["ok"] is True
    res = out["result"]
    assert res["layer_count"] == 3
    assert res["empty_layer_count"] == 1
    assert res["total_mb"] == 100.0
    assert res["largest_layer"]["share_pct"] == 80.0


def test_check_size_budget_pass_and_fail() -> None:
    base = [{"digest": "sha256:1", "size_bytes": 100 * MB, "command": "base"}]
    ok_c = [{"digest": "sha256:1", "size_bytes": 110 * MB, "command": "base"}]
    big_c = [{"digest": "sha256:1", "size_bytes": 150 * MB, "command": "base"}]
    assert mod.check_size_budget(ok_c, baseline=base, max_total_mb=200, max_growth_mb=20)["passed"] is True
    assert mod.check_size_budget(big_c, baseline=base, max_total_mb=120, max_growth_mb=20)["passed"] is False


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("summarize_manifest", {"layers": []})["ok"] is False
    assert mod.handle_tool("diff_layers", {"v1": "bad", "v2": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"layers": [{"digest": "sha256:1", "size_bytes": 10 * MB, "command": "base"}]})
    assert mod.main(["--tool", "summarize_manifest", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["total_mb"] == 10.0
