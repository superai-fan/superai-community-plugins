"""Tests for plugin-manifest-gen."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_LOCAL_SRC = '''"""Sample AST auditor tool."""
import ast
import hashlib

PLUGIN_ID = "superai-demo-audit"
TOOL_SPEC = [
    {"name": "audit_files", "description": "Inspect local source files."},
    {"name": "hash_tree", "description": "Compute directory digests."},
]

def handle_tool(name, args=None):
    return {"ok": True}

def main(argv=None):
    return 0
'''

SAMPLE_CLOUD_SRC = '''"""Pure computation planner."""
import math

PLUGIN_ID = "superai-demo-calc"
TOOL_SPEC = [
    {"name": "plan_budget", "description": "Plan capacity budget."},
    {"name": "score_risk", "description": "Score risk matrix."},
]

def handle_tool(name, args=None):
    return {"ok": True}

def main(argv=None):
    return 0
'''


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
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-manifest-gen"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_extract_plugin_ast_info() -> None:
    res = handle_tool("extract_plugin_ast_info", {"source": SAMPLE_LOCAL_SRC})
    assert res["ok"] is True
    info = res["result"]
    assert info["plugin_id"] == "superai-demo-audit"
    assert info["tool_count"] == 2
    assert info["has_handle_tool"] is True
    assert info["has_main"] is True
    assert "ast" in info["imports"]


def test_infer_execution_mode() -> None:
    local_res = handle_tool("infer_execution_mode", {"source": SAMPLE_LOCAL_SRC})
    assert local_res["result"]["execution_mode"] == "local_bridge"
    cloud_res = handle_tool("infer_execution_mode", {"source": SAMPLE_CLOUD_SRC})
    assert cloud_res["result"]["execution_mode"] == "cloud_mcp"
    skill_res = handle_tool("infer_execution_mode", {"source": SAMPLE_CLOUD_SRC, "has_skill_md": True})
    assert skill_res["result"]["execution_mode"] == "skill_md"


def test_scaffold_manifest_v2_is_valid() -> None:
    res = handle_tool(
        "scaffold_manifest_v2",
        {"source": SAMPLE_LOCAL_SRC, "slug": "demo-audit", "category": "插件市场与管理"},
    )
    assert res["ok"] is True
    assert res["result"]["validation"]["valid"] is True
    assert len(res["result"]["manifest"]) == 14
    assert res["result"]["manifest"]["id"] == "superai-demo-audit"


def test_validate_manifest_v2_catches_errors() -> None:
    bad = {
        "id": "wrong-id",
        "slug": "my-tool",
        "name_en": "My Tool",
        "name_zh": "工具",
        "version": "not-semver",
        "category": "插件市场与管理",
        "execution_mode": "local_bridge",
        "compat": ["superai"],
        "license": "Apache-2.0",
        "intent_tags": ["Dup", "dup", "tag3", "tag4", "tag5", "tag6"],
        "summary_en": "short",
        "summary_zh": "短",
        "homepage": "https://example.com",
        "zero_trust_verified": False,
        "extra": 1,
    }
    res = handle_tool("validate_manifest_v2", {"manifest": bad})
    assert res["ok"] is True
    assert res["result"]["valid"] is False
    assert "extra" in res["result"]["extra_keys"]
    assert len(res["result"]["errors"]) >= 5


def test_diff_manifest_vs_ast() -> None:
    manifest = handle_tool("scaffold_manifest_v2", {"source": SAMPLE_LOCAL_SRC, "slug": "demo-audit"})["result"]["manifest"]
    clean = handle_tool("diff_manifest_vs_ast", {"manifest": manifest, "source": SAMPLE_LOCAL_SRC})
    assert clean["result"]["in_sync"] is True
    drifted = dict(manifest)
    drifted["id"] = "superai-other-id"
    drifted["execution_mode"] = "cloud_mcp"
    diff = handle_tool("diff_manifest_vs_ast", {"manifest": drifted, "source": SAMPLE_LOCAL_SRC})
    assert diff["result"]["in_sync"] is False
    assert {d["field"] for d in diff["result"]["drifts"]} == {"id", "execution_mode"}


def test_syntax_and_unknown_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_plugin_ast_info", {"source": "def broken(:"})["ok"] is False
    assert handle_tool("scaffold_manifest_v2", {"source": SAMPLE_LOCAL_SRC, "slug": "Bad_Slug"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "validate_manifest_v2", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    own_manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert main(["--tool", "validate_manifest_v2", "--args", json.dumps({"manifest": own_manifest})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["valid"] is True
