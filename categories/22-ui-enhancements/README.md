# 22. UI 增强 / UI Enhancements

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/22-ui-enhancements/`).

- **Official Category ID**: `ui-enhancements`
- **Live Plugins in This Category**: `50` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (50)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`a11y-html-auditor`](./a11y-html-auditor/) | HTML 无障碍静态审计器 / HTML Accessibility Auditor | `cloud_mcp` | `MIT` | 基于标准库 html.parser 的静态 HTML 无障碍审计器，检查标题层级、alt/label/lang、ARIA 属性、重复 I |
| [`aria-btn-link-qa`](./aria-btn-link-qa/) | 按钮与链接语义误用静态无障碍审计器 / Button vs Link Semantics & Clickable QA | `cloud_mcp` | `MIT` | 使用标准库 html.parser 审计 HTML 按钮与链接语义，识别 href='#' 伪按钮、可点击 div/span、嵌套交互控 |
| [`aria-dialog-lint`](./aria-dialog-lint/) | 弹窗抽屉与下拉框 ARIA 模式审计器 / Modal, Drawer & Combobox ARIA Pattern Auditor | `cloud_mcp` | `MIT` | 基于标准库 html.parser 静态审计 HTML 片段，依据 WAI-ARIA APG 规范校验弹窗、抽屉、标签页、手风琴与组合下 |
| [`aria-form-errors`](./aria-form-errors/) | 表单错误汇总区与字段无障碍关联审计器 / Accessible Form Error-Summary & Field QA | `cloud_mcp` | `MIT` | 基于标准库 html.parser 静态审计 HTML 表单的 aria-invalid、aria-describedby 关联完整性、 |
| [`aria-img-svg-qa`](./aria-img-svg-qa/) | 装饰与信息性图片 SVG 无障碍属性审计器 / Decorative vs Informative Img/SVG A11y | `cloud_mcp` | `MIT` | 使用标准库 html.parser 审计 HTML img 与内联 SVG 元素，校验装饰性与信息性标注规范（alt 文本、aria-h |
| [`aria-list-grid-qa`](./aria-list-grid-qa/) | 列表树形流与网格角色无障碍审计器 / List, Tree, Feed & Grid ARIA Auditor | `cloud_mcp` | `MIT` | 使用标准库 html.parser 审计 HTML 列表、树形、信息流与网格组件，校验父子 ARIA 角色归属、aria-level/p |
| [`aria-live-linter`](./aria-live-linter/) | 动态状态区与 ARIA Live-Region 审计器 / Dynamic Status, Alert & Live-Region QA | `cloud_mcp` | `MIT` | 基于标准库 html.parser 静态审计 HTML 中的动态状态区、告警与日志区域，检查 aria-live、aria-atomic |
| [`aria-menu-linter`](./aria-menu-linter/) | 下拉菜单与组合框键盘无障碍审计器 / Dropdown Menu, Menubar & Combobox QA | `cloud_mcp` | `MIT` | 使用标准库 html.parser 审计 HTML 下拉菜单、菜单栏与组合框组件，检查 menu/menuitem 角色层级、aria- |
| [`aria-nav-landmark`](./aria-nav-landmark/) | 页面主导航与语义地标唯一性审计器 / Header/Nav/Main/Aside/Footer Landmark QA | `cloud_mcp` | `MIT` | 使用标准库 html.parser 审计 HTML5 语义地标（header/nav/main/aside/footer），校验 mai |
| [`aria-progress-qa`](./aria-progress-qa/) | 进度条仪表与滑块无障碍 ARIA 审计器 / Progressbar, Meter & Slider ARIA Auditor | `cloud_mcp` | `MIT` | 使用标准库 html.parser 审计 HTML 进度条、仪表与滑块控件，校验 aria-valuenow/min/max 数值边界、 |
| [`aria-table-audit`](./aria-table-audit/) | HTML 数据表格排序与无障碍 ARIA 审计器 / HTML Data Grid & Sortable Table ARIA QA | `cloud_mcp` | `MIT` | 基于标准库 html.parser 静态审计 HTML 数据表与排序表格的标题、作用域、aria-sort 按钮、单元格 headers |
| [`aria-tabs-linter`](./aria-tabs-linter/) | 选项卡手风琴与折叠面板 ARIA 审计器 / Tabs, Accordion & Disclosure ARIA Auditor | `cloud_mcp` | `MIT` | 基于标准库 html.parser 审计 HTML 选项卡、手风琴与折叠面板组件，检查 tablist/tab/tabpanel 角色、 |
| [`aria-toast-spec`](./aria-toast-spec/) | 轻提示与横幅无障碍定时与聚焦规范审计器 / Toast, Snackbar & Banner A11y Spec Lab | `cloud_mcp` | `MIT` | 审计轻提示（Toast/Snackbar）与横幅通知规格，校验 WCAG 2.2.1 自动关闭时长（>=5s）、悬停/聚焦暂停、poli |
| [`breadcrumb-jsonld`](./breadcrumb-jsonld/) | 面包屑导航 JSON-LD 与无障碍 HTML 构建器 / SEO BreadcrumbList JSON-LD & HTML Builder | `cloud_mcp` | `MIT` | 将路由层级编译为同步的无障碍 ARIA 面包屑 HTML 与合法的 BreadcrumbList JSON-LD 结构化数据，支持从路径 |
| [`breadcrumb-nav-qa`](./breadcrumb-nav-qa/) | 站点导航树与面包屑层级审计器 / Site Navigation Tree & Breadcrumb Auditor | `cloud_mcp` | `MIT` | 审计站点层级导航树的深度上限、孤儿路由、重复路径与循环父子引用，自动解析面包屑轨迹并生成符合无障碍规范的零 CDN HTML 面包屑组件 |
| [`card-layout-sim`](./card-layout-sim/) | 瀑布流与等高卡片网格布局求解器 / Masonry vs Equal-Height Card Grid Solver | `cloud_mcp` | `MIT` | 针对不等高卡片集合仿真对比瀑布流（最短列）与等高网格行布局，量化留白占比、首屏可见数与列平衡度，并输出零 CDN 并排 SVG 预览。 |
| [`chart-a11y-advisor`](./chart-a11y-advisor/) | 数据可视化无障碍与替代文本顾问 / Accessible Data Visualization Advisor | `cloud_mcp` | `MIT` | 审计图表配置中的纯颜色编码、对比度不足与标签拥挤问题，自动生成中英双语读屏替代文本（alt-text）与零 CDN 的语义化 HTML  |
| [`chart-color-audit`](./chart-color-audit/) | 多序列图表配色区分度与图例审计器 / Multi-Series Chart Palette & Legend Auditor | `cloud_mcp` | `MIT` | 审计分类、顺序及发散型图表配色的相邻区分度、色觉障碍模拟可分性、亮度单调性与图例清晰度，提供冗余形状标记与零 CDN SVG 预览。 |
| [`cmd-menu-fuzzy`](./cmd-menu-fuzzy/) | 加权模糊搜索与命令面板排序引擎 / Weighted Fuzzy Search & Command Ranker | `cloud_mcp` | `MIT` | 实现加权子序列模糊搜索与命令面板排序引擎，支持驼峰/词边界/前缀加分、使用频率衰减、安全高亮片段输出与按分类分组。 |
| [`cmd-palette-engine`](./cmd-palette-engine/) | 命令面板与快捷键引擎 / Command Palette Engine | `cloud_mcp` | `MIT` | 快捷键与命令面板注册引擎，支持模糊子序列评分、键位冲突检测、分类分组、MRU 权重加成以及 JSON/HTML 面板导出。 |
| [`code-card-beautify`](./code-card-beautify/) | 代码分享卡片美化器 / Code Card Beautifier | `cloud_mcp` | `MIT` | 代码片段分享卡片生成器，输出独立 SVG 与自包含 HTML 卡片，支持 macOS/极简窗口边框、行号、轻量关键字着色与多套主题。 |
| [`color-token-lint`](./color-token-lint/) | 硬编码颜色与主题泄漏静态审计器 / Hardcoded Color & Theme-Leak HTML/CSS Linter | `cloud_mcp` | `MIT` | 静态扫描 CSS/HTML 中非令牌定义区的硬编码 hex、rgb()、hsl() 及命名色值，匹配最近似设计令牌，评估主题迁移就绪度并 |
| [`copy-trunc-linter`](./copy-trunc-linter/) | 界面文案截断省略与换行溢出质检器 / UI Label Truncation, Ellipsis & Wrapping QA | `cloud_mcp` | `MIT` | 综合中英文与全角字符视觉宽度估算渲染像素，检测按钮/导航栏截断省略与多行溢出风险，提供精简改写建议与防溢出 CSS 规则。 |
| [`css-layout-lint`](./css-layout-lint/) | CSS 权重层级 Z-Index 与溢出审计器 / CSS Specificity, Z-Index & Overflow Linter | `cloud_mcp` | `MIT` | 静态审计 CSS 样式表中的选择器权重过高、z-index 异常魔数、!important 滥用、重复规则与 100vw 横向溢出风险， |
| [`design-grid-calc`](./design-grid-calc/) | 响应式栅格与间距节奏计算器 / Responsive Grid & Spacing Rhythm Calculator | `cloud_mcp` | `MIT` | 计算 4/8/12/16 列响应式栅格矩阵、精确 CSS 流体 clamp() 令牌、4px/8px 间距节奏阶梯与吸附检查，并输出 C |
| [`dialog-focus-map`](./dialog-focus-map/) | 页面地标与标题大纲结构可视化器 / ARIA Landmark & Heading Outline Visualizer | `cloud_mcp` | `MIT` | 基于标准库 html.parser 解析 HTML 页面地标与标题层级大纲树，检查跳级标题、重复未命名地标与孤儿区块，并导出 Merma |
| [`empty-state-kit`](./empty-state-kit/) | 界面空态报错与加载文案套件 / UI Empty, Error & Loading State Copy Kit | `cloud_mcp` | `MIT` | 生成空态、404、离线、无权限、限流、可重试错误及加载状态的中英双语界面文案，审计文案语气与可用性缺陷，并渲染零 CDN 的 HTML  |
| [`focus-order-audit`](./focus-order-audit/) | DOM 焦点顺序与键盘导航陷阱审计器 / DOM Tab-Order & Keyboard Focus Trap Auditor | `cloud_mcp` | `MIT` | 基于标准库 html.parser 重建浏览器真实 Tab 焦点顺序，审计正数 tabindex、可点击非按钮元素、跳转链接缺失与 ar |
| [`form-flow-metrics`](./form-flow-metrics/) | 表单摩擦力字段负荷与流失风险审计器 / Form Friction, Field Count & Abandonment Auditor | `cloud_mcp` | `MIT` | 评估表单 Schema 的认知负荷、必填比例、完成耗时与流失风险，自动推荐更佳语义输入控件、分组策略并对比优化前后方案差异。 |
| [`form-schema-ui`](./form-schema-ui/) | JSON Schema 无障碍表单生成器 / JSON Schema to Accessible Form Builder | `cloud_mcp` | `MIT` | 将 JSON Schema 转换为语义化 WCAG 无障碍 HTML5 表单，提供严格的字段级校验与中英双语错误提示，并支持表单可访问性 |
| [`grid-breakpoint-qa`](./grid-breakpoint-qa/) | 响应式断点溢出与 320px 重排审计器 / Responsive Layout Overflow & Reflow QA | `cloud_mcp` | `MIT` | 检测声明式 CSS 与组件宽度规格在 320px 至 1920px 视口下的横向滚动溢出风险、固定宽度陷阱及 WCAG 1.4.10 重 |
| [`html-clean-print`](./html-clean-print/) | 网页正文 HTML 转清爽阅读打印版编译器 / Article HTML to Clean Print-Reader View | `cloud_mcp` | `MIT` | 使用纯标准库 html.parser 清洗冗杂网页 HTML，剔除脚本、导航、侧栏与内联样式干扰，封装为零外部 CDN 的清爽阅读与打印 |
| [`html-clean-table`](./html-clean-table/) | HTML 表格结构清洗与无障碍自动修复器 / HTML Table Normalizer & Accessibility Fixer | `cloud_mcp` | `MIT` | 使用标准库 html.parser 清洗并自动修复 HTML 表格，剔除过时排版属性，补全 caption、thead/tbody、sc |
| [`html-meta-seo-qa`](./html-meta-seo-qa/) | HTML 头部元标签与社交分享卡片审计器 / HTML Head Meta, OpenGraph & Card Linter | `cloud_mcp` | `MIT` | 使用标准库 html.parser 解析 HTML head 标签，审计标题与描述长度、视口、规范链接、OpenGraph 与社交卡片元 |
| [`html-outline-toc`](./html-outline-toc/) | HTML 标题大纲提取与跳过导航注入器 / HTML Heading Tree & Skip-Link Injector | `cloud_mcp` | `MIT` | 使用标准库 html.parser 提取 HTML 嵌套标题大纲，检测跳级与缺失 H1 问题，自动生成无障碍目录导航（nav TOC）并 |
| [`html-table-export`](./html-table-export/) | HTML 表格提取转 CSV/JSON/Markdown 转换器 / HTML Table Extractor to CSV/JSON/Markdown | `cloud_mcp` | `MIT` | 使用纯标准库 html.parser 解析提取 HTML 表格，精确展开 colspan 与 rowspan 合并单元格，并无损导出为结 |
| [`input-mask-format`](./input-mask-format/) | 本地化输入掩码与格式校验模式工坊 / Localized Input Mask & Validation Pattern Lab | `cloud_mcp` | `MIT` | 将声明式输入掩码编译为正则、inputmode 与双语无障碍提示文案，支持日期、邮编、授权密钥等格式化校验以及多币种本地化金额排版。 |
| [`json-tree-inspector`](./json-tree-inspector/) | 结构化数据树与路径检视器 / Interactive JSON/YAML Schema Tree Inspector | `cloud_mcp` | `MIT` | 纯标准库实现 JSON/YAML 结构化数据模式与基数推断、JSONPath 路径查询、结构差异对比，并导出零外部依赖的自包含 HTML |
| [`kbd-shortcut-audit`](./kbd-shortcut-audit/) | 键盘快捷键与组合键冲突审计器 / Keyboard Shortcut & Chord Conflict Auditor | `cloud_mcp` | `MIT` | 规范化跨操作系统快捷键与多段组合键，检测精确冲突、前缀遮蔽、系统与浏览器保留键冲突，支持 Mac 与 Win/Linux 互转及 Mar |
| [`kpi-card-composer`](./kpi-card-composer/) | 高管 KPI 指标卡片与趋势迷你图工坊 / Executive KPI Metric Card SVG/HTML Studio | `cloud_mcp` | `MIT` | 生成零 CDN 的无障碍 KPI 指标卡片与响应式仪表盘，内置内联 SVG 迷你趋势图、极性感知涨跌标签、目标达成进度条及浅深双模主题。 |
| [`layout-cls-audit`](./layout-cls-audit/) | 静态 HTML 布局偏移 CLS 风险审计器 / Static HTML Cumulative Layout Shift QA | `cloud_mcp` | `MIT` | 使用标准库 html.parser 扫描静态 HTML，识别缺少显式宽高的 img/video/iframe 元素、未预留高度的动态插槽 |
| [`loading-ux-advisor`](./loading-ux-advisor/) | 感知延迟阈值与加载反馈模式顾问 / Perceived-Latency & Progress UX Pattern Lab | `cloud_mcp` | `MIT` | 基于 100ms/1s/10s 感知延迟阈值将耗时分布映射到最佳加载反馈模式，审计闪烁与无障碍配置，并生成分阶段中英双语进度文案。 |
| [`md-math-diagram-ui`](./md-math-diagram-ui/) | Markdown 公式与图表预览器 / Markdown Math & Diagram Preview UI | `cloud_mcp` | `MIT` | Markdown 预处理与预览卡片构建器，识别行内/块级公式、代码围栏与 Mermaid 图表块，校验定界符配对并输出零外部依赖 HTM |
| [`microcopy-i18n-qa`](./microcopy-i18n-qa/) | 界面多语言文案键对齐与膨胀率审计器 / UI i18n Key Parity & Expansion QA Auditor | `cloud_mcp` | `MIT` | 比对嵌套多语言 JSON 资源树，检测缺失/孤儿键、占位符与内联标签不一致、复数规则缺口以及英文到中/德/日文等语言的界面膨胀截断风险。 |
| [`modal-copy-linter`](./modal-copy-linter/) | 高危操作确认弹窗文案与防误触质检器 / Destructive Action Dialog & Confirmation QA | `cloud_mcp` | `MIT` | 审计高危操作确认弹窗中的模糊按钮文案、缺失后果说明、双重否定与默认聚焦风险，自动生成安全的双语确认文案与零 CDN HTML 预览。 |
| [`nav-ia-card-sort`](./nav-ia-card-sort/) | 信息架构与卡片分类聚类分析工坊 / Information Architecture & Card-Sort Lab | `cloud_mcp` | `MIT` | 基于用户卡片分类测试结果计算两两相似度矩阵，执行层次聚类与树状图切分，推荐导航分组名称并导出零 CDN SVG 热力图。 |
| [`palette-wcag-html`](./palette-wcag-html/) | 零脚本交互式配色规范色卡生成器 / Interactive Zero-JS Color Swatch Spec Sheet | `cloud_mcp` | `MIT` | 将品牌色与语义色配置编译为支持打印的零脚本、零 CDN HTML 配色规范色卡，精确转换 hex/rgb/hsl/oklch 并标注 W |
| [`responsive-img-set`](./responsive-img-set/) | 响应式 srcset 与多分辨率图片标签编译器 / Responsive srcset & Picture Tag Compiler | `cloud_mcp` | `MIT` | 按体积预算计算响应式图片宽度阶梯，编译带宽高比 CLS 保护的 <picture>/srcset 标签，审计现有 img 标记并估算流量 |
| [`skeleton-svg-gen`](./skeleton-svg-gen/) | 零脚本 SVG 骨架屏占位符工坊 / Zero-JS Animated SVG Skeleton Loader Forge | `cloud_mcp` | `MIT` | 生成零 JavaScript 的 SVG 流光骨架屏占位符（卡片、表格、信息流、个人主页与文章），默认兼容 prefers-reduce |
| [`split-diff-viewer`](./split-diff-viewer/) | 双栏分屏 Diff 对比视图 / Side-by-Side Split Diff Viewer | `cloud_mcp` | `MIT` | 双栏分屏 HTML 差异对比视图生成器，支持行内字符级高亮、上下文折叠、行号槽、深浅主题变量与纯内联 CSS。 |
