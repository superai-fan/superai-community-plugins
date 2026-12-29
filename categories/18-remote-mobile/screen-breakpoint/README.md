# screen-breakpoint

**Mobile Device Viewport & Safe-Area Catalog / 移动设备视口安全区与像素比目录器**

Pure Python 3.12 stdlib plugin that provides a built-in catalog of phone, compact phone, tablet, and foldable viewports with safe-area insets and DPR values, classifies breakpoints, computes `@1x`/`@2x`/`@3x` asset pixel matrices and bitmap memory costs, and generates responsive CSS `@media` queries with `env(safe-area-inset-*)`.

纯 Python 3.12 标准库插件：内置主流手机、小屏机、平板及折叠屏视口与安全区参数目录，支持断点分类、多倍图 `@1x`/`@2x`/`@3x` 像素尺寸与内存估算，并生成含安全区变量的响应式 CSS 媒体查询代码。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `list_device_viewports` | Filter built-in phone/tablet/foldable viewport specs with DPR and safe-area insets. / 按设备形态或最小宽度筛选内置手机、平板与折叠屏视口规格。 |
| `classify_viewport_breakpoint` | Classify an arbitrary viewport width/height into breakpoint tier, orientation, and usable safe area. / 将任意宽高归类到断点层级、屏幕方向并计算安全区可用尺寸。 |
| `compute_dpr_asset_matrix` | Compute `@1x`/`@2x`/`@3x`/`@4x` asset pixel sizes and decoded RGBA bitmap memory footprint. / 计算逻辑尺寸对应的各倍率切图像素大小及解码 RGBA 内存开销。 |
| `generate_css_media_queries` | Emit copy-ready responsive CSS breakpoints and safe-area inset utility rules. / 生成可直接复用的响应式 CSS 断点与安全区留白样式代码。 |

## CLI Usage / 命令行用法

```bash
python -m src.screen_breakpoint --list-tools

python -m src.screen_breakpoint --tool compute_dpr_asset_matrix --args '{"logical_width":120,"logical_height":80}'
```

## Testing / 测试

```bash
python -m pytest -q
```
