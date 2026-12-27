# Base & Radix Binary Codec / 多进制与位运算编解码器

Pure-Python 3.12 stdlib multi-radix converter, Base32/Base36/Base58 encoder, Protobuf Varint/ZigZag & MIDI VLQ codec, bitmask inspector, and hex dump formatter.
纯 Python 3.12 标准库多进制转换、Base32/Base36/Base58 编解码、Varint/ZigZag/VLQ 变长整数、位掩码解析与 Hex Dump 格式化工具，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Radix Integer Conversion**: Converts integers across base 2, 8, 10, 16, 32, and 36 (or any custom radix 2..36) with byte-length and endianness views.
  **多进制整数互转**：支持 2～36 进制任意互转并输出大小端字节序表示。
- **Base32 & Base58 Byte Codecs**: Pure-Python RFC 4648 Base32 and Bitcoin-alphabet Base58 encoding/decoding for arbitrary hex or UTF-8 inputs.
  **Base32 / Base58 字节编解码**：纯 Python 实现，零可疑解码器依赖。
- **Varint, ZigZag & VLQ**: Encodes/decodes unsigned LEB128 Varint, signed ZigZag Varint, and big-endian MIDI VLQ byte streams.
  **变长整数编解码**：支持无符号 Varint、有符号 ZigZag 以及大端 VLQ。
- **Bitmask Inspector & Hex Dump**: Decodes bit positions, named bitflags, popcount, AND/OR/XOR masks, and formats canonical 16-byte-wide hex dumps with ASCII sidebars.
  **位标志解析与 Hex Dump**：展示置位比特、命名标志、汉明重量与带 ASCII 侧栏的十六进制转储。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `convert_radix` | Convert an integer across radices (2..36) with grouped binary/hex and endian views. |
| `encode_decode_bytes` | Encode or decode bytes via `hex`, `base32`, or `base58`. |
| `varint_codec` | Encode or decode `varint` (LEB128), `zigzag`, or `vlq` integers. |
| `inspect_bitmask` | Inspect set bits, named bitflags, popcount, and bitwise masks. |
| `format_hex_dump` | Format text or hex bytes into a classic hex dump with ASCII sidebar. |

## CLI Usage / 命令行用法

```bash
python -m src.base_radix_codec --list-tools
python -m src.base_radix_codec --tool convert_radix --args '{"value": "255", "from_base": 10}'
```

## Python API Example / Python 调用示例

```python
from src.base_radix_codec import handle_tool

out = handle_tool("varint_codec", {"mode": "encode", "encoding": "zigzag", "value": -42})
print(out["ok"], out["result"]["hex"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
