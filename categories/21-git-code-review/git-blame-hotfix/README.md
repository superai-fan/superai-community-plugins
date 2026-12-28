# Incident-to-Commit Ownership & Hotfix Router (`git-blame-hotfix`)

故障堆栈归因与热修复路由引擎 — Pure Python stdlib MCP plugin mapping stack-trace frames and blame line ranges to recent commits and authors, ranking hotfix owner candidates (excluding OOO), and assessing revert-safety preconditions.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_stack_frames` | Extract normalized `(file, line, function)` frames from Python/JS/Go stack traces. | 从 Python/JS/Go 堆栈文本中提取标准化文件、行号与函数帧。 |
| `attribute_incident_commits` | Correlate stack frames with blame line ranges to rank suspect commits and active owners. | 将堆栈帧与 blame 行区间关联，排序可疑提交与值班热修复候选人。 |
| `assess_revert_safety` | Evaluate whether reverting a target commit is clean or blocked by later touches/migrations. | 评估回滚目标提交是否安全，检测后续重叠修改或不可逆迁移。 |
| `build_hotfix_brief` | Combine attribution and revert safety into an actionable Markdown incident triage brief. | 综合归因与回滚评估生成可执行的 Markdown 热修复分诊简报。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_blame_hotfix --list-tools
python -m src.git_blame_hotfix --tool parse_stack_frames --args '{"stack_trace":"File \"src/auth.py\", line 42, in verify"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Operates solely on caller-provided traces and commit metadata; zero subprocess or network access.
