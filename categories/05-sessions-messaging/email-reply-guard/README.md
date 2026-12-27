# Email Reply Guard / 外发回复防错守卫

Pure Python 3.12 stdlib pre-send sanity checker for outbound email and chat replies. Flags missing attachments, leftover `{{placeholder}}` or `TBD` tokens, risky/hostile tone, excessive reply-all exposure, and length caps before sending.

纯 Python 3.12 标准库实现的外发邮件与回复发送前检查守卫。检测漏发附件、残留模板占位符、过激/高压语气、全员回复风险与字数超限。

## Features / 功能特性

- **Template Placeholder Scan / 占位符扫描**: Detects `{{name}}`, `[INSERT ...]`, `<TODO>`, `TBD`, and `FIXME` leftovers.
- **Missing Attachment Check / 漏带附件检测**: Flags bilingual attachment phrases when `attachment_count == 0`.
- **Tone & Urgency Guard / 语气与情绪检测**: Identifies ALL-CAPS shouting, exclamation bursts, hostile wording, and false-urgency markers.
- **Reply-All & Recipient Safety / 全员回复风险**: Warns on large CC lists, external domain mixing, and missing greeting/sign-off.
- **Preflight Report / 综合预检报告**: Returns `send`, `review`, or `block` verdicts in Markdown or JSON.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `check_placeholders` | Detect leftover template tokens and TODO markers / 检测模板占位符与待填标记 |
| `check_attachments` | Detect missing-attachment references in body text / 检测正文附件提及但未上传 |
| `check_tone_and_length` | Audit risky tone, shouting, and length limits / 检测过激语气与长度上限 |
| `check_recipient_safety` | Flag reply-all blast radius and external mixing / 检测全员回复与外部域名混发 |
| `run_preflight_guard` | Run all checks and emit send/review/block verdict / 执行全量预检并给出判定 |

## CLI Usage / 命令行用法

```bash
python -m src.email_reply_guard --list-tools
python -m src.email_reply_guard --tool run_preflight_guard --args '{"body":"Hi {{name}}, please see attached deck.","attachment_count":0}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "run_preflight_guard",
    {"subject": "Q4 Plan", "body": "Please find attached the summary.", "attachment_count": 0},
)
print(out["result"]["verdict"], [i["code"] for i in out["result"]["issues"]])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
