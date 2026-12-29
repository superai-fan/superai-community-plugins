# Narrative Prompt & Spread Story Oracle (`tarot-story-oracle`)

**创意写作灵感牌阵与故事签引擎** — Zero-dependency pure Python 3.12 MCP plugin for fiction brainstorming using deterministic archetype card spreads, trope combiners, plot twists, and character arc builders. Designed strictly for creative writing and tabletop narrative design (not real-world divination).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `draw_story_spread` | Draw a deterministic seeded narrative card spread (`three_card`, `five_card`, `hero_journey`, `conflict_web`). | 抽取可复现的叙事灵感牌阵（三张/五张/英雄之旅/冲突网）。 |
| `combine_tropes` | Combine genre tropes, settings, inciting incidents, and twists into story loglines. | 组合题材母题、舞台设定、激励事件与剧情反转生成一句话梗概。 |
| `build_character_arc` | Build a structured character arc prompt (want, need, flaw, catalyst, midpoint, climax). | 生成包含欲望、需求、缺陷、转折点与高潮的人物弧光卡片。 |
| `list_archetype_deck` | Browse or filter the 22 bilingual narrative archetype cards by dramatic theme. | 浏览或按主题筛选 22 张双语叙事原型卡组。 |

## CLI Usage / 命令行用法

```bash
python -m src.tarot_story_oracle --list-tools
python -m src.tarot_story_oracle --tool draw_story_spread --args '{"spread": "hero_journey", "genre": "sci-fi", "seed": 42}'
python -m src.tarot_story_oracle --tool combine_tropes --args '{"genre": "mystery", "count": 2, "seed": 7}'
python -m src.tarot_story_oracle --tool build_character_arc --args '{"character_name": "Lin", "genre": "wuxia", "seed": 99}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
