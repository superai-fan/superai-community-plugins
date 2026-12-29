# Multi-Skill Trigger & Collision Auditor / 多技能触发词与路由冲突审计器

`superai-skill-router-lint` is a pure-stdlib MCP plugin for auditing skill/plugin `intent_tags` registries, detecting exact and fuzzy trigger collisions, checking user-intent coverage, and suggesting disambiguating tags.

本插件为纯 Python 3.12 标准库实现的多技能触发词审计器，用于检测 `intent_tags` 精确冲突与模糊重叠、评估用户意图覆盖率并提供消歧标签建议。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_registry` | Checks a list of skill manifests for exact duplicate triggers, generic stop-tags, tag-count limits, and pairwise Jaccard collisions. | 审计技能清单列表中的精确重名触发词、泛化标签、数量范围及两两 Jaccard 冲突。 |
| `check_intent_coverage` | Maps sample user intents to matching skills, flagging uncovered intents and ambiguous multi-hit ties. | 将样本用户意图映射至候选技能，标记未覆盖意图与多技能平票歧义。 |
| `suggest_disambiguation` | Recommends unique differentiating terms from summaries to split colliding skill pairs. | 从摘要文本中提取差异化关键词，帮助拆分发生碰撞的技能触发词。 |
| `compute_tag_matrix` | Reports tag reuse counts, category distribution, and registry trigger uniqueness score. | 输出触发词复用频次、分类分布与注册表整体唯一性得分。 |

## CLI Usage / 命令行用法

```bash
python -m src.skill_router_lint --list-tools
python -m src.skill_router_lint --tool audit_registry --args '{"skills":[{"id":"a","intent_tags":["pdf","report"]},{"id":"b","intent_tags":["pdf","chart"]}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
