# Arithmetic & rANS Lab / 算术编码与 rANS 熵编码工具

Pure-Python integer arithmetic coding and rANS-lite entropy coding laboratory. Encode and decode text sequences losslessly, compare achieved bits-per-symbol against theoretical Shannon entropy, and inspect normalized frequency tables.

纯 Python 整数算术编码与轻量级 rANS 熵编码工具，支持无损编解码、实际每符号比特数与香农熵下界对比，以及归一化频数表分析。

## Features / 核心功能

- **Arithmetic Encode (`arith_encode`)**: 32-bit integer range-based arithmetic coder returning packed bitstring, byte count, bits/symbol, and Shannon entropy efficiency.
- **Arithmetic Decode (`arith_decode`)**: Exact inverse decoder recovering the original text from bitstream, frequency table, and length.
- **rANS Encode/Decode (`rans_roundtrip`)**: Byte-aligned 12-bit CDF range Asymmetric Numeral Systems encoder/decoder with exact round-trip verification and efficiency comparison.
- **Entropy Comparison (`compare_coders`)**: Benchmark Shannon entropy lower bound, fixed-width baseline, arithmetic coding, and rANS-lite on any input text.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `arith_encode` | Encode text with 32-bit integer arithmetic coder | 使用 32 位整数算术编码压缩文本 |
| `arith_decode` | Decode arithmetic bitstream back to text | 解码算术编码比特流还原文本 |
| `rans_roundtrip` | Encode/decode text with byte-aligned rANS-lite | 执行轻量 rANS 编解码并验证往返一致 |
| `compare_coders` | Compare Shannon limit vs arithmetic and rANS | 对比香农熵极限与算术编码/rANS 效率 |

## CLI Usage / 命令行用法

```bash
python -m src.huffman_arith_lab --list-tools
python -m src.huffman_arith_lab --tool compare_coders --args '{"text": "aaaabbbccd"}'
```

## Python API Example / Python 调用示例

```python
from src.huffman_arith_lab import handle_tool

res = handle_tool("rans_roundtrip", {"text": "abracadabraabracadabra"})
print(res["result"]["exact_match"])  # True
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
