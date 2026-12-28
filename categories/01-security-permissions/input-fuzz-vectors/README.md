# Defensive Boundary Fuzz Vectors / 防御性边界测试向量生成器

Pure-Python 3.12 stdlib defensive QA boundary and edge-case test-vector generator (zero exploit payloads).
纯 Python 3.12 标准库防御性边界与极端输入测试向量生成插件（零攻击载荷，仅面向解析器健壮性测试）。

- Homepage: <https://superai.fan/plugins/input-fuzz-vectors>
- License: MIT

## Features / 核心功能

- **String & Unicode Edge Vectors**: Produces empty, whitespace-only, overlong, combining-mark, CJK/RTL, emoji-ZWJ, and control-character boundary samples (encoded safely via codepoints).
  **字符串与 Unicode 边界**：生成空串、空白、超长、组合字符、中日韩、emoji 与控制字符测试向量。
- **Numeric Boundary Vectors**: Covers `0`, `-1`, `INT32`/`INT64` min/max ±1, IEEE-754 float edge values, leading zeros, and scientific notation strings.
  **数值极限向量**：覆盖 `0`、`-1`、`INT32`/`INT64` 极值、浮点特殊值与字符串数字格式。
- **JSON Structure Vectors**: Emits deep nesting payloads, wide objects, empty/Unicode keys, duplicate-key strings, and malformed syntax probes.
  **JSON 结构边界**：提供深层嵌套、宽对象、特殊键名与语法异常探测样本。
- **Date, Email & URL Boundary Vectors**: Generates leap-day, century non-leap, DST transition, RFC-style dummy email (`example.com`), and URL edge cases.
  **日期、邮箱与 URL 边界**：覆盖闰日、跨世纪平年、夏令时边界及 RFC 2606 占位域名用例。
- **Resilience Report Grading**: Scores parser test outcomes by pass rate, crash count, timeout count, and category coverage.
  **健壮性评估报告**：统计通过率、崩溃数、超时数与分类覆盖度并给出等级。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_string_vectors` | Generate safe Unicode, length, and whitespace boundary test strings. |
| `generate_numeric_vectors` | Generate integer/float/string numeric boundary test cases. |
| `generate_json_vectors` | Generate JSON depth, key, type-confusion, and malformed-syntax cases. |
| `generate_datetime_email_vectors` | Generate leap/DST date, email, and URL boundary test vectors. |
| `evaluate_resilience_report` | Grade a list of parser test execution outcomes (pass/handled/crash/timeout). |

## CLI Usage / 命令行用法

```bash
python -m src.input_fuzz_vectors --list-tools
python -m src.input_fuzz_vectors --tool generate_numeric_vectors --args '{"include_strings": true}'
```

## Python API Example / Python 调用示例

```python
from src.input_fuzz_vectors import handle_tool

out = handle_tool("generate_string_vectors", {"max_length": 256, "include_unicode": True})
print(out["ok"], out["result"]["count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
