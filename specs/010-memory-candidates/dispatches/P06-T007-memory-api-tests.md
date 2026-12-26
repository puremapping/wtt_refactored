# Dispatch P06：T007 US1 记忆接口测试先行（`tests/test_memory_api.py`）

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T007（US1 API 测试先行）
- **前置**：`app/routers/memories.py` 尚不存在。

## 必读（只读）

- `specs/010-memory-candidates/data-model.md` §6（前 4 个操作行）与 §5 实体键集合
- `specs/010-memory-candidates/contracts/memory-contracts.md` K3、K4
- `tests/conftest.py`（`tmp_db`）、`app/routers/deps.py`（`current_user_optional`）、`tests/test_source_feedback_api.py`（override 与临时库行数断言风格参考，不修改它）
- `app/services/conversation/store.py` 的 `save_session`（造测试会话落临时库）

## 写域（只允许新建 1 个文件）

- `tests/test_memory_api.py`

禁止改 `app/` 或其他测试；禁止 `assert not hasattr` 占位；不读 `.env`；不调指向真实路径的 `init_db()`；不 `git add/commit/push`；零网络/LLM；真实 `data/wtt.db` 不得出现。

## 测试写法硬要求

- 所有测试函数名以 **`test_mapi_` 开头**（US3 后续追加用 `test_guard_` 前缀）。
- 登录控制：fixture/辅助函数用 `app.dependency_overrides[deps.current_user_optional] = lambda: {...}`（override 返回 None 代表未登录；返回 `{"id": "uA", "email": "a@example.com", "nickname": "A"}` 代表登录 A；注意 `app` 从 `app.main import app` 导入）；teardown 清理 `app.dependency_overrides.pop(deps.current_user_optional, None)`。
- 每个测试依赖 `tmp_db` fixture；monkeypatch `config.MEMORY_RATE_USER_PER_MIN = 60` 并容错调用 `getattr(mem_router, "reset_memory_limiter", None)`（`mem_router` 通过 `importlib.import_module("app.routers.memories")` 在辅助函数里取并 try/except，保证未创建时 collect 不报错、测试运行失败红灯）。
- 造会话辅助：用 `Conversation` + `save_session(conv, user_id="uA")` 写入临时库；行数统计辅助用 `db.connect()` 查表（表不存在容错为 0）。

## 必覆盖（对应 tasks.md T007 全部要点）

1. `test_mapi_unauth_401`：override 返回 None（未登录）时，`GET /api/memories`、`GET /api/memories/candidates`、`POST /api/memories/candidates`（带合法 body）、`POST /api/memories/candidates/{cid}`（带 `{"action":"confirm"}`）→ 全 **401**（`detail` 非空可读），候选与记忆表行数不增加。
2. `test_mapi_generate_and_list_shape`：登录 A 造会话 S1（含合法 `pace="松散"`、`interests=["古建筑"]`、`destination="成都"` 等）→ `POST /api/memories/candidates` `{session_id:S1}` → 200，key 集合恰 `{"ok","items"}`，每项恰 11 键 `id/session_id/field/field_label/value/value_text/kind/evidence/status/created_at/decided_at`；此时 `GET /api/memories` → 200 2 键 `ok/items` 且 `items==[]`；`GET /api/memories/candidates` 与带 `?session_id=S1` → 200 返回同样 pending 候选。
3. `test_mapi_generate_400_and_404`（参数化 ≥8 例 400 且行数不变）：缺 `session_id`、`session_id=""`、`session_id="   "`（空白）、`session_id` 101 字、`session_id=123`、非 JSON body（`data="bad"`）、JSON 数组 body（`json=[1]`）；另用登录 A 调他人会话 SB（属于 uB）→ **404**（`detail` 含「会话不存在」且不含堆栈）。
4. `test_mapi_candidates_400_404_and_user_id_ignored`：对合法 `cid` 发 `{"action":"confirm"}` → 200 精确 3 键 `{"ok","candidate","memory"}` 且 `memory` 恰 9 键；显式 `{"action":"confirm","value":null}`、`{"action":"confirm","value":"飞快"}`、`{"action":"bogus"}`、缺 `action`（`{}`）→ 全 **400** 且记忆行数/候选状态未变；不存在 `cid`（如 `"mc_nonexistent"`）与他人 `cid`（属 uB 的候选）→ 统一 **404** 且两者 `detail` 完全相同（防探测）；发请求时 body 额外塞 `"user_id":"uB"` → 返回的记忆 `source_session_id` 属于 A 且 uB 记忆表无新增。`GET /api/memories` 现在返回该条记忆、其他主体（B）的 `GET` 看不到 A 的记忆。
5. `test_mapi_candidates_query_too_long_400`：`GET /api/memories/candidates?session_id=` + 101 字符 → **400**。
6. `test_mapi_write_rate_limit`：先造好会话和候选；monkeypatch `config.MEMORY_RATE_USER_PER_MIN=1` 并调 `reset_memory_limiter()` → 第 1 次写请求（如 `POST /api/memories/candidates`）200、紧接着第 2 次写请求（`POST /api/memories/candidates/{cid}` confirm）**429**，记忆表未因 confirm 新增行；两个 GET 仍 200 不受限流误伤。

## 可机检验收判据

- `--collect-only` 0 error（≥6 个函数、参数化后 ≥15 项）；当前运行 `passed==0`（404 断言失败）且无 collection error；`data/wtt.db` 不存在；只新增 1 文件。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_memory_api.py -o addopts="" -q
```

## 体量估计

约 10 分钟：单 API 测试文件。

## 回报格式

结论（收集数/failed 数/失败原因） → 证据路径 → 下一步建议。禁止只读一句就结束。
