# Exec Brief Gen / 高管一页纸BLUF简报

Pure Python 3.12 stdlib synthesizer turning long threads into crisp 1-page executive BLUF (Bottom Line Up Front) briefs. Extracts key metrics, decisions, asks, and risks with `[Ref #n]` appendix links and enforces strict word-cap budgets.

纯 Python 3.12 标准库实现的结论前置（BLUF）高管一页纸简报生成器。从长讨论中提炼核心指标、决策、求助项与风险点，保留 `[Ref #n]` 附录溯源并严格控制字数预算。

## Features / 功能特性

- **BLUF Extraction / 结论前置提炼**: Selects the highest-signal bottom-line decision or status headline with turn citations.
- **Structured Buckets / 结构化分栏**: Separates key metrics, decisions, executive asks, and risks into scannable bullets.
- **Appendix Reference Mapping / 附录引用溯源**: Maps every summary bullet back to source turn indexes (`[Ref #n]`).
- **Strict Word-Cap Enforcement / 字数上限控制**: Trims secondary items to stay within `max_words` (default 250) and reports compression telemetry.
- **Markdown & JSON Output / 报告输出**: Exports executive one-pager Markdown or structured JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `extract_brief_signals` | Extract decisions, metrics, asks, and risks with refs / 提取决策、指标、求助与风险 |
| `compose_bluf_headline` | Select bottom-line-up-front headline sentence / 提炼 BLUF 核心结论句 |
| `enforce_word_cap` | Trim brief sections to satisfy a strict word budget / 严格裁剪至字数预算以内 |
| `build_exec_brief` | Assemble complete 1-page BLUF brief with appendix / 构建带附录引用的一页纸简报 |
| `render_exec_brief_report` | Output Markdown one-pager or JSON payload / 输出 Markdown 或 JSON 简报 |

## CLI Usage / 命令行用法

```bash
python -m src.exec_brief_gen --list-tools
python -m src.exec_brief_gen --tool build_exec_brief --args '{"turns":[{"role":"pm","text":"Decision: approve Q1 rollout with 99.9% SLA target."}],"max_words":150}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "build_exec_brief",
    {
        "turns": [
            {"role": "eng", "text": "Latency dropped 42% after pool tuning."},
            {"role": "pm", "text": "Decision: ship v3.0 on 2026-12-30. Ask: executive sign-off by Friday."},
        ],
        "max_words": 180,
    },
)
print(out["result"]["bluf"], out["result"]["word_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
