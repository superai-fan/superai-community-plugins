# Git History Bus-Factor & Churn Analyzer (`commit-graph-stats`)

仓库贡献度巴士系数与震荡分析器 — Pure Python stdlib MCP plugin for analyzing commit history records to measure bus factor, knowledge silos, code churn hotspots, temporal file coupling, and onboarding risk.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_bus_factor` | Calculate repository and directory bus factor, author ownership shares, and knowledge silos. | 计算仓库及目录级巴士系数、作者贡献占比与单人知识孤岛文件。 |
| `analyze_code_churn` | Identify high-churn hotspot files, commit frequency, and author concentration. | 识别高频震荡热点文件、变更行数与协作作者集中度。 |
| `detect_temporal_coupling` | Find file pairs that frequently change together in the same commits (hidden coupling). | 检测在同一提交中频繁共变的文件对（隐式时间耦合）。 |
| `build_onboarding_risk_report` | Synthesize bus-factor, churn, and coupling into a prioritized onboarding risk summary. | 综合巴士系数、震荡与耦合指标生成上手风险评估报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.commit_graph_stats --list-tools
python -m src.commit_graph_stats --tool compute_bus_factor --args '{"commits":[{"author":"alice","files":["a.py","b.py"]},{"author":"bob","files":["b.py"]}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `collections`, `json`, `math`, `typing`).
- Operates solely on caller-provided commit metadata; zero subprocess, filesystem, or network access.
