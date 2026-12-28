"""Unit tests for pr-binary-guard."""

from __future__ import annotations

import json
import pytest

from src.pr_binary_guard import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_pr_binaries,
    detect_minified_snippet,
    generate_ignore_advice,
    handle_tool_call,
    main,
    render_binary_gate_md,
)


SAMPLE_FILES = [
    {"path": "src/app.py", "size_bytes": 4096},
    {"path": "dist/bundle.min.js", "size_bytes": 120000},
    {"path": "dist/bundle.js.map", "size_bytes": 200000},
    {"path": "models/weights.onnx", "size_bytes": 5 * 1024 * 1024},
    {"path": "tests/fixtures/huge.json", "size_bytes": 900 * 1024},
    {"path": "assets/demo.zip", "size_bytes": 2048, "tracked_lfs": True},
    {"path": "src/old.bin", "size_bytes": 100, "status": "deleted"},
]


def test_check_pr_binaries_blocks_binary_minified_map_and_fixture():
    res = check_pr_binaries(SAMPLE_FILES)
    assert res["passed"] is False
    rules = {(f["path"], f["rule"]) for f in res["findings"]}
    assert ("dist/bundle.min.js", "minified_bundle") in rules
    assert ("dist/bundle.js.map", "committed_sourcemap") in rules
    assert ("models/weights.onnx", "blocked_binary") in rules
    assert ("tests/fixtures/huge.json", "oversized_fixture") in rules
    assert "assets/demo.zip" in res["exempted_files"]


def test_allowlist_exempts_matching_paths():
    res = check_pr_binaries(
        [{"path": "vendor/lib.wasm", "size_bytes": 10000}],
        policy={"allowlist_patterns": ["vendor/*.wasm"]},
    )
    assert res["passed"] is True
    assert res["exempted_files"] == ["vendor/lib.wasm"]


def test_detect_minified_snippet_identifies_one_liner():
    min_code = "var a=1;var b=2;var c=3;function f(x){return x+a+b+c;}" * 12
    clean_code = "def add(first, second):\n    return first + second\n"
    assert detect_minified_snippet(min_code, filename="app.js")["is_minified"] is True
    assert detect_minified_snippet(clean_code, filename="app.py")["is_minified"] is False


def test_generate_ignore_advice_outputs_gitignore_and_lfs():
    adv = generate_ignore_advice(SAMPLE_FILES)
    assert "*.map" in adv["gitignore_suggestions"]
    assert "*.min.js" in adv["gitignore_suggestions"]
    assert "*.onnx filter=lfs diff=lfs merge=lfs -text" in adv["gitattributes_lfs_suggestions"]


def test_render_binary_gate_md_blocked():
    rep = render_binary_gate_md(SAMPLE_FILES, pr_label="PR #88")
    md = rep["markdown"]
    assert "# Binary & Bundle Gate: PR #88" in md
    assert "BLOCKED" in md
    assert "Suggested `.gitignore`" in md


def test_clean_pr_passes():
    res = check_pr_binaries([{"path": "src/main.py", "size_bytes": 2048}])
    assert res["passed"] is True
    assert res["finding_count"] == 0


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'path'"):
        check_pr_binaries([{"size_bytes": 10}])
    with pytest.raises(ValueError, match="positive"):
        check_pr_binaries([], policy={"max_file_bytes": 0})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("detect_minified_snippet", {"content": "def ok():\n    return 1\n"})
    assert res["is_minified"] is False
    assert PLUGIN_ID == "superai-pr-binary-guard"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "check_pr_binaries",
        "detect_minified_snippet",
        "generate_ignore_advice",
        "render_binary_gate_md",
    }
