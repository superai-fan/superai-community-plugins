# SMS Segment Calculator / 短信编码与分段计费计算器

Offline GSM-7 vs UCS-2/UTF-16 SMS encoding and multipart segment calculator built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 GSM-7 与 UCS-2/UTF-16 短信编码及长短信分段计算工具，零网络调用。

## Features / 核心特性

- **Exact GSM-7 & extension septets / 精确七位码计算**: Counts standard GSM-7 characters (1 septet) and extension table characters like `€`, `[`, `]`, `{`, `}`, `|`, `~`, `^`, `\` (2 septets).
- **UCS-2/UTF-16 detection / UCS-2 扩容检测**: Switches automatically to UCS-2 when non-GSM-7 characters appear and computes surrogate-pair code-unit length for emojis.
- **Trigger pinpointing / 触发字符定位**: Lists exact positions, Unicode code points, and smart-quote/dash traps causing segment inflation.
- **GSM-7 transliteration / 安全字符替换**: Replaces typographic quotes, dashes, ellipsis, and non-breaking spaces to restore compact GSM-7 encoding and show segment savings.
- **Campaign cost estimation / 群发成本测算**: Calculates total billable segments and spend with per-segment rates.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_sms_segments` | Detect GSM-7 vs UCS-2 encoding, code units, segments, and remaining space. | 检测编码类型、码元数、分段数与剩余容量。 |
| `find_ucs2_triggers` | Pinpoint characters forcing UCS-2 encoding and GSM-7 2-septet escapes. | 定位触发 UCS-2 扩容的字符及双码元转义符。 |
| `suggest_gsm7_transliteration` | Replace smart punctuation and compare before/after segment counts. | 替换弯引号等字符并对比优化前后分段数。 |
| `estimate_sms_campaign_cost` | Estimate total segments and spend across recipient count and rate. | 根据收件人数与单段费率测算群发总成本。 |
| `render_sms_report_markdown` | Render a concise Markdown SMS encoding and cost analysis card. | 输出简洁的 Markdown 短信编码与成本分析卡。 |

## CLI Usage / 命令行用法

```text
python src/sms_segment_calc.py --list-tools
python src/sms_segment_calc.py --tool analyze_sms_segments --args '{"text":"Hello from SuperAI!"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("analyze_sms_segments", {"text": "Hello from SuperAI!"})
print(res["ok"], res["result"]["encoding"], res["result"]["segments"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
