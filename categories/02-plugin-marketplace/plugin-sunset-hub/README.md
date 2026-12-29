# Plugin Sunset Hub / 插件下线与迁移看板

Pure-Python 3.12 stdlib marketplace plugin EOL tracker, redirect-chain resolver, migration progress calculator, and archive gate evaluator.
纯 Python 3.12 标准库离线插件下线管理插件，支持宽限期跟踪、重定向链扁平化、迁移进度统计与归档门禁评估。

- Homepage: <https://superai.fan/plugins/plugin-sunset-hub>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **EOL Registry Validation**: Check ISO EOL dates, grace windows, valid statuses, and replacement slugs across retiring plugins.
  **下线登记校验**：校验下线日期、宽限期天数、状态值与替代标识。
- **Migration Progress**: Measure per-plugin and overall consumer migration percentages with remaining user counts.
  **迁移进度统计**：汇总单插件与全市场迁移率及剩余用户数。
- **Redirect Chain Resolver**: Flatten replacement chains (`a -> b -> c` into `a -> c`) while catching cycles and dangling targets.
  **重定向链解析**：扁平化替代链并识别循环或悬空跳转。
- **Archive Gate & Dashboard**: Classify items into `ready_to_archive`, `active_grace`, `extend_grace`, or `blocked_low_migration` and render bilingual Markdown.
  **归档门禁与看板**：评估归档就绪性并输出双语看板。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_sunset_registry` | Validate EOL plugin entries, dates, statuses, and redirect metadata. |
| `compute_migration_progress` | Compute per-plugin and aggregate consumer migration percentages. |
| `resolve_redirect_map` | Flatten replacement slug chains and flag cycles or dangling targets. |
| `evaluate_eol_gates` | Determine archive readiness gates relative to `as_of_date`. |
| `render_sunset_dashboard` | Render a bilingual EN/ZH Markdown EOL and migration dashboard. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_sunset_hub --list-tools
python -m src.plugin_sunset_hub --tool compute_migration_progress --args '{"entries": [{"slug": "old-a", "migrated_users": 80, "total_users": 100}]}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_sunset_hub import handle_tool

entries = [{"slug": "old-a", "eol_date": "2027-01-10", "grace_days": 30, "replacement_slug": "new-a", "migrated_users": 95, "total_users": 100}]
out = handle_tool("evaluate_eol_gates", {"entries": entries, "as_of_date": "2027-01-01"})
print(out["ok"], out["result"]["entries"][0]["gate"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
