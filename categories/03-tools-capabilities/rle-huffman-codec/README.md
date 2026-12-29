# RLE, BWT, MTF & Huffman Codec / RLE / BWT / MTF 与哈夫曼编码器

Pure-Python 3.12 stdlib lossless codec workbench implementing RLE, Move-To-Front (MTF), Burrows-Wheeler Transform (BWT), and canonical Huffman coding with entropy-bound inspection.
纯 Python 3.12 标准库无损编码实验与工具包，完整实现 RLE、MTF、BWT 与规范哈夫曼编解码，并对比理论香农熵下界。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Run-Length Encoding (RLE)**: Encodes/decodes symbol runs safely as structured `[symbol, count]` pairs or escaped compact strings without delimiter ambiguity.
  **行程编码 (RLE)**：支持无歧义的 `[字符, 次数]` 数组编码与紧凑输出。
- **Move-To-Front (MTF)**: Transforms byte streams into locality-exploiting integer indices and measures zero-run density.
  **前移变换 (MTF)**：将局部重复字节转化为低值与零值序列。
- **Burrows-Wheeler Transform (BWT)**: Computes reversible forward/inverse BWT with primary index and quantifies run-length reduction.
  **BWT 变换**：可逆分块排序并统计游程数降幅。
- **Canonical Huffman Coding**: Builds deterministic optimal prefix-free codebooks, packs/unpacks bitstreams, and compares average bits/symbol against Shannon entropy.
  **规范哈夫曼编码**：生成确定性最优前缀码表，衡量编码冗余度。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `rle_codec` | Encode or decode text using lossless Run-Length Encoding (`runs` list). |
| `mtf_codec` | Apply forward or inverse Move-To-Front transform over UTF-8 bytes. |
| `bwt_codec` | Compute forward or inverse Burrows-Wheeler Transform with primary index. |
| `huffman_codec` | Encode or decode text using canonical Huffman coding with entropy stats. |
| `compare_pipeline` | Compare RLE, BWT+MTF+RLE, and Huffman efficiency against Shannon entropy. |

## CLI Usage / 命令行用法

```bash
python -m src.rle_huffman_codec --list-tools
python -m src.rle_huffman_codec --tool bwt_codec --args '{"mode": "encode", "text": "banana"}'
```

## Python API Example / Python 调用示例

```python
from src.rle_huffman_codec import handle_tool

out = handle_tool("huffman_codec", {"mode": "encode", "text": "abracadabra"})
print(out["ok"], out["result"]["avg_bits_per_symbol"], out["result"]["codebook"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
