# Spaced Review Deck / 间隔重复记忆调度器

Pure-Python 3.12 stdlib SM-2 and FSRS-inspired spaced-repetition scheduler for long-term memory cards.
纯 Python 3.12 标准库离线间隔重复记忆调度插件，支持 SM-2 与类 FSRS 遗忘曲线模型。

- Homepage: <https://superai.fan/plugins/spaced-review-deck>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Dual Scheduling Models**: Supports classic SM-2 (grades `0..5`) and FSRS-lite (`1=again, 2=hard, 3=good, 4=easy`) with stability, difficulty, and ease factor tracking.
  **双调度模型**：支持经典 SM-2 与类 FSRS 评分，追踪复习间隔、简易度、稳定性与难度。
- **Retrievability Decay**: Uses a power-law forgetting curve `R(t, S) = (1 + t / (9 * S))^-1` to estimate recall probability and optimal review intervals.
  **可提取度曲线**：基于幂律遗忘曲线评估当前回忆概率并反推最佳复习天数。
- **Budget-Capped Due Queues**: Ranks overdue and urgent cards under configurable daily review and new-card budgets.
  **预算受限复习队列**：按逾期紧迫度与可提取度排序，严格控制每日复习与新卡上限。
- **Forecast & Mastery Analytics**: Projects upcoming N-day review load and computes per-deck mastery, mature ratio, retention, and at-risk cards.
  **负载预测与掌握度分析**：预测未来 N 天复习量，统计成熟率、平均留存率与高风险卡片。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `schedule_review` | Apply a review rating to a card and return the updated scheduling state. |
| `build_due_queue` | Build a prioritized due queue capped by daily review and new-card budgets. |
| `forecast_load` | Forecast upcoming daily review load and peak backlog days over N days. |
| `deck_stats` | Compute mastery, retention, status counts, and at-risk cards per deck. |
| `compute_retrievability` | Compute retrievability curve points and optimal next review day. |

## CLI Usage / 命令行用法

```bash
python -m src.spaced_review_deck --list-tools
python -m src.spaced_review_deck --tool compute_retrievability --args '{"stability": 10, "elapsed_days": 5, "target_retention": 0.9}'
```

## Python API Example / Python 调用示例

```python
from src.spaced_review_deck import handle_tool

card = {"card_id": "c1", "front": "What is RRF?", "deck": "search", "reps": 1, "interval_days": 3, "ease_factor": 2.5, "stability": 3.0}
out = handle_tool("schedule_review", {"card": card, "rating": 3, "algorithm": "fsrs_lite", "review_date": "2026-12-20"})
print(out["ok"], out["result"]["card"]["due_date"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
