# Architecture Decision Record Skill / 架构决策记录技能包

Pure-Python 3.12 stdlib ADR workflow toolkit supporting MADR and Nygard templates, lifecycle management, trade-off validation, graph audits, and index generation.
纯 Python 3.12 标准库实现的架构决策记录（ADR）工作流技能包，支持 MADR/Nygard 模板、状态机管理、权衡矩阵校验、替代关系图审计及索引生成。

- Homepage: <https://superai.fan/plugins/adr-arch-skill>
- License: MIT

## Features / 核心功能

- **MADR & Nygard Creation**: Auto-increments `ADR-XXXX` numbering, builds frontmatter/metadata, drivers, options, trade-off matrix, and consequences.
  **双模板创建**：自动分配编号并生成 MADR 或 Nygard 规范文档与权衡矩阵。
- **Structure & Quality Validation**: Checks required sections, status validity, ISO dates, ID consistency, and trade-off matrix completeness with a 0-100 score.
  **结构与质量校验**：评估必填章节、日期、状态与权衡矩阵完整度并打分。
- **Status Lifecycle Enforcement**: Validates transitions (`proposed`/`accepted`/`deprecated`/`superseded`/`rejected`), updates `superseded_by`, and appends changelog entries.
  **生命周期状态机**：强制合法状态流转并自动追加变更记录。
- **Supersession Graph Audit**: Detects broken links, asymmetric `supersedes`/`superseded_by` links, cycles, duplicates, and resolves active decision chains.
  **替代关系图审计**：检测断链、单向引用、环路与孤立替代节点。
- **Index & Changelog Rendering**: Generates a Markdown index table, status summary, active decision map, and chronological changelog.
  **索引与变更日志**：输出结构化 ADR 索引表与演进时间线。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `create_adr` | Generate a numbered MADR or Nygard ADR Markdown document. |
| `validate_adr` | Parse and score an ADR document against required sections and trade-off matrix rules. |
| `transition_status` | Apply a validated status transition and append a changelog entry. |
| `analyze_graph` | Audit supersession/related links for broken references, asymmetry, and cycles. |
| `render_index` | Render an ADR index table, status breakdown, and chronological changelog. |

## CLI Usage / 命令行用法

```bash
python -m src.adr_arch_skill --list-tools
python -m src.adr_arch_skill --tool create_adr --args '{"title": "Use protobuf for internal RPC", "existing_ids": ["ADR-0001"]}'
```

## Python API Example / Python 调用示例

```python
from src.adr_arch_skill import handle_tool

out = handle_tool(
    "create_adr",
    {"title": "Adopt event sourcing for audit log", "template": "nygard", "date": "2026-12-10"},
)
print(out["ok"], out["result"]["adr_id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
