# 08. 开发与运行时 / Development & Runtime

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/08-dev-runtime/`).

- **Official Category ID**: `dev-runtime`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`api-mock-sandbox`](./api-mock-sandbox/) | 离线 API Mock 沙箱引擎 / API Mock Sandbox | `local_bridge` | `MIT` | 离线声明式 HTTP API Mock 路由匹配器、路径参数提取器、响应模板渲染引擎及延迟/状态码规则模拟器（零网络套接字）。 |
| [`ast-clone-detect`](./ast-clone-detect/) | AST 结构化重复代码检测器 / AST Code Clone Detector | `local_bridge` | `MIT` | 纯 Python AST Type-1/Type-2 结构化代码克隆检测器：归一化标识符与字面量、哈希函数与代码块子树、聚类重复逻辑并给 |
| [`ast-complexity-lens`](./ast-complexity-lens/) | AST 代码复杂度透视仪 / AST Complexity Lens | `local_bridge` | `MIT` | 纯 Python AST 代码质量分析插件，离线计算圈复杂度、认知嵌套深度、Halstead-lite 指标、死分支、未使用导入、类内聚 |
| [`ast-naming-lint`](./ast-naming-lint/) | AST PEP 8 命名与导出检查器 / AST PEP 8 Naming Linter | `local_bridge` | `MIT` | 纯 Python AST PEP 8 命名、内置名遮蔽与导出一致性检查器：校验 snake_case/CamelCase/UPPER_C |
| [`build-cache-audit`](./build-cache-audit/) | CI 与镜像构建缓存命中审计器 / Build Cache Hit-Rate Auditor | `local_bridge` | `MIT` | 离线 CI 与容器构建缓存审计插件，分析构建步骤/镜像层缓存命中率、耗时与流量节省、易失性缓存键，并排序输出最高收益优化建议。 |
| [`cov-delta-advisor`](./cov-delta-advisor/) | 测试覆盖率差分与门禁顾问 / Coverage Delta & Diff Gate Advisor | `local_bridge` | `MIT` | 离线 coverage.json 与 LCOV 覆盖率分析插件，计算行/分支覆盖率、基线与 PR 差分、增量覆盖率门禁、新增未覆盖热点与 |
| [`dead-code-py-audit`](./dead-code-py-audit/) | Python 死代码与未引用符号审计器 / Python Dead Code Auditor | `local_bridge` | `MIT` | 纯 Python AST 死代码审计插件，跨多文件检测未引用私有函数/类/变量/参数、return/raise 后的不可达语句、内置名称 |
| [`dep-graph-cycles`](./dep-graph-cycles/) | 模块依赖环与架构分层检测器 / Dependency Graph Cycle Detector | `local_bridge` | `MIT` | 纯 Python AST 模块依赖图分析插件，使用 Tarjan 强连通分量检测循环依赖，计算扇入/扇出/不稳定性指标、分层越界违规，并 |
| [`docker-compose-board`](./docker-compose-board/) | 容器编排拓扑看板 / Docker Compose Board | `local_bridge` | `MIT` | 离线容器编排清单解析器，支持依赖图拓扑排序、端口与卷冲突检测、安全规则检查及 ASCII/Mermaid 拓扑看板渲染。 |
| [`docker-layer-diff`](./docker-layer-diff/) | 容器镜像层差异与瘦身分析器 / Container Layer Manifest Differ | `local_bridge` | `MIT` | 离线容器镜像层清单对比插件，比对 v1/v2 层哈希、体积与指令，定位首个缓存失效层与最大体积膨胀来源并给出瘦身建议。 |
| [`dockerfile-sec-lint`](./dockerfile-sec-lint/) | Dockerfile 安全与规范审计器 / Dockerfile Security Linter | `local_bridge` | `MIT` | 离线多阶段 Dockerfile 安全审计插件，检查未锁定基础镜像、缺失非 root USER、风险 ADD/COPY 通配符、缺失 H |
| [`env-config-diff`](./env-config-diff/) | 配置与环境变量差异审计 / Env Config Diff | `local_bridge` | `MIT` | 离线配置与环境变量模板对比工具，支持 INI/JSON/TOML/键值对格式解析、缺失/漂移/类型不匹配检测及敏感字段自动脱敏报告。 |
| [`env-schema-contract`](./env-schema-contract/) | 环境变量契约校验与文档生成器 / Environment Schema Contract Validator | `local_bridge` | `MIT` | 离线环境变量配置契约校验插件，针对传入文本校验 port/url/bool/int/enum/正则/必填敏感项，识别缺失、未知与不安全默 |
| [`json-fixture-gen`](./json-fixture-gen/) | JSON Schema 确定性测试夹具生成器 / JSON Schema Fixture Generator | `local_bridge` | `MIT` | 离线确定性 JSON Schema 测试夹具生成插件，按可复现种子生成合法样本、最小必填样本、极值边界样本与定向非法负向用例并内置校验。 |
| [`junit-trend-diff`](./junit-trend-diff/) | JUnit/Pytest 多轮趋势对比器 / JUnit & Pytest Trend Comparator | `local_bridge` | `MIT` | 离线多轮 JUnit XML 与 pytest JSON 趋势对比插件，识别新增失败、已修复、抖动及耗时回退用例，计算通过率趋势并给出发 |
| [`local-port-guard`](./local-port-guard/) | 本地端口卫士 / Local Port Guard | `local_bridge` | `MIT` | 纯标准库本地端口清单分析器、监听冲突检测器、服务端口注册表映射器及安全的非破坏性端口修复规划工具。 |
| [`log-format-normal`](./log-format-normal/) | 多格式日志归一化与脱敏分析器 / Structured Log Normalizer | `local_bridge` | `MIT` | 离线多格式日志解析与归一化插件，支持 JSON 行、logfmt、syslog 与 CLF 转统一记录，内置敏感字段与邮箱脱敏及级别/延 |
| [`log-stream-analyzer`](./log-stream-analyzer/) | 日志流分析与异常聚合器 / Log Stream Analyzer | `local_bridge` | `MIT` | 支持 JSON/Syslog/纯文本的结构化日志解析器，提供级别与错误频次统计、堆栈异常聚合、峰值突变检测及高亮摘要渲染。 |
| [`makefile-graph-lint`](./makefile-graph-lint/) | Makefile 依赖图与规范审计器 / Makefile Dependency Graph Linter | `local_bridge` | `MIT` | 离线 Makefile 解析与依赖 DAG 审计插件，提取目标、前置依赖、.PHONY 与变量，检测循环依赖、重复目标、缺失 .PHON |
| [`openapi-diff-guard`](./openapi-diff-guard/) | OpenAPI 契约校验与破坏性变更卫士 / OpenAPI Diff & Contract Guard | `cloud_mcp` | `MIT` | 离线 OpenAPI 3.x 规范校验与破坏性变更检测插件，对比 v1/v2 接口删除、必填新增、类型收窄、枚举缩减与状态码变化，自动判 |
| [`py-abc-protocol`](./py-abc-protocol/) | Python 抽象基类与重写审计器 / Python ABC & Override Auditor | `local_bridge` | `MIT` | 纯 Python AST ABC/@abstractmethod/@override 契约检查器：验证子类抽象方法实现完整性、检测破坏里 |
| [`py-api-diff-ast`](./py-api-diff-ast/) | Python AST 公共接口差异分析器 / Python AST API Diff Checker | `local_bridge` | `MIT` | 纯 Python AST 公共接口差异分析器：对比 v1 与 v2 模块源码中的符号增删、参数签名/默认值/仅限关键字变更，并给出 Se |
| [`py-assert-quality`](./py-assert-quality/) | Python 测试断言质量审计器 / Python Test Assertion Quality Linter | `local_bridge` | `MIT` | 纯 Python AST 测试断言质量审计器：检测 assert True、恒真式、弱真值断言、缺少 match 的 pytest.ra |
| [`py-async-lint-kit`](./py-async-lint-kit/) | Python Async/Await 陷阱审计器 / Python Async Pitfall Linter | `local_bridge` | `MIT` | 纯 Python AST async/await 陷阱审计插件，检测协程内阻塞调用（如 time.sleep/同步文件读写）、疑似漏写  |
| [`py-bool-simplifier`](./py-bool-simplifier/) | Python 布尔表达式简化器 / Python Boolean Simplifier | `local_bridge` | `MIT` | 纯 Python AST 条件与布尔复杂度分析器：检测深层嵌套 if/else、德摩根简化候选、冗余比较，并给出守卫子句扁平化重构建议。 |
| [`py-callgraph-ast`](./py-callgraph-ast/) | Python AST 调用图与递归分析器 / Python AST Call-Graph Builder | `local_bridge` | `MIT` | 纯 Python AST 模块内调用图构建器：解析函数调用关系、检测直接与相互递归、识别未调用辅助函数、计算扇入扇出并导出 Mermai |
