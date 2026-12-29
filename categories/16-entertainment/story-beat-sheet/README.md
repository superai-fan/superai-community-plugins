# Screenplay & Novel Beat-Sheet Pacing Lab (`story-beat-sheet`)

**剧本与小说节拍表节奏结构工坊** — Zero-dependency pure Python 3.12 MCP plugin for mapping scenes onto Save-the-Cat (15 beats), Three-Act, or Hero's Journey structures, auditing act-proportion drift and sagging middles, analyzing tension arcs, and exporting zero-CDN HTML/SVG beat-sheet boards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `get_beat_template` | Return beat definitions and ideal percentage targets for `save_the_cat`, `three_act`, or `hero_journey`. | 获取救猫咪、三幕剧或英雄之旅标准节拍模板与占比目标。 |
| `audit_story_pacing` | Map story scenes to beats and detect missing beats, position drift, sagging middle, and weak climax. | 映射场景并检测缺失节拍、位置偏移、中段塌陷与高潮偏弱。 |
| `analyze_tension_arc` | Compute tension curve stats, ASCII sparkline, climax placement, and rising/falling stretches. | 计算张力曲线统计、ASCII 趋势图、高潮位置与起伏节奏。 |
| `export_beat_sheet_html` | Render a zero-CDN HTML beat-sheet board with inline SVG tension curve. | 导出内嵌 SVG 张力曲线的零外部 CDN HTML 节拍看板。 |

## CLI Usage / 命令行用法

```bash
python -m src.story_beat_sheet --list-tools
python -m src.story_beat_sheet --tool get_beat_template --args '{"template": "save_the_cat", "total_pages": 110}'
python -m src.story_beat_sheet --tool analyze_tension_arc --args '{"scenes": [{"title": "Open", "tension": 3}, {"title": "Mid", "tension": 7}, {"title": "Climax", "tension": 10}, {"title": "End", "tension": 2}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
