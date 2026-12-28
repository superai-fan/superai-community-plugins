# Kubernetes Pod Security Standards Auditor / Kubernetes Pod 安全标准评估器

Offline evaluator for Kubernetes Pod Security Standards (`privileged`, `baseline`, `restricted`). Inspects pod specs across `containers`, `initContainers`, and `ephemeralContainers`, detects policy violations, determines the highest compliant profile, and generates hardened strategic-merge patches. Pure Python 3.12 stdlib, zero network calls.

离线 Kubernetes Pod 安全标准（`privileged`/`baseline`/`restricted`）评估器：检查 `containers`/`initContainers`/`ephemeralContainers` 违规项，判定最高合规等级并生成加固补丁。纯 Python 3.12 标准库实现，零网络调用。

## Features / 核心功能

- **Baseline Controls**: Flag `hostNetwork`, `hostPID`, `hostIPC`, `hostPath` volumes, `privileged: true`, dangerous Linux capabilities, and `hostPort`.
- **Restricted Controls**: Enforce `allowPrivilegeEscalation: false`, `runAsNonRoot: true`, `capabilities.drop: ["ALL"]`, `seccompProfile.type: RuntimeDefault|Localhost`, and restricted volume types.
- **Highest Profile Classification**: Automatically classify each pod as `restricted`, `baseline`, or `privileged`.
- **Hardened Patch Generator**: Emit a ready-to-apply hardened `spec.securityContext` and container patch satisfying `restricted`.
- **Namespace Enforcement Audit**: Compare pod compliance across a namespace against desired `enforce`/`audit`/`warn` PSA labels.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_pod_pss` | Audit a Pod spec against target PSS profile / 按目标 PSS 等级审计 Pod 规范 |
| `classify_pod_profile` | Determine highest PSS profile satisfied by a Pod / 判定 Pod 满足的最高安全等级 |
| `generate_hardened_patch` | Generate hardened restricted-profile patch JSON / 生成满足 restricted 的加固补丁 |
| `audit_namespace_pods` | Evaluate all pods in a namespace against PSA target / 审计命名空间下全部 Pod 合规性 |
| `list_pss_rules` | List built-in baseline and restricted rules / 列出内置 baseline 与 restricted 规则 |

## CLI Usage / 命令行用法

```bash
python -m src.pod_sec_profiles --list-tools
python -m src.pod_sec_profiles --tool list_pss_rules --args '{"profile":"restricted"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

pod = {
    "metadata": {"name": "api-pod"},
    "spec": {
        "containers": [{"name": "api", "image": "app:1.0"}],
    },
}
res = handle_tool("generate_hardened_patch", {"pod": pod})
print(res["ok"], res["result"]["patch"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
