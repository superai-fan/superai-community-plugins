# Escalation Policy Gap & Single-Owner QA / 升级策略空窗与单点值守审计器

`superai-pager-esc-audit` is a pure Python 3.12 stdlib MCP plugin that audits multi-tier on-call escalation policies for missing backups, circular policy references, excessive or unreachable escalation delays, and single-person bottleneck exposure.

`superai-pager-esc-audit` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于审计多层值班升级策略中的备份缺失、循环引用、超长延迟与单点值守风险。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_escalation_policy` | Audits a single escalation policy for empty tiers, missing backups, non-monotonic delays, and repeat loops. |
| `detect_escalation_cycles` | Traverses cross-policy escalation links to detect circular references and dead-end policy IDs. |
| `score_bus_factor` | Calculates per-owner concentration and flags single-person bottlenecks across policies. |
| `render_escalation_audit_md` | Compiles policy findings and bus-factor metrics into a Markdown audit report. |

## CLI Usage / 命令行用法

```bash
python -m src.pager_esc_audit --list-tools
python -m src.pager_esc_audit --tool audit_escalation_policy --args '{"policy":{"id":"core-sre","tiers":[{"level":1,"delay_minutes":0,"targets":["alice"]},{"level":2,"delay_minutes":10,"targets":["bob","carol"]}]}}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`json`, `argparse`, `collections`, `sys`, `typing`).
- Zero network calls, zero filesystem writes, zero external dependencies.
