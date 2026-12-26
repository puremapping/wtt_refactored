# Dispatch D08：T009 `app/routers/evidence.py` 追加反馈三操作与限流（US1）

- **状态**：已批准（人于 2026-12-26「批准全部」）
- **覆盖 tasks.md**：T009
- **前置**：D07（`source_feedback.py` US1 服务）完成；D06 的 `tests/test_source_feedback_api.py` 已先行红灯。
- **目标**：在 `app/routers/evidence.py` 追加 `GET /api/evidence/feedback`、`POST /api/evidence/feedback`、`POST /api/evidence/feedback/reset` 与写限流器/`reset_feedback_limiters()`，使 API 测试全绿。

## 必读（只读）

- `specs/009-source-feedback/data-model.md` §5（前 3 个端点行）、contracts K1/K2/K5
- `tests/test_source_feedback_api.py`（按测试实际断言对齐响应键、`detail` 与限流行为）
- 现有 `app/routers/evidence.py`（看 008 `SlidingWindowLimiter` 与 `reset_web_search_limiters` 的写法；**不改动** 007/008 已有 3 个路由函数体）
- `app/routers/deps.py`（`current_user_optional` 签名）

## 写域（只允许 1 个文件）

- `app/routers/evidence.py`（仅末尾 additive 追加；**不改现有路由函数代码行**；如需在文件顶部加 import，加在 import 区且不删原 import）

禁止改服务/测试/baseline/其他；不 `git add/commit/push`；零网络/LLM；不碰 `.env`；`data/wtt.db` 不得被创建（测试用临时库）。

## 实现要点

- 限流器：模块级 `_feedback_anon_limiter = SlidingWindowLimiter(config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN, 60)`、`_feedback_user_limiter = SlidingWindowLimiter(config.SOURCE_FEEDBACK_RATE_USER_PER_MIN, 60)`；`def reset_feedback_limiters():` 把 `.max_events` 同步为当前 `config.SOURCE_FEEDBACK_RATE_ANON_PER_MIN`/`..._USER_PER_MIN` 并清空 `._hits`（照抄文件内 `reset_web_search_limiters` 写法）。
- 主体解析辅助 `_resolve_feedback_subject(user, anon_header, *, require_valid_anon)`：
  - `user` 非空（来自 `Depends(current_user_optional)`）→ `("user", str(user["id"]))`，忽略匿名 header；
  - 匿名：header 非空且 `is_valid_anon_id` → `("anon", header)`；否则若 `require_valid_anon` → 返回 None 让路由抛 400，否则返回 None 表示「空匿名主体」（GET 用，路由直接返回空 items 或跳过查询）。
- **执行顺序严格冻结**：解析 `Depends(current_user_optional)` 用户与匿名 header → 写端点先校验匿名 header 合法（否则 400）→ 写限流检查（key：登录 `user["id"]`，匿名 header 值；调用 `limiter.allow(key)`，False 抛 `HTTPException(429, detail="请求太频繁，请稍后再试")`）→ 手动解析 JSON body（`try: data = await request.json() except: raise HTTPException(400, ...)`；`not isinstance(data, dict)` → 400）→ 调 `source_feedback` 服务（`ValueError` 捕获 → 400 `detail=str(e)`）→ 返回契约精确键 dict。
- `GET /api/evidence/feedback`（无需手动限流或宽松处理，测试要求不受写限流误伤）：
  - query `source_key: str = ""`；匿名无合法 header → 返回 `{"ok": True, "items": [], "defaults": {...}}`（若传了合法匿名 header 则正常查询该主体）；
  - `defaults` 含 `min_weight/max_weight/step/half_life_days`（读 config 当前值）；`items` 来自 `source_feedback.list_feedback(kind, sid, source_key=source_key.strip() or None)`；返回 `{"ok": True, "items": items, "defaults": defaults}`。
- `POST /api/evidence/feedback`：body 键 `value`（缺省 None → 传服务会 ValueError 或直接 400）、`source_key`（若非 str 且非 None → 400；空字符串视为未传/交给服务校验——按测试期望处理，纯空白服务会拒）、`evidence_id`（类型非 None 且非 int 时服务已校验，路由可先判 `isinstance(v, bool)` → 400 兜底）、`dimension`（若 key 存在且非 str → 400，值传服务校验）、`reason`（若 key 存在且非 str → 400，值传服务校验）。调用 `submit_feedback` 返回 `{"ok": True, "item": item, "cleared": value == "clear"}`（其中 `clear` 分支返回 item 由服务给）。**忽略 body 里所有其他键（特别是 `user_id`）**。
- `POST /api/evidence/feedback/reset`：body 默认 `{}`（若 body 非空但非 dict → 400；允许空 body 或 `{}`）；`source_key` 可选（strip 后非空才作为过滤），`dimension` 可选（若提供非 `None` 须 str 且合法——可交给服务/路由校验非法 → 400）；调 `clear_feedback(kind, sid, source_key=... or None, dimension=...)` 返回 `{"ok": True, "cleared": int(count)}`。

## 验收判据

- `.venv/Scripts/python.exe -m pytest tests/test_source_feedback_api.py -k fb -o addopts="" -q` **全绿**。
- `.venv/Scripts/python.exe -m pytest tests/test_source_feedback.py -o addopts="" -q` 仍全绿。
- `pytest tests/test_web_search_api.py -o addopts="" -q` 全绿；`pytest tests/test_evidence_api.py -o addopts="" -q` 若仅因 OpenAPI paths 含新路径不在 baseline 中失败（`test_existing_openapi_paths_contract_unchanged`），记录为预期中间态（后续 D14 更新 baseline），不改测试。
- `data/wtt.db` 不存在；本包 diff 只涉及 `app/routers/evidence.py`（含 import 区必要新增）。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_source_feedback_api.py -k fb -o addopts="" -q
```

## 体量估计

约 10 分钟：单路由文件追加 + 定向 pytest。

## 回报格式

结论（含 `test_evidence_api.py` 是否出现 baseline 预期失败） → 证据路径 → 下一步建议。禁止只读一句就结束。
