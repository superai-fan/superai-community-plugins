# SCIM 2.0 Provisioning Differ / SCIM 2.0 账户同步差异器

Pure-Python 3.12 stdlib validator, sync planner, delete-threshold circuit breaker, and RFC 7644 PatchOp generator for SCIM 2.0 user and group resources.
纯 Python 3.12 标准库 SCIM 2.0 用户与用户组校验、同步计划计算、批量删除熔断保护与 RFC 7644 PatchOp 补丁生成工具。

- Homepage: <https://superai.fan/plugins/scim-user-diff>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Core & Enterprise Schema Validation**: Validates SCIM 2.0 User/Group resources including `schemas`, `userName`, `emails`, `active`, `name`, Enterprise extension attributes, and duplicate group members.
  **核心与企业扩展校验**：校验用户与用户组必填字段、邮箱格式、布尔状态与重复成员。
- **Safe Sync Diff & Delete Circuit Breaker**: Computes `create`, `update`, `suspend`, `reactivate`, and `deprovision` actions while tripping a safety circuit breaker if deletions exceed `max_delete_pct`.
  **安全同步与熔断保护**：计算增改停删同步计划，当删除占比超过阈值时自动触发熔断阻止误删。
- **RFC 7644 PatchOp Builder**: Emits compliant `add`, `replace`, and `remove` patch operations for user attributes and group memberships.
  **标准 PatchOp 生成**：生成可直接下发的属性变更与成员增删补丁。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_scim_user` | Validate a SCIM 2.0 Core/Enterprise User resource. |
| `validate_scim_group` | Validate a SCIM 2.0 Core Group resource and member list. |
| `compute_user_sync_diff` | Compute create/update/suspend/deprovision sync plan with delete circuit breaker. |
| `build_scim_patch_ops` | Emit RFC 7644 PatchOp operations between existing and desired user objects. |
| `diff_group_memberships` | Compute add/remove membership patch operations for a SCIM group. |

## CLI Usage / 命令行用法

```bash
python -m src.scim_user_diff --list-tools
python -m src.scim_user_diff --tool validate_scim_user --args '{"user": {"schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"], "userName": "alice@example.com", "active": true}}'
```

## Python API Example / Python 调用示例

```python
from src.scim_user_diff import handle_tool

out = handle_tool("compute_user_sync_diff", {"source_users": [{"userName": "alice@example.com", "active": True}], "target_users": []})
print(out["ok"], out["result"]["counts"]["create"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
