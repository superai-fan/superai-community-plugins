# git-hooks-matrix — Local vs CI Check Parity Matrix Auditor / 本地钩子与 CI 门禁一致性矩阵审计器

Pure Python 3.12 stdlib MCP plugin that compares declarative local pre-commit hook lists against CI workflow jobs to spot missing fast local checks, unguarded CI gaps, duplicated slow checks, and flag/version drift.

纯 Python 3.12 标准库实现的 MCP 插件，对比本地 pre-commit 钩子与 CI 流水线任务矩阵，定位缺失的本地快检、未在 CI 兜底的孤立钩子、重复慢检查与参数漂移。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `compare_hook_ci_parity` | Match local hooks and CI jobs by canonical check name and classify parity status | 对齐本地钩子与 CI 任务并输出一致性状态矩阵 |
| `audit_slow_hooks` | Flag slow checks running on `pre-commit` that should shift to `pre-push` or CI-only | 识别不应阻塞本地提交的慢速钩子并建议迁移阶段 |
| `score_parity_maturity` | Compute parity score, local fast-feedback coverage, and CI enforcement coverage | 计算一致性得分、本地快反馈率与 CI 强门禁覆盖率 |
| `render_parity_matrix` | Generate a Markdown parity matrix table with actionable shift-left/shift-right advice | 生成包含一致性矩阵与治理建议的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.git_hooks_matrix --list-tools
python -m src.git_hooks_matrix --tool compare_hook_ci_parity --args '{"local_hooks":[{"id":"ruff","stage":"pre-commit","duration_s":1}],"ci_jobs":[{"id":"ruff-lint","duration_s":5}]}'
```
