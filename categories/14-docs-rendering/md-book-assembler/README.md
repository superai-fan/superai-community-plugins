# Multi-Chapter Markdown Book Assembler / 多章 Markdown 电子书组装器

**Plugin ID:** `superai-md-book-assembler`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library book builder for multi-chapter Markdown manuscripts: assembles chapter manifests with hierarchical numbering and bilingual reading-time metrics, audits cross-chapter anchors and links, safely auto-links glossary terms (skipping code blocks and existing links), and renders zero-CDN single-file HTML5 books with print pagination and light/sepia/dark themes.

纯 Python 3.12 标准库实现的多章 Markdown 电子书工具，支持按清单组装章节并计算中英文阅读时长、检查跨章节锚点与死链、安全自动关联术语表（自动跳过代码块与已有链接），并渲染零外链、支持打印分页与多主题的单文件 HTML 电子书。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `assemble_book_manifest` | Assemble chapters with numbering, anchor index, and bilingual reading time. | 组装章节清单、生成章节编号、锚点索引并统计阅读时长。 |
| `check_cross_chapter_links` | Check internal anchors, cross-chapter references, and unsafe URL schemes. | 检查跨章链接、锚点有效性、重复锚点与不安全协议链接。 |
| `apply_glossary_links` | Auto-link first occurrence of glossary terms per chapter and build appendix. | 在每章正文首次出现术语时自动链接至术语表并生成附录。 |
| `render_single_file_html_book` | Render a zero-CDN single-file HTML5 book with sidebar TOC and print styles. | 渲染含侧边目录、阅读时长徽章与打印样式的零外链单文件 HTML 电子书。 |

## CLI Usage / 命令行用法

```bash
python -m src.md_book_assembler --list-tools

python -m src.md_book_assembler --tool assemble_book_manifest --args '{"title":"Handbook","chapters":[{"id":"ch1","title":"Intro","markdown":"# Intro\nWelcome to the guide."}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
