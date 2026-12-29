"""Tests for superai-wavelet-haar-kit."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-wavelet-haar-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/wavelet-haar-kit")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_dwt_1d_haar_roundtrip() -> None:
    sig = [4, 6, 10, 12, 8, 6, 5, 5]
    res = handle_tool("dwt_1d", {"signal": sig, "wavelet": "haar", "levels": 2})
    assert res["ok"] is True
    assert res["result"]["roundtrip_rmse"] < 1e-10
    assert res["result"]["approx_energy_ratio"] > 0.89


def test_dwt_1d_db4_roundtrip() -> None:
    sig = [1.0, 2.5, 3.0, 4.2, 2.1, 0.5, -1.0, 0.2]
    res = handle_tool("dwt_1d", {"signal": sig, "wavelet": "db4", "levels": 1})
    assert res["ok"] is True
    assert res["result"]["roundtrip_rmse"] < 1e-10


def test_dwt_2d_haar_constant_image() -> None:
    mat = [[3, 3, 3, 3], [3, 3, 3, 3], [3, 3, 3, 3], [3, 3, 3, 3]]
    res = handle_tool("dwt_2d_haar", {"matrix": mat})
    assert res["ok"] is True
    data = res["result"]
    assert data["ll_energy_ratio"] == pytest.approx(1.0)
    assert data["roundtrip_rmse"] < 1e-10
    assert all(v == pytest.approx(0.0) for row in data["HH"] for v in row)


def test_denoise_1d_soft_and_hard() -> None:
    sig = [5.0, 5.1, 4.9, 5.0, 5.05, 4.95, 5.02, 4.98]
    soft = handle_tool("denoise_1d", {"signal": sig, "wavelet": "haar", "levels": 2, "mode": "soft", "threshold": 0.5})
    hard = handle_tool("denoise_1d", {"signal": sig, "wavelet": "haar", "levels": 2, "mode": "hard", "threshold": 0.5})
    assert soft["ok"] and hard["ok"]
    assert soft["result"]["sparsity_ratio"] == pytest.approx(1.0)
    assert all(abs(v - 5.0) < 0.05 for v in soft["result"]["output"])


def test_energy_compaction_monotonic() -> None:
    sig = [10, 10, 10, 10, 2, 2, 2, 2]
    res = handle_tool("energy_compaction", {"signal": sig, "wavelet": "haar", "levels": 2})
    assert res["ok"] is True
    vals = [c["energy_retained"] for c in res["result"]["curve"]]
    assert all(vals[i] <= vals[i + 1] + 1e-9 for i in range(len(vals) - 1))
    assert vals[-1] == pytest.approx(1.0)


def test_denoise_auto_visushrink() -> None:
    sig = [1.0, 1.2, 0.8, 1.1, 5.0, 5.2, 4.8, 5.1]
    res = handle_tool("denoise_1d", {"signal": sig, "wavelet": "haar", "levels": 2})
    assert res["ok"] is True
    assert res["result"]["threshold"] >= 0.0


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("dwt_1d", {"signal": [1, 2, 3], "wavelet": "haar"})["ok"] is False
    assert handle_tool("dwt_2d_haar", {"matrix": [[1, 2, 3], [4, 5, 6]]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "dwt_1d", "--args", '{"signal":[1,1,1,1],"wavelet":"haar"}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["roundtrip_rmse"] < 1e-10
    assert main(["--tool", "dwt_1d", "--args", "{bad"]) == 1
