# Esports & League Seeding & Tiebreak Lab (`bracket-seeding`)

**电竞联赛分组抽签与平分加赛工坊** — Zero-dependency pure Python 3.12 MCP plugin for snake/pot group draws with regional separation checks, head-to-head + map-differential tiebreak resolution, and seeded single-elimination playoff bracket generation with automatic byes.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `draw_league_groups` | Draw balanced groups using snake seeding or seeded pot draws with region separation. | 使用蛇形或分档抽签生成均衡小组并检查同赛区回避。 |
| `resolve_group_tiebreaks` | Rank group standings using points, head-to-head mini-league, map diff, and wins. | 按积分、胜负小循环、净胜局与胜场自动解算小组排名与加赛。 |
| `project_playoff_bracket` | Build a standard 1-vs-N single-elimination bracket with automatic byes and round names. | 生成标准 1-vs-N 单败淘汰赛对阵树并自动处理轮空席位。 |
| `audit_group_fairness` | Evaluate rating spread, mean variance, and regional clash count across groups. | 评估分组平均战力方差、强弱跨度与同赛区冲突数量。 |

## CLI Usage / 命令行用法

```bash
python -m src.bracket_seeding --list-tools
python -m src.bracket_seeding --tool project_playoff_bracket --args '{"seeds": ["T1", "T2", "T3", "T4", "T5", "T6"]}'
python -m src.bracket_seeding --tool draw_league_groups --args '{"teams": [{"name": "A1", "rating": 1800, "region": "NA"}, {"name": "B1", "rating": 1750, "region": "EU"}, {"name": "C1", "rating": 1700, "region": "APAC"}, {"name": "D1", "rating": 1650, "region": "CN"}], "group_count": 2}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
