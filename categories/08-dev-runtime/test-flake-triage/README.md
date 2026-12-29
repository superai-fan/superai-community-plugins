# Test Flake Triage / CI 测试抖动分析与分诊器

Pure-Python 3.12 stdlib offline CI test flakiness analyzer and JUnit/pytest report parser.
纯 Python 3.12 标准库离线 CI 测试抖动分析与 JUnit/pytest 报告解析插件。

- Homepage: <https://superai.fan/plugins/test-flake-triage>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **JUnit XML & Pytest Parsing**: Safely parses JUnit XML (`<testsuites>`/`<testsuite>`) and pytest JSON or verbose text reports without external dependencies.
  **报告解析**：离线安全解析 JUnit XML 与 pytest JSON / 文本报告。
- **Flakiness Metrics**: Computes pass/fail flip rate, Shannon failure entropy, burstiness index, and duration outlier variance via MAD and modified z-score.
  **抖动指标**：计算状态翻转率、Shannon 失败熵、突发性以及基于 MAD / 修正 z-score 的耗时离群值。
- **Failure Signature Clustering**: Normalizes dynamic tokens (timestamps, hex addresses, UUIDs, line numbers) and clusters tracebacks via Jaccard similarity.
  **失败签名聚类**：归一化动态信息并使用 Jaccard 相似度聚合共性故障。
- **Quarantine Ranking & Remediation**: Ranks quarantine candidates and maps evidence to deterministic remediation categories (`timing`, `order`, `state`, `io`).
  **隔离与修复建议**：输出隔离候选排名，并按时序、顺序、状态、I/O 分类给出修复清单。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_junit_xml` | Parse JUnit XML into a normalized run record. |
| `parse_pytest_report` | Parse pytest JSON or verbose text output into a normalized run record. |
| `analyze_flakiness` | Compute flip rate, entropy, burstiness, MAD/z-score outliers, and quarantine rankings across runs. |
| `cluster_failures` | Normalize and cluster common failure signatures and tracebacks. |
| `recommend_remediation` | Generate an actionable triage plan with playbooks and quarantine actions. |

## CLI Usage / 命令行用法

```bash
python -m src.test_flake_triage --list-tools
python -m src.test_flake_triage --tool parse_pytest_report --args '{"report_content": "tests/test_a.py::test_ok PASSED\n"}'
```

## Python API Example / Python 调用示例

```python
from src.test_flake_triage import handle_tool

out = handle_tool("parse_pytest_report", {"report_content": "tests/test_a.py::test_ok PASSED\n"})
print(out["ok"], out["result"]["summary"]["passed"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
