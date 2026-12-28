# Inline vs Reference Markdown Link Tidier (`md-link-ref-norm`)

**Markdown 内联链接与文末引用互转整理器** — Pure Python 3.12 stdlib tool converting between inline links `[text](url)` and deduplicated bottom reference definitions `[id]: url` while skipping code fences and inline code spans.

## MCP Tools

- `inline_to_reference`: extracts inline links (excluding image syntax), deduplicates identical URLs, and appends sorted reference definitions at the bottom.
- `reference_to_inline`: expands `[text][label]` reference links back into standard inline `[text](url)` links and drops consumed definitions.
- `audit_reference_links`: detects undefined reference labels, unused definitions, duplicate labels, and duplicate URLs across definitions.
- `list_link_inventory`: returns a deduplicated inventory of all inline and reference links in a document.

## CLI Usage

```bash
python -m src.md_link_ref_norm --list-tools
python -m src.md_link_ref_norm --tool inline_to_reference --args '{"markdown": "Read [Docs](https://docs.example.com)."}'
```

## 中文说明

纯 Python 标准库 Markdown 链接整理器，跳过代码块与行内代码，支持内联链接与去重引用式链接双向互转及悬空引用、重复标签检查。
