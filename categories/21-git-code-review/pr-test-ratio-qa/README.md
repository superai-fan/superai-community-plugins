# pr-test-ratio-qa — Diff Src-vs-Test Ratio & Gate Evaluator / 代码改动与测试改动配比门禁评估器

Pure Python 3.12 stdlib MCP plugin that analyzes PR unified diffs or file-change lists to measure source-vs-test churn ratios per module, exempt docs/config/generated files, and enforce PR test-ratio quality gates.

纯 Python 3.12 标准库实现的 MCP 插件，解析 PR Unified Diff 或变更统计，按模块量化业务代码与测试代码改动配比，豁免配置/文档/生成文件并执行 PR 测试伴随门禁。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `compute_test_ratio` | Compute source, test, and exempt line churn plus overall test-to-source ratio | 统计源码、测试、豁免行变更并计算测代比 |
| `breakdown_module_ratios` | Break down source-vs-test ratios per module to spot untested logic hotspots | 按模块拆分测代配比并定位缺少测试的热点模块 |
| `evaluate_test_gate` | Enforce minimum test ratio and max untested-source-lines PR gate policies | 按最小测代比与最大无测试源码行数执行门禁评估 |
| `render_ratio_report` | Render a Markdown PR test-ratio and gate verdict report | 生成包含门禁结论与模块明细表的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.pr_test_ratio_qa --list-tools
python -m src.pr_test_ratio_qa --tool evaluate_test_gate --args '{"files":[{"path":"src/calc.py","additions":80,"deletions":10},{"path":"tests/test_calc.py","additions":45,"deletions":0}]}'
```
