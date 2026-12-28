#!/usr/bin/env python3
"""SuperAI Git Worktree — Clean-room isolated branch worktree manager & diff summarizer."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-git-worktree"
SAFE_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,80}$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_worktrees",
        "description": "List active Git worktrees in a repository via porcelain output.",
        "inputSchema": {
            "type": "object",
            "properties": {"repo_path": {"type": "string"}},
            "required": ["repo_path"],
        },
    },
    {
        "name": "create_isolated_worktree",
        "description": "Create an isolated Git worktree and branch for parallel code changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "worktree_path": {"type": "string"},
                "branch_name": {"type": "string"},
            },
            "required": ["repo_path", "worktree_path", "branch_name"],
        },
    },
    {
        "name": "remove_worktree",
        "description": "Safely remove a clean Git worktree directory and prune metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "worktree_path": {"type": "string"},
            },
            "required": ["repo_path", "worktree_path"],
        },
    },
    {
        "name": "summarize_changes",
        "description": "Summarize modified, staged, and untracked files in a Git worktree.",
        "inputSchema": {
            "type": "object",
            "properties": {"repo_path": {"type": "string"}},
            "required": ["repo_path"],
        },
    },
]


def _git(repo_path: str, args: list[str]) -> tuple[int, str, str]:
    res = subprocess.run(
        ["git", *args],
        cwd=str(Path(repo_path).resolve()),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    return res.returncode, res.stdout, res.stderr


def list_worktrees(repo_path: str) -> dict[str, Any]:
    rc, out, err = _git(repo_path, ["worktree", "list", "--porcelain"])
    if rc != 0:
        return {"ok": False, "error": err.strip() or "git worktree list failed"}
    trees: list[dict[str, str]] = []
    cur: dict[str, str] = {}
    for line in out.splitlines():
        if not line.strip():
            if cur:
                trees.append(cur)
                cur = {}
            continue
        if " " in line:
            k, v = line.split(" ", 1)
            cur[k] = v.strip()
        else:
            cur[line.strip()] = "true"
    if cur:
        trees.append(cur)
    return {"ok": True, "count": len(trees), "worktrees": trees}


def create_isolated_worktree(repo_path: str, worktree_path: str, branch_name: str) -> dict[str, Any]:
    if not SAFE_BRANCH_RE.match(branch_name) or ".." in branch_name:
        return {"ok": False, "error": f"Invalid branch_name: {branch_name!r}"}
    target = str(Path(worktree_path).resolve())
    rc, out, err = _git(repo_path, ["worktree", "add", "-b", branch_name, target])
    if rc != 0:
        return {"ok": False, "error": err.strip() or out.strip()}
    return {"ok": True, "branch": branch_name, "worktree": Path(target).name}


def remove_worktree(repo_path: str, worktree_path: str) -> dict[str, Any]:
    target = str(Path(worktree_path).resolve())
    rc, out, err = _git(repo_path, ["worktree", "remove", target])
    if rc != 0:
        return {"ok": False, "error": err.strip() or out.strip()}
    _git(repo_path, ["worktree", "prune"])
    return {"ok": True, "removed": Path(target).name}


def summarize_changes(repo_path: str) -> dict[str, Any]:
    rc, out, err = _git(repo_path, ["status", "--porcelain"])
    if rc != 0:
        return {"ok": False, "error": err.strip()}
    staged, unstaged, untracked = [], [], []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        x, y, fname = line[0], line[1], line[3:]
        if x == "?" and y == "?":
            untracked.append(fname)
        else:
            if x != " ":
                staged.append(fname)
            if y != " ":
                unstaged.append(fname)
    return {
        "ok": True,
        "clean": not (staged or unstaged or untracked),
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked,
    }


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "list_worktrees": list_worktrees,
        "create_isolated_worktree": create_isolated_worktree,
        "remove_worktree": remove_worktree,
        "summarize_changes": summarize_changes,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Git Worktree Clean-Room CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str, default=None)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        if not isinstance(payload, dict):
            print(json.dumps({"ok": False, "error": "Arguments must be a JSON object"}))
            return 2
        res = handle_tool(ns.tool, payload)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
