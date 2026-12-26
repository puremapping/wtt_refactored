# Dispatch AUTO-2：长期记忆面板改为纯查看/编辑 + 自动提取开关（前端）

- **批准**：用户选方案甲（2026-12-26）。目标：用户不再手填会话 ID 触发提取；面板自动展示对话后系统沉淀的 pending 候选与已确认记忆，提供确认/拒绝/编辑/删除/清空，以及「对话后自动整理候选」开关。
- **分支**：`feat/010-auto-extract`（基于 main `8bbb9b4`）

## 写域（只允许这些文件）
- `web/me.html`
- `web/src/memory-panel.js`
- `web/src/memory-panel.css`
- `web/tests/memory-panel.test.js`
- `tests/test_memory_frontend.py`

禁改：`app/**`、`docs/**`、`specs/**`、`tests/baseline/openapi-baseline.json`、其他测试文件。

## 实现口径
1. `web/me.html`：保留 `.me-tab[data-pane="longterm"]`、`id="pane-longterm"`、`ltm-candidates`、`ltm-list`、`ltm-btn-clear-all`、`ltm-msg`；**删除** `ltm-session-input` 输入框与 `ltm-btn-extract` 提取按钮及其提示文案；新增自动提取开关控件（如 checkbox `id="ltm-auto-extract"` + 标签「对话后自动整理长期记忆候选」）。`/static/memory-panel.*` 与 `app/templates/me.html` 依然零改动（N2 甲只维护 `web/`）。
2. `web/src/memory-panel.js`：
   - 去掉会话 ID 输入与「提取候选」按钮的事件/端点逻辑（不再调用 `POST /api/memories/candidates` 触发提取）；
   - 面板打开/切到长期记忆页签时自动 `GET /api/memories/candidates` 与 `GET /api/memories` 展示 pending 候选与已确认记忆；
   - 自动提取开关从 `GET /api/memories/auto-extract` 读取初始状态，勾选/取消调 `POST /api/memories/auto-extract` `{"enabled": bool}`，并在 `ltm-msg` 给出成功/失败提示；拒绝/确认/编辑/删除/清空全部保留；
   - 文案明确「对话后自动整理候选，确认后才会成为长期记忆」，所有用户内容仍经 `escapeHtml` 转义。
3. `web/tests/memory-panel.test.js`：更新/新增用例，覆盖 6 纯函数导出、XSS/属性注入守卫、零落盘守卫、开关控件存在与文案、不再包含 `ltm-session-input`/`ltm-btn-extract`；EXM 或内存 DOM 测试跟随现有风格，可 mock fetch 验证自动加载与开关调用。
4. `tests/test_memory_frontend.py`：改为只断言 `web/me.html` 与 `web/src/memory-panel.*`、`web/dist` 7 入口与 `assets/` 契约；删除对 `ltm-session-input`/`ltm-btn-extract` 的断言并改为断言 `ltm-auto-extract`，9 tests 维度不减（禁改文件守卫、7 入口、零落盘守卫保留）。

## 验证命令
- `node --test web/tests/memory-panel.test.js web/tests/*.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_memory_frontend.py tests/test_frontend_contract.py -o addopts="" -q`
- `Push-Location web; pnpm build; Pop-Location`
- `Test-Path data/wtt.db`（False）
- 核对 `git diff origin/main -- app/templates/me.html app/static/` 为空。

## 回报格式
结论（改动 + 测试数字 + 7 入口/禁改文件核对）→ 证据路径 → 下一步建议。禁止只读一句就结束。
