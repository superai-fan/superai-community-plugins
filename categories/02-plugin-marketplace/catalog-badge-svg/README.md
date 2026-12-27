# Catalog Badge SVG / 插件徽章与卡片SVG生成器

Accessible SVG marketplace listing-card and zero-trust tier-shield generator. Pure Python 3.12 standard library, zero scripts, zero external assets, zero network calls.

无障碍 SVG 插件市场列表卡片与零信任等级盾牌生成器，纯 Python 3.12 标准库实现，零脚本、零外部资源、零网络请求。

## Features / 核心功能

- Generate compact two-part accessible SVG tier shields with `<title>` and `aria-label`.
- Render self-contained SVG marketplace listing cards from `INDEX.json` entries (name, summary, mode pill, version, zero-trust badge, tag chips).
- Render horizontal multi-metric SVG status strips (plugin totals, pass rate, audit status, LOC).
- Validate SVG markup to confirm zero script elements, zero inline handlers, and zero external references.
- Batch-render listing cards for multiple catalog entries in one call.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `render_tier_shield_svg` | Generate a compact accessible SVG shield badge. | 生成紧凑的无障碍 SVG 等级盾牌徽章。 |
| `render_listing_card_svg` | Render a marketplace SVG listing card from an index entry. | 从索引条目渲染插件市场 SVG 列表卡片。 |
| `render_status_strip_svg` | Render a multi-metric SVG status strip banner. | 渲染多指标横向 SVG 状态横幅。 |
| `validate_badge_svg_safety` | Verify SVG safety (no script tags, handlers, or external refs). | 校验 SVG 安全性（无脚本、无事件处理器、无外链）。 |
| `batch_generate_cards` | Generate SVG listing cards for a batch of catalog entries. | 批量为多个索引条目生成 SVG 列表卡片。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_badge_svg --list-tools
python -m src.catalog_badge_svg --tool render_tier_shield_svg --args '{"label": "zero-trust", "value": "0 RED", "tone": "green"}'
```

## Python API / Python 调用示例

```python
from src.catalog_badge_svg import handle_tool

card = handle_tool(
    "render_listing_card_svg",
    {
        "entry": {
            "slug": "demo-plugin",
            "name_en": "Demo Plugin",
            "version": "1.0.0",
            "category": "插件市场与管理",
            "execution_mode": "cloud_mcp",
            "summary_en": "Self-contained accessible listing card demo.",
            "intent_tags": ["badge", "svg", "accessible"],
            "zero_trust_verified": True,
        }
    },
)
print(card["ok"], card["result"]["safety"]["safe"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
