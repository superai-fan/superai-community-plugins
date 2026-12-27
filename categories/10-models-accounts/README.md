# 10. 模型与账号接入 / Models & Account Access

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/10-models-accounts/`).

- **Official Category ID**: `models-accounts`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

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
