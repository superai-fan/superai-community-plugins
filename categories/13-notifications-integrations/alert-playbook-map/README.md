# Alert-to-Runbook Link & Coverage Auditor (`superai-alert-playbook-map`)

Pure Python 3.12 standard-library auditor linking alert rule registries with runbook catalogs. Catches missing or broken playbook URLs, stale review dates, owner mismatches, orphan runbooks, and critical coverage gaps using RFC 2606 example links only.

基于 Python 3.12 纯标准库的告警规则与应急手册覆盖度审计器，自动检测缺失/失效手册链接、超期未复核文档、责任团队偏差、孤儿手册与高优覆盖缺口。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_alert_runbooks` | Validate every alert rule's runbook URL, existence, severity policy, and staleness | 审计告警规则关联手册是否存在、链接是否安全及是否超期未维护 |
| `find_orphan_runbooks` | List catalog runbooks that are not referenced by any active alert rule | 识别手册目录中未被任何告警规则引用的孤儿手册 |
| `check_owner_hygiene` | Flag missing owners and owner mismatches between alerts and their runbooks | 检测告警与对应手册之间的责任人缺失或归属团队不一致 |
| `build_coverage_report` | Generate coverage metrics and a Markdown gap report grouped by severity | 生成总体及按严重级别统计的覆盖率指标与 Markdown 缺口报告 |

## CLI Usage / 命令行用法

```bash
python -m src.alert_playbook_map --list-tools

python -m src.alert_playbook_map --tool build_coverage_report --args '{"as_of_date":"2026-06-30","alerts":[{"rule":"api_5xx","severity":"SEV1","owner":"sre","runbook_url":"https://docs.example.com/rb/api-5xx"}],"runbooks":[{"url":"https://docs.example.com/rb/api-5xx","owner":"sre","last_reviewed":"2026-06-01"}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
