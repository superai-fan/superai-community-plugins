# 06. 记忆 / Memory

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/06-memory/`).

- **Official Category ID**: `memory`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`b-tree-page-sim`](./b-tree-page-sim/) | B+树与LSM存储模拟器 / B+-Tree vs LSM Storage Simulator | `local_bridge` | `MIT` | 纯 Python B+ 树与 LSM 树存储引擎模拟器，支持页分裂模拟、分层与分级合并、写/读/空间放大分析、参数扫描与基于负载特征的选 |
| [`bkt-mastery-sim`](./bkt-mastery-sim/) | 贝叶斯知识追踪器 / BKT Skill Mastery Estimator | `cloud_mcp` | `MIT` | 贝叶斯知识追踪（BKT）技能掌握度评估工具，支持作答序列后验更新、达标练习次数预测、网格搜索参数拟合、拟合优度评估与多技能练习看板。 |
| [`bloom-filter-lab`](./bloom-filter-lab/) | 布隆与计数布隆过滤器实验器 / Bloom Filter Lab | `local_bridge` | `MIT` | 纯 Python 布隆与计数布隆过滤器工具包，按目标误判率计算最优位数组长度 m 与哈希数 k，支持插入、删除、查询、实测误判率与容量余 |
| [`bloom-quotient`](./bloom-quotient/) | 商过滤器概率集合 / Quotient Filter Memory Set | `local_bridge` | `MIT` | 纯 Python 轻量商过滤器（Quotient Filter）概率集合工具，支持商/余数分槽、三元数据位管理、簇碎片统计、免重哈希有序 |
| [`bm25-hybrid-recall`](./bm25-hybrid-recall/) | BM25 混合记忆检索器 / BM25 Hybrid Recall | `local_bridge` | `MIT` | 纯 Python 混合记忆检索插件，支持中英文双语分词、BM25 与字符 n-gram 及标签加权的 RRF 融合排序、时间衰减、分数解 |
| [`bm25f-field-index`](./bm25f-field-index/) | BM25F多字段加权索引 / BM25F Multi-Field Search Index | `local_bridge` | `MIT` | 纯 Python 多字段 BM25F 加权记忆搜索引擎，支持中英文双语与二元分词、分字段长度归一化与饱和控制、词项级得分拆解、字段权重调 |
| [`chunk-overlap-lab`](./chunk-overlap-lab/) | RAG 文档分块重叠实验器 / Chunk Overlap Lab | `cloud_mcp` | `MIT` | RAG 文档分块与重叠优化插件，提供定长词元、句子边界、Markdown 标题感知与递归分隔四种分块策略，并对比块大小分布、标题保留率、 |
| [`citation-graph-qa`](./citation-graph-qa/) | 知识引用图谱分析器 / Citation Graph QA | `cloud_mcp` | `MIT` | 笔记与知识引用图谱分析插件，支持计算 PageRank、HITS-lite 枢纽与权威得分、共引相似度配对、循环引用环路检测以及核心基石 |
| [`concept-map-bridge`](./concept-map-bridge/) | 跨文档概念桥接分析器 / Concept Map Bridge | `cloud_mcp` | `MIT` | 跨文档共享概念连接与桥接词分析插件，构建文档-概念二部矩阵，识别连接不同主题簇的桥接概念，统计主题覆盖率并推荐最短阅读路径。 |
| [`concept-prereq-dag`](./concept-prereq-dag/) | 知识前置依赖规划器 / Concept Prerequisite DAG Planner | `cloud_mcp` | `MIT` | 学习与记忆知识前置依赖 DAG 规划工具，支持最小拓扑学习路径计算、可学与阻塞概念识别、根因知识缺口诊断、按工时排期与课程环路审计。 |
| [`context-anchor-idx`](./context-anchor-idx/) | 长文档锚点跳转索引器 / Context Anchor Idx | `cloud_mcp` | `MIT` | 长文档地标、章节与实体锚点索引插件，构建紧凑跳转表骨架以支持选择性阅读，估算相对全文读取的 token 节省率并支持按锚点精准取段。 |
| [`context-pin-vault`](./context-pin-vault/) | 置顶上下文保险库 / Context Pin Vault | `local_bridge` | `MIT` | 支持全局与项目作用域的置顶事实保险库，提供优先级排序与 Token 预算上下文打包。 |
| [`cuckoo-filter-lab`](./cuckoo-filter-lab/) | 布谷鸟过滤器实验室 / Cuckoo Filter Simulator Lab | `local_bridge` | `MIT` | 纯 Python 布谷鸟过滤器概率集合模拟器，支持指纹插入、查询与删除、踢出重定位统计、负载因子压测、容量规划及与布隆过滤器的误判率对比 |
| [`dedupe-simhash-lab`](./dedupe-simhash-lab/) | SimHash 与 MinHash 近重复去重器 / Dedupe SimHash Lab | `local_bridge` | `MIT` | 纯 Python SimHash 与 MinHash/LSH 近重复记忆检测器，支持中英文 n-gram 切分、64 位指纹与汉明距离、 |
| [`entity-alias-vault`](./entity-alias-vault/) | 实体规范化与别名解析库 / Entity Alias Vault | `local_bridge` | `MIT` | 实体规范化与别名解析插件，支持 Jaro-Winkler、Levenshtein 与词元 Jaccard 模糊聚类、确定性规范 ID 分 |
| [`episodic-gap-find`](./episodic-gap-find/) | 情景记忆缺口与冗余分析器 / Episodic Gap Find | `local_bridge` | `MIT` | 情景记忆时间线覆盖与冗余分析插件，检测静默时间缺口、突发重复簇、缺失上下文要素（谁/何事/何地/结果）及标签漂移，并推荐记忆整合窗口。 |
| [`episodic-timeline`](./episodic-timeline/) | 情景记忆时间线 / Episodic Timeline Journal | `local_bridge` | `MIT` | 按时间顺序记录的情景记忆日志工具，支持时间范围检索与每日/每周摘要汇总。 |
| [`fact-conflict-merge`](./fact-conflict-merge/) | 记忆事实冲突消解器 / Fact Conflict Merge | `hybrid` | `MIT` | 记忆事实冲突检测与消解插件，支持 SPO 三元组归一化、别名去重、直接值冲突、时间覆盖与互斥谓词检测，提供多种合并策略并输出规范化事实与 |
| [`fact-expiry-audit`](./fact-expiry-audit/) | 易变记忆事实保鲜度审计器 / Fact Expiry Audit | `local_bridge` | `MIT` | 易变记忆事实保鲜度与 TTL 审计插件，将事实分为临时、版本化、策略与稳定四类，识别过期与临期记录，生成续期复核队列并计算整体保鲜度得分 |
| [`fenwick-2d-grid`](./fenwick-2d-grid/) | 二维树状数组前缀网格 / 2D Fenwick Prefix Grid | `local_bridge` | `MIT` | 纯 Python 二维树状数组（Fenwick/BIT）与坐标压缩稀疏前缀和矩阵，支持单点更新、对数级子矩形求和与密度查询、热点窗口挖掘 |
| [`flashcard-leech-qa`](./flashcard-leech-qa/) | 闪卡顽固词检测器 / Flashcard Leech Detector | `local_bridge` | `MIT` | 间隔重复顽固卡片（Leech）检测与牌组质检工具，支持识别反复遗忘卡片、聚簇薄弱主题、发现易混淆干扰卡对，并生成拆分、对比提示与助记修复 |
| [`graph-community-iq`](./graph-community-iq/) | 知识图谱社区发现分析器 / Graph Community IQ | `cloud_mcp` | `MIT` | 纯 Python 知识图谱社区发现工具包，采用确定性标签传播与模块度评分将实体划分为高内聚簇，识别跨社区桥接边并输出集群结构摘要。 |
| [`graph-path-recall`](./graph-path-recall/) | 知识图谱路径联想召回器 / Graph Path Recall | `local_bridge` | `MIT` | 轻量级知识图谱遍历与联想召回引擎，支持无权/加权最短路径查询、个性化 PageRank 扩散激活召回、k 跳邻域子图提取以及枢纽与桥接节 |
| [`hll-theta-sketch`](./hll-theta-sketch/) | Theta草图基数估计器 / Theta Sketch Cardinality Engine | `local_bridge` | `MIT` | 纯 Python Theta Sketch 基数估计引擎，支持精确到采样模式自动切换、草图级并集/交集/差集运算、Jaccard 相似度 |
| [`hnsw-lite-index`](./hnsw-lite-index/) | 轻量分层近似近邻索引器 / HNSW Lite Index | `local_bridge` | `MIT` | 纯 Python 轻量分层邻近图近似近邻索引器 (HNSW/NSW-lite)，支持余弦与 L2 向量建图检索、度数 M 与搜索宽度 e |
| [`hypergraph-mem`](./hypergraph-mem/) | 超图多元关系记忆库 / Hypergraph N-Ary Memory Store | `cloud_mcp` | `MIT` | 纯 Python 超图多元关系记忆库，支持多实体事件超边建模、星形与团展开图转换、共现关联检索、度分布与基数统计以及最短超路径查询。 |
