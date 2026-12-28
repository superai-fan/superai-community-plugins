"""Tests for folder-auto-archive plugin."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import folder_auto_archive as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-folder-auto-archive"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_plan_archive_ext_size_age_regex(tmp_path: Path) -> None:
    ref = datetime(2026, 6, 15, tzinfo=timezone.utc).timestamp()
    old_ts = ref - 10 * 86400
    f_pdf = tmp_path / "invoice_2026.pdf"
    f_pdf.write_bytes(b"pdf-data" * 10)
    os.utime(f_pdf, (old_ts, old_ts))

    f_big = tmp_path / "dump.log"
    f_big.write_bytes(b"x" * 200)
    os.utime(f_big, (ref, ref))

    rules = [
        {"name": "invoices", "regex": r"^invoice_", "extensions": [".pdf"], "min_age_days": 5, "target_subdir": "docs/{year}/{month}"},
        {"name": "big_logs", "extensions": [".log"], "min_size_bytes": 100, "target_subdir": "logs/{ext}"},
    ]
    res = mod.handle_tool("plan_archive", {"root_dir": str(tmp_path), "rules": rules, "now_ts": ref})
    assert res["ok"] is True
    actions = {a["src"]: a["dst"] for a in res["result"]["actions"]}
    assert actions["invoice_2026.pdf"] == "docs/2026/06/invoice_2026.pdf"
    assert actions["dump.log"] == "logs/log/dump.log"


def test_execute_and_rollback_roundtrip(tmp_path: Path) -> None:
    sample = tmp_path / "note.txt"
    sample.write_text("hello archive", encoding="utf-8")
    rules = [{"name": "text", "extensions": [".txt"], "target_subdir": "notes"}]

    plan_res = mod.handle_tool("plan_archive", {"root_dir": str(tmp_path), "rules": rules})
    assert plan_res["ok"] is True

    dry_exec = mod.handle_tool("execute_archive", {"root_dir": str(tmp_path), "plan": plan_res["result"], "dry_run": True})
    assert dry_exec["ok"] is True
    assert sample.exists()

    real_exec = mod.handle_tool("execute_archive", {"root_dir": str(tmp_path), "plan": plan_res["result"], "dry_run": False})
    assert real_exec["ok"] is True
    assert not sample.exists()
    assert (tmp_path / "notes" / "note.txt").exists()

    rb = mod.handle_tool("rollback_archive", {"root_dir": str(tmp_path), "rollback_log": real_exec["result"]["rollback_log"]})
    assert rb["ok"] is True
    assert rb["result"]["restored_count"] == 1
    assert sample.exists()
    assert sample.read_text(encoding="utf-8") == "hello archive"


def test_conflict_rename_and_skip_policies(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.txt").write_text("existing", encoding="utf-8")
    (tmp_path / "a.txt").write_text("new", encoding="utf-8")
    rules = [{"name": "docs", "extensions": [".txt"], "target_subdir": "docs"}]

    ren = mod.handle_tool("plan_archive", {"root_dir": str(tmp_path), "rules": rules, "conflict_policy": "rename"})
    assert ren["ok"] is True
    assert ren["result"]["actions"][0]["dst"] == "docs/a_1.txt"

    skp = mod.handle_tool("plan_archive", {"root_dir": str(tmp_path), "rules": rules, "conflict_policy": "skip"})
    assert skp["ok"] is True
    assert skp["result"]["planned_moves"] == 0
    assert skp["result"]["skipped"][0]["reason"] == "destination_conflict"


def test_path_traversal_blocked(tmp_path: Path) -> None:
    (tmp_path / "evil.txt").write_text("data", encoding="utf-8")
    rules = [{"name": "escape", "extensions": [".txt"], "target_subdir": "../outside"}]
    res = mod.handle_tool("plan_archive", {"root_dir": str(tmp_path), "rules": rules})
    assert res["ok"] is False
    assert "Unsafe target_subdir" in res["error"]


def test_rollback_detects_tampering(tmp_path: Path) -> None:
    src = tmp_path / "doc.txt"
    src.write_text("original", encoding="utf-8")
    plan = mod.handle_tool("plan_archive", {"root_dir": str(tmp_path), "rules": [{"name": "t", "extensions": [".txt"], "target_subdir": "arc"}]})
    exec_res = mod.handle_tool("execute_archive", {"root_dir": str(tmp_path), "plan": plan["result"], "dry_run": False})
    (tmp_path / "arc" / "doc.txt").write_text("tampered", encoding="utf-8")

    rb = mod.handle_tool("rollback_archive", {"root_dir": str(tmp_path), "rollback_log": exec_res["result"]["rollback_log"]})
    assert rb["ok"] is True
    assert rb["result"]["restored_count"] == 0
    assert rb["result"]["errors"][0]["error"] == "sha256_mismatch"


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "nope", "--args", "{}"]) == 1
