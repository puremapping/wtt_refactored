# BE-1：后端只读清单 + 会话归属内核（T001–T008）

- **批准**：用户 2026-12-25 明确批准「第一波」；与 FE-1 并行，写域零重叠
- **执行模式**：流水线并行
- **审阅**：需要 reviewer 只读验收
- **体量**：中-大（1 名 coder 一轮，含 TDD 三组新测试）
- **权威清单**：`specs/005-known-info-list/tasks.md` T001–T008

## 目标

建立会话「归属感知」加载、`KnownInfoView` 纯视图函数与只读 `GET` 端点（additive），让清单可读且不越权；保持 `/api/chat` 与既有会话读契约不变。

## 写域（唯一允许写入）

- 新增 `app/services/conversation/known_info.py`
- 修改 `app/services/conversation/store.py`（**仅 additive** 归属加载，不改既有 `load_session`/`save_session`/`_anon_*` 语义）
- 修改 `app/services/conversation/__init__.py`（**仅 additive** 导出）
- 新增 `app/routers/session_profile.py`（本轮**只实现 GET**，不写纠正 POST）
- 修改 `app/main.py`（**仅** additive `include_router` 一行）
- 新增 `tests/test_session_ownership.py`、`tests/test_known_info_view.py`、`tests/test_session_known_info_api.py`
- 有意更新 `tests/baseline/openapi-baseline.json`（仅新增只读路径）

## 严禁改动

`app/routers/chat.py`、`app/routers/me.py`、`app/services/conversation/{guidance,orchestrator,prompts,policies,profile,models}.py`、`app/services/conversation/simulation/**`、`wtt_core/**`、`app/templates/**`、`app/static/**`、`web/**`、`tests/test_frontend_contract.py`、`web/tests/walks.test.js`、一切既有测试断言。不建表、不迁移、不改 DB schema。不 commit/push、不派生代理、不得 `git add -A`。

## 硬约束

1. 契约以 `contracts/known-info-contracts.md` K1/K4/K5 与 `data-model.md` §1/§2/§4 为准；K2/K3 纠正写契约本轮**不实现**。
2. 归属：匿名仅 `_anon_get`/`_ANON_SESSIONS` + `ANON_TTL`，**不触库**；登录按 `user_id` 作用域加载并校验归属；不符/不存在统一 403/404（不区分，防探测）。禁止盲 `load_session`+`save_session` 跨存储写。
3. 视图只由 `public_profile` + `turn`/`ready` 纯计算：不得出现 `_` 前缀键、`guidance`、strategy/persona/ground-truth、密钥；`summary` 只读不可编辑。
4. 缺口字段（primary/destination/hours/companions）与 `_is_ready`、004 guidance 字段条件一致；不复制实时 `destination_open`。
5. 零真实 LLM、零网络、零真实 `data/wtt.db`；测试用假模型 + 临时/内存库。
6. 不改 004 行为：不修改 guidance/orchestrator/prompts/policies，不新增模型调用。

## 任务顺序（TDD）

1. T001：全量离线基线（记录通过数、耗时、`data/wtt.db` 前后状态）。
2. T002：只读快照（OpenAPI baseline 哈希、既有契约测试状态、`git status --porcelain -uall`）。
3. T003 → T004：先写 `tests/test_session_ownership.py` 并确认失败，再在 store 加归属加载能力并 additive 导出，转绿。
4. T005 → T006：先写 `tests/test_known_info_view.py` 确认失败，再实现 `known_info.py` 纯函数，转绿。
5. T007 → T008：先写 `tests/test_session_known_info_api.py` 确认失败，再建 `routers/session_profile.py`（GET）+ `main.py` 一行 include + OpenAPI baseline additive 更新，转绿。

## 可机检验收判据

1. 三个新测试文件先失败后转绿，命令与结果原样回报（含退出码/通过数）。
2. `tests/test_openapi_contract.py` 通过，且 baseline diff **仅**新增只读路径，`/api/chat` schema 无差异。
3. 既有回归不退化：`test_guidance_strategy.py`、`test_orchestrator.py` 等通过。
4. `git status --porcelain -uall` + `git diff --name-only` 全部落在写域内，禁改路径零变化。
5. 运行前后 `data/wtt.db` 不存在或字节不变。
6. 回报给出新增端点方法/路径/响应字段示例，及匿名/登录/跨用户三种归属结果。

## 验证命令（逐条原样执行并记录）

- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/test_session_ownership.py tests/test_known_info_view.py tests/test_session_known_info_api.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_guidance_strategy.py tests/test_orchestrator.py -o addopts="" -q`
- `git status --porcelain -uall`

## 回报格式

结论 → 证据路径 → 下一步建议。禁工具日志、代码全文、推理过程；证据须为真实命令输出与文件路径。
