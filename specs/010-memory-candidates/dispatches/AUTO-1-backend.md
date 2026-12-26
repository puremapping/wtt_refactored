# Dispatch AUTO-1：对话后自动提取候选 + 用户开关（后端）

- **批准**：用户选方案甲（2026-12-26）。目标：对话每轮成功保存后自动提取 pending 候选（绝不自动确认），用户可在记忆面板开关自动提取；面板不再要求手填 session_id（前端见 AUTO-2）。
- **分支**：`feat/010-auto-extract`（基于 main `8bbb9b4`）

## 写域（只允许这些文件）
- `app/core/config.py`
- `app/services/long_term_memory.py`
- `app/routers/memories.py`
- `app/routers/chat.py`
- `tests/baseline/openapi-baseline.json`
- 新增 `tests/test_memory_auto_extract.py`

禁改：`app/core/db.py`、`app/main.py`、`web/**`、`app/templates/**`、`app/static/**`、`docs/**`、`specs/**`、其他既有测试文件。

## 实现口径
1. **配置开关**：`app/core/config.py` 新增 `MEMORY_AUTO_EXTRACT_ENABLED = True`（可用环境变量覆盖）与 `MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN = 10`（默认 10/分/用户）。
2. **用户开关**：在 `long_term_memory.py` 内动态建表 `memory_auto_extract(user_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL)`（仿 `source_feedback.py` 的 `_ensure_table` 用 `conn.execute`，不改 `app/core/db.py`）；提供 `auto_extract_enabled(user_id) -> bool`（无记录默认 True 且受 config 总开关约束）与 `set_auto_extract_enabled(user_id, enabled) -> bool`。
3. **两个只读/开关端点**（加到 `app/routers/memories.py`，均 `Depends(require_user)`、写端点受 `MEMORY_RATE_USER_PER_MIN` 限流、不计入其他业务）：
   - `GET /api/memories/auto-extract` → `{"ok": true, "enabled": bool}`（401）
   - `POST /api/memories/auto-extract` body `{"enabled": bool}`（非 bool/非 dict/非法 JSON → 400）→ `{"ok": true, "enabled": bool}`（401/429/400）
   - 同步 additive 更新 `tests/baseline/openapi-baseline.json`（只新增这 2 个 path，不改旧 path 与 components）。
4. **对话后自动提取**：`app/routers/chat.py` 在 `convo_svc.chat(...)` 成功且 `uid` 非空后，若 `config.MEMORY_AUTO_EXTRACT_ENABLED` 与 `auto_extract_enabled(uid)` 为真、且独立进程内 `SlidingWindowLimiter(MEMORY_AUTO_EXTRACT_RATE_USER_PER_MIN, 60)` 按 `uid` 放行，则调 `refresh_candidates({"id": uid}, sid)`（仅生成 pending 候选，不确认、不改 `long_term_memories`、不回写 `sessions.profile`、不写 `events`）。整个自动提取包在 `try/except Exception: pass`，**绝不影响 `/api/chat` 既有 9 字段响应、耗时或错误行为**；匿名对话零触发、零库写。提供 `reset_memory_auto_extract_limiter()` 供测试。
5. **测试**（新增 `tests/test_memory_auto_extract.py`，仿 `tests/test_web_search_chat_tool.py` 的 chat_env/假 LLM/临时库夹具，离线零网络/密钥）：
   - 登录用户对话后自动产生 pending 候选（含 evidence），`long_term_memories` 仍为空、9 字段响应不变；
   - 匿名对话零候选、零库写；
   - 配置总开关关闭 / 用户开关关闭（`POST /api/memories/auto-extract {"enabled": false}`）→ 对话不再自动提取；
   - 自动提取限流超限 → 不再提取但对话仍 200；
   - 用户开关仅影响本人；GET/POST 开关端点鉴权、400、幂等；
   - `events`、`sessions.profile`、日志零污染，`data/wtt.db` 不存在。

## 验证命令
- `.venv/Scripts/python.exe -m pytest tests/test_memory_auto_extract.py tests/test_memory_api.py tests/test_memory_manage.py tests/test_openapi_contract.py -o addopts="" -q`
- `.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- `Test-Path data/wtt.db`（False）
- `git diff --stat`（仅写域文件）

## 回报格式
结论（实现 + 真实测试数字 + OpenAPI 新增 path 确认）→ 证据路径 → 下一步建议。禁止只读一句就结束。
