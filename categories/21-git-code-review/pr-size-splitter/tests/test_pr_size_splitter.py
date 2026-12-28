"""Unit tests for pr_size_splitter."""

from __future__ import annotations

import json
import pytest

from src.pr_size_splitter import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    parse_unified_diff,
    plan_stacked_prs,
    render_stack_markdown,
    score_pr_risk,
)

def _make_file_diff(path: str, added: int, removed: int = 0, change_type: str = "modified") -> str:
    header = [f"diff --git a/{path} b/{path}"]
    if change_type == "added":
        header.append("new file mode 100644")
    elif change_type == "deleted":
        header.append("deleted file mode 100644")
    header.extend([f"--- a/{path}", f"+++ b/{path}", f"@@ -1,{max(removed, 1)} +1,{max(added, 1)} @@"])
    for i in range(removed):
        header.append(f"-old_{i}")
    for i in range(added):
        header.append(f"+new_{i}")
    return "\n".join(header)


SAMPLE_DIFF = "\n".join(
    [
        _make_file_diff("db/migrations/001_init.sql", 40, 0, "added"),
        _make_file_diff("src/auth/tokens.py", 70, 20),
        _make_file_diff("src/api/routes.py", 50, 10),
        _make_file_diff("ui/components/panel.tsx", 60, 5),
        _make_file_diff("tests/test_auth.py", 45, 0, "added"),
        _make_file_diff("docs/auth.md", 25, 0, "added"),
    ]
)


def test_parse_unified_diff_counts_and_layers() -> None:
    res = parse_unified_diff(SAMPLE_DIFF)
    assert res["file_count"] == 6
    assert res["total_added"] == 290
    assert res["total_removed"] == 35
    assert res["total_changed"] == 325
    by_path = {f["path"]: f for f in res["files"]}
    assert by_path["db/migrations/001_init.sql"]["layer"] == "schema"
    assert by_path["db/migrations/001_init.sql"]["change_type"] == "added"
    assert by_path["ui/components/panel.tsx"]["layer"] == "ui"
    assert by_path["tests/test_auth.py"]["layer"] == "test"
    assert by_path["docs/auth.md"]["layer"] == "docs"


def test_score_pr_risk_detects_hotspots_and_grade() -> None:
    res = score_pr_risk(SAMPLE_DIFF, target_max_lines=200)
    assert res["size_grade"] == "L"
    assert res["risk_level"] == "high"
    assert res["should_split"] is True
    assert res["test_to_code_ratio"] > 0
    hotspot_paths = [h["path"] for h in res["hotspots"]]
    assert "src/auth/tokens.py" in hotspot_paths


def test_score_pr_risk_warns_when_missing_tests() -> None:
    diff = _make_file_diff("src/core/engine.py", 80, 10)
    res = score_pr_risk(diff, target_max_lines=200)
    assert any("without accompanying test" in w for w in res["warnings"])


def test_plan_stacked_prs_respects_budget_and_layer_order() -> None:
    plan = plan_stacked_prs(SAMPLE_DIFF, max_lines_per_slice=120, max_files_per_slice=2)
    assert plan["slice_count"] >= 3
    assert plan["slices"][0]["depends_on"] == "base"
    assert plan["slices"][1]["depends_on"] == "PR-1"
    assert plan["slices"][0]["files"] == ["db/migrations/001_init.sql"]
    assert all(sl["line_count"] <= 120 for sl in plan["slices"])


def test_plan_stacked_prs_honors_dependency_map() -> None:
    diff = "\n".join(
        [
            _make_file_diff("src/a_service.py", 60, 0),
            _make_file_diff("src/z_base.py", 60, 0),
        ]
    )
    plan = plan_stacked_prs(
        diff,
        max_lines_per_slice=70,
        dependency_map={"src/a_service.py": ["src/z_base.py"]},
    )
    assert plan["slice_count"] == 2
    assert plan["slices"][0]["files"] == ["src/z_base.py"]
    assert plan["slices"][1]["files"] == ["src/a_service.py"]


def test_render_stack_markdown() -> None:
    res = render_stack_markdown(SAMPLE_DIFF, max_lines_per_slice=150)
    md = res["markdown"]
    assert "## Stacked PR Plan" in md
    assert "### PR-1" in md
    assert "db/migrations/001_init.sql" in md


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        parse_unified_diff("   ")
    with pytest.raises(ValueError):
        plan_stacked_prs(SAMPLE_DIFF, max_lines_per_slice=5)
    with pytest.raises(ValueError):
        plan_stacked_prs(SAMPLE_DIFF, max_files_per_slice=0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-pr-size-splitter"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("score_pr_risk", {"diff_text": _make_file_diff("docs/a.md", 10)})
    assert out["size_grade"] == "XS"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
