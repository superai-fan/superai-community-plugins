# DKIM Canonicalizer & Hasher / DKIM 规范化与哈希调试器

Offline pure-Python RFC 6376 DKIM header and body canonicalizer (zero network calls).

纯 Python 3.12 标准库实现的离线 RFC 6376 DKIM 邮件头与正文规范化及哈希调试工具，零网络调用。

## Features / 核心特性

- **Header canonicalization / 邮件头规范化**: Implements exact RFC 6376 `simple` (preserve case and folding) and `relaxed` (lowercase names, unfold, collapse WSP, strip edges) rules.
- **Body canonicalization / 正文规范化**: Implements RFC 6376 `simple` (trailing empty-line collapse) and `relaxed` (strip line-ending WSP, collapse WSP runs, drop trailing empty lines) with CRLF normalization and optional `l=` length truncation.
- **Body hash (`bh=`) calculator / 正文哈希计算**: Computes standard SHA-256/SHA-1 base64 `bh=` values and compares against expected hashes.
- **Whitespace-drift debugger / 漂移诊断**: Pinpoints exact lines where a relay altered spaces, tabs, CRLF endings, or appended footers causing DKIM failure.
- **Markdown report export / 调试报告导出**: Outputs clean side-by-side canonicalization results in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `canonicalize_headers` | Apply RFC 6376 `simple` or `relaxed` canonicalization to headers. | 对邮件头执行 RFC 6376 `simple`/`relaxed` 规范化。 |
| `canonicalize_body` | Apply RFC 6376 `simple` or `relaxed` canonicalization to a body. | 对正文执行 RFC 6376 `simple`/`relaxed` 规范化。 |
| `compute_body_hash` | Compute base64 `bh=` digest for a canonicalized message body. | 计算规范化正文的 Base64 `bh=` 摘要值。 |
| `compare_body_drift` | Diff original vs relayed bodies to detect whitespace or footer drift. | 对比原始与转发正文，定位空白或页脚漂移。 |
| `render_canon_markdown` | Render a concise Markdown DKIM canonicalization debug report. | 输出简洁的 Markdown DKIM 规范化调试报告。 |

## CLI Usage / 命令行用法

```text
python src/email_dkim_canon.py --list-tools
python src/email_dkim_canon.py --tool compute_body_hash --args '{"body":"Hello world\r\n","mode":"relaxed"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("compute_body_hash", {"body": "Hello   world \r\n\r\n", "mode": "relaxed"})
print(res["ok"], res["result"]["bh"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
