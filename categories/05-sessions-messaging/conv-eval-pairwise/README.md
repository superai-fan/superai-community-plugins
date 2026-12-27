# Conv Eval Pairwise / 对话回复成对评测器

Pure Python 3.12 stdlib pairwise assistant-response grader and judge-bias auditor. Evaluates instruction adherence, formatting consistency, verbosity bias, position-swap consistency flips, and win-rate summary tables.

纯 Python 3.12 标准库实现的成对助手回复评测与评审偏差审计插件。评估指令遵循度、格式一致性、冗长偏好、位置交换翻转率并生成胜率汇总表。

## Features / 功能特性

- **Pairwise Response Grading / 成对回复打分**: Scores candidate pairs on constraint adherence, structure, clarity, and conciseness.
- **Position-Swap Flip Detection / 位置交换翻转检测**: Flags judge pairs where swapping first/second order reverses the winner.
- **Verbosity Bias Audit / 冗长偏好审计**: Measures correlation between longer outputs and judge wins across batches.
- **Win-Rate Aggregation / 胜率汇总表**: Computes wins, losses, ties, effective win rate, and per-criterion margins.
- **Evaluation Report / 评测报告**: Outputs Markdown tables or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `grade_response_pair` | Compare two candidate responses against constraints / 对比两条候选回复的约束遵循 |
| `detect_position_flips` | Detect order-swap winner flips across judge pairs / 检测位置交换后的胜负翻转 |
| `audit_verbosity_bias` | Measure whether longer responses win disproportionately / 审计冗长回复胜率偏差 |
| `compute_win_rate_table` | Aggregate model wins, losses, ties, and win rates / 汇总模型胜平负与胜率表 |
| `render_pairwise_report` | Output Markdown or JSON pairwise evaluation report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.conv_eval_pairwise --list-tools
python -m src.conv_eval_pairwise --tool grade_response_pair --args '{"prompt":"List 3 bullets","response_left":"- One\n- Two\n- Three","response_right":"Here is one paragraph.","required_format":"bullets"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "detect_position_flips",
    {"comparisons": [{"id": "q1", "first_winner": "left", "swapped_winner": "left"}]},
)
print(out["result"]["flip_count"], out["result"]["consistency_rate"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
