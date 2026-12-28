# Agile Sprint Retro & Icebreaker Game Host (`kanban-retro-game`)

**敏捷迭代复盘与团队破冰活动主机** — Zero-dependency pure Python 3.12 MCP plugin for dealing retro formats & team icebreakers, running budget-enforced dot-voting tallies, clustering sticky notes into themes, and exporting clean Markdown/JSON action cards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `deal_retro_session` | Deal a structured retro board template and seeded bilingual icebreaker prompts. | 生成结构化复盘板模板与可复现双语破冰互动题目。 |
| `tally_dot_votes` | Tally participant dot votes with per-voter budget enforcement and tie ranking. | 按每人票数上限统计点投票结果并标识并列排名。 |
| `cluster_retro_notes` | Group sticky notes into shared themes via keyword overlap and surface top topics. | 基于关键词重合度自动聚类复盘便签并提取核心主题。 |
| `export_action_cards` | Validate and export follow-up action cards as structured Markdown and JSON. | 校验并导出复盘行动卡片的 Markdown 与 JSON 清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.kanban_retro_game --list-tools
python -m src.kanban_retro_game --tool deal_retro_session --args '{"format": "sailboat", "icebreaker_count": 2, "seed": 42}'
python -m src.kanban_retro_game --tool tally_dot_votes --args '{"votes": [{"voter": "alice", "item_id": "n1"}, {"voter": "bob", "item_id": "n1"}], "budget_per_voter": 3}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
