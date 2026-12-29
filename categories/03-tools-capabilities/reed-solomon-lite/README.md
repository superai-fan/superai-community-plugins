# Reed-Solomon Lite / 里德-所罗门与汉明纠错编解码

Pure-Python GF(256) Reed-Solomon and Hamming(7,4)/SECDED(8,4) forward error correction (FEC) toolkit for encoding parity, computing syndromes, locating and correcting errors via Berlekamp-Massey/Forney, and simulating burst errors.

纯 Python GF(256) 里德-所罗门与汉明 (7,4)/SECDED(8,4) 前向纠错工具箱，实现校验生成、伴随式计算、Berlekamp-Massey/Forney 错误定位与纠正，以及突发错误恢复测试。

## Features / 核心功能

- **Reed-Solomon Encode (`rs_encode`)**: Encode UTF-8 text or raw byte lists over GF(256) (`0x11d`) with `nsym` parity symbols (corrects up to `nsym // 2` corrupted bytes).
- **Reed-Solomon Decode (`rs_decode`)**: Compute syndromes, run Berlekamp-Massey error-locator + Chien search + Forney error-magnitude correction, returning decoded bytes/text and corrected positions.
- **Hamming / SECDED Encode (`hamming_secded_encode`)**: Encode 4-bit nibbles into Hamming(7,4) or extended SECDED(8,4) codewords.
- **Hamming / SECDED Decode (`hamming_secded_decode`)**: Correct single-bit flips and detect uncorrectable double-bit errors in SECDED(8,4) mode.
- **Burst Error Sim (`simulate_burst_error`)**: Inject controlled byte flips/XORs into an encoded RS block and report exact recovery status.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `rs_encode` | Encode bytes/text with GF(256) Reed-Solomon parity | 使用 GF(256) RS 码生成校验字节 |
| `rs_decode` | Compute syndromes and correct RS byte errors | 计算伴随式并纠正 RS 字节错误 |
| `hamming_secded_encode` | Encode nibbles into Hamming(7,4)/SECDED(8,4) | 编码 4 位半字节为汉明/SECDED 码字 |
| `hamming_secded_decode` | Decode and correct/detect Hamming/SECDED bit flips | 解码并纠单错/检双错 |
| `simulate_burst_error` | Inject burst corruption and test RS recovery | 注入突发错误并验证 RS 恢复能力 |

## CLI Usage / 命令行用法

```bash
python -m src.reed_solomon_lite --list-tools
python -m src.reed_solomon_lite --tool rs_encode --args '{"text": "hello", "nsym": 6}'
```

## Python API Example / Python 调用示例

```python
from src.reed_solomon_lite import handle_tool

enc = handle_tool("rs_encode", {"text": "superai", "nsym": 6})
cw = list(enc["result"]["codeword"])
cw[0] ^= 0xFF
cw[3] ^= 0x55
dec = handle_tool("rs_decode", {"codeword": cw, "nsym": 6})
print(dec["result"]["text"])  # "superai"
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
