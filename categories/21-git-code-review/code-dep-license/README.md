# code-dep-license — SPDX License Compatibility Matrix Guard / 开源依赖 SPDX 协议兼容性矩阵守卫

Pure Python 3.12 stdlib MCP plugin that checks declared dependency SPDX license identifiers and `OR`/`AND` expressions against a project's target license, flagging copyleft conflicts, unknown licenses, and attribution/NOTICE obligations.

纯 Python 3.12 标准库实现的 MCP 插件，用于校验依赖项 SPDX 许可证及 `OR`/`AND` 复合表达式与项目目标协议的兼容性，预警强传染协议冲突、未知协议与版权声明义务。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `check_license_compatibility` | Evaluate dependencies against target project license with OR/AND expression support | 对照目标协议检查所有依赖 SPDX 兼容性（支持 OR/AND） |
| `explain_license_pair` | Explain compatibility, risk level, and obligations between two SPDX IDs | 解析单个目标协议与依赖协议的兼容性及义务说明 |
| `summarize_license_obligations` | List NOTICE, attribution, and source-disclosure duties triggered by deps | 汇总依赖集合触发的 NOTICE、署名与源码披露义务 |
| `render_license_matrix_md` | Render a Markdown SPDX license compatibility matrix and verdict | 生成包含兼容性矩阵与风险结论的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.code_dep_license --list-tools
python -m src.code_dep_license --tool check_license_compatibility --args '{"target_license":"MIT","dependencies":[{"name":"core-lib","license":"Apache-2.0"}]}'
```
