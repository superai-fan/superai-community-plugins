# CI JUnit XML Flaky-Test Pattern Triager (`test-flaky-triage`)

CI JUnit 脆弱测试波动归因分析器 — Pure Python stdlib MCP plugin parsing multi-run JUnit XML (`xml.etree.ElementTree`) or JSON test outcomes to quantify flakiness flip rates, detect consistently broken vs intermittent tests, recommend quarantine candidates, and compute stability trends.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_junit_xml` | Parse a JUnit XML report string into structured test-case status and duration records. | 将 JUnit XML 报告文本解析为结构化用例状态与耗时记录。 |
| `analyze_flakiness` | Compute pass/fail counts, flip rates, and classify tests as stable, broken, or flaky. | 统计多轮通过/失败次数与状态翻转率，区分稳定、必败与脆弱测试。 |
| `recommend_quarantine` | Rank flaky tests for CI quarantine based on flip frequency, failure ratio, and duration. | 结合翻转频率、失败比例与耗时输出建议隔离的测试名单。 |
| `render_flaky_report` | Render a concise Markdown flakiness triage report with suite reliability trend. | 生成含整体可靠性趋势与隔离清单的 Markdown 分诊报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.test_flaky_triage --list-tools
python -m src.test_flaky_triage --tool parse_junit_xml --args '{"xml_text":"<testsuite name=\"s\"><testcase classname=\"t\" name=\"ok\" time=\"0.1\"/></testsuite>"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `xml.etree.ElementTree`, `typing`).
- Parses caller-provided XML/JSON strings safely; zero network, filesystem, or subprocess access.
