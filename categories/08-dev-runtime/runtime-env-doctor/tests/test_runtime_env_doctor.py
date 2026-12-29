"""Unit tests for runtime-env-doctor."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import runtime_env_doctor as mod  # noqa: E402


def test_parse_version_tuple_variants() -> None:
    assert mod.parse_version_tuple("3.12.4") == (3, 12, 4)
    assert mod.parse_version_tuple("v20.11.1") == (20, 11, 1)
    assert mod.parse_version_tuple("git version 2.45.0") == (2, 45, 0)
    assert mod.parse_version_tuple("not-a-version") is None


def test_diagnose_healthy_snapshot() -> None:
    resp = mod.handle_tool(
        "diagnose_runtime_snapshot",
        {
            "runtimes": {
                "python": "3.12.5",
                "node": "v22.2.0",
                "git": "2.45.1",
                "pytest": "8.2.0",
            },
            "required_tools": ["python", "node"],
        },
    )
    assert resp["ok"] is True
    result = resp["result"]
    assert result["overall_status"] == "healthy"
    assert result["health_score"] == 100
    assert result["issue_count"] == 0


def test_diagnose_flags_outdated_and_missing_mandatory() -> None:
    resp = mod.handle_tool(
        "diagnose_runtime_snapshot",
        {
            "runtimes": {"python": "3.8.10", "node": None},
            "required_tools": ["python", "node", "git"],
        },
    )
    assert resp["ok"] is True
    result = resp["result"]
    assert result["overall_status"] == "critical"
    statuses = {f["tool"]: f["status"] for f in result["findings"]}
    assert statuses["python"] == "incompatible"
    assert statuses["node"] == "missing"
    assert statuses["git"] == "missing"


def test_diagnose_custom_requirements() -> None:
    resp = mod.handle_tool(
        "diagnose_runtime_snapshot",
        {
            "runtimes": {"python": "3.11.9", "custom-tool": "1.2.0"},
            "requirements": {"python": ">=3.12", "custom-tool": ">=1.0,<2.0"},
        },
    )
    assert resp["ok"] is True
    statuses = {f["tool"]: f["status"] for f in resp["result"]["findings"]}
    assert statuses["python"] == "incompatible"
    assert statuses["custom-tool"] == "ok"


def test_analyze_path_order() -> None:
    path_str = "/usr/local/bin::/usr/bin:./rel:/usr/local/bin:/opt/stale"
    resp = mod.handle_tool(
        "analyze_path_order",
        {
            "path_value": path_str,
            "expected_entries": ["/opt/node/bin"],
            "existing_entries": ["/usr/local/bin", "/usr/bin", "./rel"],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert len(res["duplicates"]) == 1
    assert res["empty_indices"] == [1]
    assert res["relative_entries"] == ["./rel"]
    assert res["missing_expected"] == ["/opt/node/bin"]
    assert res["non_existent"] == ["/opt/stale"]
    assert res["normalized_entries"] == ["/usr/local/bin", "/usr/bin", "./rel", "/opt/stale"]


def test_check_encoding_locale() -> None:
    good = mod.handle_tool(
        "check_encoding_locale",
        {"snapshot": {"encoding": "utf-8", "stdout_encoding": "UTF-8", "locale": "C.UTF-8", "tz": "UTC"}},
    )
    assert good["ok"] is True
    assert good["result"]["utf8_ready"] is True

    bad = mod.handle_tool(
        "check_encoding_locale",
        {"snapshot": {"encoding": "cp1252", "lang": "C", "tz": ""}},
    )
    assert bad["ok"] is True
    assert bad["result"]["utf8_ready"] is False
    assert bad["result"]["issue_count"] == 3


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("diagnose_runtime_snapshot", {})["ok"] is False
    assert mod.handle_tool("analyze_path_order", {"path_value": 123})["ok"] is False
    assert mod.handle_tool("diagnose_runtime_snapshot", {"runtimes": {"python": "3.12"}, "requirements": {"python": "bad"}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "check_encoding_locale", "--args", '{"snapshot":{"encoding":"utf-8"}}']) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["result"]["utf8_ready"] is True


def test_manifest_schema_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "runtime-env-doctor"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
