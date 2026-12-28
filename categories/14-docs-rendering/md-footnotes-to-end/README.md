# Inline Citation, Endnote & Bib Converter (`md-footnotes-to-end`)

**内联引用尾注与参考文献格式互转器** — Pure Python 3.12 stdlib converter turning Markdown inline footnotes (`^[note]`) into standard endnotes (`[^1]`), renumbering endnotes sequentially, formatting IEEE/APA bibliographies, and auditing broken citations.

## MCP Tools

- `inline_to_endnotes`: converts Pandoc-style `^[inline note]` citations into ordered Markdown `[^1]` references with a consolidated endnotes block.
- `endnotes_to_inline`: expands `[^id]` single-use endnotes back into inline `^[text]` syntax (preserving reused definitions safely).
- `format_bibliography`: compiles structured citation records into numbered IEEE or alphabetical APA Markdown reference lists.
- `audit_citations`: checks undefined `[^id]` references, unused footnote definitions, and duplicate IDs while skipping fenced code blocks.

## CLI Usage

```bash
python -m src.md_footnotes_to_end --list-tools
python -m src.md_footnotes_to_end --tool inline_to_endnotes --args '{"markdown": "Claim^[Source A]."}'
```

## 中文说明

纯 Python 标准库脚注与参考文献互转引擎，支持行内脚注与尾注双向转换、按出现顺序重编号、IEEE/APA 参考文献格式化及悬空引用检测。
