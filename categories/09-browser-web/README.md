# 09. 浏览器与网页 / Browser & Web

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/09-browser-web/`).

- **Official Category ID / 官方分类 ID**: `browser-web`
- **Live Plugins / 收录插件数**: `77` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (77)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`html-diff-dom`](./html-diff-dom/) | HTML DOM 结构对比器 / HTML DOM Structural Differ | `cloud_mcp` | `MIT` | 离线 HTML DOM 结构差异对比插件，忽略无关空白与属性顺序，精准输出新增/删除/移动节点、属性变更与文本差异报告。 |
| [`html-form-schema`](./html-form-schema/) | HTML 表单转 JSON-Schema 提取器 / HTML Form to JSON-Schema Extractor | `cloud_mcp` | `MIT` | 基于纯标准库 html.parser 将 HTML 表单提取为 JSON-Schema 与 OpenAPI requestBody 规范 |
| [`html-img-perf-qa`](./html-img-perf-qa/) | HTML 图片性能与 CLS 审计器 / HTML Image Perf & CLS Auditor | `cloud_mcp` | `MIT` | 离线 HTML img/picture/source 性能与 CLS 审计插件，检查宽高属性、首屏懒加载反模式、srcset/sizes |
| [`html-jsonld-gen`](./html-jsonld-gen/) | JSON-LD 结构化片段生成器 / JSON-LD Snippet Generator | `cloud_mcp` | `MIT` | 离线 JSON-LD 结构化片段生成插件，支持 Article、Product、FAQPage、BreadcrumbList、Softw |
| [`html-lazy-audit`](./html-lazy-audit/) | HTML 关键路径与懒加载审计器 / HTML Critical Path & Lazy Auditor | `cloud_mcp` | `MIT` | 离线 HTML 关键渲染路径审计插件，检测 head 内阻塞渲染的资源、缺失 defer/async、首屏懒加载反模式及 fetchpr |
| [`html-meta-social`](./html-meta-social/) | HTML Head 社交与 SEO 元数据审计器 / HTML Head & Social Meta Auditor | `cloud_mcp` | `MIT` | 离线审计 HTML head 区域 SEO 与社交元数据完整性（title、description、canonical、og:*、twi |
| [`html-microdata-qa`](./html-microdata-qa/) | HTML 微数据与 RDFa 审计器 / HTML Microdata & RDFa QA | `cloud_mcp` | `MIT` | 基于纯标准库 html.parser 离线提取并校验 HTML5 Microdata 与 RDFa-lite 结构化实体，支持转换为 J |
| [`html-outline-audit`](./html-outline-audit/) | HTML5 大纲与语义审计器 / HTML5 Outline & Semantics Auditor | `cloud_mcp` | `MIT` | 离线 HTML5 文档语义、地标与标题层级审计插件，检查 lang、唯一 h1、跳级标题、语义地标、图片 alt 及重复 ID。 |
| [`html-print-css-kit`](./html-print-css-kit/) | 打印与 PDF 样式审计器 / Print & PDF Stylesheet Auditor | `cloud_mcp` | `MIT` | 离线打印与 PDF CSS 样式审计插件，检查 @page 纸张尺寸与边距、break-inside、孤寡行控制、链接 URL 展开及模 |
| [`html-print-meta`](./html-print-meta/) | Schema 转静态 HTML 文档表生成器 / Schema-to-HTML Doc Table Generator | `cloud_mcp` | `MIT` | 离线将 JSON-Schema 与 OpenAPI 接口规范转换为安全转义、带锚点 ID 的无脚本静态 HTML 文档表格片段。 |
| [`html-svg-inline`](./html-svg-inline/) | HTML 内联 SVG 审计器 / HTML Inline SVG Auditor | `cloud_mcp` | `MIT` | 离线审计 HTML 中内联 SVG 的无障碍属性（role、aria-hidden、title）、defs 重复 ID、不安全标签及过重 |
| [`html-table-a11y`](./html-table-a11y/) | HTML 表格无障碍审计器 / HTML Table Accessibility Auditor | `cloud_mcp` | `MIT` | 离线 HTML 表格无障碍审计插件，检查 caption、thead/tbody、th scope、headers/id 关联、空表头及 |
| [`html-table-csv`](./html-table-csv/) | HTML 表格转 CSV/JSON 提取器 / HTML Table Grid Extractor | `cloud_mcp` | `MIT` | 基于纯标准库 html.parser 解析 HTML 表格并完整展开 rowspan/colspan 合并单元格，导出为 CSV、TSV |
| [`html-template-lint`](./html-template-lint/) | HTML 模板安全与卫生审计器 / HTML Template Security Linter | `cloud_mcp` | `MIT` | 离线审计 HTML、Jinja 与 Handlebars 风格模板中的未转义插值、未闭合标签、重复属性、嵌套交互元素与内联事件风险。 |
| [`http-accept-negot`](./http-accept-negot/) | HTTP 内容协商求解器 / HTTP Content Negotiation Solver | `cloud_mcp` | `MIT` | 离线求解 RFC 9110 HTTP Accept、Accept-Language 与 Accept-Encoding 内容协商，支持  |
| [`http-alt-svc-qa`](./http-alt-svc-qa/) | HTTP Alt-Svc 与 HSTS 审计器 / HTTP Alt-Svc & HSTS Auditor | `cloud_mcp` | `MIT` | 离线解析并校验 HTTP Alt-Svc、HSTS（Strict-Transport-Security）与协议升级响应头，评估 prel |
| [`http-auth-parser`](./http-auth-parser/) | HTTP 认证响应头解析审计器 / HTTP Auth Header Parser & Auditor | `cloud_mcp` | `MIT` | 离线 RFC 9110/7235 HTTP Authorization 与 WWW-Authenticate 响应头解析、安全审计及挑战 |
| [`http-cache-advisor`](./http-cache-advisor/) | HTTP 缓存与 CDN 策略顾问 / HTTP Cache & CDN Advisor | `cloud_mcp` | `MIT` | 离线 HTTP 缓存与 CDN 新鲜度模拟插件，解析 Cache-Control、Expires、ETag、Vary 与 Age，识别共 |
| [`http-client-hints`](./http-client-hints/) | HTTP Client Hints 隐私与缓存审计器 / HTTP Client Hints Privacy Auditor | `cloud_mcp` | `MIT` | 离线审计 HTTP Accept-CH、Critical-CH 与 Sec-CH-UA* 客户端提示响应头，评估指纹熵值、Vary 缓存 |
| [`http-cors-sim`](./http-cors-sim/) | HTTP CORS 策略模拟器 / HTTP CORS Policy Simulator | `cloud_mcp` | `MIT` | 离线模拟浏览器 HTTP CORS 简单请求与 OPTIONS 预检握手，评估来源、方法、请求头、凭据与暴露头并输出放行/拦截结论。 |
| [`http-csp-report`](./http-csp-report/) | HTTP 报告接口与 NEL 审计器 / HTTP Reporting-API & NEL Auditor | `cloud_mcp` | `MIT` | 离线解析并校验 HTTP Reporting-Endpoints、旧版 Report-To 与 NEL 网络错误日志响应头，并模拟故障采 |
| [`http-digest-check`](./http-digest-check/) | HTTP 摘要头 (RFC 9530) 校验器 / HTTP Digest (RFC 9530) Verifier | `cloud_mcp` | `MIT` | 离线解析、生成、校验并协商 RFC 9530 HTTP Content-Digest、Repr-Digest 与 Want-Conten |
| [`http-etag-sim`](./http-etag-sim/) | HTTP ETag 条件请求模拟器 / HTTP ETag Conditional Simulator | `cloud_mcp` | `MIT` | 离线 RFC 9110 HTTP 条件请求模拟插件，支持强弱 ETag、If-Match、If-None-Match、If-Modifi |
| [`http-link-header`](./http-link-header/) | HTTP Link 响应头工具集 / HTTP Link Header Toolkit | `cloud_mcp` | `MIT` | 离线 RFC 8288 HTTP Link 响应头解析、校验、筛选与构建插件，支持分页、规范链接、预加载与描述关系及参数往返格式化。 |
| [`http-permissions`](./http-permissions/) | HTTP Permissions-Policy 权限头审计器 / HTTP Permissions-Policy Auditor | `cloud_mcp` | `MIT` | 离线解析并审计 HTTP Permissions-Policy 结构化响应头，检测通配符授权、高危浏览器能力暴露，生成预设并校验嵌入 a |
| [`http-range-parser`](./http-range-parser/) | HTTP 字节范围解析与规划器 / HTTP Byte-Range Parser & Planner | `cloud_mcp` | `MIT` | 离线 RFC 9110 HTTP Range、Content-Range 与 If-Range 解析器，判定 206/416 可满足性、 |
| [`http-sec-fetch`](./http-sec-fetch/) | HTTP Sec-Fetch 隔离策略模拟器 / HTTP Sec-Fetch Policy Simulator | `cloud_mcp` | `MIT` | 离线模拟 W3C Sec-Fetch-* 元数据隔离策略（Site/Mode/Dest/User），批量测试跨站请求、检查 Vary 缓 |
| [`http-status-guide`](./http-status-guide/) | HTTP 状态码语义校验器 / HTTP Status Semantics Guide | `cloud_mcp` | `MIT` | 离线 HTTP 状态码指南与 REST 响应语义校验插件，检查必需响应头、响应体约束、幂等性与重试属性及错误信封一致性。 |
| [`http-vary-advisor`](./http-vary-advisor/) | HTTP Vary 缓存键审计器 / HTTP Vary Header Advisor | `cloud_mcp` | `MIT` | 离线审计 HTTP Vary 响应头与 CDN 缓存键膨胀风险，识别 *、User-Agent、Cookie 等高基数字段，估算变体数并 |
| [`link-rel-security`](./link-rel-security/) | HTML 链接与资源安全审计器 / HTML Link & Rel Security Auditor | `cloud_mcp` | `MIT` | 离线 HTML 链接、表单与外部资源审计插件，检查 noopener、混合内容、不安全协议、SRI 完整性覆盖率及链接无障碍文本。 |
| [`media-query-lab`](./media-query-lab/) | CSS 媒体查询实验室 / CSS Media Query Lab | `cloud_mcp` | `MIT` | 离线 CSS @media 媒体查询解析与断点审计插件，检测混合移动/桌面优先策略、断点空隙与重叠冲突并模拟多视口矩阵。 |
| [`opengraph-card-sim`](./opengraph-card-sim/) | 社交预览卡片模拟器 / OpenGraph Card Simulator | `cloud_mcp` | `MIT` | 离线社交链接预览卡片模拟插件，支持 OpenGraph 与 Twitter/X 标签解析、多平台截断与宽高比校验、回退链路分析及代码片段 |
| [`pagination-seo-lab`](./pagination-seo-lab/) | 分页与筛选 SEO 审计器 / Pagination & Facet SEO Lab | `cloud_mcp` | `MIT` | 离线网页分页与分面筛选抓取预算审计插件，校验 canonical、rel prev/next、noindex 与参数组合爆炸并生成规范链 |
| [`preload-hint-lab`](./preload-hint-lab/) | 资源提示与 Preload 优化器 / Resource Hint & Preload Optimizer | `cloud_mcp` | `MIT` | 离线 HTML 资源提示优化插件，审计 preload、prefetch、preconnect、dns-prefetch 与 modul |
| [`redirect-chain-sim`](./redirect-chain-sim/) | HTTP 重定向链模拟器 / HTTP Redirect Chain Simulator | `cloud_mcp` | `MIT` | 离线 HTTP 重定向链模拟与规则审计插件，支持环路检测、多跳链追踪、HTTPS 降级识别、规则遮蔽分析、查询参数丢失检查与链扁平化。 |
| [`robots-crawl-sim`](./robots-crawl-sim/) | Robots 抓取规则模拟器 / Robots.txt Crawl Simulator | `cloud_mcp` | `MIT` | RFC 9309 robots.txt 解析、校验与抓取模拟插件，支持 UA 优先级、通配符最长匹配、冲突规则检测、批量 URL 测试及 |
| [`rss-page-monitor`](./rss-page-monitor/) | RSS 与网页变更监控 / RSS Page Monitor | `hybrid` | `MIT` | 离线 RSS 2.0 与 Atom XML 订阅解析器，支持条目去重、关键词过滤，以及基于可插拔抓取回调的网页内容哈希变更比对。 |
| [`rss-podcast-audit`](./rss-podcast-audit/) | 播客 RSS 订阅源审计器 / Podcast RSS Feed Auditor | `cloud_mcp` | `MIT` | 离线播客 RSS/iTunes XML 订阅源校验插件，检查音频 enclosure、itunes:duration、GUID 唯一性、 |
| [`schema-org-auditor`](./schema-org-auditor/) | 结构化数据审计器 / Schema.org Structured Data Auditor | `cloud_mcp` | `MIT` | 离线 HTML 结构化数据提取与校验插件，支持 JSON-LD、OpenGraph 与 Twitter 元标签解析，覆盖六类富摘要 Sc |
| [`seo-hreflang-lab`](./seo-hreflang-lab/) | 多语言 SEO Hreflang 实验室 / International SEO Hreflang Lab | `cloud_mcp` | `MIT` | 离线多语言 SEO hreflang 聚类校验插件，验证 BCP 47 标签、自引用、x-default 与双向互指关系并生成 XML  |
| [`seo-meta-inspector`](./seo-meta-inspector/) | SEO 与元数据体检器 / SEO Meta Inspector | `cloud_mcp` | `MIT` | HTML SEO、OpenGraph、Twitter Card 与 JSON-LD 结构化数据审计工具，支持标题层级检查、图片 alt  |
| [`sitemap-link-audit`](./sitemap-link-audit/) | 站点地图与链接体检 / Sitemap Link Audit | `cloud_mcp` | `MIT` | 离线 XML 站点地图与 HTML 链接审计工具，可检测失效、重复、缺失锚点及非 HTTPS 链接，分析重定向链路、抓取深度分布并匹配  |
| [`sri-hash-checker`](./sri-hash-checker/) | SRI 完整性哈希校验器 / SRI Hash Generator & Checker | `local_bridge` | `MIT` | 离线子资源完整性（SRI）哈希生成、校验与 HTML 标签审计插件，支持 sha256/sha384/sha512 摘要与未锁定外部资源 |
| [`svg-sprite-audit`](./svg-sprite-audit/) | SVG 图标雪碧图审计器 / SVG Sprite Bundle Auditor | `cloud_mcp` | `MIT` | 离线 SVG 图标雪碧图审计插件，解析 symbol 与 defs 树，检测重复 ID、缺失 viewBox、硬编码填充色、未用定义与体 |
| [`url-canonical-lab`](./url-canonical-lab/) | URL 规范化实验室 / URL Canonicalizer Lab | `cloud_mcp` | `MIT` | 离线 URL 规范化与追踪参数清理插件，支持默认端口/点段/百分号编码归一化、utm 等参数剥离、重复 URL 聚类及 hreflang |
| [`web-font-budget`](./web-font-budget/) | Web 字体预算审计器 / Web Font Budget | `cloud_mcp` | `MIT` | 离线审计 CSS @font-face 声明与 HTML 字体预加载，检查 WOFF2 格式、font-display 策略、unico |
| [`web-manifest-audit`](./web-manifest-audit/) | PWA 清单审计器 / PWA Web Manifest Auditor | `cloud_mcp` | `MIT` | 离线 PWA manifest.webmanifest 校验与生成插件，检查可安装性阻塞项、图标尺寸与 maskable 用途、作用域包 |
| [`web-perf-budget`](./web-perf-budget/) | 前端性能预算门禁 / Web Performance Budget Gate | `cloud_mcp` | `MIT` | 离线前端 Core Web Vitals 与资源预算门禁插件，评估 LCP/INP/CLS/TTFB 与分包体积，对比基线回归并输出前三 |
| [`web-storage-audit`](./web-storage-audit/) | 浏览器存储配额与卫生审计器 / Web Storage Quota & Hygiene Auditor | `cloud_mcp` | `MIT` | 离线浏览器存储审计插件，估算 UTF-16 字节配额占用，检测风险键名、缺失 TTL 与版本前缀并输出清理优化方案。 |
| [`web-table-extract`](./web-table-extract/) | 网页表格智能提取 / Web Table Extract | `cloud_mcp` | `MIT` | 健壮的纯标准库 HTML 表格提取器，支持 colspan/rowspan 合并单元格展开、表头规范化、列类型推断以及安全的 CSV/J |
| [`xml-xpath-lite`](./xml-xpath-lite/) | XML 与 XPath 查询工作台 / XML & XPath-Lite Workbench | `cloud_mcp` | `MIT` | 纯标准库安全 XML 解析与 XPath 精简查询插件，阻断 DTD/ENTITY 实体声明，支持属性谓词检索、美化压缩、树差异对比与结 |
