# pr-doc-sync-gate — Code-Change to Docs-Update Sync Gate / 代码接口改动与文档同步更新门禁检查器

Pure Python 3.12 stdlib MCP plugin that maps changed source files, CLI modules, and API contracts to required documentation and changelog targets, catching PRs that alter public interfaces without updating docs.

纯 Python 3.12 标准库实现的 MCP 插件，将 PR 修改的源码、CLI 与接口模块映射为必选文档和变更日志更新规则，自动拦截遗漏文档同步的变更并支持标签豁免。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `check_doc_sync` | Evaluate changed files against code-to-doc sync rules with label exemptions | 对照源码-文档映射规则评估变更是否同步更新文档 |
| `resolve_required_docs` | Given changed paths, list every doc/changelog target triggered by rules | 根据变更路径解析触发的文档与变更日志清单 |
| `audit_doc_freshness` | Compare module vs doc last-updated timestamps to spot stale docs | 对比代码与文档最后更新时间以识别陈旧文档 |
| `render_doc_sync_report` | Generate a Markdown PR doc-sync gate verdict and checklist | 生成包含门禁结果与补齐清单的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_doc_sync_gate --list-tools
python -m src.pr_doc_sync_gate --tool check_doc_sync --args '{"changed_files":["src/api/routes.py"]}'
```
