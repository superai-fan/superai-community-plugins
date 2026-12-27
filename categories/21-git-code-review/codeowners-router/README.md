# CODEOWNERS & Review Load Router (`codeowners-router`)

代码归属与评审负载均衡器 — Pure Python stdlib MCP plugin for Git-precedence CODEOWNERS matching, OOO/load/expertise-aware reviewer assignment, orphan-path ownership audits, and reviewer load-balance analysis.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `match_codeowners` | Match changed file paths against CODEOWNERS rules using last-match-wins Git precedence. | 按 Git 最后匹配生效优先级解析 CODEOWNERS 并匹配变更文件路径。 |
| `route_reviewers` | Assign reviewers from matched owners while expanding teams, skipping authors/OOO, and balancing load + expertise. | 基于归属人展开团队，排除作者与休假人员，综合负载与专长分配评审人。 |
| `audit_orphan_paths` | Find unowned repository paths, compute directory coverage, and flag empty/duplicate rules. | 识别无主孤儿路径、统计目录覆盖率，并标记空归属或重复规则。 |
| `analyze_review_load` | Measure reviewer queue load, imbalance ratio, overload alerts, and suggest reassignments. | 评估评审队列负载、不均衡指标与过载告警，并给出改派建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.codeowners_router --list-tools
python -m src.codeowners_router --tool match_codeowners --args '{"codeowners":"* @core\n/src/api/ @backend","paths":["src/api/users.py","README.md"]}'
python -m src.codeowners_router --tool audit_orphan_paths --args '{"codeowners":"/src/ @core","repo_paths":["src/app.py","scripts/deploy.sh"]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `dataclasses`, `json`, `re`, `typing`).
- Zero filesystem scanning, zero network calls, zero subprocess execution.
