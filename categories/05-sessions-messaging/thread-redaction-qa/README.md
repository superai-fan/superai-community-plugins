# Thread Redaction QA / 脱敏后隐私核验审计

Pure Python 3.12 stdlib post-redaction privacy verification auditor. Inspects already-redacted transcripts locally for residual email addresses, phone patterns, leaked entity names, token fragments, and quasi-identifier combinations.

纯 Python 3.12 标准库实现的本地脱敏后隐私核验工具。检查匿名化文本中是否残留邮箱、电话号码格式、已知姓名、令牌片段与准标识符重识别风险。

## Features / 功能特性

- **Residual PII Scan / 残留敏感字段扫描**: Detects unmasked emails, phone patterns, and credit-like digit groups while ignoring `[REDACTED]` markers.
- **Name & Entity Leak Check / 已知实体残留校验**: Checks redacted output against a caller-supplied list of sensitive names, orgs, or IDs.
- **Token Fragment Detector / 令牌片段检测**: Flags common credential-prefix patterns and high-entropy long blobs without emitting real secrets.
- **Quasi-Identifier Risk / 准标识符风险评估**: Flags combinations of rare attributes (role + birth year + postal code + city) that enable re-identification.
- **Audit Certificate Report / 审计报告输出**: Emits `pass`, `review`, or `fail` verification verdicts in Markdown or JSON.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `scan_residual_patterns` | Scan redacted text for emails, phones, and token fragments / 扫描邮箱、号码与令牌片段 |
| `check_entity_leaks` | Check for surviving names, orgs, or reference IDs / 检查已知实体残留 |
| `assess_quasi_identifiers` | Detect rare attribute combos risking re-identification / 评估准标识符组合风险 |
| `verify_redaction_diff` | Compare entity list + redacted text into pass/review/fail / 综合核验脱敏结果 |
| `render_redaction_qa_report` | Output Markdown or JSON verification report / 输出 Markdown 或 JSON 审计报告 |

## CLI Usage / 命令行用法

```bash
python -m src.thread_redaction_qa --list-tools
python -m src.thread_redaction_qa --tool scan_residual_patterns --args '{"text":"Contact [REDACTED] or alice@example.com"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "verify_redaction_diff",
    {
        "redacted_text": "User [NAME] reached out at [EMAIL] from +1-555-0100.",
        "known_entities": ["Alice Mercer"],
    },
)
print(out["result"]["verdict"], out["result"]["residual_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
