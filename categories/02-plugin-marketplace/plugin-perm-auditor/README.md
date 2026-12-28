# Plugin Permission Auditor / 插件最小权限审计器

Pure-Python 3.12 stdlib offline capability and least-privilege auditor for plugin manifests and Python source code.
纯 Python 3.12 标准库离线插件能力与最小权限审计插件，结合清单声明与 AST 静态分析评估风险矩阵与信任等级。

- Homepage: <https://superai.fan/plugins/plugin-perm-auditor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **AST Capability Discovery**: Inspect imports, function calls, file access modes, environment reads, process invocations, dynamic execution, deserialization, and credential path markers without running plugin code.
  **AST 能力识别**：在不执行代码的前提下静态识别网络、文件读写、进程调用、环境变量、凭证路径、动态执行与反序列化等能力。
- **Risk Matrix & Trust Tier**: Score detected capabilities across risk domains (`low` / `medium` / `high` / `critical`) and assign a trust tier (`A`–`D`).
  **风险矩阵与信任等级**：按能力域加权计算风险分值并输出 `A`–`D` 信任分级。
- **Manifest Drift Detection**: Compare declared manifest permissions against observed source behavior to surface undeclared, over-broad, and unused grants.
  **权限漂移检测**：比对清单声明与代码实际调用，识别未声明、过度授权与冗余权限。
- **Least-Privilege Policy Output**: Emit scoped policy recommendations, execution mode guidance, and remediation actions.
  **最小权限策略建议**：生成收敛后的策略建议与高危项整改措施。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_source_ast` | Parse Python source with stdlib `ast` and extract capability findings. |
| `compute_risk_matrix` | Compute weighted capability risk matrix, score, and trust tier. |
| `compare_manifest_permissions` | Detect undeclared, over-broad, and unused manifest permissions. |
| `recommend_least_privilege` | Generate least-privilege policy JSON and remediation steps. |
| `audit_plugin_bundle` | End-to-end audit for a plugin manifest plus source files map. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_perm_auditor --list-tools
python -m src.plugin_perm_auditor --tool compute_risk_matrix --args '{"capabilities": ["fs_read", "network"]}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_perm_auditor import handle_tool

out = handle_tool("audit_plugin_bundle", {
    "manifest": {"id": "superai-demo", "execution_mode": "local_bridge", "permissions": ["fs_read"]},
    "sources": {"main.py": "import json\ndef run(x):\n    return json.loads(x)\n"},
})
print(out["ok"], out["result"]["trust_tier"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
