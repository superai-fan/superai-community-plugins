"""Tests for catalog-mirror-qa."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

PRIMARY = {
    "plug-a@1.0.0": {"sha256": "aaa111", "bytes": 1000},
    "plug-b@1.0.0": {"sha256": "bbb222", "bytes": 2500},
}

MIRRORS = [
    {"region": "us-east", "lag_seconds": 15, "artifacts": dict(PRIMARY)},
    {
        "region": "eu-west",
        "lag_seconds": 120,
        "artifacts": {
            "plug-a@1.0.0": {"sha256": "aaa111", "bytes": 1000},
            "plug-b@1.0.0": {"sha256": "bad999", "bytes": 2500},
            "plug-old@0.9.0": {"sha256": "ccc333", "bytes": 500},
        },
    },
    {
        "region": "ap-south",
        "lag_seconds": 600,
        "artifacts": {"plug-a@1.0.0": {"sha256": "aaa111", "bytes": 1000}},
    },
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-mirror-qa"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_compare_mirror_digests() -> None:
    res = handle_tool("compare_mirror_digests", {"primary": PRIMARY, "mirrors": MIRRORS})
    assert res["ok"] is True
    assert res["result"]["summary"]["consistent_count"] == 1
    assert res["result"]["summary"]["drifted_count"] == 2
    by_reg = {m["region"]: m for m in res["result"]["mirrors"]}
    assert by_reg["eu-west"]["extra"] == ["plug-old@0.9.0"]
    assert len(by_reg["eu-west"]["mismatched"]) == 1
    assert by_reg["ap-south"]["missing"] == ["plug-b@1.0.0"]


def test_audit_mirror_lag() -> None:
    res = handle_tool("audit_mirror_lag", {"mirrors": MIRRORS, "warn_lag_seconds": 60, "max_lag_seconds": 300})
    assert res["ok"] is True
    assert res["result"]["summary"]["status_counts"] == {"synced": 1, "lagging": 1, "stale": 1}


def test_check_failover_readiness() -> None:
    res = handle_tool(
        "check_failover_readiness",
        {"primary": PRIMARY, "mirrors": MIRRORS, "max_lag_seconds": 300, "min_ready_mirrors": 2},
    )
    assert res["ok"] is True
    assert res["result"]["ready_regions"] == ["us-east"]
    assert res["result"]["quorum_met"] is False


def test_plan_resync_batch() -> None:
    res = handle_tool("plan_resync_batch", {"primary": PRIMARY, "mirrors": MIRRORS})
    assert res["ok"] is True
    assert res["result"]["summary"]["total_tasks"] == 3
    assert res["result"]["summary"]["total_transfer_bytes"] == 5000


def test_render_mirror_qa_report() -> None:
    res = handle_tool(
        "render_mirror_qa_report",
        {"primary": PRIMARY, "mirrors": MIRRORS, "title": "Wave 23 Mirror QA"},
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Wave 23 Mirror QA" in md
    assert "AT_RISK" in md
    assert "`eu-west`" in md


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("compare_mirror_digests", {"primary": "bad", "mirrors": []})["ok"] is False
    assert handle_tool("audit_mirror_lag", {"mirrors": [{"lag_seconds": 1}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "audit_mirror_lag", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "audit_mirror_lag", "--args", json.dumps({"mirrors": MIRRORS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["summary"]["mirror_count"] == 3
