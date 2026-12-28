# Podcast Publishing Cadence & Buffer Planner / 播客排期节奏与存稿缓冲规划器

`superai-podcast-sched-op` plans podcast recording/editing/QA/publish schedules, calculates runway buffer weeks, simulates holiday blackout slips, and identifies production bottlenecks using pure Python stdlib.

`superai-podcast-sched-op` 基于纯 Python 标准库规划播客录制/剪辑/质检/发布排期，测算存稿缓冲周数、模拟节假日顺延影响并识别制作流程瓶颈。

## Tools / 工具列表

1. **`build_publish_schedule`**: Generate an episode production calendar working backward from each publish date (record, edit, QA, publish) across `weekly`, `biweekly`, or `monthly` cadences.
   - 从发布日期倒推录制、剪辑、质检与发布里程碑，生成 Markdown 排期表。
2. **`audit_buffer_runway`**: Compute current banked-episode buffer weeks, burn/refill delta, exhaustion risk, and recommended batch-recording count.
   - 计算当前存稿缓冲周数、净增减速率、断更风险日期与建议补录期数。
3. **`simulate_holiday_slip`**: Evaluate how holiday blackout dates affect upcoming publish slots and emit shifted publish dates without losing cadence alignment.
   - 评估节假日停工窗口对即将发布排期的冲击，输出顺延后的发布日历。
4. **`find_pipeline_bottlenecks`**: Inspect per-stage turnaround days (`record`, `edit`, `qa`, `assets`) across episodes to locate the slowest stage and owner overload.
   - 统计各制作阶段耗时与积压，识别最慢瓶颈环节。

## CLI Usage / 命令行用法

```bash
python -m src.podcast_sched_op --list-tools
python -m src.podcast_sched_op --tool audit_buffer_runway --args '{"banked_episodes": 3, "cadence": "weekly", "produce_per_month": 3.0}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```
