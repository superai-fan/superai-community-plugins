# Multi-Vendor Status Feed Aggregator QA / 多供应商服务状态源聚合与故障摘要器

`superai-status-rss-parse` is a pure Python 3.12 stdlib MCP plugin that parses RSS 2.0 and Atom status feeds from raw XML strings, classifies outage severities, deduplicates recurring incident IDs, and renders consolidated Markdown status boards.

`superai-status-rss-parse` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于解析 RSS/Atom 服务状态 XML、归类故障等级、去重事件 ID 并输出汇总看板。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_status_feed` | Parses an RSS 2.0 or Atom XML string into normalized incident entries with severity tags. |
| `aggregate_vendor_feeds` | Combines multiple vendor status feeds, deduplicating incidents and ranking vendor health. |
| `filter_active_incidents` | Filters out resolved/completed updates to highlight currently degraded or outage components. |
| `render_status_board_md` | Renders a Markdown multi-vendor incident board summarizing active and recent outages. |

## CLI Usage / 命令行用法

```bash
python -m src.status_rss_parse --list-tools
python -m src.status_rss_parse --tool parse_status_feed --args '{"vendor":"alpha-cloud","xml_text":"<rss><channel><item><guid>inc-1</guid><title>API Degraded</title><description>Investigating elevated latency</description></item></channel></rss>"}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`xml.etree.ElementTree`, `html`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
- Uses RFC 2606 example links only (`https://status.example.test`).
