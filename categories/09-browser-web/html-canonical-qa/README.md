# Multi-Locale Canonical Matrix QA (`superai-html-canonical-qa`)

Offline multi-locale canonical, pagination, alternate (`hreflang`), and robots-directive consistency matrix auditor.
离线审计多语言站点页面矩阵中的 `canonical`、分页、`hreflang` 互链与 `robots` 索引指令一致性。

## Features / 核心功能

- Verify canonical URLs for self-referencing, HTTPS consistency, missing declarations, and cross-locale canonical traps.
- Validate reciprocal `hreflang` alternates and `x-default` coverage across page sets.
- Detect `robots` `noindex` conflicts where a page is simultaneously marked as a canonical target or listed in `hreflang`.
- Audit pagination `prev`/`next` chains for broken references, page-1 self-canonicals, and loops.
- Produce a matrix consistency score and actionable SEO remediation plan.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_canonical_matrix` | Check canonical targets, self-referencing, HTTPS consistency, and duplicate targets across pages. |
| `audit_hreflang_reciprocity` | Verify bidirectional `hreflang` links and `x-default` presence across a page matrix. |
| `audit_robots_conflicts` | Detect `noindex` / `nofollow` directives conflicting with canonical or alternate links. |
| `audit_pagination_links` | Check `prev`/`next` pagination chains for broken links, loops, and canonical mismatches. |
| `canonical_matrix_summary` | Run all four consistency audits and output a combined SEO readiness score and report. |

## CLI Usage / 命令行用法

```bash
python -m src.html_canonical_qa --list-tools
python -m src.html_canonical_qa --tool canonical_matrix_summary --args '{"pages": [{"url": "https://example.com/en/", "locale": "en", "canonical": "https://example.com/en/", "alternates": {"en": "https://example.com/en/"}}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

pages = [
    {"url": "https://example.com/en/", "locale": "en", "canonical": "https://example.com/en/", "alternates": {"en": "https://example.com/en/", "zh": "https://example.com/zh/"}},
    {"url": "https://example.com/zh/", "locale": "zh", "canonical": "https://example.com/zh/", "alternates": {"en": "https://example.com/en/", "zh": "https://example.com/zh/"}},
]
res = handle_tool("canonical_matrix_summary", {"pages": pages})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
