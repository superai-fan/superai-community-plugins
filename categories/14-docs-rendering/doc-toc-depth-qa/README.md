# Long-Form Document Structure & Balance QA (`doc-toc-depth-qa`)

**长文结构均衡度与章节字数分布审计器** — Pure Python 3.12 stdlib analyzer auditing bilingual (EN + CJK) section word counts, heading nesting depth variance, empty/stub sections, missing intro summaries, and wall-of-text paragraphs, with an optional zero-CDN SVG bar chart.

## MCP Tools

- `analyze_doc_balance`: returns per-section unit counts, coefficient of variation, nesting depth stats, balance score (0–100), and structural flags.
- `detect_wall_of_text`: flags prose paragraphs exceeding a configurable unit threshold (skipping code blocks and tables).
- `render_balance_svg`: renders a crisp zero-CDN horizontal SVG bar chart of section sizes.
- `render_structure_report`: outputs a Markdown executive review with section table and concrete editing advice.

## CLI Usage

```bash
python -m src.doc_toc_depth_qa --list-tools
python -m src.doc_toc_depth_qa --tool analyze_doc_balance --args '{"markdown": "# Spec\n\nIntro summary.\n\n## Design\n\nShort text."}'
```

## 中文说明

纯 Python 标准库长文结构审计器，支持中英文混合字数统计、章节均衡度评分、空章节与超长段落检测，并可生成零依赖 SVG 章节篇幅分布图。
