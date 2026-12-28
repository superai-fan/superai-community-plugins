# Candidate Domain Term Extractor for Docs (`md-gloss-extract`)

**技术文档高频专有术语自动提取器** — Pure Python 3.12 stdlib terminology bootstrapper extracting CamelCase identifiers, kebab/snake tokens, uppercase acronyms, English multi-word noun-like n-grams, and CJK terms from Markdown documents.

## MCP Tools

- `extract_candidate_terms`: extracts ranked candidate domain terms with category (`acronym`, `camelcase`, `kebab`, `phrase`, `cjk`), count, and score.
- `rank_terms_tfidf`: scores terms across a multi-document corpus using smoothed TF-IDF to surface document-distinctive vocabulary.
- `diff_against_glossary`: compares extracted candidates against an existing glossary list to surface newly introduced undocumented terms.
- `render_glossary_stub`: generates a starter Markdown Glossary table ready for technical editors to fill in definitions.

## CLI Usage

```bash
python -m src.md_gloss_extract --list-tools
python -m src.md_gloss_extract --tool extract_candidate_terms --args '{"markdown": "Use RateLimiter and CircuitBreaker for SLA safety."}'
```

## 中文说明

纯 Python 标准库技术文档术语候选提取器，跳过代码块提取驼峰词、短横线词、缩写词、英文词组与中文术语，支持多文档 TF-IDF 排序及新词增量发现。
