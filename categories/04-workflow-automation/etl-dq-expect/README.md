# ETL Data-Quality Expectations (`superai-etl-dq-expect`)

Pure-stdlib declarative tabular data-quality expectation evaluator inspired by Great Expectations.

纯标准库声明式表格数据质量断言评估器，提供空值率、唯一性、范围、正则、枚举与新鲜度校验能力。

## Features / 功能特性

- **Expectation Suite Evaluation / 断言套件评估**: Runs `not_null`, `max_null_rate`, `unique`, `between`, `in_set`, `regex_match`, `min_row_count`, `max_row_count`, `column_exists`, and `freshness_max_age_sec` rules.
- **Column Profiler / 列画像统计**: Summarizes null rates, distinct counts, min/max numeric bounds, and inferred value types.
- **Weighted Scorecard / 加权评分卡**: Computes criticality-weighted pass scores, severity breakdowns, and gate verdicts (`pass` / `warn` / `fail`).
- **Freshness Check / 新鲜度校验**: Compares latest record timestamp against reference time and allowed lag SLA.
- **Suite Linter / 套件审计**: Flags duplicate rules, missing weights, unvalidated key columns, and overly permissive thresholds.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_suite` | Execute a list of DQ expectations on tabular rows | 对表格数据行执行数据质量断言套件 |
| `profile_dataset` | Compute per-column null, uniqueness, and range stats | 计算各列空值率、唯一度与取值范围 |
| `check_freshness` | Verify dataset freshness against a max-age SLA | 校验数据集时间戳新鲜度 SLA |
| `score_quality_gate` | Produce a weighted pass/warn/fail quality scorecard | 生成加权数据质量门禁评分卡 |
| `lint_expectation_suite` | Audit expectation rules for gaps and conflicts | 审计断言规则中的缺失与冲突 |

## CLI Usage / 命令行用法

```text
python -m src.etl_dq_expect --list-tools
python -m src.etl_dq_expect --tool profile_dataset --args '{"rows":[{"id":1,"amt":12.5},{"id":2,"amt":null}]}'
```

## Python API Example / Python 调用示例

```python
from etl_dq_expect import handle_tool

rows = [{"id": 1, "status": "ok", "amount": 42.0}, {"id": 2, "status": "ok", "amount": 18.5}]
suite = [
    {"type": "unique", "column": "id"},
    {"type": "in_set", "column": "status", "values": ["ok", "pending"]},
    {"type": "between", "column": "amount", "min": 0, "max": 100},
]
print(handle_tool("evaluate_suite", {"rows": rows, "expectations": suite})["result"]["passed"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
