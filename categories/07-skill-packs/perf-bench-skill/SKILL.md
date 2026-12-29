---
name: perf-bench-skill
description: Bilingual micro-benchmark and load-testing methodology review skill for auditing warm-up, variance/outliers, open- vs closed-loop generators, traffic mix, and regression gates.
---

# Benchmark & Load-Testing Review Skill / 基准测试与压测方法评审技能包

## When to Use / 适用场景
- Before trusting benchmark numbers in an RFC, optimization PR, or capacity-sizing plan.
- Designing reproducible load tests that avoid coordinated omission, cold-cache bias, or noisy-neighbor skew.
- 在性能评测、容量压测或性能优化 PR 评审前，校验预热、开闭环模型、方差稳定性与回归门禁。

## Workflow / 标准评审流程
1. **Audit Benchmark Design / 审计压测设计**: Call `audit_benchmark_design` to check warm-up cycles, open- vs closed-loop generator mode, coordinated-omission correction, realistic dataset/traffic mix, and environment isolation.
2. **Analyze Sample Variance / 分析延迟方差**: Call `analyze_latency_variance` on raw numeric timings to compute median, p95, p99, IQR, coefficient of variation (`cv_pct`), and IQR outliers.
3. **Evaluate Regression Gate / 评估回归门禁**: Call `evaluate_regression_gate` to compare baseline vs candidate p50/p95/p99 and throughput deltas against release limits.
4. **Build Checklist / 生成定制清单**: Call `build_load_test_checklist` for micro-benchmarks or distributed service load tests.
5. **Render Review Report / 输出评审报告**: Call `render_bench_review` to emit a Markdown methodology review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Warm-up discarded**: JIT, caches, and connection pools warmed before measurement begins.
- [ ] **Open-loop for SLAs**: Latency-SLA load tests use open-loop arrival rates (or coordinated-omission correction).
- [ ] **Variance reported**: Report median, p95, p99, and CV% — never a single mean.
- [ ] **Realistic workload**: Production-like payload sizes, cache hit ratios, and read/write mixes.
- [ ] **Automated regression gate**: Explicit delta caps on p95/p99 latency and throughput before merging.

## Example / 调用示例
```json
{
  "tool": "evaluate_regression_gate",
  "args": {
    "baseline": {"p50_ms": 12.0, "p95_ms": 38.0, "p99_ms": 62.0, "throughput_rps": 1200},
    "candidate": {"p50_ms": 12.5, "p95_ms": 40.0, "p99_ms": 66.0, "throughput_rps": 1180},
    "max_p95_regress_pct": 10.0,
    "max_throughput_drop_pct": 5.0
  }
}
```
