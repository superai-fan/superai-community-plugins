# Copy Compliance / 文案合规与无障碍审计

Pure Python 3.12 stdlib docs and marketing copy compliance auditor. Checks ambiguous link text (`click here`, `read more`), missing Markdown image alt text, inclusive-language replacements, ALL-CAPS screen-reader issues, and domain-specific disclaimer requirements (finance, health, legal, AI, beta).

纯 Python 3.12 标准库实现的文档与营销文案合规及无障碍审计插件。检查模糊链接文案、缺失图片替代文本、非包容性术语替换、全大写可读性问题，以及金融/医疗/法律/AI/测试版缺少的免责声明。

## Features / 功能特性

- **Accessibility Copy Checks / 无障碍文案检查**: Flags vague link labels (`click here`, `here`), empty Markdown image alt tags, and excessive ALL-CAPS blocks.
- **Inclusive Language Linter / 包容性用语替换**: Suggests modern neutral alternatives for legacy technical and ableist wording.
- **Disclaimer Presence Audit / 免责声明核查**: Detects sensitive claim domains (investment, medical, legal, AI-generated, beta) and verifies corresponding disclaimers exist.
- **Copy Fix Suggestions / 修改建议**: Returns exact matched phrase, reason, and recommended replacement copy.
- **Compliance Scorecard / 合规报告**: Generates Markdown checklists or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `audit_accessibility_copy` | Check vague link labels, image alt text, and caps / 检查模糊链接、图片 alt 与大写 |
| `audit_inclusive_language` | Suggest inclusive replacements for legacy terms / 检查非包容性术语并给替代词 |
| `check_required_disclaimers` | Verify disclaimers match sensitive claim domains / 核查敏感领域所需免责声明 |
| `score_copy_compliance` | Compute combined 0-100 compliance score & verdict / 计算综合合规得分与判定 |
| `render_compliance_report` | Output Markdown or JSON copy compliance report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.copy_compliance --list-tools
python -m src.copy_compliance --tool audit_accessibility_copy --args '{"text":"[click here](https://example.com) and ![](https://example.com/a.png)"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "audit_inclusive_language",
    {"text": "Add the domain to the whitelist and keep a master copy."},
)
print(out["result"]["suggestions"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
