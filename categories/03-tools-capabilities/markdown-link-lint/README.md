# Markdown Link & TOC Linter / Markdown 链接与目录审查器

Pure-Python 3.12 stdlib Markdown heading parser, GitHub-style anchor generator, internal/relative link auditor, nested TOC builder, and broken-anchor fixer with zero network calls.
纯 Python 3.12 标准库 Markdown 标题解析、GitHub 风格锚点生成、内部锚点与相对链接审查、嵌套目录生成及失效锚点自动修复插件，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Heading & Slug Extraction**: Parses ATX (`#`) and Setext (`===`/`---`) headings while skipping fenced code blocks, generating deduplicated GitHub-style anchors including CJK characters.
  **标题与锚点提取**：自动忽略代码块内的 `#` 注释，支持中文与重复标题自动编号。
- **Link & Reference Auditing**: Checks inline links, images, reference links, and reference definitions for broken `#anchor` targets, missing relative files (against `known_files`), undefined/orphan refs, empty targets, and unsafe URI schemes.
  **链接与引用审查**：精准报告失效锚点、未定义或孤立引用、空链接与不安全协议。
- **Nested TOC Generation**: Builds clean nested Markdown Tables of Contents filtered by heading level range.
  **嵌套目录生成**：按层级范围输出规范缩进的 Markdown 目录。
- **Auto-Fix Broken Anchors**: Matches broken internal `#anchor` links to the closest valid heading slug and returns rewritten Markdown with a change diff list.
  **失效锚点修复**：基于模糊匹配自动修正拼写偏差的内部锚点并输出修订记录。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_headings` | Extract ATX/setext headings, levels, line numbers, and deduplicated anchor slugs. |
| `build_toc` | Generate a nested Markdown Table of Contents for a document. |
| `audit_links` | Audit inline, image, and reference links plus internal `#anchor` and relative file targets. |
| `fix_broken_anchors` | Auto-rewrite broken internal `#anchor` links to nearest valid heading slugs. |
| `check_heading_structure` | Check outline quality (single H1, skipped levels, duplicates, unclosed fences). |

## CLI Usage / 命令行用法

```bash
python -m src.markdown_link_lint --list-tools
python -m src.markdown_link_lint --tool build_toc --args '{"markdown": "# Intro\n## Setup\n## Usage\n"}'
```

## Python API Example / Python 调用示例

```python
from src.markdown_link_lint import handle_tool

out = handle_tool("audit_links", {"markdown": "# Guide\nSee [bad](#guied).\n"})
print(out["ok"], out["result"]["issue_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
