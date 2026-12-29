# Performance Triage Skill / 性能排障技能包

Pure-Python 3.12 stdlib latency/throughput performance triage toolkit with USE/RED checklists, hypothesis ranking, benchmark comparison, and Markdown memo rendering.
纯 Python 3.12 标准库实现的延迟与吞吐性能排障技能包。

- Homepage: <https://superai.fan/plugins/perf-triage-skill>
- License: MIT

## Features / 核心功能

- **USE/RED Diagnostic Checklists**: Tailored checks for `latency`, `throughput`, `memory`, `cpu`, `io`, and `tail_spikes`.
  **USE/RED 诊断清单**：按症状生成面向服务与资源的排查项。
- **Hypothesis Ranking**: Scores candidate bottlenecks by confidence, expected impact, and ease of measurement.
  **假设优先级排序**：先验证成本最低、收益最大的瓶颈假设。
- **Benchmark Delta Evaluator**: Compares baseline vs candidate p50/p95/p99, throughput, error rate, and resource usage.
  **基准对比评估**：自动判定性能改善、退化或混合变化。
- **Completeness Scoring**: Validates triage memos include quantified symptoms, signals, profiling steps, and verification targets.
  **完整度评分**：检查排障依据与验证闭环。
- **Triage Memo Export**: Renders a structured Markdown performance triage memo.
  **排障备忘录导出**：输出规范 Markdown 文档。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_use_red_checklist` | Build USE/RED checks for a specific performance symptom. |
| `rank_hypotheses` | Rank bottleneck hypotheses by confidence, impact, and measurement ease. |
| `evaluate_benchmark_delta` | Compare baseline vs candidate benchmark metrics. |
| `score_triage_completeness` | Score completeness of a performance triage record. |
| `render_triage_memo` | Render a Markdown performance triage memo. |

## CLI Usage / 命令行用法

```bash
python -m src.perf_triage_skill --list-tools
python -m src.perf_triage_skill --tool build_use_red_checklist --args '{"symptom": "tail_spikes"}'
```

## Python API Example / Python 调用示例

```python
from src.perf_triage_skill import handle_tool

out = handle_tool("build_use_red_checklist", {"symptom": "latency"})
print(out["ok"], len(out["result"]["red_checks"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
