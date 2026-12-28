# Multi-Agent Debate (`superai-multi-agent-debate`)

Pure-Python 3.12 standard-library structured debate and judge framework for multi-agent reasoning workflows.

- **Homepage**: https://superai.fan
- **Repository**: https://github.com/superai-fan
- **License**: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)

## Features (English)

- Orchestrates multi-round debates across `proponent`, `opponent`, and `critic` roles using pre-supplied transcripts or Python callbacks (`run_debate_session`).
- Builds a directed claim graph tracking `supports`, `rebuts`, and `concedes` edges, dangling targets, cycles, and unrebutted claims.
- Scores weighted rubrics (`clarity`, `evidence`, `coherence`, `rebuttal_strength`) and synthesizes a judge verdict with winner margin and tie-break details.

## 功能特点（中文）

- 支持正方（`proponent`）、反方（`opponent`）与评审（`critic`）多轮结构化辩论，兼容预置发言与回调驱动（`run_debate_session`）。
- 构建有向论点图谱，追踪 `supports`、`rebuts`、`concedes` 关系，检测悬空引用、循环依赖及未被反驳的论点。
- 基于加权量规（清晰度、证据支撑、连贯性、反驳力度）进行自动打分，生成裁决结论与胜负分差。

## Tools

| Tool | Description |
| --- | --- |
| `run_debate` | Run a structured multi-round debate from statements, build its claim graph, score rubrics, and synthesize a verdict. |
| `build_claim_graph` | Validate claim nodes and edges, find cycles/dangling links/unrebutted claims, and compute claim influence stats. |
| `score_debate_verdict` | Score proponent and opponent positions against weighted rubric criteria and return a judge verdict. |

## CLI Usage

```bash
python src/multi_agent_debate.py --list-tools
python src/multi_agent_debate.py --tool run_debate --args '{"topic": "Adopt local caching", "rounds": []}'
```
