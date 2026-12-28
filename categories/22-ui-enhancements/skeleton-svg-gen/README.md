# Zero-JS Animated SVG Skeleton Loader Forge (`superai-skeleton-svg-gen`)

## English

Pure Python 3.12 standard-library MCP plugin for generating crisp, zero-JS, zero-CDN animated SVG shimmer skeleton loaders with `prefers-reduced-motion` support and reusable CSS utilities.

### Tools

- `generate_skeleton_svg`: Build exact-geometry SVG skeleton loaders for `card`, `table`, `feed`, `profile`, and `article` presets with light/dark theme tokens and accessible `<title>` + `role="status"`.
- `generate_skeleton_css`: Emit reusable CSS shimmer keyframes and `.skel-*` utility classes honoring `prefers-reduced-motion: reduce`.
- `compose_custom_skeleton`: Assemble a custom SVG skeleton from explicit `rect`, `circle`, and `line_stack` shape primitives.
- `render_skeleton_preview_html`: Render a self-contained zero-CDN HTML5 gallery previewing selected skeleton presets.

### CLI Usage

```bash
python -m src.skeleton_svg_gen --list-tools
python -m src.skeleton_svg_gen --tool generate_skeleton_svg --args '{"preset":"card","theme":"light","width":360,"height":240}'
python -m src.skeleton_svg_gen --tool generate_skeleton_css --args '{"theme":"dark","duration_sec":1.6}'
python -m src.skeleton_svg_gen --tool compose_custom_skeleton --args '{"width":300,"height":120,"blocks":[{"type":"circle","cx":36,"cy":36,"r":24},{"type":"line_stack","x":76,"y":20,"width":200,"lines":3}]}'
python -m src.skeleton_svg_gen --tool render_skeleton_preview_html --args '{"presets":["card","table","profile"]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的零脚本 SVG 骨架屏占位符工坊，零外部依赖、零 CDN 资源。

### 工具列表

- `generate_skeleton_svg`：支持 `card`、`table`、`feed`、`profile`、`article` 五种预设，生成精确几何尺寸的流光 SVG 骨架屏，内置 `role="status"` 与 `<title>` 无障碍标签。
- `generate_skeleton_css`：导出支持 `prefers-reduced-motion: reduce` 的 CSS 流光关键帧与工具类。
- `compose_custom_skeleton`：通过 `rect`、`circle`、`line_stack` 原语自由拼装自定义 SVG 骨架屏。
- `render_skeleton_preview_html`：生成零 CDN 的自包含 HTML5 预览页，并行展示多个骨架屏预设。

### 命令行用法

```bash
python -m src.skeleton_svg_gen --list-tools
python -m src.skeleton_svg_gen --tool generate_skeleton_svg --args '{"preset":"table","rows":5,"cols":4}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
