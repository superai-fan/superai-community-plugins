# 08. 开发与运行时 / Development & Runtime

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/08-dev-runtime/`).

- **Official Category ID / 官方分类 ID**: `dev-runtime`
- **Live Plugins / 收录插件数**: `78` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (78)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`py-circ-import-fix`](./py-circ-import-fix/) | Python 循环导入修复方案规划器 / Python Circular Import Remediation Planner | `local_bridge` | `MIT` | 纯 Python AST 循环导入修复规划插件，识别 __init__.py 重导出环、计算最小反馈弧割边集，并生成 TYPE_CHEC |
| [`py-cli-contract`](./py-cli-contract/) | Python Argparse CLI 契约审计器 / Python Argparse CLI Contract QA | `local_bridge` | `MIT` | 纯 Python AST argparse 命令行契约审计器：识别缺少 help/type/choices 的参数、命名风格不一致与重复 |
| [`py-comprehen-lint`](./py-comprehen-lint/) | Python 推导式与循环重构顾问 / Python Comprehension Loop Linter | `local_bridge` | `MIT` | 纯 Python AST 循环与推导式重构顾问：识别可改为列表/集合/字典推导式的 append 循环、可改为 any/all/sum/ |
| [`py-context-mgr-qa`](./py-context-mgr-qa/) | Python 上下文管理器与资源审计器 / Python Context Manager & Resource Auditor | `local_bridge` | `MIT` | 纯 Python AST 资源管理审计插件，检测 with 块外调用 open()、未安全释放的锁/临时文件/数据库句柄、过宽 with |
| [`py-coroutine-ast`](./py-coroutine-ast/) | Python 生成器与异步生成器审计器 / Python Generator & Async-Gen AST | `local_bridge` | `MIT` | 纯 Python AST 生成器与异步生成器生命周期审计器：识别 yield 周围的 try/finally 清理风险、PEP 479  |
| [`py-cov-branch-qa`](./py-cov-branch-qa/) | Python 分支与 MC/DC 覆盖检查器 / Python Branch & MC/DC QA | `local_bridge` | `MIT` | 纯 Python AST 条件分支与 MC/DC 轻量测试义务枚举器：提取布尔决策点、生成真值表测试清单，并识别常量条件与死分支。 |
| [`py-dataclass-diff`](./py-dataclass-diff/) | Python 数据类与枚举结构差异器 / Python Dataclass & Schema Differ | `local_bridge` | `MIT` | 纯 Python AST 数据模型差异分析器：对比 dataclass、TypedDict 与 Enum 的字段删改、类型变化、默认值变 |
| [`py-dead-branch`](./py-dead-branch/) | Python 死分支与常量折叠检测器 / Python Dead Branch & Folding QA | `local_bridge` | `MIT` | 纯 Python AST 常量折叠与不可达分支检测器：识别 if True/False 死分支、return/raise/break/c |
| [`py-doc-doctest-qa`](./py-doc-doctest-qa/) | Python Doctest 语法与静态审计器 / Python Doctest AST Auditor | `local_bridge` | `MIT` | 纯 Python AST 文档字符串 >>> 示例与语法审计器：提取 doctest 代码块、校验 AST 语法、识别未定义名称与格式问 |
| [`py-doc-sync-audit`](./py-doc-sync-audit/) | Python 文档示例代码同步审计器 / Python Doc-to-Code Sync Auditor | `local_bridge` | `MIT` | AST 与 Markdown 代码示例同步审计插件，提取文档中的 python 代码块，验证语法合法性并核对所调用函数及关键字参数是否与 |
| [`py-docstr-auditor`](./py-docstr-auditor/) | Python 文档字符串一致性审计器 / Python Docstring Consistency Auditor | `local_bridge` | `MIT` | 纯 Python AST 文档字符串一致性审计插件，解析 Google/NumPy/reST 风格文档，核对参数、返回值与异常声明是否与 |
| [`py-error-msg-lint`](./py-error-msg-lint/) | Python 异常信息质量检查器 / Python Error Message Linter | `local_bridge` | `MIT` | 纯 Python AST 异常与断言信息质量检查器：检测空 raise、泛化模糊文案、缺少上下文变量、以及错误信息中误插敏感变量名。 |
| [`py-exception-audit`](./py-exception-audit/) | Python 异常处理与链式规范审计器 / Python Exception Handling Auditor | `local_bridge` | `MIT` | 纯 Python AST 异常处理审计插件，检测裸 except、宽泛捕获、静默吞错、缺失 raise ... from exc 链式抛 |
| [`py-fixture-audit`](./py-fixture-audit/) | Pytest Fixture 依赖与规范审计器 / Pytest Fixture Graph Auditor | `local_bridge` | `MIT` | 纯 Python AST pytest fixture 审计插件，跨文件映射 fixture 定义与测试参数，检测未使用、遮蔽、重复、宽 |
| [`py-globals-audit`](./py-globals-audit/) | Python 全局状态与副作用审计器 / Python Module State & Globals Auditor | `local_bridge` | `MIT` | 纯 Python AST 模块状态与副作用审计插件，识别可变默认参数、模块级可变全局变量、global/nonlocal 修改、导入期副 |
| [`py-import-layer`](./py-import-layer/) | Python 分层架构依赖检查器 / Python Import Layer Checker | `local_bridge` | `MIT` | 纯 Python AST 分层架构依赖检查器：校验模块间允许的依赖方向（如 api -> service -> domain），拦截违规 |
| [`py-import-sort-kit`](./py-import-sort-kit/) | Python 导入排序与导出校验工具 / Python Import Sort & Export Kit | `local_bridge` | `MIT` | 基于 AST 的 Python 导入排序与 __all__ 校验插件，按 PEP 8 自动归类标准库、第三方与本地导入，检测未使用/重复 |
| [`py-logging-audit`](./py-logging-audit/) | Python 日志规范与敏感字段审计器 / Python Logging Hygiene Auditor | `local_bridge` | `MIT` | 纯 Python AST 日志规范审计插件，识别日志中的 f-string/.format 急切格式化、异常块缺失 exc_info、残 |
| [`py-magic-dunder`](./py-magic-dunder/) | Python 魔术方法契约审计器 / Python Dunder Contract Auditor | `local_bridge` | `MIT` | 纯 Python AST 魔术方法契约审计器：检查重写 __eq__ 缺失 __hash__、成对上下文管理器、排序协议完整性以及 __ |
| [`py-magic-num-lint`](./py-magic-num-lint/) | Python 魔法数字与字面量审计器 / Python Magic Literals & Maintainability Linter | `local_bridge` | `MIT` | 纯 Python AST 可维护性审计插件，识别未命名魔法数字、重复字符串字面量、深层嵌套三元表达式与过长解包赋值，并推荐命名常量重构方 |
| [`py-mock-spec-audit`](./py-mock-spec-audit/) | Python Mock 规范审计器 / Python Mock Spec Auditor | `local_bridge` | `MIT` | 纯 Python AST 测试 Mock 卫生审计器：检测缺少 spec/autospec 的 Mock/MagicMock、未断言 M |
| [`py-perf-hotspot`](./py-perf-hotspot/) | Python 性能热点反模式审计器 / Python Static Performance Hotspot Linter | `local_bridge` | `MIT` | 纯 Python AST 静态性能反模式审计插件，检测循环内字符串 += 拼接、列表成员查询、重复 re.compile、嵌套 O(n^ |
| [`py-pytest-gap-scan`](./py-pytest-gap-scan/) | Pytest 测试质量与缺口扫描器 / Pytest Suite Gap Scanner | `local_bridge` | `MIT` | 纯 Python AST 测试套件质量审计插件，比对源码公共接口与 pytest 测试用例，识别未测 API、无断言或平凡断言测试、过度 |
| [`py-regex-gen-safe`](./py-regex-gen-safe/) | 安全正则生成器与测试套件 / Safe Regex Builder & Harness | `cloud_mcp` | `MIT` | 可验证的安全正则生成器与测试套件：基于内置规范生成锚定、无灾难回溯的 email/slug/SemVer/ISO日期/UUID/十六进制 |
| [`py-regex-perf-lint`](./py-regex-perf-lint/) | Python 正则回溯与 ReDoS 审计器 / Python Regex Performance & ReDoS Linter | `local_bridge` | `MIT` | 离线 Python 正则表达式回溯与 ReDoS 静态审计插件，识别嵌套量词、重叠分支、无界通配与内联标志陷阱，并提供安全改写建议。 |
| [`py-security-lint`](./py-security-lint/) | Python 防御式安全编码检查器 / Python Defensive Coding Linter | `local_bridge` | `MIT` | 纯 Python AST 防御式安全编码检查器：识别用于鉴权的 assert、弱摘要算法、临时文件竞态、过宽异常捕获、不安全 XML 解 |
| [`py-state-mach-ast`](./py-state-mach-ast/) | Python 隐式状态机提取器 / Python Implicit State Machine AST | `local_bridge` | `MIT` | 纯 Python AST 隐式状态机提取器：识别类中缠绕的 is_*/has_* 布尔标志组合，推导状态迁移候选并生成显式 Enum 状 |
| [`py-test-param-gen`](./py-test-param-gen/) | Pytest 参数化边界用例生成器 / Pytest Parametrize Skeleton Generator | `local_bridge` | `MIT` | 纯 Python AST 参数化测试骨架生成插件，根据函数签名与类型注解自动推导空值、空集合、数值极值与组合边界 pytest.mark |
| [`py-type-proto-gen`](./py-type-proto-gen/) | Python Protocol 接口提取器 / Python Protocol Stub Extractor | `local_bridge` | `MIT` | 纯 Python AST 鸭子类型与 typing.Protocol 接口提取器：从跨模块参数使用中推导所需属性、方法与下标契约，并生成 |
| [`py-type-stub-audit`](./py-type-stub-audit/) | Python 类型注解与存根审计器 / Python Type & Stub Auditor | `local_bridge` | `MIT` | 纯 Python AST 类型注解覆盖率与文档字符串审计插件，识别裸 Any 与未标注公共 API，校验模块阈值门禁，并生成 .pyi  |
| [`py-typing-strict`](./py-typing-strict/) | Python 严格类型检查就绪度审计 / Python Strict Typing Readiness | `local_bridge` | `MIT` | 纯 Python AST mypy/pyright 严格类型就绪度检查器：识别未标注函数、裸泛型容器、# type: ignore 注释 |
| [`runtime-env-doctor`](./runtime-env-doctor/) | 运行时环境诊断医生 / Runtime Env Doctor | `local_bridge` | `MIT` | 离线运行时快照健康检查工具，提供版本兼容矩阵校验、PATH 重复/缺失条目分析以及编码与区域设置诊断。 |
| [`sql-anti-pattern`](./sql-anti-pattern/) | SQL 查询反模式与索引破坏审计器 / SQL Query Anti-Pattern Linter | `cloud_mcp` | `MIT` | 离线 SQL 查询性能与正确性反模式审计插件，识别前导通配 LIKE、NOT IN 子查询陷阱、列上函数导致索引失效、SELECT DI |
| [`sql-cte-flatten`](./sql-cte-flatten/) | SQL CTE 清理与可读性审计器 / SQL CTE & Alias Cleaner | `cloud_mcp` | `MIT` | 离线 SQL 查询规范化与静态清理工具：识别未使用 CTE、重复连接、未引用表别名、冗余 DISTINCT/ORDER 组合，并生成可读 |
| [`sql-cte-material`](./sql-cte-material/) | SQL 查询复杂度与连接风险分析器 / SQL Query Complexity & Join QA | `cloud_mcp` | `MIT` | 离线 SQL 查询复杂度与连接风险分析器：识别笛卡尔积连接、多表扇出风险、不可下推谓词、深层子查询嵌套及 CTE 物化建议。 |
| [`sql-cte-recursive`](./sql-cte-recursive/) | SQL 递归 CTE 安全与环路审计器 / SQL Recursive CTE Safety Linter | `cloud_mcp` | `MIT` | 离线 SQL WITH RECURSIVE 递归查询安全与环路审计器：校验锚点与递归成员结构、终止深度守卫、UNION/UNION AL |
| [`sql-cte-refactor`](./sql-cte-refactor/) | SQL 子查询与 CTE 可读性重构器 / SQL CTE Readability Refactorer | `cloud_mcp` | `MIT` | 离线 SQL 子查询与 CTE 可读性重构插件，识别深层嵌套子查询、重复派生表、缺失别名与未使用 CTE，计算可维护性评分并生成 WIT |
| [`sql-ddl-diff-kit`](./sql-ddl-diff-kit/) | SQL 表结构差异与安全迁移工具 / SQL DDL Schema Diff Kit | `cloud_mcp` | `MIT` | 离线 SQL CREATE TABLE DDL 结构差异对比插件，比较 v1/v2 表、列类型、可空性、默认值与索引变化，警示破坏性改动 |
| [`sql-deadlock-lint`](./sql-deadlock-lint/) | SQL 事务锁顺序死锁检测器 / SQL Deadlock Order Linter | `cloud_mcp` | `MIT` | 多事务 SQL 锁顺序与死锁风险静态分析器：构建跨事务的表/行锁获取顺序图，检测反向加锁与环路死锁风险，并推荐统一规范的加锁顺序。 |
| [`sql-explain-coach`](./sql-explain-coach/) | SQL 执行计划诊断与索引顾问 / SQL Explain Plan Coach | `local_bridge` | `MIT` | 离线 SQLite/PostgreSQL/MySQL 执行计划（EXPLAIN）解析与索引顾问，识别全表扫描、高开销嵌套循环、临时排序、 |
| [`sql-grant-auditor`](./sql-grant-auditor/) | SQL 权限与角色审计器 / SQL Grant Privilege Auditor | `cloud_mcp` | `MIT` | 离线 SQL GRANT/REVOKE/ROLE 权限静态审计器：检测 PUBLIC 授权、WITH GRANT OPTION、通配符库 |
| [`sql-merge-lint`](./sql-merge-lint/) | SQL Upsert 与 Merge 幂等审计器 / SQL Upsert & Merge Linter | `cloud_mcp` | `MIT` | 离线 SQL UPSERT/MERGE/ON CONFLICT 幂等审计插件，识别非唯一冲突键、可空匹配键、自覆盖误写、缺失 updat |
| [`sql-partition-qa`](./sql-partition-qa/) | SQL 分区与裁剪顾问 / SQL Partition & Pruning QA | `cloud_mcp` | `MIT` | 离线 SQL 表分区与裁剪静态顾问：评估 RANGE/LIST/HASH 分区键、检测分区倾斜比、识别缺少分区裁剪条件的查询，并生成过期 |
| [`sql-rls-auditor`](./sql-rls-auditor/) | SQL 行级安全策略审计器 / SQL Row-Level Security Auditor | `cloud_mcp` | `MIT` | 离线 PostgreSQL 风格行级安全（RLS）审计器：检查 ENABLE/FORCE RLS 与 CREATE POLICY，识别  |
| [`sql-schema-normalize`](./sql-schema-normalize/) | SQL 表结构范式与反模式顾问 / SQL Schema Normalizer & Advisor | `cloud_mcp` | `MIT` | 离线关系型 DDL 范式与反模式审计插件，解析 CREATE TABLE 语句，识别缺失主键、未建索引外键、过宽表、EAV/多值列、可空 |
| [`sql-seed-generator`](./sql-seed-generator/) | SQL 确定性测试数据生成器 / SQL Seed Fixture Generator | `local_bridge` | `MIT` | 离线确定性 SQL 测试数据生成插件，解析 CREATE TABLE DDL 中的列类型、PK/FK/UNIQUE/CHECK/ENUM |
| [`sql-temporal-lint`](./sql-temporal-lint/) | SQL 时间查询与拉链表审计器 / SQL Temporal & SCD-2 Linter | `cloud_mcp` | `MIT` | 离线 SQL 时间与时序查询审计器：检测时间戳 BETWEEN 闭区间边界漏洞、无时区 NOW/LOCALTIMESTAMP 风险、夏令 |
| [`sql-type-safety`](./sql-type-safety/) | SQL 字段类型安全审计器 / SQL Type Safety Linter | `cloud_mcp` | `MIT` | 离线 SQL 表结构与查询类型安全静态检查器：识别金额使用 FLOAT、INT 主键溢出风险、过窄 VARCHAR、无时区时间戳及隐式  |
| [`sql-view-lineage`](./sql-view-lineage/) | SQL 视图血缘与刷新顺序分析器 / SQL View Lineage DAG | `cloud_mcp` | `MIT` | 离线 SQL VIEW 与物化视图依赖 DAG 分析器：提取视图血缘链、识别深度与扇入热点、检测循环引用，并计算拓扑刷新重建顺序。 |
| [`sql-window-lint`](./sql-window-lint/) | SQL 窗口函数与排序索引审计器 / SQL Window Function Linter | `cloud_mcp` | `MIT` | 离线 SQL 窗口函数分析插件，解析 OVER 子句中的分区/排序/窗口框架，识别缺失 ORDER BY、RANGE 隐式并列陷阱与冗余 |
| [`superai-persistent-terminal`](./superai-persistent-terminal/) | SuperAI 持久化终端会话管理器 / SuperAI Persistent Terminal | `local_bridge` | `MIT` | 净室工作区持久化终端状态管理器，支持高危命令拦截、敏感环境变量自动脱敏及无 shell 注入风险的 argv 安全执行。 |
| [`test-flake-triage`](./test-flake-triage/) | CI 测试抖动分析与分诊器 / Test Flake Triage | `local_bridge` | `MIT` | 离线 CI 测试抖动分析插件，解析 JUnit XML 与 pytest 报告，计算翻转率、失败熵、突发性、耗时离群值（MAD/z-sc |
