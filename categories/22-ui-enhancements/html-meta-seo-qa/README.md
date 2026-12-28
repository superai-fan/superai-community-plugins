# HTML Head Meta, OpenGraph & Card Linter (`html-meta-seo-qa`)

HTML 头部元标签与社交分享卡片审计器。

Pure Python 3.12 stdlib `html.parser` auditor validating `<head>` metadata for search readiness and social sharing: `<title>`, `<meta name="description">`, `charset`, `viewport`, `<link rel="canonical">`, duplicate meta tags, OpenGraph (`og:title`, `og:description`, `og:image`, `og:url`, `og:type`), and `twitter:card` tags, plus character-limit preview formatting.

纯 Python 3.12 标准库 `html.parser` 审计工具，全面检查 HTML `<head>` 元标签的完整性、字数范围、规范链接、重复声明、OpenGraph 与社交卡片标签，并输出搜索摘要/社交卡片截断预览。

## MCP Tools / 工具列表

1. **`extract_head_metadata`**: Extracts `<title>`, `lang`, `charset`, `viewport`, `canonical`, standard `<meta name=...>`, OpenGraph `og:*`, and `twitter:*` tags from raw HTML.
   从 HTML 源码提取 `<title>`、`lang`、`charset`、`viewport`、`canonical`、标准 meta、OpenGraph 及社交卡片标签。
2. **`audit_meta_seo`**: Audits extracted head tags for missing/empty essentials, title (`30..60` chars) and description (`70..160` chars) bounds, duplicate tags, HTTPS canonical/image URLs, and OpenGraph/card completeness.
   审计元标签缺失、标题/描述长度越界、重复标签、规范链接及 OpenGraph/卡片完整性。
3. **`preview_social_cards`**: Builds truncated search-snippet and social share card previews showing exact character counts and ellipsis truncation.
   生成搜索结果摘要与社交分享卡片预览，标注精确字数与截断位置。
4. **`generate_meta_head_html`**: Compiles a clean, complete `<head>` metadata snippet from structured fields.
   根据结构化字段生成完整规范的 `<head>` 元标签代码片段。

## CLI Usage / 命令行用法

```bash
python -m src.html_meta_seo_qa --list-tools
python -m src.html_meta_seo_qa --tool extract_head_metadata --args '{"html":"<html lang=\"en\"><head><title>Demo</title></head></html>"}'
python -m src.html_meta_seo_qa --tool audit_meta_seo --args '{"html":"<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>SuperAI Tool Catalog Overview</title></head></html>"}'
python -m src.html_meta_seo_qa --tool generate_meta_head_html --args '{"title":"Docs","description":"Clean documentation site","url":"https://example.com/docs"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
