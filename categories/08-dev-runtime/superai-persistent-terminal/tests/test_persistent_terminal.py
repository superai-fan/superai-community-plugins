"""Unit tests for SuperAI Persistent Terminal."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import persistent_terminal as mod


def test_command_audit_and_env_redaction() -> None:
    safe = mod.audit_terminal_command("pytest -q")
    assert safe["allowed"] is True

    bad = mod.audit_terminal_command("rm -rf /")
    assert bad["allowed"] is False and "root_wipe" in bad["matched_rules"]

    masked = mod.sanitize_env_snapshot({"PATH": "/usr/bin", "API_TOKEN": "demo_val"})
    assert masked["env"]["API_TOKEN"] == "<MASKED>" and masked["env"]["PATH"] == "/usr/bin"


def test_safe_argv_and_state_manager(tmp_path: Path) -> None:
    res = mod.run_safe_argv([sys.executable, "-c", "print('ok_term')"], cwd=str(tmp_path))
    assert res["ok"] is True and "ok_term" in res["stdout"]

    mgr = mod.TerminalStateManager(max_entries=10)
    mgr.open_tab("build", str(tmp_path))
    rec = mgr.record("build", "pytest -q", 0)
    assert rec["recorded_count"] == 1
