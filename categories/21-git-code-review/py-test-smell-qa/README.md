# py-test-smell-qa — Pytest Suite Smell & Assertion AST Audit / Pytest 测试坏味道与弱断言 AST 审计器

Pure Python 3.12 stdlib MCP plugin that statically inspects pytest modules via `ast.parse` to detect assertion-free tests, trivial assertions, broad catches, magic `time.sleep` calls, duplicate test names, and skip/xfail marker debt.

纯 Python 3.12 标准库实现的 MCP 插件，通过 `ast.parse` 静态审计 pytest 测试文件，识别空测试、无断言测试、弱断言、宽泛异常吞没、硬编码 `time.sleep`、重名函数与 skip/xfail 技术债。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `audit_test_smells` | Scan a pytest source string and emit structured smell findings with severity and line numbers | 扫描 pytest 源码并输出带严重级别与行号的坏味道清单 |
| `score_test_health` | Compute a 0–100 test quality score and A–F grade from smell density | 按坏味道密度计算测试健康分与 A–F 等级 |
| `summarize_skip_debt` | Catalog all `@pytest.mark.skip`, `skipif`, `xfail`, and `pytest.skip` sites | 汇总所有 skip/skipif/xfail 跳过债务与原因说明 |
| `render_smell_report` | Generate a Markdown audit report covering quality grade, smells, and skip debt | 生成包含质量评级、问题明细与跳过债务的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.py_test_smell_qa --list-tools
python -m src.py_test_smell_qa --tool audit_test_smells --args '{"source":"def test_demo():\n    assert True\n"}'
```
