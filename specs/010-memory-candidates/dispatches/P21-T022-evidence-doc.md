# Dispatch P21：T022 写域复核与 `validation-evidence.md` 归档（010）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T022
- **前置**：P18、P19、P20 已完成（数字来自真实日志）；orchestrator 提供 P01 基线 SHA256 列表供比对。
- **目标**：只读复核写域与禁改清单；新建 `specs/010-memory-candidates/validation-evidence.md` 写入恰好 7 个规定 `## ` 小节与真实数字。

## 写域（只允许 1 个文件）

- 新建 `specs/010-memory-candidates/validation-evidence.md`

禁止改源码/测试/其他；不 `git add/commit/push`；零网络/LLM；不读/打印 `.env`。

## 执行

1. **写域复核**（只读 `git status --porcelain -uall`、`git diff --name-only`、`git diff --numstat`，输出可落 Temp 供 R4 追溯）：
   - **tracked 修改允许清单 9 个**：`app/core/config.py`、`app/core/db.py`、`app/main.py`、`web/me.html`、`app/templates/me.html`、`docs/README.md`、`docs/decisions.md`、`.env.example`、`tests/baseline/openapi-baseline.json`（其中 `app/main.py` 必须 `+2/-0`）。核对是否恰这 9 个，逐文件列 numstat。
   - **010 允许新增代码/测试/文档文件**：`app/services/long_term_memory.py`、`app/routers/memories.py`、`docs/design/DESIGN-long-term-memory.md`、`tests/test_long_term_memory.py`、`tests/test_memory_api.py`、`tests/test_memory_manage.py`、`tests/test_memory_frontend.py`、`web/src/memory-panel.js`、`web/src/memory-panel.css`、`app/static/memory-panel.js`、`app/static/memory-panel.css`、`web/tests/memory-panel.test.js`、`specs/010-memory-candidates/**`。
   - 其他 untracked（`.specify/`、`.opencode/`、`docs/research/`、`handovers/`、`project-plan.md`、`sessions.md`、`specs/003-*`、作废占位 `specs/008-source-feedback/`）为历史既有未跟踪项，说明非本特性代码写域、未改动它们。
   - **禁改清单 diff 逐项全空**（列命令结果摘要）：`web/src/me.js`、`app/static/me.js`、`web/src/me.css`、`app/static/me.css`、`web/src/app.js`、`app/static/app.js`、`web/src/style.css`、`web/chat.html`、`app/templates/chat.html`、`app/routers/me.py`、`app/routers/evidence.py`、`app/routers/chat.py`、`app/services/evidence.py`、`app/services/source_feedback.py`、`app/services/conversation/orchestrator.py`、`app/services/conversation/policies.py`、`app/services/conversation/guidance.py`、`app/services/conversation/profile.py`、`app/services/conversation/corrections.py`、`app/services/agent_runtime.py`、`app/services/recommend.py`、`app/services/itinerary.py`、`app/services/itinerary_flow.py`、`app/services/conversation/simulation/`、`wtt_core/`、以及所有既有测试文件（如 `tests/test_evidence_*`、`tests/test_openapi_contract.py`、`tests/test_frontend_contract.py`、`tests/test_web_search*.py`、`tests/test_source_feedback*.py`、`web/tests/evidence*.test.js`、`web/tests/source-feedback.test.js`）。
   - `data/wtt.db` 不存在（`Test-Path` False）。
2. **新建 `validation-evidence.md`**，**恰好 7 个 `## ` 小节标题**（无 `### `、无其他 `## `；小节内用列表/粗体）：
   - `## 1. 基线与最终测试结果`
   - `## 2. 候选规则与确认状态机`
   - `## 3. 记忆管理与来源追溯`
   - `## 4. 隔离鉴权与敏感保护`
   - `## 5. 隐私边界与前端契约`
   - `## 6. 公开契约与基线比对`
   - `## 7. 已知局限与非目标`
   - **§1 数字**：基线（用 P01 回报的真实数字与日志路径，如 1790 passed）→ 最终全量（P18 真实 passed/failed/skipped、耗时、exit 0，新增数 = 全量差值）；4 个新后端测试文件各自收集数（P18 真实 collect 数，注意 40 之类以真实为准，不要用占位猜测）与总和；node 各文件 pass 数与总数（P19）；`pnpm build` exit 0 与耗时；dist 命中的 bundle 文件名与 7 入口 HTML 齐全。
   - **§2–§5**：如实写候选四字段与枚举/跳过规则、35 个敏感词双闸、状态机（同值跳过/拒绝不复活/异值更新候选确认前不覆盖/重复确认不改 `updated_at`）、9 键 Memory 与 11 键 Candidate 追溯字段与 `evidence` ≤60、增删改清空幂等、匿名全 401 零落库与越权统一 404 同模糊 `detail`、events/profile/日志零污染、前端 6 纯函数与转义 XSS 测试。
   - **§6**：baseline `numstat` 与深度比对结果（`DEEP_COMPARE_PASS=True`，4 个新 path 各方法列表，其余 44 path 与 `components` 全等）；`/api/chat` 9 字段与两次调用未变（`routers/chat.py` diff 空）；005 known-info/corrections 回归 passed 数；7 入口不变；`me.js` 等 7 个禁改文件 SHA256 与 P01 完全一致（orchestrator 会在给你的追加消息里给出 P01 基线 SHA256 列表供逐一比对，若没收到就自己在 Temp 里读 `source-feedback-baseline` 以外的 `memory-baseline/` 文件找 P01 存的 SHA256，找到后列出比对结果）。
   - **§7 已知局限与非目标**（如实逐条写）：
     ① 非标准枚举标量（如 `pace="慢"`、`companions="和爸妈"`）在候选生成阶段保守跳过、不自动归类；
     ② 长期记忆**不自动注入**对话（`/api/chat`/`agent_runtime`）、推荐或行程（场景化读取属 G3 下一项 011，需单独离线评估）；
     ③ 面板交互无真实无头浏览器 E2E（Node 纯函数 + API 离线 + 静态契约覆盖）；
     ④ 来源会话被删除后无自动同步清理记忆（`source_session_id` 仍保留原会话 id 作来源标识，接口读取不受影响）；
     ⑤ 敏感拦截基于固定关键词表（保守词表，非语义分类模型，可能漏掉隐晦表达或需随案例补充词表）；
     ⑥ 匿名用户不可用长期记忆（401），登录前匿名会话偏好不会自动迁移成长期记忆；
     ⑦ `evidence` 证据片段为用户原话片段截断（≤60 字，只本人登录接口可见），不回写 `events` 或日志。
   - 用 Python 断言 `## ` 标题行恰 7 个且文本与顺序逐字一致、`### ` 为 0，把机检输出写进回报。

## 验收判据

- 写域复核如实记录；7 个 `## ` 标题精确；数字真实有日志出处；只新建 1 文件。

## 验证命令

```powershell
git status --porcelain -uall
git diff --name-only
git diff --numstat
```

## 体量估计

约 8 分钟：只读复核 + 1 份证据文档。

## 回报格式

结论（写域复核、SHA 比对、7 标题机检） → 证据路径 → 下一步建议。禁止只读一句就结束。
