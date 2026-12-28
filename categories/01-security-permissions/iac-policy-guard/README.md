# IaC Security Policy Guard / 基础设施即代码安全守卫

Pure-Python 3.12 stdlib offline Terraform/HCL-lite, Kubernetes YAML-lite, and IAM policy security linter.
纯 Python 3.12 标准库离线 Terraform/HCL、Kubernetes YAML 与 IAM 策略安全审计插件。

- Homepage: <https://superai.fan/plugins/iac-policy-guard>
- License: MIT

## Features / 核心功能

- **Terraform/HCL-lite Checks**: Detects unrestricted public ingress CIDRs on sensitive ports, unencrypted storage/volumes/databases, public bucket ACLs, and open security defaults.
  **Terraform 配置审计**：检测高危端口全网放行、未加密存储/数据库、公开存储桶 ACL 与弱安全默认值。
- **Kubernetes YAML-lite Checks**: Flags privileged containers, `hostNetwork`/`hostPID`/`hostIPC`, `hostPath` mounts, missing CPU/memory limits, root `runAsUser`, privilege escalation, and writable root filesystems.
  **Kubernetes 清单审计**：识别特权容器、宿主机网络/PID/目录挂载、缺失资源限制、root 运行与可写根文件系统。
- **IAM Policy Analysis**: Identifies wildcard actions, wildcard resources, broad `Principal: "*"`, `NotAction` misuse, and high-risk admin grants.
  **IAM 权限审计**：检测通配符动作/资源、匿名主体授权与过度权限风险。
- **Severity Scoring & Remediation**: Scores multi-file bundles (0-100, verdict pass/warn/block) and returns drop-in hardened snippet suggestions.
  **风险评分与修复建议**：输出综合评分、阻断判定与可直接参考的加固片段。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_terraform` | Audit Terraform/HCL-lite text for network, encryption, and access findings. |
| `lint_k8s_yaml` | Audit Kubernetes YAML-lite manifests for container hardening issues. |
| `lint_iam_policy` | Audit JSON IAM policy documents for wildcard and overly permissive grants. |
| `score_iac_bundle` | Lint a mapping of IaC filenames to text and compute combined risk score. |
| `suggest_remediation` | Return hardened remediation snippets for specific rule IDs. |

## CLI Usage / 命令行用法

```bash
python -m src.iac_policy_guard --list-tools
python -m src.iac_policy_guard --tool suggest_remediation --args '{"rule_ids": ["K8S-PRIVILEGED", "TF-UNENCRYPTED-STORAGE"]}'
```

## Python API Example / Python 调用示例

```python
from src.iac_policy_guard import handle_tool

out = handle_tool("lint_k8s_yaml", {
    "content": "kind: Pod\nmetadata:\n  name: app\nspec:\n  containers:\n  - name: web\n    image: nginx:1.27\n"
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
