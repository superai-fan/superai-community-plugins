# Regression Triage & Bisect Strategy Guide (`commit-bisect-guide`)

回归定位与二分排查导航器 — Pure Python stdlib MCP plugin for ranking suspect commits using DAG and stack-trace signals, generating skip-aware binary-search bisect plans, and driving stateful interactive bisect sessions.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `rank_suspect_commits` | Score and rank commits in a DAG against stack-trace paths, error keywords, failing tests, and churn signals. | 基于堆栈路径、错误关键词、失败用例与提交范围对 DAG 内可疑提交排序。 |
| `plan_bisect_strategy` | Build a skip-aware binary-search bisect plan between `good` and `bad` commits with step/cost estimates. | 在 `good` 与 `bad` 之间生成支持跳过的二分排查计划并估算步数与成本。 |
| `create_bisect_session` | Initialize a stateful bisect session and select the optimal first midpoint commit to test. | 初始化交互式二分会话并推荐首个最优测试提交。 |
| `advance_bisect_session` | Record a `good`/`bad`/`skip` verdict, narrow candidates, and report the culprit or next SHA. | 记录 `good`/`bad`/`skip` 判定，收缩候选范围并返回罪魁提交或下一测试点。 |

## CLI Usage / 命令行用法

```bash
python -m src.commit_bisect_guide --list-tools
python -m src.commit_bisect_guide --tool plan_bisect_strategy --args '{"commits":[{"sha":"c1","parents":[]},{"sha":"c2","parents":["c1"]},{"sha":"c3","parents":["c2"]}],"good":"c1","bad":"c3"}'
python -m src.commit_bisect_guide --tool rank_suspect_commits --args '{"commits":[{"sha":"c1","subject":"fix ui","files":["ui/a.py"]},{"sha":"c2","subject":"refactor auth token","files":["auth/token.py"]}],"stack_trace":"File \"auth/token.py\", line 42"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `collections`, `json`, `math`, `re`, `typing`).
- Pure algorithmic planning on caller-provided commit metadata; zero subprocess, filesystem, or network access.
