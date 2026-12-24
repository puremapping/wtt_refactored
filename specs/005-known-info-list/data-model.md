# Phase 1 Data Model: 已获知信息清单（可读、可纠正）

**Date**: 2026-12-24 | **Feature**: `specs/005-known-info-list/`

本特性**不新增数据库表、不做迁移、不建长期记忆/审计存储**（G3 排除）。所有状态都投影自现有 `Conversation.profile`（dict）与 `wtt_core/profile.py` 的公开字段定义；纠正只是对**当前会话画像**的一组确定性字段命令，经既有 `_merge_profile`/`_remove` 合并语义（补一个仅对显式命令生效的标量清空）写回。生产不新增 correction/retraction 事件表——会话内“当前值 + 失效值”由画像合并与 `_remove`/pop 表达；`simulation` 的 TruthTracker/corrections 是 004 离线评估专用，**不与生产画像存储混用**。

---

## 1. 复用的权威画像字段（只读基准）

来源：`wtt_core/profile.py` `PROFILE_FIELDS` / `LIST_FIELDS` / `MOTIVATIONS` / `public_profile` / `clean_field_value`。

| 字段 | 含义 | 形态 | 可编辑 | 校验/归一（现有） |
|---|---|---|---|---|
| `destination` | 目的地城市 | 标量 str | ✅ replace/clear | 清洗占位词；城市数据边界在既有行程/对话下游，不在画像写入新造白名单 |
| `origin` | 出发地 | 标量 str | ✅ replace/clear | 清洗占位词 |
| `primary` | 主动机（七类） | 标量 enum | ✅ replace/clear | 必须 ∈ `MOTIVATIONS`，否则 `_merge_profile` 忽略 |
| `primary_intensity` | 动机强度 | 标量 int 1–5 | ✅ replace | `int()` + 夹到 1–5 |
| `hours` | 可用时长（小时） | 标量 int 1–12 | ✅ replace/clear | `_norm_hours`（天/日 ×8，越界返回 None 不写） |
| `companions` | 同伴（独自/情侣/父母/朋友/带娃等） | 标量 str | ✅ replace/clear | 清洗 + 长度上限；枚举为提示词约定，服务端做有界字符串而非硬新枚举 |
| `pace` | 节奏（紧凑/适中/松散） | 标量 str | ✅ replace/clear | 清洗 + 有界长度 |
| `secondary` | 次要动机 | **列表** str | ✅ add/remove_value/replace/clear | 去重累加；`_remove` 删值；每项有界 |
| `interests` | 兴趣点 | **列表** str | ✅ 同上 | 同上 |
| `avoid` | 明确不想要 | **列表** str | ✅ 同上（撤回“不去 X”= remove `avoid`/`must_see` 项） | 同上 |
| `must_see` | 必去清单 | **列表** str | ✅ 同上 | 同上 |
| `summary` | LLM 生成的一句话概括 | 标量 str | ❌ **不开放纠正** | 派生文本（`profile_summary`/抽取），非结构化事实；清单只读展示，不接受直接写 |

- **内部字段**：所有 `_` 开头键（如 `_turns`、`_delegated_to`、004 的 `guidance` 决策）**不可读于清单视图、不可经纠正写入**；`public_profile()` 已剔除 `_` 键，纠正白名单再显式拒绝一次（纵深防御）。
- **不可写域**：引导策略/版本/原因码、004 评估 persona/ground-truth、`strategy_mode`、密钥/鉴权字段，一律不是纠正字段（spec FR-006）。

---

## 2. KnownInfoView（清单只读投影）

由新纯函数 `build_known_info_view(profile: dict, turn: int, ready: bool) -> dict`（建议 `app/services/conversation/known_info.py`）从公开画像 + 轮数/ready 计算，**不调 LLM、不读网络/DB**。

### 2.1 结构

```text
KnownInfoView
├── groups: [ProfileGroup]          # 已知字段分组（仅含当前有值的公开字段）
│   ├── field: str                  # PROFILE_FIELDS 键，如 "must_see"
│   ├── label: str                  # 展示名（中文，服务端常量，不来自模型）
│   ├── kind: "scalar" | "list"
│   ├── value: str | list[str]      # 清洗后的公开值（list 字段逐项）
│   ├── editable: bool              # summary=False，其余结构化字段=True
│   └── list_field: bool            # = field ∈ LIST_FIELDS，决定单值删/增控件
├── missing: [MissingGap]           # 待补关键缺口（字段级，与引导字段条件对齐）
│   ├── field: str                  # primary | destination | hours | companions ...
│   ├── label: str
│   ├── priority: int               # 与引导缺口优先级一致（数字越小越优先）
│   └── blocking_ready: bool        # 是否为 _is_ready/引导 ready 条件之一
├── ready: bool
├── turn: int
└── empty: bool                     # 无任何已知公开事实 → 前端显示空态
```

### 2.2 缺口字段条件（与 004 对齐，不复制实时策略）

- `primary` 缺失：`not profile.get("primary")`（七类之一）。
- `destination` 缺失/开放：`clean_field_value(profile.get("destination"))` 为空；实时“用户说随便/都行”的 `destination_open` 话术状态属 004 `guidance`，清单只表现为目的地待确认，不重算意图文本。
- `hours` 缺失：无有效 `hours`（`_norm_hours` 后为空）。
- `companions` 缺失：`companions` 清洗后为空。
- ready 上下文：`_is_ready` = `_turns>=2` 且有 `primary` 且（`hours` 或 `companions`）；清单 `ready/turn` 直接取会话值，缺口 `blocking_ready` 标注 `primary/hours/companions`。
- `secondary/interests/avoid/must_see/pace/origin/intensity` 为丰富性字段，**不计入阻塞 ready 的主缺口**（可在分组中展示/可编辑，但不进最高优先 missing）。

> 一致性要求：`missing` 的字段集合与 004 `guidance.build_guidance_decision` 在**无本轮用户文本的画像字段子集**上的 `target_gap`/字段条件一致；离线测试锁定该子集，避免 JS/视图另写漂移规则。实时 `destination_open`/纯反问兜底仍归 004 guidance，不在本视图复制。

---

## 3. ProfileCorrection（纠正/撤回命令）

清单 UI 的一次提交 = 一个 `CorrectionBatch`（可含多条 `CorrectionOp`，同一会话、同一归属校验、一次合并落库）。

### 3.1 命令与操作枚举

```text
CorrectionBatch
├── session_id: str
├── corrections: [CorrectionOp]
└── （服务端从鉴权/会话存储得到 user_id / 匿名态，不信任客户端传 user_id）

CorrectionOp
├── field: str          # 必须 ∈ EDITABLE_FIELDS（公开结构化字段，非 summary、非 _ 内部、非策略/评估域）
├── op: CorrectionOpType
├── value: Any?        # replace/add 的值；remove_value 的被删项；clear 可空
└── values: list?      # 列表批量 add/remove（可选）

CorrectionOpType = "replace" | "add" | "remove_value" | "clear"
```

| op | 适用 | 落画像方式（复用/新增） |
|---|---|---|
| `replace` | 标量或整列表 | 构造常规键走 `_merge_profile`：标量覆盖；列表整体/去重累加；自动获得 `primary/hours/intensity` 校验归一 |
| `add` | 仅 `LIST_FIELDS` | 常规列表键，`_merge_profile` 去重累加 |
| `remove_value` | 仅 `LIST_FIELDS` | 构造 `{"<field>_remove": [项...]}`，走既有列表删除（先删后加） |
| `clear` | 标量或整字段/整列表撤回 | 列表：`_remove` 全量或 pop；**标量**：`_merge_profile` 不支持空值删除，由纠正服务在合并结果上**显式 `pop(field)`**（仅对用户显式 clear/retract 命令） |

### 3.2 校验规则（服务端，代码负责约束）

1. **字段白名单**：`field ∈ EDITABLE_FIELDS` = `PROFILE_FIELDS - {summary}` 且不以 `_` 开头；拒绝 `guidance/strategy*/persona/ground_truth/*_remove` 作为直接写字段（`_remove` 仅由服务端从 `remove_value` op 内部生成）。
2. **操作与形态匹配**：`add/remove_value` 仅用于 `LIST_FIELDS`；标量用 `replace/clear`；类型不符（对列表传标量、对 int 字段传对象等）返回 400，不部分写入（批次先整体校验，再合并）。
3. **值校验/归一**：复用 `clean_field_value`、`MOTIVATIONS`、`_norm_hours`、强度 1–5、列表项为有界非空字符串；非法 `primary/hours/intensity` 按既有规则忽略/拒绝（纠正场景应**显式 400 + 可读信息**还是静默忽略，plan/tasks 定；倾向：用户主动纠正给明确反馈，非法值 422/400，区别于 LLM 抽取的宽容忽略）。城市/目的地不在画像写入新造硬白名单，继续由既有行程/对话数据边界在下游拦截（不绕过、不新增不一致）。
4. **批次原子性**：先对所有 op 做白名单/形态/值校验与归属加载，任一非法则整批不写、返回逐项错误；通过后才合并 + `save_session`。

### 3.3 合并与失效语义

- 列表撤回/删除：`_remove` 先删后加，旧值从列表移除；`avoid/must_see/interests/secondary` 的单值删除不误伤同字段其他值。
- 标量替换：新值覆盖，旧值失效（如目的地西安→成都、同伴“小孩”→“父母”）。
- 标量/整字段清空：显式 `pop`，使 `destination/companions/hours/pace/origin/...` 回到缺失；后续 guidance/ready/推荐读取不到旧值。
- 已撤回值不复活：后续合并/对话抽取若再次带来同一旧值，按既有“最新为准/去重”处理；用户显式撤回优先（不新增长期墓碑表，会话内 pop/`_remove` 即足够；跨会话长期记忆属 G3）。

---

## 4. 归属、会话加载与持久化（写操作安全模型）

来源：`app/routers/chat.py`（`current_user_optional`、匿名内存、`GET /api/session` 只读无校验的既有理由）、`app/routers/deps.py`（`current_user_optional`/`require_user`）、`app/services/conversation/store.py` 与包导出（`load_session/save_session/_anon_get/_ANON_SESSIONS`）、`app/routers/history.py`（登录会话按 `user_id` 查）。

```text
CorrectionRequest(sid, user=current_user_optional)
├── user 为 None（匿名）
│   ├── 仅允许进程内存 TTL 会话：_anon_get(sid) / sid ∈ _ANON_SESSIONS
│   ├── 不触库、不跨重启；TTL/锁沿用 store（ANON_TTL/_ANON_LOCK）
│   ├── 命中 → 合并 + _anon_put/save_session（仍内存）；否则 404/403
└── user 存在（登录）
    ├── 经 user_id 作用域加载持久化会话（store/history 的用户过滤路径）
    ├── 校验 conv.user_id == user["id"]；不匹配/不存在 → 404（不区分，防探测）
    ├── 合并 + save_session（登录走既有库存储）
    └── 禁止把“库持久化会话”当匿名内存会话写；禁止无 user_id 的盲 load+save
```

- **不得照搬 `GET /api/session/{sid}` 的无归属校验**：该路由是只读、匿名内存、不触库，注释明确“无越权面”；写会改画像并可能落库，必须有上述归属边界（spec FR-008、SC-003：跨用户写成功 = 0、匿名落库 = 0）。
- 若现有 `load_session(sid)` 不直接区分“匿名内存 vs 库”或不返回 `user_id`，implement 需在 store/纠正服务内补最小归属感知加载（复用 `_anon_get` 与登录用户作用域查询），**不改公开 `/api/chat` 契约、不做数据库迁移**；该能力与越权/匿名/TTL 测试是 reviewer 重点。

---

## 5. CorrectionResult（写后响应）

```text
CorrectionResult
├── ok: true
├── session_id: str
├── profile: dict          # public_profile(conv.profile)，已剔 _
├── summary: str           # profile_summary
├── ready: bool
├── turn: int
├── known_info: KnownInfoView   # 写后最新清单视图（前端直接刷新）
└── applied: [ {field, op, ok:true} ... ]   # 逐项结果；整批失败时不返回部分 applied

错误：400/422 校验（字段/形态/值，逐项可读信息）、401（需要登录的持久化作用域不匹配）、
      403/404（归属不符/会话不存在，统一模糊）、429（沿用限流）、500 不泄露内部细节。
```

不追加助手/用户聊天消息、不调用 LLM、不产生 tool_calls；纠正结果通过更新后的画像与清单体现，下一次 `/api/chat` 轮次自然使用新画像。

---

## 6. 字段约束索引（Entity.field）

- **KnownInfoView**：`groups[].field ∈ PROFILE_FIELDS`；`kind ∈ {scalar,list}`；`list_field = field ∈ LIST_FIELDS`；`missing[].field ∈ {primary,destination,hours,companions,...}`；`empty/ready/turn` 来自画像与会话。
- **ProfileCorrection**：`field ∈ EDITABLE_FIELDS = PROFILE_FIELDS − {summary}` 且非 `_` 前缀、非 `guidance*`/`strategy*`/`*_remove`(直写)；`op ∈ {replace,add,remove_value,clear}`；`add/remove_value ⇔ field ∈ LIST_FIELDS`；`primary ∈ MOTIVATIONS`、`hours 1–12`、`primary_intensity 1–5`、列表项有界非空 str。
- **Conversation.profile（复用，不新建表）**：公开键为第 1 节字段；`_` 内部键（`_turns`、`_delegated_to`、`guidance` 等）不进视图、不可纠正写；`guidance` 是 004 内部决策，`to_dict()` 已排除。
- **归属**：匿名 = `_ANON_SESSIONS`/`_anon_get` + TTL，不写库；登录 = 持久化会话 `user_id` 匹配；失败不部分写入、不跨用户。
