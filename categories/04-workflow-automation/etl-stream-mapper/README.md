# ETL Stream Mapper / 声明式数据流转换器

Pure-Python 3.12 stdlib declarative record transformation pipeline with schema validation, step-by-step lineage diff, and data quality reporting.
纯 Python 3.12 标准库声明式数据记录转换管道，提供 Schema 校验、逐步血缘差异预演与数据质量报告。

- Homepage: <https://superai.fan/plugins/etl-stream-mapper>
- License: MIT

## Features / 核心功能

- **11 Pure Record Transforms**: `select`, `rename`, `cast`, `default`, `coalesce`, `split`, `join`, `map_lookup`, `filter`, `dedupe`, and `aggregate`.
  **11 种纯函数转换算子**：覆盖筛选、重命名、类型转换、默认值、多字段回退合并、拆分、拼接、字典映射、条件过滤、去重与分组聚合。
- **Schema & Null-Rate Validation**: Checks field types, required/nullable flags, numeric bounds, enums, regex patterns, and maximum null rates.
  **Schema 与空值率校验**：支持类型、必填、可空、数值边界、枚举、正则及最大空值率检查。
- **Dry-Run Lineage Diff**: Shows added/removed fields, row-count changes, and sample before/after records at every pipeline stage.
  **血缘差异预演**：逐步对比每一步的字段增删、行数变化、拒收统计与样例快照。
- **Data Quality Report**: Emits completeness score, null-rate breakdown, duplicate summary, rejected rows with structured reasons, and remediation notes.
  **数据质量报告**：输出完整度评分、空值率明细、重复项统计、异常行及原因与改进建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `run_pipeline` | Execute a declarative transform chain with quarantine or strict error handling. |
| `validate_schema` | Validate records against a schema including null-rate thresholds. |
| `dry_run_lineage` | Dry-run a pipeline and return step-by-step field and row lineage diffs. |
| `quality_report` | Generate a data quality report with rejected rows, null rates, and score. |
| `preview_transform` | Preview a single transform step on sample records. |

## CLI Usage / 命令行用法

```bash
python -m src.etl_stream_mapper --list-tools
python -m src.etl_stream_mapper --tool run_pipeline --args '{"records": [{"id": "1", "amt": "12.5"}], "steps": [{"op": "cast", "fields": {"amt": "float"}}]}'
```

## Python API Example / Python 调用示例

```python
from src.etl_stream_mapper import handle_tool

out = handle_tool(
    "run_pipeline",
    {
        "records": [{"name": "alice", "raw": "10"}],
        "steps": [
            {"op": "rename", "mapping": {"raw": "amount"}},
            {"op": "cast", "fields": {"amount": "int"}},
        ],
    },
)
print(out["ok"], out["result"]["records"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
