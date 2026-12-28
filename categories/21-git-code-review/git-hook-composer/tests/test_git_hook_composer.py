"""Unit tests for git_hook_composer."""

from __future__ import annotations

import json
import pytest

from src.git_hook_composer import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_hook_pipeline,
    compile_posix_hook,
    export_precommit_config,
    handle_tool_call,
    main,
    validate_hook_spec,
)

SAMPLE_STEPS = [
    {"id": "py-lint", "command": "python -m ruff check .", "globs": ["*.py"], "est_seconds": 3.0},
    {"id": "unit-tests", "command": "python -m pytest -q", "globs": ["src/*.py", "tests/*.py"], "est_seconds": 6.0},
]


def test_validate_hook_spec_happy_and_warnings() -> None:
    res = validate_hook_spec("pre-commit", SAMPLE_STEPS)
    assert res["valid"] is True
    assert res["step_count"] == 2
    assert res["estimated_total_seconds"] == 9.0
    assert res["warnings"] == []


def test_validate_hook_spec_detects_errors_and_slow_budget() -> None:
    bad_steps = [
        {"id": "Bad ID!", "command": "", "est_seconds": -1},
        {"id": "slow", "command": "sleep 2", "est_seconds": 20, "allow_skip": True},
        {"id": "slow", "command": "echo hi", "est_seconds": 1},
    ]
    res = validate_hook_spec("pre-commit", bad_steps)
    assert res["valid"] is False
    assert len(res["errors"]) >= 3
    assert any("15s" in w for w in res["warnings"])


def test_compile_posix_hook_includes_strict_and_glob_scoping() -> None:
    res = compile_posix_hook("pre-commit", SAMPLE_STEPS)
    script = res["script"]
    assert script.startswith("#!/bin/sh\n")
    assert "set -eu" in script
    assert "STAGED_FILES=" in script
    assert "grep -Eq" in script
    assert "SKIP py-lint" in script
    assert "finished in" in script


def test_export_precommit_config_yaml() -> None:
    res = export_precommit_config("pre-push", SAMPLE_STEPS, fail_fast=False)
    yml = res["yaml"]
    assert "fail_fast: false" in yml
    assert "id: py-lint" in yml
    assert "stages: [pre-push]" in yml
    assert "files:" in yml


def test_audit_hook_pipeline_flags_risks() -> None:
    risky_script = "#!/bin/sh\necho hi | sh\ngit commit --no-verify\nrm -rf /\n"
    res = audit_hook_pipeline(script_text=risky_script)
    assert res["risk_level"] == "high"
    rules = {f["rule"] for f in res["findings"]}
    assert "missing_set_e" in rules
    assert "pipe_to_shell" in rules
    assert "bypass_no_verify" in rules
    assert "broad_delete" in rules


def test_audit_hook_pipeline_clean_compiled_script() -> None:
    compiled = compile_posix_hook("pre-commit", SAMPLE_STEPS)
    audit = audit_hook_pipeline(script_text=compiled["script"], stage="pre-commit", steps=SAMPLE_STEPS)
    assert audit["risk_level"] == "low"
    assert audit["severity_counts"]["error"] == 0


def test_invalid_stage_and_dispatch_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported hook stage"):
        validate_hook_spec("nonexistent-stage", SAMPLE_STEPS)
    with pytest.raises(ValueError):
        compile_posix_hook("pre-commit", [{"id": "bad", "command": ""}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-hook-composer"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("validate_hook_spec", {"stage": "pre-commit", "steps": SAMPLE_STEPS})
    assert out["valid"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
