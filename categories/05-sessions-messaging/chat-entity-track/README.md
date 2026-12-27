# Chat Entity Track / 对话实体与属性追踪

Pure Python 3.12 stdlib multi-turn entity-coreference and state ledger. Extracts people, organizations, projects, versions, and dates across conversation turns, resolves caller-supplied aliases, builds mention timelines, and flags attribute drift.

纯 Python 3.12 标准库实现的多轮对话实体共指与状态账本插件。提取人物、组织、项目、版本与日期，支持别名归并、提及时间线生成与跨轮次属性漂移检测。

## Features / 功能特性

- **Entity Extraction / 实体提取**: Mines `@mentions`, project/org names, SemVer strings, and ISO/relative dates across EN/ZH turns.
- **Alias Resolution / 别名消解**: Maps abbreviations, nicknames, and alternate casing to canonical entity IDs.
- **Mention Timeline / 提及时间线**: Tracks first seen, last seen, turn indexes, and mention frequency per canonical entity.
- **Attribute Drift Detection / 属性漂移检测**: Audits key-value updates (`status`, `version`, `owner`, `date`, `budget`) across turns and flags conflicting mutations.
- **Ledger Report / 账本报告**: Exports Markdown summaries or structured JSON ledgers.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_turn_entities` | Extract typed entities from multi-turn messages / 提取多轮消息中的分类实体 |
| `resolve_entity_aliases` | Canonicalize entity mentions using an alias map / 基于别名映射归并规范实体 |
| `build_mention_timeline` | Build per-entity turn timeline and counts / 生成实体提及时间线与频次 |
| `detect_attribute_drift` | Flag cross-turn attribute mutations and conflicts / 检测跨轮实体属性变更与漂移 |
| `render_entity_ledger` | Render Markdown or JSON entity state ledger / 输出 Markdown 或 JSON 实体账本 |

## CLI Usage / 命令行用法

```bash
python -m src.chat_entity_track --list-tools
python -m src.chat_entity_track --tool extract_turn_entities --args '{"turns":[{"role":"pm","text":"@Alice scheduled Atlas v2.1 release for 2026-12-30."}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "detect_attribute_drift",
    {
        "updates": [
            {"turn": 1, "entity": "Atlas", "attribute": "release_date", "value": "2026-12-20"},
            {"turn": 4, "entity": "Atlas", "attribute": "release_date", "value": "2026-12-30"},
        ]
    },
)
print(out["result"]["drift_count"], out["result"]["drifts"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
