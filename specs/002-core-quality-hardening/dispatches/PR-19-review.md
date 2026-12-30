# PR #19 外部线审查任务书（Issue #7 · 小程序画像与行程端到端注入）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/19 （`feat/issue-7` → `main`，作者 `weige881`）
- **任务书副本**：`specs/002-core-quality-hardening/dispatches/EXT-7.md`
- **CI**：`verify pass`（run 51934844679，job 160571963556，1m16s）
- **文件**：`products/miniapp/mvp/platform/server.py`（+150/−20）、新增 `products/miniapp/mvp/tests/test_profile_itinerary_injection.py`（+179/−0）。均在 Issue #7 白名单内（未改 `test_context_hardening.py`），未碰 `app/**`、`web/**`、`specs/**`、`openapi-baseline.json`。
- **本地参考**：`products/miniapp/mvp/platform/server.py`（PR 基线版本）、`products/miniapp/mvp/tests/test_context_hardening.py`、`products/miniapp/mvp/platform/fixtures.py`（如存在）、`wtt_core/profile.py`。

## Issue #7 验收判据
1. 小程序请求可携带结构化画像与行程字段并注入对应存储或上下文，注入后读回值与输入一致且不丢字段。
2. 任何用户原话、`messages`、`prompt` 原文、手机号或身份证类字段不得进入注入载荷或导出上下文，离线测试断言零命中。
3. 注入失败或字段非法时返回明确 400，不写入半条数据，不破坏既有会话与行程。
4. 跨用户或跨会话注入被拒绝（401/403/404 按现有鉴权口径），零写入。
5. 全部测试离线，零真实网络、模型、密钥，`data/wtt.db` 测试前后不存在或字节不变。

## diff 实现要点（请逐项审查）
1. `/api/auth/login` 现在生成随机 `session_id` 并调 `issue_context_token(user_id, session_id)` 签发 token（`_TOKENS[token]` 记录含 `user_id, session_id, created_at, scope, connect=None, catalog`），登录响应新增 `session_id` 键。`verify_token` 与 `get_context` 增加对 `rec["connect"]` 非空（平台事务连接工厂）但不在 `DEMO_USERS` 的用户兼容（nickname 设为「游客」）。
2. 结构化目录 `_CATALOG`：destination/origin/city 限 `_CITIES`（北京/上海/苏州/成都/杭州），primary/secondary/motivation 限 `MOTIVATIONS`，companions/pace 枚举，interests/avoid 限 demo 并集常见词，must_see/name 限 demo 站点名，district 限 demo 行政区，risks 限固定词；数值字段 `hours` 1–12、`primary_intensity` 1–5、`duration_min` 1–1440、`total_distance_km` 0–40075、`lon` -180–180、`lat` -90–90、`arrive` HH:MM 正则。
3. `_project` 逐层投影，`_PROFILE_KEYS = PROFILE_FIELDS - {summary}`（去掉原话摘要），`_STOP_KEYS` 不含 name 之外自由字段且 `order` 必须等于 1..n 连续整数。`POST /api/context`（`token` query 参数或空串，经 `_use_token` 401 校验）要求：
   - body 为 dict，额外键仅限 `session_id/user_id/profile/itinerary`；`user_id` 缺省或须等于 token 用户（否则 403），`session_id` 必须存在且等于 token session_id（否则 404）；
   - 投影无损校验 `(profile, plan) != raw` 或 `not profile` 或 `not plan.get("stops")` 或 `>50` 站 → 400，绝不落库；
   - `_save_context`：内存模式写 `rec["snapshot"]`；传了 `connect` 时在一个 `with connect() as conn` 内执行 `UPDATE sessions SET profile=json_set(profile,'$.profile',json_patch(COALESCE(json_extract(profile,'$.profile'),'{}'), ?)), motivations=json_patch(...), itinerary=? WHERE id=? AND user_id=? AND json_type(profile)='object'`，`rowcount != 1` 抛 404。异常 `ValueError/TypeError/RecursionError/sqlite3.Error` → 400，不回显请求值。
4. `_read_context`：平台模式 `SELECT json_extract(profile,'$.profile'), itinerary ... WHERE id=? AND user_id=?` 后过 `_project` 过滤旧脏数据（剔除 `summary`/`messages`/`prompt`/`phone` 等）；内存模式有 `snapshot` 用 snapshot，否则用 `_project(normalize_profile(user['profile']), ...)` 投影 demo 默认画像/行程（`get_context` 输出 `abstract`、`injected_system_prompt`、`known_fields`、`unknown_fields`、`itinerary` 等）。
5. 测试覆盖：登录→注入→读回一致、不同会话隔离与跨会话/跨用户/匿名/无 token 401/403/404 零写；`:memory:` 假平台表测保留 `messages`/`turn`/`ready` 与 `summary`、其他行不变；18 组非法注入断言 `_save_context` 不被调用且返回 400；`user_id` 归属与 `RAISE(ABORT,'private')` 回滚（错误不含 private）；legacy 脏库读取经 `_project` 过滤。

## 重点审查问题
1. **`rec["connect"]` 键存在性**：`verify_token` 中 `if not user and rec["connect"] is not None` 直接索引而非 `.get("connect")`，若既有测试 `test_context_hardening.py` 手工向 `_TOKENS` 塞无 `connect` 键的记录会不会 500/KeyError？请读 `test_context_hardening.py` 核对。
2. **默认 demo 读回是否丢原有字段**：`_read_context` 无 snapshot 时对 `normalize_profile(user['profile'])` 跑 `_project` 用 `_CATALOG` 过滤——检查 `DEMO_USERS` fixture 的 `profile`/`itinerary` 字段值是否全部落在 `_CATALOG`（尤其 `primary_intensity`、`destination` 之外的 `profile` 字段如 `_` 内部键、`summary`、站点的 `level`/`duration_min`/`arrive` 等），有没有让未注入的新登录用户的默认 `GET /api/context` 比旧版丢失字段（`test_context_hardening.py` 既有断言在 CI pass 中通过可佐证，但确认没有靠放宽旧测试掩盖丢字段——本 PR 未改旧测试文件）。
3. **`_save_context` 平台连接事务与 DB 结构假设**：`UPDATE sessions` 同时写 `profile`/`motivations`/`itinerary` 三列，`json_patch` 用 `data`（画像字段）更新 `motivations` 是否合理；`rec["connect"]()` 返回 sqlite3 connection 时 `with ... as conn` 在 `HTTPException` 下 rollback 是否可靠；与主平台真实 `sessions` 表结构（`app/core/db.py` 的 DDL）列名是否匹配（PR 明确「未接入生产账号或数据库」，只留 `connect` 接口，判断可接受度）。
4. **token 放 query 参数**：POST `/api/context` 沿用 `?token=...` 而非 Header，会被访问日志记录——非本 PR 新引入模式（GET 已如此），判断是否非阻塞备注即可。
5. **判据 1 与 判据 2 的边界**：`profile` 与 `itinerary` 必须全量投影无损（多一个未收录键即 400）且 `stops` 非空，是否满足 Issue「可携带结构化画像与行程字段并注入…读回一致且不丢字段」，还是过严/符合设计。

## 回报格式
结论（通过 / 打回 + 逐条判据核对）→ 证据路径（文件:行号）→ 下一步建议（是否可 approve/merge，是否需同步最新 main 复跑 CI）。
