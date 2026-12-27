# Bulk Import Wave Planner / 批量数据导入分片规划器

Pure-Python 3.12 stdlib bulk data migration planner with foreign-key wave ordering, row/byte chunking, error budgets, checkpoint offsets, and runbook export.
纯 Python 3.12 标准库批量数据迁移规划器，支持外键依赖波次排序、行/字节双约束分片、错误预算、检查点偏移与手册导出。

- Homepage: <https://superai.fan/plugins/bulk-import-plan>
- License: MIT

## Features / 核心功能

- **FK Topological Waves**: Orders parent/child tables into safe parallel import waves and detects cycles or missing parents.
  **外键拓扑波次**：按父子表外键依赖编排安全并行波次并检测循环与缺失引用。
- **Row & Byte Batch Chunking**: Sizes chunks under both `max_batch_rows` and `max_batch_mb` with resumable offsets.
  **行/字节双上限分片**：兼顾行数与体积上限生成可续跑批次偏移。
- **Error-Budget Guardrails**: Computes exact max tolerated failed rows before halting an import table.
  **错误预算护栏**：计算单表允许的最大失败行数与熔断阈值。
- **Runtime Forecast & Runbook**: Estimates parallel-wave wall-clock duration and renders a Markdown migration runbook.
  **耗时预测与手册导出**：测算总完工耗时并输出 Markdown 导入执行手册。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `order_import_waves` | Order tables into FK dependency waves and detect cycles. |
| `plan_table_chunks` | Compute row/byte-bounded batch sizes, offsets, and checkpoints. |
| `compute_error_budget` | Calculate max tolerated failed rows per table. |
| `estimate_total_import` | Estimate wave-by-wave wall-clock runtime and total bytes. |
| `emit_import_runbook` | Generate a structured Markdown and JSON bulk-import runbook. |

## CLI Usage / 命令行用法

```bash
python -m src.bulk_import_plan --list-tools
python -m src.bulk_import_plan --tool order_import_waves --args '{"tables": [{"name": "users", "rows": 1000}, {"name": "orders", "rows": 5000, "depends_on": ["users"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.bulk_import_plan import handle_tool

tables = [{"name": "users", "rows": 10000, "avg_row_bytes": 512}, {"name": "orders", "rows": 50000, "avg_row_bytes": 256, "depends_on": ["users"]}]
out = handle_tool("estimate_total_import", {"tables": tables, "write_rps": 500})
print(out["ok"], out["result"]["total_minutes"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
