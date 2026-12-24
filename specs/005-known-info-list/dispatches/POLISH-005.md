# POLISH-005：离线回归、契约与验收证据收口（T016–T019）

- **批准**：已预先批准（用户 2026-12-25「提前批」，授权在 BE-2/FE-2 两组 reviewer 全部通过后直接执行；若打回先返工，通过后顺延执行）
- **执行模式**：流水线/并行；建议 1 名 coder 完成 T016–T019（T016/T017 只读验证可并行跑），写域仅新增 `specs/005-known-info-list/validation-evidence.md` 与系统临时证据目录；其余全部只读
- **审阅**：需要 reviewer 只读复核证据后由 orchestrator 勾选 T016–T019
- **体量**：中（1 名 coder 一轮；全量 pytest 约 2–3 分钟）
- **权威清单**：`specs/005-known-info-list/tasks.md` T016–T019、`spec.md` SC-001～SC-005、`contracts/known-info-contracts.md` K1–K6

## 前提

BE-1、BE-2、FE-1、FE-2 均经 reviewer 通过（BE-2 的两组 reviewer 结论见台账 `sessions.md`）；本任务不改任何产品代码、测试断言或 baseline。

## 写域（唯一允许写入）

- 新增 `specs/005-known-info-list/validation-evidence.md`
- 系统临时目录（真实 Windows 路径 `C:/Users/mengzhe/AppData/Local/Temp/opencode/polish-005/`，**显式 `C:/` 绝对路径**，禁止用 MSYS `/c/...` 被解析到 `D:\c`）：命令原文日志、退出码与通过数、构建产物检查快照。

## 严禁改动

一切产品代码（`app/**`）、一切测试文件与 `tests/baseline/openapi-baseline.json`、`web/tests/walks.test.js`、`wtt_core/**`、`app/routers/chat.py`、`app/routers/me.py`、004 guidance/simulation/gate；不改阈值/口径/关键词；不 commit/push、不派生代理、不得 `git add -A`。除 `validation-evidence.md` 外不在仓库新增任何文件。

## 硬约束

1. 所有验证命令逐条原样执行并留存原始输出与退出码（不要只写摘要）。
2. 真实 Windows 路径写临时证据，报告/日志路径可在 `validation-evidence.md` 追溯。
3. 如实记录：离线假模型/`FakeLLM` 与 TestClient 结果代表代码逻辑验收，不等于真实 GLM 线上效果；`?mock=1` 仅开发期前端走查。
4. 如实记录已知局限：D4（既有 `renderProfile` 未转义：`app/static/app.js:146-172` 与 Vite 路径 `web/src/app.js` 同源问题，Vite 生产路径会暴露）属既有问题、本次未改，列入后续 backlog（明确两条路径都要修）；小程序 mvp 不在本期范围；`known_info` 200 响应 OpenAPI schema 为 `{}`（未声明 `response_model`，由契约测试与 data-model 锁定）。
5. `data/wtt.db` 运行前后各查一次存在性与字节数/SHA-256，结果落临时证据；若出现，先报告来源与大小，不盲目删除。

## 验证命令（逐条原样执行并留存输出与退出码）

1. 全量离线回归：
   `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
   - 记录通过数、耗时、exit code；当前预期 ≥ BE-2 的 1029（若 FE 断言加固已含则如实记录）。
2. 005 新增后端测试单独统计：
   `.venv/Scripts/python.exe -m pytest tests/test_known_info_view.py tests/test_profile_corrections.py tests/test_session_ownership.py tests/test_session_known_info_api.py tests/test_session_corrections_api.py -o addopts="" -q`
3. 前端与契约：
   `node --test web/tests/walks.test.js`
   `cd web; pnpm build`
   `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py -o addopts="" -q`
4. 离线端到端冒烟（不花钱、零 LLM/网络，可用临时脚本 + TestClient/FakeLLM 或现有测试组合）：
   - 用真实 FastAPI TestClient 走 `POST /api/chat`（FakeLLM）建会话 → `GET /api/session/{sid}/known-info` → `POST /api/session/{sid}/corrections`（改目的地、删列表值、clear 时长）→ 再 `POST /api/chat`，断言返回新值与旧值不复活、`/api/chat` 字段不变、零外部调用；
   - 结果与断言日志写入临时目录，并在 `validation-evidence.md` 给出退出码与结论。
5. 只读复核：`git status --porcelain -uall`、`git diff --name-only`、`git diff --stat`、`data/wtt.db` 前后状态、Vite 产物 `web/dist/chat.html` 含清单且引用 K2/K4 真实端点（只读检查，产物不入库）。

## T019 `validation-evidence.md` 必须包含

- 各验证命令原文、退出码、通过数（全量、005 新测试 5 文件、openapi/frontend 契约、node walks、pnpm build）、端到端离线冒烟结果与临时日志路径。
- 功能范围与契约：两个新端点（`GET /api/session/{sid}/known-info`、`POST /api/session/{sid}/corrections`）方法/路径/用途；Vite 与 Jinja 两条路径清单均可用（以 Vite 产物为准）；OpenAPI baseline 累计 additive 路径清单与 `/api/chat` 零差异确认。
- 归属与隔离结果：匿名内存/登录 user_id/跨用户与不存在 404 一致/零 LLM/不追加 messages/不触发行程生成；SC-001～SC-005 对应证据要点（指向测试文件与通过数）。
- 哈希/基线：OpenAPI baseline 变更说明（本特性有意 additive，非“13 项哈希未变”）；`data/wtt.db` 前后状态。
- 写域说明：005 产品改动文件清单及与 plan/任务书的一致性；流程/脚手架/台账 untracked 文件（`.opencode/`、`.specify/`、`sessions.md`、`project-plan.md`、`specs/005-*/`、`handovers/`、`docs/research/`）未混入产品写域，是否提交由人工决定。
- 已知局限：离线 FakeLLM/TestClient 结果 ≠ 真实 GLM 效果（真实模型录制/联调需单独审批）；`?mock=1` 仅开发用；D4 既有转义问题待单独任务；`known_info` 200 OpenAPI 200 schema 为 `{}`（契约测试已锁字段）；小程序 mvp 未交付。
- 明确声明：本任务未 commit/push。

## 可机检验收判据

1. 全部验证命令 exit 0（pytest/node/build/契约）；日志原文与退出码可在临时目录核对。
2. `git status --porcelain -uall` 显示除 `validation-evidence.md` 外本任务未新增/修改任何仓库文件。
3. `data/wtt.db` 前后一致（absent 或字节/SHA 不变）有记录。
4. `validation-evidence.md` 与日志数字一致，无夸大、无把计划写成已测、含全部已知局限。

## 回报格式

结论 → 证据路径 → 下一步建议。列明临时证据根目录、各命令退出码/通过数、端到端冒烟结论、`data/wtt.db` 状态、写域核对结果、`validation-evidence.md` 路径。禁工具日志与代码全文。
