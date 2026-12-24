# BE-2：纠正写路径与后续不复活集成（T010–T013, T015）

- **批准**：待人工显式批准（本任务书为第二波，禁止未批先派）
- **执行方式**：续接 BE-1 同一后端 coder session（`ses_d57324becffe81HJFAZ5pGqQVO`），避免两人同改 `app/routers/session_profile.py`；写域与 FE-1 已完成产物不重叠
- **审阅**：需要 reviewer 只读验收
- **体量**：中-大（1 名 coder 一轮）
- **权威清单**：`specs/005-known-info-list/tasks.md` T010–T013、T015；契约 `contracts/known-info-contracts.md` K2/K3/K5/K6；数据模型 `data-model.md` §1/§3/§4

## 目标

交付当前会话画像的**确定性纠正/撤回**写路径：白名单 + 值校验 + 整批原子、归属与匿名边界、复用 `_merge_profile`/`_remove`、补标量 `clear` 受控 pop、零额外 LLM；纠正后再跑一轮 `/api/chat` 旧值不复活、`/api/chat` 契约不变。

同时顺手加固 BE-1 reviewer 的两条非阻塞测试断言（见下「顺手加固」）。

## 写域（唯一允许写入）

- 新增 `app/services/conversation/corrections.py`
- 修改 `app/routers/session_profile.py`（在 BE-1 的 GET 之后**追加** POST，不改已验收 GET 行为）
- 新增 `tests/test_profile_corrections.py`、`tests/test_session_corrections_api.py`
- 有意更新 `tests/baseline/openapi-baseline.json`（仅新增 POST 路径）
- 顺手加固 `tests/test_session_known_info_api.py`（仅两处断言，见下）

## 严禁改动

`app/routers/chat.py`、`app/routers/me.py`、`app/services/conversation/{guidance,orchestrator,prompts,policies,profile,models,known_info}.py`、`simulation/**`、`wtt_core/**`、`app/templates/**`、`app/static/**`、`web/**`、`tests/test_frontend_contract.py`、`web/tests/walks.test.js`、一切既有测试断言（除上述明确的两处加固）、`app/main.py`、`store.py`/`__init__.py`。不建表、不迁移、不 commit/push、不派生代理、不得 `git add -A`。

## 硬约束

1. 契约以 K2/K3/K5/K6 与 `data-model.md` §1/§3/§4 为准：`EDITABLE_FIELDS = PROFILE_FIELDS − {summary}` 且非 `_` 前缀、非 `guidance*`/`strategy*`/persona/ground-truth/密钥；`_remove` 键只能由服务端从 `remove_value` op 内部生成，拒绝客户端直写 `*_remove`。
2. op 与形态：`replace` 标量/整列表；`add`/`remove_value` 仅 `LIST_FIELDS={secondary,interests,avoid,must_see}`；`clear` 标量或整字段/整列表撤回。列表 `remove_value` 经 `{"<field>_remove": [...]}` 走既有 `_merge_profile`；标量 `clear` 因 `_merge_profile` 空值跳过且 `_remove` 仅列表，由纠正服务在合并结果上**显式 `pop(field)`**——**绝不改 `_merge_profile`/聊天抽取语义**。
3. 值校验/归一：复用 `clean_field_value`、`MOTIVATIONS`、`_norm_hours`、强度 1–5、列表项有界非空 str；用户主动纠正给明确反馈——非法 `primary/hours/intensity`/形态/白名单违例返回 400/422 可读信息，区别于抽取时的宽容忽略；目的地/城市不在画像写入新造硬白名单，继续由下游行程/对话数据边界拦截。
4. **批次原子性**：先加载+归属校验+对全部 op 做白名单/形态/值校验，任一失败整批不写、不返回部分 `applied`；通过后统一合并并 `save_session`。
5. **归属（复用 BE-1 的 `load_session_for_actor`）**：匿名仅 `_anon_get`/`_ANON_SESSIONS`+TTL、绝不触库；登录按 `user_id` 作用域加载并校验归属，不符/不存在统一 404（状态码与响应体同）；禁止盲 `load_session`+`save_session`；不把库持久化会话当匿名内存写。
6. 写后响应 `CorrectionResult`：`ok/session_id/profile(public)/summary/ready/turn/known_info/applied`；**不调 LLM、不追加 messages/tool_calls、不触发行程生成**；用 `build_known_info_view` 生成 `known_info`。
7. 零真实 LLM、零网络、零真实 `data/wtt.db`；测试用假模型 + 临时/内存库；`/api/chat` 与旧 `GET /api/session/{sid}` 字段零变化，004 C1/C9 不变。

## 任务顺序（TDD）

1. T010 → T011：先写 `tests/test_profile_corrections.py` 确认失败，再实现 `corrections.py` 转绿。
2. T012 → T013：先写 `tests/test_session_corrections_api.py` 确认失败，再在 `session_profile.py` 追加 `POST /api/session/{sid}/corrections`，更新 OpenAPI baseline 转绿。
3. T015：在 `tests/test_session_corrections_api.py` 或 `tests/test_profile_corrections.py` 追加「纠正→再跑一轮 `/api/chat`（假模型）」集成用例，断言后续引导/推荐读新值、旧值不复活、`/api/chat` 响应字段不变。
4. 顺手加固（BE-1 reviewer 非阻塞发现 #3/#4）：
   - `tests/test_session_known_info_api.py` 跨用户 404 测试追加 `assert r_cross.json() == r_missing.json()`；
   - 同文件 `/api/chat` 契约锁定由 `>=` 收紧为精确字段集（含 `delegated_to` 及工具分支可选字段），以当前未改的 `chat.py` 实际字段为准。

## 可机检验收判据

1. 两个新测试文件先失败后转绿，命令与结果原样回报（含退出码/通过数）。
2. `tests/test_openapi_contract.py` 通过，baseline diff **仅**新增 POST 路径，`/api/chat` schema 零差异。
3. 写后 `GET /api/session/{sid}/known-info` 与纠正响应 `known_info` 一致；`data/wtt.db` 前后 absent；零 `_ForbiddenLLM` 调用计数增加。
4. 归属三种结果（匿名内存/登录属主/跨用户与不存在同 404 同响应体）在 HTTP 层覆盖；匿名写库会话与库会话当匿名写均被拒。
5. `git status --porcelain -uall` + `git diff --name-only` 全部落在写域内，禁改路径零变化。
6. 全量离线回归通过，无既有测试被弱化。

## 验证命令（逐条原样执行并记录）

- `.venv/Scripts/python.exe -m pytest tests/test_profile_corrections.py tests/test_session_corrections_api.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/test_session_known_info_api.py tests/test_session_ownership.py tests/test_known_info_view.py tests/test_openapi_contract.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `git status --porcelain -uall` 与 `git diff --name-only`

## 回报格式

结论 → 证据路径 → 下一步建议。须列明每条命令退出码与通过数、POST 端点方法/路径/请求与响应字段示例、标量 clear 与列表 remove_value 的具体行为、三种归属结果、旧值不复活集成结果、`data/wtt.db` 前后状态。禁工具日志与代码全文。
