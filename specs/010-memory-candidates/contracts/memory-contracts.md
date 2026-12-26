# Contracts K1–K7: 长期记忆候选与确认机制

> 冻结于 `/speckit.plan`（2026-12-26）。字段级约束与状态机权威定义见 [data-model.md](../data-model.md)。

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

- 表：`memory_candidates`（`UNIQUE(user_id, session_id, field)`，状态 `pending`/`accepted`/`rejected`）与 `long_term_memories`（`UNIQUE(user_id, field)`）；两表 DDL 与列约束严格按 data-model §2（`evidence` ≤60 字）。登录用户存储，匿名不可用。
- `refresh_candidates(user, session_id, *, now=None)`：
  - 用公开 `load_session_for_actor(session_id, user)` 加载会话；不存在/不属于该用户 → 抛 `NotFoundError`（API 404 模糊文案）；`session_id` 非法或 `user` 非法 → `ValueError`（API 400）。
  - 候选值 == 当前生效记忆值 → 跳过不生成；既有 `rejected` 候选记录值 == 新值 → 跳过（同值不复活）；异值 → 更新/新建 `pending` 行（保留首次 `created_at`，非 pending 重置为 pending 并清空 `decided_at`）；不修改 `long_term_memories` 与 `sessions.profile`。
- `act_on_candidate(user_id, candidate_id, action, *, value=_UNSET, now=None)`：
  - `action="confirm"`：写入或更新 `long_term_memories`（有编辑 `value` 用编辑值校验后写入；无 `value` 用候选原值；显式传 `value=None` 视为非法抛 `ValueError`）；候选置 `accepted`；重复对同一已 accepted 候选确认同值 → 不新增记忆行、不改记忆 `updated_at`（幂等）；返回 `{"candidate":..., "memory":...}`。
  - `action="reject"`：候选置 `rejected`，**不修改记忆表**（若已有旧记忆则保留旧记忆）；返回 `{"candidate":..., "memory":None}`；同会话再调 `refresh_candidates` 不再返回该同值候选（`list_candidates` 只返回 pending）。
- `update_memory`：先 `validate_memory_value` 再写库；值不变不改 `updated_at`；保留 `source_session_id`/`evidence`/`created_at`。
- `delete_memory`：在同一事务内先按 `id=? AND user_id=?` 读 `field`，硬删该用户行（不留内容原文），再删 `memory_candidates WHERE user_id=? AND field=?`（清理该字段本人全部 `pending`/`accepted`/`rejected` 候选，其他字段与其他用户候选不动）；成功 True、不存在/越权 False（router 转 404，且不改动任何候选）。
- `clear_memories`：在同一事务内先删本人全部 `long_term_memories` 得 `cleared`，再删 `memory_candidates WHERE user_id=?`（清理本人全部状态候选）；返回记忆删除条数 int（重复清空返回 0，返回记忆条数而非候选条数）。两表无级联外键，连带清理由服务层事务保证。

## K4. HTTP 接口契约（OpenAPI baseline 相对当前 main 仅 +4 path key / 7 operation，45→49 paths）

所有 7 个操作都 `Depends(require_user)`（未登录 **401** `detail` 可读）。写限流作用于 5 个写操作（`POST /api/memories/candidates`、`POST /api/memories/candidates/{cid}`、`PUT /api/memories/{mid}`、`DELETE /api/memories`、`DELETE /api/memories/{mid}`），阈值 `MEMORY_RATE_USER_PER_MIN`（默认 60/分），超限 **429** 且零写库；2 个 GET 不限流。

| 方法 + 路径 | 成功状态码与精确响应键 | 错误 |
|---|---|---|
| `GET /api/memories` | 200 `{"ok", "items"}` | 401 |
| `DELETE /api/memories` | 200 `{"ok", "cleared"}`（int ≥0，记忆条数；同时清理本人全部候选） | 401 / 429 |
| `GET /api/memories/candidates`（query `session_id` 可选） | 200 `{"ok", "items"}` | 401 / 400（session_id >100 字） |
| `POST /api/memories/candidates`（body `{session_id}`） | 200 `{"ok", "items"}` | 401 / 429 / 400 / 404（会话不存在或越权，detail「会话不存在」） |
| `POST /api/memories/candidates/{cid}`（body `{action, value?}`） | 200 `{"ok", "candidate", "memory"}` | 401 / 429 / 400 / 404（候选不存在或越权，detail「记录不存在」） |
| `PUT /api/memories/{mid}`（body `{value}`） | 200 `{"ok", "memory"}` | 401 / 429 / 400 / 404（记录不存在或越权） |
| `DELETE /api/memories/{mid}` | 200 `{"ok", "deleted": 1}`（同时清理该字段本人全部状态候选） | 401 / 429 / 404（记录不存在或越权） |

- 两个 DELETE 的候选连带清理只发生在服务层同一事务内，**HTTP 响应键集合与 OpenAPI baseline 均不变**。

- 所有 POST/PUT 用 `request: Request` 手动 `await request.json()`（非 JSON/非 dict → **400**，不用 Pydantic Body 模型 → 不返回 422、不向 `components` 注入 schema）。
- `Candidate` 恰 11 键（`id, session_id, field, field_label, value, value_text, kind, evidence, status, created_at, decided_at`）；`Memory` 恰 9 键（`id, field, field_label, value, value_text, source_session_id, evidence, created_at, updated_at`）。列表接口 `items` 为对应实体列表。
- body/query 中的 `user_id` 字段一律忽略；所有 SQL 强制 `user_id=?`；越权与不存在统一 404 防探测。

## K5. 来源追溯与隐私边界契约

- `evidence` 长度恒 ≤60 字符，从该用户会话中 `role=="user"` 且含目标值的消息按原顺序截取；找不到为 `""`。`Candidate` 带 `session_id`/`created_at`，`Memory` 带 `source_session_id`/`created_at`/`updated_at`。
- **证据片段敏感闸（`find_evidence_snippet`，`LONG_DIGIT_RUN_LEN = 11`）**：截取前若回看起点 `start = max(0, pos - 10)` 落在连续数字串内部，则向前扩展到该完整数字串开头；截取后若命中 `is_sensitive(snippet)` **或**含连续 11 位及以上数字（`_LONG_DIGIT_RUN_RE = re.compile(rf"\d{{{LONG_DIGIT_RUN_LEN},}}")`）→ 返回 `""` 不落库（候选与确认记忆的 `evidence` 均为 `""`，`value`/`evidence` 不残留 11+ 数字串）。阈值取 11 位以避免误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`；长度 ≤60、用户角色限定、消息顺序不变。
- 记忆与候选操作：不写 `events` 表、不打印记忆/证据原文到日志、不回写 `sessions.profile`、不改 `users`/`evidence_records`/`source_feedback`/`cities`/`attractions`。
- 零 LLM 调用（模块与路由不 import LLM 客户端、不调用 `chat`/`json_chat`）。

## K6. 前端纯函数与 `me.html` 挂载契约

- `web/src/memory-panel.js`（ESM）导出 **6 个纯函数**：`escapeHtml`、`memoryFieldLabel`、`formatProvenance`、`renderMemoryItem`、`renderCandidateItem`、`parseMemoryInputValue`；浏览器环境自动挂载 DOM（`typeof document !== "undefined"` 守卫），Node 直接 import 不报错、不发 fetch。
- `app/static/memory-panel.js`（普通 IIFE 脚本）实现同名 6 函数与相同逻辑；纯函数输入任意含 `<script>`/`<img onerror>`/引号的字符串，渲染输出 HTML 已转义无裸标签注入；`data-mem-id`/`data-cand-id` 属性值经 `escapeHtml`。
- `parseMemoryInputValue(field, text)`：列表字段（`interests`/`avoid`）按正则 `[,，、]` 切分、trim、去空项（保留顺序，去重由后端最终保证）返回 list；标量字段返回 `String(text ?? '').trim()`。
- `renderCandidateItem` 在 `item.kind==='update'` 时含「更新偏好」；`renderMemoryItem`/`renderCandidateItem` 分别含 `data-mem-edit`/`data-mem-del` 与 `data-cand-act="confirm"`/`"reject"` 属性及对应 id 属性。
- `web/me.html` 与 `app/templates/me.html` 各包含：`data-pane="longterm"` 的 `.me-tab` 按钮、`id="pane-longterm"` 的 `class="pane hidden"` section、`id="ltm-candidates"`、`id="ltm-list"`、`id="ltm-session-input"`、`id="ltm-btn-extract"`、`id="ltm-btn-clear-all"`、`id="ltm-msg"` 节点，以及 `memory-panel.css` 与 `memory-panel.js` 引用（Vite `/src/memory-panel...`；模板 `/static/memory-panel...?v={{ ASSET_V }}`）；script 标签在 `me.js` 之后。
- **不改**：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`web/src/app.js`、`app/static/app.js`、两份 `chat.html`、`web/src/style.css`；`web/*.html` 集合恰为原 7 个入口文件名（无第 8 入口）；`web/src/style.css` 与 `assets/` 不变。

## K7. 离线、OpenAPI baseline 与回归契约

- `tests/baseline/openapi-baseline.json` 相对当前 main `origin/main` 纯 additive 新增 **4 个 path key / 7 个 HTTP 方法（7 operation）**（`/api/memories` get+delete、`/api/memories/candidates` get+post、`/api/memories/candidates/{cid}` post、`/api/memories/{mid}` put+delete），**45→49 paths**（010 前 45 = P01 44 + PR #6 `/api/agents/test`）；`removed_paths == []`，其余 **45** 个既有 path 与 `components` 与 `origin/main` 完全相等（P20 时点相对 PR #3 合并基线：其余 **44** 个既有 path 与 `components` 全等，`DEEP_COMPARE_PASS=True`）。原 OpenAPI 契约测试、前端契约测试、005 会话清单/纠正测试（`test_session_profile*.py` 或含 corrections 的测试文件）、007/008/009 全部测试原样通过（不改任何既有测试文件断言）。
- 默认测试 100% 离线（`tmp_db` 临时库 + TestClient + `dependency_overrides` 注入 `current_user_optional` 或真实签名 cookie，假数据会话经 `save_session` 存临时库）；零真实网络、零真实 Key、零真实 LLM；运行前后 `data/wtt.db` 不存在（若本地有开发库则前后字节 SHA256 完全一致并在证据中说明）。
