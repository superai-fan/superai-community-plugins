# Seeded Phonotactic Fantasy Name Forge / 确定性音韵学角色与地名命名工坊

Pure Python 3.12 standard-library MCP plugin (`superai-story-name-forge`) for worldbuilders, writers, and game designers: deterministic phonotactic name generation across six cultural phoneme profiles, pronounceability & edit-distance collision auditing, and linked world rosters.

纯 Python 3.12 标准库实现的音韵学角色与地名命名工坊 MCP 插件，支持六大文化音系模板（精灵/北欧/帝国/大漠/海港/星航）、可复现随机种子、发音流畅度与撞名编辑距离审计，以及角色/城市/派系/神器联动名册生成。

## Tools / 工具列表

- `list_cultures`: Inspect all six built-in phonotactic profiles (`elven`, `nordic`, `imperial`, `desert`, `coastal`, `starfarer`) with sample syllable rules.
- `generate_names`: Produce unique, pronounceable names from a culture profile (or custom onset/vowel/coda sets) with optional surnames/epithets and deterministic seed.
- `score_pronounceability`: Score names for vowel ratio, max consonant run, length comfort, and detect near-duplicate collisions via Levenshtein distance.
- `forge_world_roster`: Create a complete worldbuilding naming roster of characters, places, factions, and artifacts from one reproducible seed.

## CLI Usage / 命令行用法

```bash
python -m src.story_name_forge --list-tools
python -m src.story_name_forge --tool generate_names --args '{"culture": "elven", "count": 8, "seed": 42}'
python -m src.story_name_forge --tool score_pronounceability --args '{"names": ["Lirael", "Thorn", "Krzptvx"]}'
python -m src.story_name_forge --tool forge_world_roster --args '{"culture": "nordic", "seed": 99}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
