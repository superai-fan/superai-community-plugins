# Email MIME & Attachment Auditor / 邮件 MIME 与附件安全审计器

Pure-Python 3.12 stdlib offline auditor for RFC 2045/2046 MIME message trees, attachment extension risks, `text/plain` vs `text/html` balance, and RFC 5322 header/line-length hygiene.
纯 Python 3.12 标准库离线 RFC 2045/2046 MIME 邮件结构解析、附件风险识别、纯文本与 HTML 平衡度及邮件头行长审计工具。

- Homepage: <https://superai.fan/plugins/email-mime-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multipart Tree Inspection**: Parses nested MIME parts reporting content type, charset, transfer encoding, disposition, filename, and payload byte size.
  **多部分结构树解析**：提取各级 MIME 部件类型、字符集、编码、文件名与大小。
- **Attachment Safety Checks**: Flags risky extensions, double-extension spoofing (e.g. `report.pdf.exe`), oversized files, and MIME-type vs extension mismatches.
  **附件安全审计**：识别危险扩展名、双扩展名伪装、超大附件与类型不匹配风险。
- **Body Balance & Active Content**: Checks whether `text/plain` accompanies `text/html`, flags HTML-only mail, empty bodies, and active script tags inside HTML parts.
  **正文平衡与脚本检测**：检查纯文本兜底版本及 HTML 正文中的可疑脚本标记。
- **Header & Line-Length Compliance**: Verifies `From`, `Date`, `Message-ID`, `MIME-Version`, and flags lines exceeding RFC 5322 998-byte limits.
  **邮件头与行长合规**：核验必填头字段并检测超长行。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_mime_tree` | Parse an RFC 2045/2046 MIME message into a structured multipart tree. |
| `audit_attachments` | Audit attachments for risky extensions, double extensions, and size limits. |
| `audit_headers_and_lines` | Check required RFC 5322 headers and line-length limits. |
| `check_body_balance` | Check `text/plain` vs `text/html` presence, ratio, and active tags. |
| `audit_mime_message` | Run the complete MIME audit and compute score/verdict. |

## CLI Usage / 命令行用法

```bash
python -m src.email_mime_audit --list-tools
python -m src.email_mime_audit --tool check_body_balance --args '{"raw_mime": "From: a@example.com\nContent-Type: text/plain\n\nHello"}'
```

## Python API Example / Python 调用示例

```python
from src.email_mime_audit import handle_tool

msg = "From: alice@example.com\nDate: Sat, 26 Dec 2026 10:00:00 +0000\nMessage-ID: <m1@example.com>\nContent-Type: text/plain\n\nHi"
out = handle_tool("audit_mime_message", {"raw_mime": msg})
print(out["ok"], out["result"]["verdict"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
