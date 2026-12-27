# Multi-Version OpenAPI Matrix & Deprecate (`api-version-diff`)

**多版本 OpenAPI 兼容矩阵与废弃追踪器** — Pure Python 3.12 stdlib tool comparing v1/v2/v3 OpenAPI specs to build operation support matrices, surface deprecated operations with sunset countdowns, and generate upgrade migration guides.

## MCP Tools

- `build_version_matrix`: maps every `METHOD /path` across multiple named API versions (`active`, `deprecated`, `absent`).
- `diff_two_versions`: flags added, removed, newly deprecated operations, and removed required/optional query parameters between two specs.
- `audit_deprecation_sunset`: checks deprecated operations for `x-sunset` dates and computes days remaining relative to `as_of`.
- `render_version_matrix_markdown`: renders a concise Markdown multi-version support matrix and deprecation timeline.

## CLI Usage

```bash
python -m src.api_version_diff --list-tools
python -m src.api_version_diff --tool build_version_matrix --args '{"versions": {"v1": {"paths": {"/a": {"get": {}}}}, "v2": {"paths": {"/a": {"get": {"deprecated": true}}, "/b": {"post": {}}}}}}'
```

## 中文说明

纯 Python 标准库多版本 OpenAPI 对比与废弃治理器，生成端点兼容矩阵、参数破坏性变更清单与下线倒计时追踪报告。
