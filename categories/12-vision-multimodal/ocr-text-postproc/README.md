# OCR Text Post-Processor / OCR 文本后处理器

Pure-Python 3.12 standard-library OCR output post-processor for cleaning noisy text, fixing common glyph confusions, sorting bounding-box blocks into reading order, and extracting structured key-value pairs and tables.

纯 Python 3.12 标准库实现的 OCR 文本后处理器，支持中英文空格规范化、跨行断词拼接、形近字符纠正、边界框阅读顺序排序及结构化 KV/表格提取。

## Features / 核心特性

- **Text Cleanup (`clean_ocr_text`)**: Repairs hyphenated line breaks, normalizes CJK/Latin spacing, collapses duplicate spaces/newlines, and applies context-aware glyph fixes (`rn` -> `m`, `0`/`O`, `1`/`l`/`I` in numeric or word contexts).
- **Reading-Order Sorting (`sort_reading_order`)**: Groups OCR bounding-box blocks into single- or multi-column reading order using row tolerance and column detection.
- **Structured Extraction (`extract_kv_and_tables`)**: Extracts `Key: Value` / `键：值` pairs and pipe/tab-separated or whitespace-aligned tabular blocks.

## Tools / 工具规范 (SuperAI / MCP / DSH)

| Tool | Description |
|---|---|
| `clean_ocr_text` | Normalize spacing, join hyphenated breaks, and repair common OCR glyph confusions. |
| `sort_reading_order` | Sort OCR text blocks with bounding boxes `[x, y, w, h]` into natural reading order. |
| `extract_kv_and_tables` | Extract structured key-value pairs and tables from cleaned OCR text. |

## CLI Usage / 命令行用法

```bash
python src/ocr_text_postproc.py --list-tools
python src/ocr_text_postproc.py --tool clean_ocr_text --args '{"text": "中文English 1O0\ninter-\nnational"}'
```

## Python API Example / Python 调用示例

```python
from ocr_text_postproc import handle_tool

res = handle_tool("clean_ocr_text", {"text": "docu-\nment 2O26 年OCR识别"})
assert res["ok"]
print(res["result"]["text"])
```

## License & Links / 许可证与链接

- License: MIT
- Homepage: [https://superai.fan](https://superai.fan)
- Repository: [https://github.com/superai-fan](https://github.com/superai-fan)
