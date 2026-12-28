# RFC 5322 Address Auditor / RFC 5322 邮件地址头审计器

Offline pure-stdlib RFC 5322/6532 email address and display-name list parser and validator (zero network calls).

纯 Python 3.12 标准库实现的离线 RFC 5322/6532 邮件地址与显示名列表解析及仿冒审计工具，零网络调用。

## Features / 核心特性

- **RFC 5322/6532 header parsing / 地址头解析**: Parses comma-separated `From`/`To`/`Cc` headers preserving quoted display names, quoted local parts, and named groups (`Group: a@example.com, b@example.com;`).
- **Syntax & Unicode checks / 语法与 Unicode 校验**: Flags malformed addresses, length violations, non-ASCII local parts requiring SMTPUTF8, and punycode/IDNA domains.
- **Display-name spoof detection / 仿冒显示名检测**: Spots embedded email addresses in display names, brand/executive mismatch cues, and mixed-script homoglyph lookalikes.
- **Canonical formatting / 规范化输出**: Formats sanitized headers safely quoting special characters per RFC 5322.
- **Markdown audit report / 报告导出**: Summarizes parsed mailboxes and spoofing alerts in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_address_list` | Parse an RFC 5322 address list header including groups and display names. | 解析含群组与显示名的 RFC 5322 邮件地址列表。 |
| `validate_address_entry` | Validate syntax, Unicode/IDNA flags, and length bounds for one mailbox. | 校验单个地址的语法、Unicode/IDNA 与长度规范。 |
| `detect_display_spoofing` | Detect email-in-display-name, brand mismatch, and mixed-script spoofs. | 检测显示名嵌入邮箱、品牌仿冒及混写字形风险。 |
| `format_canonical_header` | Render a safe, properly quoted RFC 5322 address list header string. | 生成带正确引号转义的规范化 RFC 5322 地址头。 |
| `render_addr_audit_markdown` | Export a Markdown audit table of parsed mailboxes and risk flags. | 输出 Markdown 格式邮件地址审计与风险表。 |

## CLI Usage / 命令行用法

```text
python src/rfc5322_addr_qa.py --list-tools
python src/rfc5322_addr_qa.py --tool parse_address_list --args '{"header":"Alice <alice@example.com>, Ops: ops@example.test;"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("parse_address_list", {"header": "Alice <alice@example.com>, Ops: ops@example.test;"})
print(res["ok"], res["result"]["mailbox_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
