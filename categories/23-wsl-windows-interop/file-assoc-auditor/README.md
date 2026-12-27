# Cross-OS File Extension & MIME Handler Auditor (`file-assoc-auditor`)

跨系统文件关联与 MIME 冲突审计器 — pure Python 3.12 stdlib MCP plugin for WSL / Windows file-association hygiene.

## Overview / 简介

`file-assoc-auditor` inspects declarative file-extension, MIME-type, and handler mappings across Windows and WSL offline with zero OS modifications. It catches duplicate primary handlers, cross-OS MIME mismatches, risky executable/script auto-open bindings, unsafe command templates, and overly generic MIME fallbacks, then emits a clean normalized JSON mapping matrix.

本插件纯离线运行（零系统改动、零子进程），审计 Windows 与 WSL 间的扩展名、MIME 类型与打开程序关联配置，检测重复主处理程序、跨系统 MIME 不一致、高风险脚本自动执行、不安全命令模板以及过宽的通用 MIME 回退，并输出规范化映射矩阵 JSON。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_associations` | Validate extension-MIME-handler mappings across Windows/WSL for duplicates, cross-OS drift, and risky script types. | 校验 Windows/WSL 扩展名-MIME-处理程序映射中的重复项、跨系统漂移与高风险脚本类型。 |
| `detect_mime_conflicts` | Compare observed extension-to-MIME pairs against canonical MIME mappings and flag case duplicates or mismatches. | 将实际扩展名与 MIME 映射同标准表比对，识别大小写重复与类型错配。 |
| `lint_handler_security` | Lint handler command templates for unquoted placeholders, missing placeholders, wildcard scopes, and auto-execute risks. | 检查处理程序命令模板中的未加引号占位符、缺失占位符、通配符绑定与自动执行风险。 |
| `build_mapping_matrix` | Reconcile Windows and WSL mappings into one clean declarative JSON association matrix. | 将 Windows 与 WSL 关联整合为统一的声明式 JSON 映射矩阵。 |

## CLI Usage / 命令行用法

```bash
python -m src.file_assoc_auditor --list-tools

python -m src.file_assoc_auditor --tool audit_associations --args '{"mappings": [{"extension": ".md", "mime_type": "text/markdown", "handler": "editor", "os_scope": "wsl"}]}'

python -m src.file_assoc_auditor --tool detect_mime_conflicts --args '{"mappings": [{"extension": ".pdf", "mime_type": "text/html"}]}'

python -m src.file_assoc_auditor --tool lint_handler_security --args '{"handlers": [{"handler_id": "viewer", "command_template": "viewer {file}", "extensions": [".md"]}]}'

python -m src.file_assoc_auditor --tool build_mapping_matrix --args '{"mappings": [{"extension": ".json", "mime_type": "application/json", "handler": "editor", "os_scope": "both"}]}'
```
