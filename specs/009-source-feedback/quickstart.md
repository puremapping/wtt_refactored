# Quickstart 验收指南: 信源反馈与优先级学习（防茧房）

> 本指南用于实现完成后的离线验收（当前处于计划阶段，业务代码尚未实现，命令预期失败）。全部验证**离线**进行：不连外网、不需要 `TAVILY_API_KEY`、不调真实 LLM、不写 `data/wtt.db`。

## 1. 前置条件

- Python 虚拟环境存在：`.venv/Scripts/python.exe`；Node 可用；`pnpm` 可用（构建验证）。
- 分支 `parent/dialogue-guidance-eval`，基线含 007（`fd29dea`）与 008（`755952f`、`5fcf986`）；开工基线预期全量约 1672 passed。
- 测试命令统一加 `-o addopts=""`；`.env` 中的本地配置不得被测试隐式依赖（fixture 显式 monkeypatch 阈值并重置限流器）。

## 2. 自动化验收命令

```powershell
# 0. 检查真实库不存在（应 False；若本地开发库已存在须记录前后 SHA256 不变——默认 CI/本仓约定为不存在）
Test-Path data/wtt.db

# 1. 009 新增后端测试（3 个文件）
.venv/Scripts/python.exe -m pytest tests/test_source_feedback.py tests/test_source_feedback_api.py tests/test_source_feedback_prompt.py -o addopts="" -q

# 2. 重点回归：007/008 证据、交叉验证、prompt、API、OpenAPI、前端、对话编排
.venv/Scripts/python.exe -m pytest tests/test_evidence_model.py tests/test_evidence_api.py tests/test_evidence_crosscheck.py tests/test_evidence_prompt.py tests/test_evidence_frontend.py tests/test_openapi_contract.py tests/test_web_search.py tests/test_web_search_api.py tests/test_web_search_chat_tool.py tests/test_web_search_safety.py tests/test_source_search_frontend.py -o addopts="" -q

# 3. 前端 node 测试（旧 evidence/evidence-search 原样全绿 + 新 source-feedback）
node --test web/tests/source-feedback.test.js web/tests/evidence.test.js web/tests/evidence-search.test.js web/tests/walks.test.js

# 4. 前端构建与产物核对
Push-Location web; pnpm build; Pop-Location

# 5. 全量离线回归（Polish 阶段执行）
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

## 3. 端到端离线验收剧本（服务 + 临时库 + TestClient）

1. **反馈三态与幂等**：登录用户 A（`dependency_overrides` 注入 `current_user_optional` 或 monkeypatch）对 `source_key="domain:example.com"` 提交 `{"value":"up","reason":"accurate"}` → `weight > 1`（默认 1.1）；连续再提交 4 次相同 `up` → 临时库 `source_feedback` 该 `(user_id, source_key, dimension)` 行数仍为 **1**，且 `updated_at` 不变；改提交 `{"value":"down","reason":"spammy"}` → 行数仍为 **1**、`value="down"`、`weight < 1`；提交 `{"value":"clear"}` → `cleared=true`、`item.weight == 1.0`，表中无该行。
2. **重复时间戳防刷**：第一次 `up` 在 `t0`，`now=t0+10min` 重复相同 `up` → `updated_at` 保持 `t0`（不因重按刷新衰减时钟）；改为不同 `reason` → `updated_at` 更新为 `t0+10min`。
3. **隔离与越权防护**：主体 A 提交反馈后，主体 B 调 `GET /api/evidence/feedback` 返回 `items=[]`、权重 `1.0`；A 调 `POST /api/evidence/feedback/reset` 带 body `{}` 一键重置 → A 全恢复 `1.0`，再确认 B 无任何变化；登录用户在 body 里塞 `"user_id":"B的id"` 提交反馈 → 落库行的 `user_id` 仍为 A 的 ID（绝不采信 body 字段）。
4. **匿名不落库 + TTL**：不带登录态、带合法 `X-Feedback-Anon-Id` 提交 `up` → `GET /api/evidence/feedback` 能查到权重 >1，但临时库 `source_feedback` 表行数 **== 0**；传非法 header（如 `"x"` 长度 1）POST → **400** 且零写库；注入假时钟推进超过 `SOURCE_FEEDBACK_ANON_TTL_SECONDS` 后再查 → 匿名反馈已过期返回空。
5. **权重边界与时间衰减**：纯函数 `compute_weight` 对 20 条同方向不同时间反馈 → 结果仍 ≤ `max_w=1.8`、≥ `min_w=0.6`；单条反馈在 `t=30天` 的净贡献为 `0.5`（±1e-6）、`t=60天` 为 `0.25`，`factor` 分别为 `1.05` 与 `1.025`（step=0.1）；无反馈返回精确 `1.0`。
6. **防茧房模型代表与面板排序**：临时库写入某景点 `ticket_free` 两条冲突证据（官方/在线来源 A 说 `free`、来源 B 说 `paid`），用户给 A 来源高权重（如多个赞使 factor=1.4）、B 来源低权重（factor=0.7）：
   - `GET /api/evidence/priorities?name=...` → 组 `status == "conflicting"`、`distinct_values` 与 `citations`（原列表）不变；`priority_citations` 长度 == 原 `citations` 长度且 A 排在 B 前（同值情况）或按权重规则排序；`prompt_citation_ids` 对应引用**同时包含 `free` 与 `paid` 两种 `value`**（100% 覆盖）。
   - `evidence.build_prompt_evidence_text(city, weights=weight_map)` 含「客观事实冲突」状态标签与两方来源行，且每行带公开「可信度：…」标签；`evidence.build_prompt_evidence_text(city)`（不传 weights）与传入全 1.0 map 的输出均与 `weights=None` **逐字相等**。
   - 构造高权重 A 为 `official`、候选 B 为 `web`（同结论）场景 → 模型代表或 `priority` 选择符合 data-model §4 探索保底（第 2 名额优先不同 `source_kind`）。
7. **公开可信度与事实表零污染**：给 `credibility="low"` 的来源点满赞 → `evidence.query_evidence` 读回该行 `credibility` 仍为 `"low"`、`value`/`summary` 未变；模型喂料行仍输出「可信度：低」；前端 `renderCitation` 传偏好参数后仍含原 `可信度：低`（或对应英文 label 文案）与新增 `renderFeedbackControls` 按钮。
8. **限流 429 与时间口径**：monkeypatch `SOURCE_FEEDBACK_RATE_ANON_PER_MIN=1` 并 `reset_feedback_limiters()` → 匿名第 2 次 POST feedback 返回 **429**，库/内存记录未变；`GET /api/evidence/feedback`（读）与 `GET /api/evidence/priorities` 正常参数返回 200，非法 `limit=0/201/abc`、`dimension=bogus`、`include_prompt=2` → **400**。前端 `node --test` 断言 `timeBasisLabel('published')==='发布时间'`、`timeBasisLabel('collected')==='采集整理时间'`、`onlineTimeLabel({retrieved_at:'2026-12-26T10:00:00'})==='检索时间'`（不是「发布时间」）。
9. **公开契约与 baseline 深度比对**：用 Python 对 `git show HEAD:tests/baseline/openapi-baseline.json` 与当前文件做深度比对：`added_paths` 恰为 `{"/api/evidence/feedback", "/api/evidence/feedback/reset", "/api/evidence/priorities"}`（**3 个新 path key**），`removed_paths == []`，其余 paths（41 个）与 `components` 与 HEAD 完全相等；`/api/evidence/feedback` 方法恰为 `get`+`post`，其余两条各为单方法。`pytest tests/test_openapi_contract.py tests/test_evidence_api.py -o addopts="" -q` 全绿。
10. **写域与离线核验**：`git diff --name-only` 不含禁改文件（`app.js`×2、`chat.html`×2、`style.css`、`agent_runtime.py`、`orchestrator.py`、`routers/chat.py`、既有测试文件）；`data/wtt.db` 不存在；`pnpm build` 退出 0 且 dist chat bundle 含 `/api/evidence/feedback`。

## 4. 反作弊红线

- 不得为了让「权重测试好算」而取消上下限、取消衰减或改成全局共享权重。
- 不得通过删除/隐藏 `citations` 或修改交叉验证 `status` 来伪造「偏好生效」。
- 不得修改既有测试断言（尤其 `test_evidence_prompt.py`、`test_evidence_api.py`、`test_evidence_crosscheck.py`、`web/tests/evidence.test.js`）来迁就新行为；所有新行为通过可选参数或新端点验证。
- 不得把匿名反馈写进 SQLite；不得信任请求体里的 `user_id`。
- 不得为省事在 `evidence.js` 里重写一套和后端不一致的权重/衰减公式——展示顺序以后端 `priorities` 为准，前端纯函数只做确定性排序工具。
