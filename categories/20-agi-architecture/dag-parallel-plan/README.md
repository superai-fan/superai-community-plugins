# Parallel Tool-Call Wave & Dependency Planner / 并行工具调用波次与依赖调度器

`superai-dag-parallel-plan` is a pure-stdlib MCP plugin for partitioning agent tool-call DAGs into maximum-parallelism execution waves while enforcing read/write resource locks.

本插件为纯 Python 3.12 标准库实现的并行工具调用调度器，支持显式依赖与读写锁冲突检测、最大并发波次划分、加速比计算与 Mermaid 波次图渲染。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `plan_parallel_waves` | Partitions tool calls into ordered execution waves honoring `deps`, `reads`/`writes` resource locks, and `max_concurrency`. | 按显式依赖、读写资源锁与最大并发上限将工具调用划分为有序并行波次。 |
| `detect_resource_conflicts` | Lists pairwise read-write and write-write conflicts across planned tool calls sharing the same resource key. | 列出共享资源键的工具调用间的读写与写写冲突对。 |
| `estimate_speedup` | Compares serial vs parallel wave makespan, Amdahl-style effective speedup, and critical-path latency. | 对比串行与并行波次总耗时，输出加速比、并发度与关键路径估计。 |
| `render_waves_mermaid` | Renders execution waves as Mermaid subgraphs showing parallel lanes and inter-wave dependencies. | 将并行波次渲染为带子图泳道与波次依赖关系的 Mermaid 流程图。 |

## CLI Usage / 命令行用法

```bash
python -m src.dag_parallel_plan --list-tools
python -m src.dag_parallel_plan --tool plan_parallel_waves --args '{"calls":[{"id":"c1","tool":"read_a","reads":["doc_a"],"duration_ms":100},{"id":"c2","tool":"read_b","reads":["doc_b"],"duration_ms":120}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
