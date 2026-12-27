# Email Draft Studio / 双语邮件草稿工坊

Professional bilingual (`en` / `zh`) email draft generator, RFC-2822 header validator, tone adjuster, and safe MIME multipart preview formatter.

专业双语邮件草稿生成工坊，支持多种商务邮件模板、RFC-2822 邮件头合规与注入校验、语气调节以及安全 MIME 预览生成。

## Features / 核心特性

- **Bilingual Templates**: Generates `follow-up`, `cold-outreach`, `status-report`, `apology`, and `escalation` drafts in English and Chinese.
- **RFC-2822 Header Validator**: Checks address syntax, missing required headers, CR/LF header injection, and overly long subjects.
- **Tone Adjuster**: Adapts draft phrasing to `formal`, `warm`, `concise`, or `urgent` style with transparent change notes.
- **MIME Preview Formatter**: Builds RFC-5322/MIME `multipart/alternative` (plain text + escaped HTML) previews using stdlib `email.message`.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `generate_email_draft` | Generate a structured bilingual email draft by scenario and tone. |
| `validate_rfc2822_headers` | Validate email headers for RFC-2822 syntax and CRLF header injection. |
| `adjust_email_tone` | Adjust an existing email subject and body toward a target tone. |
| `format_mime_preview` | Format validated headers and body into a safe MIME multipart preview. |

## CLI Usage / 命令行用法

```bash
python -m src.email_draft_studio --list-tools
python -m src.email_draft_studio --tool generate_email_draft --args '{"template":"follow-up","lang":"en","recipient":"Alex","topic":"Q1 Proposal"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "validate_rfc2822_headers",
    {
        "headers": {
            "From": "sender@example.com",
            "To": "team@example.org",
            "Subject": "Weekly Sync",
        }
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/email-draft-studio
- Community: https://github.com/superai-fan
- License: MIT
