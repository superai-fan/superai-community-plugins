# Firewall & Security-Group Rule Linter / 防火墙与安全组规则冲突审计器

Pure-Python 3.12 stdlib offline firewall and cloud security-group rule conflict, shadowing, and hygiene auditor.
纯 Python 3.12 标准库离线防火墙与云安全组规则冲突、遮蔽与最小权限审计插件。

- Homepage: <https://superai.fan/plugins/firewall-rule-lint>
- License: MIT

## Features / 核心功能

- **Hygiene & Exposure Linting**: Flags unrestricted any-any allow rules, sensitive admin/database ports exposed publicly, wide port ranges, and missing descriptions.
  **暴露面与规范检查**：识别全网放行规则、敏感管理/数据库端口暴露、宽泛端口段与缺失说明。
- **Shadowing & Conflict Detection**: Compares CIDR containment (via stdlib `ipaddress`), protocol, and port ranges in priority order to pinpoint shadowed, redundant, and conflicting rules.
  **遮蔽与冲突分析**：按优先级精确计算网段包含、协议与端口重叠，定位被遮蔽、冗余与冲突规则。
- **Packet Match Simulator**: Evaluates sample packets (`src_ip`, `dst_port`, `protocol`, `direction`) using first-match semantics with winning-rule trace.
  **数据包首匹配模拟**：根据优先级轨迹模拟数据包命中结果与默认拒绝行为。
- **Rule Diff & Least-Privilege Hints**: Diffs rule revisions to highlight newly opened exposures and emits concrete tightening suggestions.
  **规则对比与收敛建议**：对比前后规则变更并给出最小权限收紧方案。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_firewall_rules` | Audit a list of firewall rules for exposure, shadowing, and hygiene issues. |
| `detect_shadowed_rules` | Find shadowed, redundant, and conflicting rule pairs in priority order. |
| `simulate_packet` | Simulate first-match evaluation for a packet against ordered rules. |
| `diff_rule_sets` | Compare before/after rule sets for added, removed, and modified rules. |
| `suggest_least_privilege` | Generate actionable tightening recommendations for overly broad rules. |

## CLI Usage / 命令行用法

```bash
python -m src.firewall_rule_lint --list-tools
python -m src.firewall_rule_lint --tool simulate_packet --args '{"rules": [], "packet": {"src_ip": "example", "dst_port": 443, "protocol": "tcp"}}'
```

## Python API Example / Python 调用示例

```python
from src.firewall_rule_lint import handle_tool

out = handle_tool("detect_shadowed_rules", {
    "rules": [
        {"id": "r1", "priority": 100, "action": "allow", "protocol": "tcp", "cidr": "<RFC5737-CIDR>", "port_from": 80, "port_to": 443},
    ]
})
print(out["ok"], out["result"]["shadowed_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
