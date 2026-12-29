# PWA Web Manifest Auditor / PWA 清单审计器

Pure-Python 3.12 stdlib `manifest.webmanifest` validator, icon checker, diff tool, and generator.
纯 Python 3.12 标准库 `manifest.webmanifest` 校验、图标检测、版本对比与生成插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Installability Audit**: Checks `name`/`short_name`, `start_url`, `display` mode, `scope` containment, hex colors, shortcuts, screenshots, and `id` stability.
  **可安装性审计**：校验 `name`/`short_name`、`start_url`、`display`、`scope` 包含关系、颜色值、快捷方式与截图完整性。
- **Icon Set Validation**: Detects missing `192x192` and `512x512` icons, missing `maskable` purpose, non-square ratios, bad size syntax, and duplicate entries.
  **图标集校验**：检测缺失 192/512 尺寸、缺少 `maskable`、非正方形宽高比与重复声明。
- **Manifest Generation & Diff**: Generates installable `manifest.webmanifest` JSON from concise inputs and compares two manifest revisions for breaking changes.
  **清单生成与对比**：根据基础配置生成合规清单，并比对两版清单的破坏性变更。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_web_manifest` | Parse and normalize a `manifest.webmanifest` JSON object or string. |
| `audit_pwa_installability` | Audit installability blockers, warnings, score, and grade. |
| `validate_icon_set` | Inspect icons for required sizes, square ratio, MIME type, and maskable purpose. |
| `generate_web_manifest` | Generate a valid, installable `manifest.webmanifest` JSON document. |
| `diff_web_manifests` | Compare two manifest versions for breaking changes and score delta. |

## CLI Usage / 命令行用法

```bash
python -m src.web_manifest_audit --list-tools
python -m src.web_manifest_audit --tool generate_web_manifest --args '{"name": "Demo App", "short_name": "Demo"}'
```

## Python API Example / Python 调用示例

```python
from src.web_manifest_audit import handle_tool

out = handle_tool("generate_web_manifest", {"name": "Notes App", "short_name": "Notes"})
print(out["ok"], out["result"]["audit"]["installable"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
