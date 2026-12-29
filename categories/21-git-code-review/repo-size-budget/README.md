# repo-size-budget — Repo Bloat, Large-Blob & LFS Policy Audit / 仓库大文件膨胀与 LFS 策略审计器

Pure Python 3.12 stdlib MCP plugin that analyzes repository file-size/blob manifests against size budgets, spots oversized binary assets and tracked build artifacts, and recommends `.gitattributes` LFS and `.gitignore` rules.

纯 Python 3.12 标准库实现的 MCP 插件，用于审计仓库文件/Blob 体积清单、预警超大二进制资产与误追踪构建产物，并自动推荐 Git LFS 与 `.gitignore` 规则。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `audit_repo_size` | Check total repo size and individual files against soft/hard budgets and artifact patterns | 校验仓库总体积、单文件阈值与误提交构建产物 |
| `recommend_lfs_rules` | Generate `.gitattributes` LFS tracking rules and `.gitignore` cleanup suggestions | 生成 `.gitattributes` LFS 规则与 `.gitignore` 建议 |
| `breakdown_by_extension` | Summarize tracked storage share by file extension and top directory | 按文件扩展名与顶层目录统计体积占比 |
| `render_size_report` | Render a Markdown repository bloat and LFS policy audit report | 生成包含预算状态、大文件清单与建议规则的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.repo_size_budget --list-tools
python -m src.repo_size_budget --tool audit_repo_size --args '{"files":[{"path":"assets/model.bin","size_bytes":25000000}]}'
```
