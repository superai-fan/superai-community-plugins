# Crisis Comms & Stakeholder Update Composer (`superai-incident-comms-kit`)

Pure Python 3.12 standard-library toolkit for structured incident communications. Translates technical incident notes into tailored updates for executive, customer, engineering, and legal audiences while stripping internal jargon and enforcing SEV1–SEV4 update cadences.

基于 Python 3.12 纯标准库的故障对外公告与利益方通告生成器，支持管理层/客户/研发/法务四类受众改写、内部术语脱敏以及 SEV1–SEV4 沟通频率排期。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `strip_internal_jargon` | Replace internal SRE/infra jargon with plain customer-safe wording | 将内部运维术语替换为面向外部用户的清晰表达 |
| `compose_stakeholder_updates` | Generate executive, customer, engineering, and legal incident notices | 生成管理层、客户、研发与法务四类受众故障通告 |
| `plan_comms_cadence` | Compute SLA-aligned update schedule timestamps for SEV1–SEV4 incidents | 根据 SEV1–SEV4 严重度计算未来公告更新节奏时间表 |
| `summarize_comms_timeline` | Summarize chronological incident updates into a concise briefing | 汇总多条故障公告记录为精简时间线摘要 |

## CLI Usage / 命令行用法

```bash
python -m src.incident_comms_kit --list-tools

python -m src.incident_comms_kit --tool compose_stakeholder_updates --args '{"incident_id":"INC-701","title":"Checkout slowdown","severity":"SEV2","status":"identified","technical_notes":"k8s pod OOMKilled on checkout-svc causing 5xx spikes"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
