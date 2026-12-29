# Category-Grid Trivia Board & Score Engine (`trivia-jeopardy`)

**分值题板问答竞赛主持与计分引擎** — Zero-dependency pure Python 3.12 MCP plugin for validating category-value quiz-show boards, rendering ASCII & standalone zero-CDN HTML boards, tracking multi-team score ledgers (including Daily Double wagers), and computing optimal final-round wagers.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_trivia_board` | Audit category/clue grid completeness, value ordering, duplicate clues, and Daily Double placement. | 校验分类分值题板完整性、分值递增、重复题目与翻倍题设置。 |
| `score_game_ledger` | Replay buzzing/wager events across teams to produce standings, streaks, accuracy, and tie flags. | 回放各队抢答与下注事件账本，输出实时排行、连对与平分标记。 |
| `recommend_final_wager` | Calculate strategic final-round wager bounds (cover bet, lockout check, trailing target). | 计算终局翻倍下注策略区间（锁定胜局与反超阈值）。 |
| `export_board_html` | Render a standalone zero-CDN HTML trivia board with answered cells dimmed. | 导出零外部 CDN 的 HTML 分值问答竞赛题板。 |

## CLI Usage / 命令行用法

```bash
python -m src.trivia_jeopardy --list-tools
python -m src.trivia_jeopardy --tool recommend_final_wager --args '{"scores": {"Team A": 12000, "Team B": 8000}, "player": "Team A"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
