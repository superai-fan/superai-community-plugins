# Email List Hygiene Auditor / 邮件列表清洗与角色账号审计器

Offline mailing-list hygiene and role-account auditor implemented in pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线邮件列表清洗与角色账号审计工具，零网络调用。

## Features / 核心特性

- **RFC-style syntax auditing / 语法校验**: Detects missing `@`, invalid local-part dots, oversized addresses, malformed labels, and whitespace issues.
- **Role & disposable classification / 角色与一次性邮箱识别**: Flags shared role prefixes (`info`, `support`, `admin`, `noreply`) and known disposable domains.
- **Domain typo suggestions / 域名拼写纠错**: Suggests likely fixes using edit-distance matching against a configurable known-domain catalog.
- **Canonical deduplication / 规范化去重**: Collapses case differences, plus-tag aliases, and optional Gmail-style dot-insensitivity duplicates.
- **Markdown health report / 健康报告导出**: Summarizes clean, flagged, typo, duplicate, and invalid counts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_email_list` | Run full syntax, role, disposable, typo, and duplicate hygiene checks. | 执行完整的语法、角色、一次性、拼写及去重体检。 |
| `suggest_domain_fixes` | Detect mistyped email domains and suggest nearest canonical domains. | 检测邮箱域名拼写错误并推荐相近的标准域名。 |
| `deduplicate_addresses` | Canonicalize and deduplicate addresses preserving first-seen order. | 规范化并去重邮箱列表，保留首次出现记录。 |
| `classify_role_and_disposable` | Classify addresses into personal, role, and disposable categories. | 将邮箱分为个人、角色账号与一次性邮箱三类。 |
| `render_hygiene_markdown` | Render a concise Markdown mailing-list hygiene summary. | 导出简洁的 Markdown 邮件列表清洗报告。 |

## CLI Usage / 命令行用法

```text
python src/email_list_hygiene.py --list-tools
python src/email_list_hygiene.py --tool audit_email_list --args '{"addresses":["alice@example.com","support@example.com"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_email_list",
    {"addresses": ["alice@example.com", "Alice+news@example.com", "info@example.com"]},
)
print(res["ok"], res["result"]["counts"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
