# Technical RFC Spec Skill / 技术 RFC 方案技能包

Pure-Python 3.12 stdlib Technical RFC / Design Doc generator, completeness linter, open-question tracker, readiness scorer, and summary table builder.
纯 Python 3.12 标准库实现的技术 RFC 与设计文档生成、完整度检查、待决问题跟踪、就绪度评分与汇总表技能包。

- Homepage: <https://superai.fan/plugins/rfc-spec-skill>
- License: MIT

## Features / 核心功能

- **RFC Scaffolding**: Creates numbered `RFC-XXXX` Markdown docs with frontmatter, goals, non-goals, proposed design, alternatives matrix, rollout, security, observability, and open questions.
  **RFC 模板生成**：生成结构规范、章节齐全的技术方案模板。
- **Completeness Linting**: Validates required sections, metadata, ISO date, status values, TBD/TODO placeholders, and section depth.
  **完整度检查**：自动检测缺失章节、元数据错误与遗留占位符。
- **Open Question Tracking**: Extracts resolved/unresolved questions, flags unowned items, and detects approval blockers.
  **待决问题跟踪**：区分已决与待决问题并提示缺少责任人的阻塞项。
- **Readiness Scoring**: Produces a 0-100 review readiness score (`A`-`D`) and verdict (`ready_for_approval` / `needs_revision` / `draft_incomplete`).
  **就绪度评分**：评估评审就绪程度并输出改进建议。
- **Decision Summary Table**: Aggregates multiple RFCs into a Markdown summary table with status breakdown.
  **决策汇总表**：汇总多个 RFC 状态与待决问题统计。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `create_rfc` | Scaffold a structured Technical RFC Markdown document. |
| `lint_rfc` | Validate RFC sections, metadata, placeholders, and depth. |
| `track_open_questions` | Extract and audit resolved vs open questions from an RFC. |
| `score_readiness` | Score RFC review readiness and return prioritized fixes. |
| `build_decision_summary` | Render a Markdown summary table across multiple RFC records. |

## CLI Usage / 命令行用法

```bash
python -m src.rfc_spec_skill --list-tools
python -m src.rfc_spec_skill --tool create_rfc --args '{"title": "Unified audit event schema", "number": 4}'
```

## Python API Example / Python 调用示例

```python
from src.rfc_spec_skill import handle_tool

out = handle_tool("create_rfc", {"title": "Async webhook dispatcher", "existing_ids": ["RFC-0001"]})
print(out["ok"], out["result"]["rfc_id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
