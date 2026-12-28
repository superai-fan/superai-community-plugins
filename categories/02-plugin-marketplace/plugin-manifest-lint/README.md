# Plugin Manifest Linter / 插件清单规范校验器

**ID:** `superai-plugin-manifest-lint`  
**Category:** 插件市场与管理  
**Execution Mode:** `cloud_mcp`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Plugin Manifest Linter validates `superai-plugin.json` manifests against the exact 14-key SuperAI v2 schema across all 23 official categories, scores English/Chinese bilingual completeness, and enforces SPDX permissive license gating.

插件清单规范校验器严格按照 SuperAI v2 规范的 14 个字段与 23 个官方分类校验 `superai-plugin.json`，对中英文双语完整度进行打分，并执行 SPDX 宽松开源许可证合规闸门。

## Features / 核心特性

- **Strict 14-key schema lint / 严格 14 键校验**: Checks exact key set, ID/slug regex, SemVer version, official category enum, `execution_mode`, `compat` rules, field length bounds, canonical `homepage`, and `zero_trust_verified`.
- **Bilingual completeness scorer / 双语完整度评分**: Evaluates English and Chinese field balance, CJK script presence, and bilingual `intent_tags` coverage on a 0–100 scale.
- **SPDX license gate / SPDX 许可证闸门**: Approves permissive licenses (`MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `ISC`, etc.) and flags copyleft or unknown identifiers.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_manifest` | Run full schema, category, URL, license, and bilingual checks on a manifest object. |
| `score_bilingual` | Compute detailed bilingual English/Chinese completeness score and suggestions. |
| `check_license` | Evaluate an SPDX license identifier or simple expression against the permissive gate. |

## CLI Usage / 命令行用法

```text
python src/plugin_manifest_lint.py --list-tools
python src/plugin_manifest_lint.py --tool check_license --args '{"spdx":"MIT"}'
python src/plugin_manifest_lint.py --tool lint_manifest --args '{"manifest":{}}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_manifest_lint import handle_tool

lic = handle_tool("check_license", {"spdx": "MIT"})
assert lic["ok"] is True and lic["result"]["allowed"] is True
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
