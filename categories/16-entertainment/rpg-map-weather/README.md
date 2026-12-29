# Tabletop Campaign Calendar & Weather Sim (`rpg-map-weather`)

**跑团战役历法与动态天气事件模拟器** — Zero-dependency pure Python 3.12 MCP plugin for deterministic Markov-chain weather simulation across fantasy biomes & seasons, multi-moon phase tracking, expedition ration/water planning, and seeded tabletop encounter omen rolling.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_weather_forecast` | Generate a multi-day Markov-chain weather log with temperature bands and travel modifiers. | 按地形与季节运行马尔可夫链天气推演并输出温度与行军修正。 |
| `compute_moon_calendar` | Track custom dual-moon phases over N campaign days and flag full moons or alignments. | 计算自定义双月周期月相并标识满月与双月交汇夜。 |
| `plan_travel_rations` | Compute food, water, and pack-weight totals adjusted for party size, terrain, and heat. | 按队伍人数、天数、地形与高温消耗测算口粮水源与负重。 |
| `roll_campaign_omen` | Roll deterministic roadside encounters and environmental omens for a biome. | 为指定地形抽取可复现的旅途奇遇与环境征兆。 |

## CLI Usage / 命令行用法

```bash
python -m src.rpg_map_weather --list-tools
python -m src.rpg_map_weather --tool simulate_weather_forecast --args '{"days": 7, "biome": "temperate", "season": "autumn", "seed": 42}'
python -m src.rpg_map_weather --tool compute_moon_calendar --args '{"days": 14, "start_day": 1}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
