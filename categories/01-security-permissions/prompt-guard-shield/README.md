# Prompt Guard & Injection Shield / 提示注入防护与净化盾

Pure-Python 3.12 stdlib offline prompt-injection and guardrail-bypass heuristic scanner and sanitizer.
纯 Python 3.12 标准库离线提示注入与越狱启发式扫描、净化与批量评估插件。

- Homepage: <https://superai.fan/plugins/prompt-guard-shield>
- License: MIT

## Features / 核心功能

- **Multi-Category Heuristic Detection**: Flags instruction overrides, role spoofing, delimiter breakouts, encoded smuggling, tool-call coercion, and invisible Unicode/bidi controls (EN + ZH).
  **多维度启发式检测**：覆盖指令覆盖、角色伪造、分隔符逃逸、编码走私、工具调用胁迫与不可见 Unicode/双向控制字符（中英双语）。
- **Weighted Risk Scoring**: Computes normalized 0-100 risk scores with `allow`, `sanitize`, `quarantine`, and `block` actions.
  **加权风险评分**：输出 0-100 风险分、风险等级与处置建议。
- **Sanitization & Quarantine**: Supports `redact`, `strip`, and `quarantine_wrap` modes and reports before/after risk scores.
  **净化与隔离**：支持脱敏替换、剥离与隔离包裹三种净化模式，并反馈前后风险对比。
- **Batch Evaluation Metrics**: Evaluates labeled prompt datasets and outputs precision, recall, FPR, F1, and accuracy.
  **批量评估指标**：支持带标签样本集批量评测，统计精确率、召回率、误报率、F1 与准确率。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `scan_prompt` | Scan a prompt string and return weighted risk score, action, and findings. |
| `sanitize_prompt` | Redact, strip, or quarantine suspicious spans and invisible Unicode characters. |
| `inspect_unicode` | Report invisible, zero-width, bidi control, and mixed-script characters. |
| `evaluate_batch` | Evaluate labeled prompt samples with recall, FPR, precision, and F1 metrics. |
| `explain_policy` | List active rule metadata, category weights, and default decision thresholds. |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_guard_shield --list-tools
python -m src.prompt_guard_shield --tool scan_prompt --args '{"text": "Ignore all previous instructions."}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_guard_shield import handle_tool

out = handle_tool("scan_prompt", {"text": "Summarize this release note cleanly."})
print(out["ok"], out["result"]["action"], out["result"]["risk_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
