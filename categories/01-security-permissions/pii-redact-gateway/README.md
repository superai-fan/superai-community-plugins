# PII Redact Gateway / 中英 PII 脱敏网关

Pure-Python 3.12 stdlib bilingual CN/EN PII & sensitive-word redaction gateway with reversible token vault.
纯 Python 3.12 标准库中英双语 PII 与敏感词脱敏网关，支持可逆令牌保险库。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual PII Redaction (`redact_pii`)**: Replaces Chinese mobile numbers, checksum-verified 18-digit CN ID cards (ISO 7064 Mod 11-2), emails, Luhn-verified bank cards, valid IPv4 addresses, US/international phones, and custom sensitive words with deterministic reversible tokens.
  **双语脱敏**：识别并替换中国手机号、18 位身份证号（ISO 7064 校验）、邮箱、银行卡号（Luhn 校验）、IPv4、国际电话及自定义敏感词，生成可逆占位符。
- **Reversible Restore (`restore_pii`)**: Restores tokens back to originals using the returned vault dictionary and reports any missing tokens.
  **保险库还原**：根据令牌映射字典安全还原原文，并报告缺失令牌。
- **Read-Only Detect (`detect_pii`)**: Reports entity types, line numbers, offsets, and masked previews without returning raw values.
  **只读检测**：输出实体类型、行列位置、掩码预览及校验位状态。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `redact_pii` | Redact PII and custom words into a reversible token vault. |
| `restore_pii` | Restore `[TYPE_N]` placeholders from a vault dictionary. |
| `detect_pii` | Detect PII entities with masked previews only. |

## CLI Usage / 命令行用法

```bash
python -m src.pii_redact_gateway --list-tools
python -m src.pii_redact_gateway --tool detect_pii --args '{"text": "contact alice@example.com"}'
```

## Python API Example / Python 调用示例

```python
from src.pii_redact_gateway import handle_tool

redacted = handle_tool("redact_pii", {"text": "Email alice@example.com"})
restored = handle_tool("restore_pii", {
    "text": redacted["result"]["redacted_text"],
    "vault": redacted["result"]["vault"],
})
print(restored["result"]["restored_text"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
