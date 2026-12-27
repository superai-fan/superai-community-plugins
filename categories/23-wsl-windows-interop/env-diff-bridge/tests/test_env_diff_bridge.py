"""Unit tests for env-diff-bridge."""

from __future__ import annotations

import json
import pytest

from src.env_diff_bridge import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_required_keys,
    detect_case_collisions,
    diff_env_snapshots,
    handle_tool_call,
    main,
    render_diff_report,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-env-diff-bridge"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_env_snapshots",
        "detect_case_collisions",
        "check_required_keys",
        "render_diff_report",
    }


def test_diff_env_snapshots_classifies_and_redacts() -> None:
    host = {"APP_MODE": "dev", "HOST_ONLY": "1", "API_TOKEN": "demo_a", "SKIP_ME": "x"}
    wsl = {"APP_MODE": "prod", "WSL_ONLY": "2", "API_TOKEN": "demo_b", "SKIP_ME": "y"}
    res = diff_env_snapshots(host, wsl, ignore_keys=["SKIP_ME"], redact_sensitive=True)
    assert res["in_sync"] is False
    assert res["host_only_count"] == 1
    assert res["wsl_only_count"] == 1
    assert res["drifted_count"] == 2
    assert res["redacted_key_count"] == 1
    token_row = next(d for d in res["drifted"] if d["key"] == "API_TOKEN")
    assert token_row["host_value"] == "[REDACTED]"
    assert token_row["wsl_value"] == "[REDACTED]"


def test_diff_env_snapshots_in_sync() -> None:
    env = {"APP_MODE": "dev", "LOG_LEVEL": "info"}
    res = diff_env_snapshots(env, dict(env))
    assert res["in_sync"] is True
    assert res["parity_pct"] == 100.0


def test_detect_case_collisions() -> None:
    res = detect_case_collisions({"Path": "/a", "PATH": "/b", "HOME_DIR": "/srv"})
    assert res["clean"] is False
    assert res["collision_count"] == 1
    assert res["collisions"][0]["folded_key"] == "path"


def test_check_required_keys() -> None:
    res = check_required_keys(
        host_env={"APP_MODE": "dev", "PORT": ""},
        wsl_env={"PORT": "8000"},
        required_keys=["APP_MODE", "PORT"],
    )
    assert res["compliant"] is False
    assert res["missing_in_host"] == ["PORT"]
    assert res["missing_in_wsl"] == ["APP_MODE"]


def test_render_diff_report_markdown_and_json() -> None:
    md = render_diff_report({"A": "1", "API_TOKEN": "val1"}, {"A": "2", "API_TOKEN": "val2"}, output_format="markdown")
    assert "| Key | Status | Host | WSL |" in md["rendered"]
    assert "val1" not in md["rendered"]
    assert "[REDACTED]" in md["rendered"]

    js = render_diff_report({"A": "1"}, {"A": "1"}, output_format="json")
    assert json.loads(js["rendered"])["in_sync"] is True


def test_render_diff_report_invalid_format() -> None:
    with pytest.raises(ValueError):
        render_diff_report({}, {}, output_format="yaml")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("detect_case_collisions", {"env": {"A": "1"}})
    assert res["clean"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
