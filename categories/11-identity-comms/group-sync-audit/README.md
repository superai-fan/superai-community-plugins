# Enterprise Group Sync Auditor / 企业群组同步与治理审计器

Pure-Python 3.12 stdlib auditor and reconciler for enterprise group hierarchies, nested cycles, ownerless orphan groups, stale guest accounts, and safe directory sync diffs.
纯 Python 3.12 标准库企业群组层级、循环嵌套、无主孤儿群组、过期访客账号审计及安全同步差异计算工具。

- Homepage: <https://superai.fan/plugins/group-sync-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Group Hygiene Auditing**: Detects circular nested groups, ownerless orphan groups, empty groups, oversized groups, and dangling member references.
  **群组健康审计**：识别循环嵌套、无主群组、空群组、超大群组与失效成员引用。
- **Transitive Effective Membership**: Expands nested group memberships with cycle protection to show true effective access lists.
  **传递成员展开**：带环路保护地解析嵌套群组的真实有效成员。
- **Stale Guest Detection**: Flags external/guest accounts inactive beyond `stale_days` or missing login timestamps.
  **过期访客检测**：筛查超期未活跃或缺少登录记录的外部访客账号。
- **Safe Sync Diff & Breaker**: Computes create/delete/add/remove reconciliation operations with a `max_remove_pct` safety gate.
  **安全同步差异与熔断**：计算目录间群组同步操作并在大规模移除时触发熔断。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_group_hygiene` | Audit groups for cycles, missing owners, oversize, emptiness, and stale guests. |
| `detect_nested_cycles` | Detect circular nesting chains across enterprise group definitions. |
| `resolve_effective_members` | Expand direct and nested members of a group safely with cycle guard. |
| `compute_group_sync_diff` | Compute create/delete/member-sync operations with removal circuit breaker. |
| `find_stale_guests` | Identify inactive or never-used guest user accounts. |

## CLI Usage / 命令行用法

```bash
python -m src.group_sync_audit --list-tools
python -m src.group_sync_audit --tool detect_nested_cycles --args '{"groups": [{"id": "g1", "child_groups": ["g2"]}, {"id": "g2", "child_groups": ["g1"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.group_sync_audit import handle_tool

out = handle_tool("audit_group_hygiene", {"groups": [{"id": "g1", "owners": [], "members": ["u1"]}]})
print(out["ok"], out["result"]["orphan_groups"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
