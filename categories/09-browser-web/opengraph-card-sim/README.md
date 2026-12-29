# OpenGraph Card Simulator / 社交预览卡片模拟器

Pure-Python 3.12 stdlib social link-preview card simulator, aspect-ratio checker, and meta tag generator.
纯 Python 3.12 标准库社交链接预览卡片模拟、宽高比校验与元标签生成插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Safe Meta Extraction**: Extracts OpenGraph, Twitter/X Card, `<title>`, meta description, theme color, and favicon from raw HTML using stdlib `html.parser`.
  **安全元标签提取**：基于标准库 `html.parser` 提取 OpenGraph、Twitter/X 卡片、标题、描述、主题色与站点图标。
- **Multi-Platform Preview Simulation**: Resolves fallback chains and simulates title/description truncation and image aspect ratios across X/Twitter, Slack, Discord, LinkedIn, and generic OpenGraph consumers.
  **多平台预览模拟**：还原回退链路并模拟 X/Twitter、Slack、Discord、LinkedIn 与通用 OpenGraph 的截断及图片宽高比。
- **Readiness Audit**: Checks missing tags, non-HTTPS/relative image URLs, missing alt text, and invalid card types with a 0-100 score.
  **卡片就绪度审计**：检查缺失标签、相对或非 HTTPS 图片链接、缺失 alt 文本与非法卡片类型并输出 0-100 评分。
- **Snippet Generation & A/B Compare**: Generates clean escaped HTML `<meta>` blocks and compares two card variants side by side.
  **片段生成与 A/B 对比**：生成转义后的 HTML `<meta>` 标签并横向对比两版预览卡片。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_card_meta` | Extract OpenGraph, Twitter/X, title, description, theme-color, and icon metadata from HTML. |
| `simulate_platform_previews` | Simulate resolved title/description truncation and aspect ratio across 5 social/chat platforms. |
| `audit_card_readiness` | Audit social card completeness, HTTPS images, alt text, and aspect ratio. |
| `generate_social_meta_tags` | Generate clean HTML OpenGraph and Twitter/X `<meta>` tags. |
| `compare_card_variants` | Compare two HTML pages or card metadata sets across platforms. |

## CLI Usage / 命令行用法

```bash
python -m src.opengraph_card_sim --list-tools
python -m src.opengraph_card_sim --tool generate_social_meta_tags --args '{"title": "Launch Post", "description": "Offline preview guide.", "url": "https://example.com/post", "image": "https://cdn.example.com/card.png"}'
```

## Python API Example / Python 调用示例

```python
from src.opengraph_card_sim import handle_tool

out = handle_tool("simulate_platform_previews", {"html": "<html><head><title>Demo Page</title></head></html>"})
print(out["ok"], list(out["result"]["platforms"].keys()))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
