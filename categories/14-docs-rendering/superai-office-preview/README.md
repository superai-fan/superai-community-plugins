# SuperAI Office Preview / SuperAI Office 文档只读预览器

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg?style=flat-square)](./LICENSE)
[![SuperAI Plugin](https://img.shields.io/badge/SuperAI-Native%20Core%20Plugin-111111.svg?style=flat-square)](./superai-plugin.json)
[![Website](https://img.shields.io/badge/Website-superai.fan-000000.svg?style=flat-square)](https://superai.fan)

- **English**: Zero-dependency pure-stdlib read-only parser for DOCX, XLSX, PPTX, and CSV files with Markdown rendering and VBA macro detection.
- **中文**: 零依赖纯标准库 Office 文档（DOCX/XLSX/PPTX/CSV）只读解析与 Markdown 预览器，内置 VBA 宏与外链安全检测。
- **Official Category / 官方分类**: `docs-rendering` (文档与渲染)
- **Compat / 兼容协议**: `superai`, `mcp`, `skill_md`

## Quick Start / 快速使用

```bash
python -m src.office_preview --list-tools
pytest -q
```

See [`SKILL.md`](./SKILL.md) for agent integration instructions and [`superai-plugin.json`](./superai-plugin.json) for manifest metadata.

## Links & License

- Official Portal: [https://superai.fan](https://superai.fan)
- Official Plugin Registry: [https://github.com/superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)
- License: [MIT](./LICENSE)
