# 开源 Intelligent UI / Generative UI 生态调研报告

- 日期：2026-12-24
- 调研范围：开源 Generative UI / AI-native dynamic UI 项目、协议与核心模式；结合本项目（Vite MPA + 原生 JS + Leaflet 前端，FastAPI 后端）的适配性分析
- 数据说明：GitHub stars / license / 最近 push 均为 **2026-12-24 通过 GitHub API 实测**；其余信息来自一手文档与二手评测文章，正文中标注来源。无法核实处标注「推断」。

---

## 1. 结论摘要

1. 2025–2026 年，"AI 输出结构化数据 → 前端渲染白名单组件" 已从社区实践沉淀为**多个有规模的标准化项目/协议**，主流共识是：**模型只产出受限的声明式 JSON/DSL，绝不产出可执行代码；前端用自己的组件目录（catalog/registry）渲染，未知类型一律降级**。
2. 生态呈**分层**结构：渲染格式层（json-render / A2UI / OpenUI Lang）、事件传输层（AG-UI）、宿主嵌 UI 层（MCP Apps）、框架层（CopilotKit / assistant-ui / Vercel AI SDK）。多数项目互相组合而非互斥。
3. 对本项目：**不建议引入任何 React/Vue 重框架**（CopilotKit、assistant-ui、AI SDK UI 都是 React 优先，且我们的前端是原生 JS MPA）。**建议自研轻量白名单渲染器**（模式极简，约几百行即可落地），参照 json-render 的 catalog 思想与 A2UI 的扁平消息/流式思想设计数据契约；FastAPI 侧用 Pydantic 定义 schema 即可，无需额外框架。

---

## 2. 代表性开源项目（2026-12-24 实测元数据 + 来源）

| 项目 | 角色/层次 | License | Stars | 最近 push | 维护状态 |
|---|---|---|---|---|---|
| vercel-labs/json-render | 声明式 JSON spec → 白名单组件渲染器（React/Vue/Svelte/Solid/RN，附 36 个 shadcn 组件包） | Apache-2.0 | ~20.2k | 2026-12-21 | 活跃；2026-01 开源，200+ releases（InfoQ 报道） |
| google/A2UI | Agent→UI 声明式协议（JSONL 流，扁平组件列表），Google 主导 | Apache-2.0 | ~20.3k | 2026-12-24 | 活跃；v1.0 于 2026-11-11 发布，renderer：React/Angular/Lit/Flutter/SwiftUI（Compose 0.9.x），agent SDK：Python/TS/Dart |
| ag-ui-protocol/ag-ui | Agent↔前端事件流协议（~16 种事件：TOOL_CALL_START、STATE_DELTA 等），CopilotKit 主导 | MIT | ~23.9k | 2026-12-24 | 活跃；LangGraph/CrewAI/Mastra/Pydantic AI 等主流 agent 框架均有集成（openui.com 行业报告，二手） |
| CopilotKit/CopilotKit | 应用内 Agent 前端框架（generative UI + 状态共享 + human-in-the-loop） | MIT | ~39.4k | 2026-12-23 | 活跃；React/Angular 优先，核心免费 + 云服务收费 |
| assistant-ui/assistant-ui | 无头 chat UI 渲染层（streaming、generative UI、attachments） | MIT | ~13.8k | 2026-12-24 | 活跃；React 优先，可搭配 AI SDK |
| thesysdev/openui | OpenUI Lang：行式流式 DSL（`id = Component(args)`），多框架 runtime | MIT | ~25.1k | 2026-12-24 | 活跃；react-lang 1.x，Vue/Svelte/Angular runtime 仍为 0.4（日文评测，2026-11 实测） |
| wandb/openui | ⚠️ 同名不同物：prompt→HTML 的原型工具，可转 React/Svelte/Web Components | Apache-2.0 | ~23.1k | 2026-11-05 | 维护放缓（第三方健康度评分 "maintenance only"）；**不是**白名单组件模式 |
| eclipsesource/jsonforms | JSON Schema 驱动表单（React/Angular/Vue） | MIT | ~2.8k | 2026-12-24 | 活跃；老牌、成熟，但绑定三大框架，无原生 JS renderer |
| MCP Apps（SEP-1865 / `io.modelcontextprotocol/ui`） | MCP 官方 UI 扩展：工具返回 `ui://` HTML 资源，宿主在沙箱 iframe 渲染，JSON-RPC over postMessage | 规范开源（SDK `@modelcontextprotocol/ext-apps`） | — | — | 2026-01-26 批准为 MCP 首个官方扩展；2026-07-28 规范版发布；Claude/ChatG Apps/VS Code Copilot 等已支持 |

其它被点名但未深查（推断，仅列入线索）：LangChain/LlamaIndex 的 generative UI 示例、Mastra 自带 agents UI、Vercel AI Elements（宣布 2026-11 后移交 shadcn/ui）。

**命名混淆提示**：搜 "openui" 会混出四个东西——thesysdev/openui（本文主角）、wandb/openui（原型工具）、SAP OpenUI5、W3C Open UI CG。选型时注意区分（来源：issoh.co.jp 评测）。

---

## 3. 核心模式

### 3.1 四类生成模式（按风险从低到高）

1. **工具调用 → 组件映射**（最低风险）：模型发 `tool_call`，前端按工具名把预写好的组件映射上去，数据来自工具执行结果（Vercel AI SDK 经典模式、assistant-ui "tool to component"、CopilotKit actions）。模型只选"渲染哪个工具结果"，不生成结构。
2. **声明式 spec / 白名单 catalog**（当前生产主流）：模型输出受限 JSON（或 DSL），引用 catalog 中注册的组件与 prop schema；渲染器校验后映射到真实组件，未知类型丢弃并降级为文本。代表：json-render（Zod catalog）、A2UI（组件 catalog + 扁平 adjacency list）、OpenUI Lang、百度工程实践文章所述"决策层/渲染层分离"。所有来源一致强调：**模型不做设计，只做决策**。
3. **沙箱开放渲染**（高风险）：模型写 HTML/CSS/JS，跑在隔离 iframe / WebContainer / 云 VM 中，只能调用白名单函数。代表：MCP Apps、messeb/agentic-ui 的 Demo #4。适用于"模型必须写代码"的场景，对本项目无必要。
4. **协议/事件流层**（横切）：AG-UI 定义 agent↔前端的事件流契约（消息、工具调用、状态 patch、生命周期），UI 生成内容（如 A2UI JSONL）作为事件载荷在其中传输；解决流式、进度、human-in-the-loop、双向状态同步。

### 3.2 流式渲染结构化数据

- 核心矛盾：JSON 不闭合即不可 `JSON.parse`。主流三种做法（多来源一致）：
  1. buffer-then-parse：流式显示纯文本，流结束后再 parse——最简单，多数场景够用；
  2. partial JSON 增量解析：`partial-json` / `jsonrepair` / `best-effort-json-parser` 逐 chunk 修补闭合，逐项渲染；**中途不校验**，最终帧才做严格 schema 校验（Vercel `streamObject` 的 `partialObjectStream` vs 最终 `object` 两通道设计即此意图）；
  3. 声明式 DSL 天然适配流：A2UI 用扁平组件列表 + ID 引用（adjacency list），前向引用允许先渲染骨架；OpenUI Lang 每行一条语句，可逐行解析。
- Python 侧对应：Instructor / Pydantic partial streaming。

### 3.3 表单/数据契约的 schema 生态

- JSON Schema 是跨语言契约事实标准；jsonforms 提供成熟实现（MIT）。A2UI 的 `userAction` 事件把用户交互作为**类型化事件**回传 agent，而非自由文本——这是交互回传的参考设计。

---

## 4. 安全 / 可控 / 可测试设计要点（多来源共识）

- **模型输出 = 不可信输入**（OWASP LLM05:2025 明文）：渲染前对组件类型、props、action、数据绑定做 schema 校验 + 白名单校验；未注册组件 → 渲染失败 → **降级为文本**，不抛错。OpenUI 实测行为即"未注册组件直接丢弃并报告错误"。
- **权限与授权留在应用侧**，绝不进模型；不可逆操作前设 human-in-the-loop 闸门；模型可建议 UI/动作，但执行走应用自身的权限与校验管线。
- **杜绝自由代码**：不用 eval/表达式模板；模型字段进 SQL/路径时用查找表与参数化查询；对落进 DOM 的文本按上下文转义（即使走白名单卡片，卡片内文本仍是 LLM 输出）。
- **少送敏感数据**：脱敏/掩码后再给模型；记录可复盘上下文（意图、模型版本、生成配置、实际渲染组件、错误），便于审计与回归。
- **可测试性**：组件组合有限化后，可用视觉回归 + property-based 测试覆盖意外输入；渲染器可脱离 LLM 用固定 spec 单测（这是白名单模式最大的工程红利之一）。
- **组件复用**：catalog 与业务组件库解耦——同一组件既被人工页面用，也被生成 UI 用，视觉/交互 centrally 维护（百度文章的"一致性"论点）。

---

## 5. 结合本项目（FastAPI + 原生 JS/Vite MPA + Leaflet）的适配分析

### 5.1 不适合直接引入的

| 项目/模式 | 原因 |
|---|---|
| CopilotKit、assistant-ui、AI SDK UI hooks | React/Angular 优先，与原生 JS MPA 架构冲突；引入意味着换前端框架，成本远超收益 |
| json-render 直接引入 | 渲染器仅 React/Vue/Svelte/Solid/RN；原生 JS 无 renderer。**但其 catalog/spec/streaming 设计值得照抄** |
| MCP Apps / iframe 沙箱 | 解决的是"第三方服务器 UI 跑进不可信宿主"问题；我们是自有前端 + 自有后端，同一信任域内不需要沙箱，加 iframe 反而复杂化 |
| AG-UI 协议完整实现 | 面向多 agent 框架互操作；单应用单后端用不上 ~16 种事件的全集，取其子集思想（SSE 事件类型化）即可 |
| wandb/openui | 是 prompt→HTML 工具，方向与我们相反 |

### 5.2 适合的（推荐路线）

**自研轻量白名单渲染器，采用模式 2（声明式 spec）+ 模式 1（工具调用映射）混合**，理由：该模式在所有来源中被公认为生产主流与风险最低组合；核心只有"注册表 + dispatch + 降级"三件事，原生 JS 完全可承担；不锁死未来（spec 设计参考 A2UI/json-render，将来若迁 Vue 可平滑对接 json-render 或 A2UI renderer）。

**Leaflet 特别提示**：地图类内容让模型输出**结构化地理数据**（点/线/面/图层配置，含坐标、样式、弹窗字段），由白名单 `map_card` 组件负责调 Leaflet API 渲染。模型永远不碰 Leaflet API 调用或 JS——这与全生态"模型不写代码"共识一致，也天然规避了坐标注入/JS 注入。

### 5.3 最小能力清单（引入所需）

1. **Schema 与前后端契约**：FastAPI 用 Pydantic 定义卡片 spec 模型（如 `type: Literal["text_card","map_card","table_card",...]` + discriminated union），`model_json_schema()` 导出 JSON Schema 给前端共享/做 prompt 注入；前后端从同一 schema 生成，避免手写两份。
2. **组件注册表（前端）**：`registry = { type: rendererFn }`，每个 renderer 是纯函数 `(props, container) => void`；注册表即白名单，也是测试清单。
3. **渲染器**：递归/逐条 dispatch；未知 type 或校验失败 → 渲染降级卡片（纯文本 + 错误提示），记录日志不抛异常。
4. **数据契约防注入**：卡片内文本一律 `textContent`/模板转义渲染，禁止 `innerHTML` 直插模型输出； Leaflet props 中的 URL/瓦片源走服务端白名单，不接受模型给的外部 URL（推断，按白名单原则推导）。
5. **流式通道**：FastAPI SSE（`text/event-stream`）输出两类帧——`text_delta`（对话文本）与 `ui_spec`（结构化卡片）；第一版可用 buffer-then-parse（流结束后整体发 `ui_spec`），后续如需渐进渲染再引入 partial-JSON 或改为按数组元素逐条发（AI SDK streamObject 的两通道思想）。
6. **动作回传**：卡片交互（按钮点击、表单提交）作为类型化事件 POST 回后端（参考 A2UI `userAction`），由应用侧权限校验后进入对话上下文。
7. **审计与测试**：记录每次 spec + 校验结果；渲染器用固定 spec 做单元测试，无需真调 LLM。

工作量估计（推断）：MVP（3–5 种卡片 + SSE + 降级）约数百行前端 JS + 数百行后端 Pydantic/路由代码，不引入任何 npm 重依赖。

---

## 6. 一手来源 URL

**项目/仓库**（元数据 2026-12-24 实测）：
- https://github.com/vercel-labs/json-render
- https://github.com/google/A2UI
- https://github.com/ag-ui-protocol/ag-ui
- https://github.com/CopilotKit/CopilotKit
- https://github.com/assistant-ui/assistant-ui
- https://github.com/thesysdev/openui
- https://github.com/wandb/openui
- https://github.com/eclipsesource/jsonforms
- https://jsonforms.io/api/vanilla/index.html

**规范/官方文档**：
- MCP Apps 规范与落地（SEP-1865）：https://mcp.directory/blog/mcp-apps-spec-2026-when-should-your-server-render-ui 、https://agenticweb.wiki/protocols/mcp-apps
- AG-UI 介绍（CopilotKit 官方）：https://www.copilotkit.ai/blog/introducing-ag-ui-the-protocol-where-agents-meet-users/
- AG-UI 事件语义解释：https://www.sanity.io/glossary/ag-ui-agent-user-interaction-protocol

**新闻/评测（二手，交叉验证用）**：
- json-render 发布报道（InfoQ）：https://infoq.com/news/2026/03/vercel-json-render
- A2UI 1.0 解读：https://claudegpt.si/news/what-is-a2ui 、https://www.exodeui.com/learn/a2ui
- Generative UI 行业对比报告（含 wire format 分类）：https://www.openui.com/blog/state-of-generative-ui-report
- 三框架分层对比：https://dreaming.press/posts/copilotkit-vs-assistant-ui-vs-vercel-ai-sdk.html
- 安全实践综述：https://www.kzsoftworks.com/blog/generative-ui-under-control 、https://vucense.com/dev-corner/sovereign-generative-ui-dynamic-interfaces-local-first-ai-agents 、https://balazscsorba.com/blog/llm-output-guardrails-moderation
- "让模型组合 UI 而非实现 UI"实践文：https://hackernoon.com/how-i-actually-ship-generative-ui-without-letting-the-llm-write-react
- 流式结构化输出：https://dreaming.press/posts/how-to-stream-structured-output-from-an-llm.html 、https://www.72technologies.com/blog/streaming-structured-output-json-parsing
- 沙箱模式参考实现：https://github.com/messeb/agentic-ui
- OpenUI 同名辨析（日文实测文）：https://www.issoh.co.jp/tech/details/12776
- 国内工程实践参考：https://intl.cloud.baidu.com/en/article/9594295

---

## 7. 不确定处 / 建议下一步

**不确定处**：
- vercel/json-render 与 vercel-labs/json-render 的仓库归属：InfoQ 报道写 "Vercel open sourced"，GitHub 实测在 `vercel-labs` org 下；对结论无影响，引用时用 `vercel-labs/json-render`。
- CopilotKit "Open Generative UI"（2026-05）细节未深查；对本项目不关键。
- 各项目 npm 包版本号、json-render 是否已有官方原生 JS/Web Component 计划：未查证，引入前若考虑现成 renderer 应再确认 A2UI Lit renderer（Web Component，理论上可直接嵌原生 JS 页面）的成熟度——**这是本项目唯一可能免自研渲染器的候选，建议实测**。
- 二手评测中的数字（如 OpenUI Lang "3x faster / 67% fewer tokens"）为厂商口径，未独立验证。

**建议下一步**：
1. 用本项目的 3–5 个典型回答场景（含地图场景）手工写 spec 样例，先定 Pydantic schema（discriminated union）与前端注册表 API 草案，不动现有页面。
2. 实测 A2UI 的 Lit renderer 能否以 Web Component 方式嵌进我们的原生 JS 聊天页（能 → 评估；不能 → 走自研轻量渲染器路线）。
3. 设计 SSE 帧格式（`text_delta` / `ui_spec` / `action`），先做 buffer-then-parse，渐进渲染作为二期。
4. 写渲染器单元测试（固定 spec，不调 LLM）+ 降级路径用例，作为安全基线。
