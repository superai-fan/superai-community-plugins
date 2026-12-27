# Seeded Tabletop Encounter & Treasure Kit / 确定性跑团遭遇表与宝藏生成套件

Pure Python 3.12 standard-library MCP plugin (`superai-dungeon-loot-gen`) for generating reproducible tabletop RPG encounters, CR-scaled treasure hoards, level-appropriate traps, and standalone zero-CDN GM reference cards.

纯 Python 3.12 标准库实现的确定性跑团（TRPG）遭遇、宝藏堆与陷阱生成 MCP 插件，支持按队伍人数/等级与 XP/CR 预算自动平衡，可复现种子并导出零 CDN 的 HTML/Markdown 主持人速查卡。

## Tools / 工具列表

- `generate_encounter`: Build a biome-themed combat encounter balanced against party XP thresholds (`easy`, `medium`, `hard`, `deadly`) with group-size XP multipliers.
- `roll_treasure`: Roll a tier-scaled hoard of coins, gems/art objects, consumables, and rare relics with total gold-piece valuation.
- `generate_trap`: Generate a mechanical or arcane trap tuned to party level with trigger, detection/disarm DCs, save DC, and damage expression.
- `export_gm_card`: Combine encounter, loot, and trap into a standalone zero-CDN printable HTML card and Markdown block.

## CLI Usage / 命令行用法

```bash
python -m src.dungeon_loot_gen --list-tools
python -m src.dungeon_loot_gen --tool generate_encounter --args '{"party_level": 3, "party_size": 4, "difficulty": "medium", "biome": "dungeon", "seed": 42}'
python -m src.dungeon_loot_gen --tool roll_treasure --args '{"challenge_level": 5, "hoard": true, "seed": 7}'
python -m src.dungeon_loot_gen --tool generate_trap --args '{"party_level": 4, "severity": "dangerous", "seed": 19}'
python -m src.dungeon_loot_gen --tool export_gm_card --args '{"party_level": 3, "biome": "crypt", "seed": 99}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
