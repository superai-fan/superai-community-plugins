# Sequential vs Parallel Agent Latency Model (`superai-tool-latency-sim`)

**English** | Pure Python 3.12 stdlib MCP plugin that simulates serial vs DAG-parallel agent tool execution traces with retry-tail modeling, deterministic p50/p95 latency estimates, critical-path extraction, and speedup recommendations.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于模拟智能体工具链的串行与 DAG 并行执行延迟，支持重试长尾建模、确定性 p50/p95 分位估算、关键路径提取与并发加速优化建议。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `compare_execution_modes` | Compare serial vs DAG-parallel latency, speedup, and critical path / 对比串行与 DAG 并行延迟、加速比与关键路径 |
| `simulate_retry_tails` | Estimate p50/p95/p99 latency with retry backoff probability tails / 结合重试概率与退避模拟 p50/p95/p99 长尾延迟 |
| `find_critical_path` | Identify exact bottleneck steps and slack per tool node / 识别工具 DAG 关键路径瓶颈与节点松弛时间 |
| `recommend_parallel_batches` | Group independent tool steps into concurrency-capped waves / 按并发上限将独立工具步骤编排为并行批次 |

## CLI Usage / 命令行用法

```bash
python -m src.tool_latency_sim --list-tools
python -m src.tool_latency_sim --tool compare_execution_modes --args '{"steps":[{"id":"a","latency_ms":120},{"id":"b","latency_ms":180},{"id":"c","latency_ms":90,"depends_on":["a","b"]}]}'
```
