# Trust Badge Compliance Auditor / 零信任徽章认证审计器

Pure-Python 3.12 stdlib zero-trust verification shield evaluator outputting `platinum`, `gold`, `silver`, or `pending` tiers and safe SVG badge metadata.
纯 Python 3.12 标准库离线零信任认证徽章评估插件，输出四级认证结果、升级阻塞项与无脚本安全 SVG 徽章。

- Homepage: <https://superai.fan/plugins/trust-badge-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Trust Signal Gates**: Evaluate manifest compliance, MIT license, pure stdlib, zero network, zero RED findings, tests, LOC floor, and bilingual docs.
  **信任门禁检测**：逐项核验清单、协议、零联网、零红灯、测试与双语文档。
- **Deterministic Tiering**: Assign `platinum`, `gold`, `silver`, or `pending` tiers with explicit promotion blockers.
  **确定性分级**：输出 `platinum`/`gold`/`silver`/`pending` 及升级条件。
- **Safe SVG Badge Metadata**: Generate escaped inline SVG shield snippets (zero `<script>` tags) with accessibility metadata.
  **安全 SVG 徽章**：输出带转义保护与可访问标签的内联徽章片段。
- **Fleet Audits & Regression Diff**: Batch-score plugin fleets and detect badge upgrades or downgrades across snapshots.
  **批量评估与回归比对**：横向统计等级分布并追踪认证变化。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_trust_signals` | Evaluate individual zero-trust gates and weighted compliance score. |
| `assign_trust_tier` | Assign `platinum`, `gold`, `silver`, or `pending` tier with promotion blockers. |
| `build_badge_metadata` | Emit accessible badge metadata and safe inline SVG shield snippet. |
| `batch_audit_trust_tiers` | Batch-evaluate plugin audit records and summarize tier distribution. |
| `diff_trust_snapshots` | Compare previous vs current trust evaluations for upgrades/downgrades. |

## CLI Usage / 命令行用法

```bash
python -m src.trust_badge_audit --list-tools
python -m src.trust_badge_audit --tool assign_trust_tier --args '{"plugin_id": "superai-demo", "signals": {"manifest_14_keys": true, "mit_license": true, "pure_stdlib": true, "zero_network": true, "red_findings": 0, "tests_passed": 8, "tests_total": 8, "effective_loc": 320, "bilingual_docs": true}}'
```

## Python API Example / Python 调用示例

```python
from src.trust_badge_audit import handle_tool

sig = {"manifest_14_keys": True, "mit_license": True, "pure_stdlib": True, "zero_network": True, "red_findings": 0, "tests_passed": 10, "tests_total": 10, "effective_loc": 350, "bilingual_docs": True}
out = handle_tool("build_badge_metadata", {"plugin_id": "superai-demo", "signals": sig})
print(out["ok"], out["result"]["tier"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
