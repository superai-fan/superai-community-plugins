# Container Capability & SecurityContext Linter / 容器权限能力与安全上下文审计器

Pure-Python 3.12 stdlib offline container and Kubernetes `securityContext` hardening auditor.
纯 Python 3.12 标准库离线容器与 Kubernetes `securityContext` 权限能力加固审计插件。

- Homepage: <https://superai.fan/plugins/container-cap-lint>
- License: MIT

## Features / 核心功能

- **Linux Capability Auditing**: Flags dangerous capabilities (`ALL`, `SYS_ADMIN`, `NET_ADMIN`, `SYS_PTRACE`, `SYS_MODULE`, `DAC_OVERRIDE`, `NET_RAW`) and verifies `drop: ["ALL"]` baseline.
  **Linux 能力位审计**：识别高危内核能力并校验默认 `drop: ["ALL"]` 基线。
- **Container & Pod SecurityContext Review**: Checks `privileged`, `allowPrivilegeEscalation`, `runAsNonRoot`, `runAsUser`, `readOnlyRootFilesystem`, `seccompProfile`, and host namespaces (`hostNetwork`, `hostPID`, `hostIPC`).
  **安全上下文全面核验**：检查特权模式、提权开关、非 root 运行、只读根文件系统、seccomp 与宿主机命名空间隔离。
- **Hardened Patch & Before/After Diff**: Generates drop-in hardened `securityContext` JSON patches and scores improvement deltas between configurations.
  **加固补丁与前后对比**：自动生成可直接应用的加固 JSON 片段并量化评分提升。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_security_context` | Audit a container or pod `securityContext` dict against Pod Security Restricted rules. |
| `audit_capabilities` | Audit Linux capability `add`/`drop` lists for dangerous grants. |
| `audit_pod_spec` | Audit a Kubernetes Pod spec covering pod-level and all container contexts. |
| `generate_hardened_patch` | Produce a hardened Pod Security Restricted `securityContext` patch. |
| `compare_contexts` | Compare before/after `securityContext` dicts for score delta and resolved rules. |

## CLI Usage / 命令行用法

```bash
python -m src.container_cap_lint --list-tools
python -m src.container_cap_lint --tool generate_hardened_patch --args '{"uid": 10001}'
```

## Python API Example / Python 调用示例

```python
from src.container_cap_lint import handle_tool

out = handle_tool("audit_capabilities", {"drop": ["ALL"], "add": []})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
