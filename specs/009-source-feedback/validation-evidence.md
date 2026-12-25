# 009 信源反馈与优先级学习（防茧房）验证证据

归档日期：2026-12-26。所有数字取自 D01–D20 的真实日志与 coder 回报；D21 仅做只读复核与 collect-only 复核，不重跑全量。
日志根目录：`C:/Users/mengzhe/AppData/Local/Temp/opencode/`（`source-feedback-baseline/`、`source-feedback-polish/`、`source-feedback-polish-node/`、`source-feedback-polish-contract/`）。

## 1. 基线与最终测试结果

- **基线（改动前，D01）**：全量离线 pytest `1672 passed`，`222.35s`，exit 0；日志 `source-feedback-baseline/pytest-full.log`、元数据 `pytest-full-meta.txt`；`data/wtt.db` 运行前后均不存在（`db-pre.txt`）。
- **最终全量（D18，T019）**：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` → **1790 passed / 0 failed / 0 skipped**，`248.24s`，exit 0；日志 `source-feedback-polish/d18-full-regression.log`；**新增 118 条**（1790 − 1672）。
- **009 新增后端测试分文件**（分文件收集明细日志来自 D18 落盘 `source-feedback-polish/d18-collect-test_source_feedback*.txt`；D21 用 `.venv/Scripts/python.exe -m pytest --collect-only -q <file> -o addopts=""` 只读复核同值，四文件合并 `118 tests collected`，但 D21 复核日志未单独落盘）：
  - `tests/test_source_feedback.py`：**61**
  - `tests/test_source_feedback_api.py`：**40**
  - `tests/test_source_feedback_prompt.py`：**11**
  - `tests/test_source_feedback_frontend.py`：**6**
  - 合计 **118**，与 1790 − 1672 精确对齐。
- **Node 测试（D19，T020）**：`node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js web/tests/walks.test.js` → **70 tests / 70 pass / 0 fail**（exit 0，164ms）；分文件 `source-feedback.test.js` 20、`evidence.test.js` 15、`evidence-search.test.js` 19、`walks.test.js` 16；日志 `source-feedback-polish-node/node-test.log`、`SUMMARY.md`。
- **前端构建（D19）**：`pnpm build` exit 0（1.08s，vite built in 220ms）；dist 共 7 个 js，产物 `web/dist/assets/chat-CI4FxHvI.js` 同时命中 `/api/evidence/feedback` 与 `/api/evidence/priorities`（`all_hits_present=True`）；日志 `pnpm-build.log`、`build-meta.txt`、`dist-scan.log`。
- **契约链（D20，T021）**：`test_openapi_contract.py`、`test_frontend_contract.py`、`test_evidence_frontend.py`、`test_source_feedback_frontend.py`、`test_source_search_frontend.py` 5 文件 **35 passed**（0.99s，exit 0）；日志 `source-feedback-polish-contract/pytest-output.txt`。
- **`data/wtt.db`**：D01、D18、D19、D20、D21 全程 `Test-Path data/wtt.db` 为 False，`-wal`/`-shm` 亦不存在。
- **写域复核（D21 只读）**：`git status --porcelain -uall` tracked 修改恰 12 个（明细见 §6），009 新增文件与规格文档均在清单内，禁改清单 diff 全空（明细见 §6）。

## 2. 反馈三态幂等与隔离

- **三态设值幂等**：`submit_feedback` 仅接受 `up`/`down`/`clear`；状态键为 `(主体, source_key, dimension)`，`dimension` 默认 `"*"`、显式 `""` 为非法（400）；`reason` 限 5 个白名单 code `accurate`/`helpful`/`spammy`/`outdated`/`unreliable` 或空串，其余非法。
- **不刷 `updated_at`**：同 `(value, reason)` 重复提交不改 `updated_at`（登录路径靠 `INSERT ... ON CONFLICT(user_id, source_key, dimension) DO UPDATE ... WHERE source_feedback.value != excluded.value OR source_feedback.reason != excluded.reason`；匿名路径命中同值同 reason 时仅滑动续期 TTL、保留原 `updated_at`），堵住「连点刷新衰减时钟」。`value` 或 `reason` 变化才更新 `updated_at`。
- **`clear` 幂等**：删除该键记录（登录 `DELETE ... WHERE user_id=? AND source_key=? AND dimension=?`；匿名 `_ANON_STORE.pop`），返回中性项 `value="clear"`、`weight=1.0`、`updated_at=""`、`reason_text="未反馈"`；重复 clear 仍成功。
- **匿名不落表 + 滑动 TTL**：匿名主体只写进程内 `_ANON_STORE`（`threading.Lock` 保护），行含 `expires_at`，默认 TTL 86400s（24h，`SOURCE_FEEDBACK_ANON_TTL_SECONDS`）；写/读/列表均先 `_purge_expired_locked`，读取活跃访问滑动续期；不触发任何 SQLite 写入。
- **主体隔离**：以 `(subject_kind, subject_id)` 隔离——登录主体取 `current_user_optional` 的 `user["id"]`（DB `user_id` 直接存原始 `user["id"]`，忽略 body 的 `user_id`）；匿名取 `X-Feedback-Anon-Id` 头（正则 `^[A-Za-z0-9_-]{8,64}$`，`_ANON_STORE` 以原始 header 值作键，非法 400）；登录用户所有 SQL 强制 `WHERE user_id=?`；`get_subject_feedback_rows` 只返回本主体有效行，不泄露他人。匿名 ID 非法在写限流之前返回 400（执行顺序：主体解析 → 匿名 header 校验 → 写限流 429 → 校验/写入）。
- **API 面**：`GET /api/evidence/feedback`（列本主体有效反馈）、`POST /api/evidence/feedback`（写/清）、`POST /api/evidence/feedback/reset`（按 `source_key`/`dimension` 或缺省全清）；POST 用 `request: Request` 手动解析 JSON 对象，保证畸形 body 返回 400 而非 422。
- **落点与测试**：`app/services/source_feedback.py`（703 行，纯函数 + 存储分层 + 优先级视图）、`app/routers/evidence.py`（新增 300 行，4 个操作）、`app/core/db.py`（`source_feedback` 表 10 列 + `UNIQUE(user_id, source_key, dimension)`）、`app/core/config.py`（7 个常量）、`.env.example`（14 行注释+默认值）、`docs/decisions.md`（D-013）。测试：`tests/test_source_feedback.py` 61、`tests/test_source_feedback_api.py` 40。

## 3. 权重公式衰减与限流

- **公式**：`compute_weight(feedback_rows, dimension="*", ...)` 对匹配行累加 `sign * compute_decay(age, half_life)`（`up=+1`、`down=-1`、其余 0），再 `clamp(1.0 + step * net, min_w, max_w)`；默认 `min_w=0.6`、`max_w=1.8`、`step=0.1`、`half_life_days=30`（均来自 config/env，调用时可显式覆盖）。
- **半衰期**：`compute_decay = 0.5 ** (age / half_life)`，`age <= 0` 或 `half_life <= 0` 返回 1.0；30 天半衰期下 30/60 天精确衰减到 50%/25%。
- **无反馈中性**：无匹配行返回精确 `1.0`（`preference_label` 对 1.0 返回空串）。
- **维度作用域**：`dimension="*"` 只算全局行；`dimension=d` 算全局行 + 该维度行（净分线性相加后统一截断，单条记录只在自身维度行计入一次）。
- **有界**：输出恒落在 `[min_w, max_w]`，不会归零也不会无限放大（平台期见 §7④）。
- **限流**：`POST /api/evidence/feedback` 与 `POST /api/evidence/feedback/reset` 共享写限流器（`_enforce_feedback_write_rate_limit`，滑动 60s 窗口），匿名按匿名标识 20/分（`SOURCE_FEEDBACK_RATE_ANON_PER_MIN`）、登录按 `user["id"]` 60/分（`SOURCE_FEEDBACK_RATE_USER_PER_MIN`）；超限抛 429 且在**任何写库/写内存之前**拦截（零写库）；`reset_feedback_limiters()` 供测试隔离。
- **落点与测试**：公式与限流测试集中在 `tests/test_source_feedback.py`（61，含衰减精度、clamp 边界、维度作用域、匿名 TTL 与续期）与 `tests/test_source_feedback_api.py`（40，含 429 零写库、400 校验矩阵、主体隔离）。

## 4. 防茧房优先级与模型代表

- **显式参数注入**：`build_prompt_evidence_text(city, limit=12, weights=None)` 新增可选 `weights`（键为 `evidence_id`），经 `select_prompt_citations_for_group(group, weights)` 选取代表；`weights=None` 委托原 `_select_prompt_citations`。
- **无反馈逐字相等**：`weights` 全为 1.0（差 < 1e-9）时中性短路委托原逻辑，输出与改动前逐字相同（`tests/test_source_feedback_prompt.py` 11 条覆盖，含逐字相等断言）。
- **冲突全值覆盖**：冲突/多值组（`status` 为 `conflicting`/`divergent_opinion` 或存在多个不同 `value`）先按「每个结论值取 factor 最大代表」降序覆盖最多 4 个不同结论值（≤4 个值即 100% 覆盖），剩余名额优先补未出现的 `source_kind`（探索保底），再按 factor 补满至 `min(len, 4)`。
- **单值组探索保底**：非冲突单值组取 `min(len, 2)`，第 1 个为最高 factor，第 2 个优先不同 `source_kind`，否则按 factor 顺位。
- **全量引用不删**：`annotate_priority_groups(groups, feedback_rows)` 浅拷贝 group，保留全部原键与原 `citations` 不动，新增 `priority_citations`（`sort_citations_by_weight` 稳定降序、长度不变、不删条，每项附加 `preference_weight`/`preference_label`）与 `prompt_citation_ids`。
- **公开契约不动**：公开 `credibility`、交叉验证 `status`/`dimension` 与 `citations` 原值不被改写；偏好仅以附加字段与独立接口呈现。
- **预览接口**：`GET /api/evidence/priorities`（`city`/`name`/`dimension`/`limit`/`include_prompt` 参数）返回 `priority_citations` 与 `prompt_text` 预览，不改变 `/api/evidence` 默认响应。
- **落点与测试**：`app/services/evidence.py`（`time_basis_label`、`_prompt_citation_factor`、`_select_prompt_citations_weighted`、`select_prompt_citations_for_group`，+131/-2）、`app/services/source_feedback.py`（`sort_citations_by_weight`、`annotate_priority_groups`）、`app/routers/evidence.py`（`/api/evidence/priorities`）；测试 `tests/test_source_feedback_prompt.py` 11 + `tests/test_source_feedback.py` 中优先级排序/分组用例。

## 5. 来源时间口径与前端契约

- **时间标签矩阵**：服务端 `TIME_BASES` + `time_basis_label(basis)`（`published`→「发布时间」、`collected`→「采集整理时间」、`effective`→「生效时间」，未知/空返回空串）；前端 `timeBasisLabel` 同映射。在线引用 `onlineTimeLabel`：`published_date` 非空 → 「发布时间」；否则仅有 `retrieved_at` → 「检索时间」；都空 → `""`。008 basic 搜索不返回 `published_date`（保存时回退 `collected`），此时展示「检索时间 / 采集整理时间」，不冒充发布时间；守卫测试断言 `published_date` 为空时 `onlineTimeLabel` 绝不返回「发布时间」。
- **前端 6 纯函数**：`web/src/evidence.js` 导出 `sourceKeyFromCitation`、`sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel`、`onlineTimeLabel`、`renderFeedbackControls`（+389/-8 行）；`renderCitation`/`renderDimensionGroup` 第二参数可选，省略时输出逐字不变（既有 `evidence.test.js` 15 条回归保持）。
- **匿名 ID 与事件接线**：匿名 ID 存 `localStorage` 键 `wtt_feedback_anon_id`（格式与后端正则一致）；反馈交互用事件委托挂 `#source-evidence-panel`，`renderFeedbackControls` 输出按钮带 `data-*` 属性；不触碰 `web/src/app.js`、`app/static/app.js`、`web/chat.html`、`app/templates/chat.html`、`web/src/style.css`（diff 全空，见 §6）。
- **构建产物**：`web/dist/assets/chat-CI4FxHvI.js` 同时含 `/api/evidence/feedback` 与 `/api/evidence/priorities`（`dist-scan.log`）。
- **测试**：Node 四文件 70 pass（`source-feedback.test.js` 20、`evidence.test.js` 15、`evidence-search.test.js` 19、`walks.test.js` 16）；静态契约 `tests/test_source_feedback_frontend.py` 6（导出存在、`app.js` 未改且控件归 `evidence.js`、`chat.html`/`style.css` 无 009 标记、7 入口页未改且无新入口）。无头浏览器 E2E 未跑（见 §7⑤）。

## 6. 公开契约与基线比对

- **baseline 改动**：`tests/baseline/openapi-baseline.json` numstat `+222 / -0`；深度比对（`source-feedback-polish-contract/deep_compare.py`、`deep-compare-output.txt`）：
  - `added_paths = ['/api/evidence/feedback', '/api/evidence/feedback/reset', '/api/evidence/priorities']`（恰 3 path），`added_ok=True`、`removed_paths=[]`、`removed_ok=True`；
  - 方法集：`/api/evidence/feedback` = `['get','post']`，`/api/evidence/feedback/reset` = `['post']`，`/api/evidence/priorities` = `['get']`（共 4 个新 operation）；
  - 其余 `others_count=41` 个 path 逐节点完全相等（`others_equal=True`），`components_equal=True`、`openapi_equal=True`、`info_equal=True`；
  - 结论 **`DEEP_COMPARE_PASS=True`**（EXIT_CODE=0）。
- **`/api/chat` 与入口**：`app/routers/chat.py` diff 为空（`/api/chat` 9 字段契约未动）；`web/src/app.js`、`app/static/app.js`、`web/chat.html`、`app/templates/chat.html`、`web/src/style.css` numstat 全空（0 行）；7 个入口页未改、无新入口（`test_source_feedback_frontend.py` 断言）。
- **契约测试**：5 文件 35 passed（见 §1）。
- **写域复核（D21 只读 `git status --porcelain -uall` / `git diff --name-only` / `git diff --numstat`）**：
  - tracked 修改恰 12 个，与允许清单完全一致：`app/core/config.py`(+9/-0)、`app/core/db.py`(+14/-0)、`app/services/evidence.py`(+131/-2)、`app/routers/evidence.py`(+300/-0)、`web/src/evidence.js`(+389/-8)、`web/src/evidence.css`(+85/-0)、`app/static/evidence.js`(+426/-13)、`app/static/evidence.css`(+85/-0)、`docs/README.md`(+1/-0)、`docs/decisions.md`(+16/-0)、`.env.example`(+14/-0)、`tests/baseline/openapi-baseline.json`(+222/-0)。
  - 009 新增文件均在允许清单：`app/services/source_feedback.py`、`docs/design/DESIGN-source-feedback.md`、`tests/test_source_feedback.py`、`tests/test_source_feedback_api.py`、`tests/test_source_feedback_prompt.py`、`tests/test_source_feedback_frontend.py`、`web/tests/source-feedback.test.js`、`specs/009-source-feedback/**`（含本文件）。
  - 其他 untracked 为历史既有非 009 代码项（`.opencode/`、`.specify/`、`docs/research/*.md`、`handovers/`、`project-plan.md`、`sessions.md`、`specs/003-external-agent-testbench/`、作废 `specs/008-source-feedback/`），未改动、非本次写域。
  - 禁改清单逐项 `git diff --name-only -- <path>` 结果**全空**：`web/src/app.js`、`app/static/app.js`、`web/chat.html`、`app/templates/chat.html`、`web/src/style.css`、`app/services/agent_runtime.py`、`app/services/agent_facts.py`、`app/services/conversation/orchestrator.py`、`app/routers/chat.py`、`app/services/conversation/policies.py`、`app/services/tools.py`、`app/services/conversation/guidance.py`、`app/services/conversation/profile.py`、`app/services/recommend.py`、`app/services/itinerary.py`、`app/services/itinerary_flow.py`、`app/services/conversation/simulation/`、`wtt_core/`、既有测试 `tests/test_evidence_model.py`、`tests/test_evidence_api.py`、`tests/test_evidence_crosscheck.py`、`tests/test_evidence_prompt.py`、`tests/test_evidence_frontend.py`、`tests/test_openapi_contract.py`、`tests/test_web_search.py`、`tests/test_web_search_api.py`、`tests/test_web_search_chat_tool.py`、`tests/test_web_search_safety.py`、`web/tests/evidence.test.js`、`web/tests/evidence-search.test.js`。**未发现差异**。
  - `data/wtt.db`：不存在。

## 7. 已知局限与非目标

- ① **匿名反馈只存进程内存 + 滑动 TTL**：默认 24h（86400s），活跃访问会滑动续期，进程重启即清空，不跨浏览器/设备共享，且绝不写 SQLite——这是宪法 III（匿名数据只存进程内存、遵 TTL、不落库）下的合规取舍，不是遗漏。
- ② **模型喂料偏好不自动生效**：偏好权重仅通过显式 `weights` 参数与 `GET /api/evidence/priorities`（含 `include_prompt=1` 的 `prompt_text` 预览）提供；**未自动改写** `agent_runtime.py` 或 `/api/chat` 的默认 prompt，编排层接线需未来单独评估（避免破 007/008 默认契约与两次模型调用不变量）。
- ③ **「查询词改写提升规则命中率」明确不做**：避免改变搜索召回语义、放宽客观规则或放大 Tavily 搜索配额；列为独立课题。
- ④ **公式与作用域局限**：`clamp(1 + step*net)` 在上下限外存在平台期（继续点赞/点踩单调不减/不增但权重不再变化）；维度作用域为「全局净分 + 维度净分」线性相加后统一截断，不是每维度独立权重；衰减为半衰期指数，长期未操作不会归零。
- ⑤ **无跨用户共享信源权重**：不同用户（含匿名主体）之间权重互不影响，不存在全站聚合权重；「我的信源偏好」前端面板交互**无无头浏览器 E2E**，仅由 Node 纯函数测试（70 pass）、API 离线测试与静态契约测试覆盖，真实浏览器人工点击测试未做。
- ⑥ **匿名反馈不合并到登录账号**：匿名期间产生的反馈在登录后不会迁移/合并到账号，需用户自行重新标记。
- ⑦ **其他 backlog**：`GET /api/evidence/priorities` 的 `include_prompt=1` 与 `name/dimension` 过滤组合时 `prompt_text` 仍按整城生成（N2）；前端 toggle clear 请求不带 `dimension`（当前 UI 只写 `"*"` 故不可达，N3）；`app/services/evidence.py` 中 `_format_prompt_citation` 内局部变量 `time_basis_label` 遮蔽同名模块函数（仅可读性）；`_prompt_citation_factor` 对非 dict 类型 `weights` 的容错较窄；`build_prompt_evidence_text` 的宽 `except Exception: return ""` 会把内部异常静默降级为空串（沿用 007 既有行为，未在 009 收紧）。
- ⑧ **SC 样本口径**：SC-003/SC-004 样本量化口径：主体隔离对照见 `test_fb_reset_endpoint`、`test_fb_user_id_in_body_ignored`、`test_user_feedback_isolated_between_subjects` 与 `test_guard_*`（覆盖匿名/登录交叉对照）；加权优先级场景覆盖客观冲突、单值多源、多值三值 3 类，`divergent_opinion` 的加权代表未单列专门用例（分支逻辑与冲突组共享，该状态由 007 `test_evidence_crosscheck.py` 覆盖）——后续可补一条专门用例。
