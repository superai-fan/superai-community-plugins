# Stdlib Compression Benchmark / 标准库压缩算法基准分析器

Pure-Python 3.12 stdlib benchmark and entropy analyzer across `zlib`, `gzip`, `bz2`, and `lzma` with SHA-256 round-trip verification and zero network calls.
纯 Python 3.12 标准库压缩算法基准与信息熵分析工具，支持 `zlib`/`gzip`/`bz2`/`lzma` 对比测试、往返完整性校验与分块损耗评估。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Codec Benchmarking**: Compares `zlib`, `gzip`, `bz2`, and `lzma` on compressed size, ratio, space savings, encode/decode time, throughput, and round-trip SHA-256 match.
  **多算法横向对比**：同时评估压缩比、耗时、吞吐与 SHA-256 往返一致性。
- **Level Sweep & Tradeoffs**: Sweeps levels (e.g., 1/3/6/9) for a chosen codec to highlight diminishing returns.
  **压缩级别曲线**：展示不同级别下的压缩率与耗时权衡。
- **Chunked vs Whole-Blob Analysis**: Measures overhead and ratio degradation across configurable streaming chunk sizes.
  **分块 vs 整包对比**：量化流式分块压缩带来的头部开销与效率损失。
- **Shannon Entropy Estimation**: Computes bits-per-byte entropy, unique byte count, and compressibility verdict before choosing a codec.
  **香农熵评估**：计算每字节信息熵并预判数据可压缩性。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `benchmark_codecs` | Benchmark `zlib`, `gzip`, `bz2`, and `lzma` on a payload with SHA-256 verification. |
| `sweep_levels` | Sweep compression levels for a chosen codec and compare ratio vs latency. |
| `analyze_chunking` | Compare whole-blob vs fixed-size chunked compression overhead and ratios. |
| `estimate_entropy` | Compute Shannon entropy (bits/byte) and compressibility verdict for a payload. |
| `codec_roundtrip` | Compress or decompress a payload using hex transport with integrity hashing. |

## CLI Usage / 命令行用法

```bash
python -m src.compression_bench --list-tools
python -m src.compression_bench --tool benchmark_codecs --args '{"text": "superai plugin benchmark payload "}'
```

## Python API Example / Python 调用示例

```python
from src.compression_bench import handle_tool

out = handle_tool("estimate_entropy", {"text": "aaaaaaaaaa"})
print(out["ok"], out["result"]["entropy_bits_per_byte"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
