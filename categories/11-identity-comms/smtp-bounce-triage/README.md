# SMTP Bounce & DSN Triage / SMTP 退信与 DSN 分类器

Pure-Python 3.12 stdlib classifier for SMTP basic (`4xx`/`5xx`) and RFC 3463 enhanced (`4.x.x`/`5.x.x`) bounce codes, RFC 3464 DSN parser, suppression evaluator, and sender health analyzer.
纯 Python 3.12 标准库 SMTP 基础/增强（RFC 3463）退信状态码分类、RFC 3464 DSN 解析、抑制名单决策与发信健康度分析工具。

- Homepage: <https://superai.fan/plugins/smtp-bounce-triage>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 3463 Enhanced Code Classification**: Maps `4.x.x` / `5.x.x` codes plus diagnostic hints to canonical bounce categories (`hard_user_unknown`, `mailbox_full`, `rate_limited`, `auth_block`, `policy_block`, `content_rejected`, `dns_domain_error`, `network_transient`).
  **RFC 3463 增强码分类**：结合状态码与诊断文本精准区分硬退信、软退信、限流、认证拦截与策略拒绝。
- **RFC 3464 DSN Block Parsing**: Extracts recipient, action, status, diagnostic code, and MTA fields from plain-text DSN payloads.
  **DSN 报文解析**：从纯文本 DSN 通知中提取收件人、状态码、诊断信息与 MTA 字段。
- **Suppression Policy Decisions**: Recommends permanent suppression on hard bounces or repeated soft bounces crossing a configurable threshold.
  **抑制名单决策**：基于硬退信与软退信累计阈值输出 `keep_active`、`temp_defer` 或 `suppress_permanently`。
- **Bounce Metrics & Action Playbook**: Calculates hard/soft bounce rates, deliverability health verdict, and prioritized operator fixes.
  **健康指标与处置建议**：统计硬/软退信率并按影响排序给出修复建议。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `classify_smtp_code` | Classify an SMTP basic or enhanced RFC 3463 status code and diagnostic message. |
| `parse_dsn_message` | Parse a plain-text RFC 3464 DSN message and classify each recipient entry. |
| `evaluate_suppression` | Decide whether to keep, defer, or suppress a recipient from bounce events. |
| `compute_bounce_metrics` | Compute hard/soft bounce rates and overall sender health verdict. |
| `recommend_sender_actions` | Generate prioritized remediation actions from a batch of bounce records. |

## CLI Usage / 命令行用法

```bash
python -m src.smtp_bounce_triage --list-tools
python -m src.smtp_bounce_triage --tool classify_smtp_code --args '{"code": "5.1.1", "diagnostic": "User unknown"}'
```

## Python API Example / Python 调用示例

```python
from src.smtp_bounce_triage import handle_tool

out = handle_tool("classify_smtp_code", {"code": "5.7.26", "diagnostic": "DMARC authentication required"})
print(out["ok"], out["result"]["category"], out["result"]["bounce_type"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
