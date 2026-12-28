# Multi-Topic Newsletter & Digest Assembler (`superai-newsletter-digest`)

Pure Python 3.12 standard-library newsletter compiler. Deduplicates and ranks multi-topic articles, computes EN/CJK reading-time badges, and renders inline-CSS zero-CDN email HTML alongside Markdown and plain-text fallbacks using RFC 2606 links only.

基于 Python 3.12 纯标准库的多主题通讯简报与邮件排版组装器，支持去重排序、中英文阅读时长徽章、零外部 CDN 内联样式邮件 HTML、Markdown 与纯文本回退输出。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `curate_digest_topics` | Deduplicate, rank, cap, and estimate reading times across topic-grouped articles | 按主题去重、排序、限流并计算文章与简报阅读时长 |
| `render_digest_html` | Render inline-CSS zero-CDN email HTML with dark-mode meta and unsubscribe link | 生成零外部 CDN 内联样式 HTML 邮件（含深色模式提示与退订链接） |
| `render_digest_text` | Render portable Markdown and plain-text digest fallbacks | 生成可移植的 Markdown 与纯文本简报回退版本 |
| `assemble_newsletter_bundle` | Assemble curated metadata, HTML, Markdown, and plain text in one call | 一键生成完整的简报元数据、HTML、Markdown 与纯文本包 |

## CLI Usage / 命令行用法

```bash
python -m src.newsletter_digest --list-tools

python -m src.newsletter_digest --tool assemble_newsletter_bundle --args '{"title":"Weekly Tech Pulse","issue":"Issue #42","articles":[{"title":"Async queues in practice","topic":"Backend","url":"https://docs.example.com/queues","summary":"How to keep latency bounded under spikes.","word_count":600}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
