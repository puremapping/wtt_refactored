# Phase 0 Research: 已获知信息清单（可读、可纠正）

**Date**: 2026-12-24 | **Feature**: `specs/005-known-info-list/` | **Spec**: [spec.md](./spec.md)

本特性是在**现有会话画像之上**加“用户可见的已知/缺失清单 + 确定性纠正/撤回”，不引入新框架、新数据库或外部服务。所有未知项均由 orchestrator 离线只读核对当前代码解决（零真实 LLM/网络/业务库），未派外部调研 agent——没有新技术选型，外部开源调研不产生额外收益。代码事实来自 `wtt_core/profile.py`、`app/services/conversation/{models,profile,__init__,orchestrator,guidance,prompts}.py`、`app/routers/{chat,me,deps}.py`。

---

## R1. 纠正通道：新增会话级结构化纠正端点，而不是复用 `/api/me/profile` 或只靠自然语言

### Decision

新增一个**会话作用域的结构化纠正写入口**（服务函数 + 薄路由），对当前会话画像做白名单、校验、合并与撤回，**不调用 LLM、不追加助手回复**；读取清单复用现有 `/api/chat`、`GET /api/session/{sid}` 已返回的 `profile/summary/ready`，不新增独立读端点（v1）。

### Rationale

代码中存在三条看似可用、实则边界不同的通道：

1. **`POST /api/me/profile`（`app/routers/me.py`）不可复用**：它是**登录账号资料**接口，`require_user`，读写 `users` 表的 `nickname/avatar_url/city/bio`；而本特性纠正的是**旅行会话画像** `Conversation.profile`（`destination/primary/hours/companions/...`），且必须覆盖**匿名会话**（004 与既有对话主路径允许 `current_user_optional` 匿名、进程内存 TTL）。实体、鉴权、存储、生命周期都不同；复用会把“当前会话纠正”错误地变成“账号长期资料修改”，滑向 G3 长期记忆/账号域，违反 spec 的 G3 排除项与写者边界。
2. **自然语言 `/api/chat` 纠正已部分可用，但不满足确定性验收**：`prompts.py` 已要求模型对否定/撤回输出 `字段名_remove`、“纠正以最新为准”，`_merge_profile` 也实现了合并。但它依赖两次 LLM 抽取/回复（非确定性、有成本），对“清单上点删除某个值 / 明确把 X 改成 Y / 撤回”这种**结构化、需 100% 校验与越权拒绝**的操作不适合作为唯一通道；SC-002/SC-003 要求修正确定性生效、非法/越权 100% 拒绝、零额外模型调用，自然语言通道无法稳定保证。
3. **直接服务端写会话画像**最符合宪法 II“模型负责表达，代码负责约束”与 004 既有模式（策略/兜底/校验都在服务端确定性执行）：清单 UI 的改/删/撤回翻译成对画像字段的确定性命令，经与聊天抽取**同一套** `_merge_profile`/`_remove`/校验规则落库，行为可离线单测、不新增模型调用。

### Alternatives considered

- **只做自然语言纠正（清单按钮仅帮用户拼一句“把 X 改成 Y”发到 `/api/chat`）**：零新写契约、天然支持匿名与登录；但保留 LLM 成本与非确定性，多值单删/明确撤回/非法与越权拒绝无法稳定达到 spec 的 100% 判定，清单“可纠正”退化为“帮你打字”。**否决为唯一通道**；自然语言纠正作为既有能力继续保留（不破坏），结构化端点作为清单编辑的确定性通道，二者写同一画像、同一合并语义。
- **复用 `/api/me/profile` 扩展旅行字段**：require_user 排除匿名、写 users 账号表、与 G3 长期资料/记忆耦合，跨实体且越写域。**否决**。
- **新增独立长期记忆/纠正历史表**：属 G3，spec 明确不做跨会话长期记忆与审计中心；本特性只改当前会话画像，不建表、不迁移。**否决**。

---

## R2. 纠正/撤回合并：复用 `_merge_profile`，但补“标量清空”与显式操作语义

### Decision

纠正服务把清单操作归一为一组**字段命令**，复用既有 `_merge_profile(old, new)` 的合并/校验/`_remove` 语义；对 `_merge_profile` 不支持的**标量字段清空**，在纠正服务内用一个小的确定性步骤显式处理（pop 标量键），**不改动聊天抽取路径与提示词**。

### Rationale

`app/services/conversation/profile.py::_merge_profile` 现状（已读码确认）：

- 标量字段：新值覆盖；`None/""/[]` 被**跳过**（不写空）；
- `xxx_remove`：仅当 `xxx` ∈ `LIST_FIELDS` 时，从列表删除给定项（先删后加）；
- 其余列表：去重累加；`primary_intensity` 夹到 1–5、`hours` 经 `_norm_hours` 归一 1–12、`primary` 必须在 `MOTIVATIONS` 七类内否则忽略。

`LIST_FIELDS = {secondary, interests, avoid, must_see}`（`wtt_core/profile.py`）。因此：

- **列表值删除/撤回**（如“不去博物馆了”→ `avoid`/`must_see` 移除某项、去掉一个兴趣）可直接构造 `{"must_see_remove": ["博物馆"]}` 走现有 `_remove`。
- **标量替换**（目的地、动机、时长、同伴、节奏、强度、出发地）走常规键覆盖，自动获得七类/范围/归一校验。
- **标量清空/整字段撤回**（如“没有小孩同行”清空 `companions`、“时长先不算”清空 `hours`、清空 `destination`）现有 `_merge_profile` 做不到：空值被跳过，`companions_remove` 又因 `companions` 不是列表字段而被忽略。spec FR-004/US2 明确要求删除/撤回这类值，故纠正服务需在合并后对显式 `clear`/`retract` 的**标量或整字段**做一次确定性 `pop`（或等价的显式失效），与列表 `_remove` 共同构成完整撤回语义。该补充只作用于“用户显式纠正命令”，不改变 LLM 抽取与 `_merge_profile` 对聊天流的既有行为，避免回归 004/既有对话测试。

### Alternatives considered

- **扩展 `_merge_profile` 让空值也能删除标量**：会改变聊天抽取合并的全局语义（模型偶尔输出空串/`null` 可能意外清空已确认画像），回归面大、影响 004 与既有画像测试。**否决**；改为纠正服务内、仅对显式用户命令生效的受控清空。
- **给所有标量也造 `xxx_remove` 键**：与现有“`_remove` 仅列表”约定不一致，且抽取提示词/模型并不产生标量 remove，形成两套私有约定。**否决**；用显式 op（`clear`/`retract`）在服务层表达，落画像时再决定 pop/`_remove`。

---

## R3. 读清单：复用现有会话读模型，缺口用纯函数与引导字段条件对齐，不新增加密端点

### Decision

清单展示数据复用 `/api/chat` 与 `GET /api/session/{sid}` 已返回的 `profile`（`public_profile` 已剔 `_`）、`summary`、`ready`、`turn`；新增一个**无 LLM、无网络**的纯函数视图构建器 `build_known_info_view(profile, turn, ready)`，把公开画像分组为“已知字段 / 待补缺口”，供服务端测试与（如 plan/契约决定）在既有会话读响应上**追加**可选 `known_info` 字段；v1 不强制新增独立 GET 端点。

### Rationale

- `public_profile()`（`wtt_core/profile.py`）已剔除 `_` 内部字段，`profile_summary()` 给一句话摘要，`Conversation.to_dict()` 已输出 `profile/turn/ready`，`GET /api/session/{sid}` 已返回这些——读通道足够。
- 缺口判定要与 004 引导一致：`_is_ready`（`profile.py`）条件为 `_turns>=2` 且有 `primary` 且（`hours` 或 `companions`）；`guidance.build_guidance_decision` 的字段条件同样是 `primary`、`destination`、`hours`、`companions`（`destination_open` 还依赖本轮用户文本，属实时对话状态，不是存储字段）。清单是“字段级已知/缺失”投影，因此缺口取**画像字段条件**：缺动机/目的地/时长/同伴等；`destination_open`（用户说“随便”）是引导实时话术状态，清单只表现为目的地“待确认/开放”，不复制实时策略决策。两者共享同一组字段谓词，单测锁定字段子集一致即可，避免在 JS 里另写一套会漂移的规则。
- 分组/标签/多值分列是展示逻辑；放后端纯函数可被 Web、测试与未来小程序下游复用，也满足“缺口与 guidance 一致”可离线断言。

### Alternatives considered

- **前端 JS 直接从 `profile` 推导分组与缺口**：零后端改动，但缺口/ready 规则在 JS 重写一遍，易与 `_is_ready`/guidance 漂移，SC-001“一致率 100%”难离线锁定，小程序下游也无法复用。**否决为唯一实现**；核心规则放后端纯函数，前端只渲染。
- **新增独立 `GET /api/session/{sid}/known-info`**：REST 清晰，但与现有 `GET /api/session` 返回高度重复，额外 OpenAPI 面与归属逻辑；v1 优先复用既有读响应（必要时 additive 字段），独立端点留待前端确有“不带 messages 刷新”需求再在 plan/tasks 评估。**暂不采用，不阻塞**。

---

## R4. 写操作归属与隔离：不能照搬 `GET /api/session` 的“无归属校验”

### Decision

结构化纠正写入口 MUST 在服务端强制会话归属：登录用户只能改自己 `user_id` 的持久化会话；匿名只允许走进程内存 TTL 的 `_ANON_SESSIONS`/`_anon_get` 会话 + 不可猜 `sid`，绝不写库；归属不符/会话不存在返回 403/404，不区分过细以免探测。写后经既有 `save_session` 持久化（匿名仍只内存），返回更新后的公开画像/摘要/ready/清单视图。

### Rationale

`GET /api/session/{sid}` 路由注释明确：只读、匿名内存、不触库、无越权面（匿名会话进程内、sid 不可猜），因此未做用户过滤。**写操作不能继承这一理由**：写会改画像并经 `save_session` 落库（登录态），若不校验归属，存在跨用户改画像的越权面（spec FR-008、SC-003 要求跨用户写成功次数为 0）。现有 `load_session(sid)`/`save_session` 是按“登录走库、匿名走内存”的 store 抽象（`app/services/conversation/store.py`，包 `__init__` 导出 `load_session/save_session` 与 `_anon_get/_ANON_SESSIONS`）；实现任务需用**归属感知**的加载：匿名走 `_anon_get`/内存判定，登录走带 `user_id` 过滤的库/历史存储（`history.py`/store 已按用户查会话），不能盲目 `load_session(sid)` 后无条件 `save_session`。若 store 当前不直接暴露“匿名 vs 库 + user_id”判定，这是 implement 阶段要在 store/服务内补齐的最小能力（不改公开契约、不迁移），并由越权/匿名/TTL 测试与 reviewer 重点验收。

### Alternatives considered

- **照 GET 一样不校验归属（依赖 sid 不可猜）**：只读可接受，写不可接受；违反 constitution III 与 spec FR-008/SC-003。**否决**。
- **纠正只允许登录用户**：会砍掉匿名主路径（004 与 `/api/chat` 都支持 `current_user_optional` 匿名内存会话），与 spec“匿名纠正仅内存 TTL”不符。**否决**；匿名用内存 store + sid 边界，登录用 user_id 边界。

---

## R5. 界面落点与契约面：Web 对话页侧边清单 + 一个 additive 写端点；小程序下游不在本期

### Decision

基础版在现有 Web 对话/控制台界面（`app/templates/chat.html` 或对应对话页 + `app/static/` JS/CSS）侧边/对应区域渲染清单与纠正控件；新增**一个**会话纠正写端点（薄 router，建议独立文件 `app/routers/session_profile.py`，`main.py` 仅 additive `include_router` 一行），OpenAPI baseline 与前端契约**有意更新**并补契约测试；`/api/chat` 请求/响应字段保持不变。小程序 mvp 经既有 `/api/context`、`wtt_core` 与公开能力下游复用，本期不强制交付小程序清单编辑。

### Rationale

- 004 明确“不做前端页面改动”，并把“已获知信息清单 UI”留给 G1 下一特性（004 spec Assumptions）；005 正是该前端 + 画像反馈闭环，写域天然包含对话页模板/静态资源与新 router/service/测试，与 004 后端写域不重叠（004 已提交 `244c4f2`）。
- constitution IV 把 `app/routers/chat.py`、`app/main.py`、OpenAPI baseline、共享 CSS 列为共享/单一负责人收口。为最小化冲突与回归，写端点放**新 router 文件**而非继续改 004 碰过的 `routers/chat.py`；`main.py` 只加一行 include（additive），OpenAPI/前端 baseline 按契约先行有意更新 + 测试，不绕过 `test_openapi_contract.py`/`test_frontend_contract.py`/`walks.test.js`。
- 单进程同源、Vite 多页、7 个入口文件名契约（`index/chat/me/login/console/console-denied/admin` + `assets/`）保持；只改对话页内容与静态资源，不重命名入口、不引重框架、不让模型直吐 HTML（constitution Additional Constraints、spec FR-011）。

### Alternatives considered

- **把新端点塞进 `routers/chat.py`**：少一个文件，但继续在 004/共享路由上叠加，违背共享文件单一负责人与最小写域冲突。**否决**；独立 router + main additive include。
- **本期同步做小程序清单编辑**：下游 mvp 走 `wtt_core`/`/api/context` 注入、技术栈与发布节奏不同，spec Assumptions 已将其列为下游复用而非强制；同步做会扩大写域与验收面。**推迟**，Web 先行。

---

## 未决项处置

无 `NEEDS CLARIFICATION` 遗留：界面落点（Web 默认）、纠正通道（会话级结构化端点 + 复用合并）、读通道（复用现有会话读模型 + 纯视图函数）、归属隔离（匿名内存 / 登录 user_id）、持久化（不建表、不长期记忆）均有基于现有代码的合理默认与被否方案。端点确切路径/字段命名、store 归属 API 的具体函数拆分、前端组件粒度留给 `/speckit.tasks` 与 implement 任务书；契约边界见 [contracts/known-info-contracts.md](./contracts/known-info-contracts.md)，实体/字段/操作见 [data-model.md](./data-model.md)。
