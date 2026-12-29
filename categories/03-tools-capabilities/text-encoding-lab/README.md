# Text Encoding & Unicode Lab / 文本编码与 Unicode 工作台

Pure-Python 3.12 stdlib workbench for Unicode inspection, normalization, anomaly/mojibake detection, homoglyph checks, and safe escaping conversions.
纯 Python 3.12 标准库字符编码、Unicode 规范化、乱码与易混淆字符审计以及多种转义格式编解码工作台，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Unicode Inspection**: Lists codepoints, official Unicode names, general categories, script classifications, UTF-8/UTF-16/UTF-32 byte lengths, and East Asian display width.
  **码点与字节分析**：输出每个字符的码点、官方名称、分类、文字系统、UTF 字节长度及东亚显示宽度。
- **Normalization & Diff**: Normalizes text with `NFC`, `NFD`, `NFKC`, or `NFKD` and reports byte/codepoint deltas.
  **规范化对比**：支持四种标准规范化形式并统计前后码点与字节变化。
- **Anomaly & Confusable Audit**: Detects control characters, invisible format chars, bidirectional overrides, mixed-script homoglyph words, and suspected mojibake sequences.
  **异常与易混淆检测**：识别控制字符、不可见格式符、双向控制符、跨文字系统形近字及疑似乱码。
- **Escaping & Mojibake Repair**: Encodes/decodes `url`, `url_plus`, `html`, `json`, `csv`, `punycode`, `unicode_escape`, and `hex_bytes`, plus safe encoding-roundtrip mojibake repair candidates.
  **转义编解码与乱码修复**：支持常见格式安全互转并给出乱码还原候选结果。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `inspect_unicode` | Inspect codepoints, Unicode names, scripts, byte lengths, and display width. |
| `normalize_unicode` | Normalize text (`NFC`/`NFD`/`NFKC`/`NFKD`) and compare byte/codepoint counts. |
| `audit_text_anomalies` | Detect control chars, invisible/bidi chars, mixed-script confusables, and mojibake. |
| `convert_escape` | Encode or decode `url`, `url_plus`, `html`, `json`, `csv`, `punycode`, `unicode_escape`, or `hex_bytes`. |
| `repair_mojibake` | Attempt safe mojibake decoding repairs and rank candidates by script cleanliness. |

## CLI Usage / 命令行用法

```bash
python -m src.text_encoding_lab --list-tools
python -m src.text_encoding_lab --tool inspect_unicode --args '{"text": "Hi 你好"}'
```

## Python API Example / Python 调用示例

```python
from src.text_encoding_lab import handle_tool

out = handle_tool("convert_escape", {"text": "a+b & c=1", "scheme": "url", "mode": "encode"})
print(out["ok"], out["result"]["output"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
