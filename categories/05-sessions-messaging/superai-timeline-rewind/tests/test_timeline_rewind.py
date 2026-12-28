"""Unit tests for SuperAI Timeline Rewind."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import timeline_rewind as mod


def test_checkpoint_rewind_and_diff() -> None:
    c1 = mod.create_checkpoint(1, "init", {"a.py": "h1"})["checkpoint"]
    c2 = mod.create_checkpoint(2, "add feature", {"a.py": "h2", "b.py": "h3"})["checkpoint"]
    c3 = mod.create_checkpoint(3, "broken edit", {"a.py": "h4"})["checkpoint"]

    rw = mod.plan_timeline_rewind([c1, c2, c3], target_turn=2, fork_branch="fix-v2")
    assert rw["ok"] is True and rw["anchor_turn"] == 2 and rw["reverted_turns"] == [3]

    diff = mod.diff_checkpoints(c1["file_digests"], c2["file_digests"])
    assert diff["added"] == ["b.py"] and diff["modified"] == ["a.py"] and diff["total_changes"] == 2
