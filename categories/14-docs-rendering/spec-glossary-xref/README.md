# Auto-Cross-Reference Technical Spec Linker (`spec-glossary-xref`)

**技术文档术语自动内链与索引生成器** — Pure Python 3.12 stdlib engine that safely links first-occurrence glossary terms in Markdown documents, detects conflicting aliases, and builds back-of-doc reference indices.

## MCP Tools

- `audit_glossary_aliases`: detects duplicate canonical terms, ambiguous shared aliases, missing definitions, and anchor collisions.
- `inject_glossary_links`: links first occurrences (or all occurrences) of glossary terms while skipping headings, fenced/inline code, and existing Markdown links.
- `build_term_index`: generates an alphabetically grouped back-of-doc Markdown index mapping each term to heading sections and line numbers.
- `find_unlinked_mentions`: reports glossary mentions in prose that are not yet wrapped in anchor links.

## CLI Usage

```bash
python -m src.spec_glossary_xref --list-tools
python -m src.spec_glossary_xref --tool audit_glossary_aliases --args '{"glossary": [{"term": "SLA", "definition": "Service Level Agreement"}]}'
```

## 中文说明

面向技术规范与架构文档，基于纯 Python 标准库安全地为首次出现的术语添加内链，严格跳过标题、代码块、行内代码和已有链接，并输出文末术语索引。
