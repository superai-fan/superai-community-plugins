# HTTP Reporting-API & NEL Auditor (`superai-http-csp-report`)

Offline parser, validator, and failure-sampling simulator for HTTP `Reporting-Endpoints`, legacy `Report-To`, and `NEL` headers.
离线解析、校验并模拟 HTTP `Reporting-Endpoints`、旧版 `Report-To` 与 `NEL` 网络错误日志响应头。

## Features / 核心功能

- Parse modern Structured-Field `Reporting-Endpoints` (`name="https://..."`) and enforce HTTPS endpoints.
- Parse and audit legacy JSON `Report-To` header groups (flagging deprecation, missing `max_age`, and insecure URLs).
- Parse and validate `NEL` (Network Error Logging) JSON policies including `report_to`, `max_age`, `success_fraction`, and `failure_fraction`.
- Cross-check `NEL.report_to` references against declared `Reporting-Endpoints` or `Report-To` groups.
- Simulate expected report volume per 100k requests under success/failure sampling fractions.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_reporting_endpoints` | Parse HTTP `Reporting-Endpoints` structured-field header entries. |
| `parse_report_to` | Parse legacy JSON `Report-To` header groups with syntax diagnostics. |
| `audit_nel_policy` | Validate an `NEL` JSON header against endpoint declarations and fraction bounds. |
| `simulate_report_sampling` | Estimate report counts and payload volume from traffic, error rate, and sampling fractions. |
| `reporting_audit_summary` | Combine `Reporting-Endpoints`, `Report-To`, and `NEL` audits into a single readiness score. |

## CLI Usage / 命令行用法

```bash
python -m src.http_csp_report --list-tools
python -m src.http_csp_report --tool parse_reporting_endpoints --args '{"header": "main=\"https://reports.example.com/ingest\""}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "reporting_audit_summary",
    {
        "reporting_endpoints": 'default="https://reports.example.com/v1"',
        "nel": '{"report_to":"default","max_age":2592000,"failure_fraction":1.0,"success_fraction":0.01}',
    },
)
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
