# POLISH-005 验证与验收证据（T016–T019）

- **Feature**: `specs/005-known-info-list/`（已获知信息清单：可读、可纠正）
- **任务书**: `specs/005-known-info-list/dispatches/POLISH-005.md`（用户 2026-12-25「提前批」预先批准全文）
- **执行日期**: 2026-12-25
- **临时证据根目录（真实 Windows 路径）**: `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/`
- **结论**: 全部验证命令 exit 0；离线端到端冒烟 55 项断言全部通过；OpenAPI baseline 为有意 additive 两条路径且 `/api/chat` 零差异；`data/wtt.db` 前后均不存在；本任务未 commit/push。

---

## 1. 验证命令原文、退出码与通过数

所有命令均按任务书逐条原样执行；命令原文、原始输出、退出码分别保存在临时证据根目录的 `*.meta.txt` 与 `*.output.txt`。

| # | 命令原文 | exit code | 通过数 / 结果 | 证据文件（`C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/`） |
|---|---|---|---|---|
| 1 | `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` | 0 | **1077 passed in 160.44s (0:02:40)**（高于 BE-2 的 1029） | `cmd1_full_pytest.meta.txt`、`cmd1_full_pytest.output.txt` |
| 2 | `.venv/Scripts/python.exe -m pytest tests/test_known_info_view.py tests/test_profile_corrections.py tests/test_session_ownership.py tests/test_session_known_info_api.py tests/test_session_corrections_api.py -o addopts="" -q` | 0 | **216 passed in 18.29s**（5 文件；分文件：`test_known_info_view.py` 27、`test_profile_corrections.py` 121、`test_session_corrections_api.py` 40、`test_session_known_info_api.py` 13、`test_session_ownership.py` 15，见 `cmd2_collect.output.txt`） | `cmd2_new_backend_tests.meta.txt`、`cmd2_new_backend_tests.output.txt` |
| 3 | `node --test web/tests/walks.test.js` | 0 | **tests 16 / pass 16 / fail 0 / skipped 0 / duration_ms 93.9354** | `cmd3_node_walks.meta.txt`、`cmd3_node_walks.output.txt` |
| 4 | `cd web; pnpm build` | 0 | **vite v5.4.21，29 modules transformed，✓ built in 216ms**（产出 `dist/chat.html` 4.20 kB、`dist/assets/chat-KX_PTWaX.js` 25.51 kB） | `cmd4_pnpm_build.meta.txt`、`cmd4_pnpm_build.output.txt` |
| 5 | `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q` | 0 | **14 passed in 1.06s**（`test_openapi_contract.py` 2、`test_frontend_contract.py` 12，见 `cmd5_collect.output.txt`） | `cmd5_contracts.meta.txt`、`cmd5_contracts.output.txt` |
| 6 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/smoke_e2e.py` | 0 | **55 项 PASS 断言，0 FAIL**；端到端冒烟全部通过 | `smoke_e2e.meta.txt`、`smoke_e2e.output.txt`、`smoke_e2e.assertions.txt`、`smoke_e2e.py` |
| 7a | `git status --porcelain -uall` | 0 | 只读复核（见 §6） | `cmd7a_git_status.meta.txt`、`cmd7a_git_status.output.txt` |
| 7b | `git diff --name-only` | 0 | 10 个 tracked 修改（见 §6） | `cmd7b_git_diff_name_only.meta.txt`、`cmd7b_git_diff_name_only.output.txt` |
| 7c | `git diff --stat` | 0 | 10 files changed, 675 insertions(+), 2 deletions(-) | `cmd7c_git_diff_stat.meta.txt`、`cmd7c_git_diff_stat.output.txt` |

### 1.1 端到端离线冒烟（#6）详情

- 命令：`.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/smoke_e2e.py`（脚本写在临时目录，未入库；exit 0）。
- 实现：真实 FastAPI `TestClient` + `FakeLLM` + 临时 SQLite `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/smoke.db`；对 `urllib.request.urlopen`、`socket.create_connection`、`requests.Session.request`、`httpx.HTTPTransport.handle_request` 挂爆炸桩，对 `sqlite3.connect` 挂路径守卫（仅允许冒烟库），并将 `app.services.llm.LLM` / `orchestrator.LLM` 等工厂全部替换为 `FakeLLM`。
- 链路与断言结果：
  1. `POST /api/chat`（FakeLLM，首轮抽取画像：目的地西安 / 同伴父母 / 时长 8 / 必去宽窄巷子、大熊猫基地 / 派生 summary）→ 200；字段集严格等于 004 C1/C9 冻结的 9 字段，无行程生成。
  2. `GET /api/session/{sid}/known-info` → 200；KnownInfoView 5 字段精确匹配；读回西安、必去列表含宽窄巷子、时长 8；不含 `messages`/`_turns`；`FakeLLM` 调用计数未增加（零 LLM）。
  3. `POST /api/session/{sid}/corrections`（`destination replace 成都`、`must_see remove_value 宽窄巷子`、`hours clear`）→ 200；`CorrectionResult` 8 字段精确匹配；`applied` 三项、`known_info` 与 GET 端点一致；派生 `profile["summary"]` 已清理、顶层 `summary` 与 `known_info` 分组均不含旧值（西安 / 宽窄巷子 / 8 小时）；`messages`、`tool_calls`、`turn` 不变；`sqlite3.connect` 调用数与 `conv.itinerary == {}` 断言纠正路径不触库、不追加消息、不生成行程；零 LLM。
  4. 再 `POST /api/chat`（FakeLLM 不再抽取新画像）→ 200；字段集仍为原 9 字段且无 `known_info`；画像返回新目的地成都、时长仍为空、必去不含宽窄巷子；会话画像、响应画像、派生 summary 三个表面均无旧值复活；假模型 prompt 读到新目的地成都。
  5. 全局断言：两轮 `/api/chat` 共 4 次 `FakeLLM` 调用（`json_chat` 2 + `chat_raw` 2），`LLM()` 工厂仅被两轮对话调用 2 次；外部网络/HTTP 调用 0；`sqlite3.connect` 全部指向冒烟库、仓库 `data/wtt.db` 仍不存在。
- 最终通过输出见 `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/smoke_e2e.output.txt`（末尾 `=== 端到端冒烟全部通过：exit 0 ===`）。

### 1.2 OpenAPI 纯 additive 附加复核（BE-2 reviewer 建议脚本复跑）

- 命令：`.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/be2fix_baseline_verify.py`，exit 0；输出留存 `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/be2fix_baseline_verify.output.txt`（对照 `HEAD:tests/baseline/openapi-baseline.json` 与当前文件）：
  - `ADDED_PATHS: ['/api/session/{sid}/corrections', '/api/session/{sid}/known-info']`
  - `REMOVED_PATHS: []`
  - `CHANGED_EXISTING_PATHS: []`
  - `NON_PATHS_CHANGED: False`

---

## 2. 功能范围与契约证据

### 2.1 两个新端点（方法 / 路径 / 用途）

| 方法 | 路径 | 用途与契约 | 实现与证据 |
|---|---|---|---|
| `GET` | `/api/session/{sid}/known-info` | 只读清单 `KnownInfoView`：`{empty, ready, turn, groups[], missing[]}`；`groups[]` 由 `public_profile` 投影出有值的公开字段（scalar/list、服务端中文 label），`missing[]` 为与引导一致的字段级缺口（`primary/hours/companions` 标 `blocking_ready`）；零 LLM/网络/DB、不含 messages/内部字段/策略/密钥；归属不符或不存在统一 404 | `app/routers/session_profile.py`、`app/services/conversation/known_info.py`；`tests/test_known_info_view.py` 27 passed、`tests/test_session_known_info_api.py` 13 passed；冒烟 STEP2 |
| `POST` | `/api/session/{sid}/corrections` | 唯一新 HTTP 写面：确定性整批原子纠正/撤回 `CorrectionOp`（`replace/add/remove_value/clear`，白名单 `PROFILE_FIELDS − {summary}`）；响应 `CorrectionResult`：`{ok, session_id, profile, summary, ready, turn, known_info, applied}`；400/422 整批零写入、429 限流、404 统一模糊；零 LLM、不追加 messages/tool_calls、不触发行程生成 | `app/routers/session_profile.py`、`app/services/conversation/corrections.py`；`tests/test_profile_corrections.py` 121 passed、`tests/test_session_corrections_api.py` 40 passed、`tests/test_session_ownership.py` 15 passed；冒烟 STEP3 |

- 既有 `POST /api/chat` 公开请求/响应字段零变化：`test_chat_response_fields_unchanged`、`test_corrections_then_chat_does_not_resurrect_old_values` 与冒烟 STEP1/STEP4 均锁定 9 字段（无 `known_info`）；OpenAPI baseline 中 `/api/chat` 路径对象与 HEAD 完全一致（`CHANGED_EXISTING_PATHS: []`）。
- 既有 `GET /api/session/{sid}` 字段集不变：`test_legacy_get_session_response_unchanged` 通过。

### 2.2 Vite 与 Jinja 两条路径清单均可用

- **Jinja 路径**：`app/templates/chat.html` + `app/static/app.js` + `app/static/known-info.js` / `known-info.css` / `known-info-mock.js`；由 `tests/test_frontend_contract.py`（12 passed）与 `web/tests/walks.test.js` 中只读渲染、空态、纠正提交、失败提示、撤销与 D1–D3 用例覆盖。
- **Vite 路径**：`web/chat.html` + `web/src/app.js` + `web/src/known-info.js` / `known-info.css` / `known-info-mock.js`；由 `node --test web/tests/walks.test.js`（16 passed，含「Vite 路径：模块暴露 K2/K4 契约端点并渲染清单与多值分割」「Vite 路径：纠正成功用 CorrectionResult 就地刷新，失败不残留」）与 `cd web; pnpm build` 覆盖。
- **Vite 产物只读检查**（`dist_check.py` → `dist_check.output.txt`，exit 0，产物不入库，`.gitignore:47:web/dist/`）：
  - `web/dist/chat.html` 含 `<div class="side-block known-info-block">`；
  - `web/dist/assets/chat-KX_PTWaX.js` 含 `/api/session/{session_id}/known-info`（K4 GET）与 `/api/session/{session_id}/corrections`（K2 POST）真实端点，非 mock 占位。

---

## 3. 归属、隔离与 SC-001～SC-005 对应证据

### 3.1 归属与隔离结果

- **匿名内存会话**：GET/POST 仅走 `_ANON_SESSIONS` TTL 内存；未命中/TTL 过期 → 403/404；匿名不得读写库持久化会话；匿名纠正不触库（`test_anon_http_correction_never_touches_store_db` 爆炸桩、`test_anon_correction_returns_result_and_never_touches_db`），冒烟 STEP3 同证。
- **登录用户**：按 cookie 解析 `user_id` 并校验归属后落库；客户端传入 `user_id` 不采信（`test_client_user_id_never_trusted`）；登录用户不得写匿名内存会话（`test_login_cannot_write_anon_memory_session`）。
- **跨用户与不存在**：GET/POST 均返回一致状态码与一致响应体（404，防探测），见 `test_cross_user_and_missing_are_indistinguishable`（两文件各有）；零写入。
- **零 LLM / 不追加 messages / 不触发行程生成**：`_ForbiddenLLM` 桩 + `conv.messages`/`conv.tool_calls`/`conv.itinerary` 断言（`test_session_known_info_api.py`、`test_session_corrections_api.py`）及冒烟 55 项断言。

### 3.2 SC 对照

| 验收标准 | 对应证据 |
|---|---|
| **SC-001**（清单与公开画像/缺口一致、最小暴露） | `tests/test_known_info_view.py` 27 passed（分组/中文 label/placeholder/缺口与 guidance 条件对齐/确定性/纯函数不触库/无 `_`、策略、密钥字段）；`tests/test_session_known_info_api.py` 13 passed（最小暴露响应键集）；冒烟 STEP2 |
| **SC-002**（纠正生效、旧值失效、多值单删不误伤） | `tests/test_profile_corrections.py` 121 passed；`tests/test_session_corrections_api.py::test_corrections_then_chat_does_not_resurrect_old_values` 与 `test_correction_known_info_matches_get_endpoint`；冒烟 STEP3–STEP4（改目的地/删列表值/clear 时长后派生 summary 与后续 `/api/chat` 均无旧值复活） |
| **SC-003**（非法与越权拒绝、隔离） | `tests/test_session_ownership.py` 15 passed；`test_session_corrections_api.py` 400/422 原子性、NaN/Infinity/非法类型、429 限流、跨用户/不存在一致 404、匿名不落库；`test_session_known_info_api.py` 归属/过期/不存在用例 |
| **SC-004**（契约、回归与离线边界） | 全量 **1077 passed**；契约 **14 passed**；`node --test` **16 passed**；`pnpm build` exit 0；`be2fix_baseline_verify` 仅两条 additive 路径且 `/api/chat` 零差异；冒烟零真实模型/网络调用；`data/wtt.db` 前后 ABSENT（见 §4） |
| **SC-005**（基础可用性与步骤） | `web/tests/walks.test.js` 16 passed（同区渲染、空态、3 步内选择字段→修改/删除→确认、确认/取消、可读错误提示、只转义文本不渲染 HTML、D1–D3）；`test_frontend_contract.py` 12 passed；`pnpm build` 与 `dist_check.output.txt` 证实 Vite 产物含清单块与真实 K2/K4 端点 |

---

## 4. 基线、哈希与 `data/wtt.db` 前后状态

- **13 项哈希不适用说明**：004 的 `baseline-hashes.json` 13 项 SHA-256 匹配（`specs/004-dialogue-guidance-eval/validation-evidence.md` §4.1）适用于 004 冻结口径；005 按 K5 与任务书要求**有意修改** `tests/baseline/openapi-baseline.json`（以及 004 未冻结的 005 范围内文件），因此「13 项哈希未变」在本特性不适用，改为验证 **OpenAPI baseline 纯 additive 变更**：
  - 累计新增路径仅 2 条：`/api/session/{sid}/known-info`（GET）、`/api/session/{sid}/corrections`（POST）；
  - `REMOVED_PATHS: []`、`CHANGED_EXISTING_PATHS: []`、`NON_PATHS_CHANGED: False`（`/api/chat` 零差异），`test_openapi_contract.py` 2 passed；
  - 证据：`be2fix_baseline_verify.output.txt`、`cmd5_contracts.output.txt`、`tests/baseline/openapi-baseline.json`（diff +100 行）。
- **`data/wtt.db` 前后状态**：
  - 运行前：`C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/db_before.txt` → `ABSENT`；
  - 运行后：`C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/db_after.txt` → `ABSENT`；
  - 字节数/SHA-256 不适用（文件不存在）；冒烟脚本另用 sqlite3.connect 路径守卫确认全程零 `data/wtt.db` 访问。

---

## 5. 写域清单与流程/脚手架/台账豁免说明

### 5.1 005 产品改动文件清单（与 plan / 任务书一致）

- **tracked 修改 10 个**（`git diff --name-only`，675 insertions / 2 deletions）：
  `app/main.py`（additive `include_router`）、`app/services/conversation/__init__.py`（导出）、`app/services/conversation/store.py`（`load_session_for_actor`）、`app/static/app.js`、`app/templates/chat.html`、`tests/baseline/openapi-baseline.json`（有意 additive）、`tests/test_frontend_contract.py`（005 断言加固）、`web/chat.html`、`web/src/app.js`、`web/tests/walks.test.js`（005 断言加固）。
- **untracked 新增 005 产品/测试文件 14 个**：
  `app/routers/session_profile.py`、`app/services/conversation/corrections.py`、`app/services/conversation/known_info.py`、`app/static/known-info-mock.js`、`app/static/known-info.css`、`app/static/known-info.js`、`web/src/known-info-mock.js`、`web/src/known-info.css`、`web/src/known-info.js`、`tests/test_known_info_view.py`、`tests/test_profile_corrections.py`、`tests/test_session_corrections_api.py`、`tests/test_session_known_info_api.py`、`tests/test_session_ownership.py`。
- **禁改路径核对**：`app/routers/chat.py`、`app/routers/me.py`、`wtt_core/**`、`app/core/db.py`、004 guidance/simulation/gate 文件、阈值/口径/关键词均不在 `git diff --name-only`；`git diff --cached` 为空（无 stage）。
- **本任务（POLISH-005）唯一仓库写入**：新增 `specs/005-known-info-list/validation-evidence.md`；其余全部写入 `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/`。未改产品代码、测试、baseline 或台账。

### 5.2 流程/脚手架/台账豁免（未混入产品写域，是否提交由人工决定）

`git status --porcelain -uall` 中除上述 005 文件与本证据文件外，还有既有 untracked 的流程/脚手架/台账文件：
`.opencode/commands/speckit.*.md`、`.specify/**`、`sessions.md`、`project-plan.md`、`handovers/`、`docs/research/`、`specs/003-external-agent-testbench/**`、`specs/005-known-info-list/` 下设计/契约/计划/任务/dispatches/checklists 文档（含本任务书 `POLISH-005.md`）。这些文件属流程脚手架与台账，不属本次产品写域，是否提交由人工裁决；`web/dist/` 由 `.gitignore:47` 忽略，构建产物不入库。

---

## 6. 已知局限

1. **离线边界**：`FakeLLM` + `TestClient` 结果代表代码逻辑与契约验收，**不等于真实 GLM 线上效果**；真实模型录制/联调需单独审批（本期零真实 LLM/网络调用）。
2. **`?mock=1`**：仅开发期前端走查用，非生产数据来源；生产路径走 K2/K4 真实端点（见 `dist_check.output.txt`）。
3. **D4 既有转义问题（未改，列 backlog）**：`renderProfile` 未转义在 Jinja 路径 `app/static/app.js:146-172` 与 Vite 同源路径 `web/src/app.js` **两条路径均存在**，Vite 生产路径会暴露；005 新增清单渲染本身只做文本转义，但该既有问题本次未改，后续需单独任务同时修两条路径。
4. **`known_info` 200 OpenAPI schema 为 `{}`**：`GET /api/session/{sid}/known-info` 未声明 `response_model`，baseline 中 200 响应 schema 为 `{}`；响应字段由 `tests/test_known_info_view.py`、`tests/test_session_known_info_api.py` 契约测试与 `specs/005-known-info-list/data-model.md` 锁定，非 OpenAPI schema 校验。
5. **小程序 mvp 不在本期**：`products/miniapp/mvp/tests/` 仅纳入全量回归（1077 passed 的一部分），未交付小程序端清单/纠正 UI。

---

## 7. 声明

- 本任务（POLISH-005）**未 commit、未 push、未 `git add -A`、未派生子代理**；无 staged 改动。
- 全部原始命令输出与退出码见 `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/`，可与本报告数字逐项核对。

---

## 8. 真实 GLM 有限冒烟（单独审批）

- **依据与批准**：用户 2026-12-25 明确批准 `specs/005-known-info-list/dispatches/REAL-GLM-005.md` 全文；执行日期 2026-12-25。目的：给 005 补真实模型证据边界，**不改默认离线测试行为、不改产品代码/阈值/测试**。
- **凭证**：已使用共享凭证（来自 `D:\fs\workspace\projects\wtt_refactored\.env`），仅在验证进程内注入 `GLM_API_KEY` / `SECRET_KEY` / `GLM_MODEL`（`app/core/config.py` 在 import 时要求 `SECRET_KEY` 存在）；未复制到本项目根、未写入脚本/日志/报告/响应明文；`git status --porcelain -uall` 不含 `.env`。
- **调用统计**：
  - 模型：`glm-4-flash`（4 次调用全部为该模型，无 fallback/重试）；上限 6 次，**实际 4 次**，失败 0 次；总耗时 **9.323s**。
  - 逐次耗时（由 `openai.resources.chat.completions.Completions.create` 计数器记录）：#1 `chat1` 抽取 2.905s、#2 `chat1` 回复 1.138s、#3 `chat2` 抽取 3.677s、#4 `chat2` 回复 1.318s。
  - 命令 0（逻辑预演 `--dry-run`，FakeLLM、**0 次真实模型调用**，0.051s）：`.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/real_glm_smoke.py --dry-run` → exit 0，27 硬判据 PASS / 0 DIFF。
  - 命令 1（真实链路）：`.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/real_glm_smoke.py` → exit 0，4 次真实调用、9.323s、**28 项硬判据 PASS / 0 FAIL、9 项与 `scripted_logic` 差异（DIFF）**。
- **隔离**：`app.core.db.DB_PATH` 与 `app.core.config.DB_PATH` 均指向 `C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/isolated.db`，`sqlite3.connect` 路径守卫记录 6 次连接全部指向该隔离库；`data/wtt.db` 运行前后均 **ABSENT**（`Test-Path data/wtt.db` = `False`）。

### 8.1 链路通过/失败详情（与 `scripted_logic` 的差异原样记录）

| 步骤 | 结果 | 详情 |
|---|---|---|
| STEP1 `POST /api/chat`（真实抽取 + 回复 2 次） | 硬判据 PASS / 抽取有差异 | 200；9 字段集不变、`tool_calls=[]`、无行程生成；真实首轮抽取 `destination=西安, primary_intensity=3, secondary=["美食/感官"], hours=8, companions=父母, must_see=["兵马俑","大雁塔"]`。**差异**：真实 `glm-4-flash` 未填 `primary`（把「吃美食」归入 `secondary`），也未输出 `summary` 画像字段；离线 `FakeLLM` 填 `primary=美食/感官` 并输出 `summary`；顶层 `summary` 由画像派生为「次要：美食/感官 · 8 小时 · 同伴：父母 · 必去：兵马俑、大雁塔」。 |
| STEP2 `GET /api/session/{sid}/known-info` | 硬判据 PASS / 分组有差异 | 200；`KnownInfoView` 5 字段精确匹配、零 LLM 调用、不含 `messages`/`_turns`；读回西安、必去含兵马俑、时长 8。**差异**：`groups=['companions','destination','hours','must_see','primary_intensity','secondary']`、`missing=['primary']`，与离线脚本的 `primary` + `summary` 分组不同。 |
| STEP3 `POST /api/session/{sid}/corrections`（`destination replace 成都`、`must_see remove_value 兵马俑`、`hours clear`） | **PASS** | 200；`CorrectionResult` 8 字段精确、`applied` 三项全 ok；纠正后 `profile` 为 `destination=成都, must_see=["大雁塔"]`，`hours` 不存在、派生 `profile["summary"]` 已清理；顶层 `summary` 与 `known_info` 分组均不含旧值（西安/兵马俑/8 小时），`known_info` 与 GET 端点一致；零额外 LLM、不追加 `messages`/`tool_calls`、不增 `turn`、不生成行程、匿名纠正零 `sqlite3.connect`。 |
| STEP4 再 `POST /api/chat`（"继续聊聊"，真实抽取 + 回复 2 次） | **DIFF / 旧值复活（验收判据 2 在本轮不成立）** | 200；9 字段集不变且无 `known_info`，无行程生成；但真实抽取返回 `destination=西安, origin=成都, hours=8, must_see=["大雁塔","兵马俑"], companions=父母, secondary=["美食/感官"], primary_intensity=3`，使旧值「西安」「兵马俑」「8 小时」在 `profile`、会话画像与派生顶层 `summary` 中复活（「成都」被误抽为 `origin`）。共 **9 项 DIFF**（见 `real_glm_report.json` 的 `diffs`）；`companions=父母` 未变。 |

- **差异观察（仅记录，不改代码）**：`_build_extract_messages` 会把当前画像与全部用户原话一并交给抽取模型并要求「综合以上全部内容抽取」；真实 `glm-4-flash` 在第二轮从首轮用户原话重新抽回西安/兵马俑/8 小时，并把纠正后的成都误标为 `origin`。离线 `FakeLLM` 第二轮返回 `{}`，因此 `scripted_logic` 未暴露该现象。
- **链路结论**：HTTP 状态、字段集、纠正生效（STEP3）、零额外 LLM、调用上限、模型名、库隔离等 **28 项硬判据全通过**；但**第二轮真实 `/api/chat` 出现旧值复活**，故「旧值不在 `profile`/`known_info`/顶层摘要」这条判据仅在纠正当刻成立、在后续真实对话轮**未通过**。按任务书如实记录，**未回改产品代码、阈值或既有测试来迎合真实模型**。

### 8.2 临时脚本、日志与扫描证据

- 临时目录（真实 `C:/` 绝对路径）：`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/`
  - 脚本：`real_glm_smoke.py`（主冒烟，含 `--dry-run` 逻辑预演）、`secret_scan.py`（密钥明文只读扫描）。
  - 原始输出：`real_glm.log`、`real_glm.console.txt`、`real_glm_report.json`、`dry_run.log`、`dry_run_report.json`、`secret_scan.txt`、`secret_scan.json`、`git_status.output.txt`、`isolated.db`（隔离库）。
- **密钥泄漏扫描**：命令 3 `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-005/secret_scan.py` → exit 0；扫描范围含上述全部脚本/日志/报告/响应与**本节**，逐项比对共享凭证各密钥值及赋值形态，`LEAK_HITS=0`、`LEAK_FREE=True`；扫描器不打印任何凭证值；`git status --porcelain -uall` 不含 `.env`；`data/wtt.db` 前后 absent。
- **局限与边界**：仅 **1 个匿名会话、1 组首轮文本、4 次真实模型调用**的有限冒烟，**≠ 全量真实模型评估结论**；004 的 `scripted_logic` 基准结论**未被本次替代**（本次反而暴露其未覆盖的真实模型旧值复活风险）。本次未改产品代码、既有测试、`tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js`、`wtt_core/**`、`app/routers/chat.py`、`app/routers/me.py` 及 004 guidance/simulation/gate；未 commit/push、未派生代理、未 `git add -A`。

---

## 9. 方案 B 真实 GLM 回归（B3）

- **任务书与批准**：用户 2026-12-25「批准 B1–B3 全部」；依据 `specs/005-known-info-list/dispatches/FIX-B3-prompt-and-real-glm.md` 与 `FIX-RESURRECTION-PLAN.md` §2 方案 B（B3）。在 B1（墓碑）与 B2（服务端确定性守卫）验收通过后的工作区上执行。
- **prompt 暴露面改动**：`app/services/conversation/prompts.py` 的 `EXTRACT_PROMPT` 规则与 `_build_extract_messages` 改为：只把 `public_profile(conv.profile)`（权威公开画像，剔除 `_void` 等 `_` 内部键）交给模型，附解码后的「已作废旧值」纯文本声明（不含 `_void` 键/`op`/`field`/`turn`/编码串）；明确「当前画像为权威、历史中被纠正旧值作废、无新信息返回 `{}`、`origin` 仅在明确出发地时填」。真实下发给模型的抽取 prompt 暴露面经 `openai.resources.chat.completions.Completions.create` 拦截核对（chat2 与 variant 各 1 次）：`has_void_key=False`、`has_internal_key=False`、四项权威声明齐全。
- **凭证与隔离**：共享凭证 `D:\fs\workspace\projects\wtt_refactored\.env` 仅进程内注入 `GLM_API_KEY`/`SECRET_KEY`/`GLM_MODEL`；`app.core.config.DB_PATH` 与 `app.core.db.DB_PATH` 指向 `C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-b3/isolated.db`，`sqlite3.connect` 路径守卫记录 7 次连接全部指向该隔离库（或 `:memory:`）；`data/wtt.db` 运行前后均 **ABSENT**。失败即停、实际 0 失败/0 重试。

### 9.1 真实调用统计与验证命令

- **模型与次数**：`glm-4-flash`，上限 6 次，**实际 6 次**（主链路 4 次 + 改主意/出发地变体 2 次），失败 0 次；总耗时 **10.688s**。
  - 逐次耗时（`Completions.create` 计数器）：#1 `chat1` 抽取 3.104s、#2 `chat1` 回复 2.790s、#3 `chat2` 抽取 1.256s、#4 `chat2` 回复 0.914s、#5 `variant` 抽取 1.371s、#6 `variant` 回复 1.030s。
- **命令与结果**（逐条列出退出码 / 真实调用次数 / 耗时）：

| # | 命令 | 退出码 | 结果 |
|---|---|---|---|
| 0 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-b3/real_glm_b3.py --dry-run` | 0 | 逻辑预演，FakeLLM，**0 次真实调用**，0.066s；49 PASS / 0 FAIL，原 9 项 DIFF 消解 9/9 |
| 1 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-b3/real_glm_b3.py` | 0 | **6 次真实调用**、10.688s；**49 PASS / 0 FAIL**（含原 28 项硬判据全过 + 21 项 B3 增补）；**原 9 项 DIFF 全消（9/9）** |
| 2 | `.venv/Scripts/python.exe -m pytest tests/test_extract_prompt_authority.py tests/test_correction_guard.py tests/test_correction_tombstone.py -o addopts="" -q` | 0 | **89 passed in 2.07s**（新增 13 项 prompt 权威/暴露面离线断言） |
| 3 | `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` | 0 | **1166 passed in 158.82s**（≥1077+） |
| 4 | `node --test web/tests/walks.test.js` | 0 | **tests 16 / pass 16 / fail 0**（duration_ms 85.9551） |
| 5 | `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q` | 0 | **14 passed in 0.71s** |
| 6 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-b3/secret_scan.py` | 0 | 扫描 16 个文件 × 6 个密钥值，`leak_hits=[]`、`LEAK_FREE=True`；`git status --porcelain -uall` 不含 `.env`；`data/wtt.db` absent |

### 9.2 原 9 项 DIFF 逐项结果（对齐 §8.1 / `real-glm-005/real_glm_report.json` 的 `diffs` 名称）

| # | 原 DIFF 名称 | B3 实测结果 |
|---|---|---|
| 1 | 再对话 chat2_profile 不含旧值 西安 | **PASS（消解）**，`chat2_profile={"destination": "成都", "companions": "父母", "must_see": ["大雁塔"]}` |
| 2 | 再对话 chat2_profile 不含旧值 兵马俑 | **PASS（消解）** |
| 3 | 再对话 chat2_summary 不含旧值 兵马俑 | **PASS（消解）**，顶层 `summary="同伴：父母 · 必去：大雁塔"` |
| 4 | 再对话 chat2_summary 不含旧值 8 小时 | **PASS（消解）** |
| 5 | 再对话 conv_after_profile 不含旧值 西安 | **PASS（消解）**，公开字段无西安；仅 `_void` 内部墓碑保留 ASCII 转义旧值（设计如此，不进公开面/prompt） |
| 6 | 再对话 conv_after_profile 不含旧值 兵马俑 | **PASS（消解）**，同上 |
| 7 | 再对话画像目的地仍为成都 | **PASS（消解）**，`destination="成都"` |
| 8 | 再对话画像时长仍为空 | **PASS（消解）**，`hours` 不存在 |
| 9 | 再对话画像必去仍不含已删项 | **PASS（消解）**，`must_see=["大雁塔"]` |

- 附加硬判据：`origin` 不在画像（`origin=None`）、`companions=父母` 未变、`GET /api/session/{sid}/known-info` 5 字段且无旧值、`/api/chat` 9 字段不变、STEP1/STEP2/STEP3/STEP4 全部 28 项原硬判据 + 21 项 B3 增补硬判据共 **49 PASS / 0 FAIL**。

### 9.3 改主意 / 出发地变体与残留风险

- **真实变体（#5/#6，2 次调用）**：在 STEP4 干净画像基础上本轮明确说「还是改去西安吧，从天津出发」。真实抽取与守卫后画像：`{"destination": "西安", "companions": "父母", "must_see": ["大雁塔"], "origin": "天津"}`，顶层摘要无旧值。证明明确改主意时墓碑正确解禁 `西安`，明确出发地时 `origin=天津` 正确写入，而旧值 `兵马俑`/`8 小时` 未误放、**未过度拦截**。
- **实测差异 / 残留风险（如实记录，未改守卫或代码迎合）**：
  1. B2 reviewer 提示的同轮启发式残留风险在离线确定性核对中**仍存在**：`_affirmative_remention("西安", "还是改去西安吧，8小时改成6小时") == False`（同轮后续分句含「改成」触发 `_LATER_REVOKE_MARKERS`，误拦 `西安`），而 `6小时` 解禁为 `True`。本包按任务书要求**不放宽 B2 守卫**，如需修复须另开任务书。
  2. 本轮真实 `glm-4-flash` 首轮未输出 `primary`/`secondary`/`summary` 画像字段（与 §8 的另一轮真实输出及离线 `scripted_logic` 的 `primary`+`summary` 分组存在模型输出波动），属真实模型非确定性，与原 9 项旧值复活 DIFF 无关；STEP1/STEP2 硬判据仍全通过。
  3. 会话内部 `conv.profile["_void"]` 按 B1 设计保留 ASCII 转义旧值用于确定性守卫，不暴露于 `public_profile`、`known_info`、`/api/chat` 响应或抽取 prompt。

### 9.4 密钥扫描、工作区状态与局限

- **密钥明文扫描**：`secret_scan.py` 对 `fix-b3/` 内全部脚本/日志/报告/隔离库、`validation-evidence.md`、`prompts.py`、`tests/test_extract_prompt_authority.py` 逐项比对共享凭证密钥值及赋值形态，结果 **`leak_hits=[]`、`LEAK_FREE=True`**，扫描器不打印凭证值；`git status --porcelain -uall` 不含 `.env`；`data/wtt.db` 运行前后 absent。
- **写域**：仅 `app/services/conversation/prompts.py`、新增 `tests/test_extract_prompt_authority.py`、`specs/005-known-info-list/validation-evidence.md` 本节及 `C:/Users/mengzhe/AppData/Local/Temp/opencode/fix-b3/` 临时产物；未改 `_merge_profile`、B2 守卫、004 guidance/simulation/gate、`wtt_core/**`、`app/routers/chat.py`/`me.py`、`tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js` 既有断言；未 commit/push、未派生代理、未 `git add -A`。
- **局限**：仅 **1 个匿名会话、1 组首轮文本、6 次真实模型调用（含 1 组变体）**的有限冒烟，**≠ 全量真实模型评估结论**；004 的 `scripted_logic` 基准结论**未被本次替代**；prompt 本身不能提供确定性保证，旧值不复活与 `origin` 防幻觉的确定性来自 B2 服务端守卫。

---

## 10. 真 LLM 多场景加量回归（R1）

- **任务书与批准**：用户 2026-12-25「批准串行」（R1→R2）；依据 `specs/005-known-info-list/dispatches/REAL-GLM-EXPAND-R1.md`。基线 `40f4d4f`（B1–B4 修复后）；执行日期 2026-12-25。目的：把真实 GLM 验证从「1 会话 6 次调用」扩展到 **10 剧本 × 2 轮**，检验 B1 墓碑 + B2 确定性守卫 + B3 权威 prompt + B4 字段隔离在真实 `glm-4-flash` 多场景下的稳定性；**任何差异如实记录，未改产品代码/守卫/阈值/既有测试**。
- **凭证**：已使用共享凭证（来自 `D:\fs\workspace\projects\wtt_refactored\.env`），**仅进程内注入** `GLM_API_KEY` / `SECRET_KEY` / `GLM_MODEL`（`app/core/config.py` import 时要求 `SECRET_KEY`）；未复制到本项目根、未写入脚本/日志/报告/响应/回报明文。
- **隔离**：`app.core.config.DB_PATH` 与 `app.core.db.DB_PATH` 均指向 `C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-005/isolated.db`；`sqlite3.connect` 路径守卫记录全部连接仅指向该隔离库或 `:memory:`；`data/wtt.db` 运行前后均 **ABSENT**；匿名 `TestClient` 会话，不触真实用户数据。

### 10.1 调用统计与验证命令

| # | 命令 | 退出码 | 结果 |
|---|---|---|---|
| 0 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-005/real_glm_r1.py --dry-run` | 0 | 逻辑预演（`FakeLLM`，**0 次真实调用**，0.102s）；10 剧本 257 项检查：255 PASS / 0 FAIL / 2 DIFF（2 项 DIFF 已预警 S04/S10 守卫行为） |
| 1 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-005/real_glm_r1.py` | 0 | **41 次真实调用**，**91.006s**；10 剧本 260 项检查：**258 PASS / 0 FAIL / 2 DIFF**；逐剧本 **8 PASS / 0 FAIL / 2 DIFF** |
| 2 | `.venv/Scripts/python.exe C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-005/secret_scan.py` | 0 | `leak_hits=[]`、`LEAK_FREE=True`（见 §10.5） |

- **模型与上限**：`glm-4-flash` **41/41 次**（禁用 `glm-4.7`，无 fallback）；脚本硬上限 `MAX_CALLS=60`、总耗时上限 `DEADLINE_S=600`、**失败即停**、单次重试上限 1（**实际 0 失败 / 0 重试**，调用记录 `error=null` 41/41）。S08 轮 2 共 3 次调用（抽取 1 + 带 tools 回复 1 + 服务端去掉 tools 后的文字补救回复 1，属既有 `orchestrator.py` 编排，非失败重试）。
- **链路覆盖**：每剧本均为「轮 1 `POST /api/chat`（2 次调用）→ `GET /api/session/{sid}/known-info` → `POST /api/session/{sid}/corrections` → 纠正后 `GET known-info` → 轮 2 `POST /api/chat`（2 次调用，S08 为 3 次）→ 最终 `GET known-info`」；总调用 41 = 10×4 + 1。

### 10.2 逐剧本 PASS/FAIL/DIFF 汇总

每个剧本均逐项核对：HTTP 状态、`/api/chat` 9 字段不变且无 `known_info`、`KnownInfoView` 5 字段、`CorrectionResult` 8 字段、`applied` 全 ok、GET/corrections 零 LLM、匿名纠正不追加 `messages`/`tool_calls`/不增 `turn`/不触库、旧值（含派生 `profile["summary"]`）不在 `profile`/`known_info`/顶层 `summary`、公开面无 `_void`/`_turns`、`origin` 规则、纠正后新值与轮 2 后新值生效。

| 剧本 | 场景 | 真实调用 | 结果 | 关键实测要点 |
|---|---|---|---|---|
| S01 | `replace` 改城市 + 改同伴 | 4 | **PASS**（25/25） | 西安→成都、父母→朋友；轮 2「继续聊聊」后三表面与 `known_info` 无 西安/父母，新值保持 |
| S02 | `remove_value` 多值列表单删 | 4 | **PASS**（25/25） | 首轮 `must_see=[故宫,天坛,颐和园]`；删「天坛」后 `[故宫,颐和园]`，轮 2 无复活 |
| S03 | `clear` 清时长 | 4 | **PASS**（25/25） | 首轮 `hours=8` + `primary=恢复/逃离(4/5)`；clear 后 `hours` 不存在、顶层摘要无「8 小时」，轮 2 未复活 |
| S04 | 改主意肯定解禁 + 合法「从…出发」 | 4 | **DIFF**（24 PASS / 1 DIFF / 0 FAIL） | 合法 `origin=天津` 正确写入并保留；但轮 2「还是改去西安吧，从天津出发」后 `destination` 仍为 `成都`，未解禁旧值 `西安`（详见 §10.3 #1） |
| S05 | 否定语境不解禁 | 4 | **PASS**（27/27） | 轮 2「不去西安了，也不是父母一起去了，不去兵马俑了」：西安/父母/兵马俑/8 小时均未复活，新值 成都/朋友 保持 |
| S06 | 无证据 `origin` 拦截 | 4 | **PASS**（23/23） | 轮 2 仅提及天津小吃、无出发地证据；`origin` 未写入画像/`known_info`/顶层摘要；离线守卫核对 `guard_filtered_profile(...,{"origin":"天津"}, ...)={}` |
| S07 | 合法「从天津出发」写入 `origin` | 4 | **PASS**（26/26） | 首轮 `origin=天津` 写入；纠正 `hours 6→5` 后保留；轮 2「还是从天津出发，改去上海玩吧」→ `origin=天津, destination=上海` |
| S08 | 同轮「改去 X 吧，8小时改成6小时」字段隔离 | 5 | **PASS**（25/25） | 纠正 `destination 西安→成都` + `hours clear` 后，轮 2 解禁文本 `西安` 且写入数值 `hours=6`，旧值「8 小时」在三表面全清；字段隔离生效 |
| S09 | 多值列表单删 + 列表整体替换 | 4 | **PASS**（25/25） | `must_see` 单删「天坛」保留 故宫/颐和园；`interests` 整体替换为 `[咖啡馆,博物馆]`；天坛/古建筑无复活 |
| S10 | 清同伴 + 清时长 + 删必去后重给新值 | 4 | **DIFF**（24 PASS / 1 DIFF / 0 FAIL） | 清后旧值 8 小时/兵马俑 全清、轮 2 `hours=5` 生效；但轮 2「改成和朋友一起去，玩5小时」后 `companions` 未生效（详见 §10.3 #2） |

### 10.3 真实差异（DIFF）如实记录 —— 未放宽守卫、未改代码

1. **S04 改主意未解禁（VALUE DIFF）**：轮 2 真实输入「还是改去西安吧，从天津出发」，真实模型意图明确改回西安；当前 B4 守卫 `_affirmative_remention("西安", "还是改去西安吧，从天津出发", "destination") == False`（离线复核 `diff_analysis.json`），导致 `destination` 仍为 `成都`；同时 `origin=天津` 正确通过 `_origin_supported`。根因观察：`_revoke_scopes("从天津出发")` 在该后分句无撤回标记时返回空集，而 `_is_past_or_revoked` 将空集按「整轮撤回」处理，连带拦下前一分句的肯定重提。与 §9.3 中 B3 时点「明确改主意解禁 `西安`」的实测表现不同（B4 引入后行为变化）；**按任务书不放宽 B2/B4 守卫**，另开任务书评估。
2. **S10 新同伴未生效（VALUE DIFF）**：首轮真实抽取 `turn1_profile={"destination":"西安","hours":8,"must_see":["兵马俑"]}`，**未输出 `companions=父母`**（真实模型输出波动，同 §8/§9 曾出现未输出 `primary`/`secondary`/`summary`），因此 `companions clear` 无旧值可清；轮 2「改成和朋友一起去，玩5小时」后 `companions` 仍未进入画像。离线复核 `_affirmative_remention("朋友", "改成和朋友一起去，玩5小时", "companions") == False`（同样受 #1 的空集过度撤回影响）。**未改 `prompts.py`/守卫迎合模型**。
3. **其余硬判据全部 PASS（0 FAIL）**：全部 10 剧本的 HTTP 状态、字段契约、纠正当刻旧值清理、零 LLM 端点、零库访问、调用上限与模型名、总耗时上限、DB 隔离均通过；`origin` 无证据拦截（S06）与合法写入（S04/S07）正确；S08 同轮字段隔离正确。

### 10.4 临时脚本与证据路径

- 临时根目录（真实 `C:/` 绝对路径）：`C:/Users/mengzhe/AppData/Local/Temp/opencode/real-glm-expand-005/`
  - 脚本：`real_glm_r1.py`（主回归，含 `--dry-run` 逻辑预演）、`secret_scan.py`（密钥明文只读扫描）。
  - 证据：`real_glm_r1_report.json`、`real_glm_r1.log`、`real_glm_r1.console.txt`、`dry_run_report.json`、`dry_run.log`、`dry_run.console.txt`、`r1_digest.txt`、`diff_analysis.json`、`s08_calls.txt`、`secret_scan.json`、`secret_scan.txt`、`git_status.output.txt`、`db_before.txt`、`db_after.txt`、`isolated.db`。

### 10.5 密钥扫描、工作区状态与局限

- **密钥明文扫描**：`secret_scan.py` 对临时目录全部脚本/日志/报告/隔离库及 `validation-evidence.md`、`correction_guard.py`、`prompts.py` 逐项比对共享凭证各密钥值及赋值形态，结果 **`leak_hits=[]`、`LEAK_FREE=True`**，扫描器不打印凭证值；`git status --porcelain -uall` 不含 `.env`，仓库内仅本节为 R1 新增；`data/wtt.db` 前后 **ABSENT**。
- **局限**：本次为 **10 个匿名会话、20 轮对话、41 次真实 `glm-4-flash` 调用**的多场景有限样本，**≠ 全量真实模型效果评估结论**；004 的 `scripted_logic` 基准结论**未被本次替代**（本次仅补充真实模型边界证据并暴露 B4 守卫在「肯定重提 + 无撤回标记后续分句」组合下的过度撤回行为）。未改产品代码、既有测试、OpenAPI/前端 baseline、004/005 既有文件与既有断言；未 commit/push、未派生代理、未 `git add -A`、未写 `.env` 到仓库。



