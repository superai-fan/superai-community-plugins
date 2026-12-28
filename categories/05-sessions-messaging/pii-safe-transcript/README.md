# PII-Safe Transcript / 会话隐私脱敏器

Pure-Python 3.12 stdlib local anonymizer and speaker pseudonymizer for conversation transcripts with coreference preservation and in-memory reversible maps.
纯 Python 3.12 标准库本地会话脱敏与角色假名化插件，保留跨轮指代关系并提供仅限内存的可逆还原映射。

- Homepage: <https://superai.fan/plugins/pii-safe-transcript>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Consistent Entity Redaction**: Replaces emails, URLs, phone numbers, API tokens, IPv4 addresses, Luhn-valid card-like digits, and structured IDs with stable placeholders across turns.
  **一致性实体脱敏**：跨轮次以稳定占位符替换邮箱、链接、电话、令牌、IPv4、类银行卡号及业务编号。
- **Speaker Pseudonymization**: Maps real names and handles to role-preserving pseudonyms (`SPEAKER_01`, `CUSTOMER_A`, `AGENT_01`) while updating inline `@mentions` and references.
  **说话人假名化**：将真实姓名映射为角色代号，并同步替换正文中的 `@提及` 与称呼。
- **In-Memory Reversible Map**: Returns a token map only in memory for authorized `deanonymize_transcript` restoration; zero disk or network persistence.
  **内存可逆映射**：仅在内存中返回还原映射表，零落盘、零联网。
- **Residual Leak Audit & Report**: Scans output for missed PII patterns and emits a Markdown/JSON privacy verification report.
  **残留检测与报告**：复核脱敏结果是否仍含敏感模式，输出 Markdown 或 JSON 校验报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `anonymize_transcript` | Anonymize text or message lists consistently with an in-memory reversible map. |
| `deanonymize_transcript` | Restore placeholders in-memory using a supplied token map. |
| `audit_residual_pii` | Audit anonymized text/messages for residual sensitive patterns. |
| `pseudonymize_speakers` | Replace speaker names and inline references with consistent role labels. |
| `generate_privacy_report` | Format redaction counts and residual audit findings as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.pii_safe_transcript --list-tools
python -m src.pii_safe_transcript --tool anonymize_transcript --args '{"transcript": "Alice: Reach me at alice@example.com or +1-555-0101."}'
```

## Python API Example / Python 调用示例

```python
from src.pii_safe_transcript import handle_tool

out = handle_tool(
    "anonymize_transcript",
    {"transcript": "Alice: Contact alice@example.com\nBob: Thanks Alice!"},
)
print(out["ok"], out["result"]["redaction_counts"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
