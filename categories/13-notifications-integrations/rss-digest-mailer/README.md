# RSS Digest Mailer / RSS 摘要邮件草稿生成器

`superai-rss-digest-mailer` is a pure-Python 3.12 standard-library plugin that deduplicates feed/update entries, scores relevance, groups items by topic, and renders self-contained bilingual HTML and plain-text email digest drafts with zero external links or scripts.

本插件基于纯 Python 3.12 标准库，提供订阅更新去重、相关性打分、主题分组与双语邮件摘要草稿渲染能力；生成的 HTML 完全自包含，不含任何外部链接、外部样式或脚本。

## Features / 核心特性

- **Deduplication (`deduplicate_items`)**: Removes duplicate entries via normalized title fingerprinting and token Jaccard similarity.
- **Digest Builder (`build_digest`)**: Scores items against interest keywords and recency, then groups ranked items by topic.
- **Draft Renderer (`render_digest_draft`)**: Produces bilingual (English + 中文) self-contained HTML (inline CSS only, internal anchors only) and plain-text email drafts.

## CLI Usage / 命令行用法

```text
python -m src.rss_digest_mailer --list-tools
python -m src.rss_digest_mailer --tool render_digest_draft --args '{"title":"Weekly Update","items":[{"title":"Release 1.0","topic":"releases","summary":"New stdlib tools"}]}'
```

## Links / 相关链接

- Homepage: <https://superai.fan>
- Repository: <https://github.com/superai-fan>
- License: MIT
