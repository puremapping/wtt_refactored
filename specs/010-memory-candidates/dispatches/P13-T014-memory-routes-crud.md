# Dispatch P13：T014 `app/routers/memories.py` 追加编辑/删除/清空三路由

- **状态**：人已指令「开始实现，免批派子代理」（2026-12-26）
- **覆盖 tasks.md**：T014
- **前置**：P12（服务三函数）已完成；`tests/test_memory_manage.py` 的 `test_api_*` 红灯。
- **目标**：在 `app/routers/memories.py` **末尾追加** `PUT /api/memories/{mid}`、`DELETE /api/memories/{mid}`、`DELETE /api/memories` 三个路由，使管理测试全绿。

## 必读（只读）

- `specs/010-memory-candidates/data-model.md` §6 后三行与 contracts K4、K5
- `tests/test_memory_manage.py` 的 `test_api_*`（按测试断言对齐）
- `app/routers/memories.py` 现有 US1 路由（复用内部 `_check_write_limit`、JSON 解析辅助与 `svc` 引用方式）

## 写域（只允许 1 个文件）

- `app/routers/memories.py`（**仅末尾追加**路由函数与装饰器，不改已有 US1 路由）

禁止改服务/测试/baseline/`main.py`/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；不打印记忆原文日志；`data/wtt.db` 不得出现。

## 实现要点

3 个路由都加 `user: dict = Depends(require_user)` 与 `request: Request`（需要 body 时）：
1. `PUT /api/memories/{mid}`（签名参数顺序注意 `request: Request` 放参数里）：
   - 第一步 `_check_write_limit(user)`（超限 429）；
   - `body = await ...`（复用模块 JSON 解析逻辑，非 JSON/非 dict 400）；
   - 若 `"value" not in body` → 400 `detail="缺少 value 字段"`；
   - 调 `svc.update_memory(str(user["id"]), mid, body["value"])`；捕获 `ValueError` → 400 `detail=str(e)`、`NotFoundError` → 404 `detail="记录不存在"`；
   - 返回 `{"ok": True, "memory": m}`。
2. `DELETE /api/memories/{mid}`（注意 FastAPI 注册顺序：`DELETE /api/memories` 与 `DELETE /api/memories/{mid}` 路径段数不同不冲突）：
   - 先 `_check_write_limit(user)`（429）；
   - 调 `ok_del = svc.delete_memory(str(user["id"]), mid)`；`if not ok_del: raise HTTPException(status_code=404, detail="记录不存在")`；
   - 返回 `{"ok": True, "deleted": 1}`。
3. `DELETE /api/memories`（空参请求无需读 body）：
   - 先 `_check_write_limit(user)`（429）；
   - `n = svc.clear_memories(str(user["id"]))`；
   - 返回 `{"ok": True, "cleared": int(n)}`。

**FastAPI 路由匹配细节自查**：若同文件已有 `@router.put("/{mid}")` 之外的通配路由没有则没问题；确认你追加的装饰器路径写的是完整相对路径 `"/{mid}"` 与 `""`（配合 `prefix="/api/memories"` → 实际路径 `/api/memories/{mid}` 与 `/api/memories`）。若 `prefix` 写法或空字符串装饰器在 FastAPI 里要求 `"/"`——注意：`@router.delete("")` 配合 `prefix="/api/memories"` 生成的路径正是 `/api/memories`（不带尾斜杠）；写完后跑测试验证客户端请求 `DELETE /api/memories`（不带尾斜杠）直接 200 而不是 307 重定向或 404（测试断言精确 200 状态码，307 也会失败，所以必须路径无尾斜杠）。

## 验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_memory_manage.py tests/test_memory_api.py -o addopts="" -q` **全绿**（两个文件全 passed）。
- 只改 `app/routers/memories.py` 且仅末尾追加；`data/wtt.db` 不存在。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_memory_manage.py tests/test_memory_api.py -o addopts="" -q
```

## 体量估计

约 8 分钟：三路由追加 + 一条 pytest。

## 回报格式

结论（passed 数） → 证据路径 → 下一步建议。禁止只读一句就结束。
