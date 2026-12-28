# Markdown Internal Link & Anchor Doctor / Markdown 站内链接与锚点体检医生

**Plugin ID:** `superai-md-link-doctor`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library link and anchor auditor for multi-document Markdown sites: computes GFM-compatible heading slugs (handling duplicates with `-1`, `-2` suffixes), validates relative file paths and `#anchor` fragments with fuzzy fix suggestions, flags missing image alt text and unsafe URL schemes, and identifies orphan documents unreachable from entry pages.

纯 Python 3.12 标准库实现的 Markdown 站内链接与锚点体检工具，兼容 GFM 标题锚点规则（含重复标题后缀 `-1`、`-2`），校验相对路径文件链接与锚点并给出相似修复建议，检查图片 `alt` 描述缺失与不安全协议链接，并识别从入口页不可达的孤儿文档。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_doc_anchors` | Extract GFM heading slugs, duplicate headings, and explicit HTML IDs. | 提取文档 GFM 标题锚点、重复标题计数与显式 HTML ID。 |
| `audit_doc_links` | Check relative file links, `#anchor` fragments, unsafe URLs, and image alt text. | 体检跨文档相对链接、锚点有效性、不安全协议与图片 alt 文本。 |
| `find_orphan_docs` | Build the internal doc link graph and find unreachable orphan pages. | 构建文档链接图并识别从入口页不可达的孤儿文档。 |
| `suggest_link_fixes` | Recommend nearest valid path or anchor replacements for broken links. | 为失效的文件路径或锚点匹配最相近的有效修复建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.md_link_doctor --list-tools

python -m src.md_link_doctor --tool audit_doc_links --args '{"docs":[{"path":"index.md","markdown":"# Home\nSee [Guide](guide.md#intro)"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
