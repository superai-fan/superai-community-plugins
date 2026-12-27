# CI Pipeline YAML Pinning & Cache Auditor (`ci-workflow-lint`)

CI 流水线动作锁定与缓存效率审计器 — Pure Python stdlib MCP plugin scanning CI workflow YAML text for unpinned `uses:` actions (non-SHA refs), missing `timeout-minutes`, overbroad `permissions: write-all`, missing `concurrency` cancellation, and suboptimal dependency caching.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_action_pinning` | Check `uses:` references for immutable 40-hex commit SHAs vs mutable tags/branches. | 检查 `uses:` 动作引用是否锁定到 40 位提交 SHA 而非可变标签/分支。 |
| `audit_workflow_security` | Check least-privilege `permissions`, timeout guards, and unsafe trigger/interpolation hints. | 审计最小权限声明、任务超时保护与不安全触发/插值隐患。 |
| `audit_cache_and_concurrency` | Inspect concurrency cancel-in-progress and dependency cache key hygiene. | 检查并发取消配置与依赖缓存键的有效性。 |
| `evaluate_ci_workflow` | Combined audit scoring workflow health (0–100) with Markdown summary report. | 汇总动作锁定、安全与缓存审计并生成 0–100 评分与 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.ci_workflow_lint --list-tools
python -m src.ci_workflow_lint --tool audit_action_pinning --args '{"workflow_yaml":"steps:\n  - uses: actions/checkout@v4\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure static YAML text analysis; zero network, filesystem, or subprocess access.
