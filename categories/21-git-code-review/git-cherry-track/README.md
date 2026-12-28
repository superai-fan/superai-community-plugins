# git-cherry-track — Release-Branch Backport & Cherry-Pick QA / 发版分支回溯补丁与 Cherry-Pick 追踪器

Pure Python 3.12 stdlib MCP plugin for tracking hotfixes and backport-tagged commits between `main` and `release/vX.Y` branches, catching missing cherry-picks, diverged patch IDs, and pending backport queues.

纯 Python 3.12 标准库实现的 MCP 插件，用于在 `main` 与 `release/vX.Y` 分支间核对热修复及回溯标记提交，识别漏 Cherry-Pick 的补丁、内容分叉的回溯提交并生成回溯计划报告。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `track_backports` | Match candidate `main` commits against each release branch by `patch_id`, `cherry_of`, or title | 按 patch_id、来源 SHA 或标题对齐主干与发版分支补丁 |
| `list_pending_cherry_picks` | Output an ordered cherry-pick queue per release branch for missing backports | 输出各发版分支待回溯的有序 Cherry-Pick 队列 |
| `audit_backport_parity` | Compute backport completion rate and detect diverged patch IDs across branches | 统计回溯完成率并识别 patch_id 分叉的异常补丁 |
| `render_backport_report` | Generate a Markdown backport matrix and advisory cherry-pick checklist | 生成包含补丁矩阵与操作清单的 Markdown 追踪报告 |

## CLI Usage / 命令行用法

```bash
python -m src.git_cherry_track --list-tools
python -m src.git_cherry_track --tool track_backports --args '{"main_commits":[{"sha":"aaa111","title":"fix: null check","patch_id":"p1","labels":["backport"]}],"release_branches":{"release/v1.2":[{"sha":"bbb222","title":"fix: null check","patch_id":"p1"}]}}'
```
