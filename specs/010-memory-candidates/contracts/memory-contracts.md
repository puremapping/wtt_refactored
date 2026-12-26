# Contracts K1–K7: 长期记忆候选与确认机制（含方案甲 AUTO-1/AUTO-2/AUTO-3 与 owner R1/R2 返工 FIX-A/FIX-B）

> 冻结于 `/speckit.plan`（2026-12-26）；方案甲（对话后自动提取 + 纯查看/编辑面板 + 显式意图捕获）及 FIX-A（R1 rejected 不复活）/ FIX-B（R2 默认开启 + 显式降噪 + 非阻塞项）口径同步于分支 `feat/010-auto-extract`（2026-12-26，对齐含 PR #5 的 `origin/main` `8bbb9b4`、全量基线 main `75943e9`）。字段级约束与状态机权威定义见 [data-model.md](../data-model.md)。

## K1. 字段、枚举与值域契约

- `MEMORY_FIELDS` 固定为 `("pace", "companions", "interests", "avoid")`，中文标签依次为「节奏偏好」「常用同伴」「兴趣点」「避免项」。其余画像字段（`destination`/`origin`/`hours`/`primary`/`secondary`/`primary_intensity`/`must_see`/`summary` 及 `_` 内部键）一律不生成候选。
- 值域由 `validate_memory_value(field, value)` 统一强制：
  - `pace`：字符串，strip 后 ∈ `{"紧凑","适中","松散"}`；
  - `companions`：字符串，strip 后 ∈ `{"独自","情侣","父母","朋友","带娃"}`；
  - `interests`/`avoid`：必须是 `list`，元素须为 `str`；经 `clean_field_value` 清洗后的空/占位项跳过；非空项长度 ≤60 字（超 60 抛 `ValueError`）且不敏感；去重保序后非空且 `≤30` 项；否则 `ValueError`。
  - 未知 `field` 一律 `ValueError`。
- 候选粒度：按字段一条候选、按字段一条记忆。生成候选阶段（`extract_profile_candidates`）对非枚举/空/占位/超长/敏感的字段值**跳过**（返回不含该字段），不抛错、不强行改写归类。

## K2. 敏感保护契约

- `SENSITIVE_KEYWORDS` 为 data-model §3 元组字面的 **35 个**冻结敏感词（`is_sensitive(text)` 子串命中；长度断言按 `35`）。
- **双闸（候选值/写入值）**：① 候选提取时命中敏感词的字段/项不生成候选（列表项敏感时该项 `validate_memory_value` 直接抛 `ValueError` 从而使整字段在提取阶段被跳过——注意：**列表项敏感 → 整字段跳过**，符合「敏感永不进候选」）；② `confirm`（含编辑后的 `value`）与 `update_memory` 若含敏感词 → 400 且零写库。
- **第三闸（证据片段，见 K5）**：`find_evidence_snippet` 截取后命中 `is_sensitive(snippet)` 或含连续 11 位及以上数字 → 返回 `""` 不落库；阈值 11 位避免误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`。
- 正常兴趣样例（如「古建筑」「咖啡馆」「美食」「博物馆」）不得被误判敏感。

## K3. 候选状态机与幂等契约

- 表：`memory_candidates`（`UNIQUE(user_id, session_id, field)`，状态 `pending`/`accepted`/`rejected`）、`long_term_memories`（`UNIQUE(user_id, field)`）与 FIX-A 动态表 `memory_rejected_items`（`PRIMARY KEY(user_id, field, item_key)`，`item_key = json.dumps(item, ensure_ascii=False, sort_keys=True)`）；两主表 DDL 与列约束严格按 data-model §2（`evidence` ≤60 字），`memory_rejected_items` 由 `_REJECTED_ITEMS_DDL` 经 `_ensure_tables(conn)` 动态幂等建表、不改 `app/core/db.py` 的 `SCHEMA`。登录用户存储，匿名不可用。
- `refresh_candidates(user, session_id, *, now=None)`：
  - 用公开 `load_session_for_actor(session_id, user)` 加载会话；不存在/不属于该用户 → 抛 `NotFoundError`（API 404 模糊文案）；`session_id` 非法或 `user` 非法 → `ValueError`（API 400）。
  - 候选值 == 当前生效记忆值 → 跳过不生成；**FIX-A 先过 `_filter_rejected(user_id, field, value, conn=conn)`**（列表剔除被拒项后为空或等于当前已生效记忆值 → 返回 `None` 跳过；标量被拒 → 返回 `None` 跳过；过滤后值变化时证据按过滤后值重取），候选 value 绝不带被拒项；既有 `rejected` 候选记录值 == 新值 → 跳过（同值不复活）；异值 → 更新/新建 `pending` 行（保留首次 `created_at`，非 pending 重置为 pending 并清空 `decided_at`）；不修改 `long_term_memories` 与 `sessions.profile`。
- `act_on_candidate(user_id, candidate_id, action, *, value=_UNSET, now=None)`：
  - `action="confirm"`：写入或更新 `long_term_memories`（有编辑 `value` 用编辑值校验后写入；无 `value` 用候选原值；显式传 `value=None` 视为非法抛 `ValueError`）；候选置 `accepted`；重复对同一已 accepted 候选确认同值 → 不新增记忆行、不改记忆 `updated_at`（幂等）；返回 `{"candidate":..., "memory":...}`。
  - `action="reject"`：候选置 `rejected`，**不修改记忆表**（若已有旧记忆则保留旧记忆）；同时在同一事务把被拒项（列表逐项、标量整体）按 `_item_key` `INSERT OR IGNORE` 写入 `memory_rejected_items`（按用户 + 字段跨会话防复活），并**扫描该用户该 `field` 所有 `pending` 行按 `_filter_rejected` 删除或裁剪**（覆盖跨会话 B pending → A reject → B 刷新/GET/confirm 全链路与部分重叠裁剪）；返回 `{"candidate":..., "memory":None}`；同会话或新会话再调 `refresh_candidates` / `refresh_explicit_memory_intents`，`_filter_rejected` 保证被拒项绝不进入候选 value。
  - `action="confirm"` 守卫（补漏，严格相等判定）：写事务内 `_filter_rejected(user_id, field, new_value, conn=conn, allow_current_memory=True) != new_value` → 抛 `ValueError`（HTTP **400**、事务回滚零写库）；部分重叠含被拒项（过滤结果不等）、全拒列表与标量返回 `None` 均同样拦截，无被拒项与幂等确认放行；历史 `rejected` 行保留原 `value` 作拒绝凭证但不可再确认写入；`list_candidates`/`_list_candidates_conn` 读守卫对旧库脏 pending 过滤后为空/同当前记忆则跳过、裁剪后返回。
- `update_memory`：先 `validate_memory_value` 再写库；值不变不改 `updated_at`；保留 `source_session_id`/`evidence`/`created_at`。
- `delete_memory`：在同一事务内先按 `id=? AND user_id=?` 读 `field`，硬删该用户行（不留内容原文），再删 `memory_candidates WHERE user_id=? AND field=?` 与 `memory_rejected_items WHERE user_id=? AND field=?`（清理该字段本人全部 `pending`/`accepted`/`rejected` 候选及拒绝记录，其他字段与其他用户不动）；成功 True、不存在/越权 False（router 转 404，且不改动任何候选）。
- `clear_memories`：在同一事务内先删本人全部 `long_term_memories` 得 `cleared`，再删 `memory_candidates WHERE user_id=?` 与 `memory_rejected_items WHERE user_id=?`（清理本人全部状态候选与拒绝记录）；返回记忆删除条数 int（重复清空返回 0，返回记忆条数而非候选条数）。两主表无级联外键，连带清理由服务层事务保证；删除/清空对应记忆后拒绝记录同步清除，可重新建议。
- **方案甲用户开关表 `memory_auto_extract`**：DDL `CREATE TABLE IF NOT EXISTS memory_auto_extract (user_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL)` 定义在 `long_term_memory.py`（`_AUTO_EXTRACT_DDL`），由 `_ensure_auto_extract_table(conn)` 通过 `conn.execute` 动态幂等建表，**仅在写函数 `set_auto_extract_enabled` 调用**，不改 `app/core/db.py` 的 `SCHEMA`。SQL 均强制 `user_id=?`。
- `auto_extract_enabled(user_id) -> bool` 与 `set_auto_extract_enabled(user_id, enabled) -> bool`：
  - `auto_extract_enabled` 返回**有效开关**：`config.MEMORY_AUTO_EXTRACT_ENABLED`（默认 True，**采用 owner 方案 2 保持默认开启**，配面板常驻明确提示与确认门禁）为 False 时直接返回 False（不触达开关表）；`user_id` 空返回 False；**纯 SELECT、不建表、不 commit**，无记录返回 True，有记录取 `bool(enabled)`；捕获 `sqlite3.OperationalError`（表未建）返回默认 True。
  - `set_auto_extract_enabled` 幂等 UPSERT（`ON CONFLICT(user_id) DO UPDATE`），重复写同值仍仅 1 行并返回写入 bool；空白 `user_id` 抛 `ValueError`。

### K3.1 显式意图捕获契约（AUTO-3，`refresh_explicit_memory_intents(user, session_id, *, now=None)`）

- **纯本地确定性规则、零额外 LLM**：只扫描该会话 `role=="user"` 的字符串消息；只产 `pending` 候选，绝不自动确认、不改 `long_term_memories`、不回写 `sessions.profile`、不写 `events`；参数/归属错误同 `refresh_candidates`（`ValueError`/`NotFoundError`）。
- **句子级降噪（FIX-B）**：`_THIRD_PARTY_RELAY_RE` 命中他人代述信号（`(他|她|它|朋友|室友|舍友|同事|同学|家人|老公|老婆|孩子)(?:让我|告诉我|叫我)`）→ 整句跳过（「他让我记住他喜欢早起」零产出）；判否定前 `_mask_neg_exemptions` 用等长空格屏蔽双重否定/非否定片段 `没有不喜欢|没不喜欢|并不讨厌|不是讨厌|不是不|不讨厌|没有讨厌|并非不|不是不喜欢`（含「不是不喜欢」；「我不是不喜欢博物馆」「我不讨厌早起」不产 avoid）；`_first_personal_neg_match` 排除紧邻第三人称主语（`男朋友|女朋友|他|她|它|朋友|室友|舍友|同事|同学|家人|老公|老婆|孩子|父母|爸妈|男友|女友`）的否定匹配（「他讨厌挤地铁」「她不喜欢排队」不产 avoid）。
- **触发与归类**：
  - 「记住」触发词：`你记住`、`记住我`、`记住`、`别忘了`、`别忘`（取触发词后文本；仅余语气词/空则取触发词前句，支持「我喜欢古建筑，你记住」）。`body` 经否定豁免掩码后，以首个非第三人称否定匹配判「不/别/少」（`_NEG_SIGNAL_RE = (?:少安排|少去|少推荐|不|别)`，排除「人少」等非否定词组）或否定前缀 → **优先归 `avoid`**（优先于喜欢/爱；若只命中单字信号则去掉其后紧接的「喜欢/爱」）；否则在等长 `masked_body` 上定位 `_POS_LIKE_WORD_RE`（`喜欢|超爱|最爱|偏好|爱`）与 `_PACE_WORD_RE`（`紧凑|适中|松散`），再按同下标回切原文 `body`：含节奏枚举词归 `pace`（枚举值），否则截取 `body[lm.end():]` 清洗归 `interests`（正向分支也用 `masked_body` 定位，使「你记住我不是不喜欢博物馆」零产出）；无法判定字段/极性不猜不生成。**「别忘」仅在子句能解析为具体偏好值时产候选，纯提醒事项（如「别忘带伞」）零产出**（函数 docstring 注明）。
  - 非「记住」句否定前缀归 `avoid`：`千万别`、`千万不要`、`别再给我(安排|推荐|去)`、`别给我(安排|推荐)`、`别再(安排|推荐)`、`不喜欢`、`最讨厌`、`讨厌`、`受不了`、`不要`、`别安排`、`别推荐`、`别去`、`不爱吃`、`不爱`、`不吃`、`不去` 等（完整正则见 data-model §5.1；`千万不要去购物店` 与 `千万别去购物店` 产出一致）。
  - 正向前缀 `我特别喜欢`/`我非常喜欢`/`我很喜欢`/`我超爱`/`我喜欢`：文本含 `紧凑|适中|松散` 归 `pace`，否则触发词后目标归 `interests`。
  - 「我想去 X」等纯行程意图**不触发**显式捕获（上游画像 `refresh_candidates` 不受影响）。
- **清洗与三闸**：按首个子句分隔符 `[，,。！!？?；;\n]` 截成单目标短语（顿号/连接词多目标不自动拆分），循环去尾部语气词与标点、去开头「我的」或剥开头「我」（长度 >1 时），**统一剥目标开头「去」前缀**（清洗前后各剥一次），经 `clean_field_value` 去占位；目标须 `≤60` 字、非敏感、无 ≥11 位连续数字并过 `validate_memory_value`（非标准枚举如 `pace="慢"` 跳过）；`avoid` 另过 `_NON_TRAVEL_AVOID_TARGETS` 非旅行人称对象黑名单的**归一化包含判断**（`any(kw in item for kw in _NON_TRAVEL_AVOID_TARGETS)`，「我男朋友/我同事/我朋友/我室友」等均跳过，「受不了我室友」零产出）；`evidence` 为用户原话前 `≤60` 字且同样过敏感词与 ≥11 位连续数字闸（命中置 `""`）。
- **保序并集防覆盖**：列表字段与同字段已生效 `long_term_memories` 值做保序并集（旧值在前、新项去重追加）后整体过 `validate_memory_value`；`Candidate.kind="update"`，确认前不改记忆表，确认后旧偏好不丢失。`pace` 取会话内最后明确枚举值。
- **FIX-A 拒绝过滤与 upsert 对齐 `refresh_candidates`**：并集后的 `val` 在 upsert 前必须过 `_filter_rejected(user_id, f, val, conn=conn)`（返回 `None` 则跳过，候选 value 绝不带被拒项）；`UNIQUE(user_id, session_id, field)`；与已生效记忆相等跳过；`rejected` 同值不复活（`status`/`decided_at` 不变）；异值更新 `value`/`evidence`，非 `pending` 重置为 `pending` 并清空 `decided_at`，保留首次 `created_at`（重置后值绝不含被拒项）。

## K4. HTTP 接口契约与对话钩子（方案甲：`/api/memories*` 共 5 path key / 9 operation；相对当前 `origin/main` 仅 +1 path key / +2 operation，49→50 paths）

所有 **9 个操作**都 `Depends(require_user)`（未登录 **401** `detail` 可读）。主写限流 `_memory_limiter` 作用于原 5 个写操作（`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}`、`PUT /api/memories/{mid}`、`DELETE /api/memories`、`DELETE /api/memories/{mid}`），阈值 `MEMORY_RATE_USER_PER_MIN`（默认 60/分），超限 **429** 且零写库；方案甲 `POST /api/memories/auto-extract` 使用**独立限流器** `_auto_extract_setting_limiter`（阈值同为 `MEMORY_RATE_USER_PER_MIN`），与主写限流计数隔离互不占额；`reset_memory_limiter()` 同步并清空两个限流器。**3 个 GET** 不限流。

| 方法 + 路径 | 成功状态码与精确响应键 | 错误 |
|---|---|---|
| `GET /api/memories` | 200 `{"ok", "items"}` | 401 |
| `DELETE /api/memories` | 200 `{"ok", "cleared"}`（int ≥0，记忆条数；同时清理本人全部候选） | 401 / 429 |
| `GET /api/memories/candidates`（query `session_id` 可选） | 200 `{"ok", "items"}` | 401 / 400（session_id >100 字） |
| `POST /api/memories/candidates`（body `{session_id}`） | 200 `{"ok", "items"}` | 401 / 429 / 400 / 404（会话不存在或越权，detail「会话不存在」） |
| `POST /api/memories/candidates/{cid}`（body `{action, value?}`） | 200 `{"ok", "candidate", "memory"}` | 401 / 429 / 400 / 404（候选不存在或越权，detail「记录不存在」） |
| `PUT /api/memories/{mid}`（body `{value}`） | 200 `{"ok", "memory"}` | 401 / 429 / 400 / 404（记录不存在或越权） |
| `DELETE /api/memories/{mid}` | 200 `{"ok", "deleted": 1}`（同时清理该字段本人全部状态候选） | 401 / 429 / 404（记录不存在或越权） |
| `GET /api/memories/auto-extract`（方案甲） | 200 `{"ok": true, "enabled": bool}`（有效开关） | 401 |
| `POST /api/memories/auto-extract`（body `{"enabled": bool}`，方案甲） | 200 `{"ok": true, "enabled": bool}`（有效开关） | 401 / 429 / 400（非 JSON、非 dict、缺 `enabled` 或非 bool） |

- 两个 DELETE 的候选连带清理只发生在服务层同一事务内；POST `/auto-extract` 的独立限流在 401 之后、400 body 校验之前执行。
- 所有 POST/PUT（含 `POST /api/memories/auto-extract`）用 `request: Request` 手动 `await request.json()`（非 JSON/非 dict → **400**，不用 Pydantic Body 模型 → 业务参数错误不返回 422、不向 `components` 注入新 schema）。

### K4.1 对话后自动提取钩子契约（AUTO-1 + AUTO-3，`app/routers/chat.py`）

- 登录对话成功且 `uid` 非空后、`return result` 前：复用**同一次**自动提取限流判定 `should_auto_extract = config.MEMORY_AUTO_EXTRACT_ENABLED and await asyncio.to_thread(memory_svc.auto_extract_enabled, uid) and _auto_extract_limiter.allow(str(uid))`（任一异常置 False），全部放行后把两个刷新拆成**两个独立 `try/except Exception: pass`**，分别 `await asyncio.to_thread(memory_svc.refresh_candidates, {"id": uid}, sid)` 与 `await asyncio.to_thread(memory_svc.refresh_explicit_memory_intents, {"id": uid}, sid)`（画像刷新失败不影响显式意图刷新，工作线程执行不阻塞事件循环）。
- 匿名（`uid` 空）零触发零库写；用户/总开关关闭或自动提取限流超限时不提取；任一刷新异常被各自吞掉，对话仍正常返回。
- 钩子只写 `memory_candidates`（`pending`），不改 `long_term_memories`、记忆钩子不回写 `sessions.profile`、不写记忆/提取类 `events`、不打印原文日志、零额外 LLM；`reset_memory_auto_extract_limiter()` 同步 config 阈值并清空 `_auto_extract_limiter` 计数。
- `/api/chat` 响应恒为既有 **9 字段**，OpenAPI `/api/chat` 定义与 `components` 不变。
- `Candidate` 恰 11 键（`id, session_id, field, field_label, value, value_text, kind, evidence, status, created_at, decided_at`）；`Memory` 恰 9 键（`id, field, field_label, value, value_text, source_session_id, evidence, created_at, updated_at`）。列表接口 `items` 为对应实体列表。
- body/query 中的 `user_id` 字段一律忽略；所有 SQL 强制 `user_id=?`；越权与不存在统一 404 防探测。

## K5. 来源追溯与隐私边界契约

- `evidence` 长度恒 ≤60 字符，从该用户会话中 `role=="user"` 且含目标值的消息按原顺序截取；找不到为 `""`。`Candidate` 带 `session_id`/`created_at`，`Memory` 带 `source_session_id`/`created_at`/`updated_at`。
- **证据片段敏感闸（`find_evidence_snippet`，`LONG_DIGIT_RUN_LEN = 11`）**：截取前若回看起点 `start = max(0, pos - 10)` 落在连续数字串内部，则向前扩展到该完整数字串开头；截取后若命中 `is_sensitive(snippet)` **或**含连续 11 位及以上数字（`_LONG_DIGIT_RUN_RE = re.compile(rf"\d{{{LONG_DIGIT_RUN_LEN},}}")`）→ 返回 `""` 不落库（候选与确认记忆的 `evidence` 均为 `""`，`value`/`evidence` 不残留 11+ 数字串）。阈值取 11 位以避免误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`；长度 ≤60、用户角色限定、消息顺序不变。
- 记忆、候选与开关操作（含对话后自动提取钩子与显式意图捕获）：不额外写 `events` 表（`events` 里仅有对话链路既有的 `session_start`/`message_sent`）、不打印记忆/证据原文到日志、记忆逻辑不回写 `sessions.profile`、不改 `users`/`evidence_records`/`source_feedback`/`cities`/`attractions`。
- 记忆提取/显式意图零 LLM 调用：`long_term_memory.py` 与 `memories.py` 不 import LLM 客户端、不调用 `chat`/`json_chat`；`chat.py` 后置钩子只调用上述本地函数，相对原对话流程**零额外 LLM 调用**。

## K6. 前端纯函数与 `me.html` 挂载契约

- `web/src/memory-panel.js`（ESM）导出 **6 个纯函数**：`escapeHtml`、`memoryFieldLabel`、`formatProvenance`、`renderMemoryItem`、`renderCandidateItem`、`parseMemoryInputValue`；浏览器环境自动挂载 DOM（`typeof document !== "undefined"` 守卫），Node 直接 import 不报错、不发 fetch。
- 只维护 `web/` 一套：`app/templates/me.html` 与 `app/static/`（含 `app/static/memory-panel.*`）相对 `origin/main` **零改动**。纯函数输入任意含 `<script>`/`<img onerror>`/引号的字符串，渲染输出 HTML 已转义无裸标签注入；`data-mem-id`/`data-cand-id` 属性值经 `escapeHtml`。
- `parseMemoryInputValue(field, text)`：列表字段（`interests`/`avoid`）按正则 `[,，、]` 切分、trim、去空项（保留顺序，去重由后端最终保证）返回 list；标量字段返回 `String(text ?? '').trim()`。
- `renderCandidateItem` 在 `item.kind==='update'` 时含「更新偏好」；`renderMemoryItem`/`renderCandidateItem` 分别含 `data-mem-edit`/`data-mem-del` 与 `data-cand-act="confirm"`/`"reject"` 属性及对应 id 属性。
- **方案甲纯查看/编辑面板（AUTO-2 + FIX-B 方案 2）`web/me.html`**：包含 `data-pane="longterm"` 的 `.me-tab`、`id="pane-longterm"` 的 `class="pane hidden"` section、`id="ltm-candidates"`、`id="ltm-list"`、`id="ltm-btn-clear-all"`、`id="ltm-msg"`、`id="ltm-btn-refresh"`，以及新增 checkbox `id="ltm-auto-extract"`（label 文案「对话后自动整理长期记忆候选」）与**常驻明确提示**「对话后系统会自动整理偏好候选（默认开启，可在下方关闭）；候选不会自动生效，只有你点确认或编辑确认后才会记入长期记忆。」；**删除且不得再含** `id="ltm-session-input"` 与 `id="ltm-btn-extract"`；保留 `/src/memory-panel.css` 与 `/src/memory-panel.js` 引用且 script 标签在 `me.js` 之后。**不采用默认关闭**。
- **面板行为**：切到长期记忆页签（及点刷新、面板初始可见）自动调 `GET /api/memories`、`GET /api/memories/candidates`、`GET /api/memories/auto-extract`；切换 checkbox 发 `POST /api/memories/auto-extract` body `{enabled}`，**POST 失败回滚 checkbox 勾选态**并提示（401 提示「请先登录」），成功后按响应 `enabled` 同步。面板不再手动调 `POST /api/memories/candidates` 按会话提取；候选确认/拒绝与记忆编辑/删除/清空仍按 K4 契约调用。
- **开关读取失败非静默（FIX-B 前端非阻塞项）**：`loadAutoExtract` 的 `GET /api/memories/auto-extract` 失败（非 401）置 `autoToggle.disabled = true` 置灰并在 `#ltm-msg` 提示「自动提取开关读取失败，请刷新重试」，置 `autoLoadFailed = true` 防止并行 `refreshAll` 抢先清空该提示；恢复成功后解除 `disabled = false`、清除 `autoLoadFailed`，并**仅当 `#ltm-msg` 当前文本仍等于该失败提示时**清空它，不覆盖其它操作提示；401 走 `handleError(err)` 且不置 `autoLoadFailed`。
- **不改**：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`web/src/app.js`、`app/static/app.js`、两份 `chat.html`、`web/src/style.css`；`web/*.html` 集合恰为原 7 个入口文件名（无第 8 入口）；`web/src/style.css` 与 `assets/` 不变。

## K7. 离线、OpenAPI baseline 与回归契约

- `tests/baseline/openapi-baseline.json` **方案甲本分支相对当前 `origin/main`（`8bbb9b4`，含 PR #5，49 paths）**纯 additive 新增 **1 个 path key `/api/memories/auto-extract`（get+post 共 2 个 operation）**，baseline numstat **`+80 / -0`**，**49→50 paths**；`removed_paths == []`，其余 **49** 个既有 path（含 `/api/chat`）与 `components` 与 `origin/main` 完全相等，`/api/memories*` 合计 **5 path key / 9 operation**（实测 `DEEP_COMPARE_PASS=True`）。PR #5 合并时点历史口径为相对未含 010 的 main（45 paths）+4 path / 7 operation（45→49，P20 时点相对 PR #3 基线其余 44 path 全等）。原 OpenAPI 契约测试、前端契约测试、005/007/008/009 测试与新增 `test_memory_auto_extract.py`（两轮补漏终版 **44 tests**，含 R1 三条复活路径 + 跨会话 pending 全链路/部分重叠裁剪/旧库脏 pending 读守卫/编辑确认严格相等守卫、R2 降噪参数化、非阻塞后端测试）全部通过；既有测试断言未削弱（`test_memory_frontend.py` 按方案甲面板与 FIX-B 常驻提示契约同步节点断言）。契约四文件口径以实际复跑为准（原 39 passed 为 FIX-A/B 前时点，本分支终版定向 4 文件 179 passed / 2 warnings、全量 2027 passed）。
- 默认测试 100% 离线（`tmp_db` 临时库 + TestClient + `dependency_overrides` 注入 `current_user_optional` 或真实签名 cookie，假数据会话经 `save_session` 存临时库）；零真实网络、零真实 Key、零真实 LLM；运行前后 `data/wtt.db` 不存在（若本地有开发库则前后字节 SHA256 完全一致并在证据中说明）。
