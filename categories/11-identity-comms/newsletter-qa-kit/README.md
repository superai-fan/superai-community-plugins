# HTML Newsletter QA Kit / HTML 邮件简报预检工具

Pure-Python 3.12 stdlib pre-flight auditor for HTML email newsletters covering plain-text parity, unsubscribe compliance, images/links, inline styles, and spam-trigger cues.
纯 Python 3.12 标准库 HTML 邮件简报发前预检工具，覆盖纯文本一致性、退订合规、图文与链接、内联样式提示与垃圾邮件触发词扫描。

- Homepage: <https://superai.fan/plugins/newsletter-qa-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Plain-Text Fallback Parity**: Compares extracted HTML text tokens against the accompanying `text/plain` alternative to ensure feature parity.
  **纯文本兜底一致性**：比对 HTML 可见正文与纯文本版本重合度。
- **Unsubscribe & RFC 8058 Checks**: Detects EN/ZH visible unsubscribe cues plus `List-Unsubscribe` / `List-Unsubscribe-Post` header presence.
  **退订合规校验**：检测中英文可见退订入口与一键退订头信息。
- **Images, Links & Client Compatibility**: Checks missing `alt`, link density, insecure HTTP links, active script tags, and CSS grid/flex email-client risks.
  **图文链接与客户端兼容**：检查 `alt` 覆盖、链接密度、不安全协议与邮件客户端样式风险。
- **Spam-Trigger Cue Scanning**: Flags aggressive phrases, excessive exclamation marks, and ALL-CAPS subject lines.
  **反垃圾触发词扫描**：识别高频营销触发词、过多感叹号与全大写标题。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_html_newsletter` | Run full pre-flight QA across HTML, plain text, subject, and headers. |
| `check_unsubscribe_compliance` | Verify visible unsubscribe cues and `List-Unsubscribe` headers. |
| `scan_spam_triggers` | Scan subject and body text for spam-trigger cues and formatting risks. |
| `inspect_images_and_links` | Audit `<img>` alt/dimensions and `<a>` scheme/density counts. |
| `check_plain_text_parity` | Compare HTML visible text against `text/plain` fallback coverage. |

## CLI Usage / 命令行用法

```bash
python -m src.newsletter_qa_kit --list-tools
python -m src.newsletter_qa_kit --tool scan_spam_triggers --args '{"subject": "Weekly Digest", "text": "Read our latest release notes."}'
```

## Python API Example / Python 调用示例

```python
from src.newsletter_qa_kit import handle_tool

out = handle_tool("audit_html_newsletter", {"html_content": "<html><body><p>Hello world. <a href='https://example.com/unsub'>Unsubscribe</a></p></body></html>"})
print(out["ok"], out["result"]["score"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
