# Chat Sentiment Arc / 对话情绪曲线分析

Pure Python 3.12 stdlib turn-by-turn sentiment and empathy trajectory analyzer for bilingual EN/ZH conversations. Detects frustration valleys, recovery slopes, escalation turns, and closing satisfaction scores without external APIs.

纯 Python 3.12 标准库实现的双语对话情绪曲线与共情轨迹分析插件。检测挫败低谷、恢复斜率、升级冲突轮次与收尾满意度评分，零网络依赖。

## Features / 功能特性

- **Turn Sentiment & Empathy / 单轮情绪与共情**: Bilingual lexicon scoring with negation flipping, intensifiers, and empathy phrase detection.
- **Sentiment Arc & Valleys / 情绪曲线与低谷**: Smoothed trajectory, frustration valleys, recovery slope, peak turn, and volatility.
- **Escalation Detection / 升级轮次检测**: Flags sharp drops, anger/urgency cues, and churn/complaint risk phrases.
- **Closing Satisfaction / 收尾满意度**: Computes closing-window satisfaction proxy (0-100) and risk tier.
- **Report Rendering / 报告生成**: Markdown report with ASCII sparkline or structured JSON output.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `score_turn_sentiment` | Score lexical sentiment and empathy for one turn / 计算单轮情绪与共情分 |
| `analyze_sentiment_arc` | Compute turn-by-turn arc, valleys, and recovery slope / 分析情绪曲线、低谷与斜率 |
| `detect_escalation_turns` | Flag sharp negative drops and escalation signals / 识别升级冲突轮次 |
| `score_closing_satisfaction` | Score final-window closing satisfaction (0-100) / 评估收尾满意度 |
| `render_sentiment_report` | Output Markdown sparkline or JSON report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.chat_sentiment_arc --list-tools
python -m src.chat_sentiment_arc --tool analyze_sentiment_arc --args '{"turns":[{"role":"user","text":"This is broken and frustrating."},{"role":"agent","text":"I apologize, let me fix it right away."},{"role":"user","text":"Thank you, works great now!"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "analyze_sentiment_arc",
    {"turns": [{"role": "user", "text": "Terrible outage"}, {"role": "user", "text": "Thanks, resolved!"}]},
)
print(out["result"]["recovery_slope"], out["result"]["valley_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
