---
description: "Task list — 005 已获知信息清单（可读、可纠正）"
---

# Tasks: 已获知信息清单（可读、可纠正）

**Input**: `specs/005-known-info-list/` 的 plan.md、spec.md、research.md、data-model.md、contracts/known-info-contracts.md、quickstart.md

**Prerequisites**: 004 已闭环并本地提交 `244c4f2`（未 push）；复用 `wtt_core/profile.py`、`app/services/conversation/{profile,models,__init__,store}.py`、现有 `/api/chat` 与会话存储；不重写 004 guidance/simulation/gate。

**Tests**: 本特性按 constitution 与 spec/quickstart 要求测试先行（TDD）；后端新增独立测试文件，前端 additive 扩展既有 walks/契约用例（不弱化既有断言）。所有 pytest 加 `-o addopts=""`，默认零真实 LLM/网络/真实 `data/wtt.db`。

**Organization**: Feature Phase = Setup → Foundational → US1（P1 可读清单）→ US2（P2 纠正/撤回）→ Polish。并行判据 = 写域不重叠 + 无未完成依赖；同一文件（`routers/session_profile.py`、`chat.html`/对话页静态资源、`walks.test.js`）跨 US1/US2 顺序由单一前端/后端 owner 连续做，不标跨阶段 `[P]`。

> **启动门提醒（orchestrator）**：`/speckit.tasks` 只生成清单；派发 coder 前 MUST 先把每批任务书写入 `specs/005-known-info-list/dispatches/` 交人工显式批准；批准并验收后 orchestrator 才勾 `[X]`。子代理不得 commit/push、不得派生、不得越写域。

## Path Conventions

- 后端：`app/services/conversation/`（`known_info.py` 新增、`corrections.py` 新增、`store.py`/`__init__.py` 仅 additive）、`app/routers/session_profile.py`（新增薄 router）、`app/main.py`（仅 additive include 一行）。
- 前端：`app/templates/chat.html` 与 `app/static/` 对话页 JS/CSS（现有文件增量，不重命名 7 入口与 `assets/`）。
- 测试：`tests/test_known_info_view.py`、`tests/test_profile_corrections.py`、`tests/test_session_ownership.py`、`tests/test_session_known_info_api.py`、`tests/test_session_corrections_api.py`（均新增）；`web/tests/walks.test.js`、`tests/test_frontend_contract.py`、`tests/test_openapi_contract.py`、`tests/baseline/openapi-baseline.json` 为 additive/有意更新。
- 只读复用不改：`wtt_core/profile.py`、`app/routers/chat.py`、`app/routers/me.py`、`app/services/conversation/{guidance,orchestrator,prompts,policies,simulation/*}.py`。

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: 确认 004 提交后离线基线绿、契约与工作区状态可作 additive 对照；只读，不改业务代码。

- [X] T001 运行离线基线 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`，确认 004 后全量通过、失败 0；运行前后检查 `data/wtt.db` 不存在或记录字节/哈希（涉及 `tests/`、`products/miniapp/mvp/tests/`、`data/wtt.db`）。
- [X] T002 [P] 只读记录变更前对照：`tests/baseline/openapi-baseline.json` 哈希、`node --test web/tests/walks.test.js` 与 `test_frontend_contract.py`/`test_openapi_contract.py` 当前状态、`git status --porcelain -uall` 与 `git diff --name-only`；作为本特性“仅 additive 新端点/可选字段、不改 `/api/chat`”的复核基线，结果写入任务回报（不强制新证据文件）。

---

## Phase 2: Foundational (Blocking HTTP/归属共享内核)

**Purpose**: 写端点与读端点共用的“会话归属感知加载”边界；additive、测试先行、保持绿；不做纠正/视图业务。

- [X] T003 [P] 创建预期失败的 `tests/test_session_ownership.py`：匿名 sid 经内存 `_anon_get`/`_ANON_SESSIONS`+TTL 命中/过期未命中且不触库；登录用户会话 `user_id` 匹配命中、不匹配/不存在返回 None；禁止无归属的盲 `load_session`+`save_session` 跨匿名/库存储写。约束引用 `data-model.md` §4 归属/匿名模型（`CorrectionRequest.user`、匿名 `_ANON_SESSIONS`/`_anon_get`、登录 `user_id` 作用域、403/404 统一）、contracts K5、research R4。
- [X] T004 在 `app/services/conversation/store.py` 以 additive 方式实现归属感知加载（如 `load_session_for_actor(sid, user)`：匿名走 `_anon_get`/`_ANON_SESSIONS`+`ANON_TTL`，登录走既有 `user_id` 作用域 store/history 查询；不匹配/不存在返回 None），并从 `app/services/conversation/__init__.py` additive 导出；保持既有 `load_session`/`save_session`/`_anon_*` 语义与 `/api/chat` 不变；跑 `tests/test_session_ownership.py` 转绿。约束引用 `data-model.md` §4、contracts K5/K6、research R4。

---

## Phase 3: User Story 1 - 用户查看系统已知道的信息与还缺什么 (Priority: P1) 🎯 MVP

**Goal**: 对话页侧边/对应区域展示当前会话公开画像分组事实与待补缺口，与画像/引导一致、不泄露内部字段；读复用现有会话通道 + 一个纯视图函数与 additive 只读端点。

**Independent Test**: 假模型/临时库多轮剧本 + TestClient：清单视图分组/空态/最小暴露/缺口一致；`GET` 新只读端点匿名与登录归属、跨用户 403/404；`/api/chat` 与旧 `GET /api/session` 响应不变；前端走查渲染已知/缺失与空态。

### Tests for US1 (write FIRST, expect FAIL)

- [X] T005 [P] [US1] 创建预期失败的 `tests/test_known_info_view.py`：已知字段按 scalar/list 分组、多值分列、空画像 `empty=true`；`_`/`guidance`/`strategy*`/密钥不出现，`summary` 只读不可纠正；`missing` 字段（primary/destination/hours/companions）与 `_is_ready`/guidance 字段谓词及 ready/turn 一致。约束引用 `data-model.md` §1 ProfileFact.field（`destination/origin/primary/primary_intensity/secondary/hours/companions/pace/interests/avoid/must_see/summary`、`LIST_FIELDS`）、§2 KnownInfoView.`groups/missing/empty/ready/turn`、contracts K4、research R3。
- [X] T007 [P] [US1] 创建预期失败的 `tests/test_session_known_info_api.py`：经新 router `GET /api/session/{sid}/known-info` 返回 KnownInfoView JSON；匿名内存会话 200、登录用户 200；跨用户/无归属/过期 403/404；响应不含 messages/内部字段；`POST /api/chat` 与旧 `GET /api/session/{sid}` 字段不变；零 LLM 调用。约束引用 contracts K1/K4/K5、`data-model.md` §2 KnownInfoView、§4 归属、research R3/R4。

### Implementation for US1

- [X] T006 [US1] 实现 `app/services/conversation/known_info.py`：纯函数 `build_known_info_view(profile, turn, ready)` + 缺口谓词 + 中文 label/分组，复用 `PROFILE_FIELDS`/`LIST_FIELDS`/`public_profile`/`clean_field_value` 与 `_is_ready` 字段条件；无 LLM/网络/DB；使 T005 转绿。约束引用 `data-model.md` §1 ProfileFact.field、§2 KnownInfoView、contracts K4、research R3。
- [X] T008 [US1] 新增薄 router `app/routers/session_profile.py`：`GET /api/session/{sid}/known-info` 用 T004 归属加载 + `load_session` + `build_known_info_view`，403/404 统一；`app/main.py` additive `include_router` 一行；additive 更新 `tests/baseline/openapi-baseline.json` 并跑 `tests/test_openapi_contract.py`/`test_frontend_contract.py`；使 T007 转绿；**不改** `app/routers/chat.py`、`/api/chat` schema、`guidance.py`/`orchestrator.py`。约束引用 contracts K1/K4/K5、`data-model.md` §2/§4、research R5。
- [X] T009 [US1] 在现有 `app/templates/chat.html` 与 `app/static/` 对话页 JS/CSS 增量实现只读清单：侧边/对应区域渲染已知分组、待补缺口、空态与一句话 summary；不做编辑控件（US2）、不模型直吐 HTML、不重命名 7 入口/`assets/`；additive 扩展 `web/tests/walks.test.js` 与 `tests/test_frontend_contract.py` 只读走查；`node --test web/tests/walks.test.js` 与 `cd web; pnpm build` 通过。约束引用 spec FR-001/002/011、SC-001/005、contracts K1/K4、research R5。

**Checkpoint**: US1 只读清单可独立交付（MVP）：后端纯视图 + additive 只读端点 + Web 展示，`/api/chat` 契约不变。

---

## Phase 4: User Story 2 - 用户纠正或撤回错误信息，修正后立即在后续生效 (Priority: P2)

**Goal**: 清单上改/增/删/撤回当前会话画像字段；白名单与值校验、整批原子、归属隔离、零额外 LLM；复用 `_merge_profile`/`_remove`，补标量清空；后续对话/推荐读新值、旧值不复活。

**Independent Test**: 假模型/TestClient + 临时库：服务级 replace/add/remove_value/clear/校验/原子；HTTP POST 匿名/登录/跨用户/非法/限流/零 LLM；纠正后再跑一轮 `/api/chat` 旧值不复活、响应字段不变；前端编辑/撤回控件与错误提示走查。

### Tests for US2 (write FIRST, expect FAIL)

- [X] T010 [P] [US2] 创建预期失败的 `tests/test_profile_corrections.py`：`replace/add/remove_value/clear`；列表单值删经 `_remove` 不误伤；标量 `clear` 受控 pop；`primary∈MOTIVATIONS`、`hours 1–12`、`primary_intensity 1–5`、字符串/列表有界校验；`EDITABLE_FIELDS=PROFILE_FIELDS−{summary}` 拒绝 `summary`/`_`/`guidance*`/`strategy*`/客户端直写 `*_remove`；op 与 `LIST_FIELDS` 形态匹配；整批先校验、非法零写入；旧值失效/再纠正不复活；复用 `_merge_profile`。约束引用 `data-model.md` §1 ProfileFact.field（EDITABLE/LIST/scalar）、§3 CorrectionOp.field/op/value/values、§3.2 校验、§3.3 合并失效、contracts K3、research R1/R2。
- [X] T012 [P] [US2] 创建预期失败的 `tests/test_session_corrections_api.py`：`POST /api/session/{sid}/corrections` 返回 CorrectionResult（profile/summary/ready/turn/known_info/applied）；匿名内存会话 200 且不触库；登录用户 200；跨用户/无归属/过期 403/404；400/422 整批原子零写入；429 限流；**零 LLM 调用、不追加 messages/tool_calls**；`POST /api/chat` 与旧 `GET /api/session` 字段不变。约束引用 contracts K2/K5、`data-model.md` §3 CorrectionBatch/CorrectionResult、§4 归属、SC-002/003/004、research R1/R4。

### Implementation for US2

- [X] T011 [US2] 实现 `app/services/conversation/corrections.py`：`EDITABLE_FIELDS`、op 枚举（`replace/add/remove_value/clear`）、批次白名单+形态+值校验、`apply_profile_corrections(conv, batch)`：列表经 `_merge_profile`/`<field>_remove`、标量覆盖、显式 `clear`/`retract` 受控 pop（不改聊天抽取与 `_merge_profile` 对 LLM 流语义），返回 applied/`public_profile`/`profile_summary`/视图；使 T010 转绿；无 LLM、无 messages。约束引用 `data-model.md` §3 CorrectionOp/CorrectionBatch/CorrectionResult、§3.2/§3.3、contracts K2/K3、research R2。
- [X] T013 [US2] 在同一 `app/routers/session_profile.py`（T008 已建，顺序同一 owner）扩展 `POST /api/session/{sid}/corrections`：T004 归属加载 → `apply_profile_corrections` → `save_session`（匿名仍内存）；400/422/401/403/404/429 错误码与统一模糊；additive 更新 OpenAPI baseline 并跑 `test_openapi_contract.py`；使 T012 转绿；**不改** `app/routers/chat.py`、`app/routers/me.py`、`/api/chat` schema。约束引用 contracts K2/K5/K6、`data-model.md` §3/§4、research R1/R4/R5。
- [X] T014 [US2] 在同一 `app/templates/chat.html` 与对话页 `app/static/`（T009 只读清单之后增量，同一前端 owner）加编辑/新增/删除/撤回控件：标量改/清、列表增/删单值、确认/取消、成功用 CorrectionResult/known_info 刷新、可读错误提示；不模型直吐 HTML、不重命名入口/assets；additive 扩展 `web/tests/walks.test.js`、`tests/test_frontend_contract.py` 纠正/撤回走查；`node --test web/tests/walks.test.js` 与 `cd web; pnpm build` 通过。约束引用 spec FR-004/005/006/007/011、SC-002/005、contracts K2/K3/K4、research R5。
- [X] T015 [US2] 纠正→后续对话不复活集成：脚本化假模型 TestClient/服务级剧本，纠正（城市/同伴/必去删值）后再跑一轮 `/api/chat`，断言引导/推荐相关读取用新画像、被撤回旧值不复活、`/api/chat` 响应字段与 004 C1/C9 一致；用例并入 `tests/test_session_corrections_api.py` 或 `tests/test_profile_corrections.py`。约束引用 quickstart §5.5、research R2/R3、SC-002/004、contracts K2/K6。

**Checkpoint**: US2 纠正/撤回闭环可独立验收：确定性服务 + 归属安全 HTTP + Web 编辑控件，零额外 LLM，公开 `/api/chat` 契约不变。

---

## Phase 5: Polish & Cross-Cutting

- [X] T016 [P] 全量离线回归 `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q` 全绿；运行前后 `data/wtt.db` 不存在或字节/哈希不变；记录通过数与耗时。
- [X] T017 [P] 前端与契约：`node --test web/tests/walks.test.js`、`cd web; pnpm build`、`.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`；确认 7 入口与 `assets/` 契约、OpenAPI 仅 additive 新端点/可选字段、`/api/chat` 无意外差异。
- [X] T018 只读写域/契约复核：`git diff --name-only` + untracked 对照 plan/research/data-model/contracts；确认 `wtt_core/profile.py`、`app/routers/chat.py`、`app/routers/me.py`、`guidance.py`、`orchestrator.py`、`prompts.py`、`policies.py`、`simulation/*` 未改（除明确 additive：新 router、`main.py` 一行 include、`store.py`/`__init__.py` 归属辅助、OpenAPI/前端 baseline、对话页模板/静态、新测试）；无未授权越界、无 `git add -A`、不 commit/push。
- [X] T019 写 `specs/005-known-info-list/validation-evidence.md`：测试数量与命令、端点/契约摘要、OpenAPI/前端 baseline additive 更新说明、归属/匿名与零 LLM 验证、已知局限（`scripted_logic`/离线假模型≠真实 GLM；小程序 mvp 下游复用不在本期；标量清空仅显式纠正服务、不改聊天抽取合并）、临时报告路径与 `data/wtt.db` 状态；供 orchestrator 收口勾选与后续提交审批。

---

## Dependencies & Execution Order

- Setup T001/T002 → Foundational T003/T004（归属加载，additive 绿）→ US1 T005–T009（只读视图→读 API→只读 UI）→ US2 T010–T015（纠正服务→写 API→编辑 UI→不复活集成）→ Polish T016–T019。
- 同文件顺序约束：`routers/session_profile.py` T008(GET)→T013(POST)；`chat.html`/对话页静态 T009(只读)→T014(编辑)；`walks.test.js`/`test_frontend_contract.py` T009→T014 additive；`store.py`/`__init__.py` 归属辅助 T004 先于 T008/T013。
- 写域互斥可并行（`[P]`，不同新测试/新文件）：T002 只读快照；T003/T005/T007/T010/T012/T016/T017 为独立新测试或只读验证；实现任务与其测试成对、同 owner 顺序，不跨同文件并行。
- 后端 A（known_info/corrections/store/router/后端测试）与前端 C（chat.html/static/walks）在 K2/K4 契约冻结后可并行；router 前后端集成以契约/mock 先行，联调在 T008/T013 后。reviewer 建议分“后端视图+纠正+归属/契约”与“前端清单 UI+walks/build”两组只读验收，orchestrator 汇总。

## Parallel Example

```text
Foundational 后：
  后端轨：T005/T007 测试 → T006 视图 → T008 GET router →（US2）T010/T012 测试 → T011 纠正服务 → T013 POST router → T015 集成
  前端轨（契约 K1/K2/K4 冻结后可与后端服务并行，mock 端点）：T009 只读清单 → T014 编辑/撤回控件
  只读验证可并行：T002、T016、T017（在对应实现完成后）
```

## Implementation Strategy

- **MVP First**：US1（P1）只读清单 + additive 读端点 + Web 展示可独立交付核对；US2（P2）纠正/撤回与归属安全闭环为同一 G1 feature 的完整价值，顺序增量。
- 测试先行：每个新后端测试文件先写并确认失败，再实现；前端 walks/契约 additive 跟随 UI。
- 契约先行：K1–K6 与 data-model 字段/归属/操作在 dispatch 任务书冻结；新端点 additive 更新 OpenAPI/前端 baseline，`/api/chat` 与 004 C1/C9 不变。
- 启动门：orchestrator 按本清单分批写 `specs/005-known-info-list/dispatches/` 任务书，人工显式批准后才派 coder；reviewer 只读验收；通过后 orchestrator 勾 `[X]`。子代理不 commit/push、不派生、不越写域。

## Notes

- 复用 004 已提交能力（`244c4f2`）：画像字段/合并/`_remove`、`public_profile`、会话 store、guidance 缺口字段、correction/retraction 语义；不重写引导/模拟/门禁。
- `/api/me/profile` 是登录账号资料（`users.nickname/avatar_url/city/bio`），**不是**旅行会话画像，本特性不扩展/不复用它做会话纠正（research R1、K6）。
- 默认测试与 CLI/TestClient 零真实 LLM、零网络、零真实 `data/wtt.db`；真实模型录制或外部服务需单独审批。
- 只有 orchestrator 在 reviewer 通过、证据齐备后勾选 `[X]`；Polish 全过并写 validation-evidence 后向人工收口，不自行 commit/push。
