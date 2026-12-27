# Cross-Platform Setup Checklist & Env Guide (`cross-os-env-doc`)

跨系统开发环境初始化清单生成器 — pure Python 3.12 stdlib MCP plugin for synchronized Windows, WSL, and Linux onboarding documentation.

## Overview / 简介

`cross-os-env-doc` compiles declarative repository toolchain specs (runtimes, version constraints, required environment keys, local services, and smoke checks) into synchronized Windows, WSL, and Linux onboarding checklists in Markdown or JSON. It also audits setup specs for missing descriptions or version pins and scores developer machine snapshots against the spec.

本插件纯离线运行（零子进程、零网络请求），将声明式仓库工具链规范编译为同步的 Windows、WSL 与 Linux 开发环境初始化清单与验证矩阵，支持规范完整度审计以及开发者环境快照就绪度检查。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compile_onboarding_guide` | Render a bilingual-ready Markdown onboarding checklist across Windows, WSL, and Linux from a toolchain spec. | 根据工具链规范生成覆盖 Windows、WSL 与 Linux 的初始化清单 Markdown。 |
| `build_verification_matrix` | Emit a structured cross-OS tool/version/port/config verification matrix in `markdown` or `json`. | 输出结构化的跨系统工具/版本/端口/配置校验矩阵（`markdown` 或 `json`）。 |
| `audit_setup_spec` | Audit a declarative setup spec for missing versions, duplicate tools, invalid ports, and unlabelled env keys. | 审计初始化规范中的缺失版本、重复工具、非法端口与未标注说明的配置键。 |
| `evaluate_machine_readiness` | Compare a developer machine snapshot against the setup spec and report pass/fail gates and next actions. | 对比开发者环境快照与初始化规范，报告门禁通过情况与待办步骤。 |

## CLI Usage / 命令行用法

```bash
python -m src.cross_os_env_doc --list-tools

python -m src.cross_os_env_doc --tool compile_onboarding_guide --args '{"spec": {"project": "demo-app", "tools": [{"name": "python", "version": "3.12", "verify_hint": "python3 --version"}]}}'

python -m src.cross_os_env_doc --tool build_verification_matrix --args '{"spec": {"project": "demo-app", "tools": [{"name": "node", "version": "20"}]}, "output_format": "markdown"}'

python -m src.cross_os_env_doc --tool audit_setup_spec --args '{"spec": {"project": "demo-app", "tools": [{"name": "python", "version": "3.12"}]}}'

python -m src.cross_os_env_doc --tool evaluate_machine_readiness --args '{"spec": {"tools": [{"name": "python", "version": "3.12"}]}, "snapshot": {"tools": {"python": "3.12.7"}}}'
```
