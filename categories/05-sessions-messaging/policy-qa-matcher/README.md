# Policy QA Matcher / 制度问答与版本匹配器

Pure Python 3.12 stdlib internal policy and FAQ snippet matcher. Filters policies by effective/expiry dates, resolves version precedence, highlights exception clauses (`unless`, `except`, `waiver`, `除外`, `例外`), and composes citation-locked draft answers.

纯 Python 3.12 标准库实现的内部制度与政策条款问答匹配插件。支持生效与过期日期过滤、版本号优先级仲裁、例外条款高亮与严格引用锁定的草稿回复生成。

## Features / 功能特性

- **Effective-Date Filtering / 生效日期过滤**: Automatically excludes draft, expired, or future-dated policy snippets for a given `as_of` date.
- **Version Precedence / 版本优先级仲裁**: Prefers the latest active SemVer/numeric revision when multiple versions share a `policy_id`.
- **Exception-Clause Highlighting / 例外条款高亮**: Extracts bilingual exception cues (`except`, `unless`, `provided that`, `除外`, `例外`, `特殊情况`) so reviewers never miss carve-outs.
- **Citation-Locked Drafts / 引用锁定草稿**: Generates draft answers referencing exact policy ID, version, effective date, and verbatim snippets.
- **Markdown & JSON Output / 报告渲染**: Outputs clean Markdown cards or structured JSON.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `filter_active_policies` | Filter policies by `as_of` date and keep highest version / 按日期过滤并保留最新版本 |
| `extract_exception_clauses` | Highlight exception/waiver clauses in a policy text / 提取政策中的例外与豁免条款 |
| `match_policy_snippets` | Rank active policy snippets matching a query / 匹配最相关有效制度条款 |
| `draft_citation_locked_answer` | Compose answer locked to exact snippet citations / 生成带引用锁定的回复草稿 |
| `render_policy_qa_report` | Render Markdown or JSON policy QA report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.policy_qa_matcher --list-tools
python -m src.policy_qa_matcher --tool filter_active_policies --args '{"policies":[{"policy_id":"EXP-1","version":"1.0","effective_date":"2025-01-01","text":"Limit 50 USD."},{"policy_id":"EXP-1","version":"2.0","effective_date":"2026-01-01","text":"Limit 100 USD."}],"as_of":"2026-06-01"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "draft_citation_locked_answer",
    {
        "query": "What is the meal reimbursement limit?",
        "policies": [
            {
                "policy_id": "TRV-01",
                "version": "2.1",
                "effective_date": "2026-01-01",
                "title": "Travel Meals",
                "text": "Meal reimbursement cap is 75 USD per day, except international trips which allow 110 USD.",
            }
        ],
        "as_of": "2026-12-01",
    },
)
print(out["result"]["citations"], out["result"]["exceptions"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
