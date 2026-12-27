# Chess PGN Opening, Accuracy & Phase Stats (`chess-pgn-stats`)

**国际象棋 PGN 开局阶段与战绩统计器** — Zero-dependency pure Python 3.12 MCP plugin for parsing multi-game PGN archives, aggregating ECO opening win/draw/loss splits, profiling game phases and move-count histograms, and spotting player repertoire gaps.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_pgn_collection` | Parse a multi-game PGN text into structured game headers, plies, results, and phase counts. | 将多盘 PGN 棋谱解析为结构化对局头、步数、赛果与阶段信息。 |
| `analyze_opening_stats` | Aggregate ECO code and opening win/draw/loss rates with repertoire weak-spot flags. | 按 ECO 与开局名称聚合胜平负率并标记短板开局。 |
| `compute_player_report` | Build a player-specific White vs Black scorecard, average length, and termination mix. | 生成指定棋手执白/执黑战绩、平均回合与终局方式报表。 |
| `render_stats_markdown` | Export opening and player analytics as a clean Markdown summary report. | 将开局与战绩分析结果渲染为简洁的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.chess_pgn_stats --list-tools
python -m src.chess_pgn_stats --tool analyze_opening_stats --args '{"pgn_text": "[Event \"Cup\"]\n[ECO \"C50\"]\n[Opening \"Italian Game\"]\n[Result \"1-0\"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 1-0"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
