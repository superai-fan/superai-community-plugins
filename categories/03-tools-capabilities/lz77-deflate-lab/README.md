# LZ77 Deflate Lab / LZ77 滑窗压缩实验工具

Pure-Python educational LZ77 sliding-window compressor and decompressor with token inspection, match-length histograms, window-size sweep benchmarks, and exact lossless round-trip verification.

纯 Python 实现的 LZ77 滑动窗口压缩与解压工具，支持三元组令牌检视、匹配长度分布统计、窗口大小压缩比扫描与严格无损往返验证。

## Features / 核心功能

- **LZ77 Compress (`compress_lz77`)**: Encode text into `(offset, length, next)` tokens with configurable search window, lookahead buffer, and overlapping copy support.
- **LZ77 Decompress (`decompress_lz77`)**: Reconstruct original text from LZ77 tokens with bounds checking and exact byte/char count reporting.
- **Round-Trip Verify (`verify_roundtrip`)**: Compress, decompress, and confirm bit-exact identity alongside estimated wire byte savings.
- **Token Stats (`analyze_tokens`)**: Match-length histogram, offset distribution, literal-only vs back-reference ratio, and average match length.
- **Window Sweep (`sweep_windows`)**: Benchmark compression ratio and token count across multiple window sizes on the same input.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compress_lz77` | Encode text into LZ77 (offset, length, next) tokens | 将文本编码为 LZ77 三元组令牌 |
| `decompress_lz77` | Decode LZ77 tokens back to original text | 将 LZ77 令牌还原为原始文本 |
| `verify_roundtrip` | Compress + decompress and verify exact equality | 执行往返压缩解压并校验完全一致 |
| `analyze_tokens` | Compute match-length and offset histograms | 统计匹配长度直方图与回溯引用比例 |
| `sweep_windows` | Compare ratio and token count across window sizes | 扫描对比不同窗口大小的压缩效率 |

## CLI Usage / 命令行用法

```bash
python -m src.lz77_deflate_lab --list-tools
python -m src.lz77_deflate_lab --tool compress_lz77 --args '{"text": "abracadabraabracadabra", "window_size": 32}'
```

## Python API Example / Python 调用示例

```python
from src.lz77_deflate_lab import handle_tool

res = handle_tool("verify_roundtrip", {"text": "abababababababab"})
print(res["result"]["exact_match"])  # True
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
