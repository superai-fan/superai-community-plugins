# repo-health-score — Open-Source Repo Hygiene & Governance QA / 开源仓库工程卫生与治理成熟度评分器

Pure Python 3.12 stdlib MCP plugin that audits declarative repository file checklists and metadata signals across governance, documentation, security, CI, testing, and release hygiene.

纯 Python 3.12 标准库实现的 MCP 插件，基于声明式文件清单与工程元信息评估开源仓库在合规治理、文档、安全、CI、测试与发版维度上的成熟度等级。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `evaluate_repo_health` | Score a repo file list & metadata flags across weighted categories with an A-F grade | 对仓库文件列表与元信息按维度加权打分并给出 A-F 等级 |
| `plan_remediation` | Prioritize missing governance and hygiene checks by impact and effort | 按影响权重与投入成本生成缺失项整改计划 |
| `compare_repo_snapshots` | Diff two health snapshots to track score delta, fixed checks, and regressions | 对比两次评分快照，识别得分变化、已修复项与退化项 |
| `render_health_scorecard` | Render a bilingual-ready Markdown scorecard with category bars and top actions | 生成包含维度明细与优先整改动作的 Markdown 评分卡 |

## CLI Usage / 命令行用法

```bash
python -m src.repo_health_score --list-tools
python -m src.repo_health_score --tool evaluate_repo_health --args '{"files":["README.md","LICENSE","tests/test_app.py",".ci/check.yml"]}'
```
