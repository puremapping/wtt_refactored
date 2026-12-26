# Dispatch PR14-FIX-B：owner 非阻塞前端提示修正

- **背景**：owner 审 PR #14 非阻塞项里有一条前端 `loadAutoExtract` 失败静默，外加方案甲默认开启需要面板提示更明确。本包只改前端 `web/` 与对应测试。
- **分支**：`feat/010-auto-extract`

## 写域（只允许这 4 个文件）
- `web/me.html`
- `web/src/memory-panel.js`
- `web/tests/memory-panel.test.js`
- `tests/test_memory_frontend.py`

禁改：`app/**`、`docs/**`、`specs/**`、`web/src/memory-panel.css`（如不改 CSS 更好，禁止碰 `app/templates` 与 `app/static`）。

## 要求
1. **常驻明确提示**（对应 owner R2 选项 2「面板给出明确提示」）：把 `web/me.html` 长期记忆面板现有的提示文案改得更明确醒目：例如「对话后系统会自动整理偏好候选（默认开启，可在下方关闭）；候选不会自动生效，只有你点确认或编辑确认后才会记入长期记忆。」保留 `ltm-auto-extract` checkbox 及 label 文案「对话后自动整理长期记忆候选」。
2. **`loadAutoExtract` GET 失败不再静默**：在 `web/src/memory-panel.js` 中，`GET /api/memories/auto-extract` 失败（非 401）时在 `ltm-msg` 给轻提示（如「自动提取开关读取失败，请刷新重试」），并将 `autoToggle.disabled = true` 置灰避免误操作；下次 `refreshAll` 或重进面板成功读取后恢复 `autoToggle.disabled = false` 并清掉该提示（或保持正常列表提示）。注意不影响确认/删除等其它操作的既有 `ltm-msg` 提示覆盖逻辑，写清楚状态恢复行为。
3. **测试**：在 `web/tests/memory-panel.test.js` 的内存 DOM 测试里补断言：GET `/api/memories/auto-extract` 返回非 2xx（如 500）时 checkbox 被置灰且 `ltm-msg` 出现读取失败提示；后续 GET 成功时恢复可用；断言新常驻提示文案含「自动」与「确认后」关键语义。`tests/test_memory_frontend.py` 若原断言了旧提示文案，同步改为新文案（保持 9 个测试函数维度不减）。

## 验证命令
- `node --test web/tests/*.test.js`
- `.venv/Scripts/python.exe -m pytest tests/test_memory_frontend.py tests/test_frontend_contract.py -o addopts="" -q`
- `Push-Location web; pnpm build; Pop-Location`（记录 built in 与新 me bundle 文件名，供证据同步）
- `Test-Path data/wtt.db`（False）

## 回报格式
结论（改动 + 测试数字 + bundle 名）→ 证据路径 → 下一步建议。
