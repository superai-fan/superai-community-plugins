# RPG Quest Dependency & Branching Linter / RPG 任务链依赖与多结局可达性审计器

Pure Python 3.12 standard-library MCP plugin (`superai-quest-graph-lint`) for validating RPG quest dependency graphs, detecting circular prerequisites and item soft-locks, evaluating reward/playtime pacing, and exporting Mermaid flowcharts.

纯 Python 3.12 标准库实现的 RPG 任务链依赖与剧情分支审计 MCP 插件，支持循环依赖检测、多结局可达性验证、关键道具软锁排查、节奏与奖励曲线分析以及 Mermaid 流程图导出。

## Tools / 工具列表

- `audit_quest_dag`: Check quest graphs for duplicate IDs, missing prerequisite references, cycles, unreachable quests, and unreachable endings, returning topological order when acyclic.
- `check_item_softlocks`: Simulate iterative quest/item unlocks from starting inventory to flag unreachable key items, circular item gates, and unused reward items.
- `analyze_pacing`: Compute critical-path duration, depth-tier XP distribution, side-quest ratio, and high-fanout bottleneck quests.
- `export_mermaid`: Generate a Mermaid `flowchart` showing main quests, side quests, endings, dependency links, and optional key-item labels.

## CLI Usage / 命令行用法

```bash
python -m src.quest_graph_lint --list-tools
python -m src.quest_graph_lint --tool audit_quest_dag --args '{"quests": [{"id": "q1", "title": "Wake Up", "prereqs": []}, {"id": "q2", "title": "Ending", "prereqs": ["q1"], "is_ending": true}]}'
python -m src.quest_graph_lint --tool export_mermaid --args '{"quests": [{"id": "q1", "title": "Wake Up", "prereqs": []}, {"id": "q2", "title": "Ending", "prereqs": ["q1"], "is_ending": true}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
