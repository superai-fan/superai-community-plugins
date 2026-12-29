# 10. 模型与账号接入 / Models & Account Access

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/10-models-accounts/`).

- **Official Category ID / 官方分类 ID**: `models-accounts`
- **Live Plugins / 收录插件数**: `78` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (78)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
| :--- | :--- | :--- | :--- | :--- |
| [`agent-handoff-spec`](./agent-handoff-spec/) | 多智能体交接契约校验器 / Agent Handoff Spec Validator | `cloud_mcp` | `MIT` | 离线多智能体委派交接契约校验器，支持允许边白名单、输入输出载荷校验、循环深度限制、升级规则审计与死胡同节点检测。 |
| [`agent-loop-guard`](./agent-loop-guard/) | 智能体循环与震荡熔断器 / Agent Loop & Thrash Guard | `hybrid` | `MIT` | 智能体动作轨迹循环与震荡检测器，识别完全重复调用、ABAB 往复震荡、错误重试风暴及零进展状态停滞，并输出停止或重规划干预指令。 |
| [`agent-mem-budget`](./agent-mem-budget/) | 智能体记忆分区预算器 / Agent Memory Budget Allocator | `hybrid` | `MIT` | 多轮智能体上下文分区预算分配器，协调系统指令、工具定义、检索文档、草稿区、历史对话与输出预留空间，支持动态溢出借用与利用率告警。 |
| [`agent-memory-gc`](./agent-memory-gc/) | 智能体记忆垃圾回收器 / Agent Memory GC Planner | `local_bridge` | `MIT` | 离线智能体会话记忆垃圾回收与压缩规划器，综合时效衰减、引用频次、目标关联度与 Token 体积在严格预算下决定保留、摘要或淘汰。 |
| [`agent-plan-verify`](./agent-plan-verify/) | 智能体计划 DAG 校验器 / Agent Plan DAG Verifier | `cloud_mcp` | `MIT` | 离线执行前智能体任务计划 DAG 校验器，检查目标覆盖率、前置条件与效果状态链、依赖环路、副作用步骤回滚缺失以及成本/时长预算上限。 |
| [`agent-policy-gate`](./agent-policy-gate/) | 智能体工具调用策略网关 / Agent Tool Policy Firewall | `hybrid` | `MIT` | 执行前智能体工具调用策略防火墙，强制校验工具与参数白名单、频率上限、破坏性操作二次确认，支持预演判定与结构化审计日志。 |
| [`agent-tool-sandbox`](./agent-tool-sandbox/) | 智能体工具调用沙盒回放器 / Agent Tool Dispatch Sandbox | `local_bridge` | `MIT` | 离线智能体工具调用沙盒回放测试器，基于 Mock 夹具重放多轮工具调用，断言调用顺序、参数不变量与步数/成本预算。 |
| [`agent-trace-audit`](./agent-trace-audit/) | 智能体执行轨迹审计器 / Agent Trace Auditor | `local_bridge` | `MIT` | 离线智能体执行轨迹与 Span 分析器，统计每步延迟、Token 与工具错误分布，检测重试死循环、冗余调用、孤立 Span 与上下文膨胀 |
| [`batch-api-packer`](./batch-api-packer/) | 批量 API 分片打包器 / Batch API JSONL Packer | `local_bridge` | `MIT` | 离线大模型 Batch API JSONL 打包与分片规划器，校验请求信封与唯一 custom_id，执行行数/字节/Token 分片上 |
| [`beam-search-sim`](./beam-search-sim/) | 束搜索与采样解码仿真器 / Beam Search & Sampling Simulator | `cloud_mcp` | `MIT` | 离线纯 Python Token 解码仿真器，在 Logit 矩阵上对比贪心、束搜索、Top-K、核采样 Top-P、Min-P、温度缩 |
| [`citation-halluc-qa`](./citation-halluc-qa/) | 引用溯源与幻觉核验器 / Citation & Grounding Verifier | `cloud_mcp` | `MIT` | 离线大模型回答与参考上下文忠实度核验器，检测编造数字/日期/实体、否定极性反转及缺失引用，并输出可解释的忠实度评分。 |
| [`context-compress`](./context-compress/) | 结构化上下文压缩器 / Extractive Context Compressor | `cloud_mcp` | `MIT` | 面向日志、Markdown 与技术文档的抽取式结构化上下文压缩器，折叠重复行与堆栈样板，同时在 Token 预算内保留标题、报错与关键指 |
| [`context-needle-qa`](./context-needle-qa/) | 大海捞针上下文评测器 / Context Needle Benchmark QA | `local_bridge` | `MIT` | 离线合成大海捞针（NIAH）长上下文基准生成与审计工具，支持确定性深度植入、关键词冲突检测、多针覆盖规划与召回率评分。 |
| [`cot-step-verifier`](./cot-step-verifier/) | 推理步骤一致性核验器 / Reasoning Step Verifier | `cloud_mcp` | `MIT` | 结构化推理步骤核验器，支持安全算术等式核对、单位一致性检查、循环重复步骤识别、前提引用校验、缺失结论检测与置信度校准分析。 |
| [`ctx-window-packer`](./ctx-window-packer/) | 上下文窗口装填器 / Context Window Packer | `hybrid` | `MIT` | 贪心与背包式上下文窗口装填引擎，在严格 Token 预算与输出预留空间下按优先级、依赖关系及分区上限装填系统指令、检索片段、工具定义与对 |
| [`dpo-loss-calc`](./dpo-loss-calc/) | DPO 偏好损失与边界计算器 / DPO Loss & Margin Calculator | `cloud_mcp` | `MIT` | 离线 DPO/IPO/SimPO-lite 偏好优化解析计算器，支持计算隐式奖励边界、KL-beta 敏感度、标签平滑、梯度权重与批量偏 |
| [`eval-bias-checker`](./eval-bias-checker/) | 评测偏差审计器 / Eval Bias Checker | `cloud_mcp` | `MIT` | 离线 LLM 评测集偏差审计器，检测位置交换翻转率、长度/啰嗦偏好相关性、裁判自偏好差值、拒答倾斜与置信度校准误差。 |
| [`eval-dataset-lint`](./eval-dataset-lint/) | 评测数据集质检审计器 / Eval Dataset Quality Auditor | `local_bridge` | `MIT` | 大模型黄金评测集质检审计器，检测重复提示词、类别/标签失衡、训练与测试集 n-gram 泄漏、空评分准则及长度偏态并输出可用性评分。 |
| [`eval-drift-monitor`](./eval-drift-monitor/) | 评测指标漂移监测器 / Eval Drift Change Detector | `cloud_mcp` | `MIT` | 评测基准时间序列漂移监测器，结合 CUSUM、滑动 z-score 与 Page-Hinkley 变点检测定位退化点，支持按标签切片分析 |
| [`eval-kappa-stats`](./eval-kappa-stats/) | 多标注者一致性统计器 / Eval Kappa Stats | `cloud_mcp` | `MIT` | 离线多标注者 LLM 裁判一致性统计工具，支持计算 Cohen's Kappa、Fleiss' Kappa、Krippendorff's |
| [`eval-pair-t-test`](./eval-pair-t-test/) | 成对评测显著性检验器 / Paired Eval Significance Tester | `cloud_mcp` | `MIT` | 成对大模型评测显著性检验器，提供二值通过/失败 McNemar 精确检验、配对 t 检验、Cohen's d 效应量、Bootstrap |
| [`eval-rubric-matrix`](./eval-rubric-matrix/) | 多维评分矩阵与校准器 / Eval Rubric Calibration Matrix | `cloud_mcp` | `MIT` | 多维度大模型评测评分矩阵与校准引擎，支持加权准则打分、多评审聚合、评分者一致性（一致率、Cohen's kappa、MAE）与宽松/严厉 |
| [`fallback-sla-sim`](./fallback-sla-sim/) | 多模型容灾 SLA 计算器 / LLM Failover SLA Simulator | `hybrid` | `MIT` | 解析式多模型可用性与容灾计算器，无需蒙特卡洛即可计算串并联可用性“几个九”、尾延迟上界、故障切换成本、限流溢出比例及最优分流权重。 |
| [`fewshot-exemplar-sel`](./fewshot-exemplar-sel/) | 少样本示例选择器 / Few-Shot Exemplar Selector | `hybrid` | `MIT` | 动态少样本示例选择器，结合 BM25 相关性、MMR 多样性与标签均衡策略，在严格 Token 预算内挑选示例并输出可解释评分与提示词块 |
| [`grammar-ebnf-lint`](./grammar-ebnf-lint/) | 受限解码文法检查器 / EBNF/GBNF Grammar Linter | `local_bridge` | `MIT` | 离线受限解码 EBNF/GBNF 文法检查器，解析产生式并检测未定义非终结符、不可达规则、直接/间接左递归及无界重复陷阱，同时生成合法样 |
| [`grpo-reward-calc`](./grpo-reward-calc/) | GRPO 组相对奖励计算器 / GRPO Reward Calculator | `cloud_mcp` | `MIT` | 离线 RLVR/GRPO 解析计算器，支持组相对优势归一化、零方差退化检测、裁剪代理损失、KL 散度惩罚与奖励作弊异常值识别。 |
| [`json-patch-stream`](./json-patch-stream/) | 流式残缺 JSON 预览解析器 / Partial JSON Stream Parser | `cloud_mcp` | `MIT` | 面向大模型 Token 流的增量残缺 JSON 解析器，自动闭合未完成的字符串、数组与对象以支持实时预览，并追踪补全进度与停滞片段。 |
| [`json-repair-diff`](./json-repair-diff/) | JSON 修复故障趋势追踪器 / JSON Repair Diff Tracker | `local_bridge` | `MIT` | 离线结构化输出故障分类追踪器，跨模型版本归类常见畸形 JSON 问题（代码围栏、截断、单引号、尾随逗号、类型偏差）并计算回归趋势差值。 |
| [`json-schema-tight`](./json-schema-tight/) | JSON Schema 严格化转换器 / JSON Schema Strict Tightener | `cloud_mcp` | `MIT` | JSON Schema 规范化、大模型严格模式转换与复杂度审计工具，支持补全 required、设置 additionalPropert |
| [`json-tree-pruner`](./json-tree-pruner/) | JSON 载荷预算裁剪器 / JSON Payload Budget Pruner | `cloud_mcp` | `MIT` | 面向大模型工具输出的 Token 预算 JSON 裁剪器，支持最大深度限制、数组首尾采样、长文本截断、优先键保留及裁剪前后的压缩统计。 |
| [`key-pool-rotator`](./key-pool-rotator/) | 凭据槽位轮换与隔离管理器 / Key Pool Rotator | `hybrid` | `MIT` | 仅处理不透明槽位 ID 与掩码提示的凭据池管理器，支持轮询/LRU/健康度轮换、冷却隔离、配额耗尽转移与审计日志（零真实密钥）。 |
| [`kv-cache-evict`](./kv-cache-evict/) | KV 缓存驱逐策略仿真器 / KV-Cache Eviction Simulator | `cloud_mcp` | `MIT` | 离线 KV 缓存驱逐策略解析仿真器，在严格 Token 预算下对比滑动窗口、注意力汇聚与重命中保留（H2O-lite）策略在注意力轨迹上 |
| [`kv-prefix-planner`](./kv-prefix-planner/) | KV 前缀缓存规划器 / KV Prefix Cache Planner | `hybrid` | `MIT` | 提示词缓存与 KV 前缀复用优化器，将多轮提示词划分为稳定前缀与动态后缀，定位破坏缓存命中的易变片段并估算 Token 与费用节省。 |
| [`llm-cost-forecaster`](./llm-cost-forecaster/) | 大模型月度费用预测器 / LLM Spend Forecaster | `cloud_mcp` | `MIT` | 基于场景的大模型负载月度预算预测器，建模输入/输出/缓存读取占比、流量增长曲线、多层级模型分流与月度 P50/P95 支出预测。 |
| [`llm-router-sim`](./llm-router-sim/) | 模型路由回放模拟器 / LLM Router Replay Simulator | `hybrid` | `MIT` | 确定性多模型路由策略负载回放模拟器，评估回退触发率、SLA 达标率、百万 Token 综合成本与质量下限合规度。 |
| [`local-llm-registry`](./local-llm-registry/) | 本地大模型目录与显存估算器 / Local LLM Registry | `local_bridge` | `MIT` | 支持 Ollama/GGUF/llama 元数据规范的本地模型目录工具，提供 Q4/Q8/FP16 显存占用估算、能力匹配与多源发现清单 |
| [`lora-param-calc`](./lora-param-calc/) | LoRA/QLoRA 参数显存计算器 / LoRA & QLoRA Parameter Calculator | `cloud_mcp` | `MIT` | 离线 LoRA/QLoRA/DoRA 微调资源计算器，支持估算可训练适配器参数量、AdamW/8-bit 优化器显存、激活重计算收益与训 |
| [`mcp-batch-planner`](./mcp-batch-planner/) | MCP 并发调用波次规划器 / MCP Concurrent Wave Planner | `cloud_mcp` | `MIT` | 并发 MCP 工具调用依赖 DAG 批处理器，分析读写资源集合，检测写写与读写冲突，编排安全并行执行波次并估算加速比。 |
| [`mcp-config-doctor`](./mcp-config-doctor/) | MCP 配置诊断器 / MCP Config Doctor | `local_bridge` | `MIT` | 离线 MCP 服务器配置校验与诊断工具，覆盖 stdio/sse/streamable_http 字段检查、硬编码凭证与高危参数检测、多 |
| [`mcp-err-normalizer`](./mcp-err-normalizer/) | MCP 错误码归一化器 / MCP Error Normalizer | `cloud_mcp` | `MIT` | 离线 MCP JSON-RPC 2.0 错误码校验与重试分类工具，支持归一化标准错误码、MCP 服务端错误码与自定义错误，输出重试标记、 |
| [`mcp-prompt-pack`](./mcp-prompt-pack/) | MCP 提示模板包校验器 / MCP Prompt Pack Validator | `cloud_mcp` | `MIT` | 离线 MCP `prompts` 模板库校验与打包导出器，支持检查参数定义、消息角色交替、占位符安全绑定、重名冲突与单模板体积上限。 |
| [`mcp-quota-planner`](./mcp-quota-planner/) | MCP 多租户配额容量规划器 / MCP Quota & Capacity Planner | `cloud_mcp` | `MIT` | 离线多租户 MCP 服务端并发、令牌桶、单工具成本与 SLA 余量容量规划器，支持噪邻隔离风险检测。 |
| [`mcp-tool-router`](./mcp-tool-router/) | MCP 工具意图路由器 / MCP Tool Intent Router | `hybrid` | `MIT` | 离线自然语言到 MCP 工具匹配与消歧器，结合 BM25、意图/参数关键词重叠与参数可提取度对候选工具排序，并给出置信度及次优差距告警。 |
| [`model-context-audit`](./model-context-audit/) | 长上下文衰减审计器 / Long-Context Risk Auditor | `cloud_mcp` | `MIT` | 长上下文“中间迷失”与上下文腐烂风险分析器，度量关键指令埋深、段落重复率、近因偏差暴露与注意力锚点密度，并生成重排优化方案。 |
| [`model-eval-elo`](./model-eval-elo/) | 模型盲测 Elo 排行榜引擎 / Model Elo Leaderboard Engine | `cloud_mcp` | `MIT` | 成对盲测 Elo 与 Bradley-Terry 排行榜计算器，输出模型评分、胜负平矩阵、Bootstrap 置信区间与区分候选模型所需 |
| [`model-latency-bench`](./model-latency-bench/) | 大模型延迟与吞吐基准评测器 / Model Latency Bench | `hybrid` | `MIT` | 基于采样数据或可插拔运行器的大模型 TTFT、TPS、p50/p95/p99 延迟与可靠性基准评测器，支持排序、SLA 校验与 Mark |
| [`model-quant-est`](./model-quant-est/) | 模型量化与显存估算器 / LLM VRAM & Quantization Estimator | `cloud_mcp` | `MIT` | 解析式大模型显存、GQA KV-Cache 与吞吐估算器，覆盖 FP16/BF16/INT8/INT4/Q4_K_M 权重体积、GPU  |
| [`model-route-policy`](./model-route-policy/) | 模型路由策略引擎 / Model Routing Policy Engine | `hybrid` | `MIT` | 多模型能力、成本与延迟路由策略引擎，支持硬约束筛选、多维度软权重评分、回退链生成与批量负载成本节省模拟。 |
| [`moe-routing-calc`](./moe-routing-calc/) | MoE 专家路由计算器 / MoE Routing Calculator | `cloud_mcp` | `MIT` | 离线混合专家（MoE）解析计算器，支持计算激活与总参数量、辅助负载均衡损失、专家容量因子丢包仿真以及显存带宽需求估算。 |
| [`openai-failover-gw`](./openai-failover-gw/) | OpenAI 兼容多网关故障转移路由器 / OpenAI Failover Gateway | `hybrid` | `MIT` | OpenAI 兼容多网关故障转移路由器，提供健康度评分、熔断状态机、权重/优先级选路、重试退避计划与可插拔传输层模拟。 |
| [`prompt-ab-design`](./prompt-ab-design/) | 提示词 A/B 功效规划器 / Prompt A/B Power Designer | `cloud_mcp` | `MIT` | 离线 LLM 提示词 A/B 实验功效分析与样本量规划器，支持配对/独立样本 MDE、Holm/Bonferroni 多重假设校正与 O |
| [`prompt-ab-harness`](./prompt-ab-harness/) | 提示词 A/B 评测工具 / Prompt A/B Eval Harness | `local_bridge` | `MIT` | 离线提示词模板 A/B 对比与评测工具，支持参数化渲染候选变体、按确定性评分准则打分，并计算胜平负矩阵与配对符号检验统计量。 |
| [`prompt-chain-eval`](./prompt-chain-eval/) | 提示词链评估器 / Prompt Chain Evaluator | `cloud_mcp` | `MIT` | 离线多步提示词链流水线仿真器，支持中间变量契约校验、错误传播建模、累计截断损耗分析与步骤耗时/成本瀑布图计算。 |
| [`prompt-cost-tree`](./prompt-cost-tree/) | 提示词成本归因树 / Prompt Cost Attribution Tree | `cloud_mcp` | `MIT` | 离线层级化提示词与智能体 Token/成本归因树，按系统提示、工具定义、RAG、子智能体与重试汇总成本占比并输出高收益剪枝杠杆。 |
| [`prompt-diff-viewer`](./prompt-diff-viewer/) | 提示词版本差异分析器 / Prompt Version Diff Viewer | `cloud_mcp` | `MIT` | 提示词模板版本差异与风险分析器，对比前后修订中的约束增删、护栏规则丢失、变量占位符不一致、语气变化与 Token 增量。 |
| [`prompt-inject-vec`](./prompt-inject-vec/) | LLM 防御覆盖率评分器 / LLM Defense Coverage Scorecard | `local_bridge` | `MIT` | 离线防御型 OWASP-LLM 鲁棒性控制项目录与防御覆盖率评分器，仅提供防御清单与配置审计（零攻击载荷），用于识别缺失护栏层并生成 Q |
| [`prompt-locale-qa`](./prompt-locale-qa/) | 多语言提示词包一致性检查器 / Multilingual Prompt Pack QA | `cloud_mcp` | `MIT` | 多语言提示词包一致性审计器，对比 EN/ZH/JA/ES/DE 等变体的占位符一致性、约束否定极性漂移、禁用词泄漏与 Token 膨胀倍 |
| [`prompt-minify-kit`](./prompt-minify-kit/) | 提示词与 Schema 精简器 / Prompt & Schema Minifier | `cloud_mcp` | `MIT` | 无损/近无损提示词与 JSON Schema 精简器，去除冗余空白、注释与装饰性 Markdown 噪声，并输出精确 Token 与字节 |
| [`prompt-schema-adapt`](./prompt-schema-adapt/) | 多厂商提示词与工具调用协议适配器 / Prompt Schema Adapter | `cloud_mcp` | `MIT` | 跨 OpenAI、Anthropic、Gemini 与归一化协议的消息及工具调用载荷转换器，内置参数裁剪与安全校验。 |
| [`prompt-template-qa`](./prompt-template-qa/) | 多格式提示词模板检查器 / Prompt Template Static QA | `cloud_mcp` | `MIT` | 多格式提示词模板检查器，兼容 {var}、{{var}} 与 $var 语法，检测括号失衡、缺失或冗余变量、未转义输入槽位、重复指令并估 |
| [`prompt-var-binder`](./prompt-var-binder/) | 提示词变量绑定校验器 / Prompt Variable Binder | `cloud_mcp` | `MIT` | 强类型提示词模板注册表与变量绑定校验器，支持 str/int/list/enum/max_len 槽位约束、确定性转义以及缺失或未使用占 |
| [`provider-error-map`](./provider-error-map/) | 模型错误映射与重试器 / Provider Error Classifier | `cloud_mcp` | `MIT` | 统一大模型服务商 HTTP 与 API 错误分类器，支持归一化 OpenAI、Anthropic、Gemini 与本地服务错误载荷，解析 |
| [`quant-awq-calc`](./quant-awq-calc/) | 权重量化误差仿真器 / Quantization Error Simulator | `cloud_mcp` | `MIT` | 离线权重与 KV 量化误差解析仿真器，对比 RTN、分组 INT4、NF4-lite 与 FP8（E4M3-lite）在合成分布上的 M |
| [`rag-chunk-eval`](./rag-chunk-eval/) | RAG 分块策略评测器 / RAG Chunking Evaluator | `cloud_mcp` | `MIT` | 离线 RAG 分块策略评测基准，支持评估答案片段完整性、边界截断率、重叠上下文膨胀度，并对比固定长度、句子与段落分块以推荐最优窗口与重叠 |
| [`rag-chunk-rerank`](./rag-chunk-rerank/) | RAG 片段重排引擎 / RAG Chunk Reranker | `cloud_mcp` | `MIT` | 离线 RAG 检索片段重排引擎，融合 BM25、精确短语加权、查询词覆盖率、位置偏置与 MMR 多样性惩罚，并输出可解释的得分拆解。 |
| [`rate-limit-governor`](./rate-limit-governor/) | 双维 RPM/TPM 限流与公平调度器 / Rate Limit Governor | `hybrid` | `MIT` | 双维 RPM 与 TPM 令牌桶/滑动窗口限流控制器，支持租户配额、突发控制、Retry-After 计算与 Jain 公平性指标。 |
| [`schema-enum-guard`](./schema-enum-guard/) | 枚举与受限值规范化器 / Schema Enum Value Guard | `cloud_mcp` | `MIT` | 大模型受限值与枚举规范化器，校验提取字段是否满足允许枚举、正则与别名映射，支持大小写与拼写漂移模糊归并并标记域外幻觉值。 |
| [`speculative-dec`](./speculative-dec/) | 投机解码加速比计算器 / Speculative Decoding Calculator | `cloud_mcp` | `MIT` | 离线投机解码加速比解析计算器，基于草稿接受率 alpha、草稿步长 gamma 与开销比建模单步期望产出 Token、净加速比与盈亏平衡 |
| [`stream-sse-parser`](./stream-sse-parser/) | SSE 流式分片解析器 / SSE Stream Delta Parser | `cloud_mcp` | `MIT` | Server-Sent Events (SSE) 分片流重组与大模型增量归一化器，支持解析任意拆分帧、重组文本与工具调用增量，并检测丢帧 |
| [`structured-out-eval`](./structured-out-eval/) | 结构化输出评测器 / Structured Output Evaluator | `cloud_mcp` | `MIT` | 离线大模型结构化输出评测与漂移追踪器，支持按目标 Schema 与期望字段对 JSON、YAML 子集与 CSV 响应打分，并对比多轮运 |
| [`system-prompt-lint`](./system-prompt-lint/) | 系统提示词静态检查器 / System Prompt Quality Linter | `cloud_mcp` | `MIT` | 系统提示词清晰度、冲突与边界静态检查器，检测自相矛盾指令、缺失输出格式说明、模糊措辞、不可信输入分隔缺失及过长膨胀并生成精简清单。 |
| [`token-bpe-trainer`](./token-bpe-trainer/) | BPE 分词器训练与评测器 / Token BPE Trainer | `local_bridge` | `MIT` | 离线纯 Python 字节级 BPE 分词器训练与编解码工具，可从样例语料学习合并规则、评估分词肥力与压缩率，并对比不同词表规模效果。 |
| [`tool-arg-fuzz-qa`](./tool-arg-fuzz-qa/) | 工具参数边界测试生成器 / MCP Tool Boundary QA Generator | `local_bridge` | `MIT` | MCP 工具参数 JSON Schema 边界与负向测试用例生成器，自动合成合法、缺必填、错类型、枚举越界及数值边界载荷，并评估处理器报 |
| [`tool-call-repair`](./tool-call-repair/) | 工具调用 JSON 修复器 / Tool Call JSON Repair | `cloud_mcp` | `MIT` | 离线大模型 JSON 与工具调用参数修复引擎，支持剥离代码块围栏、修复常见语法缺陷、按 JSON Schema 强转类型并输出修复日志与 |
| [`tool-chain-budget`](./tool-chain-budget/) | 智能体调用链预算预测器 / Agent Tool Chain Budgeter | `cloud_mcp` | `MIT` | 多步智能体工具调用预算与复合增长预测器，建模步数、每跳上下文膨胀、重试倍率、循环上限并执行成本与延迟封顶校验。 |
| [`tool-desc-optimizer`](./tool-desc-optimizer/) | 工具描述清晰度优化器 / MCP Tool Spec Optimizer | `cloud_mcp` | `MIT` | MCP 工具描述与参数 Schema 清晰度检查器，检测模糊措辞、冗余膨胀、缺失类型/枚举说明与跨工具词法混淆，并生成节省 Token  |
| [`tool-param-infer`](./tool-param-infer/) | 工具参数槽位推断器 / Tool Parameter Inferrer | `cloud_mcp` | `MIT` | 离线自然语言到结构化 MCP 参数的槽位填充器，基于确定性正则、实体、日期、数值、布尔与枚举规则抽取参数，并输出置信度与缺失必填项追问提 |
| [`tool-spec-migrate`](./tool-spec-migrate/) | 跨厂商工具规范转换器 / Multi-Vendor Tool Schema Converter | `cloud_mcp` | `MIT` | 多厂商工具定义转换器，在 OpenAI Chat/Responses、Anthropic Tools、Gemini FunctionDe |
