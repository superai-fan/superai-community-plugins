# Few-Shot Format Consistency & Bias QA (`superai-prompt-fewshot-qa`)

**English** | Pure Python 3.12 stdlib MCP plugin that audits few-shot prompt example sets for label distribution skew, recency/position bias, JSON output key drift, duplicate inputs, and token-length imbalance, plus balanced interleaving suggestions.

**中文** | 纯 Python 3.12 标准库 MCP 插件，审计少样本提示词示例集的类别偏斜、尾部近因顺序偏置、输出 JSON 字段漂移、重复样本与 Token 失衡，并提供均衡交错重排建议。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_label_balance` | Detect label skew, missing classes, and recency bias / 检测类别分布偏斜、缺失类与尾部近因偏置 |
| `check_example_formats` | Check JSON key parity and input/output format consistency / 检查示例间 JSON 键名与格式一致性 |
| `analyze_shot_tokens` | Measure token-length skew and budget share across shots / 统计各示例 Token 长度失衡与预算占比 |
| `reorder_balanced_shots` | Interleave examples round-robin to minimize recency bias / 轮转交错重排示例以降低顺序近因偏差 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_fewshot_qa --list-tools
python -m src.prompt_fewshot_qa --tool audit_label_balance --args '{"examples":[{"input":"a","output":"pos","label":"pos"},{"input":"b","output":"neg","label":"neg"}]}'
```
