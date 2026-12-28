# HTML Head & Social Meta Auditor (`superai-html-meta-social`)

Offline `<head>` SEO, OpenGraph, Twitter Card, canonical, and icon metadata completeness & truncation preview auditor.
离线审计 HTML `<head>` 区域 SEO 与社交卡片元数据完整性，并模拟多平台标题/描述截断效果。

## Features / 核心功能

- Extract `<title>`, `<meta name/property=...>`, `<link rel="canonical">`, favicons, `apple-touch-icon`, `manifest`, and `<html lang>`.
- Audit completeness across SEO basics (`title`, `description`, `canonical`, `viewport`, `lang`), OpenGraph (`og:title`, `og:description`, `og:image`, `og:url`, `og:type`), Twitter Cards (`twitter:card`, `twitter:title`, `twitter:image`), and icons.
- Detect non-HTTPS social images, duplicate meta definitions, and mismatched `canonical` vs `og:url`.
- Preview title and description truncation for Google SERP, social shares, and X/Twitter cards.
- Emit a combined readiness score and prioritized fix checklist.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_head_metadata` | Parse `<head>` title, meta tags, canonical URL, icons, and `<html lang>` from HTML. |
| `audit_meta_completeness` | Score SEO, OpenGraph, Twitter Card, and icon metadata completeness and flag gaps/conflicts. |
| `preview_truncation` | Simulate character truncation for search-result and social-platform card previews. |
| `generate_missing_meta` | Suggest starter HTML `<meta>` / `<link>` snippets for missing required tags. |
| `head_meta_summary` | Combine extraction, completeness audit, and truncation previews into one report. |

## CLI Usage / 命令行用法

```bash
python -m src.html_meta_social --list-tools
python -m src.html_meta_social --tool head_meta_summary --args '{"html": "<html lang=\"en\"><head><title>Demo</title><meta name=\"description\" content=\"Example page\"></head></html>"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

html = '<html lang="en"><head><title>SuperAI Docs</title><meta name="description" content="Concise docs page."><link rel="canonical" href="https://example.com/docs"></head></html>'
res = handle_tool("head_meta_summary", {"html": html})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
