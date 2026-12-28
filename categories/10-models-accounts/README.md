# 10. 模型与账号接入 / Models & Account Access

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/10-models-accounts/`).

- **Official Category ID**: `models-accounts`
- **Live Plugins in This Category**: `52` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (52)

| Plugin | Name | Mode | License | Summary |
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
