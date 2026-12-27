# 19. 主题与外观 / Themes & Appearance

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/19-themes-appearance/`).

- **Official Category ID**: `themes-appearance`
- **Live Plugins in This Batch**: `25` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (25)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`border-radius-sys`](./border-radius-sys/) | 嵌套圆角曲率与卡片几何系统套件 / Nested Border-Radius & Surface Geometry Kit | `cloud_mcp` | `MIT` | 计算同心嵌套圆角几何公式（r_inner = max(0, r_outer - padding)），生成从直角到胶囊风格的圆角比例尺，审 |
| [`brand-kit-export`](./brand-kit-export/) | 多格式品牌视觉规范与令牌打包器 / Multi-Format Brand Styleguide & Token Pack | `cloud_mcp` | `MIT` | 将包含配色、排版、圆角、阴影与间距的统一品牌规范一键编译为 CSS 变量、SCSS 变量、DTCG JSON 令牌以及零外链 HTML  |
| [`brand-logo-grid`](./brand-logo-grid/) | 品牌 Logo 安全边距与单色规范审计器 / Logo Clearspace, Aspect & Monochrome QA | `cloud_mcp` | `MIT` | 检测 SVG 品牌 Logo 的 viewBox 宽高比、安全边距（clearspace）几何规范、最小清晰显示尺寸与单色适配性，并生成 |
| [`brand-skin-builder`](./brand-skin-builder/) | 品牌配色皮肤编译器 / Brand Skin Builder | `cloud_mcp` | `MIT` | 品牌色到 UI 皮肤编译器，仅需 1–3 个种子色即可推导完整明暗语义色板，导出 CSS 变量、Tailwind JSON 配置与自包含 |
| [`chart-theme-forge`](./chart-theme-forge/) | 浅深双模数据图表主题样式工坊 / Light/Dark Data-Viz Theme & Axis Style Lab | `cloud_mcp` | `MIT` | 生成浅深双模协调的数据可视化图表主题（坐标轴、网格线、提示框、分类与连续色阶），附带 WCAG 对比度审计、CSS/JSON 导出与零外 |
| [`colorblind-sim-lab`](./colorblind-sim-lab/) | 色觉障碍模拟与配色无障碍工坊 / CVD Colorblindness & Palette Simulator | `cloud_mcp` | `MIT` | 使用 Vienot 线性 RGB 矩阵模拟红绿色盲、蓝黄色盲与全色盲，评估调色板两两 CIE Lab Delta-E 色差可区分度并给出 |
| [`css-anim-budget`](./css-anim-budget/) | CSS 动画合成层性能与掉帧审计器 / CSS Animation GPU-Compositor Perf Auditor | `cloud_mcp` | `MIT` | 审计 CSS @keyframes 与 transition 规则，检测引发布局重排的属性（top/left/width/height） |
| [`css-color-blind`](./css-color-blind/) | 样式表色觉友好配色组合静态审计器 / Stylesheet CVD-Safe Color Pair Auditor | `cloud_mcp` | `MIT` | 从 CSS 提取语义状态色（成功/警告/错误/提示），通过红/绿/蓝色盲矩阵模拟校验各色在色觉缺陷下的感知区分度，并给出图标辅助提示与色 |
| [`css-color-mix-gen`](./css-color-mix-gen/) | CSS color-mix() 与明暗色阶生成器 / CSS color-mix() & OKLCH Tint/Shade Forge | `cloud_mcp` | `MIT` | 基于现代 CSS color-mix(in oklch, ...) 生成悬停、按压、浅化与深化色阶令牌，自动附带静态 hex 回退值与  |
| [`css-color-scheme`](./css-color-scheme/) | CSS light-dark() 双模主题变量编译器 / CSS light-dark() & Dual-Theme Compiler | `cloud_mcp` | `MIT` | 将成对的浅色与深色设计令牌编译为现代 CSS light-dark() 双模变量声明，并自动生成 color-scheme 与传统媒体查 |
| [`css-container-qa`](./css-container-qa/) | CSS 容器查询与断点覆盖审计器 / CSS Container-Query & Breakpoint Auditor | `cloud_mcp` | `MIT` | 解析 CSS @container 与 @media 规则，检测缺失的 container-type 声明、断点重叠与空隙、矛盾的宽度范 |
| [`css-contrast-fix`](./css-contrast-fix/) | WCAG 颜色对比度自动微调修复器 / Automatic WCAG Color Contrast Auto-Tuner | `cloud_mcp` | `MIT` | 基于 OKLCH 亮度二分搜索，在保留品牌色相的前提下以最小感知色差微调前景色以满足 WCAG AA（4.5:1）或 AAA（7:1）对 |
| [`css-dark-audit`](./css-dark-audit/) | 深色模式硬编码白底与对比度审计器 / Dark-Mode Hardcoded-White & Contrast QA | `cloud_mcp` | `MIT` | 扫描 CSS 深色模式代码块中残留的纯白背景、纯黑文字或边框陷阱、缺失的 color-scheme 声明以及低对比度配色对，并生成可直接 |
| [`css-focus-ring`](./css-focus-ring/) | 无障碍键盘焦点环样式与对比度工坊 / Accessible Focus-Visible Ring Token Forge | `cloud_mcp` | `MIT` | 生成经浅色与深色背景双重 3:1 对比度校验的双层 outline + 光环 :focus-visible 焦点环 CSS 系统，支持自 |
| [`css-font-metric`](./css-font-metric/) | 回退字体度量对齐与零布局偏移计算器 / Fallback Font Metric-Override Calculator | `cloud_mcp` | `MIT` | 根据目标 Web 字体与本地回退字体的度量参数，精确计算 size-adjust、ascent-override、descent-ove |
| [`css-grid-areas`](./css-grid-areas/) | ASCII 布局草图转 CSS Grid 编译器 / ASCII Template-Areas to CSS Grid Compiler | `cloud_mcp` | `MIT` | 将可视化 ASCII 布局草图解析为合规的 CSS grid-template-areas 规则，校验矩形连通性、生成响应式断点样式并渲 |
| [`css-media-audit`](./css-media-audit/) | CSS 偏好媒体查询完整性静态审计器 / Reduced-Motion, Contrast & Dark Media QA | `cloud_mcp` | `MIT` | 静态审计 CSS 样式表对 prefers-color-scheme、prefers-reduced-motion、prefers-co |
| [`css-reset-audit`](./css-reset-audit/) | 现代 CSS 重置与级联层规范审计器 / Modern CSS Reset & Cascade Layer Auditor | `cloud_mcp` | `MIT` | 审计 CSS 样式表中的 @layer 级联层顺序、box-sizing 与 reduced-motion 重置、未分层覆盖与默认样式泄 |
| [`css-shadow-lab`](./css-shadow-lab/) | 多层自然投影与阴影体系工坊 / Layered Elevation & Smooth Shadow Generator | `cloud_mcp` | `MIT` | 生成平滑自然的多层 CSS box-shadow 与 drop-shadow 层级阴影体系（e1–e6），适配浅色与深色表面，支持光源方 |
| [`css-token-export`](./css-token-export/) | 跨平台主题令牌多端编译器 / Multi-Platform Theme Exporter CSS/Swift/XML | `cloud_mcp` | `MIT` | 将语义化 JSON 颜色、排版与间距主题令牌一键编译为 CSS 自定义属性、SwiftUI Color 扩展、Android color |
| [`css-type-contrast`](./css-type-contrast/) | 字重字号与排版对比度阶梯审计器 / Typography Weight & Size Contrast QA | `cloud_mcp` | `MIT` | 审计排版角色与 CSS 字体规则的 WCAG AA/AAA 对比度、正文最小字号、小字号细字重可读性风险以及行高舒适度，并生成排版可读性 |
| [`css-unit-auditor`](./css-unit-auditor/) | CSS 像素与相对单位一致性静态审计器 / px vs rem/em/dvh CSS Unit Consistency QA | `cloud_mcp` | `MIT` | 审计 CSS 样式表中的硬编码 px 字号、100vh 移动端视口陷阱、固定单位行高以及混用间距单位问题，并提供安全的 px 转 rem |
| [`css-var-fallback`](./css-var-fallback/) | CSS 变量循环引用与兜底值静态审计器 / CSS Custom Property Cycle & Fallback QA | `cloud_mcp` | `MIT` | 构建 CSS var(--token, fallback) 依赖图，静态检测循环引用、未定义变量与缺失的安全兜底值，支持链路解析及自动补 |
| [`css-var-migrator`](./css-var-migrator/) | CSS 设计变量迁移与精简器 / CSS Design Token & Variable Refactorer | `cloud_mcp` | `MIT` | 扫描 CSS 中的硬编码 hex/rgb/px 字面量并映射到语义化 var(--...) 设计令牌，识别未使用与重复覆盖的自定义属性， |
| [`dark-elev-tokens`](./dark-elev-tokens/) | 深浅表面层级与毛玻璃令牌工坊 / Material/Apple Surface Elevation Token Lab | `cloud_mcp` | `MIT` | 生成浅色、深色与高对比度模式下的 0–5 级色调表面层级令牌、发丝边框以及带优雅降级的毛玻璃 backdrop-blur 样式。 |
