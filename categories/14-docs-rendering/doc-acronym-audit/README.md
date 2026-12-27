# Acronym Definition & Consistency Auditor (`doc-acronym-audit`)

**文档缩略词首次释义与一致性审计器** — Pure Python 3.12 stdlib linter scanning technical Markdown documents for undefined uppercase acronyms, late first definitions, and conflicting expansions, skipping code fences and inline code.

## MCP Tools

- `extract_acronyms`: extracts uppercase acronyms, occurrence counts, line numbers, and detected full-form expansions (`Full Name (ACR)` or `ACR (Full Name)`).
- `audit_acronym_definitions`: flags undefined acronyms, used-before-defined acronyms, and inconsistent expansions against optional allowlists and custom dictionaries.
- `build_acronym_glossary`: emits a sorted Markdown Acronym Glossary table with expansion and first-seen line references.
- `suggest_first_expansions`: suggests inline first-occurrence expansion rewrites using a known definitions map.

## CLI Usage

```bash
python -m src.doc_acronym_audit --list-tools
python -m src.doc_acronym_audit --tool audit_acronym_definitions --args '{"markdown": "Service Level Agreement (SLA) helps. RTO matters."}'
```

## 中文说明

纯 Python 标准库技术文档缩略词审计工具，跳过代码块检测未定义缩略词、先用后定义及多义展开冲突，并生成标准 Markdown 缩略词表。
