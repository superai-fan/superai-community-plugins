# Public SDK Ergonomics Review Skill / 公共 SDK 与客户端库评审技能包

Offline public SDK and client-library ergonomics review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线公共 SDK 与客户端库评审技能包，零网络调用，覆盖命名一致性、类型化错误层次、重试与取消语义、分页迭代器、SemVer 稳定性及快速上手文档检查。

## Features / 核心特性
- **API surface audit**: Check consistent naming, typed error hierarchies, `request_id` surfacing, and overly wide method signatures.
- **Resilience & cancellation check**: Validate default timeouts, backoff + jitter, retry caps, safe retryable codes, idempotency keys, and cancellation support.
- **Pagination & SemVer audit**: Confirm auto-pagination iterators, opaque cursors, SemVer stability commitment, deprecation warnings, and changelog updates.
- **Developer experience audit**: Score quickstart completeness, auth docs, API reference, and error troubleshooting guides.
- **Markdown sign-off report**: Combine all sections into a clear SDK launch-readiness report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_sdk_surface` | Audit naming consistency, typed error hierarchy, request IDs, and param counts. |
| `audit_sdk_resilience` | Verify default timeouts, backoff/jitter, retries, idempotency, and cancellation. |
| `audit_pagination_and_semver` | Check pagination iterators, opaque cursors, SemVer policy, and deprecation notices. |
| `audit_sdk_dx_quickstart` | Evaluate 5-minute quickstart, runnable examples, reference docs, and troubleshooting. |
| `render_sdk_review` | Render a Markdown public SDK ergonomics review report. |

## CLI Usage / 命令行用法
```text
python -m src.sdk_design_skill --list-tools
python -m src.sdk_design_skill --tool audit_sdk_resilience --args '{"default_timeout_sec":30,"exponential_backoff_jitter":true,"supports_cancellation":true,"supports_idempotency_key":true,"max_retries":3}'
```

## Python API / Python 调用示例
```python
from src.sdk_design_skill import handle_tool

res = handle_tool(
    "audit_pagination_and_semver",
    {"auto_paginator": True, "opaque_cursors": True, "semver_committed": True, "deprecation_warnings": True, "changelog_maintained": True},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
