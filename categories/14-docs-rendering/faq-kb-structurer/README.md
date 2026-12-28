# Support FAQ & Knowledge-Base Auditor / 帮助中心 FAQ 与知识库结构审计器

**Plugin ID:** `superai-faq-kb-structurer`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library toolkit for support FAQ and knowledge-base maintenance: parses Markdown Q&A sections (`## Q:` or `### Question?`), clusters near-duplicate questions via Jaccard token/bigram similarity, audits dead internal `#anchor` cross-references and thin answers, builds Schema.org `FAQPage` JSON-LD payloads, and renders zero-CDN pure `<details>` HTML accordion pages.

纯 Python 3.12 标准库实现的帮助中心 FAQ 与知识库审计工具，支持解析 Markdown 问答条目、基于词/二元组 Jaccard 相似度聚类重复问题、校验内部锚点交叉引用与过短答案，生成 `FAQPage` JSON-LD 结构化数据以及零外链纯 HTML `<details>` 折叠面板页面。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_faq_markdown` | Parse Markdown FAQ entries into categories, slugs, questions, and answers. | 解析 Markdown 问答条目并提取分类、锚点与答案字数。 |
| `audit_faq_kb` | Cluster near-duplicate questions, flag thin answers, and check dead `#refs`. | 聚类相似/重复问题、标记过短答案并校验内部失效锚点。 |
| `build_faq_json_ld` | Emit Schema.org `FAQPage` JSON-LD object from parsed Q&A entries. | 从解析后的问答条目生成标准 `FAQPage` JSON-LD 对象。 |
| `render_faq_accordion_html` | Render a zero-CDN, script-free `<details>` HTML FAQ accordion page. | 渲染零外链、无脚本的原生 `<details>` HTML 折叠问答页面。 |

## CLI Usage / 命令行用法

```bash
python -m src.faq_kb_structurer --list-tools

python -m src.faq_kb_structurer --tool audit_faq_kb --args '{"markdown":"## Billing\n### How do I reset my password?\nUse the account settings page."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
