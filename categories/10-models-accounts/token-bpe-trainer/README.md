# Token BPE Trainer / BPE 分词器训练与评测器

Offline pure-Python byte-level Byte-Pair Encoding (BPE) tokenizer trainer, encoder, and decoder with zero network calls.

基于纯 Python 3.12 标准库的离线字节级 BPE 分词器训练、编码、解码与词表对比插件，零网络依赖。

## Features / 核心功能

- Train deterministic byte-level BPE merge rules from bilingual EN/ZH/code sample corpora.
- Encode text into token IDs and measure compression ratio, bytes per token, and word fertility.
- Decode token ID sequences back into exact UTF-8 text with lossless round-trip verification.
- Compare multiple target vocabulary sizes on a corpus and evaluation set to pick efficient merge budgets.

- 从中英文或代码样例语料中训练确定性的字节级 BPE 合并规则。
- 将文本编码为 Token ID 序列，并计算压缩率、每 Token 字节数与词均 Token 肥力。
- 将 Token ID 序列无损解码还原为原始 UTF-8 文本。
- 对比多个目标词表规模在测试集上的分词效率，辅助确定词表预算。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `train_bpe` | Learn byte-level BPE merge rules from a corpus and return portable model JSON. | 从语料训练字节级 BPE 合并规则并返回可序列化词表模型。 |
| `encode_text` | Encode text using trained merge rules and compute compression/fertility metrics. | 使用训练好的合并规则编码文本并计算压缩率与肥力指标。 |
| `decode_tokens` | Decode a list of token IDs back into UTF-8 text using trained merge rules. | 使用训练好的合并规则将 Token ID 列表解码还原为 UTF-8 文本。 |
| `compare_vocab_sizes` | Train and benchmark multiple merge budgets against an evaluation corpus. | 在评估语料上训练并对比多个词表规模的分词效率。 |

## CLI Usage / 命令行用法

```bash
python -m src.token_bpe_trainer --list-tools
python -m src.token_bpe_trainer --tool train_bpe --args '{"corpus": ["hello hello world"], "num_merges": 8}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

trained = handle_tool("train_bpe", {"corpus": ["alpha beta alpha beta"], "num_merges": 10})
model = trained["result"]["model"]
encoded = handle_tool("encode_text", {"model": model, "text": "alpha beta"})
decoded = handle_tool("decode_tokens", {"model": model, "token_ids": encoded["result"]["token_ids"]})
assert decoded["result"]["text"] == "alpha beta"
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
