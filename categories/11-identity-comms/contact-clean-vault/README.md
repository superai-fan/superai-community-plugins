# Contact Clean Vault / 联系人清洗与脱敏金库

Local offline contact normalizer for JSON, CSV, and vCard records featuring E.164 phone validation, email checking, fuzzy duplicate merging, and PII-masked export.

本地离线联系人清洗与脱敏工具，支持 JSON、CSV 与 vCard 解析标准化、E.164 电话与邮箱校验、模糊重复合并以及脱敏通讯录导出。

## Features / 核心特性

- **Multi-Format Normalizer**: Accepts JSON contact arrays, RFC-4180 CSV text, or vCard 3.0/4.0 (`.vcf`) payloads.
- **E.164 & Email Validation**: Formats international/local phone numbers to E.164 using a configurable country code and checks email syntax.
- **Fuzzy Duplicate Merger**: Clusters records by matching normalized email, phone, or `difflib` name similarity while preserving alternate contact channels.
- **PII-Masked Exporter**: Exports to `json`, `csv` (with spreadsheet formula neutralization), or `vcard` under `none`, `partial`, or `full` masking modes.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `normalize_contacts` | Parse and normalize contacts from JSON, CSV, or vCard text with E.164 and email checks. |
| `merge_duplicate_contacts` | Detect and merge exact and fuzzy duplicate contact records cleanly. |
| `export_masked_directory` | Export contacts as JSON, CSV, or vCard with configurable PII masking. |

## CLI Usage / 命令行用法

```bash
python -m src.contact_clean_vault --list-tools
python -m src.contact_clean_vault --tool normalize_contacts --args '{"source_format":"json","records":[{"name":"Alice","email":"ALICE@EXAMPLE.COM","phone":"138 0013 8000"}],"default_country_code":"+86"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "export_masked_directory",
    {
        "records": [{"name": "Alice Smith", "email": "alice@example.com", "phone": "+14155550100"}],
        "output_format": "csv",
        "mask_level": "partial",
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/contact-clean-vault
- Community: https://github.com/superai-fan
- License: MIT
