# Plugin Test Auditor / 插件测试质量审计器

Multi-plugin pytest suite density and quality metrics rollup. Pure Python 3.12 standard library, zero network calls.

多插件 pytest 测试套件密度与质量指标审计汇总器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Parse pytest source files via `ast` to count test functions, assertions, tautology asserts, skip/xfail markers, and CLI checks.
- Roll up quality metrics across plugin batches (test-to-LOC ratio, assertions per test, CLI coverage %, risk tiers).
- Flag regression-risk plugins lacking test count, assertion density, error-path checks, or CLI tests.
- Compare baseline vs candidate wave quality metrics to track engineering trends.
- Render structured Markdown test-quality rollup reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `inspect_test_suite_ast` | Analyze one pytest file via AST for density and hygiene. | 通过 AST 分析单个 pytest 文件的密度与卫生度。 |
| `compute_quality_rollup` | Aggregate test metrics across multiple plugins. | 汇总多个插件的测试覆盖与断言质量指标。 |
| `flag_regression_risks` | Identify under-tested or skip-heavy plugins. | 识别测试不足、含跳过或缺失 CLI 校验的高风险插件。 |
| `compare_wave_quality` | Compare quality metrics between two wave snapshots. | 对比两个波次快照的测试质量指标变化。 |
| `render_test_audit_report` | Render a Markdown test quality and risk report. | 输出 Markdown 格式的测试质量与风险审计报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_test_audit --list-tools
python -m src.plugin_test_audit --tool inspect_test_suite_ast --args '{"source": "def test_ok():\n    x = 1 + 1\n    assert x == 2\n", "source_loc": 250}'
```

## Python API / Python 调用示例

```python
from src.plugin_test_audit import handle_tool

test_src = "def test_alpha():\n    val = 2 * 3\n    assert val == 6\n"
res = handle_tool("inspect_test_suite_ast", {"source": test_src, "source_loc": 260})
print(res["ok"], res["result"]["assertion_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
