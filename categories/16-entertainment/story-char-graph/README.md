# Novel Character Relationship & Scene Matrix (`story-char-graph`)

**小说人物关系图谱与出场矩阵工坊** — Zero-dependency pure Python 3.12 MCP plugin for analyzing novel/script character co-occurrence logs, computing degree centrality and affinity pairs, auditing POV/screen-time balance (Gini coefficient), and exporting Mermaid `graph LR` diagrams and Markdown appearance matrices.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_character_network` | Build co-occurrence weights, centrality ranking, top pairs, and isolated cast flags. | 计算人物同框权重、中心性排名、高频搭档与孤立角色。 |
| `audit_pov_balance` | Measure POV scene counts, share percentages, longest absence gaps, and Gini balance score. | 统计视角（POV）分布、最长缺席间隔与戏份基尼系数。 |
| `export_relationship_mermaid` | Generate a Mermaid `graph LR` relationship diagram with faction subgraphs and edge weights. | 导出带阵营子图与关系权重的 Mermaid 人物关系图。 |
| `export_scene_matrix_md` | Render a Markdown character-by-scene presence matrix with per-character totals. | 导出带出场合计的 Markdown 人物-场景出场矩阵。 |

## CLI Usage / 命令行用法

```bash
python -m src.story_char_graph --list-tools
python -m src.story_char_graph --tool analyze_character_network --args '{"scenes": [{"id": "ch1", "characters": ["Lin", "Kai"]}, {"id": "ch2", "characters": ["Lin", "Mei", "Kai"]}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
