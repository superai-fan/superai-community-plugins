# Swiss & Round-Robin Tournament Engine (`elo-tourney-mgr`)

**瑞士轮与循环赛对阵积分引擎** — Zero-dependency pure Python 3.12 MCP plugin for Berger Round-Robin scheduling, Swiss-system pairing with rematch avoidance, Buchholz / Sonneborn-Berger standings, and Elo rating updates.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_round_robin` | Generate a complete Berger circle-method schedule with optional double round-robin and byes. | 基于伯格轮转法生成单/双循环赛赛程并处理轮空。 |
| `generate_swiss_pairings` | Compute next-round Swiss pairings using score groups, rematch avoidance, and bye assignment. | 按积分组生成瑞士轮配对，自动规避重逢并平衡轮空。 |
| `compute_standings` | Compute standings with points, W/D/L, Buchholz, Sonneborn-Berger, and head-to-head tiebreakers. | 计算积分榜、胜平负及 Buchholz / Sonneborn-Berger 破平分。 |
| `update_elo_ratings` | Batch-update player Elo ratings with expected scores, K-factor deltas, and upset detection. | 批量计算 Elo 期望得分、等级分变动与冷门对局标记。 |

## CLI Usage / 命令行用法

```bash
python -m src.elo_tourney_mgr --list-tools
python -m src.elo_tourney_mgr --tool generate_round_robin --args '{"players": ["Alice", "Bob", "Carol", "Dave"]}'
python -m src.elo_tourney_mgr --tool update_elo_ratings --args '{"ratings": {"Alice": 1500, "Bob": 1500}, "matches": [{"a": "Alice", "b": "Bob", "score_a": 1}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
