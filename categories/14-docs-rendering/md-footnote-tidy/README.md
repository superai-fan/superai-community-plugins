# Markdown Footnote, Citation & Ref Tidier / Markdown 脚注与引用编号整理器

**Plugin ID:** `superai-md-footnote-tidy`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library tidier for Markdown footnotes, citations, and reference-style links: checks undefined/orphan/duplicate footnotes, renumbers `[^id]` references sequentially by first appearance (while skipping fenced code blocks), converts inline `[text](url)` links into deduplicated bottom reference definitions, and formats structured bibliographies.

纯 Python 3.12 标准库实现的 Markdown 脚注与引用整理工具，支持检查未定义/孤立/重复脚注、按正文首次出现顺序重排 `[^id]` 编号（跳过代码块）、将行内链接批量转换为去重的底部引用式定义，以及生成规范化参考文献列表。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_footnotes` | Find undefined footnote refs, orphan definitions, and duplicate IDs. | 检测未定义脚注引用、孤立脚注定义与重复 ID。 |
| `renumber_footnotes` | Renumber Markdown footnotes sequentially (`[^1]`, `[^2]`, ...) in reading order. | 按阅读顺序将 Markdown 脚注重新连续编号并集中放置于文末。 |
| `convert_inline_to_ref_links` | Convert inline Markdown links to deduplicated reference-style links. | 将行内链接转换为去重的底部引用式链接定义。 |
| `build_bibliography` | Generate formatted Markdown bibliography sections (`apa`, `ieee`, `simple`). | 按 `apa`、`ieee` 或 `simple` 样式生成 Markdown 参考文献章节。 |

## CLI Usage / 命令行用法

```bash
python -m src.md_footnote_tidy --list-tools

python -m src.md_footnote_tidy --tool renumber_footnotes --args '{"markdown":"See[^b] then[^a].\n\n[^a]: First.\n[^b]: Second."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
