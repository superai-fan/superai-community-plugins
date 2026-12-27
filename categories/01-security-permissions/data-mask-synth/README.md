# Data Masking & Synthetic Generator / 数据脱敏与合成测试生成器

Pure-Python 3.12 stdlib offline format-preserving PII masker and deterministic synthetic test-data generator.
纯 Python 3.12 标准库离线格式保留 PII 脱敏与确定性合成测试数据生成插件。

- Homepage: <https://superai.fan/plugins/data-mask-synth>
- License: MIT

## Features / 核心功能

- **Deterministic Format-Preserving Masking**: Uses salted HMAC-SHA256 to replace emails, phones (`+1-555-01xx`), SSN-like IDs, Luhn-valid payment card numbers, names, and dates consistently across datasets.
  **确定性格式保留脱敏**：基于加盐 HMAC-SHA256 稳定替换邮箱、电话、证件号、Luhn 校验卡号、姓名与日期，保证跨记录引用一致性。
- **Record & Text Pipelines**: Supports both free-form text scanning (`mask_text`) and structured JSON record arrays with field-level strategy control (`mask_records`).
  **文本与结构化双模式**：同时支持自由文本扫描脱敏与结构化记录字段级脱敏策略。
- **Synthetic Test Data Generator**: Generates reproducible fictional user records using RFC 2606 domains (`example.com`/`example.org`) and Luhn-valid test cards.
  **可复现合成数据**：生成基于 `example.com`/`example.org` 与 `+1-555-01xx` 的确定性测试样本。
- **Zero-Leak Verification Audit**: Verifies masked outputs contain zero residual original PII values and flags any unmasked patterns with an audit report.
  **零残留泄漏核验**：核对原值残留与模式命中情况并输出完整脱敏审计报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `mask_text` | Mask emails, phones, IDs, card numbers, and dates inside free text. |
| `mask_records` | Format-preserving masking/tokenization on structured JSON records with audit summary. |
| `generate_synthetic_records` | Generate deterministic synthetic user/payment test records. |
| `verify_masked` | Audit masked records or text for residual original PII leaks. |
| `generate_luhn_card` | Generate a deterministic Luhn-valid synthetic card number with check digit validation. |

## CLI Usage / 命令行用法

```bash
python -m src.data_mask_synth --list-tools
python -m src.data_mask_synth --tool generate_synthetic_records --args '{"count": 2, "seed": "qa-2026"}'
```

## Python API Example / Python 调用示例

```python
from src.data_mask_synth import handle_tool

out = handle_tool("mask_text", {
    "text": "Contact alice@example.org or +1-555-0199",
    "salt": "demo-salt",
})
print(out["ok"], out["result"]["masked_text"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
