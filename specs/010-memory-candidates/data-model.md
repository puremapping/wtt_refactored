# Phase 1 Data Model: 长期记忆候选与确认机制

> 本文是字段约束、状态机与端点契约的**权威来源**。任务书引用约束时使用精确 `Entity.field`（见各表第一列）。所有表查询/写入均强制归属过滤；测试全部用临时库，禁止触碰真实 `data/wtt.db`。

## 1. 配置常量（`app/core/config.py` additive）

| 常量 / Entity.field | 默认值 | 类型 | 说明 |
|---|---|---|---|
| `Config.MEMORY_RATE_USER_PER_MIN`（env `MEMORY_RATE_USER_PER_MIN`） | `60` | int | 长期记忆写接口每登录用户每分钟请求上限（超限 429 零写库）；方案甲开关端点 `POST /api/memories/auto-extract` 用独立限流器复用同一阈值 |
| `Config.MEMORY_AUTO_EXTRACT_ENABLED`（env `MEMORY_AUTO_EXTRACT_ENABLED`，方案甲 AUTO-1 新增） | `True`（env 字符串 `"true"`；`0`/`false`/`no`/`off` 大小写不敏感判 False） | bool | 对话后自动提取服务端总开关；False 时所有用户均不自动提取，且 `auto_extract_enabled` 与 `GET /api/memories/auto-extract` 返回有效值 False |
| `Config.MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN`（env `MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN`，方案甲 AUTO-1 新增） | `10` | int | 对话后自动提取每登录用户每分钟放行次数上限；作用于 `app/routers/chat.py` 独立 `_auto_extract_limiter`，不消耗对话或记忆写接口配额 |

服务模块 `app/services/long_term_memory.py` 自有模块常量（不新增 env）：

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

## 2. 数据表 DDL（原两表在 `app/core/db.py` 的 `SCHEMA`；方案甲开关表在服务层动态建表）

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

两表均无级联外键；删除/清空记忆时由服务函数在同一事务内连带清理 `memory_candidates`（见 §5 函数 10/11）。

**方案甲（AUTO-1）用户开关表（动态建表，不改 `app/core/db.py` 的 `SCHEMA`）**：以下 DDL 定义在 `app/services/long_term_memory.py` 的 `_AUTO_EXTRACT_DDL`，由 `_ensure_auto_extract_table(conn)` 通过 `conn.execute(_AUTO_EXTRACT_DDL)` 在读写开关时幂等执行（与 `source_feedback._ensure_table` 同款模式）；`_ensure_tables(conn)` 仍只兜底原两张表：

```sql
CREATE TABLE IF NOT EXISTS memory_auto_extract (
    user_id TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL
);
```

- `MemoryAutoExtractRow.user_id`：str 非空，登录用户 ID 主键；所有 SQL 按 `WHERE user_id=?` 归属读写。
- `MemoryAutoExtractRow.enabled`：int（`1`/`0`），用户级偏好开关；无记录时 `auto_extract_enabled` 默认按 True 处理（仍受 config 总开关约束）。
- 匿名对话零触发时不会创建该表；仅用户调用开关接口/服务或登录对话进入 `auto_extract_enabled` 检查且总开关开启时触达。

### 2.1 候选行字段（`CandidateRow`）

| Entity.field（表列） | 类型 / 约束 | 说明 |
|---|---|---|
| `CandidateRow.id` | str 非空，格式 `"mc_" + uuid4().hex` | 主键；服务端生成，不接受客户端指定 |
| `CandidateRow.user_id` | str 非空（登录用户 ID） | 所有查询/更新/删除强制带 `user_id=?` |
| `CandidateRow.session_id` | str 非空，长度 ≤100 | 来源会话 ID（必须属于该用户，经 `load_session_for_actor` 校验） |
| `CandidateRow.field` | str | ∈ `MEMORY_FIELDS` |
| `CandidateRow.value` | str（JSON 序列化文本） | 标量字段存 JSON string（如 `"松散"`），列表字段存 JSON array；读出统一 `json.loads` |
| `CandidateRow.evidence` | str | 用户原话证据片段，长度 0–60（`EVIDENCE_MAX_LEN`），可为 `""` |
| `CandidateRow.status` | str | ∈ `{"pending", "accepted", "rejected"}`，初始 `pending` |
| `CandidateRow.created_at` | str ISO 秒级 | 首次生成该候选行的时间（更新 value 时保留首次 `created_at`） |
| `CandidateRow.decided_at` | str ISO 或 `""` | 确认/拒绝时间；pending 态为 `""` |

### 2.2 记忆行字段（`MemoryRow`）

| Entity.field（表列） | 类型 / 约束 | 说明 |
|---|---|---|
| `MemoryRow.id` | str 非空，格式 `"m_" + uuid4().hex` | 主键；服务端生成 |
| `MemoryRow.user_id` | str 非空（登录用户 ID） | 所有 SQL 强制 `WHERE user_id=?` |
| `MemoryRow.field` | str | ∈ `MEMORY_FIELDS`；同 `(user_id, field)` 唯一 |
| `MemoryRow.value` | str（JSON 序列化文本） | 规范化后的记忆值 JSON；读出 `json.loads` |
| `MemoryRow.source_session_id` | str | 来源会话 id；手动编辑记忆值时**保留原 `source_session_id` 不变** |
| `MemoryRow.evidence` | str | 来源证据片段（0–60 字）；手动编辑记忆值时**保留原值不变**（代表来源依据） |
| `MemoryRow.created_at` | str ISO 秒级 | 首次确认写入时间（更新覆盖时**保持不变**） |
| `MemoryRow.updated_at` | str ISO 秒级 | 最近一次确认/编辑变更时间（值未变化的幂等操作不改变它） |

## 3. 值域、格式化与敏感词规则（纯函数）

- `is_sensitive(text) -> bool`：非 str 按 `str(text)` 处理；`SENSITIVE_KEYWORDS` 任一子串出现在 `text` 中即 True（同时用于候选/写入值校验与 §4 `find_evidence_snippet` 的证据片段敏感闸）。`SENSITIVE_KEYWORDS` 冻结为（35 词，以下元组字面 35 项为准）：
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
- `validate_memory_value(field: str, value) -> object`（归一后的标量 str 或列表 list）：
  - `field` 非 `MEMORY_FIELDS` 成员（含未知字段）→ 抛 `ValueError("不支持的记忆字段")`。
  - `field == "pace"`：`isinstance(value, str)` 且 `value.strip() in PACE_VALUES` 且不 `is_sensitive` → 返回 `value.strip()`；否则 `ValueError`。
  - `field == "companions"`：str 且 strip 后 ∈ `COMPANION_VALUES` 且不敏感 → 返回 strip 后值；否则 `ValueError`。
  - `field in LIST_MEMORY_FIELDS`：必须 `isinstance(value, list)`（拒绝 str/tuple/dict/None）；每项必须 `isinstance(item, str)`；用 `wtt_core.profile.clean_field_value(item)` 清洗（自动去占位词，占位/空 → 跳过该项还是报错？**冻结**：列表内某项为空/占位词/清洗后为空 → 跳过该项；清洗后非空但 `len > 60` 或 `is_sensitive(item)` → 抛 `ValueError`（超长与敏感直接拒绝，不静默吞））；去重保序；结果列表为空 → 抛 `ValueError`；长度 `> 30` → 抛 `ValueError`；通过则返回 `list`。
- `format_value_text(field, value) -> str`：`field in LIST_MEMORY_FIELDS` → `"、".join(str(x) for x in value)`；否则 `str(value)`。
- **生成候选阶段（`extract_profile_candidates(profile, messages)` 纯函数）**：对每个 `f` in `MEMORY_FIELDS` 取 `raw = (profile or {}).get(f)`：
  - `raw is None` → 跳过；
  - 调用 `validate_memory_value(f, raw)`，捕获 `ValueError` → **跳过该字段**（不生成候选：非枚举/空/超长/敏感一律不生成）；
  - `evidence = find_evidence_snippet(messages, val)`（见 §4）；得到 `(f, norm_value, evidence)` 元组列表，按 `MEMORY_FIELDS` 顺序。

## 4. 来源证据片段提取（纯函数 `find_evidence_snippet`）

`find_evidence_snippet(messages: list, field: str, value, max_len: int = EVIDENCE_MAX_LEN) -> str`：
- 目标关键词 `key = value if field not in LIST_MEMORY_FIELDS else (value[0] if value else "")`（若 `key` 为空串直接返回 `""`）。
- 遍历 `messages or []`（按原顺序，顺序不变），取 `m.get("role") == "user"` 且 `isinstance(m.get("content"), str)` 的消息（不采信 assistant/system 消息）：
  - 在 `content` 中找到 `key` 的位置 `pos = content.find(key)`；
  - 若 `pos >= 0`：起点 `start = max(0, pos - 10)`；若 `start` 落在某段连续数字内部（`run.start() < start < run.end()`），将 `start` 向前扩展到该完整数字串开头 `run.start()`，避免仅截到半截数字；
  - 截取 `snippet = content[start:start + max_len].strip()`（长度 ≤60）；
  - **证据片段敏感闸**：若 `is_sensitive(snippet)` 为 True **或** `snippet` 命中 `_LONG_DIGIT_RUN_RE`（连续 `LONG_DIGIT_RUN_LEN = 11` 位及以上数字）→ 返回 `""`（不落库用户原话片段）；否则返回 `snippet`。阈值取 11 位以避免误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`。
- 一条都没找到 → 返回 `""`。

## 5. 服务层公开函数签名与状态转换（`app/services/long_term_memory.py`）

- 自定义异常：`class NotFoundError(Exception): pass`（路由捕获转 **404**）；参数/值域非法抛内置 `ValueError`（路由捕获转 **400**）。
- 输出实体：

| Entity.field（`Candidate` dict，11 键） | 类型 | 说明 |
|---|---|---|
| `Candidate.id` | str | `CandidateRow.id` |
| `Candidate.session_id` | str | 来源会话 id |
| `Candidate.field` | str | 字段 key |
| `Candidate.field_label` | str | `FIELD_LABELS[field]`（非空中文） |
| `Candidate.value` | object | 解码后的标量/列表值 |
| `Candidate.value_text` | str | `format_value_text(field, value)`（非空可读） |
| `Candidate.kind` | str | `"update"` 若该用户该字段已有长期记忆且候选值 JSON != 记忆值 JSON，否则 `"new"`（状态为 rejected 时也可计算，统一按公式） |
| `Candidate.evidence` | str | 0–60 字证据片段；敏感词或 ≥11 位连续数字命中时为 `""` |
| `Candidate.status` | str | `"pending"`/`"accepted"`/`"rejected"` |
| `Candidate.created_at` | str | 候选首次生成 ISO 时间 |
| `Candidate.decided_at` | str | 确认/拒绝 ISO 时间或 `""` |

| Entity.field（`Memory` dict，9 键） | 类型 | 说明 |
|---|---|---|
| `Memory.id` | str | `MemoryRow.id` |
| `Memory.field` | str | 字段 key |
| `Memory.field_label` | str | `FIELD_LABELS[field]`（非空中文） |
| `Memory.value` | object | 解码后的值 |
| `Memory.value_text` | str | `format_value_text`（非空可读） |
| `Memory.source_session_id` | str | 来源会话 id |
| `Memory.evidence` | str | 0–60 字证据片段；敏感词或 ≥11 位连续数字命中时为 `""` |
| `Memory.created_at` | str | 首次确认 ISO 时间（更新不变） |
| `Memory.updated_at` | str | 最近确认/变更 ISO 时间 |

- 公开函数（严格按以下签名实现与测试）：
  1. `validate_memory_value(field, value)` → 见 §3。
  2. `is_sensitive(text)`、`format_value_text(field, value)` → 见 §3。
  3. `extract_profile_candidates(profile: dict, messages: list) -> list` → 返回 `[{"field": f, "value": val, "evidence": ev}, ...]`（纯函数，不碰 DB，按 `MEMORY_FIELDS` 顺序；测试可断言其元素为含这 3 键的 dict 或 (field, value, evidence)——**冻结返回 `list[dict]`，每项恰含 `field`/`value`/`evidence` 3 键**）。
  4. `find_evidence_snippet(messages, field, value, max_len=EVIDENCE_MAX_LEN) -> str` → 见 §4（含数字串起点扩展、敏感词/`LONG_DIGIT_RUN_LEN=11` 长数字串守卫；命中返回 `""` 不落库，长度 ≤60、用户角色限定、顺序不变）。
  5. `list_memories(user_id: str) -> list[dict]` → 该用户全部 `Memory`（9 键），按 `MEMORY_FIELDS` 顺序。
  6. `list_candidates(user_id: str, session_id: str | None = None) -> list[dict]` → 该用户 `status='pending'` 的候选 `Candidate`（11 键；`session_id` 非空时只返回该会话的），按 `MEMORY_FIELDS` 顺序；**过滤掉「候选值与当前该字段记忆值完全相等」的 pending 项**（不返回无意义重复项）。
  7. `refresh_candidates(user: dict, session_id: str, *, now: datetime | None = None) -> list[dict]` → 从指定会话生成/更新候选（见下方状态机），返回该会话当前 `pending` 候选 `Candidate` 列表（调用 `list_candidates(user_id, session_id)`）。`user` 为 None 或缺 `id` → `ValueError`；`session_id` 非 str/空/超长 → `ValueError`；会话不存在或不属于该用户 → `NotFoundError`。
  8. `act_on_candidate(user_id: str, candidate_id: str, action: str, *, value=_UNSET, now: datetime | None = None) -> dict` → 返回 `{"candidate": Candidate, "memory": Memory | None}`；`_UNSET` 为模块内哨兵常量（`value=_UNSET` 默认表示未传编辑值，若调用方显式传 `value=None` 则视为非法值走 `validate_memory_value` → `ValueError`）。
  9. `update_memory(user_id: str, memory_id: str, value, *, now: datetime | None = None) -> dict` → 编辑长期记忆值，返回 `Memory`。
  10. `delete_memory(user_id: str, memory_id: str) -> bool` → 同一事务内先按 `id=? AND user_id=?` 读 `field`，硬删该记忆后删 `memory_candidates WHERE user_id=? AND field=?`（全状态、其他字段不动）；成功返回 True；不存在或不属于本人返回 False（router 转 404；不抛异常，冻结：**不存在/越权返回 False**，router 据此 404，且不改动任何候选）。
  11. `clear_memories(user_id: str) -> int` → 同一事务内先删本人全部 `long_term_memories` 得 `cleared`（记忆删除条数），再删 `memory_candidates WHERE user_id=?`（全状态）；返回 `cleared` int（幂等，无记忆返回 0；返回记忆条数而非候选条数）。
  12. `auto_extract_enabled(user_id) -> bool`（方案甲 AUTO-1）→ 有效自动提取开关：先查 `config.MEMORY_AUTO_EXTRACT_ENABLED`（False 直接返回 False，不触达开关表）；`user_id` 空 → False；否则动态建 `memory_auto_extract` 表并查 `enabled`，无记录返回 True，有记录返回 `bool(row["enabled"])`。
  13. `set_auto_extract_enabled(user_id, enabled) -> bool`（方案甲 AUTO-1）→ 用户级开关幂等写入：`user_id` 空白抛 `ValueError("用户身份不合法")`；以 `INSERT ... ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled` 写入 `1`/`0`（重复写同值仍成功且仅 1 行），返回写入的 `bool`（不代表 config 总开关关闭时的有效值，端点响应会再调 `auto_extract_enabled` 返回有效值）。
  14. `refresh_explicit_memory_intents(user: dict, session_id: str, *, now=None) -> list[dict]`（方案甲 AUTO-3）→ 显式意图定向捕获，见 §5.1；参数/归属校验、`NotFoundError` 与返回值约定同 `refresh_candidates`（返回该会话当前 `pending` 候选列表）。

### 5.1 显式记忆意图捕获（`refresh_explicit_memory_intents`，方案甲 AUTO-3）

纯本地确定性规则，**零额外 LLM 调用**，只写 `memory_candidates`（`pending`），绝不自动确认、不改 `long_term_memories`、不回写 `sessions.profile`、不写 `events`：

- **消息范围**：经 `load_session_for_actor` 加载会话后，只取 `role=="user"` 且 `content` 为 str 的消息。
- **触发词与字段归类**（正则常量定义于 `long_term_memory.py`）：
  - 「记住」类触发 `_REMEMBER_TRIGGER_RE`：`你记住|记住我|记住|别忘了|别忘`。取触发词之后文本（strip 首尾标点/空白）为 `body`；若为空或仅为「了/哦/啊」等语气词，则取触发词之前的句子（去尾语气词）为 `body`（兼容「我喜欢古建筑，你记住」后置触发）。
    - `body` 含否定信号 `[不别少]`（`_NEG_SIGNAL_RE`）或否定前缀 `_NEG_PREFIX_RE` → **优先归 `avoid`**（优先于喜欢/爱）；若命中 `_NEG_PREFIX_RE` 则截取其后的目标短语，否则截第一个 `不/别/少` 之后文本并去掉紧接的 `喜欢|爱` 前缀。
    - 否则含 `_POS_LIKE_WORD_RE`（`喜欢|超爱|最爱|偏好|爱`）：若 `body` 含 `_PACE_WORD_RE`（`紧凑|适中|松散`）→ 归 `pace`（值为命中的枚举词）；否则截取喜欢词之后文本清洗归 `interests`。
    - 两者都不满足（「记住…」无法确定字段/极性）→ 不猜、不生成。
  - 非「记住」句：先匹配 `_NEG_PREFIX_RE`（覆盖 `别再给我(?:安排|推荐|去)?`、`别给我(?:安排|推荐)?`、`别再(?:安排|推荐)`、`不喜欢`、`最讨厌`、`讨厌`、`受不了`、`千万不要`、`不要`、`别安排`、`别推荐`、`别去`、`不爱吃`、`不爱`、`不吃`、`不去`）→ 截取触发词后文本归 `avoid`；否则匹配 `_POS_PREFIX_RE`（`我特别喜欢|我非常喜欢|我很喜欢|我超爱|我喜欢`）→ 句中含 `紧凑|适中|松散` 归 `pace`，否则截取触发词后文本归 `interests`。
  - 「我想去 X」等纯行程意图不匹配上述显式触发词，显式层不生成候选（若上游会话画像本身抽取出字段，仍由原 `refresh_candidates` 处理）。
- **单目标清洗与三闸**（`_clean_explicit_target` / `_valid_explicit_item` / `_explicit_evidence`）：
  - 清洗：按首个子句分隔符 `[，,。！!？?；;\n]` 截断（单目标短语；顿号 `、` 不作内部子句切分，多目标暂不自动拆分）；循环去尾部语气词/标点（`了啦吧啊呀呢哦` 及标点空白）；去开头 `我的`（长度 >2 时）；再过 `clean_field_value` 去占位词。
  - 目标值闸：非空 str、`len ≤ MAX_ITEM_LEN`（60）、非 `is_sensitive`、不含 ≥11 位连续数字（`_LONG_DIGIT_RUN_RE`）、`clean_field_value` 非空，并通过 `validate_memory_value("avoid", [item])`（`pace` 最终另过 `validate_memory_value("pace", val)` 枚举校验，`pace="慢"` 等非标准枚举一律跳过）。
  - `evidence`：用户原话 strip 后截前 `EVIDENCE_MAX_LEN`（60）字；为空、命中敏感词或含 ≥11 位连续数字 → 置 `""`（不落敏感原话）。
- **会话内汇总与保序并集**：同一 session 多条用户消息中，`interests`/`avoid` 新项去重保序累积、`evidence` 取该字段首个非空证据；`pace` 取会话内最后一次明确表述。列表字段先读该用户该字段已生效 `long_term_memories` 列表（若有），按「旧记忆列表在前 + 新项保序追加去重」做**保序并集**后整体过 `validate_memory_value`（合并后超 60 字/超 30 项/敏感等非法则整字段跳过），防止用户确认新候选时覆盖丢失旧记忆值；合并结果与当前生效记忆值完全相等 → 跳过。`Candidate.kind` 因与已生效记忆不同而自然为 `"update"`，确认后才覆盖写入并集。
- **upsert 与状态机**：复用 `UNIQUE(user_id, session_id, field)` 与 `refresh_candidates` 规则：无行 → INSERT `pending`（`id="mc_"+uuid4().hex`、`created_at=now_iso`、`decided_at=""`）；`rejected` 且 `value` JSON 相同 → **跳过不复活**（`status`/`decided_at` 不变）；其余已有行 → UPDATE `value`/`evidence`，非 `pending` 同时重置 `status='pending', decided_at=''`（原已 `pending` 不动状态与 `decided_at`），`created_at` 始终保留首次值。

### 候选状态机（`refresh_candidates` 与 `act_on_candidate`）

`refresh_candidates` 对每个提取出的 `(field, value, evidence)`（先在事务/连接内查该用户该字段的 `long_term_memories` 行）：
- 若当前生效记忆存在且 `记忆.value == 新值`（比较 JSON 序列化字符串或解码后相等）→ **跳过**（不生成候选；若已有同 `(user_id, session_id, field)` 的 `pending` 行也一并保持原样但 `list_candidates` 会过滤掉它）。
- 否则查既有 `(user_id, session_id, field)` 候选行：
  - 不存在 → INSERT 新行：`id="mc_"+uuid4().hex`、`status="pending"`、`value=json.dumps(value, ensure_ascii=False)`、`evidence`、`created_at=now_iso`、`decided_at=""`。
  - 存在且 `status=="rejected"` 且 `row.value == 新值 JSON` → **跳过**（拒绝后同值不复活）。
  - 其他存在情形 → UPDATE 该行的 `value=新值 JSON`、`evidence=新 evidence`；若 `status` 不是 `"pending"`（如已被重置/accepted/rejected 且值不同）则同时 `status="pending", decided_at=""`；若原本就是 `pending` 则不改 `status`/`decided_at`；`created_at` 始终保留首次值。
- 返回 `list_candidates(user_id, session_id)`（只含 pending 且值 != 当前记忆值，按 `MEMORY_FIELDS` 排序）。

`act_on_candidate(user_id, candidate_id, action, *, value=_UNSET, now=None)`：
- 先校验 `action in CANDIDATE_ACTIONS`（非法 `ValueError`）；SELECT candidate `WHERE id=? AND user_id=?` → 无 → `NotFoundError`。
- `action == "reject"`：UPDATE candidate `status="rejected", decided_at=now_iso WHERE id=? AND user_id=?`（**不动 `long_term_memories`**）；返回 `{"candidate": <更新后 Candidate>, "memory": None}`。
- `action == "confirm"`：
  - 确定 `new_value`：若 `value is _UNSET` → 取候选 `json.loads(row["value"])` 再经 `validate_memory_value` 校验；否则（显式传了 `value`）→ 用 `validate_memory_value(row["field"], value)`（抛 `ValueError` 时不做任何写库）。
  - `json_text = json.dumps(new_value, ensure_ascii=False)`。
  - 查现有 memory 行 `(user_id, field)`：
    - 若存在且 `row_mem["value"] == json_text` 且候选已是 `accepted` 且 `row_mem["source_session_id"] == row["session_id"]` → **幂等返回现有 memory（不改 `updated_at`）**；候选行若已是 accepted 也不改（幂等）。
    - 其他情况 → upsert `long_term_memories`（INSERT 新 `id="m_"+uuid4().hex` 或 UPDATE 已有行：`value=json_text`、`source_session_id=row["session_id"]`、`evidence=row["evidence"]`、`updated_at=now_iso`；INSERT 时 `created_at=now_iso`，UPDATE 保留原 `created_at`）；UPDATE candidate `status="accepted", value=json_text, decided_at=now_iso`（若已是 accepted 且值未变则只保持原值，`decided_at` 也不改或一致）。
  - 返回 `{"candidate": <Candidate>, "memory": <更新后 Memory>}`。

`update_memory(user_id, memory_id, value, *, now=None)`：
- SELECT `WHERE id=? AND user_id=?` → 无 → `NotFoundError`；`new_value = validate_memory_value(row["field"], value)`（先校验后写库，非法抛 `ValueError` 零写库）。
- 若 `json.loads(row["value"]) == new_value` → 直接返回原 `Memory`（不改 `updated_at`）；否则 UPDATE `value, updated_at=now_iso`（保留 `source_session_id`/`evidence`/`created_at`），返回更新后 `Memory`。

## 6. HTTP 契约（`app/routers/memories.py`，前缀 `/api/memories`）

- 所有 **9 个操作**（原 7 个 + 方案甲开关 2 个）声明 `user: dict = Depends(require_user)`（未登录 FastAPI `require_user` 抛 **401** `{"detail":"请先登录"}`）。身份只取 `user["id"]`；body/query 里任何 `user_id` 字段一律忽略。
- 写限流：模块级 `_memory_limiter = SlidingWindowLimiter(config.MEMORY_RATE_USER_PER_MIN, 60)` 负责**原 5 个写操作**（`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}`、`PUT /api/memories/{mid}`、`DELETE /api/memories`、`DELETE /api/memories/{mid}`）；方案甲 `POST /api/memories/auto-extract` 使用**独立限流器** `_auto_extract_setting_limiter`（阈值同为 `config.MEMORY_RATE_USER_PER_MIN`，默认 60/分，与主写限流计数隔离）。两类写端点均在 `require_user` 之后、body 解析之前检查 `allow(str(user["id"]))` → 超限 **429** `{"detail":"请求太频繁，请稍后再试"}`（零写库）。`reset_memory_limiter()` 同步两者 `max_events` 为当前 config 值并清空两者的 `_hits`；**3 个 GET 读操作**（含 `GET /api/memories/auto-extract`）不限流。
- body 解析：POST/PUT 用 `request: Request` 手动 `await request.json()`（捕获异常 → 400 `{"detail":"请求体不是合法 JSON"}`；`not isinstance(body, dict)` → 400 `{"detail":"请求体必须是 JSON 对象"}`）。异常映射：服务 `NotFoundError` → 404 `{"detail": "..."}`（候选/记忆 id 归属不符与不存在统一 `404 {"detail":"记录不存在"}`；会话不存在/越权 `404 {"detail":"会话不存在"}`——注意防探测文案统一模糊，`detail` 不含堆栈）；`ValueError` → 400 `{"detail": str(e)}`。

| 方法 + 路径（OpenAPI 分组） | 操作 / 请求 | 200 响应精确键集合 | 错误 |
|---|---|---|---|
| `GET /api/memories` | 列本人长期记忆 | `{"ok": true, "items": [Memory...]}`（`ok, items` 2 键） | 401 |
| `DELETE /api/memories` | 清空本人全部长期记忆（无需 body，若有 JSON body 非 dict 忽略或 400——**冻结忽略 body 直接清空**）；同一事务连带清理本人全部状态候选 | `{"ok": true, "cleared": n}`（`ok, cleared` 2 键，`n` 为删除前记忆条数 int ≥0，重复清空 `0`） | 401 / 429 |
| `GET /api/memories/candidates` | query `session_id`（可选 str，默认 `""`）；列 `pending` 候选 | `{"ok": true, "items": [Candidate...]}`（`ok, items` 2 键） | 401（`session_id` 超长 >100 字符 → 400） |
| `POST /api/memories/candidates` | body `{"session_id": "<id>"}` 从会话提取候选 | `{"ok": true, "items": [Candidate...]}`（该会话 `pending` 候选；`ok, items` 2 键） | 401 / 429 / 400（非 JSON、非 dict、缺 `session_id`、非 str/空/>100） / 404（会话不存在或不属于本人） |
| `POST /api/memories/candidates/{cid}` | body `{"action": "confirm"|"reject", "value"?: <值>}` | `{"ok": true, "candidate": Candidate, "memory": Memory或null}`（`ok, candidate, memory` 3 键） | 401 / 429 / 400（非法 JSON、非 dict、缺/非法 `action`、`value` 值域或敏感非法） / 404（候选不存在或不属于本人） |
| `PUT /api/memories/{mid}` | body `{"value": <新值>}` | `{"ok": true, "memory": Memory}`（`ok, memory` 2 键） | 401 / 429 / 400（非法 JSON、非 dict、缺 `"value"` 键、值域/敏感非法） / 404（记忆不存在或不属于本人） |
| `DELETE /api/memories/{mid}` | 删除本人单条记忆；同一事务连带清理该字段本人全部状态候选（其他字段不动） | `{"ok": true, "deleted": 1}`（`ok, deleted` 2 键，`deleted` 恒为 1） | 401 / 429 / 404（不存在或不属于本人） |
| `GET /api/memories/auto-extract`（方案甲） | 读本人自动提取**有效**开关（`config` 总开关 AND 用户开关），不限流 | `{"ok": true, "enabled": bool}`（`ok, enabled` 2 键） | 401 |
| `POST /api/memories/auto-extract`（方案甲） | body `{"enabled": true|false}` 设置用户级开关（独立 `_auto_extract_setting_limiter` 限流）；响应返回落库后的**有效**开关（若 config 总开关为 False，`enabled` 仍为 False） | `{"ok": true, "enabled": bool}`（`ok, enabled` 2 键） | 401 / 429 / 400（非 JSON、非 dict、缺 `enabled`、`enabled` 非 bool 如 `0`/`"false"`/`null`） |

- 两个 DELETE 操作的候选连带清理在**服务层同一事务内完成**，其 HTTP 响应键集合不变；`POST /api/memories/auto-extract` 同样手动 `await request.json()`（非 JSON/非 dict → 400，不用 Pydantic Body 模型），不新增 Pydantic schema，`components` 不变。
- 路由注册顺序：在 `memories.py` 中最先定义 `/auto-extract`（GET/POST）与 `/candidates`、`/candidates/{cid}`，再定义 `/{mid}` 的 PUT/DELETE（避免静态段被路径参数抢占）。
- **OpenAPI baseline 基线口径（含 PR #5 的当前 `origin/main` `8bbb9b4`）**：当前 `origin/main` 的 baseline 已包含 PR #5 合入的 4 个记忆 path（49 paths：`/api/memories` `get`+`delete`、`/api/memories/candidates` `get`+`post`、`/api/memories/candidates/{cid}` `post`、`/api/memories/{mid}` `put`+`delete`，其余 45 个非记忆 path）。
  - **方案甲本分支相对当前 `origin/main`**：纯 additive 新增 **1 个 path key `/api/memories/auto-extract`（`get`+`post` 共 2 个 operation）**，baseline 文件 `git diff --numstat origin/main` 为 **`+80 / -0`**，**49→50 paths**；`/api/memories*` 合计 **5 个 path key / 9 个 operation**；其余 **49** 个既有 path（含 `/api/chat`）与 `components` 与 `origin/main` 完全相等（`DEEP_COMPARE_PASS=True`）。
  - 历史口径留存：PR #5 合并前曾相对未含 010 的 main（45 paths = P01 44 + PR #6 `/api/agents/test`）纯新增 4 path / 7 operation 达 49 paths（P20 时点相对 PR #3 合并基线其余 44 paths 全等）。

### 6.1 对话后自动提取钩子（`app/routers/chat.py`，方案甲 AUTO-1 + AUTO-3）

- 位置：`POST /api/chat` 正常完成对话业务逻辑、得到 `result` 与登录用户 `uid` 之后、`return result` 之前。仅 `uid` 非空（登录用户）进入；匿名 `uid` 为空**零触发、零候选写库、不创建 `memory_auto_extract` 表**。
- 放行条件（按顺序短路）：`config.MEMORY_AUTO_EXTRACT_ENABLED` 为 True → `memory_svc.auto_extract_enabled(uid)` 为 True（用户开关）→ 独立 `_auto_extract_limiter.allow(str(uid))` 通过。`_auto_extract_limiter` 阈值为 `config.MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN`（默认 **10**/分/用户），不消耗 `_user_limiter`/`_anon_limiter` 或记忆写限流配额；`reset_memory_auto_extract_limiter()` 同步阈值并清空其 `_hits`（供测试/重置）。
- 执行体：整个检查与调用包在 `try: ... except Exception: pass` 内，放行后**依次**调用 `memory_svc.refresh_candidates({"id": uid}, sid)` 与 `memory_svc.refresh_explicit_memory_intents({"id": uid}, sid)`（同一 `try` 内若前者抛异常则本次跳过后者并整体吞掉，绝不改变对话响应或错误行为）。
- 副作用边界：只产生/更新 `pending` 候选，**绝不自动确认**、不改 `long_term_memories`、记忆钩子不回写 `sessions.profile`、不写 `events`、不打印含候选/证据原文的日志、零额外 LLM 调用；超限或异常仅少生成候选，对话照常 **200**。
- 响应与 OpenAPI：`/api/chat` 响应仍恰为既有 **9 字段**（`session_id, reply, profile, summary, turn, ready, tool_calls, logged_in, delegated_to`），OpenAPI `/api/chat` path 定义与 `origin/main` 全等（本分支 `chat.py` 仅新增后置钩子与限流器/reset 辅助函数，不再保持 `chat.py` 文件零 diff）。

## 7. 前端纯函数与 `me.html` 挂载契约

### 7.1 `web/src/memory-panel.js`（ESM，6 个导出纯函数；只维护 `web/` 一套，`app/static/` 零改动）

| 函数名 | 输入 / 输出与纯行为 |
|---|---|
| `escapeHtml(value)` | 把 `&`→`&amp;`、`<`→`&lt;`、`>`→`&gt;`、`"`→`&quot;`、`'`→`&#39;`；`null`/`undefined` → `""`；其他类型转字符串；不重复转义由单次替换实现（先 `&` 后其余） |
| `memoryFieldLabel(field)` | `pace`→`'节奏偏好'`、`companions`→`'常用同伴'`、`interests`→`'兴趣点'`、`avoid`→`'避免项'`，未知原样字符串或 `''` |
| `formatProvenance(item, isMemory)` | 来源可读文本：记忆取 `item.source_session_id`，候选取 `item.session_id`；含来源会话 id 与时间（记忆用 `updated_at` 或 `created_at`，候选用 `created_at`）；若带 `evidence` 非空则拼接证据片段（全部用 `escapeHtml` 处理后的安全片段或直接返回纯文本——**冻结返回纯文本字符串（未转义），由 `render*` 内部统一 `escapeHtml`**） |
| `renderMemoryItem(item)` | 返回 `<div class="ltm-item" ...>` HTML 字符串：含 `field_label`（或 `memoryFieldLabel(field)`）、`value_text`（或格式化 `value`）、来源行（`source_session_id`、时间、非空 `evidence`）、编辑按钮 `<button type="button" data-mem-edit="1" data-mem-id="...">编辑</button>` 与删除按钮 `<button type="button" data-mem-del="1" data-mem-id="...">删除</button>`；所有插入 HTML 的值（含 `data-mem-id` 属性）都经 `escapeHtml` |
| `renderCandidateItem(item)` | 返回 `<div class="ltm-cand" ...>` HTML 字符串：含 `field_label`、`value_text`；`item.kind === 'update'` 时含「更新偏好」提示文字；来源行（`session_id`、`created_at`、非空 `evidence`）；确认按钮 `<button type="button" data-cand-act="confirm" data-cand-id="...">记住</button>` 与拒绝按钮 `<button type="button" data-cand-act="reject" data-cand-id="...">不用了</button>`；所有动态值（含 id）经 `escapeHtml` |

模块底部：`if (typeof document !== "undefined") { ...挂载逻辑... }`（Node import 时不执行 DOM 代码）。

### 7.2 HTML 与 CSS 文件改动（方案甲：只维护 `web/me.html` 一套）

只维护 `web/me.html`（在 PR #5 已挂载 `pane-longterm` 的基础上做方案甲替换）；**`app/templates/me.html` 与 `app/static/` 相对 `origin/main` 零改动**（`git diff origin/main -- app/templates/me.html app/static` 为空）：
1. `<head>` 中保留 `<link rel="stylesheet" href="/src/memory-panel.css">`；`.me-tabs` 中保留 `<button class="me-tab" data-pane="longterm">长期记忆</button>`（无 `active` class）。
2. `<section id="pane-longterm" class="pane hidden">` 内固定结构：
   - 保留 `ltm-candidates`（待确认候选容器）、`ltm-list`（已记住记忆列表容器）、`ltm-btn-clear-all`（清空全部按钮）、`ltm-msg`（提示容器 `<div id="ltm-msg" class="dim"></div>`）与 `ltm-btn-refresh`（「刷新」按钮 `class="ghost small"`）。
   - **删除** `ltm-session-input`（手填会话 ID 输入框及其 label）与 `ltm-btn-extract`（「从会话提取偏好候选」按钮），面板不再提供手动按会话提取入口。
   - **新增** checkbox 与标签：`<label class="ltm-auto-toggle" for="ltm-auto-extract"><input id="ltm-auto-extract" type="checkbox"><span>对话后自动整理长期记忆候选</span></label>`，以及提示文案「对话后自动整理候选，确认后才会成为长期记忆」（独立 `<p class="dim ltm-auto-hint">对话后自动整理候选，确认后才会成为长期记忆。</p>`，卡片顶部说明段亦包含该提示语）。
3. 末尾 `me.js` script 标签之后保留 `<script type="module" src="/src/memory-panel.js"></script>`。
4. 样式在 `web/src/memory-panel.css`（类名前缀 `.ltm-`，方案甲补充 `.ltm-auto-toggle` 等样式）；**不改 `web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`**。

### 7.3 面板交互行为（方案甲：纯查看/编辑/确认 + 自动提取开关，`memory-panel.js`）

- 点击 `.me-tab[data-pane="longterm"]`（或点击 `#ltm-btn-refresh`）时调用 `loadAll()`：并行/并发触发 `GET /api/memories`、`GET /api/memories/candidates`（`refreshAll`）与 `GET /api/memories/auto-extract`（`loadAutoExtract`）；开关 GET 成功把 `autoToggle.checked` 设为返回的 `enabled`，失败静默保持原 checkbox 状态（列表请求失败由 `refreshAll` 统一提示，401 显示「请先登录」并清空列表）。面板可见（`#me-content` 非 `hidden`）时初始化也会执行一次 `loadAll()`。
- 开关 `#ltm-auto-extract` `change` 事件：先缓存目标态 `enabled = Boolean(autoToggle.checked)` 并 `disabled = true`，发 `POST /api/memories/auto-extract` body `{enabled}`；成功则以响应 `data.enabled` 回写勾选态并提示已开启/已关闭；**失败回滚** `autoToggle.checked = !enabled` 并在 `#ltm-msg` 提示失败原因（401 时清空列表显示「请先登录」，其他错误显示「自动提取开关设置失败：…」），`finally` 恢复 `disabled = false`。
- 候选「记住」按钮（`data-cand-act="confirm"`）：支持直接确认（也可简单 `prompt` 或直接确认——为避免 `prompt` 在浏览器测试麻烦，提供行内编辑输入框？简化：确认直接发 `{action:"confirm"}`，每条候选行内提供一个 `<input class="ltm-edit-input" ...>` 预填 `value_text`？编辑值需要结构化（列表是数组）不易在单行 input 表达 → **采用 JSON 或逗号分隔约定并在界面说明**：编辑时列表字段用逗号分隔输入，前端纯函数 `parseMemoryInputValue(field, rawText)` 转成列表（按中英文逗号/顿号切分去空白）或标量字符串，调 `POST /api/memories/candidates/{cid}` body `{action:"confirm", value: parsed}` 完成「改一下再记」；用户不改文本直接点确认则不带 `value` 字段发 `{action:"confirm"}`）。为控制复杂度，冻结：`parseMemoryInputValue(field, text)` 作为第 6 个导出纯函数（与 5 个一起导出，共 6 个纯函数）：列表字段按 `[,，、]` 分割、trim 去空项；标量字段返回 `text.trim()`；非 str 输入按 `String(text||'')` 处理。
- 记忆「编辑」按钮（`data-mem-edit`）：读取该行旁输入框值 → `parseMemoryInputValue` → `PUT /api/memories/{mid}` body `{value: parsed}`；「删除」（`data-mem-del`）→ `DELETE /api/memories/{mid}`；「清空全部」→ `DELETE /api/memories`；每次操作成功后重新拉 `GET /api/memories` 与 `GET /api/memories/candidates` 刷新显示。
- 事件委托挂在 `#pane-longterm` 容器上（只绑定一次）。

## 8. 兼容矩阵（验收必查）

| 项目 | 是否允许变化 | 验收方式 |
|---|---|---|
| `sessions.profile` / 005 `load_session_for_actor` | **只读、不改语义** | 005 测试原样全绿；记忆操作前后 `sessions` 表行数与 `profile` 文本不变 |
| `/api/chat` 9 字段与模型调用契约 | **响应与 OpenAPI 不变；新增后置自动提取钩子** | 方案甲分支 `routers/chat.py` 仅加后置 try/except 钩子与独立限流器；9 字段键集合、OpenAPI `/api/chat` 与 `components` 不变（`chat_equal=True`），008 chat tool 与 `test_memory_auto_extract.py` 全绿 |
| `app/core/db.py` SCHEMA / `me.py`（旅游回忆 `/api/me/memories` 等）与 `me.js` | **不改** | 文件 diff 空（`memory_auto_extract` 在服务层动态建表） |
| 7 个入口文件名与 `assets/` | **不变** | `test_frontend_contract.py` 原样全绿 |
| 既有 `events` 表 | **自动提取/显式意图/记忆管理均零新增写入**（对话自身原有 `message_sent`/`session_start` 除外） | 记忆与自动提取测试断言无记忆类事件、`events` 不新增 |
| OpenAPI baseline | **方案甲相对当前 `origin/main`（49 paths）仅 +1 新 path key `/api/memories/auto-extract` / +2 operation（get/post）→ 50 paths** | 深度比对 `len(added)==1`、`removed=[]`、其余 **49** 个既有 paths 与 `components` 与 `origin/main` 全等、`/api/memories*` 合计 5 path key / 9 operation（`DEEP_COMPARE_PASS=True`） |
