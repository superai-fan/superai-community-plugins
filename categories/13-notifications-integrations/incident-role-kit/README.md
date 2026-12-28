# Incident Command Role Matrix & Handoff Kit / 故障响应角色矩阵与交接套件

`superai-incident-role-kit` is a pure Python 3.12 stdlib MCP plugin that validates incident command rosters (IC, Comms, Ops, Scribe) for missing required roles, dual-hatted overload, missing backups, and generates structured Markdown handoff packets.

`superai-incident-role-kit` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于审计故障指挥角色矩阵、识别一人多职风险并生成标准化角色交接单。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_role_roster` | Checks an incident roster against severity-required roles, dual-hat overload, and backup coverage. |
| `assign_roles_from_pool` | Deterministically assigns open incident roles from available responders honoring skills and load caps. |
| `plan_role_handoff` | Builds a structured role transition packet between outgoing and incoming incident responders. |
| `render_war_room_md` | Generates a concise Markdown war-room role board and communication cadence guide. |

## CLI Usage / 命令行用法

```bash
python -m src.incident_role_kit --list-tools
python -m src.incident_role_kit --tool audit_role_roster --args '{"severity":"sev1","assignments":[{"role":"ic","owner":"alice","backup":"bob"},{"role":"ops","owner":"carol","backup":"dave"},{"role":"comms","owner":"eve","backup":"frank"},{"role":"scribe","owner":"grace","backup":"heidi"}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`collections`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
