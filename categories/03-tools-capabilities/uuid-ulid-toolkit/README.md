# UUID & ULID Toolkit / UUID 与 ULID 生成解析工具包

Pure-Python 3.12 stdlib generator, parser, format converter, and monotonicity validator for UUID (v1, v3, v4, v5, RFC 9562 v7) and Crockford Base32 ULIDs.
纯 Python 3.12 标准库 UUID (v1/v3/v4/v5/v7) 与 ULID 生成、解析、互转及单调排序校验插件，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Full Version Support**: Generates UUIDv1, UUIDv3 (MD5), UUIDv4 (random), UUIDv5 (SHA-1), RFC 9562 UUIDv7 (Unix-ms sortable), and monotonic Crockford Base32 ULIDs.
  **全版本生成**：支持 v1/v3/v4/v5/v7 与单调递增 ULID 批量生成。
- **Timestamp & Metadata Inspection**: Extracts embedded UTC timestamps from UUIDv1, UUIDv7, and ULID, plus version, variant, hex, URN, and 128-bit integer views.
  **时间戳与元数据解析**：精准提取时间字段、版本、变体与多种编码表示。
- **Lossless Representation Conversion**: Converts any 128-bit identifier between canonical hyphenated UUID, compact hex, URN, Crockford Base32 (ULID form), and spaced byte hex.
  **无损格式互转**：在标准 UUID、Hex、URN、ULID Base32 与字节序间自由转换。
- **Monotonicity & Batch QA**: Verifies strict sort order across UUIDv7/ULID sequences and audits batches for duplicates, version mix, and malformed values.
  **单调性与批量审计**：检测乱序对、时间戳回退与重复标识。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_ids` | Generate UUID (v1/v3/v4/v5/v7) or ULID identifiers in single or batch mode. |
| `inspect_id` | Parse a UUID or ULID and extract version, variant, timestamp, and encodings. |
| `convert_id` | Convert a UUID/ULID between `canonical`, `hex`, `urn`, `ulid_base32`, and `bytes_hex`. |
| `check_monotonic_order` | Verify strict monotonic ordering and timestamp progression for a list of IDs. |
| `validate_id_batch` | Validate a batch of UUID/ULID strings summarizing versions, duplicates, and errors. |

## CLI Usage / 命令行用法

```bash
python -m src.uuid_ulid_toolkit --list-tools
python -m src.uuid_ulid_toolkit --tool generate_ids --args '{"kind": "uuid7", "count": 3}'
```

## Python API Example / Python 调用示例

```python
from src.uuid_ulid_toolkit import handle_tool

out = handle_tool("generate_ids", {"kind": "ulid", "count": 2, "monotonic": True})
print(out["ok"], out["result"]["ids"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
