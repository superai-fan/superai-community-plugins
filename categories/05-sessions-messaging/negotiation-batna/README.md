# Negotiation BATNA Tracker / 谈判让步与筹码追踪器

Pure-Python 3.12 stdlib negotiation thread tracker for offers, concession deltas, unreciprocated gives, ZOPA overlap, and open-terms summaries.
纯 Python 3.12 标准库谈判会话报价、让步差额、单边让步检测、ZOPA 区间与未决条款汇总插件。

- Homepage: <https://superai.fan/plugins/negotiation-batna>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Transcript Signal Extraction**: Extracts positions, numeric offers, conditional trade-offs (`if ... then ...`), and concession cues from EN/ZH negotiation turns.
  **谈判信号提取**：从双语对话中识别立场、报价、交换条件与让步语句。
- **Concession Ledger & Unreciprocated Flags**: Tracks step-by-step numeric concessions per party, computes deltas, and flags consecutive unreciprocated gives.
  **让步台账与单边预警**：核算各方让步幅度并标记连续未获对等回应的单边让步。
- **BATNA & ZOPA Calculator**: Evaluates buyer walk-away ceiling vs seller walk-away floor to detect overlap (`zopa_exists`), midpoint anchor, and surplus.
  **BATNA 与 ZOPA 计算**：判定协议达成区间是否存在并给出中位锚点。
- **Open Terms Summary & Export**: Summarizes agreed vs open terms and renders Markdown or JSON negotiation briefs.
  **未决条款与报告导出**：输出已达成/待议条款清单及 Markdown 或 JSON 简报。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_negotiation_signals` | Extract offers, numeric values, concessions, and trade-offs from turns. |
| `track_concession_ledger` | Compute per-party concession deltas and flag unreciprocated gives. |
| `evaluate_zopa_batna` | Calculate ZOPA overlap, midpoint, and walk-away gap from buyer/seller limits. |
| `summarize_open_terms` | Classify terms as agreed, disputed, or pending across negotiation events. |
| `render_negotiation_brief` | Render a concession ledger or open-terms summary as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.negotiation_batna --list-tools
python -m src.negotiation_batna --tool evaluate_zopa_batna --args '{"buyer_max": 120000, "seller_min": 95000}'
```

## Python API Example / Python 调用示例

```python
from src.negotiation_batna import handle_tool

out = handle_tool(
    "track_concession_ledger",
    {
        "offers": [
            {"party": "buyer", "term": "price", "value": 80},
            {"party": "buyer", "term": "price", "value": 90},
            {"party": "seller", "term": "price", "value": 120},
        ],
    },
)
print(out["ok"], out["result"]["unreciprocated_gives"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
