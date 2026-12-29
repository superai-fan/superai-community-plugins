"""Unit tests for wsl-path-normalize."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_normalize import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_config_paths,
    batch_normalize_paths,
    check_monorepo_boundaries,
    handle_tool_call,
    main,
    normalize_relative_path,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-path-normalize"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_config_paths",
        "normalize_relative_path",
        "check_monorepo_boundaries",
        "batch_normalize_paths",
    }


def test_audit_config_paths_clean() -> None:
    res = audit_config_paths({"entry": "src/main.py", "docs": "docs/guide.md"})
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_config_paths_catches_all_hazards() -> None:
    res = audit_config_paths({
        "mixed": f"src{BS}a/b.py",
        "drive": "e:/workspace/app",
        "mnt": "/mnt/e/cache",
        "abs": "/opt/app/data",
        "dup": "src//./main.py/",
        "empty": "",
    })
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "MIXED_SEPARATORS",
        "NON_PORTABLE_DRIVE_PREFIX",
        "NON_PORTABLE_MNT_PREFIX",
        "ABSOLUTE_PATH_LEAK",
        "DUPLICATE_SLASH",
        "REDUNDANT_OR_PARENT_SEGMENT",
        "TRAILING_SEPARATOR",
        "EMPTY_PATH",
    } <= codes


def test_normalize_relative_path_rebases_and_cleans() -> None:
    res = normalize_relative_path(
        "/srv/repo/packages/web/../shared/./index.ts",
        repo_root="/srv/repo",
    )
    assert res["normalized"] == "packages/shared/index.ts"
    assert res["is_relative"] is True
    assert "rebased_to_repo_root" in res["actions"]


def test_check_monorepo_boundaries() -> None:
    res = check_monorepo_boundaries(
        package_dir="packages/api",
        refs=["src/main.py", "../shared/util.py", "../../../outside.txt", "/abs/x.py"],
    )
    assert res["clean"] is False
    assert len(res["escapes_package"]) == 1
    assert len(res["escapes_repo"]) == 2


def test_batch_normalize_paths() -> None:
    res = batch_normalize_paths([f"src{BS}a.py", "docs/guide.md"])
    assert res["total_count"] == 2
    assert res["changed_count"] == 1
    assert res["items"][0]["normalized"] == "src/a.py"


def test_check_monorepo_boundaries_clean() -> None:
    res = check_monorepo_boundaries("packages/api", ["src/app.py", "tests/test_app.py"])
    assert res["clean"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("normalize_relative_path", {"path": "src//a.py"})
    assert res["normalized"] == "src/a.py"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
