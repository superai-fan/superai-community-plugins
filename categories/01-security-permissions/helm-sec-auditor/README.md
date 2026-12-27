# Helm Chart Security Auditor / Helm Chart 安全配置审计器

Pure-Python 3.12 stdlib offline Helm values and chart template security auditor.
纯 Python 3.12 标准库离线 Helm values 与 Chart 模板安全审计插件。

- Homepage: <https://superai.fan/plugins/helm-sec-auditor>
- License: MIT

## Features / 核心功能

- **Image Pinning Checks**: Detects `:latest` tags, untagged images, and `pullPolicy: Always` gaps without digest pins.
  **镜像锁定检查**：识别 `:latest`、缺失标签与未使用摘要锁定的镜像配置。
- **Workload Hardening Review**: Validates `securityContext`, `runAsNonRoot`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation`, `capabilities.drop`, and CPU/memory `resources.limits`.
  **工作负载加固审计**：核验安全上下文、非 root 运行、只读根文件系统、能力位丢弃与资源限制。
- **Ingress TLS & NetworkPolicy Checks**: Flags enabled Ingress routes missing TLS termination and disabled default `networkPolicy`.
  **Ingress TLS 与网络策略**：检测缺失 TLS 的入口路由与未开启的 NetworkPolicy。
- **Weak Default Credential Warnings**: Flags placeholder/empty auth defaults in values without embedding real credentials, and produces hardened overlay dicts.
  **弱默认凭据告警**：提示占位默认凭据风险并输出加固 values 覆盖配置。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_helm_values` | Audit a structured Helm `values` dict for security and hardening gaps. |
| `audit_helm_chart_yaml` | Audit raw `values.yaml` text (YAML-lite subset parser) offline. |
| `check_image_pins` | Validate container image references for immutable tags or SHA-256 digests. |
| `check_network_ingress` | Audit Ingress TLS, host wildcards, and NetworkPolicy toggles. |
| `generate_hardened_values` | Generate a hardened Helm values overlay dict passing all checks. |

## CLI Usage / 命令行用法

```bash
python -m src.helm_sec_auditor --list-tools
python -m src.helm_sec_auditor --tool generate_hardened_values --args '{"repository": "registry.example.com/app", "tag": "1.2.3"}'
```

## Python API Example / Python 调用示例

```python
from src.helm_sec_auditor import handle_tool

out = handle_tool("generate_hardened_values", {
    "repository": "registry.example.com/app",
    "tag": "1.2.3",
})
print(out["ok"], out["result"]["audit"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
