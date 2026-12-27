# Notification Digest Batcher / 通知聚合与去重打包器

Pure-Python 3.12 stdlib notification deduplication, burst collapsing, quiet-hours priority bypass, and bilingual digest renderer.
纯 Python 3.12 标准库通知去重、告警风暴折叠、免打扰高优直通及双语摘要打包引擎。

- Homepage: <https://superai.fan/plugins/digest-batch-pack>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Alert Burst Deduplication**: Collapses repeated notifications within a time window using deterministic SHA-256 fingerprints while tracking counts, first/last seen timestamps, and sample metadata.
  **风暴告警去重**：基于确定性指纹在时间窗口内折叠重复通知，记录发生次数与首末时间。
- **Quiet-Hours Priority Bypass**: Routes high-severity/urgent alerts immediately while deferring lower-priority notifications into digest queues across overnight or daytime quiet windows.
  **免打扰高优直通**：支持跨午夜免打扰时间窗，高优先级告警即时直发，其余进入摘要队列。
- **Grouped Batch Packing**: Groups collapsed events by `project`, `category`, or `severity`, sorts by urgency, enforces batch-size caps, and reports noise-reduction percentage.
  **分组批量打包**：按项目、类别或严重级别聚合排序，控制单批大小并统计降噪比例。
- **Bilingual Digest Rendering**: Emits clean Markdown (`bilingual`, `en`, `zh`) and compact plain-text summaries ready for email or chatops delivery.
  **双语摘要渲染**：输出适合邮件或协作通道投递的 Markdown 与纯文本摘要。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `deduplicate_alerts` | Collapse duplicate notification bursts with occurrence counts and timestamps. |
| `apply_quiet_hours` | Split notifications into immediate bypass vs deferred digest queues. |
| `batch_into_digests` | Deduplicate, group, prioritize, and split alerts into bounded digest batches. |
| `render_digest_markdown` | Render a bilingual/EN/ZH Markdown digest report. |
| `render_digest_text` | Render a compact plain-text notification digest. |

## CLI Usage / 命令行用法

```bash
python -m src.digest_batch_pack --list-tools
python -m src.digest_batch_pack --tool render_digest_markdown --args '{"notifications": [{"project": "api", "severity": "high", "title": "5xx spike", "timestamp": "2026-12-26T10:00:00Z"}]}'
```

## Python API Example / Python 调用示例

```python
from src.digest_batch_pack import handle_tool

out = handle_tool("deduplicate_alerts", {"notifications": [{"project": "api", "severity": "high", "title": "Timeout"}, {"project": "api", "severity": "high", "title": "Timeout"}]})
print(out["ok"], out["result"]["reduction_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
