# 19. 主题与外观 / Themes & Appearance

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/19-themes-appearance/`).

- **Official Category ID / 官方分类 ID**: `themes-appearance`
- **Live Plugins / 收录插件数**: `75` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (75)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`svg-loader-kit`](./svg-loader-kit/) | 零脚本纯 SVG 加载动画与减动效套件 / Zero-JS CSS/SVG Spinner & Pulse Kit | `cloud_mcp` | `MIT` | 生成零 JavaScript 的内联 SVG 旋转器、跳动圆点、进度环、律动条与脉冲加载动画组件，内置无障碍状态标签并严格遵循 pref |
| [`svg-pattern-forge`](./svg-pattern-forge/) | 无缝几何 SVG 底纹与网格工坊 / Seamless Geometric SVG Background Forge | `cloud_mcp` | `MIT` | 纯标准库生成可无缝平铺的点阵、网格、斜纹、人字纹、等距立方、菱形与波浪 SVG 底纹，附带 CSS data-URI 代码、透明度混合对 |
| [`svg-pattern-tile`](./svg-pattern-tile/) | 色盲友好斜纹网点填充纯 SVG 工坊 / Accessible Hatch & Pattern Fill SVG Lab | `cloud_mcp` | `MIT` | 生成可复用的 SVG <pattern> 填充定义（斜线、交叉网纹、圆点、横竖条纹、折线），结合色盲友好调色板用于无障碍图表与地图区域区 |
| [`svg-progress-ring`](./svg-progress-ring/) | 无障碍环形进度条与仪表盘纯 SVG 工坊 / Accessible Radial Gauge & Ring SVG Lab | `cloud_mcp` | `MIT` | 生成零 CDN 的无障碍纯 SVG 环形进度条、180 度半圆仪表盘与多层同心活动环组件，内置完整 ARIA progressbar/m |
| [`svg-qr-frame-kit`](./svg-qr-frame-kit/) | 品牌引导语二维码外框纯 SVG 模板套件 / Branded Call-to-Action QR Frame SVG Kit | `cloud_mcp` | `MIT` | 将二值二维码矩阵封装为带品牌引导语（如扫码访问）的零 CDN 纯 SVG 外框卡片，内置 4 模块静区校验、尺寸合法性检查与前景/背景对 |
| [`svg-sparkline-lab`](./svg-sparkline-lab/) | 内联迷你趋势图与面积线纯 SVG 工坊 / Inline Micro-Chart & Sparkline SVG Lab | `cloud_mcp` | `MIT` | 生成超轻量无障碍内联 SVG 迷你趋势图（折线、面积线、柱状、胜负条与目标参考带），自动标注极值与末值圆点、ARIA 描述、趋势统计与  |
| [`svg-sprite-pack`](./svg-sprite-pack/) | SVG 图标雪碧图与 Symbol 编译器 / SVG Icon Sprite Sheet & Symbol Compiler | `cloud_mcp` | `MIT` | 将多个独立 SVG 图标安全合并为单个 <svg><symbol> 雪碧图，支持 ID 前缀防冲突、viewBox 保留、current |
| [`svg-wave-divider`](./svg-wave-divider/) | 平滑页面波浪分割线与有机图形生成器 / Smooth SVG Section Wave & Blob Generator | `cloud_mcp` | `MIT` | 基于确定性三次贝塞尔曲线生成平滑 SVG 页面波浪分割线、多层渐变波浪过渡与有机流体图形，支持自定义品牌配色并导出零 CDN 的 CSS |
| [`syntax-theme-lab`](./syntax-theme-lab/) | 代码语法高亮配色工坊 / Code Syntax Highlighting Palette Studio | `cloud_mcp` | `MIT` | 生成与审计代码编辑器语法高亮主题（关键字、字符串、注释、函数、类型与 diff 差异），检测 WCAG 对比度与色盲可区分度，并导出 C |
| [`tailwind-v4-theme`](./tailwind-v4-theme/) | 设计令牌转 Tailwind 主题编译器 / Design Token to Tailwind CSS Theme Compiler | `cloud_mcp` | `MIT` | 将 W3C DTCG 格式 JSON 设计令牌（颜色、间距、圆角、阴影、排版）编译为 Tailwind v4 CSS @theme 区块 |
| [`terminal-theme-port`](./terminal-theme-port/) | 跨终端配色主题转换编译器 / Cross-Terminal Color Theme Porter | `local_bridge` | `MIT` | 支持 Base16、Windows Terminal JSON、Alacritty TOML、Ghostty、Kitty、WezTerm |
| [`theme-alias-lint`](./theme-alias-lint/) | 语义令牌到基础色板分层引用审计器 / Semantic-to-Primitive Token Layer Auditor | `cloud_mcp` | `MIT` | 审计三层设计令牌架构（基础层 primitive → 语义层 semantic → 组件层 component），识别跨层直引、硬编码字 |
| [`theme-css-minify`](./theme-css-minify/) | 零依赖 CSS 主题压缩与死规则清理器 / Zero-Dep CSS Theme Minifier & Dead-Rule Pruner | `cloud_mcp` | `MIT` | 零依赖压缩 CSS 主题样式表，自动移除注释与冗余空白、合并重复选择器、清理未使用的 :root 变量，并输出原始体积与 gzip 压缩 |
| [`theme-diff-report`](./theme-diff-report/) | 主题改版前后视觉令牌对比报告生成器 / Before/After Theme Visual Token Diff HTML | `cloud_mcp` | `MIT` | 对比主题改版前后的颜色令牌映射，计算 CIE Lab Delta-E 色差、明度与色相偏移以及 WCAG 对比度改善或退化，并生成零外链 |
| [`theme-hc-builder`](./theme-hc-builder/) | 高对比度与系统强制配色主题工坊 / Forced-Colors & High-Contrast Theme Forge | `cloud_mcp` | `MIT` | 将品牌色板编译为满足 WCAG AAA（>=7:1）的高对比度浅深双模主题，并生成 CSS forced-colors: active  |
| [`theme-mode-parity`](./theme-mode-parity/) | 明暗高对比三模令牌对齐与覆盖审计器 / Light/Dark/High-Contrast Token Parity QA | `cloud_mcp` | `MIT` | 对比浅色、深色与高对比度三套设计令牌映射的键名对齐、缺失覆盖与 WCAG AAA 对比度增益，支持自动合成高对比度方案并导出完整三模 C |
| [`theme-print-qa`](./theme-print-qa/) | 打印样式省墨与分页断行静态审计器 / Print-Mode Ink-Saving & Page-Break Auditor | `cloud_mcp` | `MIT` | 审计 CSS 打印样式表中的深色耗墨背景、缺失的 break-inside 与标题分页保护、过小打印字号、缺失的 @page 页边距以及 |
| [`theme-radius-qa`](./theme-radius-qa/) | CSS 圆角层级与嵌套曲率一致性审计器 / Border-Radius & Optical Corner Auditor | `cloud_mcp` | `MIT` | 对照设计令牌阶梯审计 CSS border-radius 声明，识别偏离规范的魔数圆角、混用单位与不当大圆角，并校验同心嵌套圆角公式（外 |
| [`theme-shadow-qa`](./theme-shadow-qa/) | 明暗主题投影可见度与边界对比审计器 / Dark/Light Elevation Contrast & Shadow QA | `cloud_mcp` | `MIT` | 审计明暗双主题下的 UI 卡片海拔层级配置，识别深色模式不可见的黑阴影、过弱的表面亮度差与过重投影透明度，并生成清晰的深色分层底色与描边 |
| [`theme-token-audit`](./theme-token-audit/) | 设计令牌与对比度审计 / Theme Token Audit | `cloud_mcp` | `MIT` | 设计令牌 JSON/CSS 审计工具，自动校验 WCAG AA/AAA 对比度组合、检测未引用/重复/硬编码色值，并生成保持色相的无障碍 |
| [`theme-token-docs`](./theme-token-docs/) | 设计令牌 JSON 转双语视觉文档生成器 / Design Token JSON to Bilingual Spec Docs | `cloud_mcp` | `MIT` | 将 W3C DTCG 设计令牌 JSON 树编译为分类清晰的双语 Markdown 规范与零 CDN HTML 视觉文档，内置色块、间距 |
| [`theme-token-graph`](./theme-token-graph/) | 设计令牌引用影响面与死令牌分析器 / Design Token Impact & Usage Graph Lab | `cloud_mcp` | `MIT` | 分析设计令牌别名引用图，计算修改任一基础令牌的直接与传递影响面（爆炸半径）、识别死令牌、最长引用链与循环引用，并导出 Mermaid 流 |
| [`type-rhythm-grid`](./type-rhythm-grid/) | 基线网格与垂直排版韵律计算器 / Baseline-Grid Vertical Rhythm Calculator | `cloud_mcp` | `MIT` | 将标题、正文与辅助文字的字号、行高与上下外边距严格对齐至 4px 或 8px 基线网格，审计偏离网格的偏差并导出 CSS 令牌与调试网格 |
| [`typo-layout-preset`](./typo-layout-preset/) | 排版与字阶预设工坊 / Typo Layout Preset | `cloud_mcp` | `MIT` | 排版与布局预设生成器，支持模块化字阶计算、零外链系统级中英文字体搭配、最佳行宽与行高优化、间距网格以及 CSS 导出。 |
| [`wcag-palette-mat`](./wcag-palette-mat/) | 全矩阵配色对比度与无障碍色卡 / Full-Matrix WCAG & APCA Contrast Grid | `cloud_mcp` | `MIT` | 为任意品牌调色板计算 N×N 全矩阵 WCAG 2.1 与 APCA 风格 Lc 对比度，筛选通过 AA/AAA 的配对，并导出零外链  |
