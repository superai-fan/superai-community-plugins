# 19. 主题与外观 / Themes & Appearance

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/19-themes-appearance/`).

- **Official Category ID**: `themes-appearance`
- **Live Plugins in This Category**: `50` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (50)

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
| [`dark-img-filter`](./dark-img-filter/) | 深色模式图片与图表适配滤镜助手 / Dark-Mode Media, Diagram & Invert CSS Helper | `cloud_mcp` | `MIT` | 为深色模式下的照片、插画、线框图、图表与徽标生成自适应 brightness/contrast/invert/hue-rotate CS |
| [`dark-mode-mapper`](./dark-mode-mapper/) | 浅色转深色与层级表面映射器 / Light-to-Dark Palette Elevation Mapper | `cloud_mcp` | `MIT` | 将浅色界面配色映射为多层深色表面（bg-0 至 bg-4），保留语义色相并自动强制满足 WCAG AA/AAA 文本与边框对比度，导出  |
| [`density-scale-kit`](./density-scale-kit/) | 界面紧凑舒适宽松密度令牌套件 / UI Compact/Cozy/Spacious Density Token Kit | `cloud_mcp` | `MIT` | 跨紧凑、舒适、宽松与触控四种界面密度模式生成协调的控件高度、内边距、间距、字号、图标尺寸与表格行高令牌，并校验 WCAG 点击热区达标情 |
| [`design-scale-lint`](./design-scale-lint/) | 字阶圆角与层级体系一致性审计器 / Typography, Radius & Elevation Scale QA | `cloud_mcp` | `MIT` | 审计设计系统令牌 JSON 中的字阶、间距、圆角与海拔层级单调性，识别近重复冗余值、命名风格漂移、混用单位与缺失语义别名，并生成标准化建 |
| [`eyecare-warm-theme`](./eyecare-warm-theme/) | 护眼暖纸低蓝光主题 / EyeCare Warm Theme | `cloud_mcp` | `MIT` | 护眼暖纸低蓝光主题预设生成器，提供蓝光衰减评分、琥珀与羊皮纸色阶计算、CSS 变量导出及阅读舒适度对比。 |
| [`favicon-manifest`](./favicon-manifest/) | 网站图标与多端主题色清单审计器 / Favicon, Meta-Theme & App-Icon Spec Auditor | `cloud_mcp` | `MIT` | 审计 HTML <head> 中的 favicon、apple-touch-icon、manifest 与浅深色 meta theme- |
| [`figma-token-diff`](./figma-token-diff/) | 设计令牌版本差异与迁移映射器 / Design Token Version Diff & Migration Mapper | `cloud_mcp` | `MIT` | 比对 v1 与 v2 W3C DTCG 设计令牌树，识别新增、移除、重命名、值变更与类型变更，估算 SemVer 影响等级并生成 CSS |
| [`fluid-type-clamp`](./fluid-type-clamp/) | 流式响应 clamp() 字阶与行高编译器 / Fluid CSS clamp() Typography Scale Builder | `cloud_mcp` | `MIT` | 根据最小与最大视口精确计算线性 CSS clamp(min, intercept + slope*vw, max) 流式字号表达式，校验 |
| [`font-pair-advisor`](./font-pair-advisor/) | 字体搭配与阅读节奏顾问 / Typography Scale & Font Pairing Advisor | `cloud_mcp` | `MIT` | 按风格推荐中英文双语字体栈，生成模块化字阶（小三度、纯四度、黄金比例等），评估行高与每行字符数（CPL）阅读节奏，并导出 CSS 变量令 |
| [`gradient-mesh-svg`](./gradient-mesh-svg/) | OKLCH 平滑渐变与 SVG 网格背景工坊 / Perceptual OKLCH Gradient & SVG Mesh Studio | `cloud_mcp` | `MIT` | 生成无色带的多阶 OKLCH 感知平滑渐变与 sRGB 回退色标、柔和径向网格 SVG 壁纸，并提供前景文字的 WCAG 对比度与遮罩层 |
| [`icon-grid-auditor`](./icon-grid-auditor/) | SVG 图标网格与描边一致性审计器 / SVG Icon Grid & Stroke Consistency Auditor | `cloud_mcp` | `MIT` | 基于纯标准库 XML 解析审计 SVG 图标的 viewBox 网格对齐、描边粗细与端点一致性、路径复杂度、硬编码颜色与 current |
| [`icon-svg-cleanup`](./icon-svg-cleanup/) | 零依赖 SVG 冗余属性清理与瘦身器 / Zero-Dep SVG Path & Attribute Sanitizer | `cloud_mcp` | `MIT` | 基于纯标准库 XML 解析清洗并瘦身 SVG 图标，移除编辑器元数据、空 <g> 分组、冗余默认属性与不安全标签，压缩路径小数位并校验  |
| [`midnight-oled-theme`](./midnight-oled-theme/) | 午夜真黑 OLED 主题 / Midnight OLED Theme | `cloud_mcp` | `MIT` | 午夜真黑 OLED 主题包，内置零眩光层级灰阶、五种荧光强调色变体、暗像素比例与省电估算模型，并支持 CSS/JSON 导出。 |
| [`mono-minimal-theme`](./mono-minimal-theme/) | 极简黑白主题包 / Mono Minimal Theme | `cloud_mcp` | `MIT` | 高对比度极简黑白设计令牌主题包，离线生成 CSS 变量、JSON 令牌、WCAG 对比度报告与无外部依赖的明暗双色 HTML 预览。 |
| [`motion-curve-studio`](./motion-curve-studio/) | UI 动效弹簧与贝塞尔曲线工坊 / UI Motion & Spring Easing Studio | `cloud_mcp` | `MIT` | 精确求解三次贝塞尔曲线与阻尼弹簧物理方程（稳定时间、过冲百分比、阻尼比），并生成 CSS linear(...)、@keyframes  |
| [`oklch-palette-forge`](./oklch-palette-forge/) | OKLCH 感知均匀色阶工坊 / OKLCH Perceptual Palette & Scale Forge | `cloud_mcp` | `MIT` | 支持 sRGB、线性 RGB、Oklab 与 OKLCH 精确互转与色域映射，生成 11 阶（50–950）感知均匀色阶，审计 WCAG |
| [`palette-export-tv`](./palette-export-tv/) | 配色方案多格式编译器与语义映射器 / Color Palette Exporter CSS/JSON/ASE-Text | `cloud_mcp` | `MIT` | 将扁平或嵌套的十六进制配色方案一键编译为 CSS 变量、SCSS 映射、DTCG JSON 令牌、Tailwind 风格配置、ASE 文 |
| [`palettes-harmony`](./palettes-harmony/) | 色轮和谐配色与强调色搭配工坊 / Color Wheel Harmony & Accent Pair Studio | `cloud_mcp` | `MIT` | 在 OKLCH 或 HSL 色彩空间生成互补、分裂互补、三色、四色、类似色与单色和谐配色方案，自动分配背景/强调色语义角色并校验 WCA |
| [`print-css-studio`](./print-css-studio/) | 打印与 PDF 导出样式编译器 / Print & PDF Stylesheet Compiler | `cloud_mcp` | `MIT` | 生成干净的 @media print 与 @page 打印导出样式表（支持 A4/Letter/演示稿、页眉页脚、孤行寡行控制、表格分页 |
| [`svg-avatar-monog`](./svg-avatar-monog/) | 无障碍姓名首字母与双语徽标头像工坊 / Accessible Initials & Monogram SVG Forge | `cloud_mcp` | `MIT` | 按姓名确定性哈希配色生成圆形、超椭圆与圆角方形 SVG 首字母头像，原生支持拉丁文与中文姓名缩写提取，并自动确保 WCAG AA 前景文 |
| [`svg-badge-forge`](./svg-badge-forge/) | 开源状态徽章纯 SVG 生成工坊 / Shield-Style Status Badge SVG Generator | `cloud_mcp` | `MIT` | 生成 flat、flat-square 与 plastic 风格的独立纯 SVG 状态徽章，支持中英文双语宽度估算、自动 WCAG 对比 |
| [`svg-chart-legend`](./svg-chart-legend/) | 无障碍图表图例与色块组件纯 SVG 套件 / Accessible Chart Legend & Swatch SVG Kit | `cloud_mcp` | `MIT` | 生成横向、纵向与自动折行的零 CDN 纯 SVG 及 HTML 图表图例组件，将色盲友好调色板与几何形状标记（圆/方/三角/菱形/虚线） |
| [`svg-color-recolor`](./svg-color-recolor/) | 多主题 SVG 配色批量映射与重着色器 / Multi-Theme SVG Palette Swapper & Linter | `cloud_mcp` | `MIT` | 安全解析 XML SVG 矢量资源并提取色值，支持通过映射表批量重着色、一键生成浅色/深色/单色/品牌四套主题变体，以及审计硬编码颜色以 |
| [`svg-divider-pack`](./svg-divider-pack/) | 几何页面分割线纯 SVG 套装生成器 / Geometric Section Divider SVG Pack | `cloud_mcp` | `MIT` | 生成确定性几何页面分割线纯 SVG 套装（锯齿、扇贝弧、括号、V 形折角、对角斜切、阶梯），支持翻转与自定义配色，并导出零 CDN 的  |
| [`svg-icon-preview`](./svg-icon-preview/) | 图标库零脚本预览目录页生成器 / Icon Library Zero-JS Contact Sheet HTML | `cloud_mcp` | `MIT` | 将 SVG 图标库编译为零外链、零脚本的 HTML 预览目录页，同步展示浅深色背景效果、viewBox 尺寸、字节大小、图元数量与描边摘 |
