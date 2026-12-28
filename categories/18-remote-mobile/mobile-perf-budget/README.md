# mobile-perf-budget

**Mobile App Size, Cold-Start & Frame Budgeter / 移动端包体冷启动与帧率预算器**

Pure Python 3.12 stdlib plugin that gates mobile performance metrics: module bundle breakdowns against install/OTA size limits, cold-start span traces identifying blocking main-thread stages, frame-time distributions against 60Hz (`16.67ms`), 90Hz (`11.11ms`), and 120Hz (`8.33ms`) budgets, and baseline regression diffs.

纯 Python 3.12 标准库插件：提供移动端性能预算门禁，支持包体模块占比与超额校验、冷启动阶段耗时与主线程阻塞分析、60Hz/90Hz/120Hz 帧率预算与卡顿率统计，以及基线回归比对。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_bundle_size` | Analyze module byte sizes by category against total/per-module limits and optional baseline snapshot. / 按类别统计模块包体大小，校验总包与分模块上限及基线增幅。 |
| `analyze_cold_start` | Evaluate cold-start timing spans, main-thread blockers, and total startup duration vs budget. / 评估冷启动阶段耗时、主线程阻塞项与启动预算达标情况。 |
| `audit_frame_budget` | Analyze frame-time samples (ms) against 60/90/120Hz targets computing p50/p95/p99 and jank rate. / 对照 60/90/120Hz 目标分析帧耗时分布，输出 p50/p95/p99 与掉帧卡顿率。 |
| `diff_perf_baselines` | Compare current vs baseline size, startup, and frame metrics and emit a pass/block regression gate. / 对比当前与基线版本的包体、启动与帧率指标，输出回归门禁结论。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_perf_budget --list-tools

python -m src.mobile_perf_budget --tool audit_frame_budget --args '{"frame_times_ms":[8.1,9.4,12.2,18.5,7.8],"target_hz":60}'
```

## Testing / 测试

```bash
python -m pytest -q
```
