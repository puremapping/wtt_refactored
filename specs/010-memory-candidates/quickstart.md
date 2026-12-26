# Quickstart 验收指南: 长期记忆候选与确认机制

> 用于实现完成后的离线验收（当前为计划阶段，代码尚未实现，命令预期失败）。全部验证离线：不连外网、不依赖任何 Key、不调 LLM、不写真实 `data/wtt.db`。

## 1. 前置条件

- `.venv/Scripts/python.exe` 与 Node、`pnpm` 可用；分支 `parent/dialogue-guidance-eval` 含 009 提交 `ec84754`；全量基线 1790 passed。
- 测试 pytest 统一带 `-o addopts=""`；测试通过 `tmp_db` 临时库与 `dependency_overrides` 注入 `current_user_optional`（或 monkeypatch `require_user` 依赖）模拟登录，绝不调用指向真实仓库 `data/wtt.db` 的 `init_db()`。

## 2. 自动化验收命令

```powershell
# 0. 真实库不存在检查（应 False）
Test-Path data/wtt.db

# 1. 010 新增后端测试（3 个新文件）
.venv/Scripts/python.exe -m pytest tests/test_long_term_memory.py tests/test_memory_api.py tests/test_memory_frontend.py -o addopts="" -q

# 2. 重点回归：005 会话清单/纠正、007/008/009 证据与搜索与反馈、OpenAPI、前端契约、chat 工具
.venv/Scripts/python.exe -m pytest tests/test_openapi_contract.py tests/test_frontend_contract.py tests/test_evidence_api.py tests/test_web_search_chat_tool.py tests/test_source_feedback_api.py -o addopts="" -q
.venv/Scripts/python.exe -m pytest tests/ -k "corrections or known_info" -o addopts="" -q

# 3. Node 前端测试（新纯函数 + 既有）
node --test web/tests/memory-panel.test.js web/tests/evidence.test.js web/tests/source-feedback.test.js

# 4. 构建
Push-Location web; pnpm build; Pop-Location

# 5. 全量回归（Polish）
.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q
```

## 3. 端到端离线剧本（10 步）

1. **候选规则与来源**：临时库经 `save_session(conv, user_id="uA")` 存会话 S1（`conv.profile` 含 `pace="松散"`、`companions="独自"`、`interests=["古建筑","古建筑","咖啡馆"]`、`avoid=[]`、`destination="成都"`、`hours=6`、`must_see=["宽窄巷子"]`、`summary="想慢游"`；`conv.messages` 含用户原话「我想松散一点，喜欢古建筑和咖啡馆」），同时含占位值 `avoid=["未知"]`（或另一条画像里空列表）。用户 A `POST /api/memories/candidates` `{session_id:S1}` → 200，候选 `field` 恰含 `{"pace","companions","interests"}`（`avoid` 空被跳过）；不含 `destination`/`hours`/`must_see`/`summary`；`interests` 值去重为 `["古建筑","咖啡馆"]`；每条恰 11 键且 `evidence` ≤60 字、`source_session_id` 在候选中对应为 `session_id`；此刻 `GET /api/memories` 返回 `items=[]`（**未确认零写入**）。
2. **非枚举跳过**：画像 `pace="慢"`、`companions="和爸妈一起"`（非标准枚举）→ 提取候选不含这两个字段（不误判归类）；列表项含敏感词（如 `interests=["古建筑","我的身份证"]`）→ 该字段因敏感在提取阶段跳过、不生成。
3. **确认、编辑后确认与拒绝**：对 `pace` 候选发 `{"action":"confirm","value":"适中"}` → 200 `memory.value=="适中"`；对 `interests` 候选发 `{"action":"confirm"}`（不带 value）→ 存入 `["古建筑","咖啡馆"]`；对 `companions` 候选发 `{"action":"reject"}` → 200 `memory` 为 null、记忆表不增加；再次 `POST /api/memories/candidates` `{session_id:S1}` → 返回的 pending 候选里**不再含 `companions`**，且已 accepted 的 `pace`/`interests` 也因与当前记忆同值而不再作为 pending 返回（`items` 中不含它们）。
4. **重复确认幂等**：对已 `accepted` 的 `pace` 候选再发一次相同 `{"action":"confirm"}` → 200，长期记忆该字段仍只 1 条且 `updated_at` 不变。
5. **异值更新候选（确认前不覆盖）**：用户 A 另一会话 S2 画像 `pace="紧凑"` → 提取候选出现 `pace`，`kind=="update"`，`value_text=="紧凑"`；此时 `GET /api/memories` 中 `pace` 仍是旧值「适中」；确认该候选后 → 记忆 `pace` 变为「紧凑」，列表只有 1 条 `pace`。
6. **非法编辑与敏感直写被拒**：`POST /api/memories/candidates/{cid}` 带 `{"action":"confirm","value":"飞快"}` → **400** 且记忆不变；带 `{"action":"confirm","value":null}`（显式 null）→ **400**；`PUT /api/memories/{mid}` 带 `{"value":"我的身份证是110..."}`（命中敏感词）→ **400** 且原记忆不变；列表项超 60 字或列表超 30 项 → **400** 零写库。
7. **编辑、删除、清空与追溯**：`PUT /api/memories/{mid}` 改 `interests` 为 `["美食","博物馆"]` → 200 后 `source_session_id` 与 `created_at` 保持原值、`updated_at` 更新；`DELETE /api/memories/{mid}` → 200 `deleted=1`，再删一次 → **404**；`DELETE /api/memories` → 200 `cleared` 等于删除前剩余条数，再调 → `cleared=0`。
8. **隔离与鉴权（防探测）**：未登录（不带 override，空 cookie）调 7 个操作 → 全 **401**；用户 B 用自己会话 S_b 生成候选后，用户 A 拿 B 的 `cid`/`mid` 调 confirm/reject/PUT/DELETE → 统一 **404**（detail「记录不存在」）且 B 数据不变；A 用 B 的 `session_id` 调 `POST /api/memories/candidates` → **404**（detail「会话不存在」）；body 里额外带 `"user_id":"uB"` 一律被忽略；匿名（`current_user_optional` 返回 None）无法写入任何 `long_term_memories`/`memory_candidates` 行。
9. **限流与事件表/日志零污染**：monkeypatch `MEMORY_RATE_USER_PER_MIN=1` 并 `reset_memory_limiter()` → 第 1 个写请求 200、第 2 个写请求（如 DELETE）→ **429** 且数据未删；两个 GET 仍 200；全流程前后 `events` 表行数与内容完全不变；`sessions.profile` 原文不变；捕获 caplog 断言日志不含记忆值与证据片段。
10. **前端与公开契约**：`node --test web/tests/memory-panel.test.js` 全过（纯函数转义防 XSS、6 导出存在、update 文案与按钮属性、`parseMemoryInputValue` 分隔正确）；`tests/test_memory_frontend.py` 静态断言两份 `me.html` 有 `data-pane="longterm"`/`pane-longterm`/节点 ID/`memory-panel` 引用，`me.js`/`app.js`/`style.css` diff 空，7 入口文件名不变；Python 深度比对 baseline `added_paths` 恰 4 个、`len(added)==4`、`removed==[]`、其余 44 paths 与 `components` 全等 → `DEEP_COMPARE_PASS=True`；`pnpm build` 退出 0 且 dist me 入口 bundle 含 `/api/memories/candidates`。

## 4. 反作弊红线

- 不得把候选自动写入长期记忆来过「确认」测试；不得删除失败用例或把 404/401 放宽成 200。
- 不得用回写 `sessions.profile` 冒充「长期记忆已存」；不得写 `events` 表或打印记忆原文到日志。
- 不得为了让候选凑数而把非枚举值映射进枚举或把一次性字段塞进白名单。
- 不得改 `me.js`/`me.css`/`app.js`/`style.css` 或新增第 8 个 HTML 入口来过前端挂载；不得改任何既有测试断言。
