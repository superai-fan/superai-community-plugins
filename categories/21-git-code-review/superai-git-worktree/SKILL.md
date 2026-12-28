---
name: superai-git-worktree
description: Clean-room Git worktree lifecycle manager for creating isolated parallel change branches, summarizing file status, and pruning clean worktrees.
license: MIT
category: git-code-review
---

# SuperAI Git Worktree / SuperAI 代码变更工作树隔离管理器

## When to Use / 触发场景

Git 工作树创建与清理、代码变更隔离、仓库修改状态汇总

## CLI & Tool Dispatch / 调用规范

List available tool schemas:

```bash
python -m src.git_worktree --list-tools
```

Execute a tool action with JSON arguments:

```bash
python -m src.git_worktree --tool <tool_name> --args '{}'
```

## Safety & Clean-Room Boundaries / 安全边界

- 100% pure Python standard library (`Python 3.11+`), zero third-party telemetry or hidden network calls.
- Compatible with **SuperAI**, **MCP**, and **SKILL.md** workflows under the **MIT License**.
