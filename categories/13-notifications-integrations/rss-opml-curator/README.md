# OPML Feed List Validator, Deduper & Merger (`superai-rss-opml-curator`)

Pure Python 3.12 standard-library OPML curator built on `xml.etree.ElementTree` (zero network fetches). Parses folders and RSS/Atom feed entries, deduplicates feed URLs, flags HTTP/missing-title hygiene issues, merges multiple OPML lists, and exports clean OPML 2.0 XML and Markdown directories using RFC 2606 links only.

基于 Python 3.12 纯标准库 `xml.etree.ElementTree` 的 OPML 订阅源列表去重分类与合并器，支持离线解析、去重、HTTP 与标题体检以及导出规范 OPML 2.0 与 Markdown 目录。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_opml_feeds` | Parse OPML 2.0 XML into normalized folder and feed records | 解析 OPML 2.0 XML 为标准化分类与订阅源清单 |
| `audit_opml_hygiene` | Flag duplicate feed URLs, insecure `http://` entries, and missing titles | 检测重复订阅链接、不安全 HTTP 源及缺失标题项 |
| `merge_opml_lists` | Merge and deduplicate multiple OPML documents into a unified feed tree | 合并去重多份 OPML 文档并归整至统一分类目录 |
| `export_opml_and_markdown` | Export curated feed entries as clean OPML 2.0 XML and Markdown directory | 导出整洁的 OPML 2.0 XML 与 Markdown 订阅目录 |

## CLI Usage / 命令行用法

```bash
python -m src.rss_opml_curator --list-tools

python -m src.rss_opml_curator --tool parse_opml_feeds --args '{"opml_xml":"<opml version=\"2.0\"><body><outline text=\"Tech\"><outline text=\"Status\" xmlUrl=\"https://status.example.test/feed.rss\"/></outline></body></opml>"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
