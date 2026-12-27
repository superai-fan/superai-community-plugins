# Maintenance Silence Scope & Expiry Audit / 告警静默规则作用域与过期审计器

`superai-alert-silence-qa` is a pure Python 3.12 stdlib MCP plugin that audits alert silence rules for overly broad matchers, unbounded durations, expired orphan records, missing justification metadata, and accidental production-tier masking.

`superai-alert-silence-qa` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于审计告警静默规则的作用域、过期清理和生产告警误屏蔽风险。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_silence_rules` | Scores silence rules for wildcard/regex sprawl, long durations, missing owners/comments, and expired entries. |
| `simulate_silence_blast_radius` | Evaluates active silences against a catalog of alerts to report exactly which critical alerts are masked. |
| `suggest_silence_hygiene` | Produces cleanup actions for expired silences, duplicate matchers, and overly wide scopes. |
| `render_silence_audit_md` | Renders a structured Markdown silence hygiene report for SRE reviews. |

## CLI Usage / 命令行用法

```bash
python -m src.alert_silence_qa --list-tools
python -m src.alert_silence_qa --tool audit_silence_rules --args '{"as_of":"2026-10-01T12:00:00Z","silences":[{"id":"s1","matchers":[{"name":"env","value":".*","is_regex":true}],"starts_at":"2026-10-01T00:00:00Z","ends_at":"2026-10-20T00:00:00Z","created_by":"ops","comment":""}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`datetime`, `json`, `argparse`, `re`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
