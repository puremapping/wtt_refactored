# 开源智能体编排框架/服务与本项目对话编排的相容性

日期：2026-12-24  
范围：联网调研及仓库只读审阅；不立项、不替代架构决策。  
执行边界：没有运行命令、安装依赖、启动服务、调用模型服务或派生代理；仅写本报告。

## 1. 结论

**能承载，不等于值得替换。推荐主对话维持现有 Python 编排，机构运行时继续保持可选 HTTP 插槽。**

| 层面 | 建议 | 理由 |
|---|---|---|
| 主对话编排 | **不整体采用；仅借鉴局部** | LangGraph、Pydantic Graph、CrewAI Flows、Haystack Pipeline 等显式流程可以满足现有约束；但两阶段调用、证据校验、工具过滤、地区规则仍须项目代码实现。当前没有足够的长任务恢复、动态拓扑或人工暂停需求来抵消迁移成本 |
| 机构智能体运行时 | **保留并复用现有 `RegionAgent`，允许机构自主选型** | 机构可自行运行 LangGraph/Dify/Coze 等，平台仅经 HTTP 适配。与 D-004 相容；不把这些运行时加入项目默认安装与部署 |
| 自主循环/群聊/handoff 直接接管主对话 | **明确不采用该用法** | 调用次数、工具执行、委派和结束条件可能由模型决定，不能直接替代顺序敏感且受服务端规则裁决的流程 |
| Dify/Coze 等成为平台必装服务 | **明确不采用** | 增加独立服务、数据库与运维面；违反当前不打包第三方运行时的决策。Dify 还存在多租户附加许可条件 |
| 局部改进 | **建议先评估阶段追踪、策略钩子、测试外呼总闸** | 无需框架即可获得可理解性、顺序回归和故障定位收益；先不引入持久化检查点或外部追踪服务 |

**必须避免的误判：**
- 不能说“所有 agent 框架都与两次调用冲突”。显式代码编排通常可以满足，冲突的是具体默认模式和错误接法。
- 不能说“用了图运行时就把约束交给模型”。图节点及边仍由代码定义时，与“模型表达、代码约束”相容。
- 不能把“调用机构自己的 Dify endpoint”视为“平台运营 Dify 多租户”。许可适用需按实际部署和 workspace 模型判断。

## 2. 方法、子问题与证据边界

拆分为六个问题：①库/平台分别有哪些；②哪些抽象能保留现有顺序；③硬校验和副作用应放哪里；④依赖与部署成本；⑤有哪些可单独提取的做法；⑥主对话和机构运行时是否应不同决策。

证据分三类：
1. **仓库原文观察**：读取项目代码、测试与决策记录；没有执行测试，因此不称为“本次实测”。
2. **一手在线来源**：官方文档、LICENSE、仓库 README、GitHub 元数据与 PyPI JSON。常规 websearch 返回 HTTP 429，改用官方页面抓取及 GitHub 仓库检索补证。
3. **项目适配推断**：成本、收益、迁移风险均为推断，不写成性能基准。

维护数据是本次工具返回的时点快照，没有固定到 commit。最后推送可能是文档/机器人提交，不能单独证明维护质量。依赖只读取元数据，**未做真实依赖求解、安装、内存/冷启动/镜像体积测量**。GitHub 部分请求遭 403；异常计数不参与结论。

## 3. 项目真实基线：先纠正“严格两次”的歧义

### 3.1 代码中的实际顺序

只读来源：
- `app/services/conversation/orchestrator.py:96–265`
- `app/services/conversation/policies.py`
- `app/services/conversation/routing.py`
- `app/services/agent_runtime.py`
- `app/services/agent_protocols.py`
- `app/routers/chat.py:105–130`
- `app/services/llm.py:52–66`
- `tests/test_orchestrator.py:16–67`

主路径：

```text
载入会话、追加原话
→ json_chat 抽取
→ 证据校验、占位词清洗、画像合并
→ ready、可选 guidance 决策
→ chat_raw 回复候选（允许提出 tool_calls）
→ 工具名/参数/用户意图过滤
→ 必要时去掉 tools 再问一次
→ 基于最新画像计算 blocked
→ 按原话城市、已发布机构、无本地行程意图等条件尝试委派
→ 反向补齐工具提案
→ 数据边界最终处理
→ 空回复/guided 兜底
→ 保存会话、返回经过裁决的工具提案
```

**“两次独立调用”是两个必经阶段，不是所有路径恰好两个网络请求：**
- `orchestrator.py:181–191` 在工具被过滤且没有正文时，有额外无 tools 重问。
- `llm.py:52–66` 的 JSON 强制格式失败回退可能增加请求。
- 成功机构委派会额外调用 `RegionAgent.answer()`；内建实现也会请求模型。

因此迁移应保证“抽取与回复不合并、不并行、合并先于回复”，同时保留受控的既有例外；不能简单设 `max_turns=2` 代替契约。

### 3.2 六项适配判据

| 判据 | 必须保留的内容 |
|---|---|
| C1 两阶段独立调用 | 抽取与回复使用独立请求、独立消息构造；抽取不得混入 assistant 历史 |
| C2 顺序 | 清洗/证据校验/画像合并先于回复上下文、ready、强制补调与边界读取 |
| C3 硬校验时机 | 工具提案在执行前白名单/参数/意图过滤；最终输出前边界和兜底；不能只在事后检查答案 |
| C4 确定性 | 聚类、TSP、区域收敛、预算剪枝、排除项保持现有算法；框架只调函数，不让模型排序 |
| C5 地区路由有限授权 | 从本轮原话解析城市并匹配已发布机构；生成/修改行程不委派；外部失败/空回/degraded 保留本地候选 |
| C6 离线与隔离 | FakeLLM/模拟 HTTP、临时测试库、禁止默认外呼；不意外启动模型、检索、嵌入或追踪服务 |

**关键执行边界：** 编排层返回的 `tool_calls` 是提案，实际行程生成在 router 后续执行；修改只返回 proposal 等待用户确认。不能把行程函数直接注册成框架工具，任由 Runner 自动执行。

治理来源：`docs/decisions.md` D-002/003/004/006/009；`.specify/memory/constitution.md` 原则 II/III/IV 与附加约束。宪法文件头部仍标注“等待人工审阅确认”，正文同时写有 Ratified 日期；本报告不裁定该治理状态，按任务给定约束从严评估。

## 4. 方案盘点

下表“活跃”仅表示本次元数据返回近期推送，并非 SLA 或质量认证。`库`通常可嵌入现有 FastAPI 进程；“另有 server/云产品”不代表库本身必须启动这些服务。

### 4.1 库形态

| 项目 | 许可及维护快照 | 主要抽象、部署形态 | 与本项目相关性 |
|---|---|---|---|
| **LangGraph** | MIT；返回推送 12-22，活跃 | `StateGraph`、显式状态/边、条件路由、子图、interrupt、检查点、回放；进程内库，可选独立 Agent Server、LangSmith | 显式控制流候选中最匹配；不要求改用 LangChain 的模型接口 |
| **LangChain** | MIT；12-24 | `create_agent` 工具循环、模型/工具中间件、记忆；agent 建立在 LangGraph 上 | 中间件分类可借鉴；默认循环不是现有管线 |
| **Pydantic AI / pydantic-graph** | MIT；12-24 | 类型化输入输出、依赖注入、agent；独立 `pydantic-graph` 提供状态机/图，不依赖 `pydantic-ai`；测试模型及可选 Logfire | 测试禁外呼总闸值得借鉴；小图包可做未来备选 |
| **OpenAI Agents SDK** | MIT；12-24 | Agent/Runner、工具、handoff、input/output/tool guardrail、sessions、tracing；进程内 | 支持代码顺序编排，但默认 Runner 自动循环、工具执行、handoff 需严格收口 |
| **CrewAI** | MIT；12-24 | Crew 角色协作/层级委派；**Flows** 是另一路显式事件流、state、router、可选 SQLite 持久化 | 必须区分 Crew 与 Flow；Flow 能表达本流程，不应一概判为冲突 |
| **Microsoft Agent Framework（MAF）** | MIT；12-24 | Python/.NET 图工作流、顺序/并发/handoff/群聊、托管与检查点相关能力 | AutoGen 官方迁移方向；可表达流程，当前无 Microsoft 栈需求驱动迁移 |
| **AutoGen** | 代码包 MIT、文档许可须分看；仓库本次返回 archived | 事件驱动、多 agent、群聊、工具、状态；历史库/Studio | 官方 README 表示不再维护、指向 MAF；不选为新增关键依赖 |
| **AgentScope** | Apache-2.0；12-24；当前仓库为 `agentscope-ai/agentscope` | agent、消息协作/pipeline、记忆、工具与可观测；库，运行部署组件另选 | 可以外层顺序编排；消息协作不是本项目所缺 |
| **Haystack** | Apache-2.0；12-23 | Component/Pipeline 图、分支/循环、显式数据连接、路由、序列化、追踪 | 普通组件可包装现有代码；偏 RAG 场景，现状收益低 |
| **LlamaIndex** | MIT；12-22 | 事件工作流、agent、路由、工具、记忆与数据/RAG 连接 | Workflows 能实现；当前无文档检索编排需求驱动替换 |
| **Agno** | Apache-2.0；12-23 | Agent/Team；Workflow 的 Step/Parallel/Loop/Condition/Router；数据库、记忆、hooks、tracing；可选 AgentOS | Workflow 与纯函数可实现；Team 不应接管地区裁决 |
| **Semantic Kernel** | MIT；12-21 | Kernel/plugins、模型/工具、agent、过滤器/流程；.NET/Python | 可外层代码编排；Python 包依赖面与当前需求不匹配 |
| **smolagents** | Apache-2.0；12-24 | CodeAgent / 工具循环、托管 agent；代码执行器可本地或隔离 | 不采用模型产出代码来执行行程或策略；若只用模型接口则多一层包装 |
| **Mastra** | 非 `ee/` 主体 Apache-2.0；`ee/` 单独许可；12-24 | TypeScript agent/workflow、工具、记忆、存储、追踪 | TS 生态；若作为 Python 后端核心通常增加 Node 服务/桥接，不适合作为直接库替换 |

**补充服务型记忆方案 Letta**：本次仓库返回 Apache-2.0、最后推送 10-18；核心是持久化状态/记忆，而不是固定调用阶段。可视为机构外部服务的候选，不建议拿长期记忆替代带证据校验的 `Conversation.profile`。本次未核实其当前全部部署依赖。

### 4.2 服务／可视化平台形态

这里将常被一起比较的源码可用产品也列出，但**不把所有项目都称为 OSI 开源**。

| 产品 | 许可与维护快照 | 部署、典型抽象 | 对项目的判断 |
|---|---|---|---|
| **Dify** | 修改版 Apache-2.0，附多租户与前端标识条件；12-24 活跃 | 独立 web/API/worker、数据库、Redis、sandbox/plugin 等；工作流图、条件/代码节点、agent/工具、记忆、运行日志、API | 技术上能串两个 LLM 节点和代码校验；不能作为项目必装运行时；平台经营多个 workspace 的许可须确认 |
| **Coze Studio** | Apache-2.0；返回最后推送 07-29，维护活跃度偏低 | Go/TS 独立平台，工作流、agent/插件/知识库、发布和 API；compose 含多项基础设施 | 机构自部署可选；不打包。长期维护、镜像与接口兼容需复核 |
| **Langflow** | MIT；12-24 | Python 可视化图、组件、agent、API；独立服务/容器，非必须依附云 | 能自定义组件实现顺序；不因是 Python 就建议挂入主站，内部生命周期/依赖需额外维护 |
| **Flowise** | 本次 README 明示 archived；目录许可未完整独立复核，不把 GitHub `NOASSERTION` 当许可 | Node 可视化流程、agent、API、记忆/追踪 | 不选新运行时；历史流程可研究但不据此接管生产 |
| **n8n** | Sustainable Use + 企业许可部分，fair-code、非 OSI；12-24 活跃 | 独立 Node 服务/容器，通用工作流、条件/代码节点、HTTP/AI agent、执行记录 | 能编流程，但对外托管/嵌入用途存在许可边界；不作为本项目底座 |
| **RAGFlow** | Apache-2.0；12-24 | 独立检索/RAG 与 agent 平台、图、数据源/工具、运行记录 | 当前问题不是检索平台，不推荐为主对话引入；依赖细节未完整核验 |

### 4.3 一手来源索引

核心文档：
- [LangGraph 概览](https://docs.langchain.com/oss/python/langgraph/overview)：明确支持手写确定性节点与模型节点混排，不强制固定 agent 架构。
- [LangGraph graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)、[检查点](https://docs.langchain.com/oss/python/langgraph/checkpointers)、[持久化](https://docs.langchain.com/oss/python/langgraph/persistence)、[测试](https://docs.langchain.com/oss/python/langgraph/test)。
- [LangChain 中间件](https://docs.langchain.com/oss/python/langchain/middleware/overview)：模型/工具前后及包装钩子；中间件仍运行在编译图内部。
- [Pydantic Graph 文档原文](https://raw.githubusercontent.com/pydantic/pydantic-ai/main/docs/graph.md)：独立纯图包；官方同时提醒不要为简单需求过度使用图。
- [Pydantic AI 测试](https://pydantic.dev/docs/ai/guides/testing/)：`TestModel`、`FunctionModel`、`Agent.override`、`ALLOW_MODEL_REQUESTS=False`。
- [OpenAI 代码与 LLM 编排区别](https://openai.github.io/openai-agents-python/multi_agent/)、[Runner 循环](https://openai.github.io/openai-agents-python/running_agents/)、[guardrails](https://openai.github.io/openai-agents-python/guardrails/)、[tracing](https://openai.github.io/openai-agents-python/tracing/)。
- [CrewAI Flows](https://docs.crewai.com/en/concepts/flows)：有显式两步模型调用示例、普通代码方法、状态、router 和可选持久化。
- [Haystack pipelines](https://docs.haystack.deepset.ai/docs/pipelines)：连接时做组件存在性、输入输出及类型校验；不是城市业务校验。
- [Agno Workflows](https://docs.agno.com/workflows/overview)、[Agno guardrails](https://docs.agno.com/guardrails/overview)：函数节点、条件/路由；普通 hook 异常与阻断异常的语义不同，不能假设所有异常都 fail-closed。

仓库／许可／维护原文：
- https://github.com/langchain-ai/langgraph （MIT）
- https://github.com/langchain-ai/langchain （MIT）
- https://github.com/pydantic/pydantic-ai （MIT）
- https://github.com/openai/openai-agents-python （MIT）
- https://github.com/crewAIInc/crewAI （MIT）
- https://github.com/microsoft/agent-framework （MIT）
- https://github.com/microsoft/autogen （归档及迁移提示；代码与文档许可分看）
- https://github.com/agentscope-ai/agentscope （Apache-2.0）
- https://github.com/deepset-ai/haystack （Apache-2.0）
- https://github.com/run-llama/llama_index （MIT）
- https://github.com/agno-agi/agno （Apache-2.0）
- https://github.com/microsoft/semantic-kernel （MIT）
- https://github.com/huggingface/smolagents （Apache-2.0）
- https://github.com/mastra-ai/mastra/blob/main/LICENSE.md （非 ee Apache-2.0、ee 独立）
- https://github.com/letta-ai/letta （Apache-2.0）
- https://github.com/langgenius/dify/blob/main/LICENSE （附加条款）
- https://github.com/coze-dev/coze-studio （Apache-2.0）
- https://github.com/langflow-ai/langflow/blob/main/LICENSE （MIT）
- https://github.com/FlowiseAI/Flowise （README 归档提示）
- https://github.com/n8n-io/n8n/blob/master/LICENSE.md （Sustainable Use）
- https://github.com/infiniflow/ragflow （Apache-2.0）

维护状态源主要为上述仓库 README 与 GitHub 元数据；不采用旧报告的 star 数证明本次活跃度。MAF 的 star/fork 返回值异常，不纳入热度比较，也不据此断言 API 不稳定。

## 5. 逐项相容性：能力与默认模式分开评判

图例：**可**=可用显式代码承载；**需收口**=默认行为不保证，必须禁止/包装；**外测**=库单测可离线，但完整服务集成另列、不进入默认测试。

| 方案／模式 | C1 两阶段 | C2 合并先于回复 | C3 执行前硬校验 | C4 算法确定性 | C5 有限地区路由 | C6 离线可测 |
|---|---|---|---|---|---|---|
| LangGraph 显式图 | 可，保留 LLM 封装 | 可，依赖边约束 | 可，显式策略节点，别直接用自动 ToolNode 执行行程 | 可，普通函数 | 可，纯代码条件边 | 可，FakeLLM；关闭追踪/外部存储 |
| LangChain `create_agent` | 需拆为两个阶段 | 需外层图/代码 | 需工具包装，不能只验最终答案 | 可，但禁模型重排 | 需代码路由 | 可，另防 summarization/retry 增加模型调用 |
| Pydantic AI / Graph | 可，两个独立运行或图节点 | 可，代码中间步骤 | 可，工具执行前守卫，验证失败不可无界重试 | 可 | 可，依赖注入/外层代码 | 可，TestModel/FunctionModel 与全局禁请求 |
| OpenAI SDK 代码编排 | 可，两个独立 Agent/模型请求 | 可，外层 Python | 可；选 blocking / tool 输入 guardrail，平台仍保留兜底 | 可 | 可，勿交给 handoff | 可，禁默认 tracing、模拟模型与 HTTP |
| OpenAI 默认 Runner 直接替换 | **不保证**：工具后继续请求 | **不保证**：循环里没有业务合并契约 | **不保证**：默认会执行工具；输出 guardrail 太晚 | 需收口 | **不保证**：模型可 handoff | 可测，但不是即插即用 |
| CrewAI Flows | 可，方法中直接调现有封装 | 可，listen 链 | 可，普通方法守卫 | 可 | 可，代码 router | 可；禁用自动记忆/检索/追踪外部依赖 |
| Crew 层级/自主委派直接替换 | 不保证任务内部请求数 | 需外层管线 | 需收口 | 禁止模型决定顺序 | 不可让 manager 获得行程委派权 | 可模拟，默认路径需审计 |
| MAF 显式 Workflow | 可 | 可 | 可，业务守卫仍自写 | 可 | 可，勿用模型 handoff 替代规则 | 可，依赖替换；本次未做版本级探针 |
| AgentScope 显式 pipeline | 可 | 可 | 可，保留策略函数 | 可 | 可，勿用群聊调度代替路由 | 可，模型/HTTP/遥测均需替换或禁用 |
| Haystack Pipeline | 可，两组件加中间函数 | 可，数据依赖 | 可，业务组件 | 可 | 可，代码路由组件 | 可，模拟组件、禁 telemetry |
| LlamaIndex Workflows | 可 | 可，事件依赖须明确 | 可，普通 step | 可 | 可，禁自动 agent 交接 | 可，需禁默认模型/embedding 路径 |
| Agno Workflow | 可，函数步骤 | 可，顺序容器 | 可，正确阻断语义 | 可 | 可，代码 Router 而非 Team 委派 | 可，注入 executor、禁记忆外呼 |
| Semantic Kernel 外层代码 | 可 | 可 | 可，filter/函数前守卫 | 可 | 可 | 可，替换模型/服务 |
| smolagents 默认 CodeAgent | 不保证固定阶段 | 需外层包装 | 不允许执行模型代码来代替策略 | 不应模型生成算法/路线 | 不应自主委派 | 可替换模型，但当前无采纳收益 |
| Mastra Workflow | 可 | 可 | 可，代码 step | 可 | 可 | 可模拟；Python 集成通常新增服务边界 |
| Letta 外部问答服务 | 不接管平台两阶段 | 仍由平台保证 | 平台调用前后校验 | 不授予行程能力 | 平台负责 | 适配器模拟；匿名不得持久化记忆 |
| Dify/Coze/Langflow 等显式工作流 | 原理上可串两 LLM 节点 | 必须显式合并节点 | 必须代码节点/HTTP 守卫 | 仅调用既有算法服务 | 平台仍负责 | 适配器可离线；完整平台是外测 |

**不存在“框架替你保证业务不变量”。** 无论选谁，城市支持表、证据规则、用户原话路由、只提案不直接修改、匿名隐私和机构隔离都不能删。

### 5.1 确认的冲突点

**（文档原文）OpenAI SDK：**
- Runner 默认根据模型响应决定结束、handoff 或执行工具后继续请求。
- input guardrails 默认 `run_in_parallel=True`；检查未完成时模型可能已用 token、工具可能已运行。需要在执行前阻断时应 blocking，不能依赖事后取消。
- output guardrail 面向候选答案，不是行程函数执行前的权限校验。
- tracing 默认开启，敏感输入输出捕获默认开启；这与默认离线和最小化隐私要求不一致，必须显式禁用或替换导出器。

**（适配推断）** 因此不能直接把现有流程包成一个 Runner，交出控制权；但官方支持的代码编排模式可以承载。对 CrewAI 也必须区分显式 Flow 与自主 Crew，不能把整个项目判为不相容。

### 5.2 硬校验时机与 fallback 语义

现有政策不仅“拒绝”，还会清理/补充工具提案、重问、替换正文或保留本地候选。框架的抛异常、tripwire、重试机制不自动等价。迁移必须逐条映射：
1. 抽取验证失败：拒绝字段，不让它污染画像；不能通过自动重试无限增加调用。
2. 工具被拒：先确定没有执行副作用，再按现有条件无 tools 重问。
3. 委派失败：不清空本地候选、不把机构错误原文或凭证透传给用户。
4. 行程修改：只产生 proposal；保持原有确认流程。
5. 边界处理与委派的交互：现代码既有 `blocked` 计算也有委派之后的最终处理，**按测试保留**，不能凭概念流程图提前 short-circuit 掉机构分支。

## 6. 整体引入的代价

### 6.1 依赖：只能给元数据规模，不能冒充安装实测

现有 `pyproject.toml` 仅 6 个直接运行依赖：FastAPI、uvicorn、Jinja2、openai、httpx、openpyxl；要求 Python >=3.13。注释明确有意移除了 numpy/networkx 等。

下列为 PyPI `requires_dist` 中排除 `extra ==` 条目得到的**直接声明数**，可能含重复条件项；不是解析后的包数。粗估传递数只递归最多 4 层、未完整处理 markers/extras，也未扣除现有依赖，**不能当新增倍数、磁盘或供应链精确统计**。

| 包 | 直接声明条数（粗读） | 最多 4 层遍历集合（仅粗估） | 需要关注的依赖面 |
|---|---:|---:|---|
| `langgraph` | 6 | 39 | langchain-core、checkpoint、prebuilt、sdk；core 拉入 langsmith，后者安装不等于已启用上传 |
| `pydantic-graph` | 4 | 未计算 | anyio、logfire-api、pydantic、typing-inspection；API shim 不等于已启用 Logfire 导出 |
| `pydantic-ai-slim` | 未单独计数 | 18 | 选 slim 和 provider extra，避免全 provider 安装；实际 extras 增量未算 |
| `openai-agents` | 13 | 37 | openai、MCP、HTTP/ASGI、tracing 等；禁外呼配置需审计 |
| `crewai` | 24 | 92 | CLI/core、LanceDB、OTel、UI/开发工具等；实际采用子包时另计 |
| `agentscope` | 30 | 未计算 | 多 provider、numpy、MCP、OTel 等 |
| `haystack-ai` | 21 | 未计算 | numpy/networkx、provider、telemetry 等 |
| `semantic-kernel` | 25 | 未计算 | Azure SDK、numpy、OTel、音视频相关依赖 |
| `agno` | 10 | 未计算 | CLI、配置、HTTP 等；工具/数据库按集成继续增加 |
| `smolagents` | 6 | 31 | HF hub、Pillow、HTTP；执行器额外依赖另算 |

一手元数据端点（浮动 latest，实施时必须固定版本重查）：
- https://pypi.org/pypi/langgraph/json
- https://pypi.org/pypi/langchain-core/json
- https://pypi.org/pypi/pydantic-graph/json
- https://pypi.org/pypi/pydantic-ai-slim/json
- https://pypi.org/pypi/openai-agents/json
- https://pypi.org/pypi/crewai/json
- https://pypi.org/pypi/agentscope/json
- https://pypi.org/pypi/haystack-ai/json
- https://pypi.org/pypi/semantic-kernel/json
- https://pypi.org/pypi/agno/json
- https://pypi.org/pypi/smolagents/json

**未得到精确 MB。** 发布文件大小不等于安装后体积，更不能把 wheel 与 sdist 合计当一个 wheel。真实新增包数、锁文件变化、二进制 wheel 对 Windows/Python 3.13 的覆盖、冷启动与内存均待隔离验证。

**可能的版本约束影响（推断，非已确认冲突）：** 本次 CrewAI 元数据出现 `openai<3`、`httpx~=0.28.1`；项目仅写下界，加入它可能改变最终选版。本次另有 SDK 元数据使用 `httpx2`，不能仅因名称不同就断言不兼容。必须由真实解析结果和现有封装回归来判定。

### 6.2 部署与 D-004：区分三种形态

| 接法 | 单进程/同源影响 | D-004 判断 |
|---|---|---|
| 纯 Python 库在 FastAPI 内执行 | 可以保持单进程与原前端同源，不需要容器或新数据库；异步/同步桥接要审计 | **不直接冲突**，但新依赖须有必要性论证 |
| 为主对话强制启动 Agent Server、Dify、Coze 等 | 主站仍可反向代理保持浏览器同源，但整个系统新增进程/常驻服务，违反当前部署约束 | Dify/Coze 变成默认打包项与 D-004 直接冲突；需正式决策，不是实现细节 |
| 机构自建可选 endpoint | 主站部署仍不变；合作方自己运维服务，平台有可降级 HTTP 依赖 | **相容且是 D-004 已选方案**；不能把它说成“多起服务必然违规” |

一手部署来源：
- [LangGraph 本地 server](https://docs.langchain.com/oss/python/langgraph/local-server)：server 是额外可选部署路径，不是库必须项。
- [Dify 官方 Compose 部署](https://docs.dify.ai/en/self-host/deploy/quick-start/docker-compose)、[compose 源文件](https://github.com/langgenius/dify/blob/main/docker/docker-compose.yaml)。本次抓取主 compose 出现 14 个 service 定义，但有初始化、互斥数据库及可选配置，**不代表默认同时启动 14 容器，也不保证涵盖 include 文件**。
- [Coze compose](https://github.com/coze-dev/coze-studio/blob/main/docker/docker-compose.yml)：多服务架构。本仓库 `docs/research/coze-studio-hands-on.md` 记录 2026-10-20 的“12 容器、约13GB”是**历史项目实测记录**，本次未复现，不能充当当前版本基准。

### 6.3 许可条件

- **Dify** LICENSE 明确允许商业后端使用，但未经书面授权不能运营多租户环境；tenant 定义为 workspace。平台若统一运营多个机构 workspace，应取得授权/法律确认。机构自己维护合法实例、平台经 API 调用，不因平台有 `team_id` 就自动触发该禁区。
- **n8n** Sustainable Use 允许内部业务或非商业/个人用途，分发、商业托管等有限制；不能泛化成“所有商业使用都禁止”。对外提供低代码平台时须确认授权。
- **Mastra** 非 ee 与 ee 目录分开许可，不能仅凭 GitHub `NOASSERTION` 判为无许可。
- **AutoGen** GitHub 仓库标签曾返回 `CC-BY-4.0`，而代码包 `autogen-agentchat` 元数据为 MIT，不能用一个标签概括所有代码。新增采用仍因归档风险不推荐。

### 6.4 离线测试、隐私与检查点

所有进程内方案**原则上可离线测试**，不必一引入就真实请求模型。问题是要审计附加自动行为：输出修复重试、摘要记忆、向量嵌入、工具发现、追踪 exporter、启动时连接数据库等。

现有 FakeLLM 是很好的注入点，但本次没有完整执行或审计 `conftest.py`，不能断言当前已存在或缺少全局网络防护。

检查点不能盲目套“生产推荐持久化”：
- 匿名会话只能进程内、TTL 清理，不能因 checkpointer 落盘跨重启保存。
- 日志/行为事件不得存对话原文；trace 也不能变成绕过隐私限制的旁路。
- 登录状态持久化要分 `user_id/team_id` 隔离、定义最小字段、加密/脱敏与留存，不能直接 dump Graph State。
- 恢复/回放可能再次执行节点；写行程、确认修改等副作用仍需业务幂等、确认状态与事务。检查点不等于 exactly-once。

## 7. 可局部借鉴：成本与收益

以下是建议，不是已落地实现；成本只做相对估计，不承诺行数。

| 做法 | 一手借鉴来源 | 项目落点/收益 | 成本与边界 |
|---|---|---|---|
| **显式阶段名与阶段事件** | LangGraph 节点、Haystack 显式连接 | 在现有 Python 管线标记 extract/merge/reply/sanitize/delegate/boundary/fallback；便于顺序回归和耗时定位 | 低；不必引入图。常量声明不等于执行保证，测试须记录真正执行事件 |
| **按时机分类策略钩子** | LangChain middleware；OpenAI tool guardrail | 明确“模型前、候选输出后、工具执行前、最终输出前”四种语义，避免把政策全塞进 prompt 或仅 after_answer | 低；可只整理文档/接口，不制造通用中间件框架 |
| **离线模型请求总闸** | Pydantic AI `ALLOW_MODEL_REQUESTS=False` | 若现有测试尚无同等保障，默认拒绝生产 LLM/外部 opener，测试显式注入 fake；捕获漏 mock | 低到中；先审计现有 fixture，避免重复；HTTP 和遥测也要覆盖 |
| **按规则固定的路由表** | 框架 conditional edges/Router 思路 | 将“本地行程意图优先、原话城市、published、失败回退”的优先级写成表和测试样例 | 低；复用 `routing.py`，不要新增 LLM 分类调用或从累积画像猜城市 |
| **无内容阶段追踪，后接 OTel** | [OTel GenAI 约定](https://opentelemetry.io/docs/specs/semconv/gen-ai/)；LangSmith 分层 span | 先记录 stage、duration、模型调用计数、固定原因码、工具名和降级布尔值；定位等待瓶颈 | 低到中；不默认记录 prompt/reply/profile；旧 OTel 链接本次显示迁移提示，正式接入需固定新规范版本 |
| **检查点接口而非立即持久化** | LangGraph checkpointer/thread/store 区分 | 真出现长任务/人工中断时再设计最小快照，匿名内存与登录持久化分开 | 中到高；先解决幂等、隐私、版本迁移及 TTL，否则收益不抵风险 |
| **外部协议适配，保留 RegionAgent** | 项目既有 `agent_protocols.py`；框架 server API | 合作方框架不同不影响主编排；扩展 provider-neutral generic 协议优先 | 中；LangGraph stream、Coze 异步轮询等不能只改字段，可能需要显式多步适配器 |

**不建议做法：** 给现有近似线性流程引入通用图编辑器；用群聊决定地区分工；通用长期 memory 替换画像证据规则；为观察性能强制引入独立 tracing 服务。

## 8. 主对话与机构运行时的不同建议

### 8.1 结论建议表（“整体采用”栏本次没有推荐项）

| 候选 | 主对话 | 机构运行时层 | 被否方案与理由 |
|---|---|---|---|
| **LangGraph** | **仅借鉴局部**；未来最先复评的显式图候选 | 机构自建后作为可选外部服务 | 被否：现在整段重写并引入 checkpointer/server。尚无足够恢复需求，回归面大；不是技术不相容 |
| **Pydantic Graph / AI** | **仅借鉴局部**，优先测试与类型化设计 | 机构可自行选择 | 被否：只为两阶段顺序增加图包/模型抽象；现有注入已可测试 |
| **Haystack / LlamaIndex** | **仅借鉴局部**，暂不整体采用 | 若机构有真实 RAG 需求可外部选型 | 被否：为对话调度引入数据/RAG 生态，当前痛点不匹配 |
| **CrewAI Flows / Agno Workflow / MAF / AgentScope / SK** | **不整体采用**；显式流程能力保留可行评价 | 机构自选，仍经受限问答契约 | 被否：为固定流程新增通用协作栈；不能把“未实测”写成“做不到” |
| **OpenAI 默认 Runner / Crew 自主协作 / 群聊 / CodeAgent** | **明确不采用该模式接管** | 机构内部可用，但不能接收平台行程执行权限 | 被否：自动工具、模型路由、循环请求与固定平台裁决不等价 |
| **AutoGen / Flowise** | **明确不采用新增关键运行时** | 对存量外部 endpoint 做版本/安全评估，不由平台背书 | 本次官方仓库明确归档；迁移维护责任增加 |
| **Dify / Coze Studio / Langflow / n8n / RAGFlow** | **明确不作为默认打包底座** | **允许有条件外部接入**；n8n/Dify 等先确认许可用途 | 被否：平台自带其服务、库、队列和控制台；与部署约束/D-004 相悖 |
| **Mastra / Letta** | **不整体采用** | 仅作为机构自主维护的外部问答服务候选 | 被否：TS 服务/长期状态平台替换 Python 主流程；无现阶段必要性 |

### 8.2 机构接入有现成插槽，但不是“加类即完成”

`RegionAgent.answer(question, context)`、`Answer.degraded/reason`、外部 timeout、响应大小限制、鉴权脱敏、可注入 opener 已是合适隔离层。新机构若提供 generic 的同步 `answer`，接入成本低；复杂流式/异步协议需要更完整生命周期。

**本次只读发现，值得优先于换框架处理：**
- `CozeProtocol` 自己写明“未实测”；当前仅 POST 并解析 `data` 为 assistant 消息列表。
- 本仓库历史 `coze-studio-hands-on.md:293–301` 记录的是 POST 返回 `in_progress`，随后 retrieve/message-list 取结果。两个描述不等价：**历史实测不证明当前适配器已完成异步协议**。
- Dify 适配器固定 `user='wtt-platform'` 且不传 `conversation_id`。不能照代码注释推断“固定 user 能防止串话”；外部身份、conversation、inputs 的隔离需要按其 API 和租户模型独立核验。
- 现有同步 `ExternalAgent` 不天然覆盖 LangGraph SSE、任务轮询、取消与跨轮 thread。优先在合作方做薄封装输出 generic 协议，避免主对话理解多套运行时。
- 不管第三方支持多少工具，平台都只委派地区问答；不向其开放行程写入能力。

## 9. 多源差异与不确定处

| 差异/缺口 | 更可信的依据与处理 |
|---|---|
| 任务“固定两次”与代码额外重问/JSON 回退/委派 | 代码是当前实现的一手依据。保留两个独立阶段，同时明确例外，不把它误写为严格两个网络请求 |
| 旧调研推荐 Coze 做低代码底座，而本报告不推荐默认打包 | 研究对象不同：低代码编辑平台 vs 当前主对话；D-004 已选外部可选轨道。维护快照只是附加风险，不凭几个月无提交宣布死亡 |
| GitHub 许可标签 vs 目录/包许可 | LICENSE 与目录声明优先；尤其 AutoGen 文档/代码、Mastra ee、Dify 附加条件。未核完的 Flowise 不编造许可结论 |
| AutoGen/Flowise 是否归档 | 本次 API 与 README 相互印证；若未来复评需重查当前状态 |
| MAF stars 小于 forks 等异常 | 不解释为真实热度或 API 成熟度；本次无足够 release 节奏证据给出稳定性结论 |
| Coze 12 容器/13GB vs 当前 compose | 前者仅是仓库历史实测记录；实际当前 deployment profiles 未启动核验 |
| LangGraph/LangSmith 无 key 时是否完全不外呼 | 文档提供启用开关，但 import/startup 全链路未实测；默认离线环境须显式禁追踪并用网络禁止测试证明 |
| 各框架精确体积、Python 3.13/Windows 安装兼容 | 未安装、未求解；只可给元数据依赖面，不能报已测 MB 或确认冲突 |
| 所有节点的业务迁移回归 | 本次未执行测试；可行性是基于显式流程/普通函数能力的推断，不是跑通证明 |

## 10. 下一步建议（不在本次执行）

1. **先定口径，不换运行时**：冻结“两个必经模型阶段 + 允许的既有回退/委派例外”，明确每条路径的预期调用序列与预算。
2. **优先零框架改善**：评估是否增加真实阶段事件/耗时、工具执行前守卫测试和全局禁外呼。事件不得包含原话、完整画像、鉴权或外部错误正文。
3. **复核机构协议契约**：Coze 异步结果、Dify 用户/会话隔离、超时与取消、响应上限、降级；使用录制后脱敏的固定响应或纯 mock，不消耗配额。
4. **只有需求触发才做框架 PoC**：例如跨重启长任务、人工暂停恢复、多分支拓扑复杂到现有函数难维护。优先比较“不加框架”与“LangGraph 进程内显式图”，不是默认引入完整 server。
5. **PoC 离线验收清单**：调用顺序、画像新信息可见、拒绝工具从未执行、不支持城市不生成、原话路由、行程意图不委派、失败保留本地候选、匿名不落盘、无真实模型/HTTP/exporter、同源部署不变、用户确认修改不被绕过。
6. **安装/性能验证另行授权**：固定 commit/version，在隔离环境求解依赖和检查 wheel、增量磁盘/内存、冷启动、断点恢复幂等；真实模型验证需单独审批。本报告不以潜在 PoC 作为已通过证据。

**最终建议：主对话继续“代码即编排”；机构层继续“契约隔离、运行时自选”；借鉴可测试性和可观测性，不为两阶段顺序流强装一个平台。**
