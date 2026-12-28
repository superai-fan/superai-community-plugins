# Mixed-Concern Diff Hunk Split Advisor (`git-commit-split`)

混合职责 Diff 代码块拆分建议器 — Pure Python stdlib MCP plugin detecting mixed concerns inside unified diffs (features, tests, docs, config, CI, formatting) and clustering hunks into atomic commit plans with suggested Conventional Commit headers.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `detect_mixed_concerns` | Analyze a unified diff to detect mixed change roles and compute concern entropy. | 分析统一 diff 中的混合变更职责并计算混杂度。 |
| `plan_atomic_commits` | Cluster files/hunks into ordered atomic commits with suggested Conventional Commit titles. | 将文件/代码块聚类为有序原子提交并生成规范提交标题。 |
| `extract_commit_hunks` | Extract hunk metadata (ranges, added/removed, role, scope) from a unified diff. | 提取 diff 中各代码块的行区间、增删量、职责角色与作用域。 |
| `render_split_plan_md` | Render a Markdown atomic commit-split guide with staging commands. | 生成含分步暂存指引的 Markdown 原子提交拆分报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.git_commit_split --list-tools
python -m src.git_commit_split --tool plan_atomic_commits --args '{"diff_text":"diff --git a/README.md b/README.md\n@@ -1 +1,2 @@\n # Title\n+More\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure text analysis; zero git subprocess, filesystem, or network access.
