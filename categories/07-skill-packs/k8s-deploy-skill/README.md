# Kubernetes Deploy Review Skill / K8s 部署评审技能包

Pure-Python 3.12 stdlib Kubernetes deployment readiness auditor covering health probes, resource bounds, PDB, HPA, topology spread, and `securityContext` checklists.
纯 Python 3.12 标准库实现的 Kubernetes 部署就绪评审技能包。

- Homepage: <https://superai.fan/plugins/k8s-deploy-skill>
- License: MIT

## Features / 核心功能

- **Deployment Readiness Audit**: Checks image tag pinning, replicas, readiness/liveness probes, CPU/memory bounds, PDB, HPA, and topology spread.
  **部署就绪审计**：核验镜像版本锁定、副本数、探针、资源边界与高可用配置。
- **SecurityContext Audit**: Flags root containers, privilege escalation, writable root filesystems, and un-dropped capabilities.
  **安全上下文检查**：排查特权升级、root 运行与可写根文件系统风险。
- **Tiered Checklist Builder**: Generates checklists scaled by service tier (`tier0`-`tier3`).
  **分级清单生成**：按服务等级输出预生产检查表。
- **Readiness Gate Scoring**: Produces a 0-100 score (`A`-`D`) and verdict (`approved`/`needs_fixes`/`blocked`).
  **就绪门禁评分**：给出明确上线门禁结论。
- **Markdown Sign-Off Report**: Exports a clean pre-prod readiness report.
  **签核报告导出**：生成规范 Markdown 评审文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_deployment` | Audit a K8s deployment spec across reliability and scaling pillars. |
| `audit_security_context` | Audit container securityContext settings for hardening gaps. |
| `build_k8s_checklist` | Build a tier-appropriate K8s pre-prod readiness checklist. |
| `score_readiness` | Compute readiness score (0-100, Grade A-D) and gate verdict. |
| `render_signoff_report` | Render a Markdown pre-prod sign-off report. |

## CLI Usage / 命令行用法

```bash
python -m src.k8s_deploy_skill --list-tools
python -m src.k8s_deploy_skill --tool build_k8s_checklist --args '{"tier": "tier1"}'
```

## Python API Example / Python 调用示例

```python
from src.k8s_deploy_skill import handle_tool

out = handle_tool("audit_security_context", {"security_context": {"runAsNonRoot": True, "allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "drop_all_caps": True}})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
