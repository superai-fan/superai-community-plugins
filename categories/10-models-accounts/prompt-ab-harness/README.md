# Prompt A/B Eval Harness / 提示词 A/B 评测工具

Pure-Python 3.12 stdlib offline harness for rendering parameterized prompt variants, scoring model outputs against deterministic rubrics, and computing statistical A/B comparisons.
纯 Python 3.12 标准库离线提示词 A/B 评测工具，支持参数化变体渲染、确定性评分准则打分、胜平负矩阵及配对显著性统计。

- Homepage: <https://superai.fan/plugins/prompt-ab-harness>
- License: MIT

## Features / 核心功能

- **Safe Template Rendering**: Renders `{{var}}` and `{var}` prompt templates with strict missing-variable checks and length/token telemetry.
  **安全模板渲染**：支持 `{{var}}` 与 `{var}` 变量替换、缺失变量检查及字符/Token 估算。
- **Deterministic Rubric Scoring**: Supports `exact`, `contains_all`, `contains_any`, `regex`, `json_schema`, `length_range`, `forbidden_terms`, and `token_efficiency` checks.
  **确定性评分准则**：支持精确匹配、关键词必含/任含、正则匹配、JSON Schema 子集校验、长度区间、禁用词检查与 Token 效率评分。
- **Win/Tie/Loss & Statistical Tests**: Computes pairwise win/tie/loss matrix, mean score deltas, exact two-sided paired sign test p-values, and seeded bootstrap confidence intervals.
  **胜平负矩阵与统计检验**：计算两两胜平负统计、均分差、精确双侧配对符号检验 p 值及可复现 Bootstrap 置信区间。
- **Case Diagnostics**: Surfaces per-case regressions and improvements between baseline and challenger variants.
  **用例级诊断**：输出基线与候选变体在每条用例上的退化与提升明细。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `render_variants` | Render prompt template variants over a dataset of variable maps. |
| `score_output` | Score a single output string against a list of deterministic rubric checks. |
| `compare_variants` | Compare two or more variants over paired cases with win/tie/loss matrix and stats. |
| `compute_stats` | Run paired sign test and seeded bootstrap CI on paired score arrays. |
| `export_report` | Format a comparison result as concise Markdown summary report. |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_ab_harness --list-tools
python -m src.prompt_ab_harness --tool score_output --args '{"output": "Answer: 42", "rubric": [{"type": "regex", "pattern": "\\b42\\b", "weight": 1.0}]}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_ab_harness import handle_tool

out = handle_tool(
    "compare_variants",
    {
        "cases": [{"id": "c1", "rubric": [{"type": "contains_all", "terms": ["ok"]}]}],
        "outputs": {"A": {"c1": "status: ok"}, "B": {"c1": "status: fail"}},
    },
)
print(out["ok"], out["result"]["leaderboard"][0]["variant"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
