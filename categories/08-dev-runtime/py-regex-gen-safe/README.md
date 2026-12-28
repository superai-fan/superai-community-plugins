# Safe Regex Builder & Harness (`py-regex-gen-safe`)

Verified safe regex builder and test harness, zero network calls, zero third-party dependencies.

可验证的安全正则表达式生成器与测试套件，零网络调用，零第三方依赖。

## Features / 功能特性

- **Preset Library**: Generates anchored, linear-time-safe patterns for `email`, `slug`, `semver`, `iso_date`, `iso_datetime`, `uuid`, `hex`, and `identifier`.
- **Custom Spec Composer**: Builds bounded regexes from prefix, suffix, charset, and min/max length rules with no ambiguous nesting.
- **Safety Heuristic Check**: Flags nested quantifiers, unanchored patterns, and overlapping alternations that cause catastrophic backtracking.
- **Positive/Negative Test Runner**: Runs built-in or custom sample cases against `re.fullmatch` and verifies 100% pass rate.
- **Code Snippet Export**: Emits ready-to-paste Python constants with compiled flags and comments.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `list_presets` | List all available safe regex presets with descriptions and example bounds. |
| `generate_preset_regex` | Return an anchored pattern, safety report, and verified positive/negative test cases for a preset. |
| `build_custom_regex` | Compose a safe bounded regex from prefix, charset, length bounds, and suffix. |
| `check_regex_safety` | Audit any regex string for nested quantifiers, missing anchors, and invalid syntax. |
| `verify_regex_suite` | Run positive and negative string lists against a regex and report accuracy metrics. |

## CLI Usage / 命令行用法

```bash
python -m src.py_regex_gen_safe --list-tools
python -m src.py_regex_gen_safe --tool generate_preset_regex --args '{"preset": "semver"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

res = handle_tool("generate_preset_regex", {"preset": "slug"})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["pattern"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
