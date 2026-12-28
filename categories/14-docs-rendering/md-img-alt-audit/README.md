# Markdown Image Alt, Path & Size Auditor (`md-img-alt-audit`)

**Markdown 图片替代文本与路径审计器** — Pure Python 3.12 stdlib auditor scanning Markdown image references (`![alt](src)` and `<img ...>`) while skipping fenced code blocks to catch accessibility gaps, legacy bitmap formats, external hotlinks, and missing relative assets.

## MCP Tools

- `extract_images`: lists every Markdown and HTML image reference with line number, alt text, source path/URL, and detected extension.
- `audit_image_refs`: flags missing alt text, filename-like alt text, unoptimized formats (`.bmp`, `.tiff`, oversized `.png`), insecure `http://` links, external hotlinks, and missing assets against a declared inventory.
- `suggest_alt_text`: generates draft descriptive alt text candidates from file stems and surrounding heading context.
- `render_image_audit_markdown`: formats findings and accessibility score into a Markdown QA report.

## CLI Usage

```bash
python -m src.md_img_alt_audit --list-tools
python -m src.md_img_alt_audit --tool audit_image_refs --args '{"markdown": "![](assets/banner.bmp)"}'
```

## 中文说明

纯 Python 标准库 Markdown 图片规范审计工具，跳过代码块检测空 alt、文件名式 alt、未优化图片格式、外链风险及资源清单缺失项。
