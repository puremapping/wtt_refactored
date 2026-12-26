# Dispatch P08：T009 新建 `app/routers/memories.py`（US1 4 操作）并注册到 `main.py`

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T009
- **前置**：P07（`long_term_memory.py`）已完成；P06 的 `tests/test_memory_api.py` 已先行红灯。
- **目标**：交付 `/api/memories` 的 US1 四个操作与写限流；`main.py` 仅 +2 行注册。

## 必读（只读）

- `specs/010-memory-candidates/data-model.md` §6 与 contracts K4、K5、K7
- `tests/test_memory_api.py`（按测试断言对齐键集合与 detail）
- `app/main.py`（看 import 区与第 64–67 行 `include_router` 元组）、`app/routers/evidence.py`（`SlidingWindowLimiter` 与 `reset_..._limiters` 写法参考）、`app/routers/deps.py`（`require_user`）

## 写域（只允许 2 个文件）

1. `app/routers/memories.py`（新建）
2. `app/main.py`（**仅 +2 行**：在 import 区加 `from app.routers import memories`（按现有 import 风格写，例如把 `memories` 加进现有 `from app.routers import ...` 行会改已有行——为严格 +2 纯新增，单独一行 `from app.routers import memories` 放 import 末尾；在 include_router 元组末尾前插入或加一行 `app.include_router(memories.router)` 紧跟 for 循环后：`app.include_router(memories.router)` 作为**第 2 个新增行**，完全不改元组原有行！这样 `git diff` 严格 +2/-0 最干净。**采用后一种：元组不动，在 `for r in (...): app.include_router(r)` 后面单独加一行 `app.include_router(memories.router)` + import 一行，纯 +2/-0**。）

禁止改服务/测试/baseline/`me.py`/`evidence.py` 等其他文件；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；不打含记忆/证据原文的日志；`data/wtt.db` 不得出现。

## 实现要点（`app/routers/memories.py`）

- `router = APIRouter(prefix="/api/memories", tags=["memories"])`；模块级 `_memory_limiter = SlidingWindowLimiter(config.MEMORY_RATE_USER_PER_MIN, 60)`（构造时动态读 `getattr(config, "MEMORY_RATE_USER_PER_MIN", 60)`）；`def reset_memory_limiter():` 同步 `.max_events = getattr(config, "MEMORY_RATE_USER_PER_MIN", 60)` 并清 `._hits`。
- 依赖 `user: dict = Depends(require_user)`（未登录 `require_user` 自动抛 401 `detail="请先登录"`）。
- 写限流辅助 `_check_write_limit(user)`：`key = str(user["id"])`；`if not _memory_limiter.allow(key): raise HTTPException(status_code=429, detail="请求太频繁，请稍后再试")`。
- JSON 解析辅助（async）：`try: body = await request.json() except Exception: raise HTTPException(400, detail="请求体不是合法 JSON") from None`；`if not isinstance(body, dict): raise HTTPException(400, detail="请求体必须是 JSON 对象")`。
- 异常映射辅助：服务 `NotFoundError` → 404（detail 用固定模糊中文：会话提取时 `e` 若是会话异常统一「会话不存在」——实现最简单做法：路由 `POST /api/memories/candidates` 捕获 `NotFoundError` 统一转 `HTTPException(404, detail="会话不存在")`；`POST /api/memories/candidates/{cid}` 捕获 `NotFoundError` 统一转 `HTTPException(404, detail="记录不存在")`，**保证同一端点内不存在与越权 detail 字符串完全相同**）；`ValueError` → 400 `detail=str(e)`（不含堆栈）。
- 4 个操作（函数注册顺序：`/candidates` GET/POST → `/candidates/{cid}` POST → `/` GET 放最前或按 GET `/` 最前也行，确保 `/{mid}` 类后续路由在 P13 加在末尾时无冲突）：
  1. `GET ""`（即 `GET /api/memories`）：`items = svc.list_memories(str(user["id"]))` → `{"ok": True, "items": items}`。
  2. `GET "/candidates"`：`session_id: str = ""`；若 `session_id` 长度 > `svc.MAX_SESSION_ID_LEN`（100）→ 400；`items = svc.list_candidates(str(user["id"]), session_id=session_id.strip() or None)` → `{"ok": True, "items": items}`（GET 不限流）。
  3. `POST "/candidates"`：先 `_check_write_limit(user)` → JSON body 校验 → 取 `body.get("session_id")`：若非 str 或 strip 后为空或 `len>100` → 400 → 调 `svc.refresh_candidates(user, body["session_id"].strip())`（捕获 `ValueError`→400、`NotFoundError`→404「会话不存在」）→ `{"ok": True, "items": items}`。忽略 `body` 里的 `user_id` 等其他键（**但注意**：传给 `refresh_candidates` 的 `user` 是服务端 `require_user` 返回的对象，不含 body 的 `user_id`；不过测试构造的 `conv.profile` 可能有字段被改——服务内部只用 `user["id"]` 和 `load_session_for_actor`，安全）。**安全细节**：为了让服务用干净登录身份，传给服务的 user dict 用 `{"id": str(user["id"])}`（避免万一其他键干扰）。
  4. `POST "/candidates/{cid}"`：先 `_check_write_limit(user)` → JSON body 校验 → `action = body.get("action")`：非 str → 400（服务也会拦，路由快速挡）→ 若 `"value"` 在 `body` 中则调 `svc.act_on_candidate(str(user["id"]), cid, action, value=body["value"])`，否则调 `svc.act_on_candidate(str(user["id"]), cid, action)`（不传 `value` 关键字让其走 `_UNSET` 默认）→ `{"ok": True, "candidate": r["candidate"], "memory": r["memory"]}`。捕获 `ValueError`→400、`NotFoundError`→404「记录不存在」。

## 验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_memory_api.py -o addopts="" -q` **全绿**。
- `.venv/Scripts/python.exe -m pytest tests/test_long_term_memory.py -o addopts="" -q` 仍全绿。
- `git diff --numstat -- app/main.py` → `2 0`（纯 +2 行，0 删除）；只动这 2 个文件；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_memory_api.py tests/test_long_term_memory.py -o addopts="" -q
git diff --numstat -- app/main.py
```

## 体量估计

约 10 分钟：新路由文件 + main 2 行 + 一条 pytest。

## 回报格式

结论（passed 数、`main.py` numstat） → 证据路径 → 下一步建议。禁止只读一句就结束。
