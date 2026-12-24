# Baseline Evidence — 004 对话引导策略库与离线模拟评估（T001–T002）

**日期**：2026-12-24  
**分支**：`parent/dialogue-guidance-eval`  
**执行者**：orchestrator（只读）

## T001 离线基线

- 命令：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`
- 结果：**573 passed in 70.15s**（exit=0）
- 日志：`C:\Users\mengzhe\AppData\Local\Temp\opencode\004-setup-baseline.log`
- `data/wtt.db`：运行前后均不存在（`False`）

## T002 契约/关键文件 SHA-256

已写入 `specs/004-dialogue-guidance-eval/baseline-hashes.json`，共 13 个文件：

- `tests/baseline/openapi-baseline.json`
- `app/core/db.py`
- `app/routers/chat.py`
- `wtt_core/profile.py`
- `wtt_core/auth.py`
- `web/vite.config.js`
- `web/` 7 个入口 HTML（index/chat/me/login/console/console-denied/admin）

收口时（T030）重新计算并确认 13/13 未变。
