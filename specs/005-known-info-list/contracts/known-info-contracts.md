# Contracts: 已获知信息清单（可读、可纠正）

**Feature**: `specs/005-known-info-list/` | **Date**: 2026-12-24

本文件冻结 005 的会话清单读模型与纠正写契约。它们是对 004 `guidance-eval-contracts.md` C1–C9（`/api/chat` 策略开关、GuidanceDecision、隐私隔离等）的**增量补充**：**不修改** `POST /api/chat` 的请求/响应字段与两次模型调用语义（004 C1/C3/C9 继续成立）。所有新端点默认离线、零真实 LLM；字段名以 `wtt_core/profile.py` 为准。

---

## K1. 读模型：复用现有会话响应，不新增强制读端点

清单展示数据来自既有通道，前端不要求新 GET：

- `POST /api/chat` 响应已含：`session_id, reply, profile(public), summary, turn, ready, tool_calls, logged_in, delegated_to`（`app/routers/chat.py`）。
- `GET /api/session/{session_id}` 已含：`session_id, messages, profile(public), summary, turn, ready`（只读、匿名内存、不触库）。
- `profile` 已经 `public_profile()` 剔除所有 `_` 开头内部字段；`summary` 为 `profile_summary()` 一句话摘要。

**可选 additive 字段**：若前端需要服务端统一分组/缺口，可在 `GET /api/session/{sid}` 与纠正写响应上**追加** `known_info`（K4），不改动既有字段；`POST /api/chat` 响应本期**不追加**字段（保持 004 公开契约与 OpenAPI baseline 中 chat 路径不变）。是否暴露独立 `GET .../known-info` 留 `/speckit.tasks` 按前端刷新需求定；v1 不强制。

---

## K2. 纠正写端点（新增，唯一新 HTTP 写面）

`POST /api/session/{session_id}/corrections`

- **鉴权**：`current_user_optional`（与 `/api/chat` 一致，允许匿名）；归属与持久化边界见 K5。**不**使用 `require_user`——那会排除匿名主路径；也**不**复用 `/api/me/profile`（后者是 `require_user` + `users` 账号表 `nickname/avatar_url/city/bio`，非旅行会话画像）。
- **副作用**：加载当前会话画像 → 归属校验 → 整批校验 → 经 `_merge_profile`/`_remove` + 标量清空合并 → `save_session`；**不调用 LLM、不追加 user/assistant 聊天消息、不产生 tool_calls、不触发行程生成**。
- **限流**：沿用会话/用户限流中间件（匿名严、登录宽），超限 `429`。
- **路由归属**：建议独立薄 router `app/routers/session_profile.py`，`app/main.py` 仅 additive `include_router` 一行；**不修改** 004 写过的 `app/routers/chat.py`（共享文件单一负责人，constitution IV）。

### 请求示例

```json
{
  "session_id": "ses_xxx",
  "corrections": [
    { "field": "destination", "op": "replace", "value": "成都" },
    { "field": "companions", "op": "replace", "value": "父母" },
    { "field": "must_see", "op": "remove_value", "value": "博物馆" },
    { "field": "interests", "op": "add", "values": ["咖啡馆", "古建筑"] },
    { "field": "hours", "op": "clear" }
  ]
}
```

> `session_id` 以路径为准；body 内同名字段仅作一致性校验，**user_id/匿名态绝不采信客户端传入**，由服务端从 cookie/会话存储解析。

### 响应 `200`（CorrectionResult）

```json
{
  "ok": true,
  "session_id": "ses_xxx",
  "profile": { "destination": "成都", "companions": "父母", "must_see": ["大熊猫基地"] },
  "summary": "成都 · 和父母一起 · 必去：大熊猫基地",
  "ready": true,
  "turn": 6,
  "known_info": { "groups": [], "missing": [], "ready": true, "turn": 6, "empty": false },
  "applied": [
    { "field": "destination", "op": "replace", "ok": true },
    { "field": "must_see", "op": "remove_value", "ok": true }
  ]
}
```

错误：`400/422` 字段/形态/值校验失败（整批不写入，逐项可读 `detail`）；`401` 需要登录作用域而凭据无效；`403/404` 归属不符或会话不存在（统一模糊，不区分过细以防探测）；`429` 限流；`500` 不回显内部细节/密钥。

---

## K3. CorrectionOp 与字段/操作契约

- `CorrectionOp`：`{ field: str, op: "replace"|"add"|"remove_value"|"clear", value?: Any, values?: list }`。
- **可编辑字段白名单** `EDITABLE_FIELDS = PROFILE_FIELDS − {summary}`，且：
  - 不以 `_` 开头（拒绝 `_turns`、`_delegated_to`、`guidance` 等）；
  - 不是 `guidance*`/`strategy*`/`*_remove`/persona/ground-truth/密钥等策略评估或内部域；`_remove` 键只能由服务端从 `remove_value` op 内部生成，不接受客户端直写。
  - `summary` 为派生概括（`profile_summary`/抽取生成），只读，不接受纠正。
- **列表字段** `LIST_FIELDS = {secondary, interests, avoid, must_see}`：
  - `add`：常规列表键 → `_merge_profile` 去重累加；
  - `remove_value`：服务端转 `{"<field>_remove": [项...]}` → 既有列表删除（先删后加），支持单值删/批量；
  - `replace`：整列表替换；`clear`：清空整组。
- **标量字段**（`destination, origin, primary, primary_intensity, hours, companions, pace`）：
  - `replace`：常规键覆盖，自动获得 `primary ∈ MOTIVATIONS`、`hours 1–12`（`_norm_hours`）、`primary_intensity 1–5`、字符串清洗/长度等既有校验；
  - `clear`：`_merge_profile` 对空值跳过、`_remove` 仅列表生效，故由纠正服务在**显式 clear/retract** 时对合并结果做受控 `pop(field)`（仅用户显式命令，不改聊天抽取/`_merge_profile` 对 LLM 流的既有行为）。
- **批次原子性**：先加载+归属校验+对全部 op 做白名单/形态/值校验，任一失败则整批不写、不返回部分 `applied`；通过后统一合并并 `save_session`。
- 城市/目的地不在画像写入新造硬白名单：清洗为有界字符串，不绕过既有行程/对话支持城市数据边界（不支持城市仍由下游行程/机构/数据边界按 004 与既有规则拦截）。

---

## K4. KnownInfoView JSON（清单读模型）

`build_known_info_view(profile, turn, ready)` 纯函数输出（无 LLM/网络/DB）：

```json
{
  "empty": false,
  "ready": true,
  "turn": 6,
  "groups": [
    { "field": "destination", "label": "目的地", "kind": "scalar", "value": "成都", "editable": true, "list_field": false },
    { "field": "must_see", "label": "必去", "kind": "list", "value": ["大熊猫基地"], "editable": true, "list_field": true }
  ],
  "missing": [
    { "field": "hours", "label": "可用时长", "priority": 2, "blocking_ready": true }
  ]
}
```

- `groups[]` 仅含当前有值的公开字段；`kind ∈ {scalar,list}`；`list_field = field ∈ LIST_FIELDS`；`label` 为服务端中文常量（不来自模型/用户文本）。
- `missing[].field` 取画像字段级缺口：`primary`（七类动机）、`destination`（空/占位）、`hours`、`companions` 等；`primary/hours/companions` 与 `_is_ready` 的 ready 条件对齐，`blocking_ready=true`。实时 `destination_open`/纯反问兜底是 004 guidance 的对话状态，清单只表现目的地“待确认/开放”，不复制实时策略决策；字段子集一致性由离线测试锁定。
- 视图是 `public_profile` 的投影：任何 `_` 键、`guidance`、策略/评估/密钥字段不得出现在 `groups/missing`。

---

## K5. 归属、隔离与公开契约

- **匿名（无登录用户）**：仅允许进程内存 TTL 会话（`_anon_get(sid)` / `sid ∈ _ANON_SESSIONS`，沿用 `ANON_TTL`/`_ANON_LOCK`）；**不触库、不跨重启、不跨用户**；内存未命中按 403/404 处理，不把库持久化会话当匿名内存写。
- **登录用户**：经 `user_id` 作用域加载持久化会话（store/history 的用户过滤路径），校验会话归属 `conv.user_id == user["id"]`；不匹配或不存在统一 `404`（不区分“不存在”与“无权”，防探测）；写后经既有 `save_session` 落库。
- **不得照搬 `GET /api/session` 的无归属校验**：该路由只读、匿名内存、不触库，注释明确无越权面；写会改画像并可能落库，必须有上述归属边界（spec FR-008、SC-003：跨用户写成功 = 0、匿名落库 = 0）。
- 不写行为事件原文、不返回密钥/内部字段；机构地区智能体接管轮中本地纠正不覆盖机构回复、不向机构写本地行程，降级回本地后纠正才作用于本地画像。
- **OpenAPI/前端契约**：新增端点属有意契约变更——更新 `tests/baseline/openapi-baseline.json` 与前端契约/`web/tests/walks.test.js` 预期，跑 `test_openapi_contract.py`、`test_frontend_contract.py`、`node --test web/tests/walks.test.js`、`cd web && pnpm build`；`POST /api/chat` 路径 schema 与 004 C1/C9 保持不变。

---

## K6. 复用与非目标

- 纠正与聊天自然语言抽取共用同一画像真相与 `_merge_profile`/`_remove`/校验；自然语言纠正（`/api/chat` + `字段_remove` + 最新为准）作为既有能力保留，结构化端点是清单 UI 的确定性、零额外 LLM 通道，二者不冲突。
- `/api/me/profile` 是账号资料（`users.nickname/avatar_url/city/bio`，`require_user`），**不是**旅行会话画像，本特性不扩展/不复用它做会话纠正。
- 不新增数据库表/迁移、不建长期记忆/纠正历史/记忆审批中心（G3）、不做信源权重自学习（G2）、不做生成式卡片/地图/图片（G4）、不改 004 引导/模拟/门禁与 M3/M4 算法；小程序 mvp 经 `wtt_core`/`/api/context` 下游复用，本期不强制交付小程序清单编辑。
