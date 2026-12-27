# Cross-Timezone Digest Schedule Alignment Lab / 跨时区简报定时发送对齐与合并分析器

`superai-cron-digest-align` is a pure Python 3.12 stdlib MCP plugin that audits daily and weekly digest cron expressions across multiple timezone offsets, flags quiet-hours and weekend deliveries, detects send-time burst collisions, and recommends optimal morning-inbox UTC schedules.

`superai-cron-digest-align` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于对齐跨时区简报定时发送计划、避开免打扰与周末时段并检测调度拥堵。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_digest_cron` | Evaluates a UTC cron (`M H * * DOW`) across target regional timezone offsets for quiet hours and weekends. |
| `recommend_utc_slot` | Finds the UTC send hour maximizing morning-inbox alignment across weighted regional audiences. |
| `detect_send_collisions` | Detects multiple digest jobs firing within the same UTC burst window. |
| `render_alignment_matrix_md` | Renders a Markdown table showing local arrival times across all target regions. |

## CLI Usage / 命令行用法

```bash
python -m src.cron_digest_align --list-tools
python -m src.cron_digest_align --tool audit_digest_cron --args '{"cron_utc":"0 8 * * 1-5","regions":[{"name":"eu","utc_offset_hours":1},{"name":"cn","utc_offset_hours":8}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
