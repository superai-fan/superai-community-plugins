# HTTP Status vs Error-Code Coverage Matrix (`api-error-matrix`)

**HTTP 状态码与业务错误码覆盖矩阵器** — Pure Python 3.12 stdlib auditor inspecting OpenAPI 3.x specifications for 4xx/5xx error coverage, error-envelope schema uniformity (`code`, `message`, `retryable`), and generating clean status×operation coverage matrices.

## MCP Tools

- `audit_error_coverage`: verifies every operation documents expected error status codes (e.g. `400`/`401`/`404`/`429`/`500`) and validates error envelope fields.
- `build_status_matrix`: returns a structured HTTP status × operation matrix plus per-status coverage percentages.
- `classify_retryability`: annotates documented error responses with default retryability policies (`retryable`, `backoff`, `non_retryable`).
- `render_error_matrix_markdown`: renders a Markdown matrix table and remediation findings.

## CLI Usage

```bash
python -m src.api_error_matrix --list-tools
python -m src.api_error_matrix --tool build_status_matrix --args '{"spec": {"paths": {"/items": {"get": {"responses": {"200": {}, "401": {}, "500": {}}}}}}}'
```

## 中文说明

纯 Python 标准库 OpenAPI 错误覆盖审计器，检查各接口 4xx/5xx 状态码声明、统一错误信封字段以及重试语义标注，生成状态码覆盖矩阵。
