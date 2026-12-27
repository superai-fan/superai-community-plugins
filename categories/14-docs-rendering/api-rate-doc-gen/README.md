# API Rate-Limit Policy & Tier Docs Forge (`api-rate-doc-gen`)

**API 限流档位表与配额说明文档生成器** — Pure Python 3.12 stdlib generator turning declarative API rate-limit tier specs (RPM, TPM, concurrency, burst) and per-endpoint overrides into bilingual Markdown docs, zero-CDN HTML tables, and HTTP 429 backoff snippets.

## MCP Tools

- `validate_rate_policy`: checks monotonic tier progression (Free < Pro < Enterprise), burst >= RPM sanity, and missing Retry-After headers.
- `render_rate_docs_markdown`: compiles bilingual (`en`/`zh`) Markdown documentation with tier matrix, endpoint overrides, response headers, and 429 handling guidance.
- `render_rate_docs_html`: generates a self-contained zero-CDN HTML rate-limit reference table with inline CSS.
- `simulate_retry_schedule`: computes deterministic exponential backoff + jitter delay timings for 429 responses.

## CLI Usage

```bash
python -m src.api_rate_doc_gen --list-tools
python -m src.api_rate_doc_gen --tool simulate_retry_schedule --args '{"max_retries": 4, "base_seconds": 1.0}'
```

## 中文说明

纯 Python 标准库 API 限流文档生成器，校验档位单调递增性，输出中英双语 Markdown 与零外部依赖 HTML 限流表以及 429 指数退避重试时间表。
