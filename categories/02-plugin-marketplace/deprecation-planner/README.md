# Deprecation Lifecycle Planner / 插件接口弃用与日落规划器

Pure-Python 3.12 stdlib tracker for plugin tool/field deprecations, sunset timelines, consumer impact scoring, notice schedules, and bilingual bulletins.
纯 Python 3.12 标准库离线弃用生命周期规划插件，支持弃用项校验、日落窗口计算、消费方影响评分、分阶段通知排期与双语公告生成。

- Homepage: <https://superai.fan/plugins/deprecation-planner>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Deprecation Validation**: Check required metadata, SemVer `deprecated_in`, ISO `sunset_date`, replacement targets, and replacement cycle loops.
  **弃用项校验**：校验版本号、ISO 日期、替代符号有效性及循环引用。
- **Sunset Timeline Evaluation**: Classify active deprecations relative to `as_of_date` (`upcoming`, `grace_period`, `sunset_imminent`, `overdue`).
  **日落时间轴评估**：计算剩余天数并标注紧急状态。
- **Consumer Impact Scoring**: Quantify blast radius by total consumers, critical consumers, and replacement availability.
  **消费方影响评估**：量化受影响规模与替代方案完备度。
- **Notice Schedule & Bilingual Bulletin**: Emit `T-90d`/`T-60d`/`T-30d`/`T-7d`/`sunset` reminders and render EN/ZH Markdown bulletins.
  **通知排期与双语公告**：生成分阶段通知时间表及可直接发布的中英双语公告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_deprecation_entries` | Validate deprecation entries, SemVer versions, ISO dates, and replacement loops. |
| `evaluate_sunset_timeline` | Evaluate days remaining and lifecycle stage relative to `as_of_date`. |
| `compute_consumer_impact` | Score consumer blast radius and migration risk per deprecated item. |
| `generate_notice_schedule` | Generate staged `T-90d`..`sunset` notification milestones. |
| `render_deprecation_bulletin` | Render a bilingual EN/ZH Markdown deprecation notice bulletin. |

## CLI Usage / 命令行用法

```bash
python -m src.deprecation_planner --list-tools
python -m src.deprecation_planner --tool evaluate_sunset_timeline --args '{"as_of_date": "2026-12-26", "entries": [{"symbol": "legacy_search", "deprecated_in": "1.2.0", "sunset_date": "2027-01-15", "replacement": "hybrid_search"}]}'
```

## Python API Example / Python 调用示例

```python
from src.deprecation_planner import handle_tool

entries = [{"symbol": "old_tool", "deprecated_in": "1.0.0", "sunset_date": "2027-02-01", "replacement": "new_tool", "consumers": 12}]
out = handle_tool("render_deprecation_bulletin", {"entries": entries, "as_of_date": "2026-12-26"})
print(out["ok"], "old_tool" in out["result"]["markdown"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
