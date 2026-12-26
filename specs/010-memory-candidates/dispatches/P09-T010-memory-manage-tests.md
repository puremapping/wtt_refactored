# Dispatch P09：T010 US2 记忆管理（编辑/删除/清空）测试先行（`tests/test_memory_manage.py`）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T010（US2 测试先行，与 R1 流水线并行——只写新测试文件，签名已冻结）
- **前置**：US1 已确认的记忆可经服务或接口产生；`update_memory`/`delete_memory`/`clear_memories` 与 PUT/DELETE 路由尚未实现。
- **目标**：只写新文件 `tests/test_memory_manage.py`，函数前缀 `test_svc_*`（服务级）与 `test_api_*`（HTTP 级）分开，跑出干净红灯。

## 必读（只读）

- `specs/010-memory-candidates/tasks.md` 顶部冻结签名（US2 三函数）
- `specs/010-memory-candidates/data-model.md` §2.2、§5（`update_memory`/`delete_memory`/`clear_memories` 语义）、§6（PUT/DELETE 三操作行）
- `specs/010-memory-candidates/contracts/memory-contracts.md` K3、K4
- `tests/test_memory_api.py`（复用其 override/造会话/写临时库写法——只读参考）

## 写域（只允许新建 1 个文件）

- `tests/test_memory_manage.py`

禁止改 `app/` 或其他测试；禁止 `assert not hasattr` 占位；不读 `.env`；不调用指向真实路径的 `init_db()`；不 `git add/commit/push`；零网络/LLM；真实 `data/wtt.db` 前后不存在。

## 测试写法要求

- 用 `_svc()` 延迟导入 `app.services.long_term_memory`（未实现的 `update_memory` 等属性在测试内访问 → 运行 AttributeError failed，collect 0 error）。
- 前置辅助 `_make_memories(m, user_id="uA")`：往 `tmp_db` 临时库存 2 个会话（含合法 `pace="松散"`、`interests=["古建筑"]`、`avoid=["爬山"]`）→ `m.refresh_candidates(...)` → 对每个候选 `m.act_on_candidate(uid, cid, "confirm")` 写入记忆，返回这些 `Memory` dict 列表（≥3 条）。注意 `avoid` 用合法值确保至少 3 条。
- `tmp_db` fixture + override `deps.current_user_optional` 在 teardown 清理 + monkeypatch `MEMORY_RATE_USER_PER_MIN=60` 并容错调 `reset_memory_limiter`。

## 必覆盖

### `test_svc_*`（服务级，≥8 项/参数化）

1. `test_svc_update_keeps_source_and_created`：`t0` 确认生成记忆，传 `now=t0+3600s` 调 `update_memory(uid, mid, 新值)` → `Memory` 的 `value` 与 `value_text` 为新值、`updated_at` 变为新时间，**`source_session_id`、`evidence`、`created_at` 与编辑前完全相同**；直接查 `long_term_memories` 表旧值 JSON 不存在。
2. `test_svc_update_same_value_idempotent`：相同值再 `update_memory(..., now=更晚)` → `updated_at` 保持原值不变。
3. `test_svc_update_invalid_and_sensitive`：非法枚举 `pace="飞快"`、含敏感词（如 `interests=["古建筑","我的身份证"]` 或 `"手机号138..."`）、`value=None`、超 60 字列表项 → 均抛 `ValueError` 且库中原值与 `updated_at` 均未改变；编辑他人/不存在 `memory_id` → 抛 `m.NotFoundError`。
4. `test_svc_delete_hard_and_isolation`：`delete_memory(uid, mid)` → True，直接 SQL `SELECT COUNT(*) ... WHERE id=?` == 0（原文不存在）；再删一次 → False；用 A 的 uid 删 B 的 `mid` → False 且 B 的行仍在。
5. `test_svc_clear_all`：`clear_memories(uid)` → 返回删除条数 N（>0）、`list_memories(uid)==[]`；再调 → `0`；另一个用户 B 的记忆不受影响。

### `test_api_*`（HTTP 级，≥8 项/参数化）

1. 三个接口成功响应精确键集合与值：`PUT /api/memories/{mid}` body `{"value": ["美食","博物馆"]}`（针对列表字段记忆）→ 200 恰 `{"ok","memory"}` 且 `memory` 恰 9 键；`DELETE /api/memories/{mid}` → 200 恰 `{"ok","deleted"}`、`deleted==1`；`DELETE /api/memories`（不带 body）→ 200 恰 `{"ok","cleared"}`、整数 ≥0，再调 `cleared==0`；每次操作后 `GET /api/memories` 反映最新结果（删除的不再出现）。
2. `PUT` 400 矩阵（每例断言 400 且 `GET` 原记忆值不变）：非 JSON body、JSON 数组 body、`{}`（缺 `"value"` 键）、`{"value": None}`、非法枚举值、敏感词值、超长列表项（61 字）。
3. `PUT`/`DELETE` 404 与防探测：不存在 `mid` 与 B 的 `mid`（用 A 身份）→ 都返回 **404** 且 `detail` 完全相同（含「记录不存在」）；B 的数据完好。未登录（override None）调这 3 个操作 → **401**。
4. 写限流：阈值 monkeypatch `MEMORY_RATE_USER_PER_MIN=1` + `reset_memory_limiter()`：第 1 次 `PUT`（改为与当前不同的合法值）200 → 第 2 次写（`DELETE`）**429** 且该条记忆未被删、`GET /api/memories` 仍为改后的值。
5. 追溯字段：`GET /api/memories` 每条 `source_session_id` 为原会话 id、`evidence` ≤60 字；`act_on_candidate` 删除对应来源会话（可选测试直接 SQL 删除临时库 `sessions` 行后再 `GET /api/memories`）后 `GET /api/memories` 仍正常 200 返回该记忆不报错。
6. 真实 `data/wtt.db` 全程不存在。

## 验收判据

- `--collect-only` 0 error（≥16 项）；当前运行 `passed==0`（服务函数缺失 AttributeError 或 HTTP 405/404）且 0 collection error；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_memory_manage.py -o addopts="" -q
```

## 体量估计

约 12 分钟：单测试文件（服务 + HTTP 两组）。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
