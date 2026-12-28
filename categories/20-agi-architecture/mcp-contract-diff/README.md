# MCP Tool Contract Diff & Compatibility QA (`superai-mcp-contract-diff`)

**English** | Pure Python 3.12 stdlib MCP plugin that diffs two MCP tool catalog snapshots, classifying added/removed tools, breaking vs additive `inputSchema` changes, tightened numeric/length bounds, and SemVer release guidance.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于对比两版 MCP 工具目录快照，分类工具增删、入参 `inputSchema` 的破坏性/兼容变更、边界收紧并给出 SemVer 升级建议。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `diff_tool_catalogs` | Diff v1 vs v2 MCP tool catalogs classifying breaking changes / 对比两版 MCP 工具目录并分类破坏性变更 |
| `check_tool_compatibility` | Check backward compatibility of a single tool revision / 检查单个工具新旧版本的向后兼容性 |
| `detect_possible_renames` | Match removed vs added tools with similar schemas as renames / 通过 Schema 相似度识别疑似重命名工具 |
| `render_contract_report_md` | Render a concise Markdown compatibility & migration report / 输出 Markdown 兼容性与迁移说明报告 |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_contract_diff --list-tools
python -m src.mcp_contract_diff --tool diff_tool_catalogs --args '{"catalog_v1":[{"name":"a","inputSchema":{"type":"object","properties":{"x":{"type":"string"}}}}],"catalog_v2":[{"name":"a","inputSchema":{"type":"object","properties":{"x":{"type":"integer"}}}}]}'
```
