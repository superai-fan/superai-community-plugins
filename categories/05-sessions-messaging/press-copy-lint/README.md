# Press Copy Lint / 发布通稿清晰度审计

Pure Python 3.12 stdlib clarity and hype auditor for release announcements and PR copy. Detects buzzword density, unsupported superlatives (`revolutionary`, `world-class`, `颠覆性`), passive-voice constructions, and numeric claims lacking citations or benchmarks.

纯 Python 3.12 标准库实现的版本发布公告与公关通稿审校插件。检测空洞流行词密度、缺乏依据的绝对化最高级、被动语态比例以及缺少数据出处的数字声明。

## Features / 功能特性

- **Buzzword & Hype Audit / 热词与浮夸度检测**: Counts bilingual hype terms (`game-changing`, `synergy`, `revolutionary`, `颠覆性`, `全球领先`).
- **Unsupported Superlatives / 无依据最高级**: Flags absolute claims lacking benchmark/footnote/link citations nearby.
- **Passive Voice Check / 被动语态检测**: Spots English `be + past-participle` phrasing and calculates passive ratio.
- **Claim-Citation Gaps / 数字声明佐证检查**: Audits numeric improvement claims (`3x faster`, `50% lower`) for supporting citation cues.
- **Editorial Scorecard / 编辑审校报告**: Produces 0-100 credibility score, grade, and rewrite hints in Markdown or JSON.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `audit_buzzwords_and_hype` | Count buzzwords and hype density % / 统计空洞热词与浮夸密度 |
| `flag_unsupported_superlatives` | Flag superlative claims lacking evidence cues / 识别无佐证最高级声明 |
| `check_passive_voice` | Detect passive-voice sentences and ratio / 检测被动语态句式与占比 |
| `check_claim_citations` | Verify numeric claims carry citation/benchmark cues / 核查数字声明佐证缺口 |
| `render_copy_lint_report` | Output Markdown or JSON editorial scorecard / 输出 Markdown 或 JSON 审校报告 |

## CLI Usage / 命令行用法

```bash
python -m src.press_copy_lint --list-tools
python -m src.press_copy_lint --tool audit_buzzwords_and_hype --args '{"text":"Our revolutionary game-changing platform unlocks synergy."}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "render_copy_lint_report",
    {"text": "Version 2.0 reduces latency by 40% in benchmark tests [1]."},
)
print(out["result"]["summary"]["credibility_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
