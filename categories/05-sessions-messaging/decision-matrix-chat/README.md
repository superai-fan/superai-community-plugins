# Decision Matrix Chat / 对话决策矩阵提取

Pure Python 3.12 stdlib trade-off matrix miner for team discussions. Extracts candidate options, pros/cons, and votes from chat threads, scores weighted matrices, measures consensus, and detects weight-sensitivity rank flips.

纯 Python 3.12 标准库实现的团队讨论决策矩阵插件。提取方案、优缺点与投票立场，计算加权得分、共识指数及权重扰动翻转分析。

## Features / 功能特性

- **Trade-off Extraction / 权衡要素提取**: Parses EN/ZH option labels, pros/cons cues, and stakeholder stances from message threads.
- **Weighted Matrix Scoring / 加权矩阵评分**: Normalizes weights, scores options on a 0-100 scale, ranks candidates, and flags ties.
- **Consensus Index / 共识指数**: Quantifies support/opposition alignment, polarization, and dissenting voters.
- **Sensitivity Flip Analysis / 敏感性翻转检测**: Perturbs each criterion weight to expose fragile winners and pivotal criteria.
- **Report Rendering / 报告生成**: Outputs Markdown decision tables or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_tradeoff_elements` | Parse options, pros/cons, and stances from chat text / 解析选项、优缺点与立场 |
| `score_decision_matrix` | Compute weighted normalized scores and rankings / 计算加权得分与排名 |
| `compute_consensus_index` | Calculate alignment, polarization, and dissents / 计算共识指数与分歧 |
| `analyze_weight_sensitivity` | Detect winner rank flips under weight perturbations / 分析权重敏感性翻转 |
| `render_decision_matrix_report` | Render Markdown or JSON decision matrix report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.decision_matrix_chat --list-tools
python -m src.decision_matrix_chat --tool score_decision_matrix --args '{"criteria":{"cost":0.4,"speed":0.6},"scores":{"Postgres":{"cost":80,"speed":70},"SQLite":{"cost":95,"speed":85}}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "score_decision_matrix",
    {
        "criteria": {"cost": 2, "speed": 3},
        "scores": {"OptAlpha": {"cost": 8, "speed": 6}, "OptBeta": {"cost": 5, "speed": 9}},
    },
)
print(out["result"]["winner"], out["result"]["margin"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
