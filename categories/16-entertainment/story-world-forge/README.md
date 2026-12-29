# Interactive Worldbuilding & Lore Forge (`story-world-forge`)

**互动世界观与剧情设定工坊** — Zero-dependency pure Python 3.12 MCP plugin for lore continuity checking, branching story graph verification, chronological timeline queries, and standalone zero-CDN HTML/JSON lore wiki export.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_world_continuity` | Detect duplicate IDs, dangling links, lifespan anomalies, faction contradictions, and timeline cycles. | 检测重复 ID、悬空引用、角色生卒矛盾、阵营外交冲突及事件因果环。 |
| `verify_branching_story` | Verify reachability, dead-ends, dangling targets, soft-lock cycles, and missing state flags. | 校验分支剧情可达性、死胡同节点、悬空跳转、死循环软锁与状态标记。 |
| `query_lore_timeline` | Filter events, characters, and factions by year range, tag, faction, or character. | 按年份区间、标签、阵营或角色检索时间线、关系矩阵与生平摘要。 |
| `export_lore_wiki` | Export a standalone zero-CDN HTML lore wiki and normalized JSON index. | 导出零外部 CDN、单文件可离线浏览的 HTML 设定百科与 JSON 索引。 |

## CLI Usage / 命令行用法

```bash
python -m src.story_world_forge --list-tools
python -m src.story_world_forge --tool check_world_continuity --args '{"world": {"title": "Aether", "factions": [], "characters": [], "locations": [], "events": []}}'
python -m src.story_world_forge --tool verify_branching_story --args '{"story": {"start_node": "s1", "nodes": [{"id": "s1", "title": "Start", "choices": [{"label": "End", "target": "e1"}]}, {"id": "e1", "title": "Fin", "ending": true}]}}'
python -m src.story_world_forge --tool export_lore_wiki --args '{"world": {"title": "Aether", "factions": [], "characters": [], "locations": [], "events": []}}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
