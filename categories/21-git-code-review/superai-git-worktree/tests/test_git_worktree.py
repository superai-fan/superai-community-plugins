"""Unit tests for SuperAI Git Worktree."""
import subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import git_worktree as mod


def test_git_worktree_lifecycle(tmp_path: Path) -> None:
    repo = tmp_path / "demo_repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test Bot"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    wt_dir = tmp_path / "wt_feat"
    created = mod.create_isolated_worktree(str(repo), str(wt_dir), "feat/clean-ui")
    assert created["ok"] is True and wt_dir.is_dir()

    listed = mod.list_worktrees(str(repo))
    assert listed["ok"] is True and listed["count"] == 2

    (wt_dir / "note.txt").write_text("hi", encoding="utf-8")
    summary = mod.summarize_changes(str(wt_dir))
    assert summary["ok"] is True and "note.txt" in summary["untracked"]
    (wt_dir / "note.txt").unlink()

    removed = mod.remove_worktree(str(repo), str(wt_dir))
    assert removed["ok"] is True
