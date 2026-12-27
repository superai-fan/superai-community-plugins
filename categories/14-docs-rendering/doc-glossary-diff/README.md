# Two-Version Project Glossary Differ (`doc-glossary-diff`)

**双版本项目术语表变更与重命名对比器** — Pure Python 3.12 stdlib engine comparing v1 and v2 project glossaries (JSON entry arrays or Markdown tables) to detect added, removed, redefined, alias-changed, and likely renamed terms with similarity scores and clean Markdown changelogs.

## MCP Tools

- `diff_glossaries`: compares v1 vs v2 glossary lists returning added, removed, redefined, alias-changed, and candidate rename pairs.
- `parse_glossary_markdown`: parses a Markdown table (`| Term | Definition | Aliases |`) into structured glossary entries.
- `detect_term_renames`: pairs removed and added terms whose definitions exceed a configurable similarity threshold.
- `render_glossary_changelog`: generates a crisp Markdown terminology changelog suitable for release notes and editorial reviews.

## CLI Usage

```bash
python -m src.doc_glossary_diff --list-tools
python -m src.doc_glossary_diff --tool diff_glossaries --args '{"old_terms": [{"term": "Bot", "definition": "Automated chat assistant"}], "new_terms": [{"term": "Agent", "definition": "Automated chat assistant"}]}'
```

## 中文说明

纯 Python 标准库双版本术语表对比器，支持 JSON 列表与 Markdown 表格解析，识别增删改术语、别名变动及高相似度重命名迁移，并输出术语变更日志。
