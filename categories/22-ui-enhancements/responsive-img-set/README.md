# Responsive srcset & Picture Tag Compiler (`superai-responsive-img-set`)

## English

Pure Python 3.12 standard-library MCP plugin for calculating optimal responsive image breakpoint widths, compiling semantic `<picture>`/`srcset` HTML with `width`/`height` CLS guards, auditing `<img>` tags, and estimating bandwidth savings across modern formats.

### Tools

- `compute_srcset_widths`: Calculate an efficient width ladder bounded by `min_width`, `max_width`, `max_variants`, and minimum KB step savings.
- `compile_picture_html`: Generate accessible `<picture>` markup with `avif`/`webp` `<source>` sets, fallback `<img>`, explicit `width`/`height`, `sizes`, `loading`, `decoding`, and `fetchpriority`.
- `audit_img_markup`: Parse HTML `<img>` elements to flag missing `alt`, missing `width`/`height` (CLS risk), missing `srcset`, and unoptimized loading attributes.
- `estimate_payload_savings`: Estimate KB and percentage bandwidth saved versus delivering a single full-resolution image.

### CLI Usage

```bash
python -m src.responsive_img_set --list-tools
python -m src.responsive_img_set --tool compute_srcset_widths --args '{"min_width":320,"max_width":1600,"max_variants":6}'
python -m src.responsive_img_set --tool compile_picture_html --args '{"base_path":"/assets/hero","alt":"Dashboard preview","natural_width":1600,"natural_height":900,"widths":[480,960,1600],"priority":"hero"}'
python -m src.responsive_img_set --tool audit_img_markup --args '{"html":"<img src=\"/pic.jpg\">"}'
python -m src.responsive_img_set --tool estimate_payload_savings --args '{"source_width":2400,"source_kb":680,"widths":[480,960,1600]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的响应式 `srcset` 与 `<picture>` 图片标签编译器，零外部依赖、零网络请求。

### 工具列表

- `compute_srcset_widths`：结合最小/最大宽度、变体数量上限与体积步长预算生成最优分辨率阶梯。
- `compile_picture_html`：输出包含 `avif`/`webp`、回退 `<img>`、显式宽高防 CLS、`sizes`、`loading` 与 `fetchpriority` 的语义化标签。
- `audit_img_markup`：静态审计 HTML `<img>` 标签中缺失 `alt`、缺失宽高、缺失 `srcset` 及加载属性配置问题。
- `estimate_payload_savings`：对比单一大图与响应式多格式分发的带宽与体积节省比例。

### 命令行用法

```bash
python -m src.responsive_img_set --list-tools
python -m src.responsive_img_set --tool compile_picture_html --args '{"base_path":"/img/banner","alt":"产品横幅","natural_width":1200,"natural_height":630}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
