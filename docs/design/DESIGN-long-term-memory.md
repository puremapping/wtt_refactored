# 长期记忆候选与确认机制设计规范（Long-Term Memory Candidate Confirmation Standard）

**状态**：PR #5 规范已冻结；**方案甲增量（AUTO-1 对话后自动提取 + 用户开关、AUTO-2 纯查看/编辑面板、AUTO-3 显式意图捕获）与 owner R1/R2 返工（FIX-A rejected 不复活、FIX-B 默认开启 + 显式降噪 + 非阻塞项）已同步**（对齐 `specs/010-memory-candidates/contracts/memory-contracts.md` 契约 K1–K7、`data-model.md` §1–§8，分支 `feat/010-auto-extract`） | **日期**：2026-12-26

本文面向**长期记忆服务实现者、路由维护者、数据库维护者与前端维护者**，定义 010「长期记忆候选与确认机制」的 4 个稳定偏好字段与有界值域、35 个敏感词与三闸保护、候选表 9 列 / 记忆表 8 列（Memory 接口输出 9 键）与自动提取用户开关表（2 列，动态建表）及拒绝项明细表（3 列，动态建表）DDL、候选三态状态机与幂等规则（含跨会话拒绝不复活）、来源证据片段截取、**9 个 HTTP 操作（`/api/memories*` 共 5 个 OpenAPI path key）**与隔离写限流、对话后自动提取钩子与纯本地显式意图捕获（默认开启 + 面板常驻提示 + 确认门禁）、前端 6 个纯函数与 `web/me.html` 纯查看/编辑面板契约（只维护 `web/` 一套，`app/templates/me.html` 与 `app/static/` 零改动）、离线/OpenAPI 基线与兼容边界。字段级约束权威定义为 `data-model.md`，契约权威为 `contracts/memory-contracts.md`；本文与二者冲突时以二者为准。

---

## 1. 字段、枚举与值域契约（K1）

### 1.1 四个字段与常量

`MEMORY_FIELDS` 固定为 `("pace", "companions", "interests", "avoid")`，仅这 4 个字段允许进入长期记忆；中文标签由 `FIELD_LABELS` 给出：

| 字段 key | 中文标签 `FIELD_LABELS[field]` | 类型 | 值域 |
|---|---|---|---|
| `pace` | 节奏偏好 | str（标量） | ∈ `PACE_VALUES` = `("紧凑", "适中", "松散")`，strip 后精确匹配 |
| `companions` | 常用同伴 | str（标量） | ∈ `COMPANION_VALUES` = `("独自", "情侣", "父母", "朋友", "带娃")`，strip 后精确匹配 |
| `interests` | 兴趣点 | list[str]（列表） | 每项 1–60 字、非敏感、清洗后非空占位项跳过、去重保序、1–30 项 |
| `avoid` | 避免项 | list[str]（列表） | 同 `interests`：`LIST_MEMORY_FIELDS` = `frozenset({"interests", "avoid"})` |

服务模块 `app/services/long_term_memory.py` 自有模块常量（不新增 env，不 import 私有校验符号）：

| 常量名 | 值 |
|---|---|
| `MEMORY_FIELDS` | `("pace", "companions", "interests", "avoid")`（固定顺序） |
| `FIELD_LABELS` | `{"pace": "节奏偏好", "companions": "常用同伴", "interests": "兴趣点", "avoid": "避免项"}` |
| `LIST_MEMORY_FIELDS` | `frozenset({"interests", "avoid"})` |
| `PACE_VALUES` | `("紧凑", "适中", "松散")` |
| `COMPANION_VALUES` | `("独自", "情侣", "父母", "朋友", "带娃")` |
| `CANDIDATE_STATUSES` | `("pending", "accepted", "rejected")` |
| `CANDIDATE_ACTIONS` | `frozenset({"confirm", "reject"})` |
| `MAX_ITEM_LEN` | `60`（单个字符串或列表项最大字符数，strip 后计） |
| `MAX_LIST_ITEMS` | `30`（列表最多项数） |
| `EVIDENCE_MAX_LEN` | `60`（`evidence` 片段最大字符数） |
| `LONG_DIGIT_RUN_LEN` | `11`（证据片段敏感闸：连续 11 位及以上数字视为疑似证件/账号串，证据置 `""`；`_LONG_DIGIT_RUN_RE = re.compile(rf"\d{{{LONG_DIGIT_RUN_LEN},}}")`，避免误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`） |
| `MAX_SESSION_ID_LEN` | `100`（`session_id` 最大字符数） |

其余画像字段（`destination`/`origin`/`hours`/`primary`/`secondary`/`primary_intensity`/`must_see`/`summary` 及 `_` 内部键）一律视为本次旅行参数，**不生成候选、不写入长期记忆**。

### 1.2 值域校验 `validate_memory_value(field, value)`

统一由 `validate_memory_value(field, value)` 强制，非法一律抛 `ValueError`（路由转 **400**）：

- `field` 非 `MEMORY_FIELDS` 成员（含未知字段）→ `ValueError("不支持的记忆字段")`。
- `field == "pace"`：`isinstance(value, str)` 且 `value.strip()` ∈ `{"紧凑", "适中", "松散"}` 且不 `is_sensitive` → 返回 `value.strip()`；否则 `ValueError`。
- `field == "companions"`：str 且 `value.strip()` ∈ `{"独自", "情侣", "父母", "朋友", "带娃"}` 且不敏感 → 返回 strip 后值；否则 `ValueError`。
- `field in LIST_MEMORY_FIELDS`：
  - 必须 `isinstance(value, list)`（拒绝 str/tuple/dict/None），每项必须 `isinstance(item, str)`；
  - 每项经 `wtt_core.profile.clean_field_value(item)` 清洗；**清洗后为空或为占位词 → 跳过该项**（不报错）；
  - 清洗后非空项若 `len(item) > 60` 或 `is_sensitive(item)` → **抛 `ValueError`**（超长与敏感直接拒绝，不静默吞）；有效项长度须在 1–60 字之间；
  - 去重保序后列表为空 → 抛 `ValueError`；长度 `> 30` 项 → 抛 `ValueError`；通过则返回规范化 `list`。
- 非枚举标量（如 `pace="慢"`、`companions="和爸妈一起"`）处理规则分两阶段：
  - **候选生成时（`extract_profile_candidates`）**：捕获 `ValueError` 直接**跳过该字段**，不生成候选、不抛错、不强行改写归类或猜测映射；
  - **确认/编辑写入时（`confirm`/`update_memory`）**：抛 `ValueError`，HTTP 返回 **400** 且零写库。

格式化 `format_value_text(field, value)`：列表字段返回 `"、".join(str(x) for x in value)`，标量字段返回 `str(value)`。

候选与记忆粒度：**按字段一条候选、按字段一条记忆**（每个登录用户长期记忆至多 4 行；列表字段的值是该字段归一后的完整字符串列表，编辑/确认时传完整列表）。

---

## 2. 敏感词保护契约（K2）

### 2.1 `SENSITIVE_KEYWORDS` 冻结词表

`is_sensitive(text) -> bool`：非 str 按 `str(text)` 处理；`SENSITIVE_KEYWORDS` 任一子串出现在 `text` 中即返回 True（子串匹配，中文原样）。

> 口径说明：`data-model.md` §3 冻结元组字面列出 **35 个敏感词**；实现与验收以该元组字面值为准，下表与下方代码块**逐字全列全部 35 个词项**。

`SENSITIVE_KEYWORDS` 全量列表（与 `data-model.md` §3 元组逐字一致）：

```python
SENSITIVE_KEYWORDS = (
    "身份证", "银行卡", "手机号", "电话号码", "电话", "微信",
    "家庭住址", "住址", "户口本", "护照",
    "健康", "病史", "病历", "癌症", "艾滋", "糖尿病", "高血压",
    "宗教", "佛教", "基督教", "伊斯兰", "道教", "穆斯林",
    "党员", "政治立场", "党派", "同性恋", "异性恋", "性取向",
    "怀孕", "流产", "工资", "收入", "存款", "资产",
)
```

逐项清单：身份证、银行卡、手机号、电话号码、电话、微信、家庭住址、住址、户口本、护照、健康、病史、病历、癌症、艾滋、糖尿病、高血压、宗教、佛教、基督教、伊斯兰、道教、穆斯林、党员、政治立场、党派、同性恋、异性恋、性取向、怀孕、流产、工资、收入、存款、资产。

### 2.2 三闸拦截

1. **第一闸（候选提取）**：字段值（含列表任一项）命中敏感词时，不生成候选——列表项敏感使 `validate_memory_value` 抛 `ValueError`，从而使**整字段在提取阶段被跳过**（「敏感永不进候选」，宁缺毋滥，不静默剔除单条后留下半截列表）。
2. **第二闸（确认/编辑写入）**：`act_on_candidate(..., "confirm", ...)`（含编辑后的 `value`）与 `update_memory` 以及 `validate_memory_value` 内部均检查 `is_sensitive`，命中即抛 `ValueError` → HTTP **400** 且**零写库**。防止用户或调用方绕过候选提取直接把敏感信息写入 `long_term_memories`。
3. **第三闸（证据片段，见 §5.1）**：`find_evidence_snippet` 截取用户原话片段后，命中 `is_sensitive(snippet)` **或**含连续 11 位及以上数字（`LONG_DIGIT_RUN_LEN = 11`）即返回 `""` 不落库，避免从原话窗口泄漏证件/账号数字串；截取前把回看起点扩展到完整数字串开头以防截到半截数字。阈值 11 位不误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`。

词表刻意**不放宽泛单字或泛词**（不放「政治」以免误伤「政治历史景点」类兴趣、不放「病」单字以免误伤「看病/药材文化」类正常词）；正常兴趣样例如「古建筑」「咖啡馆」「美食」「博物馆」均不得被误判敏感。不用 LLM 判断敏感（零 LLM 与确定性要求）。

---

## 3. 数据表 DDL 与行字段（K3，`data-model.md` §2）

两张表 DDL 与 `data-model.md` §2 逐字一致：**候选表 9 列 / 记忆表 8 列（Memory 接口输出 9 键）**——`memory_candidates` 物理列为 **9 列**，`long_term_memories` DDL 物理列为 **8 列**，下方列名清单一个不差；API 层 `Candidate` 输出 11 键、`Memory` 输出 9 键（含 `field_label`/`value_text` 等派生/标签字段，且不含 `user_id`）。DDL 追加在 `app/core/db.py` 的 `SCHEMA` 末尾（幂等 `CREATE TABLE IF NOT EXISTS`）；服务写库前执行 `_ensure_tables(conn)` 兜底临时库未跑全量 init 的情形。登录用户存储，匿名不可用（401 不落库）。

```sql
CREATE TABLE IF NOT EXISTS memory_candidates (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    session_id  TEXT NOT NULL,
    field       TEXT NOT NULL,
    value       TEXT NOT NULL,
    evidence    TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL,
    decided_at  TEXT NOT NULL DEFAULT '',
    UNIQUE (user_id, session_id, field)
);

CREATE TABLE IF NOT EXISTS long_term_memories (
    id                TEXT PRIMARY KEY,
    user_id           TEXT NOT NULL,
    field             TEXT NOT NULL,
    value             TEXT NOT NULL,
    source_session_id TEXT NOT NULL DEFAULT '',
    evidence          TEXT NOT NULL DEFAULT '',
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (user_id, field)
);
```

- 候选表 `memory_candidates` 9 列：`id`、`user_id`、`session_id`、`field`、`value`、`evidence`、`status`、`created_at`、`decided_at`；唯一约束 **`UNIQUE(user_id, session_id, field)`**。
- 记忆表 `long_term_memories` 物理列 8 列（契约文字口径称 9 列）：`id`、`user_id`、`field`、`value`、`source_session_id`、`evidence`、`created_at`、`updated_at`；唯一约束 **`UNIQUE(user_id, field)`**。
- 两表均**无级联外键**；删除/清空记忆时由服务层在同一事务内连带清理 `memory_candidates` 与 `memory_rejected_items`（见 §4.4），确保不再残留已删除字段的 `pending`/`accepted`/`rejected` 候选及拒绝记录。

### 3.0 自动提取用户开关表（方案甲 AUTO-1，服务层动态建表）与拒绝项明细表（FIX-A R1）

`memory_auto_extract` 与 `memory_rejected_items` **均不写入 `app/core/db.py` 的 `SCHEMA`**：

- `memory_auto_extract` DDL 定义在 `app/services/long_term_memory.py` 的 `_AUTO_EXTRACT_DDL`，由 `_ensure_auto_extract_table(conn)` 执行 `conn.execute(_AUTO_EXTRACT_DDL)` 幂等创建，**仅在写函数 `set_auto_extract_enabled` 调用**；读函数 `auto_extract_enabled` 改为**纯 SELECT**（捕获 `sqlite3.OperationalError` 返回默认 True），不建表、不 commit：

```sql
CREATE TABLE IF NOT EXISTS memory_auto_extract (
    user_id TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL
);
```

- `user_id`：登录用户 ID 主键，所有 SQL 按 `user_id=?` 归属过滤；`enabled`：整数 `1`/`0`。无记录时用户级默认 True（是否真正自动提取还取决于 config 总开关，见 §4.6）；匿名零触发时该表不会被创建（测试断言匿名对话后表不存在）。

- `memory_rejected_items` DDL 定义在 `_REJECTED_ITEMS_DDL`，由 `_ensure_tables(conn)` 幂等创建（`_ensure_tables` 现兜底原两张表与该表共 3 张表）：

```sql
CREATE TABLE IF NOT EXISTS memory_rejected_items (
    user_id  TEXT NOT NULL,
    field    TEXT NOT NULL,
    item_key TEXT NOT NULL,
    PRIMARY KEY (user_id, field, item_key)
)
```

- `item_key = _item_key(item) = json.dumps(item, ensure_ascii=False, sort_keys=True)`，标量整体或列表逐项落库、`INSERT OR IGNORE` 幂等；按 `user_id + field` 跨会话防复活，`_filter_rejected(user_id, field, value, conn=None)` 在 `refresh_candidates` 与 `refresh_explicit_memory_intents` 的 upsert 前过滤，候选 value 绝不带被拒项；`delete_memory` 清本人该字段、`clear_memories` 清本人全部。

### 3.1 候选行字段（`CandidateRow`）

| 表列 | 类型 / 约束 | 说明 |
|---|---|---|
| `CandidateRow.id` | str 非空，`"mc_" + uuid4().hex` | 主键，服务端生成，不接受客户端指定 |
| `CandidateRow.user_id` | str 非空（登录用户 ID） | 所有查询/更新/删除强制带 `user_id=?` |
| `CandidateRow.session_id` | str 非空，长度 ≤100 | 来源会话 ID，须经 `load_session_for_actor` 校验归属 |
| `CandidateRow.field` | str | ∈ `MEMORY_FIELDS` |
| `CandidateRow.value` | str（JSON 序列化文本） | 标量存 JSON string（如 `"松散"`），列表存 JSON array；读出统一 `json.loads` |
| `CandidateRow.evidence` | str | 用户原话证据片段，0–60 字（`EVIDENCE_MAX_LEN`），可为 `""` |
| `CandidateRow.status` | str | ∈ `{"pending", "accepted", "rejected"}`，初始 `pending` |
| `CandidateRow.created_at` | str ISO 秒级 | 首次生成该候选行时间；更新 value 时保留首次 `created_at` |
| `CandidateRow.decided_at` | str ISO 或 `""` | 确认/拒绝时间；pending 态为 `""` |

### 3.2 记忆行字段（`MemoryRow`）

| 表列 | 类型 / 约束 | 说明 |
|---|---|---|
| `MemoryRow.id` | str 非空，`"m_" + uuid4().hex` | 主键，服务端生成 |
| `MemoryRow.user_id` | str 非空（登录用户 ID） | 所有 SQL 强制 `WHERE user_id=?` |
| `MemoryRow.field` | str | ∈ `MEMORY_FIELDS`；同 `(user_id, field)` 唯一 |
| `MemoryRow.value` | str（JSON 序列化文本） | 规范化后的记忆值 JSON；读出 `json.loads` |
| `MemoryRow.source_session_id` | str | 来源会话 id；手动编辑记忆值时保留原 `source_session_id` 不变 |
| `MemoryRow.evidence` | str | 来源证据片段（0–60 字）；手动编辑时保留原值不变 |
| `MemoryRow.created_at` | str ISO 秒级 | 首次确认写入时间；更新覆盖时保持不变 |
| `MemoryRow.updated_at` | str ISO 秒级 | 最近一次确认/编辑变更时间；值未变化的幂等操作不改变它 |

---

## 4. 候选状态机、幂等与输出实体（K3）

### 4.1 状态与 `kind`

候选状态 `status ∈ {"pending", "accepted", "rejected"}`（`CANDIDATE_STATUSES`），动作 `action ∈ {"confirm", "reject"}`（`CANDIDATE_ACTIONS`）。

`Candidate.kind` 计算规则：`"update"` 当且仅当该用户该字段已有生效长期记忆且候选值 JSON != 记忆值 JSON，否则 `"new"`（rejected 状态也统一按此公式计算）。异值更新候选以 `kind="update"` 呈现「更新偏好」提示，**确认前不覆盖已有长期记忆**。

### 4.2 `refresh_candidates(user, session_id, *, now=None)`

1. 参数校验：`user` 为 None 或缺 `id` → `ValueError`；`session_id` 非 str/空/长度 >100 → `ValueError`（API **400**）。
2. 用公开 `load_session_for_actor(session_id, user)` 加载会话：不存在或不属于该用户 → 抛自定义 `NotFoundError`（API **404**，`detail`「会话不存在」）。
3. 调 `extract_profile_candidates(conv.profile, conv.messages)`（纯函数，返回 `[{"field": f, "value": val, "evidence": ev}, ...]`，每项恰含 `field`/`value`/`evidence` 3 键，按 `MEMORY_FIELDS` 顺序）得到候选元组，在事务/连接内逐条处理：
   - **FIX-A 先过滤被拒项**：`val = _filter_rejected(user_id, f, item["value"], conn=conn)`；`val is None`（列表剔除被拒项后为空或等于当前已生效记忆值、或标量被拒）→ **跳过**（不生成/不复活候选；若 `val != item["value"]`，证据按过滤后值重调 `find_evidence_snippet(conv.messages, f, val)[:EVIDENCE_MAX_LEN]` 以保证证据与候选值一致）；
   - 当前生效 `long_term_memories` 已存在且 `记忆.value == 新值` → **跳过**（不生成候选；已有同 `(user_id, session_id, field)` 的 pending 行保持原样但 `list_candidates` 会过滤掉它）；
   - 无既有 `(user_id, session_id, field)` 候选行 → INSERT 新行（`id="mc_"+uuid4().hex`、`status="pending"`、`value=json.dumps(value, ensure_ascii=False)`、`evidence`、`created_at=now_iso`、`decided_at=""`）；
   - 既有 `status=="rejected"` 且 `row.value == 新值 JSON` → **跳过**（**rejected 同值不复活**，避免反复骚扰用户）；
   - 其他存在情形（含 rejected 异值、accepted 异值）→ UPDATE `value=新值 JSON`、`evidence=新 evidence`；若 `status != "pending"` 则同时重置 `status="pending", decided_at=""`（若原本已是 pending 则不改 `status`/`decided_at`）；`created_at` 始终保留首次值。
4. 本函数**绝不修改 `long_term_memories` 与 `sessions.profile`**。
5. 返回 `list_candidates(user_id, session_id)`：`list_candidates(user_id, session_id=None)` 只返回该用户 `status='pending'` 的候选（`session_id` 非空时只返回该会话），按 `MEMORY_FIELDS` 顺序排序，且**过滤掉「候选值与当前该字段记忆值完全相等」的 pending 项**。

### 4.3 `act_on_candidate(user_id, candidate_id, action, *, value=_UNSET, now=None)`

- 先校验 `action in CANDIDATE_ACTIONS`（非法 `ValueError`）；`SELECT ... WHERE id=? AND user_id=?` 查不到 → `NotFoundError`（API **404**）。
- `_UNSET` 为模块内哨兵常量（未传编辑值）；显式传 `value=None` 视为非法值走 `validate_memory_value` → `ValueError`。
- `action == "reject"`：UPDATE 候选 `status="rejected", decided_at=now_iso WHERE id=? AND user_id=? AND status != 'accepted'`；**不动 `long_term_memories`（拒绝不动已有旧记忆，拒绝「更新候选」即保留旧记忆）**；当更新后 `status=="rejected"` 时，在同一事务把候选 `value` 解码为列表逐项 / 标量整体一项，按 `_item_key(item)` 逐项 `INSERT OR IGNORE INTO memory_rejected_items (user_id, field, item_key) VALUES (?, ?, ?)`（按用户 + 字段跨会话防复活）；**补漏**：同事务扫描该用户该 `field` 所有 `status='pending'` 行，逐行按 `_filter_rejected` 判定：过滤后为 `None` 或等于当前已生效记忆值 → `DELETE` 该 pending 行；裁剪后与原值不同 → `UPDATE value`（覆盖跨会话 B pending → A reject → B 刷新/GET/confirm 全链路与部分重叠裁剪）；返回 `{"candidate": <更新后 Candidate>, "memory": None}`。同会话或新会话再调 `refresh_candidates` / `refresh_explicit_memory_intents`，被拒项经 `_filter_rejected` 绝不进入候选 value。
- `action == "confirm"`：
  - 定 `new_value`：`value is _UNSET` 取候选 `json.loads(row["value"])` 再经 `validate_memory_value`；否则用 `validate_memory_value(row["field"], value)`（校验抛 `ValueError` 时**零写库**）；允许对 `rejected` 候选显式再次 `confirm`（用户反悔）。
  - **补漏失败关闭守卫（严格相等判定）**：写事务内 `_filter_rejected(user_id, field, new_value, conn=conn, allow_current_memory=True) != new_value` → 抛 `ValueError("候选包含已拒绝项，无法确认")`（HTTP **400** 零写库，事务回滚）：部分重叠含被拒项过滤结果不等同样拦截，全拒列表与标量返回 `None` 也 `!= new_value` 被拦截，无被拒项与幂等确认放行。历史 `rejected` 行**保留原 `value` 作拒绝凭证**，但不可再确认写入被拒项；`allow_current_memory=True` 只判被拒项、不把「与已生效值相同」误判为被拒。`_list_candidates_conn` 同时具备读守卫（旧库脏 pending 过滤后为空/同当前记忆则跳过、裁剪后返回）。
  - 查 `(user_id, field)` 记忆行：若已存在且 `row_mem["value"] == json_text` 且候选已是 `accepted` 且 `row_mem["source_session_id"] == row["session_id"]` → **幂等返回现有 memory，不改 `updated_at`**（候选行也不改）。
  - 其他情况 → upsert `long_term_memories`（INSERT 新 `id="m_"+uuid4().hex` 或 UPDATE 已有行：`value=json_text`、`source_session_id=候选 session_id`、`evidence=候选 evidence`、`updated_at=now_iso`；INSERT 时 `created_at=now_iso`，UPDATE 保留原 `created_at`）；UPDATE 候选 `status="accepted", value=json_text, decided_at=now_iso`（已 accepted 且值未变则保持原值）。
  - 返回 `{"candidate": ..., "memory": ...}`；重复确认同值不新增记忆行（仍受 `UNIQUE(user_id, field)` 保证，每字段每用户一行）。

### 4.4 记忆直接编辑与删除

- `update_memory(user_id, memory_id, value, *, now=None)`：先 `SELECT WHERE id=? AND user_id=?`（无 → `NotFoundError`），再 `validate_memory_value`（非法抛 `ValueError` 零写库）；若值未变化（`json.loads(row["value"]) == new_value`）→ **不改 `updated_at`**，直接返回原 `Memory`；值变化则 UPDATE `value, updated_at=now_iso`，**保留 `source_session_id`/`evidence`/`created_at`**。
- `delete_memory(user_id, memory_id) -> bool`：同一事务内先按 `id=? AND user_id=?` 读 `field`，硬删该用户行（不留内容原文），再删 `memory_candidates WHERE user_id=? AND field=?` 与 `memory_rejected_items WHERE user_id=? AND field=?`（全状态、其他字段与其他用户不动；删除对应记忆后该字段拒绝记录同步清除，可重新建议）；成功返回 `True`，不存在/越权返回 `False`（router 转 404，不抛异常，且不改动任何候选）。
- `clear_memories(user_id) -> int`：同一事务内先删本人全部 `long_term_memories` 得 `cleared`，再删 `memory_candidates WHERE user_id=?` 与 `memory_rejected_items WHERE user_id=?`（全状态）；返回 `cleared`（记忆删除条数 int，重复清空返回 `0`；返回记忆条数而非候选条数；清空后拒绝记录同步清除）。

### 4.5 输出实体精确键集合

`Candidate` dict **恰 11 键**：`id, session_id, field, field_label, value, value_text, kind, evidence, status, created_at, decided_at`。

| 键名（`Candidate`） | 类型 | 说明 |
|---|---|---|
| `Candidate.id` | str | `CandidateRow.id` |
| `Candidate.session_id` | str | 来源会话 id |
| `Candidate.field` | str | 字段 key |
| `Candidate.field_label` | str | `FIELD_LABELS[field]`（非空中文） |
| `Candidate.value` | object | 解码后的标量/列表值 |
| `Candidate.value_text` | str | `format_value_text(field, value)`（非空可读） |
| `Candidate.kind` | str | `"update"` 或 `"new"`（按 §4.1 公式） |
| `Candidate.evidence` | str | 0–60 字证据片段；敏感词或 ≥11 位连续数字命中时为 `""` |
| `Candidate.status` | str | `"pending"`/`"accepted"`/`"rejected"` |
| `Candidate.created_at` | str | 候选首次生成 ISO 时间 |
| `Candidate.decided_at` | str | 确认/拒绝 ISO 时间或 `""` |

`Memory` dict **恰 9 键**：`id, field, field_label, value, value_text, source_session_id, evidence, created_at, updated_at`。

| 键名（`Memory`） | 类型 | 说明 |
|---|---|---|
| `Memory.id` | str | `MemoryRow.id` |
| `Memory.field` | str | 字段 key |
| `Memory.field_label` | str | `FIELD_LABELS[field]`（非空中文） |
| `Memory.value` | object | 解码后的值 |
| `Memory.value_text` | str | `format_value_text(field, value)`（非空可读） |
| `Memory.source_session_id` | str | 来源会话 id |
| `Memory.evidence` | str | 0–60 字证据片段；敏感词或 ≥11 位连续数字命中时为 `""` |
| `Memory.created_at` | str | 首次确认 ISO 时间（更新不变） |
| `Memory.updated_at` | str | 最近确认/变更 ISO 时间 |

服务模块自定义异常 `class NotFoundError(Exception): pass`；参数/值域非法抛内置 `ValueError`。

### 4.6 用户自动提取开关服务函数（AUTO-1 + FIX-A 非阻塞项）

- `auto_extract_enabled(user_id) -> bool`：返回**有效开关**——先检查 `getattr(config, "MEMORY_AUTO_EXTRACT_ENABLED", True)`，False 直接返回 `False`（不建表、不查表）；`user_id` 转 str 去空白后为空 → `False`；否则**纯 SELECT**（不建表、不 commit）查 `memory_auto_extract` 的 `enabled`，无记录返回 `True`，有记录返回 `bool(row["enabled"])`；捕获 `sqlite3.OperationalError`（表未建）返回默认 `True`。
- `set_auto_extract_enabled(user_id, enabled) -> bool`：`user_id` 去空白为空 → `ValueError("用户身份不合法")`；先 `_ensure_auto_extract_table(conn)` 幂等建表（**建表只在此写函数**），再以 `flag = 1 if enabled else 0` 执行幂等 UPSERT（`INSERT INTO memory_auto_extract (user_id, enabled) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled`），返回 `bool(flag)`。重复设置同值只保留一行（幂等）。
- 配置项（`app/core/config.py`，env 可覆盖）：
  - `MEMORY_AUTO_EXTRACT_ENABLED`（默认 `True`；env 值 strip 小写后属于 `("0", "false", "no", "off")` 则 False）：全局总开关；**FIX-B 采用 owner 方案 2 保持默认开启**（不采用默认关闭），配面板常驻明确提示与确认门禁、显式规则降噪减少误伤（见 §7.2/§7.3）。
  - `MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN`（默认 `10`，int）：对话后自动提取每用户每分钟配额（供 `app/routers/chat.py` 独立 `_auto_extract_limiter` 使用）。

### 4.7 显式记忆意图捕获 `refresh_explicit_memory_intents`（方案甲 AUTO-3 + FIX-B 降噪）

签名：`refresh_explicit_memory_intents(user: dict, session_id: str, *, now=None) -> list[dict]`。纯本地确定性正则/字符串规则，**零额外 LLM**；只产 `pending` 候选，不自动确认、不改 `long_term_memories`、不回写 `sessions.profile`、不写 `events`。函数 docstring 注明：**「别忘」仅在子句能解析为具体偏好值时产候选，纯提醒事项（如「别忘带伞」）零产出**。

1. **校验与消息范围**：`user` 非 dict 或缺 `id`、`session_id` 非 str/空白/超长（>100）→ `ValueError`；经 `load_session_for_actor` 加载会话，不存在/越权 → `NotFoundError("会话不存在")`；只扫描 `role=="user"` 且 `content` 为 str 的消息。
2. **句子级降噪（FIX-B）**：
   - `_THIRD_PARTY_RELAY_RE = (?:他|她|它|朋友|室友|舍友|同事|同学|家人|老公|老婆|孩子)(?:让我|告诉我|叫我)` 命中 → **整句跳过**（例「他让我记住他喜欢早起」零产出）。
   - `_NEG_EXEMPTION_RE = (?:不是不喜欢|没有不喜欢|没不喜欢|并不讨厌|不是讨厌|不是不|不讨厌|没有讨厌|并非不)`（含「不是不喜欢」），`_mask_neg_exemptions(text)` 用等长空格屏蔽这些双重否定/非否定片段（保留字符下标以便回溯原文切片），使「我不是不喜欢博物馆」「我不讨厌早起」不产 avoid。
   - `_THIRD_PERSON_BEFORE_RE = (?:男朋友|女朋友|他|她|它|朋友|室友|舍友|同事|同学|家人|老公|老婆|孩子|父母|爸妈|男友|女友)\s*$` 与 `_first_personal_neg_match(pattern, text)`：跳过紧邻第三人称主语的否定匹配（「他讨厌挤地铁」「她不喜欢排队」不产 avoid）。
3. **触发词与归类**（精确正则见 `data-model.md` §5.1）：
   - 「记住」触发 `_REMEMBER_TRIGGER_RE = r"(你记住|记住我|记住|别忘了|别忘)"`：优先取触发词后的非空非纯语气词文本，否则取触发词之前的子句（支持「你记住，我不喜欢排队」与「我喜欢古建筑，你记住」两种语序）。对 `body` 先做 `_mask_neg_exemptions`，再用 `_first_personal_neg_match` 判否定：
     - `body` 命中否定信号 `_NEG_SIGNAL_RE = (?:少安排|少去|少推荐|不|别)`（已排除「人少」「小众」等非否定词组）或否定前缀 → **优先归 `avoid`**（「不/别/少」优先于喜欢/爱；仅命中单字信号时去掉其后紧接的 `喜欢|爱` 再取目标）。
     - 否则在等长屏蔽后的 `masked_body` 上定位 `_POS_LIKE_WORD_RE`（`喜欢|超爱|最爱|偏好|爱`）与 `_PACE_WORD_RE`（`紧凑|适中|松散`），再按同下标回切原文 `body`：含节奏枚举词 → `pace` 取该枚举词；否则 `body[lm.end():]` 清洗归 `interests`（正向分支也用 `masked_body` 定位，避免「你记住我不是不喜欢博物馆」在豁免片段中误搜到「喜欢」而污染 interests，零产出）。
     - 无否定也无喜欢词 → 不猜字段、不生成（「别忘带伞」纯提醒零产出）。
   - 非「记住」句否定前缀 `_NEG_PREFIX_RE`（新增 `千万别`，覆盖 `千万不要`、`别再给我(安排|推荐|去)?`、`别给我(安排|推荐)?`、`别再(安排|推荐)`、`不喜欢`、`最讨厌`、`讨厌`、`受不了`、`不要`、`别安排`、`别推荐`、`别去`、`不爱吃`、`不爱`、`不吃`、`不去`）→ 触发词后目标归 `avoid`；`千万不要去购物店` 与 `千万别去购物店` 产出一致。
   - 非「记住」句正向前缀 `_POS_PREFIX_RE`（`我特别喜欢|我非常喜欢|我很喜欢|我超爱|我喜欢`）→ 文本含 `紧凑|适中|松散` 归 `pace`，否则触发词后目标归 `interests`。
   - 「我想去 X」等纯行程意图**不触发**显式规则（若画像层本身抽取了字段，仍由原 `refresh_candidates` 处理）。
4. **清洗与校验闸**：
   - `_clean_explicit_target`：按首个子句分隔 `[，,。！!？?；;\n]` 截断（按单目标短语处理，顿号/连接词多目标不自动拆分），循环去尾部语气词/标点 `[了啦吧啊呀呢哦，。、！？!?,.\s]+$`，去开头 `我的`（长度 >2）或剥开头「我」（长度 >1，如「我男朋友」→「男朋友」），**统一剥目标开头「去」前缀**（清洗前后各剥一次），再过 `clean_field_value` 去占位。
   - `_valid_explicit_item(item, field)`：非空 str 且 `len ≤ 60`，不命中 `is_sensitive` 与 ≥11 位连续数字（`_LONG_DIGIT_RUN_RE`），`clean_field_value` 非空，且通过 `validate_memory_value("avoid", [item])`；`pace` 另经 `validate_memory_value("pace", val)` 强制 ∈ `("紧凑","适中","松散")`（`pace="慢"` 等非标准枚举跳过）；`field == "avoid"` 时对 `_NON_TRAVEL_AVOID_TARGETS` 纯人称/非旅行对象黑名单做**归一化包含判断**（`any(kw in item for kw in _NON_TRAVEL_AVOID_TARGETS)`，`室友`、`舍友`、`男朋友`、`女朋友`、`男友`、`女友`、`老公`、`老婆`、`对象`、`爸妈`、`父母`、`爸爸`、`妈妈`、`孩子`、`同事`、`同学`、`朋友`、`老板`、`上司`、`别人`、`人家`），使「我男朋友/我同事/我朋友/我室友」等跳过（「受不了我室友」零产出）。
   - `_explicit_evidence`：用户原话 strip 后截 `[:60]`；空/敏感/含 ≥11 位连续数字 → `""`。
5. **会话内汇总与已生效记忆保序并集**：列表字段（`interests`/`avoid`）跨消息去重保序累积新项、`evidence` 取该字段首个非空证据；`pace` 取会话内最后一次明确表述。写候选前读 `(user_id, field)` 的 `long_term_memories`：列表字段将旧记忆列表与新项做**保序并集**（旧项在前、新项去重追加）后整体过 `validate_memory_value`（含敏感/长数字复查），合并结果 == 已生效值则跳过；候选与已有记忆不同 → `kind="update"`，确认后才把并集写入记忆表，旧偏好不被覆盖丢失。
6. **FIX-A 拒绝过滤与 upsert 规则**：合并后的 `val` 在 upsert 前必须过 `_filter_rejected(user_id, f, val, conn=conn)`（返回 `None` 则跳过，候选 value 绝不带被拒项）；与 `refresh_candidates` 一致（`UNIQUE(user_id, session_id, field)`）：无行 INSERT `pending`；`rejected` 且 `value` JSON 相同 → 跳过不复活（`status`/`decided_at` 不变）；其余 UPDATE `value`/`evidence`，非 `pending` 重置 `status='pending', decided_at=''`，保留首次 `created_at`（重置后值绝不含被拒项）；返回 `_list_candidates_conn(conn, user_id, sid)`。

---

## 5. 来源追溯 `find_evidence_snippet` 与隐私边界（K5）

### 5.1 证据片段规则

`find_evidence_snippet(messages, field, value, max_len=EVIDENCE_MAX_LEN) -> str`：

- 目标关键词 `key = value if field not in LIST_MEMORY_FIELDS else (value[0] if value else "")`（标量用值本身；列表用第一个元素）；若 `key` 为空串直接返回 `""`。
- 按原顺序遍历 `messages or []`，只考虑 `m.get("role") == "user"` 且 `isinstance(m.get("content"), str)` 的消息（**绝不采信 assistant 或 system 消息**）。
- 在 `content` 中找到 `key` 的位置 `pos = content.find(key)`；若 `pos >= 0`：起点 `start = max(0, pos - 10)`（匹配位置前 10 字起）；**若 `start` 落在某段连续数字内部**（`run.start() < start < run.end()`），将 `start` 向前扩展到该完整数字串开头 `run.start()`，避免仅截到半截数字；
- 截取 `snippet = content[start:start + max_len].strip()`（长度 ≤60 字，`max_len` 默认 60）；
- **证据片段敏感闸**：若 `is_sensitive(snippet)` 为 True **或**含连续 `LONG_DIGIT_RUN_LEN = 11` 位及以上数字（`_LONG_DIGIT_RUN_RE = re.compile(rf"\d{{{LONG_DIGIT_RUN_LEN},}}")`）→ 返回 `""`，不落库用户原话片段；否则返回 `snippet`。阈值取 11 位以避免误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`；
- 一条都没找到 → 返回 `""`（来源会话 id 与时间仍照常展示）。角色限定 `role=="user"`、消息顺序不变、长度恒 ≤60 字符；`Candidate` 携带 `session_id`/`created_at`，`Memory` 携带 `source_session_id`/`created_at`/`updated_at` 供追溯。

### 5.2 隐私与零副作用边界

- 记忆、候选与自动提取开关操作（含对话后钩子与显式意图捕获）**不额外写 `events` 表**（测试断言除对话自身的 `message_sent`/`session_start` 外无新增事件）、**不把记忆值或证据原文打印到日志**、**记忆逻辑不回写 `sessions.profile`**、不改 `users`/`evidence_records`/`source_feedback`/`cities`/`attractions`；服务仅操作 `memory_candidates`、`long_term_memories`、`memory_auto_extract`、`memory_rejected_items` 四张表。
- 对 `sessions` 只通过 `load_session_for_actor` 只读加载（005 语义不变；对话主流程自身的会话保存不受记忆钩子改变）。
- **零 LLM / 零额外 LLM 调用**：`app/services/long_term_memory.py` 与 `app/routers/memories.py` 不 import LLM 客户端、不调用 `chat`/`json_chat`；显式意图捕获为纯本地正则/清洗规则，`chat.py` 后置自动提取钩子只调用本地服务函数，相对对话主流程**零额外 LLM 调用**。

---

## 6. HTTP 接口契约与限流（K4，`app/routers/memories.py`）

路由：`router = APIRouter(prefix="/api/memories", tags=["memories"])`，在 `app/main.py` import `memories` 并**单独一行 `app.include_router(memories.router)` 注册（`main.py` 纯 +2 行）**。

### 6.1 通用规则与执行顺序

1. 所有 **9 个操作**（原 7 个 + 方案甲自动提取开关 GET/POST 2 个）都声明 `user: dict = Depends(require_user)`：未登录 FastAPI `require_user` 先抛 **401** `{"detail":"请先登录"}`。身份只取 `user["id"]`；body/query 中任何 `user_id` 字段**一律忽略**，所有 SQL 强制 `user_id=?`。
2. **写限流与隔离**：
   - 主写限流 `_memory_limiter = SlidingWindowLimiter(config.MEMORY_RATE_USER_PER_MIN, 60)` 仅作用于原 **5 个写操作**（`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}`、`PUT /api/memories/{mid}`、`DELETE /api/memories`、`DELETE /api/memories/{mid}`），阈值 `MEMORY_RATE_USER_PER_MIN`（默认 **60**/分）。
   - 方案甲 `POST /api/memories/auto-extract` 使用**独立限流器** `_auto_extract_setting_limiter`（阈值同样取 `MEMORY_RATE_USER_PER_MIN`），计数与 `_memory_limiter` 完全隔离，互不占配额。
   - 上述写端点均在 `require_user` 之后、body 解析之前检查 `allow(str(user["id"]))`，超限返回 **429** `{"detail":"请求太频繁，请稍后再试"}`（零写库）。`reset_memory_limiter()` 同步两个限流器的 `max_events` 为当前 config 值并清空两者 `_hits`。**3 个 GET 读操作**不限流。
   - 整体执行顺序：**401（未登录）→ 429（对应写限流）→ 400（body/query 解析或参数/值域/敏感非法）→ 404（资源/会话不存在或越权）→ 200**。在 `POST /api/memories/candidates/{cid}` 中先校验 JSON/body 与 `action` 再查归属；具体 404 在服务层抛出后映射，凡归属不符与不存在统一模糊文案防探测。
3. **body 手动解析**：所有 POST/PUT 用 `request: Request` 手动 `await request.json()`，不用 Pydantic Body 模型：
   - 非 JSON 解析失败 → **400** `{"detail":"请求体不是合法 JSON"}`；
   - `not isinstance(body, dict)` → **400** `{"detail":"请求体必须是 JSON 对象"}`；
   - 因此参数错误统一返回 **400** 而非 422，且不向 OpenAPI `components` 注入任何 requestBody schema。
4. **404 文案统一模糊防探测**：候选/记忆 id 不存在或越权统一 `404 {"detail":"记录不存在"}`；会话不存在或越权统一 `404 {"detail":"会话不存在"}`（`detail` 不含堆栈）。`ValueError` 映射为 `400 {"detail": str(e)}`。
5. **路由注册顺序**：在 `memories.py` 中最先定义 `/auto-extract`（GET/POST），再定义 `/candidates` 与 `/candidates/{cid}`，最后定义 `/{mid}` 的 PUT/DELETE。

### 6.2 9 个操作（`/api/memories*` 共 5 个 OpenAPI path key）精确契约

| 方法 + 路径 | 请求 | 200 精确响应键集合 | 错误码 |
|---|---|---|---|
| `GET /api/memories` | 列本人长期记忆（不限流） | 200 `{"ok": true, "items": [Memory...]}`（`{"ok", "items"}` 2 键，`items` 按 `MEMORY_FIELDS` 顺序） | 401 |
| `DELETE /api/memories` | 清空本人全部长期记忆（无需 body，冻结忽略 body 直接清空）；同一事务连带清理本人全部状态候选 | 200 `{"ok": true, "cleared": n}`（`{"ok", "cleared"}` 2 键，`n` int ≥0 为记忆删除条数，重复清空 `0`） | 401 / 429 |
| `GET /api/memories/candidates` | query `session_id` 可选（默认 `""`，不限流），列 `pending` 候选 | 200 `{"ok": true, "items": [Candidate...]}`（`{"ok", "items"}` 2 键） | 401 / 400（`session_id` 长度 >100 字） |
| `POST /api/memories/candidates` | body `{"session_id": "<id>"}`，从会话提取/刷新候选 | 200 `{"ok": true, "items": [Candidate...]}`（该会话 `pending` 候选，`{"ok", "items"}` 2 键） | 401 / 429 / 400（非 JSON、非 dict、缺 `session_id`、非 str/空/>100 字）/ 404（会话不存在或越权，`detail`「会话不存在」） |
| `POST /api/memories/candidates/{cid}` | body `{"action": "confirm"\|"reject", "value"?: <值>}` | 200 `{"ok": true, "candidate": Candidate, "memory": Memory或null}`（`{"ok", "candidate", "memory"}` 3 键） | 401 / 429 / 400（非法 JSON、非 dict、缺/非法 `action`、`value` 值域或敏感非法、显式 `value: null`）/ 404（候选不存在或越权，`detail`「记录不存在」） |
| `PUT /api/memories/{mid}` | body `{"value": <新值>}` | 200 `{"ok": true, "memory": Memory}`（`{"ok", "memory"}` 2 键） | 401 / 429 / 400（非法 JSON、非 dict、缺 `"value"` 键、值域/敏感非法）/ 404（记忆不存在或越权，`detail`「记录不存在」） |
| `DELETE /api/memories/{mid}` | 删除本人单条记忆；同一事务连带清理该字段本人全部状态候选（其他字段不动） | 200 `{"ok": true, "deleted": 1}`（`{"ok", "deleted"}` 2 键，`deleted` 恒为 1） | 401 / 429 / 404（不存在或越权，`detail`「记录不存在」） |
| `GET /api/memories/auto-extract` | 读取本人自动提取**有效**开关（总开关 AND 用户开关，不限流） | 200 `{"ok": true, "enabled": bool}`（`{"ok", "enabled"}` 2 键） | 401 |
| `POST /api/memories/auto-extract` | body `{"enabled": true|false}` 幂等写用户开关（独立 `_auto_extract_setting_limiter` 限流）；返回有效开关（若总开关关闭则响应 `enabled` 仍为 False） | 200 `{"ok": true, "enabled": bool}`（`{"ok", "enabled"}` 2 键） | 401 / 429 / 400（非法 JSON、非 dict、缺 `enabled`、`enabled` 非 bool 如 `1`/`"false"`/`null`） |

两个 DELETE 的候选连带清理在**服务层同一事务内完成**，其 HTTP 响应键集合不变；`POST /api/memories/auto-extract` 同样用 `Request` 手动解析 JSON，不注入新 `components` schema。

`/api/memories*` 共 **5 个 OpenAPI path key / 9 个 HTTP operation**：
- `/api/memories`：`get` + `delete`
- `/api/memories/auto-extract`：`get` + `post`（方案甲唯一新增 path key）
- `/api/memories/candidates`：`get` + `post`
- `/api/memories/candidates/{cid}`：`post`
- `/api/memories/{mid}`：`put` + `delete`

**相对当前含 PR #5 的 `origin/main`（`8bbb9b4`，49 paths）**：纯 additive 新增 **1 个 path key / 2 个 operation**（`/api/memories/auto-extract` get+post），**49→50 paths**，baseline 文件 numstat 为 **`+80 / -0`**；其余 **49** 个既有 path 与 `components` 全等。历史口径：PR #5 合入前相对未含 010 的 main（45 paths = P01 44 + PR #6 `/api/agents/test`）新增 4 path key / 7 operation 达 49 paths（numstat `+311 / -0`）。

### 6.3 对话后自动提取钩子（方案甲，`app/routers/chat.py`）

1. **挂载点**：`POST /api/chat` 主流程产出 `result` 后、`return result` 前；`if uid:` 守卫保证匿名用户（`uid` 空）零触发、零库写。
2. **三道放行闸（短路求值）**：`config.MEMORY_AUTO_EXTRACT_ENABLED`（总开关，默认 True）→ `memory_svc.auto_extract_enabled(uid)`（用户开关）→ `_auto_extract_limiter.allow(str(uid))`。
   - `_auto_extract_limiter = SlidingWindowLimiter(config.MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN, 60)`（默认 **10**/分/用户），与对话限流（`_user_limiter`/`_anon_limiter`）、记忆写限流（`_memory_limiter`）及开关端点限流完全独立。
   - `reset_memory_auto_extract_limiter()` 将 `_auto_extract_limiter.max_events` 同步为当前 `config.MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN` 并清空 `_hits`。
3. **执行与异常隔离（FIX-A 非阻塞项）**：放行条件复用**同一次判定** `should_auto_extract = config.MEMORY_AUTO_EXTRACT_ENABLED and await asyncio.to_thread(memory_svc.auto_extract_enabled, uid) and _auto_extract_limiter.allow(str(uid))`（异常置 False）；两个刷新拆成**两个独立 `try/except Exception: pass`**，分别 `await asyncio.to_thread(memory_svc.refresh_candidates, {"id": uid}, sid)` 与 `await asyncio.to_thread(memory_svc.refresh_explicit_memory_intents, {"id": uid}, sid)`（画像刷新失败不影响显式意图刷新；工作线程执行避免阻塞事件循环）。超限或任何异常都不影响对话 **200**。
4. **不变量**：只写 `pending` 候选，绝不自动确认、不改 `long_term_memories`、不回写 `sessions.profile`、不写 `events`（除对话自身原有事件外）、不打印原文日志、零额外 LLM；`/api/chat` 响应恒为既有 **9 字段**（`session_id, reply, profile, summary, turn, ready, tool_calls, logged_in, delegated_to`），OpenAPI `/api/chat` 与 `components` 不变。

---

## 7. 前端纯函数与 `web/me.html` 挂载契约（K6，只维护 web/）

### 7.1 6 个纯函数

只维护 `web/` 一套：`web/src/memory-panel.js`（ESM，`export` 6 个纯函数），底部用 `if (typeof document !== "undefined") { ... }` 守卫挂载 DOM，Node 环境直接 `import` 不报错、不发 fetch。原双路径方案中回落目录的 `app/static/memory-panel.js` 与 `app/static/memory-panel.css` 已按 N2 甲删除（回落目录已回退/删除），不再维护第二套 IIFE 实现。

| 函数名 | 纯行为约定 |
|---|---|
| `escapeHtml(value)` | `&`→`&amp;`、`<`→`&lt;`、`>`→`&gt;`、`"`→`&quot;`、`'`→`&#39;`；`null`/`undefined` → `""`；其他类型转字符串；单次替换（先 `&` 后其余）不重复转义 |
| `memoryFieldLabel(field)` | `pace`→`'节奏偏好'`、`companions`→`'常用同伴'`、`interests`→`'兴趣点'`、`avoid`→`'避免项'`；未知字段原样返回字符串或 `''` |
| `formatProvenance(item, isMemory)` | 返回**纯文本字符串（未转义，由 `render*` 内部统一 `escapeHtml`）**：记忆取 `item.source_session_id`、时间取 `updated_at` 或 `created_at`；候选取 `item.session_id`、时间取 `created_at`；含来源会话 id 与时间，`evidence` 非空时拼接证据片段 |
| `renderMemoryItem(item)` | 返回 `<div class="ltm-item" ...>` HTML 字符串：含 `field_label`（或 `memoryFieldLabel(field)`）、`value_text`（或格式化 `value`）、来源行（`source_session_id`、时间、非空 `evidence`），以及编辑按钮 `<button type="button" data-mem-edit="1" data-mem-id="...">编辑</button>` 与删除按钮 `<button type="button" data-mem-del="1" data-mem-id="...">删除</button>`；所有插入 HTML 的值（含 `data-mem-id` 属性值）均经 `escapeHtml` |
| `renderCandidateItem(item)` | 返回 `<div class="ltm-cand" ...>` HTML 字符串：含 `field_label`、`value_text`；`item.kind === 'update'` 时含「**更新偏好**」提示文字；来源行（`session_id`、`created_at`、非空 `evidence`）；确认按钮 `<button type="button" data-cand-act="confirm" data-cand-id="...">记住</button>` 与拒绝按钮 `<button type="button" data-cand-act="reject" data-cand-id="...">不用了</button>`；所有动态值（含 `data-cand-id`）均经 `escapeHtml` |
| `parseMemoryInputValue(field, text)` | 列表字段（`interests`/`avoid`）按正则 `[,，、]` 切分（中英文逗号/顿号）、trim、去空项（保留顺序，去重由后端最终保证）返回 list；标量字段返回 `String(text ?? '').trim()`（非 str 输入按 `String(text||'')` 兜底处理） |

安全要求：纯函数输入任意含 `<script>`/`<img onerror>`/引号的字符串，渲染输出 HTML 必须已转义、无裸标签注入；`data-mem-id`/`data-cand-id` 属性值也经 `escapeHtml`。

### 7.2 `web/me.html` 固定节点 ID 与资源顺序（只维护 web/）

只维护 `web/` Vite 版一套：`web/me.html` 在 PR #5 的 `pane-longterm` 基础上做方案甲节点替换；`app/templates/me.html` 已回退到基线版本（无 `pane-longterm`），**`app/templates/me.html` 与 `app/static/` 相对 `origin/main` 均零改动**，不再维护第二套 Jinja/IIFE 实现。

1. `<head>` 中 `me.css` link 后保留样式引用：`<link rel="stylesheet" href="/src/memory-panel.css">`；`.me-tabs` 中保留 `<button class="me-tab" data-pane="longterm">长期记忆</button>`（无 `active` class）。
2. `<section id="pane-longterm" class="pane hidden">` 内固定节点（方案甲）：
   - **保留**：`id="ltm-btn-refresh"`（「刷新」按钮）、`id="ltm-msg"`（提示容器 `<div id="ltm-msg" class="dim"></div>`）、`id="ltm-candidates"`（待确认候选容器）、`id="ltm-list"`（已记住的长期记忆列表容器）、`id="ltm-btn-clear-all"`（清空全部按钮），以及根节点 `id="pane-longterm"`（class 含 `pane hidden`）。
   - **删除**：`id="ltm-session-input"` 与 `id="ltm-btn-extract"`（连同手填会话 ID 的 label 一并移除），面板不再提供手动按会话提取入口。
   - **新增**：自动提取开关 checkbox `id="ltm-auto-extract"`（`<input id="ltm-auto-extract" type="checkbox">`），外层 `<label class="ltm-auto-toggle" for="ltm-auto-extract">` 内 `<span>对话后自动整理长期记忆候选</span>`；**常驻明确提示（FIX-B owner 方案 2）**：「对话后系统会自动整理偏好候选（默认开启，可在下方关闭）；候选不会自动生效，只有你点确认或编辑确认后才会记入长期记忆」（卡片顶部说明段与 `<p class="dim ltm-auto-hint">` 均含该提示语）。**不采用默认关闭**。
3. 末尾 `me.js` script 标签**之后**保留 `<script type="module" src="/src/memory-panel.js"></script>`（放在 `<script type="module" src="/src/me.js"></script>` 后，保证通用 `.me-tab` 切换先绑定）。

### 7.3 面板交互行为（方案甲：纯查看/编辑/确认 + 自动提取开关）

- 点击 `.me-tab[data-pane="longterm"]` 时调用 `loadAll()`：同时发起 `GET /api/memories`、`GET /api/memories/candidates`（`refreshAll` 内 `Promise.all`）与 `GET /api/memories/auto-extract`（`loadAutoExtract`）；点 `#ltm-btn-refresh` 同样调 `loadAll()`；若面板初始化时已可见（`#me-content` 非 `hidden`）也自动调 `loadAll()`。
- `loadAutoExtract`（FIX-B 前端非阻塞项）：GET 成功同步 `autoToggle.checked = Boolean(data.enabled)`，**恢复 `autoToggle.disabled = false`**、清除 `autoLoadFailed`，**仅当 `#ltm-msg` 当前文本仍等于「自动提取开关读取失败，请刷新重试」时**清空该提示（不覆盖其它操作结果提示）；GET 失败（非 401）**不再静默**：置 `autoLoadFailed = true`、`autoToggle.disabled = true` 置灰并在 `#ltm-msg` 显示「自动提取开关读取失败，请刷新重试」，`refreshAll` 抢先返回时因 `autoLoadFailed` 为真不清空该提示；401 走 `handleError(err)`（清空列表显示「请先登录」）且不置 `autoLoadFailed`。列表请求失败仍由 `refreshAll` 统一提示。
- 开关 `#ltm-auto-extract` `change`：取 `enabled = Boolean(autoToggle.checked)`，先 `disabled = true`，发 `POST /api/memories/auto-extract` body `{enabled}`；成功用响应 `data.enabled` 更新勾选态并显示开启/关闭提示；**失败回滚** `autoToggle.checked = !enabled` 并提示（401 清空列表显示「请先登录」，其他错误显示「自动提取开关设置失败：…」）；`finally` 恢复可点。
- 面板定位：**纯查看/确认/编辑候选与记忆 + 自动提取开关**，候选由对话后自动提取或显式意图自动生成（也可由既有 `POST /api/memories/candidates` 接口在其他调用方触发，面板不再提供入口）。
- 候选「记住」（`data-cand-act="confirm"`）：行内 `<input class="ltm-edit-input">` 编辑文本经 `parseMemoryInputValue` 解析后，调 `POST /api/memories/candidates/{cid}` body `{action:"confirm", value: parsed}`（界面说明列表用逗号分隔）；用户不改文本直接确认则不带 `value` 发 `{action:"confirm"}`。「不用了」（`data-cand-act="reject"`）发 `{action:"reject"}`。
- 记忆「编辑」（`data-mem-edit`）：读该行旁输入框经 `parseMemoryInputValue` → `PUT /api/memories/{mid}` body `{value: parsed}`；「删除」（`data-mem-del`）→ `DELETE /api/memories/{mid}`；「清空全部」→ `DELETE /api/memories`。每次操作成功后重新拉 `GET /api/memories` 与 `GET /api/memories/candidates` 刷新。
- 事件委托挂在 `#pane-longterm` 容器上，只绑定一次。

### 7.4 前端零改动清单与 7 入口不变

- **零改动文件**：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`web/src/app.js`、`app/static/app.js`、两份 `chat.html`、`web/src/style.css`、`app/static/style.css`（若存在）、`assets/` 目录，以及 `app/routers/me.py`（旅游回忆 `/api/me/memories` 等保持原样）。
- 新增 `web/src/memory-panel.css`（类名前缀 `.ltm-`）；回落目录 `app/static/memory-panel.css` 已删除，回落目录已回退/删除。
- `web/*.html` 集合**恰为原 7 个入口文件名**（`index`/`chat`/`me`/`login`/`console`/`console-denied`/`admin`），不得出现第 8 个 HTML 入口；`web/src/memory-panel.js` 作为 `me.html` 的 module script 由 Vite 打进 me 入口 bundle。

---

## 8. 离线、OpenAPI baseline、非目标与兼容矩阵（K7）

### 8.1 配置项

| 配置常量（env） | 默认值 | 类型 | 说明 |
|---|---|---|---|
| `Config.MEMORY_RATE_USER_PER_MIN`（`MEMORY_RATE_USER_PER_MIN`） | `60` | int | 长期记忆主写接口每登录用户每分钟请求上限（超限 429 零写库）；`POST /api/memories/auto-extract` 独立限流器复用该阈值 |
| `Config.MEMORY_AUTO_EXTRACT_ENABLED`（`MEMORY_AUTO_EXTRACT_ENABLED`） | `True` | bool | 对话后自动提取总开关（env `0`/`false`/`no`/`off` 大小写不敏感为 False）；**FIX-B 采用 owner 方案 2 保持默认开启**，配面板常驻明确提示与确认门禁、显式规则降噪；关闭时所有用户有效开关为 False 且不自动提取 |
| `Config.MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN`（`MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN`） | `10` | int | 对话后自动提取独立 `_auto_extract_limiter` 每用户每分钟放行上限（超限仅不提取，对话仍 200） |

`.env.example` 在 PR #5 已附 `# ---- 长期记忆候选确认（010）----` 与示例 `MEMORY_RATE_USER_PER_MIN=60`；方案甲新增的两项配置在 `app/core/config.py` 自带默认值并支持 env 覆盖，本次未改 `.env.example`。

### 8.2 OpenAPI baseline 与离线测试约束

- **方案甲本分支 `tests/baseline/openapi-baseline.json` 相对当前 `origin/main`（`8bbb9b4`，含 PR #5，49 paths）**：纯 additive 新增 **1 个 path key `/api/memories/auto-extract`（get+post 共 2 个 operation）**，numstat **`+80 / -0`**，**49→50 paths**；`removed_paths == []`，其余 **49** 个既有 path（含 `/api/chat`）与 `components` 与 `origin/main` 完全相等，`/api/memories*` 合计 **5 path key / 9 operation**（只读深度比对实测 `DEEP_COMPARE_PASS=True`）。PR #5 时点历史口径为相对未含 010 的 main（45 paths）+4 path / 7 operation（45→49，numstat `+311 / -0`；P20 时点相对 PR #3 基线其余 44 path 全等）。
- 默认测试 100% 离线：`tmp_db` 临时库 + TestClient + `dependency_overrides` 注入 `current_user_optional` 或真实签名 cookie，假数据会话经 `save_session` 存临时库；零真实网络、零真实 Key、零真实 LLM。测试前后 `data/wtt.db` 不存在（若本地已有开发库则前后字节 SHA256 完全一致并在证据中说明）。
- 既有测试原样通过（不改任何既有测试断言）：原 OpenAPI 契约测试、前端契约测试、005 会话清单/纠正测试（`test_session_profile*.py` 或含 corrections 的测试文件）、007/008/009 全部测试。

### 8.3 非目标与已知边界

- **不自动注入、绝不自动确认**：长期记忆确认后**不自动注入对话 prompt、推荐排序、行程生成或 `/api/chat`**；方案甲的对话后自动提取与显式意图捕获**只生成 `pending` 候选**，默认开启（不采用默认关闭），仍须用户在纯查看/编辑面板确认（或手动编辑后确认）才写入长期记忆，后续接入读取须单独立项评估（保护 `/api/chat` 9 字段不变量）。
- **拒绝项跨会话生效（FIX-A）**：`memory_rejected_items` 按用户 + 字段持久记录被拒项；`refresh_candidates` 与 `refresh_explicit_memory_intents` 在 upsert 前统一 `_filter_rejected`，覆盖同会话并集扩项、画像扩项、跨新会话重说 3 条复活路径；删除/清空对应记忆会同步清除拒绝记录（可重新建议）。
- **显式意图规则边界**：按单目标短语提取，顿号/连接词连接的多目标暂不自动拆分（顿号整体保留在单条短语内）；非标准枚举如 `pace="慢"` 仍保守跳过；「记住…」无法判定极性/字段时不猜不生成；「别忘」仅在能解析具体偏好值时产候选，纯提醒（带伞）零产出。
- **不回写会话画像**：确认长期记忆绝不回写 `sessions.profile`，不改 005 会话画像语义；当前会话已抽取的画像与长期记忆互不覆盖。
- **非枚举跳过、宁缺毋滥**：`pace`/`companions` 非枚举自由文本在提取阶段跳过不猜，仅接受枚举值；列表超长（单项 >60 字或 >30 项）与敏感值在写入时 400 拒绝。
- **匿名 401 不落库**：所有接口 `require_user`，匿名访问一律 401，不做匿名内存态、不落 SQLite、不写 `events`；也不支持匿名转登录迁移。
- **无跨用户共享**：每行均归属单一 `user_id`，SQL 全部强制 `WHERE user_id=?`，不存在全站共享记忆或跨用户读取；越权与不存在统一 404。
- **证据最小化**：只保留 ≤60 字单片段 `evidence`（可空字符串），经敏感词与 ≥11 位连续数字守卫（命中置 `""`），不存完整聊天记录、不存多条原话，不打印日志原文。
- **删除/清空连带清理候选与拒绝记录**：删除单条记忆清理该字段本人全状态候选与 `memory_rejected_items` 该字段记录，清空记忆清理本人全状态候选与全部拒绝记录；其他字段/其他用户不受影响；来源会话删除仍不自动同步清理（见下）。

### 8.4 兼容矩阵（验收必查）

| 项目 | 是否允许变化 | 验收方式 |
|---|---|---|
| `sessions.profile` / 005 `load_session_for_actor` | **只读、不改语义** | 005 测试原样全绿；记忆操作前后 `sessions` 表行数与 `profile` 文本不变 |
| `/api/chat` 9 字段与模型调用契约 | **9 字段响应与 OpenAPI 不变；后置自动提取钩子 additive** | `routers/chat.py` 仅增独立 `_auto_extract_limiter` 与 `try/except` 钩子；`chat_equal=True`，008 chat tool 与 `test_memory_auto_extract.py` 全绿 |
| `me.py`（旅游回忆 `/api/me/memories` 等）与 `me.js` | **不改** | 文件 diff 空 |
| `app/core/db.py` SCHEMA / `app/templates/me.html` / `app/static/` | **不改** | `git diff origin/main` 均为空；`memory_auto_extract` 与 `memory_rejected_items` 均服务层动态建表 |
| 7 个入口文件名与 `assets/` | **不变** | `test_frontend_contract.py` 原样全绿 |
| 既有 `events` 表 | **记忆/自动提取零新增写入** | 测试断言 `events` 仅含对话自身 `session_start`/`message_sent` |
| OpenAPI baseline | **方案甲相对当前 `origin/main`（49 paths）仅 +1 新 path key `/api/memories/auto-extract` / +2 operation → 50 paths（`+80/-0`）** | 深度比对 `len(added)==1`、`removed=[]`、其余 **49** 个既有 paths 与 `components` 与 `origin/main` 全等、`/api/memories*` 5 path key / 9 operation（`DEEP_COMPARE_PASS=True`） |
