# MCP Concurrent Wave Planner / MCP 并发调用波次规划器

Pure-Python 3.12 stdlib dependency DAG planner for batching MCP tool calls into safe parallel execution waves with read/write conflict detection and speedup estimates.
纯 Python 3.12 标准库 MCP 工具调用并发波次规划器，自动识别读写资源冲突与显式依赖，生成安全并行波次并估算加速比。

- Homepage: <https://superai.fan/plugins/mcp-batch-planner>
- License: MIT

## Features / 核心功能

- **Read/Write Footprint Classification**: Infers read vs write access from explicit declarations or tool-name conventions (`get_`/`read_`/`list_` vs `write_`/`edit_`/`delete_`/`create_`).
  **读写足迹识别**：结合显式声明与工具命名约定自动区分读/写操作。
- **Conflict Detection**: Detects write-write (`WW`), read-after-write (`RAW`), and write-after-read (`WAR`) conflicts on overlapping resources (including prefix/wildcard paths) while respecting explicit `depends_on` edges.
  **资源冲突检测**：精准识别写写与读写冲突，同时支持显式 `depends_on` 前置依赖。
- **Safe Wave Scheduling**: Groups independent calls into parallel waves respecting optional `max_concurrency` limits and rejects dependency cycles.
  **安全并行波次编排**：按拓扑层生成并行波次，支持 `max_concurrency` 并发上限与环检测。
- **Speedup & Critical Path**: Compares serial total latency vs wave-scheduled makespan and reports estimated speedup ratio.
  **加速比与关键路径估算**：对比串行总耗时与并发波次总耗时。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `plan_execution_waves` | Partition MCP tool calls into safe parallel execution waves with speedup telemetry. |
| `detect_conflicts` | Inspect pairwise WW/RW resource conflicts across a list of tool calls. |
| `classify_call_access` | Infer read/write mode and resource footprint for each tool call. |
| `validate_dag` | Validate `depends_on` references and check for circular dependencies. |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_batch_planner --list-tools
python -m src.mcp_batch_planner --tool plan_execution_waves --args '{"calls": [{"id": "c1", "tool": "read_file", "resources": ["a.py"], "est_ms": 100}, {"id": "c2", "tool": "read_file", "resources": ["b.py"], "est_ms": 120}]}'
```

## Python API Example / Python 调用示例

```python
from src.mcp_batch_planner import handle_tool

calls = [
    {"id": "1", "tool": "read_file", "resources": ["doc.md"], "est_ms": 80},
    {"id": "2", "tool": "write_file", "resources": ["doc.md"], "est_ms": 100},
]
out = handle_tool("plan_execution_waves", {"calls": calls})
print(out["ok"], out["result"]["wave_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
