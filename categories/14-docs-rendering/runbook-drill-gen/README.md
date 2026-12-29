# GameDay Chaos Drill & Tabletop Script Kit / 演练剧本与故障桌面推演生成器

**Plugin ID:** `superai-runbook-drill-gen`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library generator for SRE GameDay and tabletop incident exercises: compiles service specs and dependency graphs into structured drill scenarios (`latency_spike`, `dependency_outage`, `quota_exhaustion`, `bad_deploy`), builds minute-by-minute inject timelines with abort criteria, produces observer checklists, and scores post-drill debriefs against detection/mitigation targets.

纯 Python 3.12 标准库实现的 SRE GameDay 与故障桌面推演剧本生成器，依据服务依赖清单生成演练场景、按分钟编排的故障注入时间轴与中止条件、观察员核查清单以及演练复盘评分报告。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_drill_script` | Build a structured tabletop drill script from service spec and scenario. | 按服务清单与故障场景生成结构化桌面推演剧本。 |
| `build_inject_timeline` | Produce a time-boxed inject timeline with abort/safety guardrails. | 生成带中止条件与安全护栏的分阶段故障注入时间轴。 |
| `score_drill_debrief` | Score detection, triage, mitigation, and comms times vs SLA goals. | 对比发现、定位、止损与通告耗时，输出演练复盘评分。 |
| `render_drill_markdown` | Render the full GameDay script and observer checklist as Markdown. | 将完整演练剧本与观察员检查清单渲染为 Markdown 文档。 |

## CLI Usage / 命令行用法

```bash
python -m src.runbook_drill_gen --list-tools

python -m src.runbook_drill_gen --tool generate_drill_script --args '{"service_name":"Checkout","scenario":"dependency_outage","dependencies":["PaymentDB"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
