# JSON Repair Diff Tracker / JSON 修复故障趋势追踪器

Offline structured LLM output failure-class tracker built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线结构化输出故障分类与版本趋势追踪插件，零网络依赖。

## Features / 核心功能

- Classify malformed LLM JSON outputs into canonical failure classes (`markdown_fence`, `prose_wrapper`, `truncated_json`, `trailing_comma`, `single_quotes`, `unquoted_keys`, `python_literals`, `type_mismatch`, `missing_required`).
- Summarize failure distributions, valid-output rates, and dominant recurring root causes across sample sets.
- Compare baseline vs candidate model revisions to surface per-class regressions, improvements, and net health deltas.
- Generate prioritized remediation plans tailored to the highest-impact failure classes.

- 将畸形 LLM JSON 输出自动归类为标准故障类型（代码围栏、前后缀说明、截断、尾随逗号、单引号、未加引号键、Python 字面量、类型不匹配、缺少必填字段）。
- 统计故障分布、合法输出率与高频主导根因。
- 对比基线与候选模型版本，计算各类故障增减差值与回归/改善标签。
- 按影响权重生成结构化修复优先级清单。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `classify_failure` | Categorize a single raw LLM output against JSON syntax and optional flat schema. | 对单条模型输出进行 JSON 语法与可选扁平 Schema 故障归类。 |
| `summarize_failures` | Aggregate failure classes and valid rate across a batch of outputs. | 聚合批量输出样本的故障分布与合法率。 |
| `compare_revisions` | Diff failure-class rates between baseline and candidate model revisions. | 对比基线与候选模型版本的故障类别率变化与回归情况。 |
| `build_remediation_plan` | Rank recommended prompt/decoder/schema fixes by failure frequency. | 按故障频次生成排序后的修复行动清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.json_repair_diff --list-tools
python -m src.json_repair_diff --tool classify_failure --args '{"raw_text": "```json\n{\"ok\": true,}\n```"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compare_revisions",
    {
        "baseline_samples": [{"raw_text": "{'status': 'ok'}"}],
        "candidate_samples": [{"raw_text": "{\"status\": \"ok\"}"}],
    },
)
assert res["ok"] is True
print(res["result"]["verdict"], res["result"]["valid_rate_delta"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
