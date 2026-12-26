# 010 长期记忆候选与确认机制 · 验证证据

> 归档于 T022（2026-12-26）。所有数字取自真实运行日志（路径见各小节），零占位、零猜测；零网络 / 零 LLM；不读 `.env`；`data/wtt.db` 全程不存在。

## 1. 基线与最终测试结果

- **基线（P01，HEAD `ec8475452c38e2870b9e4dc056ab34fdd805a34a`，010 实现期历史出处）**：全量 pytest **1790 passed / 0 failed / 0 skipped**，1 warning，pytest 耗时 **236.42s**（wall 237.14s），exit 0。日志：`[LOCAL_TMP]/opencode/memory-baseline/full-pytest.log`、`memory-baseline/summary.txt`。
- **基线 OpenAPI**：44 paths，SHA256 `115c354ad1e821f59882910265de4b75f1c58ce62b808c95c186f262a92b0bd4`（`git show HEAD:tests/baseline/openapi-baseline.json`）。
- **最终合并基线（PR #3 合并后 main `444684e`）**：全量 pytest **1797 passed / 0 failed / 0 skipped**（010 原始基线 1790 为实现期历史出处；最终合并基线为 1797 → 1932）。
- **最终全量（010 + PR #3，HEAD `9710655`；命令 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`）**：**1932 passed / 0 failed / 0 skipped**，271.76s，exit 0，3 warnings（httpx2 DeprecationWarning，与 010 无关）；4 个新测试文件仍合计 135 tests collected。日志：`memory-polish/P18-T019-full-regression.log`、`P18-T019-full-regression.meta.txt`。
- **新增数**：1932 − 1797 = **135**，与 4 个新后端测试文件收集数总和完全一致。
- **4 个新后端测试文件收集数（P18 `--collect-only`）**：`tests/test_long_term_memory.py` **76**、`tests/test_memory_api.py` **24**、`tests/test_memory_manage.py` **26**、`tests/test_memory_frontend.py` **9**；合计 **135**（一次合并收集 135 tests collected）。日志：`memory-polish/P18-T019-collect-test_long_term_memory.log`、`-collect-test_memory_api.log`、`-collect-test_memory_manage.log`、`-collect-test_memory_frontend.log`、`-collect-4files.log`。
- **目标三文件（R4 后 N2 甲对齐复跑，`tests/test_memory_frontend.py tests/test_frontend_contract.py tests/test_openapi_contract.py`）**：**23 passed / 0 failed**，0.73s。
- **Node 测试（`node --test web/tests/*.test.js`，PR #3 合并后最终基线；实际 5 个文件：evidence-search、evidence、memory-panel、source-feedback、walks）**：全量 **87 passed / 0 fail / 0 skipped**（87/87），156.11ms；PR #3 合并后基线 72 + 010 新增 15 = 87，其中 `web/tests/memory-panel.test.js` **15/15**（P19 单文件记录 15 tests / 15 pass / 0 fail / 0 skipped，79.1946ms）。日志：`memory-polish-node/node-test.txt`、`node-test-memory-panel.txt`。
- **`pnpm build`（P19 原始；最终基线复跑 `Push-Location web; pnpm build; Pop-Location`）**：exit 0，vite v5.4.21，33 modules transformed，`built in 191ms`（P19 为 `built in 196ms`）；dist 7 入口 HTML 齐全，`assets/me-CJXIdb7j.js` 命中 `/api/memories` 与 `/api/memories/candidates`。日志：`memory-polish-node/pnpm-build.txt`。
- **dist 审计（P19；R4 后复跑仍一致）**：命中 `/api/memories` 与 `/api/memories/candidates` 的 bundle 为 `assets/me-CJXIdb7j.js`（me 入口 chunk）；7 个入口 HTML（`index.html`、`chat.html`、`me.html`、`login.html`、`console.html`、`console-denied.html`、`admin.html`）齐全，`html_missing=[]`；`me.html` 含 `pane-longterm` 并引用 `/assets/me-CJXIdb7j.js`。R4 后按 N2 甲只维护 `web/` 一套，回落目录已回退/删除。日志：`memory-polish-node/dist-audit.json`。
- **真实库副作用**：仓库根 `data/wtt.db`（及 `-wal`/`-shm`）全程不存在（R4 后复跑 `Test-Path data/wtt.db` 为 False）。注：P18 目录未单独落盘运行前/后 db 检查；该结论由 P19 `dist-audit.json`（`data_wtt_db_exists=false`）、P21 writescope 快照（`data/wtt.db exists => False`，即 `data_wtt_db_exists=false`）与测试守卫 `test_real_data_wtt_db_absent` 佐证。

## 2. 候选规则与确认状态机

- **候选四字段**：`MEMORY_FIELDS = ("pace", "companions", "interests", "avoid")`，中文标签依次为「节奏偏好」「常用同伴」「兴趣点」「避免项」；其余画像字段（`destination`/`origin`/`hours`/`primary`/`secondary`/`primary_intensity`/`must_see`/`summary` 及 `_` 内部键）一律不生成候选；未知 `field` 抛 `ValueError`。
- **枚举与值域**：`pace` ∈ `{"紧凑","适中","松散"}`；`companions` ∈ `{"独自","情侣","父母","朋友","带娃"}`（均 strip 后判定）；`interests`/`avoid` 为字符串列表，经 `clean_field_value` 清洗去空/占位项，单项 ≤60 字、去重保序、非空且 ≤30 项。
- **跳过规则**：候选生成阶段（`extract_profile_candidates`）对非枚举/空/占位/超长/敏感的字段值**保守跳过**（不生成该字段候选、不抛错、不强行改写归类）；列表任一项敏感 → 整字段跳过。
- **状态机**：`refresh_candidates(user, session_id)` 经 `load_session_for_actor` 校验会话归属（不存在/越权 404，非法 400）：
  - 候选值 == 当前生效记忆值 → **跳过**不生成；
  - 既有 `rejected` 候选值 == 新值 → **跳过（拒绝不复活）**；
  - 异值 → 更新或新建 `pending` 行（保留首次 `created_at`，非 pending 重置为 pending 并清空 `decided_at`）；**不覆盖** `long_term_memories`，不回写 `sessions.profile`。
- **确认**：`act_on_candidate(action="confirm")` 写入或更新记忆（带编辑 `value` 时先校验再写入；显式 `value=None` 视为非法 400）；候选置 `accepted`；**重复确认同值不改记忆 `updated_at`、不新增记忆行**（幂等）。
- **拒绝**：`action="reject"` 候选置 `rejected`，**不修改记忆表**（已有旧记忆保留）；`list_candidates` 只返回 `pending`。
- **管理幂等**：`update_memory` 值不变不改 `updated_at`，保留 `source_session_id`/`evidence`/`created_at`；`delete_memory` 硬删（不留原文）；`clear_memories` 返回删除条数 int，重复清空返回 0。
- **测试出处**：`tests/test_long_term_memory.py` 76 passed、`tests/test_memory_manage.py` 26 passed、`tests/test_memory_api.py` 24 passed（P18 全量中全部通过）。

## 3. 记忆管理与来源追溯

- **接口（6 个 operation / 4 个新 path）**：`GET /api/memories`（`{ok, items}`）、`DELETE /api/memories`（`{ok, cleared}`）、`GET /api/memories/candidates`（可选 `session_id`）、`POST /api/memories/candidates`（`{session_id}` → `{ok, items}`）、`POST /api/memories/candidates/{cid}`（`{action, value?}` → `{ok, candidate, memory}`）、`PUT /api/memories/{mid}`（`{value}` → `{ok, memory}`）、`DELETE /api/memories/{mid}`（`{ok, deleted: 1}`）。
- **9 键 Memory**：`id, field, field_label, value, value_text, source_session_id, evidence, created_at, updated_at`（按 `MEMORY_FIELDS` 顺序返回，每字段一条记忆）。
- **11 键 Candidate**：`id, session_id, field, field_label, value, value_text, kind, evidence, status, created_at, decided_at`（`kind` 区分 new/update）。
- **来源追溯**：`evidence` 从该用户会话 `role=="user"` 且含目标值的消息截取，**长度恒 ≤60 字符**（找不到为 `""`）；`Candidate` 带 `session_id`/`created_at`，`Memory` 带 `source_session_id`/`created_at`/`updated_at`；`evidence` 只本人登录接口可见，不回写 `events` 或日志。
- **增删改清空幂等**：确认重复同值幂等不改 `updated_at`（`test_svc_confirm_retry_idempotent_keeps_updated_at`）；`PUT` 同值不改 `updated_at`；`DELETE` 硬删 `deleted: 1`；`clear_memories` 重复清空返回 0；以上均 passed。
- **来源会话被删除后**：`source_session_id` 仍保留原会话 id 作来源标识，记忆/候选接口读取不受影响（`test_api_provenance_and_source_session_deleted` passed）。
- **响应形状与列表**：`test_api_manage_success_shapes_and_list`、`test_svc_update_not_found_or_other_user`、`test_svc_delete_hard_and_isolation`、`test_svc_clear_all` 等均 passed（`tests/test_memory_manage.py` 26 全通过）。

## 4. 隔离鉴权与敏感保护

- **鉴权**：7 个操作全部 `Depends(require_user)`；匿名访问全部 **401** 且**零落库**（`test_api_unauth_401_zero_write` passed）。
- **写限流**：5 个写操作受 `MEMORY_RATE_USER_PER_MIN`（默认 60/分）限制，超限 **429 且零写库**（`test_api_write_rate_limit_429_no_write` passed）；2 个 GET 不限流。
- **隔离与防探测**：body/query 中的 `user_id` 一律忽略；所有 SQL 强制 `user_id=?`；越权与不存在统一 **404**、同一模糊 `detail`（会话不存在「会话不存在」、候选/记忆不存在「记录不存在」）防探测（`test_api_404_anti_probe_and_isolation`、`test_svc_update_not_found_or_other_user`、`test_svc_delete_hard_and_isolation` passed）。
- **敏感保护双闸（35 个冻结敏感词，`SENSITIVE_KEYWORDS` 长度断言 35）**：① 候选提取阶段命中敏感词的字段/列表项不生成候选；② `confirm`（含编辑值）与 `update_memory` 命中敏感词 → **400 且零写库**（`test_api_update_400_matrix[sensitive_value]`、`test_svc_update_invalid_and_sensitive[...]` passed）；正常兴趣样例（如「古建筑」「咖啡馆」「美食」「博物馆」）不误判。
- **输入校验**：非 JSON/非 dict、缺 `value`、`value=null`、非法枚举、单值 >60 字等统一 400 矩阵全 passed（`test_api_update_400_matrix[...]`、`test_mapi_generate_400_and_404[...]`）。
- **零 LLM / 零网络 / 零真实库**：`long_term_memory.py` 与 `memories.py` 不 import LLM 客户端、不调用 `chat`/`json_chat`；`data/wtt.db` 不存在（`test_real_data_wtt_db_absent`、`test_api_real_db_absent_after_manage_ops`、Node `仓库根 data/wtt.db 不存在` 均 passed）。

## 5. 隐私边界与前端契约

- **events/profile/日志零污染**：记忆与候选操作不写 `events` 表、不回写 `sessions.profile`、不向日志打印记忆/证据原文、不改 `users`/`evidence_records`/`source_feedback`/`cities`/`attractions`；候选刷新不改 `long_term_memories` 与 `sessions.profile`（对应服务/接口测试 passed）。
- **前端 6 纯函数（只维护 web/ 一套）**：`web/src/memory-panel.js`（ESM）导出 `escapeHtml`、`memoryFieldLabel`、`formatProvenance`、`renderMemoryItem`、`renderCandidateItem`、`parseMemoryInputValue`；Node 直接 import 不报错、不发 fetch。回落目录 `app/static/memory-panel.js`（IIFE 双路径实现）已按 N2 甲删除，回落目录已回退/删除（`test_web_memory_panel_exports_six_functions`、`test_memory_panel_js_endpoints_and_css_prefix` passed）。
- **XSS 转义测试**：恶意 `<script>`/`<img onerror>`/引号字段经 `renderMemoryItem`/`renderCandidateItem` 渲染后全转义，无裸标签与属性逃逸；`data-mem-id`/`data-cand-id` 属性值经 `escapeHtml`；`renderCandidateItem` 在 `kind==='update'` 含「更新偏好」、`kind==='new'` 不含且不出现 `undefined/null`（`memory-panel.test.js` 15 tests 全 pass，含 4 条 XSS/守卫测试与 1 条零落盘守卫）。
- **`me.html` 挂载（只维护 web/ 一套）**：`web/me.html` 含 `data-pane="longterm"` 的 `.me-tab`、`id="pane-longterm"` 的 `.pane.hidden` section、`id="ltm-candidates"`/`ltm-list`/`ltm-session-input`/`ltm-btn-extract`/`ltm-btn-clear-all`/`ltm-msg` 节点及 `/src/memory-panel.css`、`/src/memory-panel.js` 引用，script 标签在 `me.js` 之后；回落目录 `app/templates/me.html` 已回退到 `origin/main` 基线版本（移除 `pane-longterm`、6 个 `ltm-*` 节点与 `/static/memory-panel.*` 引用），`app/static/memory-panel.*` 已删除；`tests/test_memory_frontend.py` 改为只断言 `web/` 一套与 `web/dist` 契约，9 tests 全 pass。
- **禁改守卫**：7 个入口 HTML 集合不变（无第 8 入口，`test_guard_seven_entry_html_unchanged` passed）；未触碰的 `me.js`/`me.css`/`app.js`/`style.css` 无长期记忆标记（`test_guard_untouched_js_css_no_ltm_markers` passed）。
- **构建产物（只维护 web/）**：`pnpm build` exit 0，`web/dist` 7 入口 HTML 与 `assets/` 契约齐全，dist 中 `assets/me-CJXIdb7j.js` 命中 `/api/memories` 与 `/api/memories/candidates`，`dist/me.html` 含 `pane-longterm` 并引用 `assets/` 产物（见 §1）。

## 6. 公开契约与基线比对

- **OpenAPI baseline `numstat`**：`tests/baseline/openapi-baseline.json` **+311 / −0**；paths 由 **44 → 48**（仅新增 4 个 path key、共 6 个 operation）。
- **深度比对（P20，`memory-polish-contract/deep_compare.log`）**：`added_paths` 恰为 `/api/memories`、`/api/memories/candidates`、`/api/memories/candidates/{cid}`、`/api/memories/{mid}`（`len==4`，`added_exact=True`）；`removed_paths=[]`；其余 **44** 个 path 与 HEAD 全等（`others_count=44`、`others_equal=True`）；`components_equal=True`、`openapi_equal=True`、`info_equal=True`、`top_keys_equal=True`（`['components','info','openapi','paths']`）；新 path 方法列表分别为 `["delete","get"]`、`["get","post"]`、`["post"]`、`["delete","put"]`（`methods_ok=True`）；**`DEEP_COMPARE_PASS=True`**。
- **`/api/chat` 契约未变**：`/api/chat` 属 44 个既有 path，深度比对全等（9 字段响应与既有两次调用行为未变）；`app/routers/chat.py` diff 为空（numstat 空）。
- **005 回归（P20 时点结果）**：`tests/ -k "corrections or known_info"` → **209 passed / 0 failed / 1674 deselected**，24.98s（`memory-polish-contract/batch2.log`）；契约/前端 6 文件（`test_openapi_contract.py`、`test_frontend_contract.py`、`test_evidence_api.py`、`test_memory_frontend.py`、`test_source_search_frontend.py`、`test_source_feedback_frontend.py`）在 PR #3 合并后最终基线 → **44 passed / 0 failed**（0.74s；P20 时点原记录 59 passed / 0 failed，5.88s）。
- **7 入口不变（只维护 web/）**：`web/*.html` 恰 7 个入口（`admin.html`、`chat.html`、`console-denied.html`、`console.html`、`index.html`、`login.html`、`me.html`），`web/dist` 7 个入口 HTML 与 `assets/` 契约齐全；回落目录已回退/删除；`test_guard_seven_entry_html_unchanged` passed。
- **7 个禁改文件 SHA256（PR #3 后最终基线）**：其中 **6 个**与 P01 基线逐一相同；第 7 个 `app/static/app.js` 与 P01 基线不同，原因是 PR #3（N2 甲）已将该文件回退到 `origin/main` 版本、去掉回落接线，`git diff origin/main HEAD -- app/static/app.js` 为空，010 未改动它：
  - `web/src/me.js` `d6402fcbc34893c268fb12580060b9af3ff760059a809162420c07c3901903cf`（一致）
  - `app/static/me.js` `d6402fcbc34893c268fb12580060b9af3ff760059a809162420c07c3901903cf`（一致）
  - `web/src/me.css` `1d001f30ac72fc6fa2ed620c6806c33317b839d05ce6063695290daae0a2c7aa`（一致）
  - `app/static/me.css` `1d001f30ac72fc6fa2ed620c6806c33317b839d05ce6063695290daae0a2c7aa`（一致）
  - `web/src/style.css` `6f8005d801507b2f5ec821eead7d7515c654713171bb13761ab9f4e8078601b2`（一致）
  - `web/src/app.js` `0d8130c346317f429e3391e497348831cc9955a7422bf5fe4a80839ef8ec0cda`（一致）
  - `app/static/app.js` `653568ed3ae0dca285bc8991e7b102340858d65e38de6b140b7146044bf4863c`（当前 SHA256；P01 基线为 `8a4d4374b37749b70c98d052fa15a870941377ebb84c5bfe0b4f1d0ca9d3dfab`，差异来自 PR #3 的 N2 甲回退，010 未改动）
- **写域复核（只读，`memory-polish/P21-T022-writescope-review.log`）**：该快照采集于新建 `validation-evidence.md` 之前；其后我方仅新增本文件，`specs/010-memory-candidates/` 下无越界文件（`dispatches/` 属 orchestrator 台账，非本 agent 写入）。**最终合并 HEAD `9710655` 已按 N2 甲对齐：删除 `app/static/memory-panel.*`、回退 `app/templates/me.html`、测试只断言 `web/`；`git diff origin/main HEAD -- app/templates/me.html` 为空；终版 010 单提交下 `git diff --stat origin/main HEAD` 为 49 files, +6975/-0，`git merge-tree --write-tree origin/main HEAD` 无冲突。**
  - tracked 修改（P21 快照）恰 9 个（与允许清单完全一致，逐文件 numstat）：`.env.example` +4/−0、`app/core/config.py` +3/−0、`app/core/db.py` +25/−0、`app/main.py` **+2/−0**、`app/templates/me.html` +24/−0、`docs/README.md` +1/−0、`docs/decisions.md` +16/−0、`tests/baseline/openapi-baseline.json` +311/−0、`web/me.html` +24/−0；无其他 tracked 修改。R4 对齐后 `app/templates/me.html` +24/−0 已回退（变为 8 个），另同步修改 `docs/README.md`、`docs/decisions.md`、`docs/design/DESIGN-long-term-memory.md`、`tests/test_memory_frontend.py` 并删除 `app/static/memory-panel.js|css`，当前工作区见 `git status --short`。
  - 010 新增文件均在允许清单内（P21 快照）：`app/services/long_term_memory.py`、`app/routers/memories.py`、`docs/design/DESIGN-long-term-memory.md`、`tests/test_long_term_memory.py`、`tests/test_memory_api.py`、`tests/test_memory_manage.py`、`tests/test_memory_frontend.py`、`web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`、`web/tests/memory-panel.test.js`、`specs/010-memory-candidates/**`；其中 `app/static/memory-panel.js` 与 `app/static/memory-panel.css` 已随 N2 甲对齐删除。
  - 其他 untracked 为历史既有未跟踪项（`.specify/`、`.opencode/`、`docs/research/`、`handovers/`、`project-plan.md`、`sessions.md`、`specs/003-*`、作废占位 `specs/008-source-feedback/`），非本特性代码写域，未改动。
  - 禁改清单 diff 逐项全空：7 个前端禁改文件、两份 `chat.html`、`app/routers/me.py`、`app/routers/evidence.py`、`app/routers/chat.py`、`app/services/evidence.py`、`app/services/source_feedback.py`、`app/services/conversation/{orchestrator,policies,guidance,profile,corrections}.py`、`app/services/{agent_runtime,recommend,itinerary,itinerary_flow}.py`、`app/services/conversation/simulation/`、`wtt_core/`，以及所有既有测试文件（`tests/`、`web/tests/` 下唯一 tracked 改动为 baseline 文件本身）。
  - `data/wtt.db` 不存在（`Test-Path` False）。

## 7. 已知局限与非目标

1. **非标准枚举标量保守跳过**：如 `pace="慢"`、`companions="和爸妈"` 在候选生成阶段保守跳过、不自动归类（避免误改写用户原意）。
2. **长期记忆不自动注入**：不注入对话（`/api/chat`、`agent_runtime`）、推荐或行程；场景化读取属 G3 下一项 011，需单独离线评估。
3. **面板交互无真实无头浏览器 E2E**：由 Node 纯函数测试 + API 离线测试 + 静态契约测试覆盖，未跑真实浏览器端到端交互。
4. **来源会话删除后无自动同步清理**：记忆的 `source_session_id` 仍保留原会话 id 作来源标识，接口读取不受影响。
5. **敏感拦截基于固定关键词表**：为保守词表（35 词），非语义分类模型，可能漏掉隐晦表达，需随案例补充词表。
6. **匿名用户不可用长期记忆**：匿名接口一律 401；登录前匿名会话偏好不会自动迁移成长期记忆。
7. **`evidence` 证据片段限制**：为用户原话片段截断（≤60 字，只本人登录接口可见），不回写 `events` 或日志。
