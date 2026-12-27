# 09. 浏览器与网页 / Browser & Web

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/09-browser-web/`).

- **Official Category ID**: `browser-web`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`bookmark-smart-dedup`](./bookmark-smart-dedup/) | 书签智能去重与分类 / Bookmark Smart Dedup | `local_bridge` | `MIT` | 支持 Netscape HTML 与 JSON 格式的书签解析器，具备 URL 规范化（剥离追踪参数）、重复项合并、按域名自动分类及多格 |
| [`cookie-samesite-lab`](./cookie-samesite-lab/) | Cookie 与 SameSite 安全实验室 / Cookie & SameSite Lab | `cloud_mcp` | `MIT` | 离线 HTTP Set-Cookie 解析与安全审计插件，支持 __Host-/__Secure- 前缀校验、SameSite 跨站发送 |
| [`csp-report-triage`](./csp-report-triage/) | CSP 违规报告分诊器 / CSP Violation Report Triage | `cloud_mcp` | `MIT` | 离线 CSP 违规报告聚合与调优插件，兼容旧版与 Reporting API 格式，按指令与来源聚类、剔除扩展噪音并生成收紧策略差异。 |
| [`css-anim-perf-qa`](./css-anim-perf-qa/) | CSS 动画与合成性能审计器 / CSS Animation Perf Auditor | `cloud_mcp` | `MIT` | 离线 CSS 动画与过渡性能审计插件，识别触发布局重排的属性、transition:all、过长动画及缺失 prefers-reduce |
| [`css-aspect-ratio`](./css-aspect-ratio/) | CSS 宽高比与 CLS 风险审计器 / CSS Aspect-Ratio & CLS Auditor | `cloud_mcp` | `MIT` | 离线审计 HTML 媒体元素与 CSS aspect-ratio 规则，识别缺失固有尺寸、CLS 布局偏移风险与异常比例并生成占位修复方 |
| [`css-cascade-audit`](./css-cascade-audit/) | CSS 层叠与权重债务审计器 / CSS Cascade Debt Auditor | `cloud_mcp` | `MIT` | 离线 CSS 层叠与权重债务审计插件，分析 @layer 声明顺序、!important 滥用、ID 选择器权重、HTML 内联样式并输 |
| [`css-clamp-scale`](./css-clamp-scale/) | CSS 流体 Clamp 字号缩放生成器 / CSS Fluid Clamp Scale Generator | `cloud_mcp` | `MIT` | 离线 CSS clamp() 流体排版与间距缩放生成插件，计算线性视口斜率、模块化比例尺、WCAG 缩放安全校验与自定义属性输出。 |
| [`css-color-tokens`](./css-color-tokens/) | CSS 颜色令牌收敛器 / CSS Color Tokens Consolidator | `cloud_mcp` | `MIT` | 离线提取 CSS 中的硬编码 hex/rgb/hsl 颜色值，聚类近似色值，生成 CSS 自定义属性令牌映射并附带 WCAG 对比度分析 |
| [`css-custom-audit`](./css-custom-audit/) | CSS Flexbox 与移动端视口审计器 / CSS Flex & Mobile Viewport Linter | `cloud_mcp` | `MIT` | 离线审计 CSS Flexbox 反模式与移动端视口问题，检测缺失 min-width: 0、flex-shrink 塌缩、固定 px  |
| [`css-font-metrics`](./css-font-metrics/) | CSS 字体度量与回退校准器 / CSS Font Metrics & CLS Adjuster | `cloud_mcp` | `MIT` | 离线计算 CSS 回退字体 CLS 度量覆盖参数（size-adjust、ascent-override、descent-overrid |
| [`css-grid-auditor`](./css-grid-auditor/) | CSS 网格布局审计器 / CSS Grid Layout Auditor | `cloud_mcp` | `MIT` | 离线 CSS Grid 网格布局解析与校验插件，检查 grid-template-areas 矩形性、轨道单位、minmax/auto- |
| [`css-layers-audit`](./css-layers-audit/) | CSS @layer 级联层审计器 / CSS @layer Cascade Auditor | `cloud_mcp` | `MIT` | 离线审计 CSS @layer 层序声明、级联层块、未分层样式覆盖泄漏与 !important 反转风险，并给出重构计划。 |
| [`css-scroll-snap`](./css-scroll-snap/) | CSS 滚动吸附与 Sticky 审计器 / CSS Scroll-Snap & Sticky Auditor | `cloud_mcp` | `MIT` | 离线审计 CSS Scroll-Snap、position: sticky 与 overscroll-behavior 规则，检测 ov |
| [`css-selector-lab`](./css-selector-lab/) | CSS 选择器实验室 / CSS Selector Lab | `cloud_mcp` | `MIT` | 纯 Python CSS 选择器解析器，支持权重计算、HTML 子集节点匹配、重复/未使用/过度限定审计及层叠优先级冲突裁决。 |
| [`css-subgrid-lint`](./css-subgrid-lint/) | CSS 现代特性与回退审计器 / CSS Modern Feature & Fallback Linter | `cloud_mcp` | `MIT` | 离线检测 subgrid、:has()、容器查询、@layer、dvh/svh 与 oklch 等现代 CSS 特性，并审计 @supp |
| [`css-tok-compiler`](./css-tok-compiler/) | 设计令牌编译器 (DTCG-lite) / Design Token Compiler (DTCG-lite) | `cloud_mcp` | `MIT` | 离线将 W3C DTCG-lite 设计令牌 JSON 编译为 CSS 变量、Sass 变量与 JS 导出，支持别名解析、循环引用检测、 |
| [`css-unused-scan`](./css-unused-scan/) | 冗余 CSS 扫描与裁剪器 / Unused CSS Scanner & Pruner | `cloud_mcp` | `MIT` | 离线 CSS 与 HTML 使用率审计插件，识别未使用的类/ID/元素选择器与重复声明，支持安全白名单与字节节省估算。 |
| [`css-var-token-lab`](./css-var-token-lab/) | CSS 变量与设计令牌审计器 / CSS Design Token Graph Auditor | `cloud_mcp` | `MIT` | 离线 CSS 自定义属性（--*）设计令牌图审计插件，检测循环 var() 引用、未定义或未用变量、缺失回退值及明暗主题对称性。 |
| [`css-zindex-audit`](./css-zindex-audit/) | CSS 层叠上下文与 z-index 审计器 / CSS Z-Index & Stacking Auditor | `cloud_mcp` | `MIT` | 离线分析 CSS z-index 与层叠上下文触发属性，识别超大魔法数值、transform/opacity/isolation 陷阱与 |
| [`feed-atom-studio`](./feed-atom-studio/) | RSS/Atom 订阅源工作室 / Feed & Atom Studio | `cloud_mcp` | `MIT` | 离线 RSS 2.0、Atom 1.0 与 JSON Feed 1.1 解析、校验、互转、筛选与去重合并插件，支持缺失 GUID、异常日 |
| [`form-a11y-checker`](./form-a11y-checker/) | HTML 表单无障碍检查器 / HTML Form Accessibility Checker | `cloud_mcp` | `MIT` | 离线 HTML 表单无障碍与 UX 审计插件，检查 label 关联、重复 ID、autocomplete、aria-described |
| [`har-perf-inspector`](./har-perf-inspector/) | HAR 性能分析器 / HAR Performance Inspector | `cloud_mcp` | `MIT` | 离线 HAR 1.2 性能分析插件，支持请求瀑布图、MIME 资源占比、慢 TTFB 与未缓存检测、重复请求与大体积载荷识别及双抓包回归 |
| [`html-aria-grid`](./html-aria-grid/) | HTML ARIA 复合组件审计器 / HTML ARIA Widget Auditor | `cloud_mcp` | `MIT` | 离线审计 HTML/ARIA 复合组件（grid、tablist、tree、combobox、listbox、menu）的必需子角色、状 |
| [`html-aria-live-qa`](./html-aria-live-qa/) | HTML 动态区域与焦点审计器 / HTML ARIA Live & Focus Auditor | `cloud_mcp` | `MIT` | 离线 HTML 动态区域与焦点管理审计插件，检查 aria-live、status/alert/dialog 角色、正值 tabinde |
| [`html-canonical-qa`](./html-canonical-qa/) | 多语言 Canonical 与 Robots 矩阵审计器 / Multi-Locale Canonical Matrix QA | `cloud_mcp` | `MIT` | 离线审计多语言页面元数据矩阵，检查 canonical 自引用、hreflang 双向互链、分页一致性及与 robots noindex |
| [`html-clean-markdown`](./html-clean-markdown/) | HTML 净洁转 Markdown / HTML Clean Markdown | `cloud_mcp` | `MIT` | 纯标准库 HTML 转 Markdown 工具，基于 html.parser 自动剔除脚本、样式、导航与广告区块，保留标题、列表、链接、 |
