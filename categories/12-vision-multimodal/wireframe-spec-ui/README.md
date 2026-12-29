# UI Wireframe Spec Compiler / 声明式 UI 线框图 SVG 编译器

Pure-Python 3.12 stdlib compiler that turns declarative JSON UI wireframe specs into clean, accessible dark/light SVG mockups on a 12-column responsive grid.
纯 Python 3.12 标准库声明式 JSON UI 线框图 SVG 编译器，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/wireframe-spec-ui>
- License: MIT

## Features / 核心功能

- **10 Built-in UI Blocks**: `navbar`, `sidebar`, `hero`, `card`, `table`, `form`, `button`, `chart`, `text`, and `footer`.
  **10 类内置组件**：支持导航栏、侧边栏、头图、卡片、表格、表单、按钮、图表、文本与页脚占位块。
- **12-Column Grid Validation**: Detects out-of-bounds columns, overlapping blocks, invalid widget types, and missing titles.
  **12 栏网格校验**：检测越界列宽、块重叠、非法组件类型与缺失标签。
- **Presets & Density Audit**: Provides starter specs (`dashboard`, `landing`, `settings`, `docs`) plus whitespace and annotation-coverage metrics.
  **预设模板与密度审计**：内置四种页面模板并提供留白比例与批注覆盖率指标。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_wireframe_spec` | Validate component types, 12-column bounds, and overlaps. |
| `compile_wireframe_svg` | Compile declarative UI JSON spec into an accessible dark/light SVG mockup. |
| `count_components` | Summarize widget counts by type and annotation coverage. |
| `generate_preset_spec` | Emit starter declarative spec for `dashboard`, `landing`, `settings`, or `docs`. |
| `audit_wireframe_density` | Compute grid coverage, whitespace ratio, and annotation score. |

## CLI Usage / 命令行用法

```bash
python -m src.wireframe_spec_ui --list-tools
python -m src.wireframe_spec_ui --tool generate_preset_spec --args '{"preset":"dashboard"}'
```

## Python API Example / Python 调用示例

```python
from src.wireframe_spec_ui import handle_tool

preset = handle_tool("generate_preset_spec", {"preset": "dashboard"})["result"]["spec"]
out = handle_tool("compile_wireframe_svg", {"spec": preset, "theme": "light"})
print(out["ok"], out["result"]["component_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
