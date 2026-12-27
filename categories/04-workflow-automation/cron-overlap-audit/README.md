# Cron Overlap & Herd Auditor / Cron 调度冲突与惊群审计器

Pure-Python 3.12 stdlib 5-field cron expander, collision/thundering-herd detector, maintenance-window checker, and stagger optimizer.
纯 Python 3.12 标准库 5 字段 Cron 表达式展开、并发冲突与惊群检测、维护窗核查及错峰优化器。

- Homepage: <https://superai.fan/plugins/cron-overlap-audit>
- License: MIT

## Features / 核心功能

- **5-Field Cron Expansion**: Supports `*`, lists, ranges, steps, and month/weekday aliases over arbitrary UTC horizons.
  **5 字段 Cron 展开**：支持通配符、列表、范围、步长以及月份/星期别名。
- **Collision & Herd Detection**: Spots minute-level concurrent spikes above threshold and top-of-hour pile-ups.
  **冲突与惊群检测**：识别超过并发阈值的分钟级扎堆触发与整点惊群。
- **Blackout Window Checks**: Flags scheduled runs falling inside maintenance or freeze windows.
  **维护窗口核查**：标出落入维护冻结窗口内的计划任务运行时刻。
- **Stagger Recommendations**: Proposes deterministic minute offsets to flatten peak concurrency.
  **错峰偏移建议**：自动分配错峰分钟偏移以降低峰值并发。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `expand_cron` | Expand a 5-field cron expression into UTC ISO timestamps over a horizon. |
| `detect_collisions` | Find concurrent spikes and thundering-herd minutes across cron jobs. |
| `check_blackout_windows` | Identify scheduled runs overlapping maintenance/blackout windows. |
| `suggest_stagger` | Suggest staggered cron minute expressions to reduce peak concurrency. |
| `audit_cron_suite` | Run combined collision, blackout, and syntax scoring on a job suite. |

## CLI Usage / 命令行用法

```bash
python -m src.cron_overlap_audit --list-tools
python -m src.cron_overlap_audit --tool expand_cron --args '{"expr": "0 */6 * * *", "start_iso": "2026-06-01T00:00:00+00:00", "horizon_hours": 24}'
```

## Python API Example / Python 调用示例

```python
from src.cron_overlap_audit import handle_tool

jobs = [{"id": "j1", "expr": "0 * * * *"}, {"id": "j2", "expr": "0 * * * *"}]
out = handle_tool("detect_collisions", {"jobs": jobs, "start_iso": "2026-06-01T00:00:00+00:00", "horizon_hours": 6, "max_concurrent": 1})
print(out["ok"], out["result"]["peak_concurrent"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
