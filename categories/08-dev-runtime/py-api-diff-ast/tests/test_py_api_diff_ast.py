"""Tests for superai-py-api-diff-ast."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-py-api-diff-ast"
    assert data["slug"] == "py-api-diff-ast"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_extract_api_surface_honors_dunder_all() -> None:
    src = (
        "__all__ = ['public_fn', 'VERSION']\n"
        "VERSION = '1.0'\n"
        "INTERNAL = 99\n"
        "def public_fn(a, b=1, *, flag=False):\n    return a\n"
        "def helper_fn():\n    return 0\n"
    )
    res = handle_tool("extract_api_surface", {"source": src})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["uses_dunder_all"] is True
    assert list(res["result"]["functions"].keys()) == ["public_fn"]
    assert res["result"]["constants"] == ["VERSION"]


def test_diff_api_surfaces_breaking_changes() -> None:
    v1 = (
        "DEFAULT_TIMEOUT = 10\n"
        "def removed_fn():\n    pass\n"
        "def fetch(url, timeout=5):\n    pass\n"
        "class Client:\n"
        "    def send(self, payload):\n        pass\n"
    )
    v2 = (
        "async def fetch(url, *, timeout):\n    pass\n"
        "class Client:\n"
        "    def send(self, payload, retries):\n        pass\n"
    )
    res = handle_tool("diff_api_surfaces", {"old_source": v1, "new_source": v2})
    assert res["ok"] is True
    kinds = {item["kind"] for item in res["result"]["breaking"]}
    assert {
        "constant_removed",
        "function_removed",
        "async_changed",
        "param_made_kwonly",
        "default_removed",
        "required_param_added",
    }.issubset(kinds)


def test_recommend_semver_bump_major_minor_patch() -> None:
    base = "def calc(a, b=1):\n    return a + b\n"
    r_patch = handle_tool("recommend_semver_bump", {"old_source": base, "new_source": base + "\n# comment\n", "current_version": "1.2.3"})
    assert r_patch["result"]["bump"] == "patch"
    assert r_patch["result"]["next_version"] == "1.2.4"

    added = base + "\ndef extra(x):\n    return x\n"
    r_minor = handle_tool("recommend_semver_bump", {"old_source": base, "new_source": added, "current_version": "1.2.3"})
    assert r_minor["result"]["bump"] == "minor"
    assert r_minor["result"]["next_version"] == "1.3.0"

    broken = "def calc(a):\n    return a\n"
    r_major = handle_tool("recommend_semver_bump", {"old_source": base, "new_source": broken, "current_version": "1.2.3"})
    assert r_major["result"]["bump"] == "major"
    assert r_major["result"]["next_version"] == "2.0.0"


def test_optional_param_added_is_compatible() -> None:
    v1 = "def run(x):\n    return x\n"
    v2 = "def run(x, mode='fast'):\n    return x\n"
    res = handle_tool("check_backward_compat", {"old_source": v1, "new_source": v2})
    assert res["ok"] is True
    assert res["result"]["backward_compatible"] is True
    assert res["result"]["breaking_count"] == 0


def test_check_backward_compat_detects_class_removal() -> None:
    v1 = "class Service:\n    pass\n"
    v2 = "class Manager:\n    pass\n"
    res = handle_tool("check_backward_compat", {"old_source": v1, "new_source": v2})
    assert res["ok"] is True
    assert res["result"]["backward_compatible"] is False
    assert res["result"]["breaking_symbols"] == ["Service"]


def test_format_api_changelog() -> None:
    v1 = "def run(a):\n    return a\n"
    v2 = "def run(a, b=2):\n    return a + b\ndef helper(z):\n    return z\n"
    res = handle_tool("format_api_changelog", {"old_source": v1, "new_source": v2, "current_version": "2.1.0"})
    assert res["ok"] is True
    assert res["result"]["bump"] == "minor"
    assert "### Compatible Changes" in res["result"]["markdown"]
    assert "helper" in res["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("extract_api_surface", {"source": "def broken(:"})["ok"] is False
    assert handle_tool("recommend_semver_bump", {"old_source": "x=1", "new_source": "x=1", "current_version": "v1"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"old_source": "def a(): pass\n", "new_source": "def a(x=1): pass\n"})
    assert main(["--tool", "recommend_semver_bump", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["bump"] == "minor"
    assert main(["--tool", "recommend_semver_bump", "--args", "{bad"]) == 1
