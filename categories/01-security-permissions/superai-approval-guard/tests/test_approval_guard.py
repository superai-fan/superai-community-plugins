"""Unit tests for SuperAI Approval Guard."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import approval_guard as mod


def test_allow_prompt_deny_and_boundary(tmp_path: Path) -> None:
    ok = mod.evaluate_tool_call("read_file", "README.md", workspace_root=str(tmp_path))
    assert ok["decision"] == "ALLOW" and ok["risk_tier"] == "LOW"

    mut = mod.evaluate_tool_call("write_file", "src/app.py", workspace_root=str(tmp_path))
    assert mut["decision"] == "PROMPT" and mut["risk_tier"] == "MEDIUM"

    esc = mod.evaluate_tool_call("read_file", "../outside.txt", workspace_root=str(tmp_path))
    assert esc["decision"] == "DENY" and esc["outside_workspace"] is True

    crit = mod.evaluate_tool_call("run_command", "git push --force origin main")
    assert crit["decision"] == "DENY" and crit["risk_tier"] == "CRITICAL"

    plan = mod.batch_review_plan([
        {"action": "read_file", "target": "README.md"},
        {"action": "write_file", "target": "out.txt"},
    ], workspace_root=str(tmp_path))
    assert plan["overall_decision"] == "PROMPT" and plan["denied_count"] == 0
