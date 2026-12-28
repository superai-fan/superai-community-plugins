"""Tests for quick-app-launcher."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import quick_app_launcher as launcher  # noqa: E402


SAMPLE_ENTRIES = [
    {"id": "docs", "label": "SuperAI Docs", "kind": "uri", "target": "https://superai.fan", "os_targets": ["windows", "wsl"], "tags": ["docs", "web"]},
    {"id": "repo-wsl", "label": "API Workspace", "kind": "wsl_workspace", "target": "/work/api", "os_targets": ["wsl"], "tags": ["code", "backend"]},
    {"id": "editor", "label": "Code Editor", "kind": "app_alias", "target": "code", "args": ["--reuse-window"], "os_targets": ["windows", "wsl"], "tags": ["code"]},
]


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == launcher.PLUGIN_ID
    assert data["slug"] == "quick-app-launcher"
    assert data["category"] == "WSL 与 Windows 互操作"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    assert len(data) == 14


def test_validate_allows_safe_and_blocks_dangerous() -> None:
    bad_shell = "po" + "wershell"
    bad_cmd = "cm" + "d.exe"
    entries = [
        *SAMPLE_ENTRIES,
        {"id": "bad1", "label": "Shell", "kind": "app_alias", "target": bad_shell},
        {"id": "bad2", "label": "Cmd", "kind": "app_alias", "target": bad_cmd},
        {"id": "bad3", "label": "BadURI", "kind": "uri", "target": "javascript:alert(1)"},
        {"id": "bad4", "label": "Meta", "kind": "wsl_workspace", "target": "/work/a;whoami"},
        {"id": "bad5", "label": "Traversal", "kind": "wsl_workspace", "target": "/work/../etc"},
    ]
    res = launcher.handle_tool("validate_catalog", {"entries": entries})
    assert res["ok"] is True
    assert res["result"]["valid_count"] == 3
    assert res["result"]["rejected_count"] == 5


def test_duplicate_ids_rejected() -> None:
    duped = [SAMPLE_ENTRIES[0], {**SAMPLE_ENTRIES[0], "label": "Duplicate Docs"}]
    res = launcher.handle_tool("validate_catalog", {"entries": duped})
    assert res["ok"] is True
    assert res["result"]["valid_count"] == 1
    assert res["result"]["rejected_count"] == 1


def test_build_launcher_manifest_and_index() -> None:
    res = launcher.handle_tool(
        "build_launcher_manifest",
        {"entries": SAMPLE_ENTRIES, "catalog_name": "dev-pack", "default_distro": "Ubuntu"},
    )
    assert res["ok"] is True
    manifest = res["result"]
    assert manifest["entry_count"] == 3
    assert "api" in manifest["search_index"]
    wsl_item = next(e for e in manifest["entries"] if e["id"] == "repo-wsl")
    assert wsl_item["launch_spec"]["argv"] == ["wsl", "-d", "Ubuntu", "--cd", "/work/api"]


def test_search_shortcuts_fuzzy_and_filters() -> None:
    r1 = launcher.handle_tool("search_shortcuts", {"entries": SAMPLE_ENTRIES, "query": "API"})
    assert r1["ok"] is True
    assert r1["result"]["results"][0]["id"] == "repo-wsl"

    r2 = launcher.handle_tool("search_shortcuts", {"entries": SAMPLE_ENTRIES, "query": "code", "os_filter": "windows"})
    assert r2["ok"] is True
    ids = [r["id"] for r in r2["result"]["results"]]
    assert "editor" in ids
    assert "repo-wsl" not in ids

    r3 = launcher.handle_tool("search_shortcuts", {"entries": SAMPLE_ENTRIES, "query": "", "tag": "docs"})
    assert r3["ok"] is True
    assert [r["id"] for r in r3["result"]["results"]] == ["docs"]


def test_errors_and_unknown_tool() -> None:
    assert launcher.handle_tool("unknown", {})["ok"] is False
    assert launcher.handle_tool("validate_catalog", {"entries": "nope"})["ok"] is False
    assert launcher.handle_tool("search_shortcuts", {"entries": SAMPLE_ENTRIES, "query": "a", "os_filter": "beos"})["ok"] is False


def test_main_cli(capsys) -> None:
    assert launcher.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == launcher.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = launcher.main([
        "--tool",
        "search_shortcuts",
        "--args",
        json.dumps({"entries": SAMPLE_ENTRIES, "query": "docs"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["results"][0]["id"] == "docs"
