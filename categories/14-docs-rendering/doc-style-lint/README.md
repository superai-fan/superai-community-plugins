# Bilingual Technical Writing Style Linter (`doc-style-lint`)

**中英技术写作标点空格与排版风格审计器** — Pure Python 3.12 stdlib typography and copy-editing linter checking bilingual EN/ZH Markdown (skipping code fences and inline code) for missing CJK/Latin spaces, mixed full/half-width punctuation, double spaces, trailing whitespace, and curly quotes.

## MCP Tools

- `lint_doc_style`: reports line-level style findings (`cjk_latin_spacing`, `mixed_punctuation`, `double_space`, `trailing_whitespace`, `curly_quote`, `tab_char`) with a 0–100 polish score.
- `fix_cjk_spacing`: applies safe pangu-style spacing between CJK characters and ASCII alphanumerics/inline code boundaries.
- `normalize_whitespace`: removes trailing whitespace, collapses internal double spaces in prose, and converts tabs outside code blocks.
- `render_style_report`: emits a concise Markdown editing checklist summarizing findings by rule.

## CLI Usage

```bash
python -m src.doc_style_lint --list-tools
python -m src.doc_style_lint --tool fix_cjk_spacing --args '{"markdown": "使用Python3处理JSON数据。"}'
```

## 中文说明

纯 Python 标准库中英文技术文档排版审计与修复器，跳过代码块检查盘古之白空格、全半角标点混用、连续空格与行尾空白。
