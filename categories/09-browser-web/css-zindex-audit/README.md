# CSS Z-Index & Stacking Auditor (`superai-css-zindex-audit`)

Offline CSS stacking-context and `z-index` conflict analyzer for SuperAI, MCP, and DSH workflows.
离线 CSS 层叠上下文与 `z-index` 冲突审计工具，零网络依赖、纯标准库实现。

## Features / 核心功能

- Parse CSS rule blocks for `z-index`, `position`, `display`, and stacking-context triggers (`transform`, `opacity`, `filter`, `isolation`, `contain`, `will-change`, `backdrop-filter`).
- Flag magic high z-values (`>= 999`, `9999`, `99999`), negative z-indices, and `z-index` applied on non-positioned elements (outside flex/grid assumptions).
- Detect stacking-context traps where properties like `opacity < 1` or `transform != none` silently isolate child z-index layers.
- Propose a clean semantic `--z-*` tier scale (`base`, `sticky`, `dropdown`, `overlay`, `modal`, `toast`, `tooltip`).
- Summarize layering risk score and refactoring guidance.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_zindex_rules` | Extract selectors, `z-index` values, positioning, and stacking-context triggers from CSS. |
| `audit_zindex_conflicts` | Flag magic high z-values, negative values, duplicate high layers, and non-positioned `z-index`. |
| `detect_stacking_traps` | Identify CSS rules that implicitly create new stacking contexts and may trap child overlays. |
| `propose_zindex_scale` | Map observed `z-index` values onto a clean semantic `--z-*` custom-property tier scale. |
| `zindex_audit_summary` | Produce a combined stacking health score, conflict counts, scale proposal, and advice. |

## CLI Usage / 命令行用法

```bash
python -m src.css_zindex_audit --list-tools
python -m src.css_zindex_audit --tool audit_zindex_conflicts --args '{"css": ".modal { position: fixed; z-index: 99999; }"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

css = ".card { transform: translateZ(0); } .modal { position: fixed; z-index: 9999; }"
res = handle_tool("zindex_audit_summary", {"css": css})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
