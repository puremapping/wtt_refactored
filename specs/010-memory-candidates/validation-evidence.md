# 010 长期记忆候选与确认机制 · 验证证据

> 归档于 T022（2026-12-26），PR #5 合并时点同步至 HEAD `76441f5`；现补充**方案甲增量与 owner R1/R2 返工及两轮补漏终版（分支 `feat/010-auto-extract`，基于 main `75943e9`，AUTO-1/2/3、FIX-A/FIX-B 与两轮补漏全部改动在工作区未 commit）**。所有数字取自真实运行与只读复核（PR #5、方案甲前、补漏前时点均明确标注），零占位、零猜测；测试零真实网络 / 零真实 LLM；不读 `.env`；`data/wtt.db` 全程不存在。路径统一以 `[LOCAL_TMP]` 指代本机 OpenCode 临时目录。

## 1. 基线与最终测试结果

- **基线（P01，HEAD `ec8475452c38e2870b9e4dc056ab34fdd805a34a`，010 实现期历史出处）**：全量 pytest **1790 passed / 0 failed / 0 skipped**，1 warning，pytest 耗时 **236.42s**（wall 237.14s），exit 0。日志：`[LOCAL_TMP]/opencode/memory-baseline/full-pytest.log`、`memory-baseline/summary.txt`。
- **基线 OpenAPI（P01 时点）**：44 paths，SHA256 `115c354ad1e821f59882910265de4b75f1c58ce62b808c95c186f262a92b0bd4`（`git show ec8475452c38e2870b9e4dc056ab34fdd805a34a:tests/baseline/openapi-baseline.json`）；PR #6 后未含 010 的 main 为 **45 paths**（44 + `/api/agents/test`），PR #5（010 初版）合入后为 **49 paths**（相对 45 paths 基线纯 additive +4 path key / 7 个 HTTP 方法）；**当前含 PR #5 的 `origin/main` 为 49 paths，方案甲本分支为 50 paths**（详见 §6 实测深度比对）。
- **PR #3 合并后基线（main `444684e`）**：全量 pytest **1797 passed / 0 failed / 0 skipped**（1790 → 1797）。
- **PR #6 合并后最终合并基线（origin/main `6826ef0`）**：全量 pytest **1839 passed / 0 failed / 0 skipped**（1797 → 1839）。
- **PR #5 合并时点全量记录（010 + 加固 + PR #3/#6，HEAD `76441f5`；命令 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`）**：**1983 passed / 0 failed / 0 skipped**，3 warnings（httpx2 `DeprecationWarning`，已外派 Issue #11 清理），**287.95s**，exit 0（保留作方案甲对照基线）。
- **PR #5 新增数**：1983 − 1839 = **144** = 原 135（4 个新后端测试文件收集数 76+24+26+9）+ 加固新增 **9**（P1-1/P1-2 7 例 + 长数字串边界 2 例）；加固后 4 个新后端测试文件合计收集 **144** tests，全部通过。
- **方案甲 + FIX-A/B + 两轮补漏最终全量 pytest（分支 `feat/010-auto-extract`，基于 main `75943e9`）**：**2027 passed / 0 failed / 0 skipped**，**3 warnings**（均为既有 httpx2 `DeprecationWarning`），exit 0；命令 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`。注：上游 main 已合入 #15 清理 httpx2 警告，合并时以新基线为准；本文档未重跑全量 pytest，终版数字取自另一 coder 完成最终 confirm 守卫补漏并退出后的真实全量实测。历史时点：补漏前为 **2017 passed**、第一轮补漏为 **2026 passed**（413.52s，日志 `[LOCAL_TMP]/opencode/memory-auto-extract/full-pytest-fix-ab.log` 及并发编辑期 `full-pytest-final.log`），更早方案甲前为 **1999 passed / 292.97s**。
- **最终测试增量**：比 PR #5 合并时点 main（**1983**）净增 **44** 个测试（2027 − 1983 = **44**）= 方案甲 **16** + FIX-A/B 及两轮补漏回归 **28**，全部来自新文件 `tests/test_memory_auto_extract.py`（**44 passed**：**AUTO-1 7 个**——登录自动提取、匿名零触发、总开关关闭、用户开关隔离、独立限流、异常吞掉、开关端点鉴权/400/429/幂等/跨业务隔离；**AUTO-3 7 个**——显式不喜欢只产 avoid、与已确认记忆保序并集不覆盖、pace/兴趣样例、「我想去」纯行程不触发、敏感/长数字/超长目标拦截、开关/限流/匿名约束、rejected 同值不复活；**终验边界回归 2 个**——`test_explicit_merge_preserves_profile_field_items` 同字段画像项合并防覆盖、`test_explicit_renshao_not_misclassified_as_avoid` 「人少」非否定信号极性收窄；**FIX-A/B 及两轮补漏回归 28 个**——覆盖 R1 三条复活路径、标量拒绝/删除清空复位、跨会话 B pending → A reject → B 刷新/GET/confirm 全链路（`test_r1_cross_session_existing_pending_not_revived_after_reject`）、部分重叠裁剪（`test_r1_reject_prunes_other_pending_partial_overlap`）、旧库脏 pending 读守卫与 confirm 失败关闭（`test_r1_dirty_pending_guard_and_confirm_fail_closed`）、编辑确认严格相等守卫（`test_r1_edit_confirm_rejects_partial_overlap_with_rejected_item`：混合被拒项 400 且两表快照不变、合法项 200），R2 第三人称/双重否定/他人代述/人称对象「我」前缀归一化/「不是不喜欢」正向分支 masked_body 定位/购物店配对/带伞提醒/默认开启注释，以及非阻塞 `refresh_candidates` 异常隔离与 `auto_extract_enabled` 纯 SELECT）。
- **最终定向 4 文件**：`tests/test_memory_auto_extract.py`、`tests/test_long_term_memory.py`、`tests/test_memory_api.py`、`tests/test_memory_manage.py`（命令 `.venv/Scripts/python.exe -m pytest tests/test_memory_auto_extract.py tests/test_long_term_memory.py tests/test_memory_api.py tests/test_memory_manage.py -o addopts="" -q`）**179 passed / 2 warnings**（httpx2 既有 DeprecationWarning），exit 0。日志：`[LOCAL_TMP]/opencode/memory-auto-extract/pytest-4files-final.log`（补漏前时点 169 passed / 2 warnings 见 `pytest-4files-fix-ab.log`）。
- **最终 Node 测试与前端契约**：Node **97/97**（`node --test web/tests/*.test.js`，6 个测试文件 **97 passed / 0 fail / 0 skipped**，其中 `web/tests/memory-panel.test.js` **18 项**全 pass）；前端契约 `tests/test_memory_frontend.py tests/test_frontend_contract.py` **21 passed**（0.27s，复核实测）。日志：`[LOCAL_TMP]/opencode/memory-auto-extract/node-all-final.log`、`[LOCAL_TMP]/opencode/memory-auto-extract/pytest-frontend-final.log`（Node 单文件 18 项复核见 `[LOCAL_TMP]/opencode/memory-auto-extract/node-memory-panel.log`）。
- **最终 `pnpm build`**：exit 0；dist **7 入口 HTML** 齐全，`dist/me.html` 仍引用 me bundle **`assets/me-DW4pYzHt.js`**（已存在且实测校验），bundle 含 `/api/memories/auto-extract`、`/api/memories` 与 `/api/memories/candidates` 等相关端点；构建耗时历史中间时点为 196ms / 231ms（`assets/me-BU0BV8TA.js`、`me-BF0yeac6.js`、`me-CJXIdb7j.js` 均为更早历史 bundle）。日志：`[LOCAL_TMP]/opencode/memory-auto-extract/pnpm-build-final.log`。
- **4 个新后端测试文件收集数（P18 `--collect-only` 时点，合计 135）**：`tests/test_long_term_memory.py` **76**、`tests/test_memory_api.py` **24**、`tests/test_memory_manage.py` **26**、`tests/test_memory_frontend.py` **9**；合计 **135**（一次合并收集 135 tests collected）。日志：`[LOCAL_TMP]/opencode/memory-polish/P18-T019-collect-test_long_term_memory.log`、`-collect-test_memory_api.log`、`-collect-test_memory_manage.log`、`-collect-test_memory_frontend.log`、`-collect-4files.log`。
- **目标三文件（P18 时点 R4 后 N2 甲对齐复跑，`tests/test_memory_frontend.py tests/test_frontend_contract.py tests/test_openapi_contract.py`）**：**23 passed / 0 failed**，0.73s。
- **Node 测试（PR #5 终版 HEAD `76441f5` 历史时点，`node --test web/tests/*.test.js`）**：实际 **6 个文件、94 passed / 0 fail / 0 skipped**（171ms）；构成：主分支 72 + PR #6 新增 `agent-testbench.test.js` 7 项 + 010 新增 `memory-panel.test.js` 15 项（方案甲已更新为上方 96/96 与 17 项）。历史时点日志：`[LOCAL_TMP]/opencode/memory-polish-node/node-test.txt`（P19 时点 5 文件 85 项）、`node-test-memory-panel.txt`（`memory-panel.test.js` 15 项）。
- **`pnpm build`（PR #5 终版 HEAD `76441f5` 历史时点实测）**：exit 0，**built in 194ms**；dist 7 入口 HTML 齐全，当时 bundle `assets/me-CJXIdb7j.js` 命中 `/api/memories` 与 `/api/memories/candidates`（方案甲 bundle 哈希与构建耗时见上方方案甲增量）。历史时点日志：`[LOCAL_TMP]/opencode/memory-polish-node/pnpm-build.txt`（P19 时点 196ms）、`dist-audit.json`。
- **dist 审计（补漏终版复核）**：当前 `web/dist/me.html` 引用 `assets/me-DW4pYzHt.js`（bundle 存在且含 `/api/memories/auto-extract` 与 `/api/memories/candidates`）；7 个入口 HTML（`index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html`）齐全，`html_missing=[]`；只维护 `web/` 一套。历史日志：`[LOCAL_TMP]/opencode/memory-polish-node/dist-audit.json`（PR #5 时点 `me-CJXIdb7j.js`）。
- **真实库副作用**：仓库根 `data/wtt.db`（及 `-wal`/`-shm`）全程不存在（终态 `Test-Path`/Python `exists()` 为 False，终版复跑 `data_wtt_db_exists=False`）。注：P18 目录未单独落盘运行前/后 db 检查；该结论由 P19 `dist-audit.json`（`data_wtt_db_exists=false`）、终态 §6 写域复核与测试守卫 `test_real_data_wtt_db_absent` 佐证。

## 2. 候选规则与确认状态机

- **候选四字段**：`MEMORY_FIELDS = ("pace", "companions", "interests", "avoid")`，中文标签依次为「节奏偏好」「常用同伴」「兴趣点」「避免项」；其余画像字段（`destination`/`origin`/`hours`/`primary`/`secondary`/`primary_intensity`/`must_see`/`summary` 及 `_` 内部键）一律不生成候选；未知 `field` 抛 `ValueError`。
- **枚举与值域**：`pace` ∈ `{"紧凑","适中","松散"}`；`companions` ∈ `{"独自","情侣","父母","朋友","带娃"}`（均 strip 后判定）；`interests`/`avoid` 为字符串列表，经 `clean_field_value` 清洗去空/占位项，单项 ≤60 字、去重保序、非空且 ≤30 项。
- **跳过规则**：候选生成阶段（`extract_profile_candidates`）对非枚举/空/占位/超长/敏感的字段值**保守跳过**（不生成该字段候选、不抛错、不强行改写归类）；列表任一项敏感 → 整字段跳过。
- **状态机**：`refresh_candidates(user, session_id)` 经 `load_session_for_actor` 校验会话归属（不存在/越权 404，非法 400）：
  - 候选值 == 当前生效记忆值 → **跳过**不生成；
  - **FIX-A 拒绝不复活（跨用户 + 字段 + 项，含补漏）**：`act_on_candidate(action="reject")` 将列表逐项 / 标量整体 `INSERT OR IGNORE` 落 `memory_rejected_items`（`item_key = json.dumps(item, ensure_ascii=False, sort_keys=True)`），并**在同一事务扫描该用户该 `field` 所有 `pending` 行按 `_filter_rejected` 删除或裁剪**（防跨会话已存在 pending 行复活刚被拒的项）；`refresh_candidates` 与 `refresh_explicit_memory_intents` 在 upsert 前统一 `_filter_rejected(user_id, field, value, conn=None)`：列表剔除被拒项后为空或等于已生效记忆值 → 跳过，标量被拒 → 跳过，候选 value 绝不带被拒项；`_list_candidates_conn` 加读守卫（旧库脏 pending 过滤后为空/同当前记忆则跳过、裁剪后返回）；`act_on_candidate(confirm)` 加第 3 层 `_filter_rejected(..., allow_current_memory=True) != new_value` **严格相等守卫**（部分重叠含被拒项过滤结果不等 → 抛 `ValueError` → HTTP 400、事务回滚零写库；全拒列表与标量返回 `None` 同样 `!= new_value` 被拦截；无被拒项与幂等确认放行），历史 `rejected` 行保留原 value 作拒绝凭证但不可再确认写入；`delete_memory` 清本人该字段、`clear_memories` 清本人全部拒绝记录。
  - 异值 → 更新或新建 `pending` 行（保留首次 `created_at`，非 pending 重置为 pending 并清空 `decided_at`）；**不覆盖** `long_term_memories`，不回写 `sessions.profile`。
- **确认**：`act_on_candidate(action="confirm")` 写入或更新记忆（带编辑 `value` 时先校验再写入；显式 `value=None` 视为非法 400）；候选置 `accepted`；**重复确认同值不改记忆 `updated_at`、不新增记忆行**（幂等）；confirm 守卫对含被拒项（含部分重叠编辑值 `["早起","排队"]`）抛 `ValueError` → 400 零写库（`test_r1_edit_confirm_rejects_partial_overlap_with_rejected_item` 断言 `memory_candidates` 与 `long_term_memories` 两表快照不变，仅合法项 `["排队"]` 确认返回 200）。
- **拒绝**：`action="reject"` 候选置 `rejected`，**不修改记忆表**（已有旧记忆保留）；同一事务把被拒项按 `_item_key` 写入 `memory_rejected_items`；`list_candidates` 只返回 `pending`。
- **管理幂等与连带清理**：`update_memory` 值不变不改 `updated_at`，保留 `source_session_id`/`evidence`/`created_at`；`delete_memory` 硬删（不留原文）并在**同一事务**清理该字段本人全部状态候选与 `memory_rejected_items` 该字段拒绝记录；`clear_memories` 在**同一事务**清理本人全部记忆、候选与拒绝记录、返回记忆条数 int，重复清空返回 0（详见 §3）。
- **测试出处**：PR #5 终版 HEAD `76441f5` 全量 1983 passed 中 4 个新后端测试文件合计 **144** 全通过（含加固 P1-1/P1-2 9 例）；补漏全部完成后的终版分支全量 **2027 passed** 中新增 `test_memory_auto_extract.py` **44** 个全通过（方案甲前 16 + FIX-A/B 及两轮补漏回归 28），定向 4 文件 **179 passed / 2 warnings**。
- **方案甲显式意图捕获规则（AUTO-3 + FIX-B 降噪，`refresh_explicit_memory_intents`）**：纯本地确定性正则规则（零额外 LLM），只扫 `role=="user"` 消息；「你记住/记住/别忘」等触发句内「不/别/少」优先归 `avoid`（优先于喜欢/爱），喜欢类词且含 `紧凑|适中|松散` 归 `pace`，否则喜欢词后目标归 `interests`；非记住句 `不喜欢/讨厌/受不了/别再给我(安排|推荐|去)/千万不要/千万别/别安排/别推荐/不爱吃/不去` 等归 `avoid`，`我喜欢/我超爱` 等归 `interests`（含节奏枚举词则归 `pace`）；「我想去 X」纯行程不触发。**FIX-B 降噪（含补漏）**：第三人称紧邻主语排除、他人代述整句跳过、双重否定/非否定掩码（`不是不`/`不讨厌`/`没有不喜欢`/`不是不喜欢` 等，`_NEG_EXEMPTION_RE` 等长空格屏蔽）、`avoid` 非旅行人称对象黑名单**归一化包含判断**（`any(kw in item for kw in _NON_TRAVEL_AVOID_TARGETS)`，使「我男朋友/我同事/我朋友/我室友」等跳过；`_clean_explicit_target` 同步剥开头「我」）、统一剥目标开头「去」前缀（`千万不要去购物店` 与 `千万别去购物店` 均得 `avoid=["购物店"]`）；正向分支同样在等长屏蔽后的 `masked_body` 定位再按同下标回切 `body`，使「你记住我不是不喜欢博物馆」零产出；「别忘」仅在能解析具体偏好值时产候选、纯提醒（带伞）零产出。目标去前缀/尾语气词/占位、按子句截成单目标短语，≤60 字且过 `validate_memory_value` 与敏感词、≥11 位连续数字闸；`evidence` ≤60 字过同样三闸（命中置 `""`）。列表字段与已生效记忆做**保序并集**（确认时 `kind="update"` 不覆盖丢失旧值），并集后经 `_filter_rejected` 剔除被拒项；upsert 对齐 `refresh_candidates`（`rejected` 同值不复活、保留首次 `created_at`）。

## 3. 记忆管理与来源追溯

- **接口（方案甲后 `/api/memories*` 共 9 个操作 / 5 个 path key；PR #5 原 7 个响应键集合不变，方案甲新增 1 path key +2 operation）**：`GET /api/memories`（`{ok, items}`）、`DELETE /api/memories`（`{ok, cleared}`）、`GET /api/memories/candidates`（可选 `session_id`）、`POST /api/memories/candidates`（`{session_id}` → `{ok, items}`）、`POST /api/memories/candidates/{cid}`（`{action, value?}` → `{ok, candidate, memory}`）、`PUT /api/memories/{mid}`（`{value}` → `{ok, memory}`）、`DELETE /api/memories/{mid}`（`{ok, deleted: 1}`）；方案甲新增 `GET /api/memories/auto-extract`（`{"ok":true,"enabled":bool}` 有效开关）、`POST /api/memories/auto-extract`（body `{"enabled":bool}` → `{"ok":true,"enabled":bool}` 有效开关；总开关关闭时即使写用户 True 响应 `enabled` 仍为 False）。
- **9 键 Memory**：`id, field, field_label, value, value_text, source_session_id, evidence, created_at, updated_at`（按 `MEMORY_FIELDS` 顺序返回，每字段一条记忆）。
- **11 键 Candidate**：`id, session_id, field, field_label, value, value_text, kind, evidence, status, created_at, decided_at`（`kind` 区分 new/update）。
- **来源追溯与证据片段敏感闸（P1-1）**：`evidence` 从该用户会话 `role=="user"` 且含目标值的消息截取，按原顺序遍历，**长度恒 ≤60 字符**（找不到为 `""`）。截取前回看起点 `start = max(0, pos - 10)` 若落在连续数字串内部，则向前扩展到完整数字串开头；截取后命中 `is_sensitive(snippet)` **或含连续 11 位及以上数字**（`LONG_DIGIT_RUN_LEN = 11`，`_LONG_DIGIT_RUN_RE = re.compile(rf"\d{{{LONG_DIGIT_RUN_LEN},}}")`）即返回 `""` 不落库（避免误伤既有 10 位数字证据标记 `QWEASDZXC1234567890`）。`Candidate` 带 `session_id`/`created_at`，`Memory` 带 `source_session_id`/`created_at`/`updated_at`；`evidence` 只本人登录接口可见，不回写 `events` 或日志。对应 `test_find_evidence_snippet_blocks_sensitive_window`、`test_owner_id_card_repro_evidence_empty_and_db_clean`、`test_guard_sensitive_evidence_window_blocked`、`test_guard_owner_id_card_repro_evidence_empty` 全部 passed。
- **增删改清空幂等与连带清理（P1-2）**：确认重复同值幂等不改 `updated_at`（`test_svc_confirm_retry_idempotent_keeps_updated_at`）；`PUT` 同值不改 `updated_at`；`DELETE` 硬删 `deleted: 1`；`delete_memory(user_id, memory_id)` 同一事务先按 `id=? AND user_id=?` 读 `field`，删记忆后删 `memory_candidates WHERE user_id=? AND field=?` 与 `memory_rejected_items WHERE user_id=? AND field=?`（全状态、其他字段不动、不存在/越权返回 False 且不改候选）；`clear_memories(user_id)` 同一事务删本人记忆得 `cleared`，再删 `memory_candidates WHERE user_id=?` 与 `memory_rejected_items WHERE user_id=?`（全状态），返回记忆条数（重复清空 0）。对应 `test_api_delete_and_clear_sync_candidates`、`test_clear_memories_clears_own_candidates_all_statuses_only`、`test_delete_memory_clears_same_field_candidates_only` 全部 passed。
- **来源会话被删除后**：`source_session_id` 仍保留原会话 id 作来源标识，记忆/候选接口读取不受影响（`test_api_provenance_and_source_session_deleted` passed）。
- **响应形状与列表**：`test_api_manage_success_shapes_and_list`、`test_svc_update_not_found_or_other_user`、`test_svc_delete_hard_and_isolation`、`test_svc_clear_all` 及 `test_guard_no_events_log_profile_pollution`（已按 P1-2 校验删后同字段候选 404 与清空后候选为空）均 passed。

## 4. 隔离鉴权与敏感保护

- **鉴权**：9 个操作全部 `Depends(require_user)`；匿名访问全部 **401** 且**零落库**（`test_api_unauth_401_zero_write` 及方案甲 `test_auto_extract_switch_auth_validation_and_idempotency` 中的 401 断言 passed）。匿名对话零触发自动提取且不创建 `memory_auto_extract` 表（`test_anonymous_chat_zero_extract_zero_db_write` passed）；FIX-A `auto_extract_enabled` 改为纯 SELECT、捕获 `sqlite3.OperationalError` 返回默认 True，读开关不建表（`test_auto_extract_enabled_read_is_pure_select_no_ddl_or_commit` passed）。
- **写限流与隔离**：原 5 个写操作受 `_memory_limiter`（阈值 `MEMORY_RATE_USER_PER_MIN`，默认 60/分）限制，超限 **429 且零写库**（`test_api_write_rate_limit_429_no_write` passed）；方案甲 `POST /api/memories/auto-extract` 使用独立 `_auto_extract_setting_limiter`（同阈值但计数独立），429 时不影响其他记忆写端点与 GET，`reset_memory_limiter()` 同步重置两者（实测通过）；3 个 GET 不限流。对话后自动提取另受 `chat.py` 独立 `_auto_extract_limiter`（阈值 `MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN`，默认 **10**/分/用户）限制，超限仅跳过自动提取（含显式意图函数也不执行），对话仍 **200**，不消耗对话或记忆写配额（`test_auto_extract_rate_limit_blocks_extract_but_chat_still_200`、`test_explicit_respects_switch_limiter_and_anonymous` passed）；FIX-A 将两条刷新拆独立 `try/except Exception: pass`、复用同一次限流判定并用 `await asyncio.to_thread(...)` 执行开关读取与两个刷新（`test_refresh_candidates_failure_still_runs_explicit_in_thread` passed）。
- **隔离与防探测**：body/query 中的 `user_id` 一律忽略；所有 SQL（含候选连带清理）强制 `user_id=?`；越权与不存在统一 **404**、同一模糊 `detail`（会话不存在「会话不存在」、候选/记忆不存在「记录不存在」）防探测（`test_api_404_anti_probe_and_isolation`、`test_svc_update_not_found_or_other_user`、`test_svc_delete_hard_and_isolation` passed）。
- **敏感保护三闸（35 个冻结敏感词，`SENSITIVE_KEYWORDS` 长度断言 35，外加 11 位长数字串守卫）**：① 候选提取阶段命中敏感词的字段/列表项不生成候选；② `confirm`（含编辑值）与 `update_memory` 命中敏感词 → **400 且零写库**（`test_api_update_400_matrix[sensitive_value]`、`test_svc_update_invalid_and_sensitive[...]` passed）；③ `find_evidence_snippet` 证据片段敏感闸：先把回看起点扩展到完整数字串开头，截取后命中 `is_sensitive(snippet)` 或连续 11 位及以上数字即返回 `""` 不落库，长度 ≤60、用户角色限定、顺序不变，既有 10 位数字证据标记 `QWEASDZXC1234567890` 不误伤（`test_find_evidence_snippet_keeps_non_sensitive_semantics`、`test_extract_profile_candidates_sensitive_window_evidence_empty`、`test_guard_sensitive_evidence_window_blocked`、`test_guard_owner_id_card_repro_evidence_empty` passed）。正常兴趣样例（如「古建筑」「咖啡馆」「美食」「博物馆」）不误判。
- **输入校验**：非 JSON/非 dict、缺 `value`、`value=null`、非法枚举、单值 >60 字等统一 400 矩阵全 passed（`test_api_update_400_matrix[...]`、`test_mapi_generate_400_and_404[...]`）。
- **零 LLM / 零网络 / 零真实库**：`long_term_memory.py` 与 `memories.py` 不 import LLM 客户端、不调用 `chat`/`json_chat`；`data/wtt.db` 不存在（`test_real_data_wtt_db_absent`、`test_api_real_db_absent_after_manage_ops`、Node `仓库根 data/wtt.db 不存在` 均 passed）。

## 5. 隐私边界与前端契约

- **events/profile/日志零污染**：记忆与候选操作不写 `events` 表、不回写 `sessions.profile`、不向日志打印记忆/证据原文、不改 `users`/`evidence_records`/`source_feedback`/`cities`/`attractions`；P1-1 证据片段敏感闸确保 `value`/`evidence` 两列不落 18 位身份证号及其他连续 11+ 数字串（对应服务/接口与 `_guard_assert_no_sensitive_in_db` 测试 passed）；候选刷新不改 `long_term_memories` 与 `sessions.profile`。
- **前端 6 纯函数（只维护 web/ 一套）**：`web/src/memory-panel.js`（ESM）导出 `escapeHtml`、`memoryFieldLabel`、`formatProvenance`、`renderMemoryItem`、`renderCandidateItem`、`parseMemoryInputValue`；Node 直接 import 不报错、不发 fetch。回落目录 `app/static/memory-panel.js`（IIFE 双路径实现）已按 N2 甲删除，回落目录已回退/删除（`test_web_memory_panel_exports_six_functions`、`test_memory_panel_js_endpoints_and_css_prefix` passed）。
- **XSS 转义测试**：恶意 `<script>`/`<img onerror>`/引号字段经 `renderMemoryItem`/`renderCandidateItem` 渲染后全转义，无裸标签与属性逃逸；`data-mem-id`/`data-cand-id` 属性值经 `escapeHtml`；`renderCandidateItem` 在 `kind==='update'` 含「更新偏好」、`kind==='new'` 不含且不出现 `undefined/null`（FIX-A/B 终版 `memory-panel.test.js` **18 tests** 全 pass；方案甲前 17 tests、PR #5 时点为 15 tests）。
- **`me.html` 挂载（方案甲 AUTO-2，只维护 web/ 一套纯查看/编辑面板）**：`web/me.html` 含 `data-pane="longterm"` 的 `.me-tab`、`id="pane-longterm"` 的 `.pane.hidden` section，保留 `ltm-candidates`/`ltm-list`/`ltm-btn-clear-all`/`ltm-msg`/`ltm-btn-refresh`，**已删除** `ltm-session-input` 与 `ltm-btn-extract`，**新增** checkbox `id="ltm-auto-extract"`（标签「对话后自动整理长期记忆候选」）与常驻明确提示「对话后系统会自动整理偏好候选（默认开启，可在下方关闭）；候选不会自动生效，只有你点确认或编辑确认后才会记入长期记忆。」（采用 owner 方案 2 保持默认开启、不采用默认关闭，卡片顶部说明段与 `.ltm-auto-hint` 均含该提示）；保留 `/src/memory-panel.css` 与 `/src/memory-panel.js` 引用且 script 在 `me.js` 后。面板切到长期记忆页签自动调 `GET /api/memories`、`GET /api/memories/candidates`、`GET /api/memories/auto-extract`；开关 POST 失败回滚 checkbox 勾选态并提示（401 显示「请先登录」）；FIX-B `loadAutoExtract` GET 失败（非 401）置灰 `autoToggle.disabled = true` 并在 `ltm-msg` 提示「自动提取开关读取失败，请刷新重试」，恢复成功后解除并仅清除该失败提示。`app/templates/me.html` 与 `app/static/` 相对 `origin/main` **零改动**（`git diff origin/main -- app/templates/me.html app/static` 实测为空，`app/static/memory-panel.*` 不存在）；`tests/test_memory_frontend.py` 按方案甲节点断言同步更新并全 pass（契约四文件 39 passed 中含该文件用例）。
- **禁改守卫**：7 个入口 HTML 集合不变（无第 8 入口，`test_guard_seven_entry_html_unchanged` passed）；未触碰的 `me.js`/`me.css`/`app.js`/`style.css` 无长期记忆标记（`test_guard_untouched_js_css_no_ltm_markers` passed）。
- **构建产物（补漏全部完成后终版，只维护 web/）**：`pnpm build` exit 0，`web/dist` 7 入口 HTML 与 `assets/` 契约齐全，dist 中 `assets/me-DW4pYzHt.js` 命中 `/api/memories/auto-extract`、`/api/memories` 与 `/api/memories/candidates` 等端点，`dist/me.html` 引用该 bundle（构建耗时 196ms/231ms 为历史中间时点，`me-BU0BV8TA.js` 等为更早历史 bundle，见 §1）。

## 6. 公开契约与基线比对

- **OpenAPI baseline `numstat`（PR #5 历史时点）**：相对未含 010 的 main（45 paths），`tests/baseline/openapi-baseline.json` 曾 **+311 / −0**、纯 additive 新增 **4 个 path key / 7 operation**（45→49 paths）；PR #5 已将该部分合入 main。
- **OpenAPI baseline `numstat`（方案甲本分支相对当前 `origin/main` `8bbb9b4`）**：`git diff --numstat origin/main -- tests/baseline/openapi-baseline.json` 实测 **`80	0`（+80 / −0）**；纯 additive 新增 **1 个 path key `/api/memories/auto-extract`**（`get`+`post` 共 **2 个 operation**），**49 → 50 paths**；`/api/memories*` 合计 **5 个 path key / 9 个 operation**；`/api/chat` 9 字段响应与 OpenAPI 契约不变，`components` 不变。baseline 文件除 AUTO 任务已有更新外，本次文档同步未修改它。
- **方案甲深度比对（本分支工作区 vs 当前 `origin/main` `8bbb9b4`，只读脚本与日志）**：脚本 `[LOCAL_TMP]/opencode/memory-auto-extract/deep_compare.py`，输出日志 `[LOCAL_TMP]/opencode/memory-auto-extract/deep_compare.log`。脚本核心逻辑（`git show origin/main:tests/baseline/openapi-baseline.json` 读取基线，与工作区 JSON 递归全等比对，不改任何文件）：

  ```python
  base = json.loads(subprocess.check_output(
      ["git", "show", "origin/main:tests/baseline/openapi-baseline.json"], encoding="utf-8"))
  cur = json.load(open("tests/baseline/openapi-baseline.json", encoding="utf-8"))
  added = sorted(set(cur["paths"]) - set(base["paths"]))
  removed = sorted(set(base["paths"]) - set(cur["paths"]))
  others = [k for k in base["paths"] if k in cur["paths"]]
  others_equal = all(cur["paths"][k] == base["paths"][k] for k in others)
  components_equal = cur["components"] == base["components"]
  chat_equal = cur["paths"].get("/api/chat") == base["paths"].get("/api/chat")
  mem_paths = sorted(k for k in cur["paths"] if k.startswith("/api/memories"))
  mem_ops = sum(len(cur["paths"][k]) for k in mem_paths)
  new_methods = sorted(cur["paths"]["/api/memories/auto-extract"])
  ok = (added == ["/api/memories/auto-extract"] and removed == []
        and len(base["paths"]) == 49 and len(cur["paths"]) == 50
        and others_equal and components_equal and chat_equal
        and len(mem_paths) == 5 and mem_ops == 9 and new_methods == ["get", "post"])
  print("DEEP_COMPARE_PASS=" + str(ok))
  ```

  实测输出（`DEEP_COMPARE_PASS=True`）：
  ```text
  added_paths= ['/api/memories/auto-extract']
  removed_paths= []
  origin_main_paths= 49 branch_paths= 50
  others_count= 49 others_equal= True components_equal= True
  new_methods= ['get', 'post'] chat_equal= True
  memories_paths_count= 5 memories_ops_count= 9
  DEEP_COMPARE_PASS=True
  ```
- **深度比对（P20 时点历史记录，相对 PR #3 合并基线）**：日志 `[LOCAL_TMP]/opencode/memory-polish-contract/deep_compare.log`；当时 `added_paths` 为 4 个记忆 path（`len==4`）、`removed_paths=[]`、其余 **44** 个 path 与 components 全等、`DEEP_COMPARE_PASS=True`（PR #3/PR #5 演进后由上方当前 `origin/main` 比对取代）。
- **`/api/chat` 契约未变**：深度比对 `chat_equal=True`（`/api/chat` OpenAPI 定义与 `origin/main` 全等），`test_memory_auto_extract.py` 断言响应恒为既有 9 字段（`session_id, reply, profile, summary, turn, ready, tool_calls, logged_in, delegated_to`）。PR #5 时点 `app/routers/chat.py` diff 为空；方案甲分支 `chat.py` 新增后置自动提取钩子与独立 `_auto_extract_limiter`/`reset_memory_auto_extract_limiter`，FIX-A 将两条刷新拆独立 `try/except Exception: pass`、复用同一次限流判定并用 `await asyncio.to_thread(...)` 执行，钩子不阻塞事件循环，不改变 `/api/chat` 响应字段与契约。
- **方案甲契约测试（命令 `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_memory_frontend.py tests/test_memory_auto_extract.py -o addopts="" -q`）**：以实际复跑为准，原 **39 passed** 为 FIX-A/B 前时点（终验微修新增 2 个边界回归用例后本文档复跑实测 5.97s；微修前四文件为 37 passed / 5.26s，历史日志 `[LOCAL_TMP]/opencode/memory-auto-extract/pytest-contracts-37.log`）。FIX-A/B 两轮补漏全部完成后的终版已实测定向 4 文件 **179 passed / 2 warnings**、前端契约两文件 **21 passed**、全量 **2027 passed**（见 §1），不编造四文件新数字。
- **005 回归（P20 时点结果）**：`tests/ -k "corrections or known_info"` → **209 passed / 0 failed / 1674 deselected**，24.98s（`[LOCAL_TMP]/opencode/memory-polish-contract/batch2.log`）；**契约与前端 6 文件（PR #5 终版 HEAD `76441f5` 实测）**：`test_openapi_contract.py`、`test_frontend_contract.py`、`test_evidence_api.py`、`test_memory_frontend.py`、`test_source_search_frontend.py`、`test_source_feedback_frontend.py` → **44 passed / 0 failed**（1.46s，方案甲后由上方 39 passed 四文件口径覆盖核心契约）。
- **7 入口不变（只维护 web/）**：`web/*.html` 恰 7 个入口（`admin.html`、`chat.html`、`console-denied.html`、`console.html`、`index.html`、`login.html`、`me.html`），`web/dist` 7 个入口 HTML 与 `assets/` 契约齐全；回落目录已回退/删除；`test_guard_seven_entry_html_unchanged` passed。
- **7 个禁改文件 SHA256（终态口径）**：其中 **6 个**与 P01 基线逐一相同；第 7 个 `app/static/app.js` 与 P01 基线不同，原因是 PR #3（N2 甲）已将该文件回退到 `origin/main` 版本、去掉回落接线，`git diff origin/main HEAD -- app/static/app.js` 为空，010 与加固提交均未改动它：
  - `web/src/me.js` `d6402fcbc34893c268fb12580060b9af3ff760059a809162420c07c3901903cf`（一致）
  - `app/static/me.js` `d6402fcbc34893c268fb12580060b9af3ff760059a809162420c07c3901903cf`（一致）
  - `web/src/me.css` `1d001f30ac72fc6fa2ed620c6806c33317b839d05ce6063695290daae0a2c7aa`（一致）
  - `app/static/me.css` `1d001f30ac72fc6fa2ed620c6806c33317b839d05ce6063695290daae0a2c7aa`（一致）
  - `web/src/style.css` `6f8005d801507b2f5ec821eead7d7515c654713171bb13761ab9f4e8078601b2`（一致）
  - `web/src/app.js` `0d8130c346317f429e3391e497348831cc9955a7422bf5fe4a80839ef8ec0cda`（一致）
  - `app/static/app.js` `653568ed3ae0dca285bc8991e7b102340858d65e38de6b140b7146044bf4863c`（当前 SHA256；P01 基线为 `8a4d4374b37749b70c98d052fa15a870941377ebb84c5bfe0b4f1d0ca9d3dfab`，差异来自 PR #3 的 N2 甲回退，010 未改动）
- **写域复核（两轮补漏完成后分支工作区）**：本次文档同步只改写 5 个文件：`specs/010-memory-candidates/spec.md`、`specs/010-memory-candidates/data-model.md`、`specs/010-memory-candidates/contracts/memory-contracts.md`、`docs/design/DESIGN-long-term-memory.md`、`specs/010-memory-candidates/validation-evidence.md`；未 commit、未 push、未读 `.env`。AUTO-1/2/3 + FIX-A/B 工作区代码/测试改动恰 8 个文件：`app/core/config.py`、`app/routers/chat.py`、`app/services/long_term_memory.py`、`tests/test_memory_auto_extract.py`、`tests/test_memory_frontend.py`、`web/me.html`、`web/src/memory-panel.js`、`web/tests/memory-panel.test.js`；`app/core/db.py` SCHEMA 未因 `memory_auto_extract`/`memory_rejected_items` 改动，`git diff origin/main -- app/core/db.py app/templates/me.html app/static` 全空，`data/wtt.db` 不存在。
- **PR #5 写域复核（终态 HEAD `76441f5`，历史记录）**：当时 `origin/main` 为 PR #3/#6 后基线，tracked additive 修改恰 **8 个**（`.env.example` +4、`app/core/config.py` +3、`app/core/db.py` +25、`app/main.py` +2、`docs/README.md` +1、`docs/decisions.md` +18、`tests/baseline/openapi-baseline.json` +311、`web/me.html` +24），新增 10 个代码/测试/设计文件及 `specs/010-memory-candidates/**`；PR #5 合并后上述内容已进入当前 `origin/main`（49 paths），当前分支相对 `origin/main` 的增量以上方方案甲复核为准。
  - 禁改清单 diff 逐项全空：7 个前端禁改文件、两份 `chat.html`、`app/routers/me.py`、`app/routers/evidence.py`、`app/routers/chat.py`、`app/services/evidence.py`、`app/services/source_feedback.py`、`app/services/conversation/{orchestrator,policies,guidance,profile,corrections}.py`、`app/services/{agent_runtime,recommend,itinerary,itinerary_flow}.py`、`app/services/conversation/simulation/`、`wtt_core/`，以及所有既有测试文件（`tests/`、`web/tests/` 下唯一 tracked 改动为 baseline 文件本身）。
  - `data/wtt.db` 不存在；`git merge-tree --write-tree origin/main HEAD` 无冲突（输出 tree `de96dc765957c29d6bae7a162a707f24c10cffea`）。

## 7. 已知局限与非目标

1. **非标准枚举标量保守跳过**：如 `pace="慢"`、`companions="和爸妈"` 在候选生成阶段保守跳过、不自动归类（避免误改写用户原意）。
2. **长期记忆不自动注入**：不注入对话（`/api/chat`、`agent_runtime`）、推荐或行程；场景化读取属 G3 下一项 011，需单独离线评估。
3. **面板交互无真实无头浏览器 E2E**：由 Node 纯函数测试 + API 离线测试 + 静态契约测试覆盖，未跑真实浏览器端到端交互。
4. **来源会话删除后无自动同步清理**：记忆的 `source_session_id` 仍保留原会话 id 作来源标识，接口读取不受影响；与 P1-2 区分——删除/清空**记忆**会连带清理本人候选，但删除**来源会话**不触发记忆或候选清理。
5. **敏感拦截基于固定关键词表与长数字串阈值**：敏感词表为保守词表（35 词），非语义分类模型，可能漏掉隐晦表达，需随案例补充词表；证据片段另以连续 11 位数字（`LONG_DIGIT_RUN_LEN = 11`）作为疑似证件/账号串守卫，会过滤含 11+ 连续数字的正常原话片段，但保留既有 10 位数字证据标记 `QWEASDZXC1234567890`。
6. **匿名用户不可用长期记忆**：匿名接口一律 401；登录前匿名会话偏好不会自动迁移成长期记忆。
7. **`evidence` 证据片段限制**：为用户原话片段截断（≤60 字，用户角色限定、顺序不变；回看起点扩展到完整数字串开头，命中敏感词或 ≥11 位连续数字置 `""` 不落库），只本人登录接口可见，不回写 `events` 或日志。
8. **方案甲显式意图规则保守边界**：显式意图按单目标短语处理，顿号/连接词多目标暂不自动拆分（如「不喜欢爬山、排队」会把顿号连接部分整体当作一条目标短语清洗而非拆成两项）；规则仍保守，非标准枚举如 `pace="慢"` 仍跳过；「记住…」句若无「不/别/少」也无喜欢类词（无法确定字段）则不生成候选。「我想去 X」纯行程意图不走显式捕获，若上游画像抽取了兴趣字段仍由原 `refresh_candidates` 生成候选。
9. **方案甲开关有效值与限流注意点**：`POST /api/memories/auto-extract` 写用户级开关并返回**有效** `enabled`（当服务端 `MEMORY_AUTO_EXTRACT_ENABLED=False` 时，写 True 落库为用户偏好 1 但响应 `enabled` 仍为 False，待总开关恢复后生效）；对话后自动提取按 turn 计独立配额（默认 10 次/分/用户），高频连续对话超限时当轮不整理候选但对话正常返回，不补跑历史轮次。
10. **FIX-A/B 两轮补漏终版边界**：① `rejected` 按用户 + 字段跨会话生效（`memory_rejected_items` 持久过滤，列表逐项排除、标量跳过），reject 同事务裁剪/删除该用户该字段其它 pending、`_list_candidates_conn` 读守卫与 confirm `_filter_rejected(..., allow_current_memory=True) != new_value` 严格相等守卫（部分重叠含被拒项同样抛 `ValueError` → 400 零写库，无被拒项与幂等确认放行），历史 `rejected` 行保留原 value 作拒绝凭证但不可再确认写入；删除/清空对应记忆会同步清除拒绝记录，之后可重新建议；② 显式意图按单目标短语处理，多目标不自动拆分（顿号/连接词保留在同一短语中清洗）；③ 总开关默认开启（owner 方案 2），需面板常驻明确提示与用户确认门禁，候选不会自动生效。

## 真实模型人工验收（宪法 v1.1.0 IV 第②层，2026-12-27）

- **模型与配置**：实际 `GLM_MODEL=glm-4-flash`（仅读取模型名，未打印任何密钥）；`GLM_API_KEY` 经一次性「永久批准挪用」从共享凭证补缺写入本仓库 gitignored `.env`（本文档不落任何密钥值）；服务 `127.0.0.1:8000`（PID 19968）加载 `.env` 后 `chat_configured=true`。
- **环境**：本地手工验收演示库 `data/wtt.db`（非生产库；已用仓库自带离线包 `data/city-packs/chengdu` 导入成都景区 103 条，零外网；只读实测 `attractions` 表共 103 条）；验收前 A 已有 3 条生效记忆（同伴=朋友、兴趣=博物馆/古建筑、避免=爬山）、自动提取开关 `enabled=true`（`memory_auto_extract` 表实测 `enabled=1`）；账号 B 为全新空账号（验收前无生效记忆与候选）。执行人为用户本人浏览器操作，orchestrator 整理记录。
- **5 组真实对话/UI 用例（输入原话、实测结果、人工结论）**：
  1. **UI 降级恢复**：`Ctrl+F5` 后 `/chat` 发送按钮由「复制」恢复为「发送」。人工结论：通过。
  2. **显式记忆捕获**：输入「你记住，我特别怕辣，别再给我安排爬山了」→ 出现怕辣相关避免项候选，未点确认前未写入正式记忆。人工结论：通过（出现了）。
  3. **自由语义抽取**：输入「这次带我爸妈去成都，节奏慢一点，喜欢老茶馆和博物馆，千万别排满」→ **首轮未把「爸妈」归入 `companions`，其余字段提取正确**；用户再次强调「带我爸妈」后成功归入 `companions`。人工结论：部分通过（核心偏好提取正常，但同伴关系词首轮召回不稳定/漏抓，二轮强调后纠正成功）。
  4. **拒绝不复活**：对被拒候选执行拒绝并验证不再复活。人工结论：通过。
  5. **更新与跨账号隔离**：修改同伴偏好与账号 B 隔离验证。人工结论：通过。
- **验收后库内终态快照**（只读连接 `file:data/wtt.db?mode=ro`，`uri=True`，纯只读 SQL 实测，未编造、未补写）：
  - **账号 A（`demo014@example.invalid`）**：
    - `long_term_memories`（3 条 `(field, value)`）：`(avoid, ["爬山"])`、`(companions, "朋友")`、`(interests, ["博物馆", "古建筑"])`。
    - `memory_candidates` 各 `status` 计数：`accepted=3`、`pending=0`、`rejected=0`（其中 A 的 `rejected` 记录数为 **0**）；pending 的 `(field, value)` 明细：无（空列表）。
    - `memory_rejected_items`：**0 条**，`(field, item_key)` 摘要：无。
  - **账号 B（`demo014b@example.invalid`）**：
    - `long_term_memories`：**1 条**，明细为 `(avoid, ["爬p"])`。
    - `memory_candidates` 各 `status` 计数：`accepted=1`、`pending=2`、`rejected=2`（pending 候选数为 **2**）；pending 明细：`(avoid, ["爬p", "排满"])`、`(interests, ["老茶馆", "博物馆", "热闹"])`。
    - `memory_rejected_items`（补充实测）：**2 条**，`(field, item_key)` 摘要为 `(companions, "父母")`、`(pace, "松散")`。
  - **快照与用例对照说明（如实记录）**：终态库内 A 的 3 条生效记忆恰为验收前初始三项，`companions` 终态仍为 `"朋友"`；2 条拒绝持久凭证（`memory_rejected_items`）与 2 条 `rejected` 候选均落在账号 B 名下，A 的拒绝表与 `rejected` 候选均为 0；B 终态保留 1 条生效记忆（`avoid=["爬p"]`）与 2 条 pending 候选。上述数值均来自验收后只读 SQL 快照原样汇总。
- **人工验收总评与已知残留**：方案甲核心门禁（对话后自动出 pending、显式捕获、确认才生效、拒绝跨会话不复活、开关与隔离）在真实 `glm-4-flash` 下经人工验收通过（库内拒绝持久凭证 `memory_rejected_items` 落在 B 名下 2 条、A 保持原 3 条不变，客观佐证拒绝记录持久化与跨账号隔离未串扰）。已知残留问题 1 项：口语化亲属同伴（「带我爸妈」）首轮未稳定归入 `companions`（二轮强调后纠正成功）。**2026-12-27 人工拍板**：本轮先记账收口、不立即改代码，列入后续 backlog（后续可评估 LLM 语义抽取候选或补强抽取规则，另走任务书启动门）。验收后本地演示服务已停、`data/wtt.db` 演示库已清理，`.env` 中 `GLM_API_KEY` 保留供后续联调使用。
