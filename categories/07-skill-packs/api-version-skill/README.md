# API Deprecation & Sunset Skill / API 弃用与下线技能包

Pure-Python 3.12 stdlib API deprecation lifecycle toolkit supporting RFC 8594 `Sunset`/`Deprecation` headers, notice-window planning, consumer impact auditing, and bilingual announcements.
纯 Python 3.12 标准库实现的 API 弃用与下线生命周期技能包。

- Homepage: <https://superai.fan/plugins/api-version-skill>
- License: MIT

## Features / 核心功能

- **RFC 8594 Header Builder**: Generates compliant `Deprecation`, `Sunset` (HTTP-date), and `Link` headers.
  **RFC 8594 响应头生成**：生成规范的弃用与下线响应头。
- **Sunset Timeline Planner**: Computes lifecycle milestones and validates minimum notice windows (`public`/`partner`/`internal`).
  **下线时间线规划**：校验最短兼容窗口并生成灰度断流演练节点。
- **Consumer Impact Matrix**: Summarizes migrated vs unmigrated callers, residual traffic, and outreach priorities.
  **调用方影响评估**：量化未迁移调用量与重点通知名单。
- **Migration Checklist**: Generates structured engineering and communication tasks.
  **迁移检查清单**：输出从发头到正式摘除的完整任务单。
- **Bilingual Announcements**: Exports crisp EN/ZH Markdown deprecation notices.
  **双语下线公告**：生成中英文开发者公告文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_deprecation_headers` | Build RFC 8594 Deprecation, Sunset, and Link headers. |
| `plan_sunset_timeline` | Plan milestones and verify minimum compatibility window. |
| `audit_consumer_impact` | Classify migrated vs unmigrated consumers and risk. |
| `build_migration_checklist` | Build a structured API retirement checklist. |
| `render_deprecation_notice` | Render a bilingual EN/ZH deprecation announcement. |

## CLI Usage / 命令行用法

```bash
python -m src.api_version_skill --list-tools
python -m src.api_version_skill --tool build_deprecation_headers --args '{"deprecation_date": "2026-12-01", "sunset_date": "2027-06-01"}'
```

## Python API Example / Python 调用示例

```python
from src.api_version_skill import handle_tool

out = handle_tool("plan_sunset_timeline", {"announce_date": "2026-12-01", "sunset_date": "2027-06-15", "tier": "public"})
print(out["ok"], out["result"]["window_compliant"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
