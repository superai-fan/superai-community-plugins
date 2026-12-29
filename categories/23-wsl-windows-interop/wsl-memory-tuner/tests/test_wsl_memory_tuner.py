"""Unit tests for wsl-memory-tuner."""

from __future__ import annotations

import json
import pytest

from src.wsl_memory_tuner import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_wslconfig,
    check_oom_headroom,
    handle_tool_call,
    main,
    recommend_wslconfig,
    render_wslconfig,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-memory-tuner"
    assert {t["name"] for t in TOOL_SPEC} == {
        "recommend_wslconfig",
        "audit_wslconfig",
        "check_oom_headroom",
        "render_wslconfig",
    }


def test_recommend_wslconfig_profiles() -> None:
    gen = recommend_wslconfig(32, 16, profile="general")
    comp = recommend_wslconfig(32, 16, profile="compile")
    assert comp["recommended_memory_gb"] >= gen["recommended_memory_gb"]
    assert comp["recommended_processors"] >= gen["recommended_processors"]
    assert comp["host_ram_headroom_gb"] >= 6.0


def test_recommend_wslconfig_low_ram_note() -> None:
    res = recommend_wslconfig(8, 4, profile="ml_dev")
    assert res["recommended_memory_gb"] >= 1
    assert any("Low host RAM" in n for n in res["notes"])


def test_audit_wslconfig_clean() -> None:
    cfg = "[wsl2]\nmemory=16GB\nprocessors=10\nswap=4GB\nnetworkingMode=mirrored\n"
    res = audit_wslconfig(cfg, host_ram_gb=32, host_cpus=16)
    assert res["valid"] is True
    assert res["config_score"] == 100


def test_audit_wslconfig_detects_errors() -> None:
    cfg = (
        "orphan=1\r\n"
        "[wsl2]\r\n"
        "memory=32GB\r\n"
        "processors=24\r\n"
        "swap=badsize\r\n"
        "unknownFlag=true\r\n"
        "[experimental]\r\n"
        "autoMemoryReclaim=aggressive\r\n"
    )
    res = audit_wslconfig(cfg, host_ram_gb=32, host_cpus=16)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "CRLF_LINE_ENDINGS" in codes
    assert "MALFORMED_INI_LINE" in codes
    assert "MEMORY_EXCEEDS_HOST" in codes
    assert "PROCESSORS_EXCEED_HOST" in codes
    assert "INVALID_SWAP_SIZE" in codes
    assert "UNKNOWN_WSL2_KEY" in codes
    assert "INVALID_RECLAIM_MODE" in codes


def test_check_oom_headroom_states() -> None:
    ok = check_oom_headroom(16, [{"name": "api", "peak_gb": 4}, {"name": "db", "peak_gb": 3}], swap_gb=4)
    assert ok["status"] == "healthy"
    assert ok["ram_headroom_gb"] == 9.0

    swap_p = check_oom_headroom(8, [{"name": "build", "peak_gb": 10}], swap_gb=4)
    assert swap_p["status"] == "swap_pressure"

    oom = check_oom_headroom(8, [{"name": "train", "peak_gb": 15}], swap_gb=4)
    assert oom["status"] == "oom_likely"


def test_render_wslconfig_valid() -> None:
    res = render_wslconfig(memory_gb=12, swap_gb=4, processors=8)
    assert res["audit"]["valid"] is True
    assert "memory=12GB" in res["content"]
    assert "autoMemoryReclaim=gradual" in res["content"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_wslconfig", {"host_ram_gb": 16, "host_cpus": 8})
    assert res["recommended_memory_gb"] >= 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        recommend_wslconfig(16, 8, profile="invalid")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
