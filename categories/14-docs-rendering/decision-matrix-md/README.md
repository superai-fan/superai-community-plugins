# Weighted Trade-off & RFC Decision Matrix / 加权技术选型与决策矩阵渲染器

**Plugin ID:** `superai-decision-matrix-md`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library decision matrix engine for engineering trade-offs and RFC reviews: normalizes criterion weights, computes weighted option totals and rankings, runs weight-perturbation sensitivity analysis to detect rank flips and fragile criteria, and renders crisp Markdown tables or zero-CDN self-contained HTML decision scorecards.

纯 Python 3.12 标准库实现的加权技术选型与决策矩阵引擎，支持准则权重自动归一化与方案排名计算，执行权重扰动敏感性分析以识别易翻转的脆弱维度，并渲染 Markdown 决策表或零外链 HTML 评分卡。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_decision_matrix` | Normalize weights, score options, rank winners, and detect close margins. | 归一化权重、计算加权总分与排名并识别领先差距。 |
| `run_sensitivity_check` | Perturb weights by `±pct` and evaluate winner stability and flip triggers. | 对各维度权重施加扰动，评估冠军方案稳定性与翻转触发因素。 |
| `render_decision_markdown` | Render an RFC-ready weighted decision matrix as Markdown. | 输出适合嵌入 RFC 的加权决策矩阵 Markdown 表格。 |
| `render_decision_html` | Render a zero-CDN self-contained HTML decision scorecard. | 渲染含热度着色、得分条形图与稳定性徽章的零外链 HTML 评分卡。 |

## CLI Usage / 命令行用法

```bash
python -m src.decision_matrix_md --list-tools

python -m src.decision_matrix_md --tool score_decision_matrix --args '{"criteria":[{"name":"Cost","weight":40},{"name":"Speed","weight":60}],"options":[{"name":"A","scores":{"Cost":4,"Speed":3}},{"name":"B","scores":{"Cost":2,"Speed":5}}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
