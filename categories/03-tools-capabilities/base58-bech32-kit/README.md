# Base58Check, Bech32 & Checksum Kit / Base58Check / Bech32 与校验和工具

Pure-Python 3.12 stdlib toolkit for Base58Check, Bech32/Bech32m (BIP-173/350), Luhn, Damm, ISO-7064 mod-97, CRC32, and Adler32 with error diagnostics and zero network calls.
纯 Python 3.12 标准库 Base58Check、Bech32/Bech32m 与常用校验和编解码及错位诊断工具，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Base58Check Codec**: Encodes/decodes versioned payloads with 4-byte double-SHA-256 checksums, rejecting corrupted bytes cleanly.
  **Base58Check 编解码**：内置双 SHA-256 校验码生成与校验。
- **Bech32 & Bech32m (BIP-173 / BIP-350)**: Full polymod checksum encoding/decoding, HRP casing checks, 5-bit/8-bit `convertbits`, and automatic variant detection.
  **Bech32 / Bech32m 支持**：完整实现多项式校验与规范变体识别。
- **Standard Checksums**: Computes or verifies `luhn`, `damm` (quasigroup), `mod97` (ISO 7064), `crc32`, and `adler32`.
  **多算法校验和**：覆盖金融与传输领域常见校验算法。
- **Error Diagnostics**: Pinpoints candidate single-digit substitutions and adjacent transpositions that restore Luhn or Damm validity.
  **单字符错误诊断**：自动给出可恢复校验通过的候选修正项。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `base58check_codec` | Encode or decode Base58Check versioned payloads with double-SHA-256 checksums. |
| `bech32_codec` | Encode or decode Bech32 / Bech32m strings with HRP and polymod verification. |
| `checksum_compute` | Compute or verify `luhn`, `damm`, `mod97`, `crc32`, or `adler32` checksums. |
| `diagnose_check_digit` | Diagnose invalid Luhn or Damm numbers with single-digit/transposition fix suggestions. |
| `verify_encoding_batch` | Validate a batch of Base58Check, Bech32/Bech32m, or Luhn strings. |

## CLI Usage / 命令行用法

```bash
python -m src.base58_bech32_kit --list-tools
python -m src.base58_bech32_kit --tool checksum_compute --args '{"algorithm": "luhn", "data": "7992739871"}'
```

## Python API Example / Python 调用示例

```python
from src.base58_bech32_kit import handle_tool

out = handle_tool("bech32_codec", {"mode": "encode", "hrp": "demo", "hex_bytes": "0014751e76e8", "variant": "bech32m"})
print(out["ok"], out["result"]["encoded"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
