---
name: perf-triage-skill
description: Latency and throughput performance triage skill guiding USE/RED diagnostics, bottleneck hypothesis ranking, profiling checklists, benchmark delta verification, and Markdown triage memos. / 延迟与吞吐性能排障技能包，涵盖 USE/RED 诊断、假设排序、基准对比与排障备忘录生成。
---

# Performance Triage Skill / 性能排障技能包

Use this skill whenever investigating latency spikes, throughput plateaus, tail-latency regressions, or resource saturation.
在排查延迟抖动、吞吐瓶颈、长尾退化或资源打满问题时使用本技能。

## Diagnostic Frameworks / 诊断框架

- **RED (Services / 面向服务)**: Rate (QPS/RPS), Errors (ratio), Duration (p50/p95/p99 latency).
- **USE (Resources / 面向资源)**: Utilization (% busy), Saturation (queue depth/waits), Errors (OOM/timeouts/retries).

## Recommended Workflow / 推荐工作流

1. **Build USE/RED Checklist (`build_use_red_checklist`)**: Generate targeted checks for `latency`, `throughput`, `memory`, `cpu`, `io`, or `tail_spikes`.
2. **Rank Hypotheses (`rank_hypotheses`)**: Prioritize candidate bottlenecks by confidence, impact, and measurement ease so the cheapest disproving test runs first.
3. **Verify Benchmark Delta (`evaluate_benchmark_delta`)**: Compare baseline vs candidate metrics (p50/p95/p99, throughput, error rate) and classify `improved`, `neutral`, `regressed`, or `mixed`.
4. **Score Triage Completeness (`score_triage_completeness`)**: Ensure symptoms, signals, hypotheses, profiling steps, and verification targets are complete.
5. **Render Memo (`render_triage_memo`)**: Export a clean Markdown triage memo for review and follow-up tracking.

## Example / 示例

```python
from src.perf_triage_skill import handle_tool

delta = handle_tool(
    "evaluate_benchmark_delta",
    {
        "baseline": {"p95_ms": 220, "p99_ms": 480, "rps": 1200, "error_rate_pct": 0.2},
        "candidate": {"p95_ms": 140, "p99_ms": 290, "rps": 1600, "error_rate_pct": 0.1},
    },
)
print(delta["result"]["verdict"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- Optimizing code before measuring baseline RED/USE telemetry.
- Tracking only average latency while ignoring p95/p99 tail regressions.
- Changing multiple bottlenecks at once without isolated benchmark verification.
